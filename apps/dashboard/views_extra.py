from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.throttling import ScopedRateThrottle
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from django.db.models import Sum, Count, Q, Avg, F
from apps.properties.models import Property
from apps.payments.models import Payment
from apps.complaints.models import Complaint
from apps.materials.models import MaterialStore, Material
from apps.services.models import ServiceProvider, ServiceRequest
from apps.ratings.models import Rating
from .models import (
    AuditLog, Banner, PromoCode, MassNotification, ConstructionProject,
    SecurityLog, BlockedIP, PriceChangeLog,
)
from .views import IsAdminOrSuperAdmin, IsSuperAdminOnly
from apps.accounts.middleware import (
    get_client_ip, invalidate_blocked_ips_cache, log_security_event,
)
from datetime import timedelta
import hashlib
import random
import secrets
import string
import ipaddress
import socket
from urllib.parse import urlparse

User = get_user_model()


# Kalkulyator narxlarining standart qiymatlari
DEFAULT_CALCULATOR = {
    "usd_rate": 12850,
    "construction": {
        "base_m2": 3300000, "basement_m2": 1150000,
        "roof_tile": 140000, "roof_soft": 90000,
        "heating_floor": 180000, "heating_combined": 250000,
        "wall_brick": 1.15, "wall_aerated": 1.05, "wall_cinder": 0.95, "wall_monolit": 1.25,
        "finish_rough": 0.65, "finish_standard": 1.0, "finish_premium": 1.45,
    },
    "renovation": {
        "base_cosmetic": 950000, "base_standard": 1800000, "base_euro": 2950000,
        "plumbing": 240000, "electric": 200000,
        "ceiling_stretch": 120000, "ceiling_drywall": 210000,
        "floor_laminate": 140000, "floor_tile": 240000, "floor_parquet": 480000,
        "wall_decorative": 180000, "door_standard": 1300000, "door_euro": 2200000,
    },
}


def get_calculator_config(saved):
    """Saqlangan qiymatlarni standart qiymatlar bilan birlashtiradi."""
    saved = saved if isinstance(saved, dict) else {}
    result = {}
    for key, default_value in DEFAULT_CALCULATOR.items():
        if isinstance(default_value, dict):
            merged = dict(default_value)
            saved_section = saved.get(key)
            if isinstance(saved_section, dict):
                for k, v in saved_section.items():
                    if k in merged:
                        merged[k] = v
            result[key] = merged
        else:
            result[key] = saved.get(key, default_value)
    return result


def log_action(user, action, target_type='', target_id=None, target_name='', details='', ip=''):
    AuditLog.objects.create(
        user=user, action=action, target_type=target_type,
        target_id=target_id, target_name=target_name,
        details=details, ip_address=ip
    )


# Narx maydonlarining o'qiladigan nomlari (tarix va xabarlarda ishlatiladi)
PRICE_FIELD_LABELS = {
    'usd_rate': "1 USD kursi (so'm)",
    'construction.base_m2': "1 m² asosiy narx",
    'construction.basement_m2': "Yerto'la (1 m²)",
    'construction.roof_tile': "Cherepitsa tomi",
    'construction.roof_soft': "Yumshoq tom",
    'construction.heating_floor': "Issiq pol",
    'construction.heating_combined': "Kombinatsiyalangan isitish",
    'construction.wall_brick': "G'isht koeffitsienti",
    'construction.wall_aerated': 'Gazoblok koeffitsienti',
    'construction.wall_cinder': 'Shlakoblok koeffitsienti',
    'construction.wall_monolit': 'Monolit koeffitsienti',
    'construction.finish_rough': 'Korobka koeffitsienti',
    'construction.finish_standard': 'Standart pardoz koeffitsienti',
    'construction.finish_premium': 'Premium pardoz koeffitsienti',
    'renovation.base_cosmetic': "Kosmetik ta'mir 1 m²",
    'renovation.base_standard': "Kapital ta'mir 1 m²",
    'renovation.base_euro': "Yevro / dizayn 1 m²",
    'renovation.plumbing': 'Santexnika',
    'renovation.electric': 'Elektr',
    'renovation.ceiling_stretch': 'Natyajnoy shift',
    'renovation.ceiling_drywall': 'Gipsokarton shift',
    'renovation.floor_laminate': 'Laminat pol',
    'renovation.floor_tile': 'Kafel / granit pol',
    'renovation.floor_parquet': 'Parket pol',
    'renovation.wall_decorative': 'Dekorativ suvoq',
    'renovation.door_standard': 'Oddiy eshik (dona)',
    'renovation.door_euro': 'Yevro eshik (dona)',
}


def _price_label(section, key):
    """Narx maydoni uchun o'qiladigan nom qaytaradi."""
    if section == 'usd_rate' or key == 'usd_rate':
        return PRICE_FIELD_LABELS['usd_rate']
    return PRICE_FIELD_LABELS.get(f"{section}.{key}", key)


def _fmt_num(value):
    """Sonni ko'rinish uchun chiroyli matnga aylantiradi."""
    try:
        f = float(value)
    except (TypeError, ValueError):
        return str(value)
    return str(int(f)) if f.is_integer() else str(f)


def build_price_changes(current, incoming):
    """Saqlangan va yuborilgan narxlar orasidagi farqlar ro'yxatini qaytaradi.

    Har bir element: (section, field_key, old_value, new_value)
    """
    changes = []

    def _num(value, default):
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    if 'usd_rate' in incoming:
        old_val = current['usd_rate']
        new_val = _num(incoming.get('usd_rate'), old_val)
        if _num(new_val, None) != _num(old_val, None):
            changes.append(('usd_rate', 'usd_rate', old_val, new_val))

    for section in ('construction', 'renovation'):
        section_data = incoming.get(section)
        if isinstance(section_data, dict):
            for key, value in section_data.items():
                if key not in current[section]:
                    continue
                old_val = current[section][key]
                new_val = _num(value, old_val)
                if _num(new_val, None) != _num(old_val, None):
                    changes.append((section, key, old_val, new_val))
    return changes


def apply_price_changes(config, changes):
    """Farqlarni konfiguratsiya nusxasiga qo'llaydi."""
    for section, key, _old, new_val in changes:
        if section == 'usd_rate':
            config['usd_rate'] = new_val
        else:
            config[section][key] = new_val
    return config


def record_price_change(user, changes):
    """Har bir farqni tarixga yozadi va foydalanuvchilarga xabar beradi."""
    if not changes:
        return 0

    for section, key, old_val, new_val in changes:
        PriceChangeLog.objects.create(
            changed_by=user, section=section, field_key=key,
            field_label=_price_label(section, key),
            old_value=_fmt_num(old_val), new_value=_fmt_num(new_val),
        )

    lines = [
        f"• {_price_label(section, key)}: {_fmt_num(old_val)} → {_fmt_num(new_val)}"
        for section, key, old_val, new_val in changes[:15]
    ]
    if len(changes) > 15:
        lines.append(f"… va yana {len(changes) - 15} ta narx o'zgardi")

    recipients = User.objects.count()
    MassNotification.objects.create(
        title="Kalkulyator narxlari yangilandi",
        message="Super administrator kalkulyator narxlarini o'zgartirdi:\n" + "\n".join(lines),
        target_audience='all', sent_by=user,
        recipients_count=recipients, is_sent=True,
    )
    return recipients


class CommandCenterView(APIView):
    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        now = timezone.now()
        today = now.date()
        online = User.objects.filter(is_online=True).count()
        sellers = User.objects.filter(profession='seller', is_online=True).count()
        workers = User.objects.filter(profession__in=['builder', 'repairman'], is_online=True).count()
        architects = User.objects.filter(profession='architect', is_online=True).count()
        today_listings = Property.objects.filter(created_at__date=today).count()
        today_rev = float(Payment.objects.filter(created_at__date=today, status='completed').aggregate(t=Sum('amount'))['t'] or 0)
        pending = Complaint.objects.filter(status='pending').count()
        recent_payments = Payment.objects.select_related('user').order_by('-created_at')[:10]
        payments_list = [{"id": p.id, "user": p.user.get_full_name() or p.user.username, "amount": str(p.amount), "method": p.get_method_display(), "status": p.status, "time": p.created_at.strftime('%H:%M')} for p in recent_payments]

        return Response({
            "online_users": online, "active_sellers": sellers,
            "active_workers": workers, "active_architects": architects,
            "today_listings": today_listings, "today_revenue": today_rev,
            "pending_complaints": pending,
            "server": {"cpu": random.randint(15, 65), "ram": random.randint(30, 80), "disk": random.randint(40, 70), "status": "online"},
            "recent_payments": payments_list,
        })


def _file_digest(field):
    """Fayl kontentining SHA1 xeshini hisoblaydi. Fayl mavjud bo'lmasa — None."""
    if not field:
        return None
    try:
        field.open('rb')
    except (FileNotFoundError, ValueError, OSError):
        return None
    try:
        digest = hashlib.sha1()
        for chunk in iter(lambda: field.read(65536), b''):
            digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None
    finally:
        try:
            field.close()
        except Exception:
            pass


def _detect_duplicate_images(limit=300):
    """Turli e'lonlarda bir xil (bir xil kontentli) rasmlarni topadi.

    Natija qisqa muddatga keshlanadi — rasm fayllarini har so'rovda qayta
    o'qib chiqmaslik uchun."""
    cache_key = 'ai:dup_images:v1'
    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    from apps.properties.models import PropertyImage
    images = (
        PropertyImage.objects
        .select_related('property', 'property__owner')
        .order_by('-id')[:limit]
    )

    groups = {}
    for img in images:
        digest = _file_digest(img.image)
        if not digest:
            continue
        groups.setdefault(digest, []).append(img)

    result = []
    for digest, items in groups.items():
        property_ids = {item.property_id for item in items}
        if len(property_ids) < 2:
            continue
        result.append({
            'hash': digest[:12],
            'count': len(property_ids),
            'properties': [
                {
                    'id': item.property_id,
                    'title': item.property.title,
                    'owner': item.property.owner.get_full_name() if item.property.owner else '',
                }
                for item in items[:10]
            ],
        })
    result = sorted(result, key=lambda g: g['count'], reverse=True)[:20]
    cache.set(cache_key, result, 600)
    return result


class AIMonitoringView(APIView):
    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        # Soxta e'lonlar: narxi 0 yoki rasm yo'q
        fake_props = Property.objects.select_related('owner').filter(
            Q(price__lte=100) | Q(images__isnull=True)
        ).distinct()[:20]
        fake_list = [{"id": p.id, "title": p.title, "price": str(p.price), "reason": "Juda past narx" if p.price <= 100 else "Rasm yo'q", "owner": p.owner.get_full_name()} for p in fake_props]

        # Shubhali foydalanuvchilar: yangi + ko'p e'lon
        week_ago = timezone.now() - timedelta(days=7)
        suspicious = User.objects.filter(date_joined__gte=week_ago).annotate(pc=Count('properties')).filter(pc__gte=5)
        sus_list = [{"id": u.id, "name": u.get_full_name(), "joined": u.date_joined.strftime('%Y-%m-%d'), "listings": u.pc} for u in suspicious[:10]]

        # G'ayrioddiy narxlar (Decimal * float xatosini oldini olish uchun float'ga o'giramiz)
        avg_price = float(Property.objects.filter(status='active').aggregate(a=Avg('price'))['a'] or 0)
        if avg_price > 0:
            unusual = Property.objects.select_related('owner').filter(Q(price__gt=avg_price * 5) | Q(price__lt=avg_price * 0.05), status='active')[:10]
        else:
            unusual = Property.objects.none()
        unusual_list = [{"id": p.id, "title": p.title, "price": str(p.price), "avg": str(round(avg_price)), "owner": p.owner.get_full_name()} for p in unusual]

        duplicate_list = _detect_duplicate_images()

        return Response({
            "fake_listings": fake_list, "fake_count": len(fake_list),
            "suspicious_users": sus_list, "suspicious_count": len(sus_list),
            "unusual_prices": unusual_list, "unusual_count": len(unusual_list),
            "duplicate_images": duplicate_list, "duplicate_count": len(duplicate_list),
            "total_alerts": len(fake_list) + len(sus_list) + len(unusual_list) + len(duplicate_list),
        })


class AIMonitoringAnalyzeView(APIView):
    """Bitta e'lonni AI orqali soxtalik belgilari bo'yicha baholaydi — super admin."""
    permission_classes = [IsSuperAdminOnly]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'ai_analyze'

    def post(self, request):
        from apps.ai import services as ai_services

        property_id = request.data.get('property_id')
        if not property_id:
            return Response({'error': "property_id majburiy."}, status=status.HTTP_400_BAD_REQUEST)

        prop = (
            Property.objects
            .select_related('owner')
            .prefetch_related('images')
            .filter(pk=property_id)
            .first()
        )
        if not prop:
            return Response({'error': "E'lon topilmadi."}, status=status.HTTP_404_NOT_FOUND)

        if not ai_services.is_configured():
            return Response(
                {'error': "AI xizmati sozlanmagan.", 'code': 'ai_not_configured'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        owner = prop.owner
        owner_listings = Property.objects.filter(owner=owner).count() if owner else 0
        details = {
            'title': prop.title,
            'property_type': prop.get_property_type_display(),
            'price': str(prop.price),
            'location': prop.location,
            'area': prop.area,
            'rooms': prop.bedrooms,
            'description': (prop.description or '')[:1500],
            'images_count': prop.images.count(),
            'has_video': bool(prop.video_url or prop.video_file),
            'status': prop.status,
            'created_at': prop.created_at.strftime('%Y-%m-%d') if prop.created_at else '',
            'owner': {
                'name': owner.get_full_name() if owner else '',
                'is_verified': bool(getattr(owner, 'is_verified', False)),
                'account_age_days': (timezone.now() - owner.date_joined).days if owner else None,
                'listings_count': owner_listings,
            },
        }

        try:
            result = ai_services.analyze_listing(details)
        except ai_services.AIError as exc:
            return Response(
                {'error': str(exc), 'code': 'ai_error'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response({'property_id': prop.id, 'title': prop.title, **result})


class RevenueCenterView(APIView):
    """Daromad markazi: kunlik (30 kun), haftalik (12 hafta), oylik (12 oy) va jamlanma tushumlar."""
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        now = timezone.now()
        today = now.date()
        completed = Payment.objects.filter(status='completed')

        def _sum(qs):
            return float(qs.aggregate(t=Sum('amount'))['t'] or 0)

        # Kunlik: oxirgi 30 kun
        daily = []
        for i in range(29, -1, -1):
            day = today - timedelta(days=i)
            daily.append({
                "date": day.strftime('%d.%m'),
                "amount": _sum(completed.filter(created_at__date=day)),
            })

        # Haftalik: oxirgi 12 hafta (dushanbadan boshlanadi)
        weekly = []
        for i in range(11, -1, -1):
            week_start = today - timedelta(days=today.weekday() + 7 * i)
            week_end = week_start + timedelta(days=6)
            weekly.append({
                "week": f"{week_start.strftime('%d.%m')}-{week_end.strftime('%d.%m')}",
                "amount": _sum(completed.filter(
                    created_at__date__gte=week_start,
                    created_at__date__lte=week_end,
                )),
            })

        # Oylik: oxirgi 12 oy
        monthly = []
        for i in range(11, -1, -1):
            year = today.year
            month = today.month - i
            while month <= 0:
                month += 12
                year -= 1
            monthly.append({
                "month": f"{year}-{month:02d}",
                "amount": _sum(completed.filter(created_at__year=year, created_at__month=month)),
            })

        week_start_this = today - timedelta(days=today.weekday())
        totals = {
            "today": _sum(completed.filter(created_at__date=today)),
            "week": _sum(completed.filter(created_at__date__gte=week_start_this)),
            "month": _sum(completed.filter(created_at__year=today.year, created_at__month=today.month)),
            "all_time": _sum(completed),
        }

        return Response({
            "daily": daily,
            "weekly": weekly,
            "monthly": monthly,
            "totals": totals,
        })


class RegionStatsView(APIView):
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        regions = [
            {"name": "Toshkent shahri", "lat": 41.2995, "lng": 69.2401, "code": "tosh_sh"},
            {"name": "Toshkent viloyati", "lat": 41.3167, "lng": 69.3167, "code": "tosh_v"},
            {"name": "Samarqand", "lat": 39.6542, "lng": 66.9597, "code": "samar"},
            {"name": "Buxoro", "lat": 39.7681, "lng": 64.4556, "code": "buxoro"},
            {"name": "Andijon", "lat": 40.7821, "lng": 72.3442, "code": "andijon"},
            {"name": "Farg'ona", "lat": 40.3834, "lng": 71.7870, "code": "fargona"},
            {"name": "Namangan", "lat": 40.9983, "lng": 71.6726, "code": "namangan"},
            {"name": "Qashqadaryo", "lat": 38.8628, "lng": 65.8003, "code": "qashqa"},
            {"name": "Surxondaryo", "lat": 37.9319, "lng": 67.5644, "code": "surxon"},
            {"name": "Jizzax", "lat": 40.1158, "lng": 67.8422, "code": "jizzax"},
            {"name": "Sirdaryo", "lat": 40.8386, "lng": 68.6653, "code": "sirdaryo"},
            {"name": "Xorazm", "lat": 41.5513, "lng": 60.6318, "code": "xorazm"},
            {"name": "Navoiy", "lat": 40.1003, "lng": 65.3792, "code": "navoiy"},
            {"name": "Qoraqalpog'iston", "lat": 42.4600, "lng": 59.6000, "code": "qoraq"},
        ]
        # Har bir hudud uchun alohida so'rov yubormaslik uchun barcha
        # ma'lumotlarni 3 ta so'rovda oldindan yig'amiz, keyin Python'da
        # hududlarga taqsimlaymiz (70 so'rov -> 3 so'rov).
        all_props = list(Property.objects.values_list('location', 'status', 'price'))
        all_workers = list(User.objects.filter(
            profession__in=['builder', 'repairman']
        ).values_list('bio', flat=True))
        all_material_locations = list(
            Material.objects.values_list('store__location', flat=True)
        )

        for r in regions:
            key = r['name'][:4]
            props = [p for p in all_props if key in (p[0] or '')]
            r['houses_sold'] = sum(1 for p in props if p[1] == 'sold')
            r['active_listings'] = sum(1 for p in props if p[1] == 'active')
            prices = [float(p[2]) for p in props if p[2] is not None]
            r['avg_price'] = (sum(prices) / len(prices)) if prices else 0.0
            r['workers_count'] = sum(1 for bio in all_workers if key in (bio or ''))
            r['materials_count'] = sum(
                1 for loc in all_material_locations if key in (loc or '')
            )
        return Response(regions)


class BusinessAnalyticsView(APIView):
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        # Top sotuvchilar
        top_sellers = User.objects.filter(profession='seller').annotate(
            total_sales=Count('properties', filter=Q(properties__status='sold')),
            total_revenue=Sum('payments__amount', filter=Q(payments__status='completed'))
        ).order_by('-total_sales')[:10]
        sellers_list = [{"id": u.id, "name": u.get_full_name() or u.username, "sales": u.total_sales, "revenue": float(u.total_revenue or 0), "rating": u.rating, "verified": u.is_verified} for u in top_sellers]

        # Top ustalar
        top_workers = User.objects.filter(profession__in=['builder', 'repairman']).order_by('-rating')[:10]
        workers_list = [{"id": u.id, "name": u.get_full_name() or u.username, "profession": u.get_profession_display(), "rating": u.rating, "rating_count": u.rating_count, "verified": u.is_verified} for u in top_workers]

        # Top arxitektorlar
        top_architects = User.objects.filter(profession='architect').order_by('-rating')[:10]
        arch_list = [{"id": u.id, "name": u.get_full_name() or u.username, "rating": u.rating, "rating_count": u.rating_count, "verified": u.is_verified} for u in top_architects]

        # Top materiallar
        top_materials = Material.objects.select_related('store').order_by('-quantity')[:10]
        mat_list = [{"id": m.id, "name": m.name, "category": m.get_category_display(), "price": str(m.price), "quantity": m.quantity, "store": m.store.name} for m in top_materials]

        return Response({
            "top_sellers": sellers_list, "top_workers": workers_list,
            "top_architects": arch_list, "top_materials": mat_list,
        })


class RevenueCenterView(APIView):
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        now = timezone.now()
        today = now.date()

        # Oxirgi ~13 oy uchun to'lovlarni bir marta yuklab, barcha davrlar
        # (kunlik/haftalik/oylik/jami) bo'yicha Python'da taqsimlaymiz.
        # Ilgari bu 54 ta so'rov edi — endi 2 ta so'rov.
        window_start = today - timedelta(days=400)
        rows = list(
            Payment.objects.filter(status='completed', created_at__date__gte=window_start)
            .values('created_at', 'amount')
        )
        all_time = float(
            Payment.objects.filter(status='completed').aggregate(t=Sum('amount'))['t'] or 0
        )

        def _amt(row):
            return float(row['amount'] or 0)

        # Kunlik (oxirgi 30 kun)
        daily = []
        for i in range(29, -1, -1):
            d = today - timedelta(days=i)
            amt = sum(_amt(r) for r in rows if r['created_at'].date() == d)
            daily.append({"date": d.strftime('%d.%m'), "amount": amt})

        # Haftalik (oxirgi 12 hafta)
        weekly = []
        for i in range(11, -1, -1):
            start = today - timedelta(weeks=i + 1)
            end = today - timedelta(weeks=i)
            amt = sum(_amt(r) for r in rows if start <= r['created_at'].date() < end)
            weekly.append({"week": f"H{12 - i}", "amount": amt})

        # Oylik (oxirgi 12 oy)
        months_uz = ['Yan', 'Fev', 'Mar', 'Apr', 'May', 'Iyn', 'Iyl', 'Avg', 'Sen', 'Okt', 'Noy', 'Dek']
        monthly = []
        for i in range(11, -1, -1):
            m = now.month - i
            y = now.year
            while m <= 0:
                m += 12
                y -= 1
            amt = sum(_amt(r) for r in rows if r['created_at'].year == y and r['created_at'].month == m)
            monthly.append({"month": months_uz[m - 1], "amount": amt})

        today_rev = float(
            Payment.objects.filter(created_at__date=today, status='completed')
            .aggregate(t=Sum('amount'))['t'] or 0
        )
        week_rev = sum(_amt(r) for r in rows if r['created_at'].date() >= today - timedelta(days=7))
        month_rev = sum(_amt(r) for r in rows if r['created_at'].date() >= today - timedelta(days=30))

        return Response({
            "daily": daily, "weekly": weekly, "monthly": monthly,
            "totals": {"today": today_rev, "week": week_rev, "month": month_rev, "all_time": all_time}
        })


class VerifiedCenterView(APIView):
    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        prof = request.query_params.get('profession', '')
        users = User.objects.filter(profession__in=['seller', 'builder', 'repairman', 'architect'])
        if prof:
            users = users.filter(profession=prof)
        data = [{"id": u.id, "name": u.get_full_name() or u.username, "profession": u.get_profession_display(), "profession_code": u.profession, "rating": u.rating, "is_verified": u.is_verified, "joined": u.date_joined.strftime('%Y-%m-%d')} for u in users.order_by('-rating')[:50]]
        return Response(data)

    def patch(self, request):
        uid = request.data.get('user_id')
        try:
            u = User.objects.get(id=uid)
        except User.DoesNotExist:
            return Response({"error": "Topilmadi"}, status=404)
        u.is_verified = not u.is_verified
        u.save(update_fields=['is_verified'])
        action = 'user_verified' if u.is_verified else 'user_unverified'
        log_action(request.user, action, 'user', u.id, u.get_full_name())
        return Response({"success": True, "is_verified": u.is_verified})


class MarketingCenterView(APIView):
    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        banners = Banner.objects.all()
        promos = PromoCode.objects.all()
        b_list = [{"id": b.id, "title": b.title, "position": b.get_position_display(), "is_active": b.is_active, "clicks": b.clicks, "views": b.views, "created_at": b.created_at.strftime('%Y-%m-%d')} for b in banners]
        p_list = [{"id": p.id, "code": p.code, "discount_percent": p.discount_percent, "max_uses": p.max_uses, "used_count": p.used_count, "is_active": p.is_active, "valid_until": p.valid_until.strftime('%Y-%m-%d') if p.valid_until else None} for p in promos]
        return Response({"banners": b_list, "promos": p_list})

    def post(self, request):
        t = request.data.get('type')
        if t == 'banner':
            Banner.objects.create(title=request.data.get('title', ''), description=request.data.get('description', ''), link=request.data.get('link', ''), position=request.data.get('position', 'hero'), created_by=request.user)
            log_action(request.user, 'banner_created', 'banner', details=request.data.get('title', ''))
        elif t == 'promo':
            v_until = request.data.get('valid_until')
            if not v_until or not str(v_until).strip():
                v_until = None
            PromoCode.objects.create(code=request.data.get('code', ''), discount_percent=int(request.data.get('discount_percent', 0)), max_uses=int(request.data.get('max_uses', 0)), valid_until=v_until, created_by=request.user)
            log_action(request.user, 'promo_created', 'promo', details=request.data.get('code', ''))
        return Response({"success": True})

    def delete(self, request):
        t = request.data.get('type') or request.query_params.get('type')
        oid = request.data.get('id') or request.query_params.get('id')
        if t == 'banner':
            Banner.objects.filter(id=oid).delete()
            log_action(request.user, 'banner_deleted', 'banner', oid)
        elif t == 'promo':
            PromoCode.objects.filter(id=oid).delete()
        return Response({"success": True})


class MassNotificationView(APIView):
    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        notifs = MassNotification.objects.all()[:50]
        data = [{"id": n.id, "title": n.title, "message": n.message, "audience": n.get_target_audience_display(), "audience_code": n.target_audience, "recipients": n.recipients_count, "sent_by": n.sent_by.get_full_name() if n.sent_by else '', "created_at": n.created_at.strftime('%Y-%m-%d %H:%M')} for n in notifs]
        return Response(data)

    def post(self, request):
        title = request.data.get('title', '')
        message = request.data.get('message', '')
        audience = request.data.get('audience', 'all')
        users = User.objects.all()
        mapping = {'sellers': 'seller', 'workers': 'builder', 'architects': 'architect', 'builders': 'builder', 'customers': 'customer'}
        if audience in mapping:
            users = users.filter(profession=mapping[audience])
        elif audience == 'verified':
            users = users.filter(is_verified=True)
        elif audience == 'admins':
            users = users.filter(Q(is_admin=True) | Q(is_super_admin=True))
        count = users.count()
        MassNotification.objects.create(title=title, message=message, target_audience=audience, sent_by=request.user, recipients_count=count, is_sent=True)
        log_action(request.user, 'notification_sent', details=f"{title} → {count} kishi")
        return Response({"success": True, "recipients_count": count})


class AuditLogView(APIView):
    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        logs = AuditLog.objects.select_related('user').all()
        action_filter = request.query_params.get('action', '')
        if action_filter:
            logs = logs.filter(action=action_filter)
        logs = logs[:100]
        data = [{"id": l.id, "user": l.user.get_full_name() if l.user else 'System', "action": l.action, "action_display": l.get_action_display(), "target_type": l.target_type, "target_id": l.target_id, "target_name": l.target_name, "details": l.details, "ip": l.ip_address or '', "time": l.created_at.strftime('%Y-%m-%d %H:%M:%S')} for l in logs]
        return Response(data)


class ConstructionProjectsView(APIView):
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        projects = (
            ConstructionProject.objects
            .select_related('architect', 'builder', 'material_seller', 'created_by')
            .annotate(workers_total=Count('workers'))
            .all()
        )
        data = []
        for p in projects:
            data.append({
                "id": p.id, "title": p.title, "description": p.description,
                "architect": p.architect.get_full_name() if p.architect else None,
                "builder": p.builder.get_full_name() if p.builder else None,
                "material_seller": p.material_seller.get_full_name() if p.material_seller else None,
                "workers_count": p.workers_total,
                "budget": str(p.budget), "spent": str(p.spent),
                "location": p.location, "status": p.status,
                "status_display": p.get_status_display(),
                "progress": p.progress,
                "start_date": str(p.start_date) if p.start_date else None,
                "end_date": str(p.end_date) if p.end_date else None,
                "created_at": p.created_at.strftime('%Y-%m-%d'),
            })
        return Response(data)

    def post(self, request):
        d = request.data
        project = ConstructionProject.objects.create(
            title=d.get('title', ''), description=d.get('description', ''),
            budget=d.get('budget', 0), location=d.get('location', ''),
            status=d.get('status', 'planning'), created_by=request.user
        )
        log_action(request.user, 'project_created', 'project', project.id, project.title)
        return Response({"success": True, "id": project.id})

    def patch(self, request):
        pid = request.data.get('id')
        try:
            p = ConstructionProject.objects.get(id=pid)
        except ConstructionProject.DoesNotExist:
            return Response({"error": "Topilmadi"}, status=404)
        for field in ['title', 'description', 'location', 'status', 'progress']:
            if field in request.data:
                setattr(p, field, request.data[field])
        if 'budget' in request.data:
            p.budget = request.data['budget']
        p.save()
        log_action(request.user, 'project_updated', 'project', p.id, p.title)
        return Response({"success": True})


class SecurityCenterView(APIView):
    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        logs = SecurityLog.objects.select_related('user').all()[:100]
        blocked = BlockedIP.objects.all()
        login_history = [{"id": l.id, "user": l.user.get_full_name() if l.user else 'Unknown', "event": l.get_event_type_display(), "event_type": l.event_type, "ip": l.ip_address or '', "device": l.device_info, "location": l.location, "time": l.created_at.strftime('%Y-%m-%d %H:%M')} for l in logs]
        blocked_list = [{"id": b.id, "ip": b.ip_address, "reason": b.reason, "blocked_by": b.blocked_by.get_full_name() if b.blocked_by else '', "time": b.created_at.strftime('%Y-%m-%d %H:%M')} for b in blocked]

        # Login ma'lumotlari (parollar HECH QACHON qaytarilmaydi — faqat xeshlangan holda saqlanadi)
        users = User.objects.select_related().order_by('-last_login')[:200]
        user_credentials = [{
            "id": u.id,
            "username": u.username,
            "email": u.email,
            "full_name": u.get_full_name() or u.username,
            "is_active": u.is_active,
            "is_staff": u.is_staff,
            "is_admin": bool(u.is_admin or u.is_staff or u.is_super_admin or u.is_superuser),
            "is_super_admin": bool(u.is_super_admin or u.is_superuser),
            "date_joined": u.date_joined.strftime('%Y-%m-%d %H:%M') if u.date_joined else '',
            "last_login": u.last_login.strftime('%Y-%m-%d %H:%M') if u.last_login else '',
            "password_algorithm": (u.password or '').split('$')[0] or 'unknown',
        } for u in users]

        return Response({
            "login_history": login_history,
            "blocked_ips": blocked_list,
            "user_credentials": user_credentials,
        })


class BlockIPView(APIView):
    permission_classes = [IsSuperAdminOnly]

    def post(self, request):
        ip = request.data.get('ip_address', '')
        reason = request.data.get('reason', '')
        if not ip:
            return Response({"error": "IP kerak"}, status=400)
        obj, created = BlockedIP.objects.get_or_create(ip_address=ip, defaults={"reason": reason, "blocked_by": request.user})
        if created:
            log_action(request.user, 'ip_blocked', 'ip', details=ip)
        invalidate_blocked_ips_cache()
        return Response({"success": True, "created": created})

    def delete(self, request):
        ip = request.data.get('ip_address', '') or request.query_params.get('ip_address', '')
        if ip:
            BlockedIP.objects.filter(ip_address=ip).delete()
            log_action(request.user, 'ip_unblocked', 'ip', details=ip)
        invalidate_blocked_ips_cache()
        return Response({"success": True})


def _generate_temp_password(length=14):
    """Xavfsiz (kriptografik tasodifiy) vaqtinchalik parol generatsiyasi."""
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    while True:
        pwd = ''.join(secrets.choice(alphabet) for _ in range(length))
        # Kamida bitta katta harf, kichik harf, raqam va belgi bo'lishini ta'minlash
        if (any(c.islower() for c in pwd) and any(c.isupper() for c in pwd)
                and any(c.isdigit() for c in pwd) and any(c in "!@#$%^&*" for c in pwd)):
            return pwd


class AdminPasswordChangeView(APIView):
    """Super Admin tomonidan parolni xavfsiz tiklash.

    - `new_password` berilsa — shu parol o'rnatiladi (kuchlilik tekshiriladi).
    - Berilmasa — kriptografik tasodifiy vaqtinchalik parol yaratiladi va
      FAQAT BIR MARTA javobda qaytariladi (bazada xesh ko'rinishida saqlanadi).
    """
    permission_classes = [IsSuperAdminOnly]

    def post(self, request):
        uid = request.data.get('user_id')
        new_pass = (request.data.get('new_password') or '').strip()
        generated = False

        try:
            u = User.objects.get(id=uid)
        except (User.DoesNotExist, ValueError, TypeError):
            return Response({"error": "Foydalanuvchi topilmadi"}, status=404)

        if not new_pass:
            new_pass = _generate_temp_password()
            generated = True
        else:
            from django.contrib.auth.password_validation import validate_password
            from django.core.exceptions import ValidationError as DjangoValidationError
            if len(new_pass) < 8:
                return Response({"error": "Parol kamida 8 ta belgi bo'lishi kerak"}, status=400)
            try:
                validate_password(new_pass, user=u)
            except DjangoValidationError as exc:
                return Response({"error": ' '.join(exc.messages)}, status=400)

        u.set_password(new_pass)
        u.save(update_fields=['password'])
        log_action(
            request.user, 'password_changed', 'user', u.id, u.get_full_name(),
            "Parol Super Admin tomonidan xavfsiz tiklandi"
            + (" (vaqtinchalik parol generatsiya qilindi)" if generated else ""),
            ip=get_client_ip(request),
        )
        log_security_event(
            u, 'password_reset', get_client_ip(request),
            details=f"Super Admin ({request.user.username}) tomonidan parol tiklandi",
        )

        payload = {"success": True, "message": "Parol muvaffaqiyatli tiklandi"}
        if generated:
            # Vaqtinchalik parol faqat bir marta ko'rsatiladi
            payload["temporary_password"] = new_pass
            payload["note"] = "Bu parol faqat bir marta ko'rsatiladi. Foydalanuvchiga xavfsiz kanal orqali yetkazing."
        return Response(payload)


class SiteSettingView(APIView):
    def get_permissions(self):
        if self.request.method in ['POST', 'PUT', 'PATCH']:
            return [IsAdminOrSuperAdmin()]
        from rest_framework.permissions import AllowAny
        return [AllowAny()]

    def get(self, request):
        from .models import SiteSetting
        s = SiteSetting.get_settings()
        return Response({
            "hero_badge": s.hero_badge,
            "hero_title": s.hero_title,
            "hero_subtitle": s.hero_subtitle,
            "announcement_text": s.announcement_text,
            "contact_email": s.contact_email,
            "contact_phone": s.contact_phone,
            "telegram_url": s.telegram_url,
            "instagram_url": s.instagram_url,
            "calculator": get_calculator_config(s.calculator),
            "updated_at": s.updated_at.strftime("%Y-%m-%d %H:%M") if s.updated_at else '',
        })

    def put(self, request):
        from .models import SiteSetting
        s = SiteSetting.get_settings()
        user = request.user
        is_super = bool(user.is_super_admin or user.is_superuser)

        # Narxlar (kalkulyator) faqat super administrator tomonidan boshqariladi.
        incoming = request.data.get('calculator')
        price_changes = []
        if isinstance(incoming, dict):
            price_changes = build_price_changes(get_calculator_config(s.calculator), incoming)
            if price_changes and not is_super:
                return Response(
                    {
                        "error": "Ruxsat etilmagan. Narxlarni faqat super administrator boshqaradi.",
                        "detail": "Ruxsat etilmagan.",
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

        if 'hero_badge' in request.data:
            s.hero_badge = request.data.get('hero_badge', '').strip()
        if 'hero_title' in request.data:
            s.hero_title = request.data.get('hero_title', '').strip()
        if 'hero_subtitle' in request.data:
            s.hero_subtitle = request.data.get('hero_subtitle', '').strip()
        if 'announcement_text' in request.data:
            s.announcement_text = request.data.get('announcement_text', '').strip()
        if 'contact_email' in request.data:
            s.contact_email = request.data.get('contact_email', '').strip()
        if 'contact_phone' in request.data:
            s.contact_phone = request.data.get('contact_phone', '').strip()
        if 'telegram_url' in request.data:
            s.telegram_url = request.data.get('telegram_url', '').strip()
        if 'instagram_url' in request.data:
            s.instagram_url = request.data.get('instagram_url', '').strip()

        if price_changes:
            s.calculator = apply_price_changes(get_calculator_config(s.calculator), price_changes)
        s.save()

        if price_changes:
            details = f"Kalkulyator narxlari yangilandi ({len(price_changes)} ta o'zgarish)"
        else:
            details = "Bosh sahifa matnlari yangilandi"
        log_action(user, 'settings_changed', 'setting', details=details)

        if price_changes:
            record_price_change(user, price_changes)

        return Response({
            "success": True,
            "message": "Bosh sahifa sozlamalari muvaffaqiyatli saqlandi",
            "price_changes": len(price_changes),
            "settings": {
                "hero_badge": s.hero_badge,
                "hero_title": s.hero_title,
                "hero_subtitle": s.hero_subtitle,
                "announcement_text": s.announcement_text,
                "contact_email": s.contact_email,
                "contact_phone": s.contact_phone,
                "telegram_url": s.telegram_url,
                "instagram_url": s.instagram_url,
                "calculator": get_calculator_config(s.calculator),
                "updated_at": s.updated_at.strftime("%Y-%m-%d %H:%M"),
            }
        })


class PriceHistoryView(APIView):
    """Narxlar o'zgarish tarixi — faqat super administrator uchun."""
    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        logs = PriceChangeLog.objects.select_related('changed_by').all()
        section = request.query_params.get('section', '')
        if section:
            logs = logs.filter(section=section)
        data = [{
            "id": l.id,
            "changed_by": (l.changed_by.get_full_name() or l.changed_by.username) if l.changed_by else 'System',
            "section": l.section,
            "field_key": l.field_key,
            "field_label": l.field_label or l.field_key,
            "old_value": l.old_value,
            "new_value": l.new_value,
            "created_at": l.created_at.strftime('%Y-%m-%d %H:%M:%S'),
        } for l in logs[:200]]
        return Response(data)


class NewsView(APIView):
    def get_permissions(self):
        if self.request.method in ['POST', 'PUT', 'PATCH', 'DELETE']:
            return [IsSuperAdminOnly()]
        from rest_framework.permissions import AllowAny
        return [AllowAny()]

    def get(self, request):
        from .models import News
        nid = request.query_params.get('id')
        if nid:
            try:
                n = News.objects.get(id=nid)
                n.views += 1
                n.save(update_fields=['views'])
                return Response({
                    "id": n.id, "title": n.title, "content": n.content,
                    "image": request.build_absolute_uri(n.image.url) if n.image else None,
                    "views": n.views, "created_at": n.created_at.strftime('%Y-%m-%d')
                })
            except News.DoesNotExist:
                return Response({"error": "Topilmadi"}, status=404)
        
        news = News.objects.filter(is_published=True)
        data = [{"id": n.id, "title": n.title, "content": n.content[:150] + "...", "image": request.build_absolute_uri(n.image.url) if n.image else None, "views": n.views, "created_at": n.created_at.strftime('%Y-%m-%d')} for n in news]
        return Response(data)

    def post(self, request):
        from .models import News
        n = News.objects.create(
            title=request.data.get('title', ''),
            content=request.data.get('content', ''),
            is_published=request.data.get('is_published', True)
        )
        if 'image' in request.FILES:
            n.image = request.FILES['image']
            n.save()
        log_action(request.user, 'other', 'news', n.id, n.title, "Yangilik qo'shildi")
        return Response({"success": True, "id": n.id})
    
    def delete(self, request):
        from .models import News
        nid = request.query_params.get('id')
        if nid:
            News.objects.filter(id=nid).delete()
            log_action(request.user, 'other', 'news', nid, details="Yangilik o'chirildi")
        return Response({"success": True})


class OnlineUsersView(APIView):
    """Hozir online bo'lgan foydalanuvchilar"""
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        from datetime import timedelta
        # So'nggi 5 daqiqada faol bo'lgan foydalanuvchilar
        five_min_ago = timezone.now() - timedelta(minutes=5)

        users = User.objects.all().order_by('-last_seen')[:100]
        data = []
        for u in users:
            data.append({
                "id":               u.id,
                "username":         u.username,
                "full_name":        f"{u.first_name} {u.last_name}".strip() or u.username,
                "first_name":       u.first_name,
                "last_name":        u.last_name,
                "avatar":           u.avatar.url if u.avatar else None,
                "profession":       u.profession,
                "profession_display": u.get_profession_display(),
                "is_verified":      u.is_verified,
                "is_admin":         u.is_admin,
                "is_super_admin":   u.is_super_admin,
                "is_online":        u.is_online,
                "last_seen":        u.last_seen.isoformat() if u.last_seen else None,
            })
        return Response(data)


DEFAULT_CALCULATOR_TEXTS = {
    "uz": {
        "page_badge": "Sodda & Keng Qamrovli Kalkulyator",
        "page_title": "Xarajatlarni Oson Hisoblang",
        "page_subtitle": "Kerakli yo'nalishni tanlang: Yangi uy qurish smetasi yoki mavjud uyni ta'mirlash (remont) xarajatlari.",
        "construction_title": "1. Uy Qurilishi",
        "construction_desc": "Poydevordan tomgacha: g'isht, sement, armatura, usta haqi va to'liq smeta.",
        "renovation_title": "2. Uyni Ta'mirlash (Remont)",
        "renovation_desc": "Kvartira yoki hovli remonti: pol, shift, devorlar, oboy, santexnika va usta haqi.",
        "preset_label": "Tayyor shablon:",
        "total_label": "Umumiy Smetasi",
        "construction_params_title": "Qurilish Parametrlari",
        "renovation_params_title": "Ta'mirlash Parametrlari",
        "area_label": "Umumiy maydon:",
        "floors_label": "Qavatlar soni",
        "wall_material_label": "Devor materiali",
        "finish_label": "Pardozlash holati",
        "roof_label": "Tom qoplamasi",
        "heating_label": "Isitish tizimi",
        "basement_label": "Yerto'la (Podval) qo'shish",
        "materials_title": "Materiallar ro'yxati",
        "breakdown_title": "Xarajatlar bo'linishi",
        "per_m2_label": "1 m² narxi",
        "materials_cost_label": "Materiallar",
        "labor_cost_label": "Ish haqi",
        "duration_label": "Taxminiy muddat",
        "days_suffix": "kun",
    },
    "ru": {
        "page_badge": "Простой и Полный Калькулятор",
        "page_title": "Легко рассчитайте расходы",
        "page_subtitle": "Выберите направление: смета на строительство нового дома или ремонт существующего.",
        "construction_title": "1. Строительство дома",
        "construction_desc": "От фундамента до крыши: кирпич, цемент, арматура, работа и полная смета.",
        "renovation_title": "2. Ремонт дома",
        "renovation_desc": "Ремонт квартиры или дома: пол, потолок, стены, обои, сантехника и работа.",
        "preset_label": "Готовые шаблоны:",
        "total_label": "Общая смета",
        "construction_params_title": "Параметры строительства",
        "renovation_params_title": "Параметры ремонта",
        "area_label": "Общая площадь:",
        "floors_label": "Количество этажей",
        "wall_material_label": "Материал стен",
        "finish_label": "Уровень отделки",
        "roof_label": "Кровельное покрытие",
        "heating_label": "Система отопления",
        "basement_label": "Добавить подвал",
        "materials_title": "Список материалов",
        "breakdown_title": "Разбивка расходов",
        "per_m2_label": "Цена за 1 м²",
        "materials_cost_label": "Материалы",
        "labor_cost_label": "Работа",
        "duration_label": "Примерный срок",
        "days_suffix": "дней",
    },
    "en": {
        "page_badge": "Simple & Comprehensive Calculator",
        "page_title": "Calculate Costs Easily",
        "page_subtitle": "Choose your direction: new home construction estimate or renovation costs.",
        "construction_title": "1. House Construction",
        "construction_desc": "From foundation to roof: brick, cement, rebar, labor and full estimate.",
        "renovation_title": "2. Home Renovation",
        "renovation_desc": "Apartment or house renovation: floor, ceiling, walls, wallpaper, plumbing and labor.",
        "preset_label": "Quick templates:",
        "total_label": "Total Estimate",
        "construction_params_title": "Construction Parameters",
        "renovation_params_title": "Renovation Parameters",
        "area_label": "Total area:",
        "floors_label": "Number of floors",
        "wall_material_label": "Wall material",
        "finish_label": "Finish level",
        "roof_label": "Roof covering",
        "heating_label": "Heating system",
        "basement_label": "Add basement",
        "materials_title": "Materials list",
        "breakdown_title": "Cost breakdown",
        "per_m2_label": "Price per 1 m²",
        "materials_cost_label": "Materials",
        "labor_cost_label": "Labor",
        "duration_label": "Estimated duration",
        "days_suffix": "days",
    },
}


class AIApiConfigView(APIView):
    """AI API kaliti va sozlamalarini boshqarish — faqat super admin."""
    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        from .models import AIApiConfig
        config = AIApiConfig.get_config()
        return Response({
            "api_key_masked": config.masked_key,
            "api_key_set": bool(config.api_key),
            "api_base_url": config.api_base_url,
            "api_model": config.api_model,
            "is_active": config.is_active,
            "total_credits": config.total_credits,
            "used_credits": config.used_credits,
            "remaining_credits": config.remaining_credits,
            "low_credit_threshold": config.low_credit_threshold,
            "credits_last_checked": config.credits_last_checked.isoformat() if config.credits_last_checked else None,
            "updated_at": config.updated_at.strftime('%Y-%m-%d %H:%M') if config.updated_at else '',
        })

    # Noto'g'ri URL'larni avtomatik tuzatish lug'ati
    KNOWN_URL_CORRECTIONS = {
        'platform.openai.com': 'https://api.openai.com/v1',
        'openai.com/api-keys': 'https://api.openai.com/v1',
        'openrouter.ai/settings': 'https://openrouter.ai/api/v1',
        'openrouter.ai/keys': 'https://openrouter.ai/api/v1',
        'openrouter.ai/settings/keys': 'https://openrouter.ai/api/v1',
        'console.groq.com': 'https://api.groq.com/openai/v1',
        'dashboard.cohere.com': 'https://api.cohere.ai/v1',
    }

    # Bu manzillar API endpoint emas — rad etish kerak
    INVALID_URL_PATTERNS = [
        'platform.openai.com/api-keys',
        'platform.openai.com/account',
        'platform.openai.com/settings',
        'openrouter.ai/settings/keys',
        'console.groq.com/keys',
    ]

    def _auto_correct_url(self, raw_url):
        """Foydalanuvchi noto'g'ri manzil kiritsa avtomatik tuzatadi."""
        url_lower = raw_url.lower().rstrip('/')
        for pattern, corrected in self.KNOWN_URL_CORRECTIONS.items():
            if pattern in url_lower:
                return corrected, True
        return raw_url.rstrip('/'), False

    @staticmethod
    def _is_safe_ai_base_url(url):
        """SSRF himoyasi: ichki tarmoq va maxsus manzillarni rad etadi."""
        try:
            parsed = urlparse(url)
        except ValueError:
            return False
        # Faqat http/https ruxsat etiladi
        if parsed.scheme not in ('http', 'https'):
            return False
        host = parsed.hostname
        if not host:
            return False

        def _blocked(ip_str):
            try:
                ip = ipaddress.ip_address(ip_str)
            except ValueError:
                return False
            return (
                ip.is_private or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_multicast or ip.is_unspecified
            )

        # Host to'g'ridan-to'g'ri IP bo'lsa — darhol tekshiramiz
        try:
            ipaddress.ip_address(host)
            return not _blocked(host)
        except ValueError:
            pass

        # Hostname bo'lsa — DNS orqali olingan barcha IP'larni tekshiramiz
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror:
            return False
        for info in infos:
            if _blocked(info[4][0]):
                return False
        return True

    def put(self, request):
        from .models import AIApiConfig
        config = AIApiConfig.get_config()
        data = request.data

        if 'api_key' in data:
            key = str(data['api_key'] or '').strip()
            if key and len(key) < 10:
                return Response(
                    {"error": "API kaliti juda qisqa (kamida 10 ta belgi)"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            config.api_key = key

        url_was_corrected = False
        if 'api_base_url' in data:
            base_url = str(data['api_base_url'] or '').strip().rstrip('/')
            if base_url and not (base_url.startswith('https://') or base_url.startswith('http://')):
                return Response(
                    {"error": "API server manzili http:// yoki https:// bilan boshlanishi kerak"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            # SSRF himoyasi: ichki tarmoq yoki metadata manzillarini rad etamiz
            if base_url and not self._is_safe_ai_base_url(base_url):
                return Response(
                    {"error": "API server manzili xavfsiz emas (ichki tarmoq yoki maxsus manzillar taqiqlangan)"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            # Noto'g'ri URL'ni avtomatik tuzatish
            if base_url:
                base_url, url_was_corrected = self._auto_correct_url(base_url)
            config.api_base_url = base_url
        if 'api_model' in data:
            config.api_model = str(data['api_model'] or '').strip()
        if 'is_active' in data:
            config.is_active = bool(data['is_active'])
        if 'low_credit_threshold' in data:
            try:
                config.low_credit_threshold = max(0.0, float(data['low_credit_threshold']))
            except (TypeError, ValueError):
                pass

        config.updated_by = request.user
        config.save()

        from django.conf import settings as django_settings
        if config.api_key and config.is_active:
            django_settings.AI_API_KEY = config.api_key
            django_settings.AI_API_BASE = config.api_base_url or django_settings.AI_API_BASE
            django_settings.AI_MODEL = config.api_model or django_settings.AI_MODEL
            django_settings.AI_ENABLED = True
        elif not config.api_key or not config.is_active:
            django_settings.AI_ENABLED = False

        log_action(
            request.user, 'settings_changed', 'ai_config',
            details=f"AI API sozlamalari yangilandi (model: {config.api_model}, active: {config.is_active})",
            ip=get_client_ip(request),
        )

        msg = "AI API sozlamalari muvaffaqiyatli saqlandi"
        if url_was_corrected:
            msg += f" (URL avtomatik tuzatildi: {config.api_base_url})"

        return Response({
            "success": True,
            "message": msg,
            "api_key_masked": config.masked_key,
            "api_key_set": bool(config.api_key),
            "api_base_url": config.api_base_url,
            "api_model": config.api_model,
            "is_active": config.is_active,
            "low_credit_threshold": config.low_credit_threshold,
            "url_corrected": url_was_corrected,
        })


class AITestView(APIView):
    """API kalitini test qilish — faqat super admin. Oddiy so'rov yuborib javob kelganini tekshiradi."""
    permission_classes = [IsSuperAdminOnly]

    def post(self, request):
        import json as _json
        import urllib.request
        import urllib.error
        from .models import AIApiConfig

        config = AIApiConfig.get_config()
        if not config.api_key:
            return Response(
                {"success": False, "error": "API kaliti kiritilmagan"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        api_base = (config.api_base_url or 'https://api.openai.com/v1').rstrip('/')
        model = config.api_model or 'deepseek/deepseek-chat:free'

        payload = _json.dumps({
            "model": model,
            "messages": [
                {"role": "system", "content": "Salom de."},
                {"role": "user", "content": "Salom!"},
            ],
            "max_tokens": 50,
            "temperature": 0.5,
            "stream": False,
        }).encode('utf-8')

        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {config.api_key}',
        }
        if 'openrouter' in api_base.lower():
            headers['HTTP-Referer'] = 'https://meninguyim.uz'
            headers['X-Title'] = 'Mening Uyim'

        try:
            req = urllib.request.Request(
                f"{api_base}/chat/completions",
                data=payload,
                headers=headers,
                method='POST',
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                result = _json.loads(resp.read().decode('utf-8'))
                choices = result.get('choices', [])
                reply = ''
                if choices:
                    reply = (choices[0].get('message') or {}).get('content', '')
                model_used = result.get('model', model)
                return Response({
                    "success": True,
                    "message": "API muvaffaqiyatli ishlayapti!",
                    "reply": reply.strip()[:200],
                    "model": model_used,
                })
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode('utf-8', 'ignore')[:500]
            try:
                detail_json = _json.loads(detail)
                err_msg = detail_json.get('error', {}).get('message', detail[:200])
            except (ValueError, AttributeError):
                err_msg = detail[:200]
            return Response({
                "success": False,
                "error": f"API {exc.code} xatosi: {err_msg}",
                "code": exc.code,
            })
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return Response({
                "success": False,
                "error": f"Ulanib bo'lmadi: {str(exc)[:200]}",
            })


class AICreditCheckView(APIView):
    """AI API kreditlarini real vaqtda tekshirish — faqat super admin."""
    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        from .models import AIApiConfig
        import json as _json
        import urllib.request
        import urllib.error

        config = AIApiConfig.get_config()
        if not config.api_key:
            return Response(
                {"error": "API kaliti sozlanmagan", "credits": None},
                status=status.HTTP_400_BAD_REQUEST,
            )

        credits_data = {
            "total_credits": config.total_credits,
            "used_credits": config.used_credits,
            "remaining_credits": config.remaining_credits,
            "low_credit_threshold": config.low_credit_threshold,
            "is_low": config.remaining_credits <= config.low_credit_threshold and config.total_credits > 0,
            "is_free_tier": config.total_credits == 0,
            "last_checked": config.credits_last_checked.isoformat() if config.credits_last_checked else None,
        }

        if 'openrouter' in (config.api_base_url or '').lower():
            try:
                req = urllib.request.Request(
                    'https://openrouter.ai/api/v1/auth/key',
                    headers={
                        'Authorization': f'Bearer {config.api_key}',
                        'Content-Type': 'application/json',
                    },
                    method='GET',
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    result = _json.loads(resp.read().decode('utf-8'))
                    data_obj = result.get('data', {})
                    limit = float(data_obj.get('limit') or 0)
                    usage = float(data_obj.get('usage') or 0)
                    limit_remaining = data_obj.get('limit_remaining')
                    if limit_remaining is not None:
                        remaining = max(0.0, float(limit_remaining))
                    else:
                        remaining = max(0.0, limit - usage) if limit > 0 else 0.0
                    is_free_tier = bool(data_obj.get('is_free_tier', limit == 0))

                    config.total_credits = limit
                    config.used_credits = usage
                    config.remaining_credits = remaining
                    config.credits_last_checked = timezone.now()
                    config.save(update_fields=[
                        'total_credits', 'used_credits', 'remaining_credits', 'credits_last_checked'
                    ])

                    credits_data = {
                        "total_credits": limit,
                        "used_credits": usage,
                        "remaining_credits": remaining,
                        "low_credit_threshold": config.low_credit_threshold,
                        "is_low": (not is_free_tier) and remaining <= config.low_credit_threshold,
                        "is_free_tier": is_free_tier,
                        "last_checked": config.credits_last_checked.isoformat(),
                        "label": data_obj.get('label', ''),
                        "rate_limit": data_obj.get('rate_limit', {}),
                    }
            except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError) as exc:
                credits_data["error"] = f"Kredit tekshirishda xatolik: {str(exc)[:200]}"

        return Response(credits_data)


class CalculatorTextsView(APIView):
    """Kalkulyator sahifasi matnlarini boshqarish (barcha tillar uchun)."""

    def get_permissions(self):
        if self.request.method in ['PUT', 'POST']:
            return [IsSuperAdminOnly()]
        from rest_framework.permissions import AllowAny
        return [AllowAny()]

    def get(self, request):
        from .models import AIApiConfig
        config = AIApiConfig.get_config()
        lang = request.query_params.get('lang', 'uz')
        saved_texts = config.calculator_texts if isinstance(config.calculator_texts, dict) else {}

        base_default = DEFAULT_CALCULATOR_TEXTS.get(lang, DEFAULT_CALCULATOR_TEXTS['uz'])
        lang_saved = saved_texts.get(lang, {}) if isinstance(saved_texts.get(lang), dict) else {}
        merged = {**base_default, **lang_saved}

        all_langs = sorted(set(list(DEFAULT_CALCULATOR_TEXTS.keys()) + list(saved_texts.keys())))
        all_texts = {}
        for k in all_langs:
            d_k = DEFAULT_CALCULATOR_TEXTS.get(k, DEFAULT_CALCULATOR_TEXTS['uz'])
            s_k = saved_texts.get(k, {}) if isinstance(saved_texts.get(k), dict) else {}
            all_texts[k] = {**d_k, **s_k}

        return Response({
            "texts": merged,
            "lang": lang,
            "available_langs": all_langs,
            "all_texts": all_texts,
        })

    def put(self, request):
        from .models import AIApiConfig
        config = AIApiConfig.get_config()
        lang = str(request.data.get('lang', 'uz')).strip().lower()[:10]
        texts = request.data.get('texts', {})
        if not lang:
            return Response({"error": "Til kodi ko'rsatilmagan"}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(texts, dict):
            return Response({"error": "texts maydoniga dict kerak"}, status=status.HTTP_400_BAD_REQUEST)

        cleaned = {str(k): str(v) for k, v in texts.items()}
        saved = dict(config.calculator_texts) if isinstance(config.calculator_texts, dict) else {}
        saved[lang] = cleaned
        config.calculator_texts = saved
        config.updated_by = request.user
        config.save()

        log_action(
            request.user, 'settings_changed', 'calculator_texts',
            details=f"Kalkulyator matnlari yangilandi (til: {lang})",
            ip=get_client_ip(request),
        )
        return Response({
            "success": True,
            "message": f"Kalkulyator matnlari ({lang}) saqlandi",
            "texts": cleaned,
            "lang": lang,
        })
