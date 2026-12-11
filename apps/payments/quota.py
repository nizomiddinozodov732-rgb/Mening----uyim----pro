"""E'lon/mahsulot limitlarini nazorat qilish, tekshirish va jurnallash.

Limit tizimi admin tomonidan **qo'lda** yaratiladigan limit paketlari
(:class:`~apps.payments.models.LimitPlan`)ga asoslanadi. Foydalanuvchi paketni
sotib olganda unga faol limit (:class:`~apps.payments.models.UserLimit`)
beriladi:

- **Ustalar** (`repairman`) uchun paketlar *vaqt asosida* — oylik/yillik muddat
  va shu muddat ichida ma'lum miqdorda (yoki cheksiz) joy.
- **Sotuvchilar va boshqa guruhlar** uchun paketlar *e'lonlar soni asosida* —
  muddatsiz, faqat ma'lum miqdordagi joy.

Faol limit tugaganda yoki umuman mavjud bo'lmaganda foydalanuvchiga yangi paket
sotib olish taklif qilinadi (:class:`PaymentRequired`, HTTP 402).

Modul quyidagi imkoniyatlarni taqdim etadi:

- :func:`enforce_quota` — yozishdan oldin limitni tekshiradi (real vaqtda).
- :func:`get_quota_status` — foydalanuvchi uchun to'liq limit holati.
- :func:`get_slot_status` — bitta tur (e'lon yoki mahsulot) uchun holat.
- :func:`get_quota_history` — limit hodisalari jurnali (filtrlar bilan).
- :func:`get_quota_stats` — hodisalar bo'yicha jamlanma statistika.

Kirish qiymatlari moslashuvchan: `kind` uchun sinonimlar (`property`,
`product`, ...) qabul qilinadi; `amount` orqali bir vaqtda bir nechta joy
band qilish mumkin. Har bir tekshiruv `QuotaLog`ga, holat o'zgarishlari esa
`LimitNotification`ga yoziladi.
"""
import datetime
import logging

from django.db import transaction
from django.db.models import Count, F, Q
from rest_framework.exceptions import APIException

# Ilova jurnali — limit bilan bog'liq hodisalar shu nom ostida yoziladi.
logger = logging.getLogger('apps.payments.quota')

# Qo'llab-quvvatlanadigan kvota turlari (kontent turi):
# `listing` — uy e'lonlari, `material` — qurilish materiallari,
# `service` — usta/arxitektor xizmat e'lonlari.
QUOTA_KINDS = ('listing', 'material', 'service')

# Kirish parametrlarini moslashuvchan qabul qilish uchun sinonimlar.
KIND_ALIASES = {
    'listing': 'listing',
    'listings': 'listing',
    'property': 'listing',
    'properties': 'listing',
    'elon': 'listing',
    "e'lon": 'listing',
    'material': 'material',
    'materials': 'material',
    'product': 'material',
    'products': 'material',
    'mahsulot': 'material',
    'service': 'service',
    'services': 'service',
    'xizmat': 'service',
    'xizmatlar': 'service',
    'provider': 'service',
}

# Jurnal filtrlarida ishlatiladigan amallar.
QUOTA_ACTIONS = (
    'allowed', 'credit_used', 'blocked',
    'credits_added', 'credits_revoked', 'limit_expired',
    'limit_renewed', 'adjusted',
)


class PaymentRequired(APIException):
    """Limit tugaganda ko'tariladigan xato (HTTP 402).

    Javob tanasida aniq sabab, qaysi tur uchun, qancha yetmayotgani va
    mavjud paketlar ro'yxati kabi batafsil ma'lumot qaytariladi.
    """

    status_code = 402
    default_detail = "Faol limit tugadi. Davom etish uchun limit paketi sotib oling."
    default_code = 'payment_required'


class InvalidQuotaKind(ValueError):
    """Noto'g'ri kvota turi yoki miqdori berilganda ko'tariladi."""


def normalize_kind(kind):
    """Kvota turini normallashtiradi.

    Sinonimlarni (`property` → `listing`, `product` → `material` va h.k.)
    qabul qiladi va standart qiymatga keltiradi. Noto'g'ri qiymatda
    :class:`InvalidQuotaKind` ko'tariladi.
    """
    if kind is None:
        raise InvalidQuotaKind("Kvota turi ko'rsatilmagan.")
    normalized = KIND_ALIASES.get(str(kind).strip().lower())
    if normalized is None:
        raise InvalidQuotaKind(
            f"Noto'g'ri kvota turi: {kind!r}. "
            f"Ruxsat etilgan qiymatlar: {', '.join(QUOTA_KINDS)}."
        )
    return normalized


def normalize_log_kind(kind):
    """Jurnal filtri uchun turni normallashtiradi (shu jumladan `limit`)."""
    if kind in (None, ''):
        return None
    key = str(kind).strip().lower()
    if key == 'limit':
        return 'limit'
    if key in ('subscription', 'obuna'):
        return 'subscription'
    return normalize_kind(key)


def normalize_amount(amount):
    """Miqdorni butun, musbat songa keltiradi (noto'g'ri bo'lsa xato)."""
    try:
        value = int(amount)
    except (TypeError, ValueError):
        raise InvalidQuotaKind("Miqdor butun son bo'lishi kerak.")
    if value < 1:
        raise InvalidQuotaKind("Miqdor kamida 1 bo'lishi kerak.")
    if value > 1000:
        raise InvalidQuotaKind("Bir vaqtda 1000 tadan ko'p joy band qilib bo'lmaydi.")
    return value


def count_listings(user):
    """Foydalanuvchining jami e'lonlari soni."""
    return user.properties.count()


def count_materials(user):
    """Foydalanuvchining jami mahsulotlari soni."""
    from apps.materials.models import Material
    return Material.objects.filter(store__owner=user).count()


def count_services(user):
    """Foydalanuvchining jami xizmat (usta/arxitektor) e'lonlari soni."""
    from apps.services.models import ServiceProvider
    return ServiceProvider.objects.filter(user=user).count()


def count_used(user, kind):
    """Turi bo'yicha ishlatilgan joylar sonini qaytaradi."""
    if kind == 'material':
        return count_materials(user)
    if kind == 'service':
        return count_services(user)
    return count_listings(user)


def needs_first_free(user, kind):
    """Foydalanuvchi uchun shu turdagi birinchi e'lon bepulmi.

    Shart: shu tur uchun faol limit yo'q va foydalanuvchi hali bu turda
    hech qanday e'lon joylashtirmagan. Bu yangi foydalanuvchiga birinchi
    e'lonini limit sotib olmasdan joylash imkonini beradi.
    """
    return active_limit(user, kind) is None and count_used(user, kind) == 0


def is_privileged(user):
    """Admin/super admin — cheklovsiz foydalanuvchilar."""
    return bool(
        getattr(user, 'is_admin', False) or getattr(user, 'is_super_admin', False)
        or getattr(user, 'is_superuser', False)
    )


def users_with_active_service_limit():
    """Faol (muddati o'tmagan) xizmat limitiga ega foydalanuvchilar ID'lari.

    Xizmat (usta/arxitektor) e'lonlarini ko'rsatish uchun ishlatiladi:
    muddati o'tgan e'lonlar yashiriladi, yangi limit sotib olinishi bilan
    ular yana ko'rinadi.
    """
    from django.utils import timezone
    from .models import UserLimit

    now = timezone.now()
    return (
        UserLimit.objects.filter(is_active=True, kind__in=['service', 'any'])
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .values_list('user_id', flat=True)
    )


def free_service_days():
    """Birinchi bepul xizmat e'loni uchun sukut bo'yicha amal qilish muddati."""
    return FREE_SERVICE_DAYS


# Birinchi bepul xizmat e'lonining amal qilish muddati (kun).
FREE_SERVICE_DAYS = 30


def _group_of(user):
    return getattr(user, 'profession', None) or 'customer'


# ── Limit holati ─────────────────────────────────────────────────

def _serialize_plan(plan):
    return {
        'id': plan.id,
        'group': plan.group,
        'group_display': plan.get_group_display(),
        'kind': plan.kind,
        'kind_display': plan.get_kind_display(),
        'name': plan.name,
        'plan_type': plan.plan_type,
        'plan_type_display': plan.get_plan_type_display(),
        'quantity': plan.quantity,
        'duration_days': plan.duration_days,
        'duration_label': plan.duration_label,
        'period_days': plan.period_days,
        'is_recurring': plan.is_recurring,
        'period_label': plan.period_label,
        'price': str(plan.price),
    }


def _serialize_limit(limit):
    if limit is None:
        return None
    return {
        'id': limit.id,
        'name': limit.name,
        'kind': limit.kind,
        'kind_display': limit.get_kind_display(),
        'plan_type': limit.plan_type,
        'quantity': limit.quantity,
        'used': limit.used,
        'remaining': limit.remaining,
        'usage_percent': limit.usage_percent,
        'auto_renew': limit.auto_renew,
        'period_days': limit.period_days,
        'renewed_count': limit.renewed_count,
        'source': limit.source,
        'source_display': limit.get_source_display(),
        'expires_at': limit.expires_at,
        'next_renewal_at': limit.next_renewal_at,
        'days_left': limit.days_left,
    }


def _notify(user, kind, title, message='', severity='info', percent=None):
    from .models import notify
    return notify(user, kind, title, message, severity=severity, percent=percent)


def _open_limits_queryset(user, kind=None):
    """Muddati o'tmagan, faol limitlar (eng yangisidan).

    `kind` berilsa — faqat shu turga tegishli (`yoki kind='any'`) limitlar.
    """
    from django.utils import timezone
    from .models import UserLimit

    now = timezone.now()
    qs = (
        UserLimit.objects.filter(user=user, is_active=True)
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .order_by('-created_at')
    )
    if kind is not None:
        qs = qs.filter(Q(kind=kind) | Q(kind='any'))
    return qs


def _expire_limits(user):
    """Muddati o'tgan faol limitlarni yopadi (jurnal + xabar yozadi).

    Avval `auto_renew` bilan belgilangan limitlar yangilanadi (yopilmaydi),
    so'ngra qolgan muddati o'tganlar yopiladi.
    """
    from django.utils import timezone
    from .models import QuotaLog, UserLimit
    from .renewal import renew_due_limits

    now = timezone.now()
    # 1) Vaqt oralig'i asosida avtomatik yangilanish.
    renew_due_limits(user=user, now=now)

    # 2) Yangilanmagan (yoki yangilanmaydigan) muddati o'tganlarni yopamiz.
    expired = list(
        UserLimit.objects.filter(user=user, is_active=True, expires_at__lte=now)
    )
    for limit in expired:
        limit.is_active = False
        limit.save(update_fields=['is_active'])
        QuotaLog.objects.create(
            user=user, kind='limit', action='limit_expired',
            used=limit.used, limit=limit.quantity, remaining=0,
            detail=f"«{limit.name or 'Limit'}» muddati tugadi",
        )
        _notify(
            user, 'expired',
            f"«{limit.name or 'Limit'}» muddati tugadi",
            "Yangi limit paketi sotib olib davom etishingiz mumkin.",
            severity='critical', percent=limit.usage_percent,
        )
    return len(expired)


def current_limit(user, kind=None):
    """Eng yangi, muddati o'tmagan faol limit (tugagan bo'lsa ham)."""
    return _open_limits_queryset(user, kind).first()


def active_limit(user, kind=None):
    """Joyi bor, ishlatish mumkin bo'lgan faol limit (bo'lmasa `None`)."""
    for limit in _open_limits_queryset(user, kind):
        if limit.quantity == 0 or limit.used < limit.quantity:
            return limit
    return None


def can_use(user, quantity=1):
    """Foydalanuvchi hozir kamida `quantity` ta joy yuklay oladimi."""
    if is_privileged(user):
        return True
    limit = active_limit(user)
    if limit is None:
        return False
    if limit.quantity == 0:
        return True
    return limit.remaining >= quantity


def grant_default_limit(user):
    """Birinchi kirishda guruh uchun standart limitni beradi.

    Standart manbalar (ustuvorlik tartibida):

    1. Super admin guruhga biriktirgan `is_default=True` paket.
    2. Guruh uchun `auto_grant` turidagi faol qoida (`LimitRule`).

    Avtomatik yangilanish `auto_renew` qoidasi yoki `auto_grant` qoidasi
    orqali belgilanadi. Allaqachon faol limit mavjud bo'lsa (yoki manba
    topilmasa) hech narsa qilinmaydi — funksiya takroriy chaqiruvga chidamli.
    """
    from django.utils import timezone
    from .models import LimitPlan, QuotaLog, UserLimit
    from . import rules

    if user is None or not getattr(user, 'is_authenticated', False):
        return None
    if is_privileged(user):
        return None
    # Muddat tugagan avtomatik yangilanadigan limitlarni avval yangilaymiz.
    _expire_limits(user)

    group = _group_of(user)
    # Guruh uchun barcha standart paketlar (har bir tur uchun alohida bo'lishi
    # mumkin: uy, material, xizmat).
    plans = list(
        LimitPlan.objects.filter(group=group, is_default=True, is_active=True)
    )
    rule = rules.auto_grant_config(group)
    if not plans and rule is None:
        return None

    # Yangilanish sozlamalari: `auto_renew` qoidasi ustuvor.
    renew = rules.renew_config(group)

    if plans:
        created = None
        for plan in plans:
            kind = getattr(plan, 'kind', None) or 'any'
            if _open_limits_queryset(user, kind).exists():
                continue
            if plan.is_recurring:
                # Vaqt oralig'i bo'yicha (kuniga/haftasiga/oyiga) paket:
                # davr boshida hisob nolga tushadi va avtomatik yangilanadi.
                auto_renew = True
                period_days = plan.period_days
                expires_at = timezone.now() + datetime.timedelta(days=plan.period_days)
            else:
                auto_renew = False
                period_days = 0
                if renew is not None:
                    auto_renew = bool(renew['auto_renew'])
                    period_days = renew['period_days']
                if auto_renew and not period_days:
                    period_days = plan.duration_days
                if not auto_renew:
                    period_days = 0
                expires_at = None
                if plan.duration_days:
                    expires_at = timezone.now() + datetime.timedelta(days=plan.duration_days)
            limit = UserLimit.objects.create(
                user=user, plan=plan, plan_type=plan.plan_type, name=plan.name,
                quantity=plan.quantity, expires_at=expires_at, kind=kind,
                auto_renew=auto_renew, period_days=period_days, source='default',
            )
            QuotaLog.objects.create(
                user=user, kind='limit', action='credits_added',
                limit=plan.quantity, remaining=limit.remaining or 0,
                detail=f"Standart limit avtomatik berildi: «{plan.name}»",
            )
            if plan.is_recurring:
                when = f"har {plan.period_days} kunda yangilanadi"
            elif plan.duration_days:
                when = f"muddat: {plan.duration_days} kun"
            else:
                when = 'muddatsiz'
            _notify(
                user, 'granted',
                f"«{plan.name}» standart limiti berildi",
                f"{plan.quantity or 'Cheksiz'} ta joy • {when}",
                severity='info', percent=0,
            )
            created = limit
            logger.info("quota auto-granted default plan: user=%s plan=%s",
                        getattr(user, 'id', None), plan.id)
        return created

    # ── Qoida asosida (standart paket bo'lmasa) ─────────────────
    if _open_limits_queryset(user).exists():
        return None

    auto_renew = bool(rule['auto_renew'])
    period_days = rule['period_days']
    if renew is not None:
        auto_renew = bool(renew['auto_renew'])
        period_days = renew['period_days']

    quantity, duration_days = rule['quantity'], rule['period_days']
    plan_type = LimitPlan.GROUP_PLAN_TYPES.get(group, 'count')
    name = rule['name']

    if auto_renew and not period_days:
        period_days = duration_days
    if not auto_renew:
        period_days = 0

    expires_at = None
    if duration_days:
        expires_at = timezone.now() + datetime.timedelta(days=duration_days)

    limit = UserLimit.objects.create(
        user=user, plan=None, plan_type=plan_type, name=name,
        kind=LimitPlan.GROUP_DEFAULT_KIND.get(group, 'any'),
        quantity=quantity, expires_at=expires_at,
        auto_renew=auto_renew, period_days=period_days, source='rule',
    )
    QuotaLog.objects.create(
        user=user, kind='limit', action='credits_added',
        limit=quantity, remaining=limit.remaining or 0,
        detail=f"Standart limit avtomatik berildi: «{name}»",
    )
    _notify(
        user, 'granted',
        f"«{name}» standart limiti berildi",
        f"{quantity or 'Cheksiz'} ta joy • muddat: "
        + (f"{duration_days} kun" if duration_days else 'muddatsiz')
        + (" • avtomatik yangilanadi" if auto_renew else ""),
        severity='info', percent=0,
    )
    logger.info("quota auto-granted default rule: user=%s name=%s",
                getattr(user, 'id', None), name)
    return limit


def get_quota_status(user):
    """Foydalanuvchining joriy limit holatini qaytaradi.

    Javobda joriy faol limit, muddat/qoldiq ma'lumotlari va foydalanuvchi
    guruhiga mos sotib olish mumkin bo'lgan paketlar ro'yxati bo'ladi.
    Adminlar uchun `unlimited=True` qaytadi.
    """
    from .models import LimitPlan

    if user is None or not getattr(user, 'is_authenticated', False):
        return {
            'unlimited': True, 'group': 'anonymous', 'has_limit': False,
            'active': False, 'plan_type': None, 'quantity': 0, 'used': 0,
            'remaining': 0, 'unlimited_in_period': False, 'near_limit': False,
            'exhausted': False, 'plans': [],
        }

    if is_privileged(user):
        return {
            'unlimited': True, 'group': 'admin', 'has_limit': False,
            'active': False, 'plan_type': None, 'quantity': 0, 'used': 0,
            'remaining': 0, 'unlimited_in_period': False, 'near_limit': False,
            'exhausted': False, 'plans': [],
        }

    _expire_limits(user)
    group = _group_of(user)
    current = current_limit(user)
    plans = [_serialize_plan(p) for p in LimitPlan.plans_for(user)]

    quantity = current.quantity if current else 0
    used = current.used if current else 0
    unlimited_in_period = bool(current and current.quantity == 0)
    remaining = current.remaining if current else 0
    active = bool(current and current.is_valid)
    exhausted = current is None or (not unlimited_in_period and remaining <= 0)
    near_limit = (not unlimited_in_period) and 0 < remaining <= 1
    severity = 'critical' if exhausted else ('warning' if near_limit else 'info')

    from .models import LimitNotification
    unread = LimitNotification.objects.filter(user=user, is_read=False).count()

    return {
        'unlimited': False,
        'group': group,
        'has_limit': current is not None,
        'active': active,
        'plan_type': current.plan_type if current else LimitPlan.GROUP_PLAN_TYPES.get(group, 'count'),
        'name': current.name if current else '',
        'quantity': quantity,
        'used': used,
        'remaining': remaining,
        'usage_percent': current.usage_percent if current else 0,
        'expires_at': current.expires_at if current else None,
        'days_left': current.days_left if current else None,
        'unlimited_in_period': unlimited_in_period,
        'near_limit': near_limit,
        'exhausted': exhausted,
        'severity': severity,
        'auto_renew': bool(current and current.auto_renew),
        'period_days': current.period_days if current else 0,
        'renewed_count': current.renewed_count if current else 0,
        'next_renewal_at': current.next_renewal_at if current else None,
        'source': current.source if current else '',
        'unread_notifications': unread,
        'used_listings': count_listings(user),
        'used_materials': count_materials(user),
        'limit': _serialize_limit(current),
        'plans': plans,
    }


def get_quota_live(user):
    """Real vaqtli kuzatuv uchun yengil holat (frontend polling qiladi).

    To'liq holatdan farqli, faqat polling uchun zarur maydonlar qaytadi —
    bu tez-tez so'rovlarda yuklamani kamaytiradi.
    """
    if user is None or not getattr(user, 'is_authenticated', False):
        return {'unlimited': True, 'active': False, 'severity': 'info',
                'unread_notifications': 0}

    if is_privileged(user):
        return {'unlimited': True, 'active': True, 'severity': 'info',
                'unread_notifications': 0}

    status = get_quota_status(user)
    return {
        'unlimited': False,
        'active': status['active'],
        'exhausted': status['exhausted'],
        'near_limit': status['near_limit'],
        'severity': status['severity'],
        'quantity': status['quantity'],
        'used': status['used'],
        'remaining': status['remaining'],
        'usage_percent': status['usage_percent'],
        'auto_renew': status['auto_renew'],
        'next_renewal_at': status['next_renewal_at'],
        'unread_notifications': status['unread_notifications'],
    }


def get_slot_status(user, kind):
    """Bitta tur (`listing` yoki `material`) uchun limit holatini qaytaradi."""
    kind = normalize_kind(kind)
    status = get_quota_status(user)
    return {
        'unlimited': status['unlimited'],
        'group': status['group'],
        'kind': kind,
        'slot': {
            'limit': status['quantity'],
            'used': status['used'],
            'remaining': status['remaining'],
            'near_limit': status['near_limit'],
            'exhausted': status['exhausted'],
        },
        'status': status,
    }


# ── Tarix va statistika ──────────────────────────────────────────

def _serialize_log(log):
    return {
        'id': log.id,
        'kind': log.kind,
        'action': log.action,
        'action_display': log.get_action_display(),
        'used': log.used,
        'limit': log.limit,
        'remaining': log.remaining,
        'detail': log.detail,
        'created_at': log.created_at,
    }


def get_quota_history(user, *, kind=None, action=None, limit=20, offset=0):
    """Foydalanuvchining limit hodisalari jurnali (eng yangisidan).

    - `kind` — ixtiyoriy tur filtri (sinonimlar va `limit` qabul qilinadi).
    - `action` — ixtiyoriy amal filtri (`allowed`, `blocked`, ...).
    - `limit`/`offset` — sahifalash (limit 1..100).
    """
    from .models import QuotaLog

    qs = QuotaLog.objects.filter(user=user)
    if kind is not None:
        normalized = normalize_log_kind(kind)
        if normalized is not None:
            qs = qs.filter(kind=normalized)
    if action is not None:
        if action not in QUOTA_ACTIONS:
            raise InvalidQuotaKind(
                f"Noto'g'ri amal filtri: {action!r}. "
                f"Ruxsat etilganlar: {', '.join(QUOTA_ACTIONS)}."
            )
        qs = qs.filter(action=action)

    try:
        limit = max(1, min(int(limit), 100))
        offset = max(0, int(offset))
    except (TypeError, ValueError):
        raise InvalidQuotaKind("Sahifalash parametrlari noto'g'ri.")

    total = qs.count()
    page = qs[offset:offset + limit]
    return {
        'count': total,
        'limit': limit,
        'offset': offset,
        'results': [_serialize_log(log) for log in page],
    }


def get_quota_stats(user):
    """Foydalanuvchi bo'yicha limit hodisalari statistikasi (bitta so'rov)."""
    from .models import QuotaLog

    stats = QuotaLog.objects.filter(user=user).aggregate(
        total=Count('id'),
        allowed=Count('id', filter=Q(action='allowed')),
        credit_used=Count('id', filter=Q(action='credit_used')),
        blocked=Count('id', filter=Q(action='blocked')),
        credits_added=Count('id', filter=Q(action='credits_added')),
        credits_revoked=Count('id', filter=Q(action='credits_revoked')),
        limit_expired=Count('id', filter=Q(action='limit_expired')),
    )
    return {key: (value or 0) for key, value in stats.items()}


# ── Limitni tekshirish ───────────────────────────────────────────

def _log_blocked(user, kind, used, limit, detail):
    from .models import QuotaLog
    QuotaLog.objects.create(
        user=user, kind=kind, action='blocked', used=used, limit=limit,
        remaining=max(limit - used, 0) if limit else 0,
        detail=detail,
    )


def _notify_blocked(user):
    """To'lov talab qilinganini xabar qiladi (6 soatda bir marta)."""
    from django.utils import timezone
    from .models import LimitNotification

    recent = LimitNotification.objects.filter(
        user=user, kind='blocked',
        created_at__gte=timezone.now() - datetime.timedelta(hours=6),
    ).exists()
    if recent:
        return
    _notify(
        user, 'blocked',
        "Limit tugadi — to'lov talab qilindi",
        "Yangi e'lon/mahsulot qo'shish uchun limit paketi sotib oling.",
        severity='critical',
    )


def _apply_threshold_rules(user, limit):
    """`threshold` qoidalari bo'yicha ogohlantirishlarni yuboradi.

    Har bir chegaradan o'tilganda (va o'sha davr ichida hali xabar
    yuborilmagan bo'lsa) foydalanuvchiga xabar yaratiladi. Takroriylikning
    oldini olish uchun limitning oxirgi yangilanishidan (yoki yaratilishidan)
    buyon o'sha chegaraga oid xabar bor-yo'qligi tekshiriladi.
    """
    from .models import LimitNotification
    from . import rules

    if limit.quantity == 0:
        return
    percent = limit.usage_percent
    since = limit.last_renewed_at or limit.created_at
    for rule in rules.threshold_rules(_group_of(user)):
        if rule.threshold_percent > percent:
            continue
        already = LimitNotification.objects.filter(
            user=user, kind='warning', percent=rule.threshold_percent,
            created_at__gte=since,
        ).exists()
        if already:
            continue
        _notify(
            user, 'warning',
            f"«{limit.name or 'Limit'}» {rule.threshold_percent}% ishlatildi",
            f"Limitdan {percent}% foydalandingiz ({limit.used}/{limit.quantity}). "
            "Kerak bo'lsa qo'shimcha limit paketi sotib oling.",
            severity=rule.severity, percent=rule.threshold_percent,
        )


def _notify_after_consume(user, limit):
    from .models import LimitNotification

    if limit.remaining == 0:
        # Bir marta ogohlantirish uchun takroriylikni tekshiramiz.
        already = LimitNotification.objects.filter(
            user=user, kind='exhausted',
            created_at__gte=limit.created_at,
        ).exists()
        if not already:
            _notify(
                user, 'exhausted',
                f"«{limit.name or 'Limit'}» tugadi",
                "Yangi limit paketi sotib olib davom etishingiz mumkin.",
                severity='critical', percent=100,
            )
    elif limit.remaining == 1:
        already = LimitNotification.objects.filter(
            user=user, kind='low',
            created_at__gte=limit.created_at,
        ).exists()
        if not already:
            _notify(
                user, 'low',
                f"«{limit.name or 'Limit'}» tugash arafasida",
                "Faqat 1 ta joy qoldi. Yangi paket sotib olishni o'ylab ko'ring.",
                severity='warning', percent=limit.usage_percent,
            )
    # Admin sozlagan foizli chegaralar bo'yicha qo'shimcha ogohlantirishlar.
    _apply_threshold_rules(user, limit)


def _payment_required_payload(user, kind, amount, used, limit, missing):
    return {
        'error': "Faol limit tugadi. Davom etish uchun limit paketi sotib oling.",
        'code': 'payment_required',
        'kind': kind,
        'used': used,
        'limit': limit,
        'amount': amount,
        'missing': missing,
        'quota': get_quota_status(user),
    }


def enforce_quota(user, kind, amount=1):
    """Yangi e'lon/mahsulot yaratishdan oldin limitni tekshiradi.

    - Faol limit va joy yetarli bo'lsa — ruxsat beriladi va joy kamaytiriladi.
    - Vaqt asosidagi paket ochiq bo'lsa — muddat ichida cheklovsiz ruxsat.
    - Limit tugagan yoki umuman bo'lmasa — :class:`PaymentRequired` (HTTP 402)
      ko'tariladi, javobda mavjud paketlar ro'yxati qaytadi.

    Parametrlar
    -----------
    user : foydalanuvchi
    kind : str — `listing`/`material` yoki sinonim (`property`/`product`).
    amount : int — bir vaqtda band qilinadigan joylar soni (standart 1).

    Diqqat: funksiya ataylab atomik blok bilan o'ralmagan. Limit tugaganda
    yoziladigan `blocked` jurnal yozuvi `PaymentRequired` ko'tarilganda ham
    saqlanib qolishi kerak. Faqat joy kamaytiriladigan qism atomik bajariladi.
    """
    from .models import QuotaLog

    # Kirish parametrlarini tekshiramiz (aniq xatolik xabarlari bilan).
    kind = normalize_kind(kind)
    amount = normalize_amount(amount)

    if user is None or not getattr(user, 'is_authenticated', False):
        return {'allowed': True, 'unlimited': True, 'used': None, 'limit': None, 'kind': kind}

    if is_privileged(user):
        logger.debug("quota: admin uchun cheklov yo'q (user=%s)", getattr(user, 'id', None))
        return {'allowed': True, 'unlimited': True, 'used': None, 'limit': None, 'kind': kind}

    _expire_limits(user)
    limit = active_limit(user, kind)

    # 0) Birinchi e'lon bepul: bu turda faol limit yo'q va foydalanuvchi
    #    hali bu turda hech narsa joylashtirmagan (yoki xizmat uchun —
    #    hech qanday xizmat yo'q). Yangi foydalanuvchi birinchi e'lonini
    #    limit sotib olmasdan joylay oladi.
    if limit is None and count_used(user, kind) == 0:
        QuotaLog.objects.create(
            user=user, kind=kind, action='allowed', used=0, limit=0, remaining=0,
            detail="Birinchi e'lon bepul",
        )
        logger.info("quota allowed (first free): user=%s kind=%s",
                    getattr(user, 'id', None), kind)
        return {
            'allowed': True, 'unlimited': False, 'free_first': True,
            'used': 0, 'limit': 0, 'remaining': None, 'kind': kind,
            'expires_at': None,
        }

    # 1) Xizmat (usta/arxitektor) e'lonlari — vaqt chegarasi asosida.
    #    Faqat faol limit mavjudligi tekshiriladi (joy sarflanmaydi);
    #    e'lonning amal qilish muddati limit muddatidan olinadi.
    if kind == 'service':
        if limit is None:
            _log_blocked(user, kind, 0, 0, "Faol limit yo'q — paket sotib olish kerak")
            _notify_blocked(user)
            logger.warning("quota blocked (service, no limit): user=%s",
                           getattr(user, 'id', None))
            raise PaymentRequired(
                _payment_required_payload(user, kind, amount, used=0, limit=0, missing=amount)
            )
        QuotaLog.objects.create(
            user=user, kind=kind, action='allowed', used=limit.used,
            limit=limit.quantity, remaining=limit.remaining or 0,
        )
        logger.info("quota allowed (service): user=%s limit=%s",
                    getattr(user, 'id', None), limit.id)
        return {
            'allowed': True, 'unlimited': False, 'used': limit.used,
            'limit': limit.quantity, 'remaining': limit.remaining,
            'limit_id': limit.id, 'kind': kind,
            'expires_at': limit.expires_at,
        }

    # 2) Faol limit umuman yo'q — yangi paket sotib olish kerak.
    if limit is None:
        _log_blocked(user, kind, 0, 0, "Faol limit yo'q — paket sotib olish kerak")
        _notify_blocked(user)
        logger.warning("quota blocked (no active limit): user=%s kind=%s",
                       getattr(user, 'id', None), kind)
        raise PaymentRequired(
            _payment_required_payload(user, kind, amount, used=0, limit=0, missing=amount)
        )

    # 3) Vaqt asosidagi "cheksiz" paket — muddat ichida cheklovsiz.
    if limit.quantity == 0:
        QuotaLog.objects.create(
            user=user, kind=kind, action='allowed', used=limit.used,
            limit=0, remaining=0,
        )
        logger.info("quota allowed (time unlimited): user=%s kind=%s",
                    getattr(user, 'id', None), kind)
        return {
            'allowed': True, 'unlimited': False, 'unlimited_in_period': True,
            'used': limit.used, 'limit': 0, 'remaining': None,
            'limit_id': limit.id, 'kind': kind,
        }

    # 3) Joy yetarli ko'rinsa ham, shartli atomik UPDATE bilan himoyalanamiz:
    #    `used__lte=F('quantity') - amount` shartini bir vaqtda qo'llab, race
    #    condition (TOCTOU) natijasida limitdan oshib ketishning oldini olamiz.
    if limit.remaining >= amount:
        with transaction.atomic():
            UserLimit = limit.__class__
            updated = UserLimit.objects.filter(
                pk=limit.pk, used__lte=F('quantity') - amount,
            ).update(used=F('used') + amount)
        if updated:
            limit.refresh_from_db(fields=['used'])
            QuotaLog.objects.create(
                user=user, kind=kind, action='allowed', used=limit.used,
                limit=limit.quantity, remaining=limit.remaining or 0,
            )
            _notify_after_consume(user, limit)
            logger.info("quota allowed: user=%s kind=%s used=%s limit=%s",
                        getattr(user, 'id', None), kind, limit.used, limit.quantity)
            return {
                'allowed': True, 'unlimited': False, 'used': limit.used,
                'limit': limit.quantity, 'remaining': limit.remaining,
                'limit_id': limit.id, 'kind': kind,
            }
        # `updated == 0` — parallel so'rov joyni allaqachon egallab bo'lgan,
        # shuning uchun eng so'nggi holatni olib, "joy yetmaydi" yo'liga o'tamiz.
        limit.refresh_from_db(fields=['used'])

    # 4) Joy yetmaydi — to'lov talab qilinadi.
    missing = amount - limit.remaining
    _log_blocked(user, kind, limit.used, limit.quantity,
                 f"Limit tugadi (yetmayapti: {missing})")
    _notify_blocked(user)
    logger.warning("quota blocked: user=%s kind=%s used=%s limit=%s missing=%s",
                   getattr(user, 'id', None), kind, limit.used, limit.quantity, missing)
    raise PaymentRequired(
        _payment_required_payload(
            user, kind, amount, used=limit.used, limit=limit.quantity, missing=missing,
        )
    )
