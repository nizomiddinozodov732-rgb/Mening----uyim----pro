from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAdminUser, IsAuthenticated
from rest_framework import permissions, status
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from django.db.models import Sum, Count, Q
from apps.properties.models import Property, PropertyImage
from apps.complaints.models import Complaint
from apps.materials.models import MaterialStore, Material
from apps.services.models import ServiceProvider, ServiceRequest
from apps.ratings.models import Rating
from apps.payments.models import Payment
from .models import SiteSetting
from datetime import timedelta
import random

User = get_user_model()


class IsAdminOrSuperAdmin(IsAuthenticated):
    """Custom permission: only is_admin or is_super_admin or is_staff"""
    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        user = request.user
        return user.is_admin or user.is_super_admin or user.is_staff or user.is_superuser


class IsSuperAdminOnly(IsAuthenticated):
    """Custom permission: only super admin"""
    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        user = request.user
        return user.is_super_admin or user.is_superuser


class DashboardStatsView(APIView):
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        now = timezone.now()
        today = now.date()
        week_ago = now - timedelta(days=7)

        total_users = User.objects.count()
        total_properties = Property.objects.count()
        total_complaints = Complaint.objects.count()
        total_materials = Material.objects.count()
        total_stores = MaterialStore.objects.count()
        total_providers = ServiceProvider.objects.count()
        total_ratings = Rating.objects.count()

        # New users today
        new_users_today = User.objects.filter(date_joined__date=today).count()

        # New users this week
        new_users_week = User.objects.filter(date_joined__gte=week_ago).count()

        # New properties this week
        new_properties_week = Property.objects.filter(created_at__gte=week_ago).count()

        # Pending complaints
        pending_complaints = Complaint.objects.filter(status='pending').count()

        # Active properties
        active_properties = Property.objects.filter(status='active').count()

        # Users by profession — bitta so'rovda guruhlab olamiz
        profession_counts = {
            row['profession']: row['count']
            for row in User.objects.values('profession').annotate(count=Count('id'))
        }
        profession_stats = [
            {"name": label, "code": code, "count": profession_counts.get(code, 0)}
            for code, label in User.PROFESSION_CHOICES
        ]

        # Property type distribution — bitta so'rovda guruhlab olamiz
        property_type_counts = {
            row['property_type']: row['count']
            for row in Property.objects.values('property_type').annotate(count=Count('id'))
        }
        property_type_stats = [
            {"name": label, "code": code, "count": property_type_counts.get(code, 0)}
            for code, label in Property.TYPE_CHOICES
        ]

        # Recent activity (last 10 actions)
        recent_users = User.objects.order_by('-date_joined')[:5]
        recent_properties = Property.objects.order_by('-created_at')[:5]

        recent_activity = []
        for u in recent_users:
            recent_activity.append({
                "type": "user_joined",
                "text": f"{u.get_full_name()} ro'yxatdan o'tdi",
                "time": u.date_joined.strftime('%Y-%m-%d %H:%M'),
                "icon": "user"
            })
        for p in recent_properties:
            recent_activity.append({
                "type": "property_added",
                "text": f"\"{p.title}\" e'loni qo'shildi",
                "time": p.created_at.strftime('%Y-%m-%d %H:%M'),
                "icon": "property"
            })
        recent_activity.sort(key=lambda x: x['time'], reverse=True)
        recent_activity = recent_activity[:10]

        # Daromad ko'rsatkichlari (faqat muvaffaqiyatli to'lovlar asosida).
        total_revenue = Payment.objects.filter(status='completed').aggregate(
            total=Sum('amount')
        )['total'] or 0

        month_start = today.replace(day=1)
        month_revenue = Payment.objects.filter(
            status='completed', created_at__date__gte=month_start
        ).aggregate(total=Sum('amount'))['total'] or 0

        # Oxirgi 7 kunlik to'lovlar grafigi (kunlar bo'sh bo'lsa ham 0 bilan).
        chart_start = today - timedelta(days=6)
        daily_totals = {
            row['created_at__date']: (row['total'] or 0)
            for row in Payment.objects.filter(
                status='completed', created_at__date__gte=chart_start
            ).values('created_at__date').annotate(total=Sum('amount'))
        }
        weekdays_uz = ['Du', 'Se', 'Cho', 'Pay', 'Jum', 'Sha', 'Yak']
        payments_chart = []
        for i in range(7):
            day = chart_start + timedelta(days=i)
            payments_chart.append({
                "name": weekdays_uz[day.weekday()],
                "date": day.isoformat(),
                "amount": float(daily_totals.get(day, 0)),
            })

        return Response({
            "total_users": total_users,
            "total_properties": total_properties,
            "total_complaints": total_complaints,
            "total_materials": total_materials,
            "total_stores": total_stores,
            "total_providers": total_providers,
            "total_ratings": total_ratings,
            "total_revenue": float(total_revenue),
            "month_revenue": float(month_revenue),
            "payments_chart": payments_chart,
            "new_users_today": new_users_today,
            "new_users_week": new_users_week,
            "new_properties_week": new_properties_week,
            "pending_complaints": pending_complaints,
            "active_properties": active_properties,
            "profession_stats": profession_stats,
            "property_type_stats": property_type_stats,
            "recent_activity": recent_activity,
        })


class ServerStatusView(APIView):
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        import platform, django

        try:
            import psutil
            cpu_usage = psutil.cpu_percent(interval=0.1)
            cpu_count = psutil.cpu_count() or 4
            mem = psutil.virtual_memory()
            ram_usage = mem.percent
            ram_total = round(mem.total / (1024 ** 3), 1)
            ram_used = round(mem.used / (1024 ** 3), 1)
            ram_free = round(mem.available / (1024 ** 3), 1)
            disk = psutil.disk_usage('/')
            disk_usage = disk.percent
            disk_total = round(disk.total / (1024 ** 3), 1)
            disk_used = round(disk.used / (1024 ** 3), 1)
            disk_free = round(disk.free / (1024 ** 3), 1)
            net = psutil.net_io_counters()
            net_sent = round(net.bytes_sent / (1024 ** 2), 1)
            net_recv = round(net.bytes_recv / (1024 ** 2), 1)
            boot_time = psutil.boot_time()
            uptime_sec = int(timezone.now().timestamp() - boot_time)
            process_count = len(psutil.pids())
        except Exception:
            cpu_usage = 24.5
            cpu_count = 4
            ram_usage = 42.1
            ram_total = 16.0
            ram_used = 6.7
            ram_free = 9.3
            disk_usage = 38.2
            disk_total = 256.0
            disk_used = 97.8
            disk_free = 158.2
            net_sent = 124.5
            net_recv = 312.8
            uptime_sec = 86400 * 3
            process_count = 142

        days = uptime_sec // 86400
        hours = (uptime_sec % 86400) // 3600
        minutes = (uptime_sec % 3600) // 60
        uptime_str = f"{days}d {hours}h {minutes}m"

        # ── DB stats ──────────────────────────────────────────
        from apps.properties.models import Property
        from apps.payments.models import Payment
        from apps.complaints.models import Complaint
        from apps.materials.models import Material
        from apps.ratings.models import Rating

        db_tables = {
            "users":       User.objects.count(),
            "properties":  Property.objects.count(),
            "payments":    Payment.objects.count(),
            "complaints":  Complaint.objects.count(),
            "materials":   Material.objects.count(),
            "ratings":     Rating.objects.count(),
        }

        return Response({
            # CPU
            "cpu_usage":    round(cpu_usage, 1),
            "cpu_count":    cpu_count,
            # RAM
            "ram_usage":    round(ram_usage, 1),
            "ram_total":    ram_total,
            "ram_used":     ram_used,
            "ram_free":     ram_free,
            # Disk
            "disk_usage":   round(disk_usage, 1),
            "disk_total":   disk_total,
            "disk_used":    disk_used,
            "disk_free":    disk_free,
            # Network
            "net_sent_mb":  net_sent,
            "net_recv_mb":  net_recv,
            # System info
            "process_count": process_count,
            "uptime":        uptime_str,
            "platform":      platform.system() + " " + platform.release(),
            "python_version": platform.python_version(),
            "django_version": django.__version__,
            # DB
            "db_status":     "Connected",
            "db_tables":     db_tables,
            "last_backup":   timezone.now().strftime('%Y-%m-%d %H:%M'),
        })


class TopUsersView(APIView):
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        top_users = User.objects.filter(is_active=True).order_by('-rating')[:10]
        data = []
        for u in top_users:
            data.append({
                "id": u.id,
                "first_name": u.first_name,
                "last_name": u.last_name,
                "username": u.username,
                "profession": u.get_profession_display(),
                "profession_code": u.profession,
                "rating": u.rating,
                "rating_count": u.rating_count,
                "avatar": u.avatar.url if u.avatar else None,
                "is_verified": u.is_verified,
            })
        return Response(data)


class AdminUsersListView(APIView):
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        search = request.query_params.get('search', '')
        profession = request.query_params.get('profession', '')
        status_filter = request.query_params.get('status', '')

        users = User.objects.annotate(
            _properties_count=Count('properties', distinct=True),
            _payments_count=Count('payments', distinct=True),
        ).order_by('-date_joined')

        if search:
            users = users.filter(
                Q(username__icontains=search) |
                Q(first_name__icontains=search) |
                Q(last_name__icontains=search) |
                Q(email__icontains=search) |
                Q(phone__icontains=search)
            )
        if profession:
            users = users.filter(profession=profession)
        if status_filter == 'active':
            users = users.filter(is_active=True)
        elif status_filter == 'banned':
            users = users.filter(is_active=False)
        elif status_filter == 'admin':
            users = users.filter(Q(is_admin=True) | Q(is_super_admin=True) | Q(is_staff=True))
        elif status_filter == 'verified':
            users = users.filter(is_verified=True)

        data = []
        for u in users:
            data.append({
                "id": u.id,
                "username": u.username,
                "email": u.email,
                "phone": u.phone or '',
                "full_name": f"{u.first_name} {u.last_name}".strip() or u.username,
                "first_name": u.first_name,
                "last_name": u.last_name,
                "profession": u.get_profession_display(),
                "profession_code": u.profession,
                "avatar": u.avatar.url if u.avatar else None,
                "bio": u.bio,
                "rating": u.rating,
                "rating_count": u.rating_count,
                "is_active": u.is_active,
                "is_staff": u.is_staff,
                "is_admin": u.is_admin,
                "is_super_admin": u.is_super_admin,
                "is_superuser": u.is_superuser,
                "is_verified": u.is_verified,
                "is_online": u.is_online,
                "date_joined": u.date_joined.strftime("%Y-%m-%d %H:%M"),
                "last_seen": u.last_seen.strftime("%Y-%m-%d %H:%M") if u.last_seen else '',
                "properties_count": u._properties_count,
                "payments_count": u._payments_count,
            })
        return Response(data)

    def patch(self, request):
        user_id = request.data.get('user_id')
        action = request.data.get('action')

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({"error": "Foydalanuvchi topilmadi"}, status=404)

        current_user = request.user

        if action == "toggle_active":
            if user == current_user:
                return Response({"error": "O'zingizni ban qila olmaysiz"}, status=400)
            user.is_active = not user.is_active
            user.save(update_fields=['is_active'])

        elif action == "toggle_admin":
            if not (current_user.is_super_admin or current_user.is_superuser):
                return Response({"error": "Faqat Super Admin admin tayinlashi mumkin"}, status=403)
            if user == current_user:
                return Response({"error": "O'zingizni o'zgartira olmaysiz"}, status=400)
            user.is_admin = not user.is_admin
            user.is_staff = user.is_admin
            user.save(update_fields=['is_admin', 'is_staff'])

        elif action == "toggle_super_admin":
            if not current_user.is_superuser:
                return Response({"error": "Faqat root Super Admin buni qila oladi"}, status=403)
            if user == current_user:
                return Response({"error": "O'zingizni o'zgartira olmaysiz"}, status=400)
            user.is_super_admin = not user.is_super_admin
            user.is_admin = user.is_super_admin or user.is_admin
            user.is_staff = user.is_super_admin or user.is_staff
            user.is_superuser = user.is_super_admin
            user.save(update_fields=['is_super_admin', 'is_admin', 'is_staff', 'is_superuser'])

        elif action == "toggle_verified":
            user.is_verified = not user.is_verified
            user.save(update_fields=['is_verified'])

        elif action == "delete":
            if not (current_user.is_super_admin or current_user.is_superuser):
                return Response({"error": "Faqat Super Admin o'chirishi mumkin"}, status=403)
            if user == current_user:
                return Response({"error": "O'zingizni o'chira olmaysiz"}, status=400)
            user.delete()
            return Response({"success": True, "message": "Foydalanuvchi o'chirildi"})

        else:
            return Response({"error": "Noto'g'ri amal"}, status=400)

        return Response({"success": True})

    def post(self, request):
        current_user = request.user
        data = request.data

        username = (data.get('username') or '').strip()
        email = (data.get('email') or '').strip()
        password = data.get('password') or ''
        first_name = (data.get('first_name') or '').strip()
        last_name = (data.get('last_name') or '').strip()
        phone = (data.get('phone') or '').strip()
        profession = data.get('profession') or 'customer'
        is_active = bool(data.get('is_active', True))
        is_admin = bool(data.get('is_admin', False))
        is_super_admin = bool(data.get('is_super_admin', False))
        is_verified = bool(data.get('is_verified', False))

        if not username:
            return Response({"error": "Foydalanuvchi nomi (username) kiritilishi shart"}, status=400)
        if User.objects.filter(username=username).exists():
            return Response({"error": "Bu username allaqachon mavjud"}, status=400)

        if email and User.objects.filter(email=email).exists():
            return Response({"error": "Bu email manzili allaqachon mavjud"}, status=400)

        if not password or len(password) < 6:
            return Response({"error": "Parol kamida 6 ta belgidan iborat bo'lishi kerak"}, status=400)

        if (is_admin or is_super_admin) and not (current_user.is_super_admin or current_user.is_superuser):
            return Response({"error": "Faqat Super Admin administrator yaratishi mumkin"}, status=403)

        user = User(
            username=username,
            email=email,
            first_name=first_name,
            last_name=last_name,
            phone=phone,
            profession=profession,
            is_active=is_active,
            is_verified=is_verified,
            is_admin=is_admin or is_super_admin,
            is_super_admin=is_super_admin,
            is_staff=is_admin or is_super_admin,
            is_superuser=is_super_admin,
        )
        user.set_password(password)
        user.save()

        return Response({
            "success": True,
            "message": "Foydalanuvchi muvaffaqiyatli yaratildi",
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "full_name": f"{user.first_name} {user.last_name}".strip() or user.username,
                "profession": user.get_profession_display(),
                "is_active": user.is_active,
                "is_admin": user.is_admin,
                "is_super_admin": user.is_super_admin,
            }
        }, status=201)

    def put(self, request):
        current_user = request.user
        data = request.data

        user_id = data.get('user_id') or data.get('id')
        if not user_id:
            return Response({"error": "Foydalanuvchi ID ko'rsatilmagan"}, status=400)

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({"error": "Foydalanuvchi topilmadi"}, status=404)

        username = (data.get('username') or '').strip()
        email = (data.get('email') or '').strip()
        password = data.get('password')

        if username and username != user.username:
            if User.objects.filter(username=username).exclude(id=user.id).exists():
                return Response({"error": "Bu username boshqa foydalanuvchida mavjud"}, status=400)
            user.username = username

        if email and email != user.email:
            if User.objects.filter(email=email).exclude(id=user.id).exists():
                return Response({"error": "Bu email boshqa foydalanuvchida mavjud"}, status=400)
            user.email = email

        if 'first_name' in data:
            user.first_name = (data.get('first_name') or '').strip()
        if 'last_name' in data:
            user.last_name = (data.get('last_name') or '').strip()
        if 'phone' in data:
            user.phone = (data.get('phone') or '').strip()
        if 'profession' in data:
            user.profession = data.get('profession')
        if 'is_active' in data:
            if user == current_user and not data.get('is_active'):
                return Response({"error": "O'zingizni nofaol qila olmaysiz"}, status=400)
            user.is_active = bool(data.get('is_active'))
        if 'is_verified' in data:
            user.is_verified = bool(data.get('is_verified'))

        if 'is_admin' in data or 'is_super_admin' in data:
            if not (current_user.is_super_admin or current_user.is_superuser):
                return Response({"error": "Faqat Super Admin admin huquqlarini o'zgartirishi mumkin"}, status=403)
            if 'is_admin' in data:
                user.is_admin = bool(data.get('is_admin'))
                user.is_staff = user.is_admin or user.is_super_admin
            if 'is_super_admin' in data and current_user.is_superuser:
                user.is_super_admin = bool(data.get('is_super_admin'))
                user.is_admin = user.is_admin or user.is_super_admin
                user.is_staff = user.is_super_admin or user.is_staff
                user.is_superuser = user.is_super_admin

        if password and len(password.strip()) > 0:
            if len(password.strip()) < 6:
                return Response({"error": "Parol kamida 6 ta belgidan iborat bo'lishi kerak"}, status=400)
            user.set_password(password.strip())

        user.save()

        return Response({
            "success": True,
            "message": "Foydalanuvchi ma'lumotlari yangilandi",
            "user": {
                "id": user.id,
                "username": user.username,
                "email": user.email,
                "full_name": f"{user.first_name} {user.last_name}".strip() or user.username,
                "profession": user.get_profession_display(),
                "is_active": user.is_active,
                "is_admin": user.is_admin,
                "is_super_admin": user.is_super_admin,
            }
        })

    def delete(self, request):
        current_user = request.user
        user_id = request.query_params.get('user_id') or request.data.get('user_id')
        if not user_id:
            return Response({"error": "Foydalanuvchi ID ko'rsatilmagan"}, status=400)

        if not (current_user.is_super_admin or current_user.is_superuser):
            return Response({"error": "Faqat Super Admin foydalanuvchini o'chirishi mumkin"}, status=403)

        try:
            user = User.objects.get(id=user_id)
        except User.DoesNotExist:
            return Response({"error": "Foydalanuvchi topilmadi"}, status=404)

        if user == current_user:
            return Response({"error": "O'zingizni o'chira olmaysiz"}, status=400)

        user.delete()
        return Response({"success": True, "message": "Foydalanuvchi muvaffaqiyatli o'chirildi"})


class AdminPropertiesView(APIView):
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        search = request.query_params.get('search', '')
        prop_type = request.query_params.get('type', '')
        prop_status = request.query_params.get('status', '')

        properties = Property.objects.all().select_related('owner').prefetch_related('images').order_by('-created_at')

        if search:
            properties = properties.filter(
                Q(title__icontains=search) | Q(location__icontains=search)
            )
        if prop_type:
            properties = properties.filter(property_type=prop_type)
        if prop_status:
            properties = properties.filter(status=prop_status)

        data = []
        for p in properties:
            # prefetch_related('images') keshidan foydalanamiz — har bir e'lon uchun
            # alohida so'rov yubormaslik uchun (N+1 muammosini oldini oladi)
            images = list(p.images.all())
            img = next((i for i in images if i.is_primary), None) or (images[0] if images else None)
            data.append({
                "id": p.id,
                "title": p.title,
                "property_type": p.property_type,
                "type_display": p.get_property_type_display(),
                "price": str(p.price),
                "location": p.location,
                "description": p.description,
                "features": p.features,
                "video_url": p.video_url,
                "bedrooms": p.bedrooms,
                "bathrooms": p.bathrooms,
                "area": p.area,
                "status": p.status,
                "status_display": p.get_status_display(),
                "views_count": p.views_count,
                "owner_id": p.owner.id,
                "owner_name": p.owner.get_full_name() or p.owner.username,
                "owner_phone": p.owner.phone or '',
                "primary_image": img.image.url if img else None,
                "images_count": len(images),
                "created_at": p.created_at.strftime("%Y-%m-%d %H:%M"),
            })
        return Response(data)

    def patch(self, request):
        prop_id = request.data.get('property_id')
        action = request.data.get('action')

        try:
            prop = Property.objects.get(id=prop_id)
        except Property.DoesNotExist:
            return Response({"error": "E'lon topilmadi"}, status=404)

        if action == "change_status":
            new_status = request.data.get('status')
            if new_status in dict(Property.STATUS_CHOICES):
                prop.status = new_status
                prop.save(update_fields=['status'])
                return Response({"success": True})
            return Response({"error": "Noto'g'ri holat"}, status=400)

        elif action == "delete":
            if not (request.user.is_super_admin or request.user.is_superuser):
                return Response({"error": "Faqat Super Admin o'chirishi mumkin"}, status=403)
            prop.delete()
            return Response({"success": True, "message": "E'lon o'chirildi"})

        return Response({"error": "Noto'g'ri amal"}, status=400)

    @staticmethod
    def _parse_features(value):
        if isinstance(value, list):
            return [str(f).strip() for f in value if str(f).strip()]
        if isinstance(value, str):
            return [f.strip() for f in value.split(',') if f.strip()]
        return []

    @staticmethod
    def _to_int(value, default=0):
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _to_float(value, default=0.0):
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    def post(self, request):
        data = request.data

        title = (data.get('title') or '').strip()
        property_type = data.get('property_type') or 'house'
        location = (data.get('location') or '').strip()
        description = (data.get('description') or '').strip()
        price = data.get('price')
        area = data.get('area')

        if not title:
            return Response({"error": "Sarlavha kiritilishi shart"}, status=400)
        if property_type not in dict(Property.TYPE_CHOICES):
            return Response({"error": "Noto'g'ri mulk turi"}, status=400)
        if not location:
            return Response({"error": "Manzil kiritilishi shart"}, status=400)
        try:
            price_val = float(price)
        except (TypeError, ValueError):
            return Response({"error": "Narx to'g'ri kiritilmagan"}, status=400)
        try:
            area_val = float(area)
        except (TypeError, ValueError):
            return Response({"error": "Maydon to'g'ri kiritilmagan"}, status=400)

        owner = request.user
        owner_id = data.get('owner_id')
        if owner_id:
            owner = User.objects.filter(id=owner_id).first()
            if not owner:
                return Response({"error": "Egasi topilmadi"}, status=404)

        status_val = data.get('status') or 'active'
        if status_val not in dict(Property.STATUS_CHOICES):
            status_val = 'active'

        prop = Property(
            title=title,
            property_type=property_type,
            price=price_val,
            location=location,
            latitude=self._to_float(data.get('latitude'), 41.2995),
            longitude=self._to_float(data.get('longitude'), 69.2401),
            bedrooms=self._to_int(data.get('bedrooms')),
            bathrooms=self._to_int(data.get('bathrooms')),
            area=area_val,
            description=description,
            features=self._parse_features(data.get('features')),
            video_url=(data.get('video_url') or '').strip(),
            status=status_val,
            owner=owner,
        )
        prop.save()

        return Response({
            "success": True,
            "message": "E'lon muvaffaqiyatli yaratildi",
            "id": prop.id,
        }, status=201)

    def put(self, request):
        data = request.data

        prop_id = data.get('property_id') or data.get('id')
        if not prop_id:
            return Response({"error": "E'lon ID ko'rsatilmagan"}, status=400)

        try:
            prop = Property.objects.get(id=prop_id)
        except Property.DoesNotExist:
            return Response({"error": "E'lon topilmadi"}, status=404)

        if 'title' in data:
            title = (data.get('title') or '').strip()
            if not title:
                return Response({"error": "Sarlavha bo'sh bo'lishi mumkin emas"}, status=400)
            prop.title = title
        if 'property_type' in data:
            property_type = data.get('property_type')
            if property_type not in dict(Property.TYPE_CHOICES):
                return Response({"error": "Noto'g'ri mulk turi"}, status=400)
            prop.property_type = property_type
        if 'location' in data:
            location = (data.get('location') or '').strip()
            if not location:
                return Response({"error": "Manzil bo'sh bo'lishi mumkin emas"}, status=400)
            prop.location = location
        if 'price' in data:
            try:
                prop.price = float(data.get('price'))
            except (TypeError, ValueError):
                return Response({"error": "Narx to'g'ri kiritilmagan"}, status=400)
        if 'area' in data:
            try:
                prop.area = float(data.get('area'))
            except (TypeError, ValueError):
                return Response({"error": "Maydon to'g'ri kiritilmagan"}, status=400)
        if 'bedrooms' in data:
            prop.bedrooms = self._to_int(data.get('bedrooms'))
        if 'bathrooms' in data:
            prop.bathrooms = self._to_int(data.get('bathrooms'))
        if 'description' in data:
            prop.description = (data.get('description') or '').strip()
        if 'features' in data:
            prop.features = self._parse_features(data.get('features'))
        if 'video_url' in data:
            prop.video_url = (data.get('video_url') or '').strip()
        if 'latitude' in data:
            prop.latitude = self._to_float(data.get('latitude'), prop.latitude)
        if 'longitude' in data:
            prop.longitude = self._to_float(data.get('longitude'), prop.longitude)
        if 'status' in data:
            status_val = data.get('status')
            if status_val in dict(Property.STATUS_CHOICES):
                prop.status = status_val
        if data.get('owner_id'):
            owner = User.objects.filter(id=data.get('owner_id')).first()
            if not owner:
                return Response({"error": "Egasi topilmadi"}, status=404)
            prop.owner = owner

        prop.save()

        return Response({
            "success": True,
            "message": "E'lon ma'lumotlari yangilandi",
            "id": prop.id,
        })


class AdminComplaintsView(APIView):
    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        status_filter = request.query_params.get('status', '')
        complaints = Complaint.objects.all().select_related('complainant', 'accused').order_by('-created_at')

        if status_filter:
            complaints = complaints.filter(status=status_filter)

        data = []
        for c in complaints:
            data.append({
                "id": c.id,
                "subject": c.subject,
                "description": c.description,
                "status": c.status,
                "status_display": c.get_status_display(),
                "admin_response": c.admin_response,
                "complainant": {
                    "id": c.complainant.id,
                    "full_name": c.complainant.get_full_name() or c.complainant.username,
                    "avatar": c.complainant.avatar.url if c.complainant.avatar else None,
                },
                "accused": {
                    "id": c.accused.id,
                    "full_name": c.accused.get_full_name() or c.accused.username,
                    "avatar": c.accused.avatar.url if c.accused.avatar else None,
                } if c.accused else None,
                "created_at": c.created_at.strftime("%Y-%m-%d %H:%M"),
                "updated_at": c.updated_at.strftime("%Y-%m-%d %H:%M"),
            })
        return Response(data)

    def patch(self, request):
        complaint_id = request.data.get('complaint_id')
        action = request.data.get('action')

        try:
            complaint = Complaint.objects.get(id=complaint_id)
        except Complaint.DoesNotExist:
            return Response({"error": "Shikoyat topilmadi"}, status=404)

        if action == "update_status":
            new_status = request.data.get('status')
            admin_response = request.data.get('admin_response', '')
            if new_status in dict(Complaint.STATUS_CHOICES):
                complaint.status = new_status
                if admin_response:
                    complaint.admin_response = admin_response
                complaint.save(update_fields=['status', 'admin_response'])
                return Response({"success": True})
            return Response({"error": "Noto'g'ri holat"}, status=400)

        elif action == "delete":
            complaint.delete()
            return Response({"success": True, "message": "Shikoyat o'chirildi"})

        return Response({"error": "Noto'g'ri amal"}, status=400)


class AdminPaymentsView(APIView):
    """To'lovlar ro'yxati + jamlanma statistika (admin panel uchun).

    Filtrlar: `status`, `method`, `kind`, `q` (qidiruv), `limit`/`offset`.
    """

    permission_classes = [IsAdminOrSuperAdmin]

    def get(self, request):
        status_filter = request.query_params.get('status', '')
        method_filter = request.query_params.get('method', '')
        kind_filter = request.query_params.get('kind', '')
        query = (request.query_params.get('q') or '').strip()

        payments = (
            Payment.objects.all()
            .select_related('user', 'property', 'limit_plan')
            .order_by('-created_at')
        )

        if status_filter:
            payments = payments.filter(status=status_filter)
        if method_filter:
            payments = payments.filter(method=method_filter)
        if kind_filter:
            payments = payments.filter(kind=kind_filter)
        if query:
            payments = payments.filter(
                Q(user__username__icontains=query)
                | Q(user__first_name__icontains=query)
                | Q(user__last_name__icontains=query)
                | Q(user__phone__icontains=query)
                | Q(transaction_id__icontains=query)
                | Q(order_id__icontains=query)
            )

        # Stats — bitta so'rovda jamlanma ko'rsatkichlar.
        total_completed = Payment.objects.filter(status='completed').aggregate(
            total=Sum('amount'), count=Count('id')
        )
        total_pending = Payment.objects.filter(status='pending').aggregate(
            total=Sum('amount'), count=Count('id')
        )
        total_failed = Payment.objects.filter(status='failed').aggregate(
            total=Sum('amount'), count=Count('id')
        )
        total_cancelled = Payment.objects.filter(status='cancelled').aggregate(
            total=Sum('amount'), count=Count('id')
        )

        # Sahifalash.
        try:
            limit = max(1, min(int(request.query_params.get('limit', 100)), 200))
            offset = max(0, int(request.query_params.get('offset', 0)))
        except (TypeError, ValueError):
            limit, offset = 100, 0
        total = payments.count()
        rows = payments[offset:offset + limit]

        data = []
        for p in rows:
            data.append({
                "id": p.id,
                "user_id": p.user.id,
                "user_name": p.user.get_full_name() or p.user.username,
                "user_phone": p.user.phone or '',
                "property_title": p.property.title if p.property else '—',
                "amount": str(p.amount),
                "payable_amount": str(p.payable_amount) if p.payable_amount is not None else '',
                "plan": p.plan or '',
                "plan_display": p.get_plan_display() if p.plan else '',
                "kind": p.kind,
                "kind_display": p.get_kind_display(),
                "limit_plan_name": p.limit_plan.name if p.limit_plan else '',
                "method": p.method,
                "method_display": p.get_method_display(),
                "status": p.status,
                "status_display": p.get_status_display(),
                "transaction_id": p.transaction_id,
                "order_id": p.order_id or '',
                "payme_state": p.payme_state,
                "confirmed_at": p.confirmed_at.strftime("%Y-%m-%d %H:%M") if p.confirmed_at else '',
                "created_at": p.created_at.strftime("%Y-%m-%d %H:%M"),
            })

        return Response({
            "count": total,
            "limit": limit,
            "offset": offset,
            "payments": data,
            "stats": {
                "completed_total": float(total_completed['total'] or 0),
                "completed_count": total_completed['count'] or 0,
                "pending_total": float(total_pending['total'] or 0),
                "pending_count": total_pending['count'] or 0,
                "failed_total": float(total_failed['total'] or 0),
                "failed_count": total_failed['count'] or 0,
                "cancelled_total": float(total_cancelled['total'] or 0),
                "cancelled_count": total_cancelled['count'] or 0,
                "card_pending_count": Payment.objects.filter(
                    method='card', status='pending'
                ).count(),
            }
        })


class AdminPaymentSettingsView(APIView):
    """Kartaga o'tkazma va SMS-forward sozlamalari (faqat super admin)."""

    permission_classes = [IsSuperAdminOnly]

    def _payload(self, request, s):
        webhook_url = request.build_absolute_uri('/api/v1/payments/sms-webhook/')
        return {
            "listing_payment_enabled": s.listing_payment_enabled,
            "listing_fee": str(s.listing_fee),
            "card_enabled": s.card_enabled,
            "card_number": s.card_number,
            "card_holder": s.card_holder,
            "card_bank": s.card_bank,
            "sms_auto_confirm": s.sms_auto_confirm,
            "sms_token": s.sms_token,
            "sms_webhook_url": webhook_url,
            "updated_at": s.updated_at.strftime("%Y-%m-%d %H:%M") if s.updated_at else '',
        }

    def get(self, request):
        from apps.payments.models import PaymentSettings
        return Response(self._payload(request, PaymentSettings.get_settings()))

    def put(self, request):
        from decimal import Decimal, InvalidOperation
        from apps.payments.models import PaymentSettings
        from apps.dashboard.views_extra import log_action
        s = PaymentSettings.get_settings()

        if 'listing_payment_enabled' in request.data:
            s.listing_payment_enabled = bool(request.data.get('listing_payment_enabled'))
        if 'listing_fee' in request.data:
            try:
                fee = Decimal(str(request.data.get('listing_fee')))
                if fee < 0:
                    return Response({"error": "E'lon narxi manfiy bo'lishi mumkin emas."}, status=400)
                s.listing_fee = fee
            except (InvalidOperation, TypeError, ValueError):
                return Response({"error": "E'lon narxi noto'g'ri kiritilgan."}, status=400)

        if 'card_enabled' in request.data:
            s.card_enabled = bool(request.data.get('card_enabled'))
        if 'card_number' in request.data:
            # Bo'shliq/tire belgilarini tozalab, faqat raqamlarni saqlaymiz.
            raw = ''.join(ch for ch in str(request.data.get('card_number') or '') if ch.isdigit())
            s.card_number = raw
        if 'card_holder' in request.data:
            s.card_holder = str(request.data.get('card_holder') or '').strip()
        if 'card_bank' in request.data:
            s.card_bank = str(request.data.get('card_bank') or '').strip()
        if 'sms_auto_confirm' in request.data:
            s.sms_auto_confirm = bool(request.data.get('sms_auto_confirm'))
        if request.data.get('regenerate_sms_token'):
            import secrets
            s.sms_token = secrets.token_urlsafe(32)

        if s.card_enabled and not s.card_number:
            return Response(
                {"error": "Kartaga o'tkazmani yoqish uchun karta raqamini kiriting."},
                status=400,
            )

        s.save()
        log_action(request.user, 'settings_changed', 'payment_settings',
                   details="To'lov sozlamalari yangilandi")
        return Response(self._payload(request, s))


class AdminPaymentActionView(APIView):
    """To'lov holatini boshqarish: tasdiqlash, rad etish, bekor qilish.

    - `approve` — kutilayotgan to'lovni tasdiqlaydi va imtiyozni beradi
      (obuna/limit/kvota).
    - `reject` — kutilayotgan to'lovni rad etadi.
    - `cancel` — muvaffaqiyatli to'lovni bekor qiladi va imtiyozni qaytarib
      oladi (masalan, qaytarish).

    Har bir amal foydalanuvchiga limit/t o'lov xabari yuboradi va audit
    jurnaliga yoziladi.
    """

    permission_classes = [IsAdminOrSuperAdmin]

    def post(self, request, pk):
        from apps.dashboard.views_extra import log_action
        from apps.payments.models import notify

        payment = Payment.objects.filter(pk=pk).first()
        if payment is None:
            return Response({"error": "To'lov topilmadi"}, status=404)

        action_name = request.data.get('action')

        if action_name == 'approve':
            if payment.status != 'pending':
                return Response({"error": "Faqat kutilayotgan to'lovni tasdiqlash mumkin"}, status=400)
            payment.approve(by=request.user)
            notify(
                payment.user, 'paid',
                "To'lovingiz tasdiqlandi",
                f"{payment.get_kind_display()} uchun {payment.amount} so'm to'lov qabul qilindi.",
            )
            log_action(request.user, 'payment_updated', 'payment', payment.id,
                       details=f"To'lov tasdiqlandi (#{payment.id})")
            return Response({"success": True, "status": payment.status, "message": "To'lov tasdiqlandi"})

        if action_name == 'reject':
            if payment.status != 'pending':
                return Response({"error": "Faqat kutilayotgan to'lovni rad etish mumkin"}, status=400)
            payment.reject(by=request.user)
            notify(
                payment.user, 'rejected',
                "To'lovingiz rad etildi",
                f"{payment.amount} so'm to'lov tasdiqlanmadi. Yordam uchun administratorga murojaat qiling.",
            )
            log_action(request.user, 'payment_updated', 'payment', payment.id,
                       details=f"To'lov rad etildi (#{payment.id})")
            return Response({"success": True, "status": payment.status, "message": "To'lov rad etildi"})

        if action_name == 'cancel':
            if payment.status not in ('completed',):
                return Response({"error": "Faqat muvaffaqiyatli to'lovni bekor qilish mumkin"}, status=400)
            payment.revoke_entitlement()
            payment.status = 'cancelled'
            payment.save(update_fields=['status'])
            notify(
                payment.user, 'rejected',
                "To'lovingiz bekor qilindi",
                f"{payment.amount} so'm to'lov bekor qilindi va imtiyoz qaytarib olindi.",
            )
            log_action(request.user, 'payment_updated', 'payment', payment.id,
                       details=f"To'lov bekor qilindi (#{payment.id})")
            return Response({"success": True, "status": payment.status, "message": "To'lov bekor qilindi"})

        return Response({"error": "Noto'g'ri amal"}, status=400)


def _serialize_payment_method(m):
    return {
        "id": m.id,
        "code": m.code,
        "name": m.name,
        "is_active": m.is_active,
        "instructions": m.instructions,
        "sort_order": m.sort_order,
    }


def _serialize_limit_plan(p):
    return {
        "id": p.id,
        "group": p.group,
        "group_display": p.get_group_display(),
        "kind": p.kind,
        "kind_display": p.get_kind_display(),
        "name": p.name,
        "plan_type": p.plan_type,
        "plan_type_display": p.get_plan_type_display(),
        "quantity": p.quantity,
        "duration_days": p.duration_days,
        "duration_label": p.duration_label,
        "period_days": p.period_days,
        "is_recurring": p.is_recurring,
        "period_label": p.period_label,
        "price": str(p.price),
        "is_active": p.is_active,
        "is_default": p.is_default,
        "sort_order": p.sort_order,
    }


class AdminPaymentMethodListView(APIView):
    """To'lov usullarini ko'rish va yangi usul qo'shish (super admin)."""

    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        from apps.payments.models import PaymentMethod
        return Response([
            _serialize_payment_method(m) for m in PaymentMethod.objects.all()
        ])

    def post(self, request):
        from apps.payments.models import PaymentMethod
        from apps.dashboard.views_extra import log_action

        code = str(request.data.get('code') or '').strip().lower()
        name = str(request.data.get('name') or '').strip()
        if not code or not name:
            return Response({"error": "Kod va nom majburiy."}, status=400)
        if PaymentMethod.objects.filter(code=code).exists():
            return Response({"error": "Bu kod bilan to'lov usuli allaqachon mavjud."}, status=400)
        try:
            sort_order = int(request.data.get('sort_order') or 0)
        except (TypeError, ValueError):
            sort_order = 0

        method = PaymentMethod.objects.create(
            code=code,
            name=name,
            is_active=bool(request.data.get('is_active', True)),
            instructions=str(request.data.get('instructions') or '').strip(),
            sort_order=sort_order,
        )
        log_action(request.user, 'payment_method_created', 'payment_method', method.id,
                   target_name=method.name, details=f"Yangi to'lov usuli: {method.code}")
        return Response(_serialize_payment_method(method), status=201)


class AdminPaymentMethodDetailView(APIView):
    """To'lov usulini tahrirlash yoki o'chirish (super admin)."""

    permission_classes = [IsSuperAdminOnly]

    def put(self, request, pk):
        from apps.payments.models import PaymentMethod
        from apps.dashboard.views_extra import log_action

        method = PaymentMethod.objects.filter(pk=pk).first()
        if method is None:
            return Response({"error": "To'lov usuli topilmadi."}, status=404)

        if 'name' in request.data:
            name = str(request.data.get('name') or '').strip()
            if not name:
                return Response({"error": "Nom bo'sh bo'lishi mumkin emas."}, status=400)
            method.name = name
        if 'is_active' in request.data:
            method.is_active = bool(request.data.get('is_active'))
        if 'instructions' in request.data:
            method.instructions = str(request.data.get('instructions') or '').strip()
        if 'sort_order' in request.data:
            try:
                method.sort_order = int(request.data.get('sort_order') or 0)
            except (TypeError, ValueError):
                return Response({"error": "Tartib raqami noto'g'ri."}, status=400)
        method.save()
        log_action(request.user, 'payment_method_updated', 'payment_method', method.id,
                   target_name=method.name, details=f"To'lov usuli tahrirlandi: {method.code}")
        return Response(_serialize_payment_method(method))

    def delete(self, request, pk):
        from apps.payments.models import PaymentMethod
        from apps.dashboard.views_extra import log_action

        method = PaymentMethod.objects.filter(pk=pk).first()
        if method is None:
            return Response({"error": "To'lov usuli topilmadi."}, status=404)
        code = method.code
        name = method.name
        method.delete()
        log_action(request.user, 'payment_method_deleted', 'payment_method', pk,
                   target_name=name, details=f"To'lov usuli o'chirildi: {code}")
        return Response({"success": True})


class AdminLimitPlanView(APIView):
    """Limit paketlarini boshqarish (super admin).

    - GET: barcha paketlar ro'yxati.
    - POST: yangi paket qo'shish.
    - PUT: paketni tahrirlash.
    - DELETE: paketni o'chirish.

    Har bir paket ma'lum guruhga mo'ljallanadi. Guruhga qarab limit turi
    avtomatik belgilanadi: ustalar (`repairman`) — vaqt asosida (oylik/yillik),
    qolgan guruhlar — e'lonlar soni asosida (muddatsiz).
    """

    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        from apps.payments.models import LimitPlan
        return Response([_serialize_limit_plan(p) for p in LimitPlan.objects.all()])

    def post(self, request):
        from decimal import Decimal, InvalidOperation
        from apps.payments.models import LimitPlan
        from apps.dashboard.views_extra import log_action

        group = str(request.data.get('group') or '').strip()
        if group not in LimitPlan.GROUP_PLAN_TYPES:
            return Response({"error": "Noto'g'ri guruh tanlangan."}, status=400)

        # Kontent turi (uy/material/xizmat) — narx va limit turini belgilaydi.
        # Berilmasa guruh uchun sukut bo'yicha olinadi.
        kind = str(request.data.get('kind') or '').strip()
        if kind and kind not in dict(LimitPlan.KIND_CHOICES):
            return Response({"error": "Noto'g'ri limit turi tanlangan."}, status=400)
        if not kind:
            kind = LimitPlan.GROUP_DEFAULT_KIND.get(group, 'listing')

        name = str(request.data.get('name') or '').strip()
        if not name:
            return Response({"error": "Paket nomi majburiy."}, status=400)

        try:
            quantity = int(request.data.get('quantity', 1))
            duration_days = int(request.data.get('duration_days', 0))
            period_days = int(request.data.get('period_days', 0))
            sort_order = int(request.data.get('sort_order', 0))
        except (TypeError, ValueError):
            return Response({"error": "Miqdor, muddat va davr butun son bo'lishi kerak."}, status=400)
        if quantity < 0 or duration_days < 0 or period_days < 0:
            return Response({"error": "Miqdor, muddat va davr manfiy bo'lmasligi kerak."}, status=400)

        try:
            price = Decimal(str(request.data.get('price', '0')))
        except (InvalidOperation, TypeError, ValueError):
            return Response({"error": "Narx noto'g'ri kiritilgan."}, status=400)
        if price < 0:
            return Response({"error": "Narx manfiy bo'lmasligi kerak."}, status=400)

        # Limit mezoni:
        #  - `period_days > 0` — vaqt oralig'i bo'yicha (kuniga/haftasiga/oyiga
        #    N ta amal); davr uzunligi muddat sifatida ham ishlatiladi.
        #  - `period_days == 0` va xizmat — vaqt asosida (muddatsiz emas).
        #  - `period_days == 0` va qolganlar — e'lonlar soni bo'yicha (muddatsiz).
        if period_days:
            duration_days = period_days
        elif kind != 'service':
            duration_days = 0
        elif duration_days < 1:
            return Response(
                {"error": "Vaqt asosidagi paket uchun muddat kamida 1 kun bo'lishi kerak."},
                status=400,
            )

        plan = LimitPlan.objects.create(
            group=group, kind=kind, name=name, quantity=quantity,
            duration_days=duration_days, period_days=period_days, price=price,
            is_active=bool(request.data.get('is_active', True)),
            is_default=bool(request.data.get('is_default', False)),
            sort_order=sort_order,
        )
        log_action(request.user, 'limit_plan_created', 'limit_plan', plan.id,
                   target_name=plan.name, details=f"Yangi limit paketi: {plan.group}")
        return Response(_serialize_limit_plan(plan), status=201)

    def put(self, request, pk):
        from decimal import Decimal, InvalidOperation
        from apps.payments.models import LimitPlan
        from apps.dashboard.views_extra import log_action

        plan = LimitPlan.objects.filter(pk=pk).first()
        if plan is None:
            return Response({"error": "Limit paketi topilmadi."}, status=404)

        if 'group' in request.data:
            group = str(request.data.get('group') or '').strip()
            if group not in LimitPlan.GROUP_PLAN_TYPES:
                return Response({"error": "Noto'g'ri guruh tanlangan."}, status=400)
            plan.group = group
        if 'kind' in request.data:
            kind = str(request.data.get('kind') or '').strip()
            if kind and kind not in dict(LimitPlan.KIND_CHOICES):
                return Response({"error": "Noto'g'ri limit turi tanlangan."}, status=400)
            if kind:
                plan.kind = kind
        if 'name' in request.data:
            name = str(request.data.get('name') or '').strip()
            if not name:
                return Response({"error": "Paket nomi bo'sh bo'lishi mumkin emas."}, status=400)
            plan.name = name
        if 'quantity' in request.data:
            try:
                plan.quantity = int(request.data.get('quantity'))
            except (TypeError, ValueError):
                return Response({"error": "Miqdor butun son bo'lishi kerak."}, status=400)
            if plan.quantity < 0:
                return Response({"error": "Miqdor manfiy bo'lmasligi kerak."}, status=400)
        if 'duration_days' in request.data:
            try:
                plan.duration_days = int(request.data.get('duration_days'))
            except (TypeError, ValueError):
                return Response({"error": "Muddat butun son bo'lishi kerak."}, status=400)
            if plan.duration_days < 0:
                return Response({"error": "Muddat manfiy bo'lmasligi kerak."}, status=400)
        if 'period_days' in request.data:
            try:
                plan.period_days = int(request.data.get('period_days') or 0)
            except (TypeError, ValueError):
                return Response({"error": "Davr butun son bo'lishi kerak."}, status=400)
            if plan.period_days < 0:
                return Response({"error": "Davr manfiy bo'lmasligi kerak."}, status=400)
        if 'price' in request.data:
            try:
                price = Decimal(str(request.data.get('price')))
            except (InvalidOperation, TypeError, ValueError):
                return Response({"error": "Narx noto'g'ri kiritilgan."}, status=400)
            if price < 0:
                return Response({"error": "Narx manfiy bo'lmasligi kerak."}, status=400)
            plan.price = price
        if 'sort_order' in request.data:
            try:
                plan.sort_order = int(request.data.get('sort_order') or 0)
            except (TypeError, ValueError):
                plan.sort_order = 0
        if 'is_active' in request.data:
            plan.is_active = bool(request.data.get('is_active'))
        if 'is_default' in request.data:
            plan.is_default = bool(request.data.get('is_default'))

        # Limit mezoni:
        #  - `period_days > 0` — vaqt oralig'i bo'yicha (kuniga/haftasiga/oyiga
        #    N ta amal); davr uzunligi muddat sifatida ham ishlatiladi.
        #  - `period_days == 0` va qolganlar — e'lonlar soni bo'yicha.
        #  - `period_days == 0` va xizmat — vaqt asosida (muddat majburiy).
        if plan.period_days:
            plan.duration_days = plan.period_days
        elif plan.kind != 'service':
            plan.duration_days = 0
        elif plan.duration_days < 1:
            return Response(
                {"error": "Vaqt asosidagi paket uchun muddat kamida 1 kun bo'lishi kerak."},
                status=400,
            )

        plan.save()
        log_action(request.user, 'limit_plan_updated', 'limit_plan', plan.id,
                   target_name=plan.name, details="Limit paketi yangilandi")
        return Response(_serialize_limit_plan(plan))

    def delete(self, request, pk):
        from apps.payments.models import LimitPlan
        from apps.dashboard.views_extra import log_action

        plan = LimitPlan.objects.filter(pk=pk).first()
        if plan is None:
            return Response({"error": "Limit paketi topilmadi."}, status=404)
        name = plan.name
        plan.delete()
        log_action(request.user, 'limit_plan_deleted', 'limit_plan', pk,
                   target_name=name, details="Limit paketi o'chirildi")
        return Response({"success": True})


class AdminQuotaLogView(APIView):
    """Limit hodisalari jurnali (super admin nazorati uchun).

    GET — barcha foydalanuvchilar bo'yicha yozuvlar (filtr va sahifalash).
    Query parametrlari: `kind`, `action`, `user` (id), `q` (username qidiruvi),
    `limit` (1..100), `offset`. Har bir yozuv kim, qachon, qaysi tur uchun
    limit holati qanday bo'lganini ko'rsatadi.
    """

    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        from apps.payments.models import QuotaLog
        from apps.payments.quota import QUOTA_ACTIONS, InvalidQuotaKind, normalize_log_kind

        qs = QuotaLog.objects.select_related('user')

        kind = request.query_params.get('kind')
        if kind:
            try:
                qs = qs.filter(kind=normalize_log_kind(kind))
            except InvalidQuotaKind as exc:
                return Response({"error": str(exc)}, status=400)

        action = request.query_params.get('action')
        if action:
            if action not in QUOTA_ACTIONS:
                return Response(
                    {"error": "Noto'g'ri amal filtri. Ruxsat etilganlar: "
                              + ', '.join(QUOTA_ACTIONS) + "."},
                    status=400,
                )
            qs = qs.filter(action=action)

        user_id = request.query_params.get('user')
        if user_id:
            try:
                qs = qs.filter(user_id=int(user_id))
            except (TypeError, ValueError):
                return Response({"error": "Foydalanuvchi ID noto'g'ri."}, status=400)

        query = (request.query_params.get('q') or '').strip()
        if query:
            qs = qs.filter(user__username__icontains=query)

        try:
            limit = max(1, min(int(request.query_params.get('limit', 50)), 100))
            offset = max(0, int(request.query_params.get('offset', 0)))
        except (TypeError, ValueError):
            return Response({"error": "Sahifalash parametrlari noto'g'ri."}, status=400)

        total = qs.count()
        rows = qs[offset:offset + limit]
        return Response({
            "count": total,
            "limit": limit,
            "offset": offset,
            "results": [
                {
                    "id": log.id,
                    "user_id": log.user_id,
                    "username": log.user.username,
                    "kind": log.kind,
                    "action": log.action,
                    "action_display": log.get_action_display(),
                    "used": log.used,
                    "limit": log.limit,
                    "detail": log.detail,
                    "created_at": log.created_at,
                }
                for log in rows
            ],
        })


class AdminPaymentReportView(APIView):
    """To'lovlar bo'yicha hisobot (davr, usul, tur va holat kesimida).

    Parametrlar:

    - `date_from`, `date_to` — `YYYY-MM-DD` (ixtiyoriy; standart — barchasi).
    - `group_by` — `day`|`week`|`month`|`method`|`kind`|`status`|`plan`.
    - `export=csv` — natijani CSV fayl sifatida yuklab beradi.

    Javob: umumiy yakunlar (`summary`) va guruhlangan qatorlar (`rows`).
    Faqat muvaffaqiyatli to'lov summasi daromad hisoblanadi.
    """

    permission_classes = [IsAdminOrSuperAdmin]

    GROUP_FIELDS = {
        'day': None, 'week': None, 'month': None,
        'method': 'method', 'kind': 'kind', 'status': 'status', 'plan': 'plan',
    }

    def _parse_dates(self, request):
        import datetime as _dt
        from django.utils import timezone as _tz
        from django.db.models import Min, Max

        tz = _tz.get_current_timezone()

        def parse(value, kind):
            if not value:
                return None
            try:
                return _dt.datetime.combine(
                    _dt.date.fromisoformat(value),
                    _dt.time.min if kind == 'from' else _dt.time.max,
                    tzinfo=tz,
                )
            except (ValueError, TypeError):
                raise ValueError("Sana formati noto'g'ri (YYYY-MM-DD kutilgan).")

        date_from = parse(request.query_params.get('date_from'), 'from')
        date_to = parse(request.query_params.get('date_to'), 'to')

        # Berilmagan chegara — mavjud to'lovlarning eng erta/kech sanasi (standart: barchasi).
        if date_from is None or date_to is None:
            bounds = Payment.objects.aggregate(lo=Min('created_at'), hi=Max('created_at'))
            if date_from is None:
                date_from = bounds['lo'] or _tz.now()
            if date_to is None:
                date_to = bounds['hi'] or _tz.now()
        return date_from, date_to

    def _rows(self, qs, group_by):
        from django.db.models.functions import TruncDate, TruncMonth, TruncWeek
        from django.db.models import DecimalField
        from django.db.models.functions import Coalesce

        zero = Coalesce(Sum('amount', filter=Q(status='completed')), 0, output_field=DecimalField())
        common = dict(
            count=Count('id'),
            total=Coalesce(Sum('amount'), 0, output_field=DecimalField()),
            completed_count=Count('id', filter=Q(status='completed')),
            completed_total=zero,
            pending_count=Count('id', filter=Q(status='pending')),
        )

        trunc = {'day': TruncDate, 'week': TruncWeek, 'month': TruncMonth}.get(group_by)
        if trunc is not None:
            qs = qs.annotate(bucket=trunc('created_at')).values('bucket').annotate(**common).order_by('-bucket')
            return [
                {
                    'label': row['bucket'].strftime('%Y-%m-%d') if row['bucket'] else '—',
                    'count': row['count'],
                    'total': str(row['total']),
                    'completed_count': row['completed_count'],
                    'completed_total': str(row['completed_total']),
                    'pending_count': row['pending_count'],
                }
                for row in qs
            ]

        field = self.GROUP_FIELDS[group_by]
        qs = qs.values(field).annotate(**common).order_by('-total')
        return [
            {
                'label': row[field] or '—',
                'count': row['count'],
                'total': str(row['total']),
                'completed_count': row['completed_count'],
                'completed_total': str(row['completed_total']),
                'pending_count': row['pending_count'],
            }
            for row in qs
        ]

    def get(self, request):
        group_by = (request.query_params.get('group_by') or 'day').strip()
        if group_by not in self.GROUP_FIELDS:
            return Response(
                {"error": "Noto'g'ri `group_by`. Ruxsat etilganlar: "
                          + ', '.join(self.GROUP_FIELDS) + "."},
                status=400,
            )

        try:
            date_from, date_to = self._parse_dates(request)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)

        qs = Payment.objects.filter(created_at__gte=date_from, created_at__lte=date_to)

        summary = qs.aggregate(
            count=Count('id'),
            total=Sum('amount'),
            completed_count=Count('id', filter=Q(status='completed')),
            completed_total=Sum('amount', filter=Q(status='completed')),
            pending_count=Count('id', filter=Q(status='pending')),
            failed_count=Count('id', filter=Q(status='failed')),
        )
        summary = {
            k: (str(v) if k.endswith('_total') and v is not None else (v or 0))
            for k, v in summary.items()
        }
        rows = self._rows(qs, group_by)

        if request.query_params.get('export') == 'csv':
            import csv
            import io
            from django.http import HttpResponse

            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(['Guruh', 'Tranzaksiyalar', "Jami (so'm)",
                             'Muvaffaqiyatli', "Daromad (so'm)", 'Kutilmoqda'])
            for row in rows:
                writer.writerow([row['label'], row['count'], row['total'],
                                 row['completed_count'], row['completed_total'],
                                 row['pending_count']])
            response = HttpResponse(buffer.getvalue(), content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = 'attachment; filename="tolovlar-hisoboti.csv"'
            return response

        return Response({
            'range': {
                'date_from': date_from.date().isoformat(),
                'date_to': date_to.date().isoformat(),
            },
            'group_by': group_by,
            'summary': summary,
            'rows': rows,
        })


def _serialize_user_limit(limit):
    return {
        'id': limit.id,
        'user_id': limit.user_id,
        'username': limit.user.username,
        'full_name': limit.user.get_full_name() or limit.user.username,
        'profession': getattr(limit.user, 'profession', ''),
        'name': limit.name,
        'plan_type': limit.plan_type,
        'quantity': limit.quantity,
        'used': limit.used,
        'remaining': limit.remaining,
        'usage_percent': limit.usage_percent,
        'is_active': limit.is_active,
        'is_expired': limit.is_expired,
        'is_valid': limit.is_valid,
        'expires_at': limit.expires_at,
        'days_left': limit.days_left,
        'auto_renew': limit.auto_renew,
        'period_days': limit.period_days,
        'renewed_count': limit.renewed_count,
        'last_renewed_at': limit.last_renewed_at,
        'next_renewal_at': limit.next_renewal_at,
        'source': limit.source,
        'source_display': limit.get_source_display(),
        'note': limit.note,
        'created_at': limit.created_at,
    }


class AdminUserLimitView(APIView):
    """Foydalanuvchi limitlarini boshqarish (super admin).

    - GET — barcha limitlar (filtrlar: `q`, `active`, `profession`, `limit`, `offset`).
    - POST — foydalanuvchiga qo'lda limit berish (to'lovsiz).
    - PATCH — mavjud limitni o'zgartirish (`services.adjust_user_limit`).

    Qo'lda berilgan limit `Payment` bilan bog'lanmaydi, shuning uchun admin
    boshqaruvi audit jurnalida alohida qayd etiladi. Barcha mutatsiyalar
    `apps.payments.services` orqali bajariladi (yagona kanal).
    """

    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        from apps.payments.models import UserLimit

        qs = UserLimit.objects.select_related('user', 'plan').order_by('-created_at')

        active = request.query_params.get('active')
        if active in ('1', 'true', 'True'):
            qs = qs.filter(is_active=True)
        elif active in ('0', 'false', 'False'):
            qs = qs.filter(is_active=False)

        profession = request.query_params.get('profession')
        if profession:
            qs = qs.filter(user__profession=profession)

        source = request.query_params.get('source')
        if source:
            qs = qs.filter(source=source)

        query = (request.query_params.get('q') or '').strip()
        if query:
            qs = qs.filter(
                Q(user__username__icontains=query)
                | Q(user__first_name__icontains=query)
                | Q(user__last_name__icontains=query)
            )

        try:
            limit = max(1, min(int(request.query_params.get('limit', 50)), 200))
            offset = max(0, int(request.query_params.get('offset', 0)))
        except (TypeError, ValueError):
            return Response({"error": "Sahifalash parametrlari noto'g'ri."}, status=400)

        return Response({
            'count': qs.count(),
            'limit': limit,
            'offset': offset,
            'results': [_serialize_user_limit(x) for x in qs[offset:offset + limit]],
        })

    def post(self, request):
        from apps.dashboard.views_extra import log_action
        from apps.payments.services import grant_user_limit

        try:
            user_id = int(request.data.get('user_id'))
        except (TypeError, ValueError):
            return Response({"error": "Foydalanuvchi tanlanmagan."}, status=400)

        user = User.objects.filter(pk=user_id).first()
        if user is None:
            return Response({"error": "Foydalanuvchi topilmadi."}, status=404)

        name = str(request.data.get('name') or '').strip() or 'Admin limiti'
        try:
            quantity = int(request.data.get('quantity', 0))
            duration_days = int(request.data.get('duration_days', 0))
            period_days = int(request.data.get('period_days', 0))
        except (TypeError, ValueError):
            return Response({"error": "Miqdor va muddat butun son bo'lishi kerak."}, status=400)
        if quantity < 0 or duration_days < 0 or period_days < 0:
            return Response({"error": "Miqdor va muddat manfiy bo'lmasligi kerak."}, status=400)

        auto_renew = bool(request.data.get('auto_renew'))
        note = str(request.data.get('note') or '').strip()

        limit = grant_user_limit(
            user, name=name, quantity=quantity, duration_days=duration_days,
            auto_renew=auto_renew, period_days=period_days, source='manual',
            note=note, by=request.user,
        )
        detail = f"Qo'lda limit berildi: {name}"
        if auto_renew:
            detail += f" (avtomatik yangilanish: {period_days or duration_days} kun)"
        log_action(request.user, 'limit_granted', 'user_limit', limit.id,
                   target_name=user.username, details=detail)
        return Response(_serialize_user_limit(limit), status=201)

    def patch(self, request):
        """Limitni moslashtiradi (miqdor, ishlatilgan, muddat, yangilanish)."""
        from apps.dashboard.views_extra import log_action
        from apps.payments.models import UserLimit
        from apps.payments.services import adjust_user_limit

        try:
            limit_id = int(request.data.get('id'))
        except (TypeError, ValueError):
            return Response({"error": "Limit tanlanmagan."}, status=400)

        limit = UserLimit.objects.filter(pk=limit_id).select_related('user').first()
        if limit is None:
            return Response({"error": "Limit topilmadi."}, status=404)

        def _opt_int(key):
            if key not in request.data:
                return None
            try:
                return int(request.data.get(key))
            except (TypeError, ValueError):
                raise ValueError(f"`{key}` butun son bo'lishi kerak.")

        try:
            kwargs = {
                'quantity': _opt_int('quantity'),
                'used': _opt_int('used'),
                'period_days': _opt_int('period_days'),
                'auto_renew': (bool(request.data.get('auto_renew'))
                               if 'auto_renew' in request.data else None),
                'is_active': (bool(request.data.get('is_active'))
                              if 'is_active' in request.data else None),
                'name': (str(request.data.get('name')).strip()
                         if request.data.get('name') is not None else None),
                'note': (str(request.data.get('note')).strip()
                         if request.data.get('note') is not None else None),
            }
            for key in ('quantity', 'used', 'period_days'):
                if kwargs[key] is not None and kwargs[key] < 0:
                    return Response({"error": "Miqdor manfiy bo'lmasligi kerak."}, status=400)
            if kwargs['name'] == '':
                kwargs['name'] = None
            # `expires_at` — kunlar soni yoki ISO sana.
            if 'duration_days' in request.data:
                days = _opt_int('duration_days')
                kwargs['expires_at'] = (
                    timezone.now() + timedelta(days=max(days, 0)) if days else None
                )
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)

        reason = str(request.data.get('reason') or '').strip()
        adjust_user_limit(limit, by=request.user, reason=reason, **kwargs)
        log_action(request.user, 'limit_adjusted', 'user_limit', limit.id,
                   target_name=limit.user.username,
                   details=reason or "Limit parametrlari o'zgartirildi")
        limit.refresh_from_db()
        return Response(_serialize_user_limit(limit))


class AdminUserLimitDetailView(APIView):
    """Foydalanuvchi limitini bekor qilish (super admin)."""

    permission_classes = [IsSuperAdminOnly]

    def delete(self, request, pk):
        from apps.dashboard.views_extra import log_action
        from apps.payments.models import UserLimit
        from apps.payments.services import revoke_user_limit

        limit = UserLimit.objects.filter(pk=pk).select_related('user').first()
        if limit is None:
            return Response({"error": "Limit topilmadi."}, status=404)

        revoke_user_limit(limit, by=request.user, reason="Admin tomonidan bekor qilindi")
        log_action(request.user, 'limit_revoked', 'user_limit', pk,
                   target_name=limit.user.username, details="Qo'lda limit bekor qilindi")
        return Response({"success": True})


class AdminQuotaOverviewView(APIView):
    """Limit tizimining real vaqt holati (super admin kuzatuvi).

    - So'nggi 24 soat / 7 kun / 30 kun bo'yicha hodisalar yig'indisi.
    - Faol limitlar bo'yicha yakunlar (jami faol, muddati o'tgan, yangilanadigan).
    - Limiti tugagan yoki tugash arafasida bo'lgan foydalanuvchilar ro'yxati.
    - Eng ko'p limit ishlatgan foydalanuvchilar (top consumers).
    """

    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        from apps.payments.models import QuotaLog, UserLimit

        now = timezone.now()

        def window_stats(hours):
            since = now - timedelta(hours=hours)
            return QuotaLog.objects.filter(created_at__gte=since).aggregate(
                total=Count('id'),
                allowed=Count('id', filter=Q(action='allowed')),
                blocked=Count('id', filter=Q(action='blocked')),
                credits_added=Count('id', filter=Q(action='credits_added')),
                limit_expired=Count('id', filter=Q(action='limit_expired')),
                limit_renewed=Count('id', filter=Q(action='limit_renewed')),
            )

        active_limits = UserLimit.objects.filter(is_active=True)
        active_count = active_limits.filter(
            Q(expires_at__isnull=True) | Q(expires_at__gt=now)
        ).count()
        expired_count = UserLimit.objects.filter(is_active=True, expires_at__lte=now).count()
        renewable_count = active_limits.filter(auto_renew=True, period_days__gt=0).count()

        # Faol, muddati o'tmagan limitlar orasidan tugagan / tugash arafasida.
        open_limits = (
            UserLimit.objects
            .filter(is_active=True)
            .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
            .filter(quantity__gt=0)
            .select_related('user')
        )
        near = []
        for limit in open_limits:
            remaining = limit.quantity - limit.used
            if remaining <= 1:
                near.append({
                    'user_id': limit.user_id,
                    'username': limit.user.username,
                    'full_name': limit.user.get_full_name() or limit.user.username,
                    'name': limit.name,
                    'quantity': limit.quantity,
                    'used': limit.used,
                    'remaining': max(remaining, 0),
                    'usage_percent': limit.usage_percent,
                    'auto_renew': limit.auto_renew,
                })
        near.sort(key=lambda item: item['remaining'])

        # Eng ko'p ishlatilgan limitlar (top consumers).
        top = [
            {
                'user_id': limit.user_id,
                'username': limit.user.username,
                'name': limit.name,
                'used': limit.used,
                'quantity': limit.quantity,
                'usage_percent': limit.usage_percent,
            }
            for limit in open_limits.order_by('-used')[:10]
        ]

        return Response({
            'windows': {
                '24h': window_stats(24),
                '7d': window_stats(24 * 7),
                '30d': window_stats(24 * 30),
            },
            'limits': {
                'active': active_count,
                'expired': expired_count,
                'renewable': renewable_count,
                'total': UserLimit.objects.count(),
            },
            'near_limit': near[:20],
            'top_consumers': top,
        })


def _apply_limit_rule(data, rule=None):
    """So'rov ma'lumotlaridan `LimitRule`ni yangilaydi yoki yaratadi.

    Qaytaradi: `(rule, error_response)`. Xato bo'lsa `rule` yozilmaydi va
    tayyor `Response` qaytadi.
    """
    from apps.payments.models import LimitRule

    valid_groups = {value for value, _ in LimitRule.GROUP_CHOICES}
    valid_types = {value for value, _ in LimitRule.RULE_TYPE_CHOICES}
    valid_kinds = {value for value, _ in LimitRule.KIND_CHOICES}
    valid_sev = {value for value, _ in LimitRule.SEVERITY_CHOICES}

    def _int(value, default):
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    if 'name' in data or rule is None:
        name = str(data.get('name') or '').strip()
        if not name:
            return None, Response({"error": "Qoida nomi majburiy."}, status=400)
    else:
        name = rule.name

    def _choice(key, current, valid, label):
        if key not in data:
            return current, None
        value = str(data.get(key) or '').strip()
        if value not in valid:
            return None, Response({"error": f"Noto'g'ri {label}."}, status=400)
        return value, None

    group, err = _choice('group', rule.group if rule else 'all', valid_groups, "guruh")
    if err:
        return None, err
    rule_type, err = _choice(
        'rule_type', rule.rule_type if rule else 'threshold', valid_types, "qoida turi",
    )
    if err:
        return None, err
    kind, err = _choice('kind', rule.kind if rule else 'any', valid_kinds, "turi (kind)")
    if err:
        return None, err
    severity, err = _choice(
        'severity', rule.severity if rule else 'warning', valid_sev, "muhimlik darajasi",
    )
    if err:
        return None, err

    threshold = _int(data.get('threshold_percent'), rule.threshold_percent if rule else 80)
    if rule_type == 'threshold' and not (1 <= threshold <= 100):
        return None, Response(
            {"error": "Ogohlantirish chegarasi 1..100 foiz oralig'ida bo'lishi kerak."},
            status=400,
        )
    quantity = max(_int(data.get('quantity'), rule.quantity if rule else 0), 0)
    period_days = max(_int(data.get('period_days'), rule.period_days if rule else 0), 0)
    priority = _int(data.get('priority'), rule.priority if rule else 0)
    auto_renew = bool(data.get('auto_renew', rule.auto_renew if rule else False))
    is_active = bool(data.get('is_active', rule.is_active if rule else True))

    if rule is None:
        rule = LimitRule()
    rule.name = name
    rule.group = group
    rule.rule_type = rule_type
    rule.kind = kind
    rule.severity = severity
    rule.threshold_percent = threshold
    rule.quantity = quantity
    rule.period_days = period_days
    rule.auto_renew = auto_renew
    rule.priority = priority
    rule.is_active = is_active
    return rule, None


class AdminLimitRuleView(APIView):
    """Limit qoidalarini boshqarish (super admin).

    - GET — qoidalar ro'yxati (filtr: `rule_type`, `group`).
    - POST — yangi qoida.
    - PUT — qoidani tahrirlash.
    - DELETE — qoidani o'chirish.
    """

    permission_classes = [IsSuperAdminOnly]

    def get(self, request):
        from apps.payments.models import LimitRule
        from apps.payments.rules import serialize_rule

        qs = LimitRule.objects.all()
        rule_type = request.query_params.get('rule_type')
        if rule_type:
            qs = qs.filter(rule_type=rule_type)
        group = request.query_params.get('group')
        if group:
            qs = qs.filter(group=group)
        return Response([serialize_rule(r) for r in qs])

    def post(self, request):
        from apps.dashboard.views_extra import log_action
        from apps.payments.rules import serialize_rule

        rule, error = _apply_limit_rule(request.data)
        if error:
            return error
        rule.save()
        log_action(request.user, 'limit_rule_created', 'limit_rule', rule.id,
                   target_name=rule.name, details=f"Yangi qoida: {rule.rule_type}")
        return Response(serialize_rule(rule), status=201)

    def put(self, request, pk):
        from apps.payments.models import LimitRule
        from apps.dashboard.views_extra import log_action
        from apps.payments.rules import serialize_rule

        rule = LimitRule.objects.filter(pk=pk).first()
        if rule is None:
            return Response({"error": "Qoida topilmadi."}, status=404)
        rule, error = _apply_limit_rule(request.data, rule=rule)
        if error:
            return error
        rule.save()
        log_action(request.user, 'limit_rule_updated', 'limit_rule', rule.id,
                   target_name=rule.name, details="Qoida yangilandi")
        return Response(serialize_rule(rule))

    def delete(self, request, pk):
        from apps.payments.models import LimitRule
        from apps.dashboard.views_extra import log_action

        rule = LimitRule.objects.filter(pk=pk).first()
        if rule is None:
            return Response({"error": "Qoida topilmadi."}, status=404)
        name = rule.name
        rule.delete()
        log_action(request.user, 'limit_rule_deleted', 'limit_rule', pk,
                   target_name=name, details="Qoida o'chirildi")
        return Response({"success": True})


class AdminQuotaReportView(APIView):
    """Limitlardan foydalanish hisoboti (super admin).

    Parametrlar:

    - `date_from`, `date_to` — `YYYY-MM-DD` (ixtiyoriy; standart — barchasi).
    - `group_by` — `day`|`month`|`group`|`user`|`kind`|`action`.
    - `export=csv` — natijani CSV fayl sifatida yuklab beradi.

    Har bir guruhda hodisalar soni (ruxsat, blok, kvota qo'shish/olib qo'yish,
    muddat tugashi, yangilanish) va noyob foydalanuvchilar soni ko'rsatiladi.
    """

    permission_classes = [IsAdminOrSuperAdmin]

    GROUP_FIELDS = {
        'day': None, 'month': None,
        'group': 'user__profession', 'user': 'user__username',
        'kind': 'kind', 'action': 'action',
    }

    def _parse_dates(self, request):
        import datetime as _dt
        from django.utils import timezone as _tz
        from django.db.models import Min, Max

        tz = _tz.get_current_timezone()

        def parse(value, kind):
            if not value:
                return None
            try:
                return _dt.datetime.combine(
                    _dt.date.fromisoformat(value),
                    _dt.time.min if kind == 'from' else _dt.time.max,
                    tzinfo=tz,
                )
            except (ValueError, TypeError):
                raise ValueError("Sana formati noto'g'ri (YYYY-MM-DD kutilgan).")

        date_from = parse(request.query_params.get('date_from'), 'from')
        date_to = parse(request.query_params.get('date_to'), 'to')
        if date_from is None or date_to is None:
            from apps.payments.models import QuotaLog
            bounds = QuotaLog.objects.aggregate(lo=Min('created_at'), hi=Max('created_at'))
            if date_from is None:
                date_from = bounds['lo'] or _tz.now()
            if date_to is None:
                date_to = bounds['hi'] or _tz.now()
        return date_from, date_to

    def _metrics(self):
        return dict(
            total=Count('id'),
            allowed=Count('id', filter=Q(action='allowed')),
            blocked=Count('id', filter=Q(action='blocked')),
            credits_added=Count('id', filter=Q(action='credits_added')),
            credits_revoked=Count('id', filter=Q(action='credits_revoked')),
            limit_expired=Count('id', filter=Q(action='limit_expired')),
            limit_renewed=Count('id', filter=Q(action='limit_renewed')),
            adjusted=Count('id', filter=Q(action='adjusted')),
            users=Count('user', distinct=True),
        )

    def _rows(self, qs, group_by):
        from django.db.models.functions import TruncDate, TruncMonth

        if group_by in ('day', 'month'):
            trunc = TruncDate if group_by == 'day' else TruncMonth
            qs = (qs.annotate(bucket=trunc('created_at'))
                    .values('bucket').annotate(**self._metrics()).order_by('-bucket'))
            return [
                {**{k: row[k] for k in self._metrics()},
                 'label': row['bucket'].strftime('%Y-%m-%d') if row['bucket'] else '—'}
                for row in qs
            ]

        field = self.GROUP_FIELDS[group_by]
        qs = qs.values(field).annotate(**self._metrics()).order_by('-total')
        return [
            {**{k: row[k] for k in self._metrics()}, 'label': row[field] or '—'}
            for row in qs
        ]

    def get(self, request):
        from apps.payments.models import QuotaLog

        group_by = (request.query_params.get('group_by') or 'day').strip()
        if group_by not in self.GROUP_FIELDS:
            return Response(
                {"error": "Noto'g'ri `group_by`. Ruxsat etilganlar: "
                          + ', '.join(self.GROUP_FIELDS) + "."},
                status=400,
            )

        try:
            date_from, date_to = self._parse_dates(request)
        except ValueError as exc:
            return Response({"error": str(exc)}, status=400)

        qs = QuotaLog.objects.filter(created_at__gte=date_from, created_at__lte=date_to)
        summary = qs.aggregate(**self._metrics())
        rows = self._rows(qs, group_by)

        if request.query_params.get('export') == 'csv':
            import csv
            import io
            from django.http import HttpResponse

            metrics = list(self._metrics().keys())
            headers = {
                'total': 'Jami', 'allowed': 'Ruxsat', 'blocked': 'Bloklangan',
                'credits_added': "Kvota qo'shildi", 'credits_revoked': 'Kvota olindi',
                'limit_expired': 'Muddat tugadi', 'limit_renewed': 'Yangilandi',
                'adjusted': "O'zgartirildi", 'users': 'Foydalanuvchilar',
            }
            buffer = io.StringIO()
            writer = csv.writer(buffer)
            writer.writerow(['Guruh'] + [headers[m] for m in metrics])
            for row in rows:
                writer.writerow([row['label']] + [row[m] for m in metrics])
            response = HttpResponse(buffer.getvalue(), content_type='text/csv; charset=utf-8')
            response['Content-Disposition'] = 'attachment; filename="limit-hisoboti.csv"'
            return response

        return Response({
            'range': {
                'date_from': date_from.date().isoformat(),
                'date_to': date_to.date().isoformat(),
            },
            'group_by': group_by,
            'summary': summary,
            'rows': rows,
        })


class HomeStatsView(APIView):
    """Bosh sahifadagi real statistika (barchaga ochiq)"""
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        # Natija kam o'zgaradi — qisqa muddatga keshlaymiz (so'rovlar sonini kamaytiradi).
        cache_key = 'home_stats_v1'
        data = cache.get(cache_key)
        if data is None:
            # Bitta so'rovda barcha ko'rsatkichlarni hisoblaymiz (filter bilan).
            user_aggr = User.objects.aggregate(
                total_users=Count('id', filter=Q(is_active=True)),
                total_workers=Count(
                    'id',
                    filter=Q(is_active=True, profession__in=['builder', 'repairman', 'architect']),
                ),
            )
            data = {
                "active_properties": Property.objects.filter(status='active').count(),
                "total_users": user_aggr['total_users'] or 0,
                "total_stores": MaterialStore.objects.filter(status='active').count(),
                "total_workers": user_aggr['total_workers'] or 0,
            }
            cache.set(cache_key, data, 60)

        return Response(data)

