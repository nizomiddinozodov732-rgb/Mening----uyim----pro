"""Limitlarni vaqt oralig'i asosida avtomatik yangilash.

`auto_renew=True` va `period_days > 0` bo'lgan limitning muddati tugaganda
uning `expires_at`i davr bo'yicha oldinga suriladi va `used` nolga tushiriladi
(yangi davr boshlanadi). Har bir yangilanish `QuotaLog`ga va foydalanuvchi
xabarlariga yoziladi, shu sababli jarayon to'liq kuzatiladi.

Modul ikki rejimda ishlaydi:

- **Lazy** — so'rov paytida (`quota.enforce_quota`/`get_quota_status`) shu
  foydalanuvchi uchun muddati kelgan limitlar avtomatik yangilanadi.
- **Batch** — `renew_due_limits()` barcha foydalanuvchilar bo'yicha (cron
  yoki `manage.py renew_limits` buyrug'i orqali) yangilaydi.
"""
import datetime
import logging

from django.utils import timezone

logger = logging.getLogger('apps.payments.quota')


def _advance(expires_at, period_days, now):
    """Muddatni `now`dan keyingi eng yaqin davr chegarasiga suradi.

    Server uzoq vaqt to'xtab qolgan bo'lsa ham bir necha davr oldinga
    suriladi (cheksiz sikldan himoya bilan).
    """
    step = datetime.timedelta(days=period_days)
    new_expires = expires_at
    guard = 0
    while new_expires <= now and guard < 1000:
        new_expires += step
        guard += 1
    return new_expires


def renew_limit(limit, now=None):
    """Bitta limitni davr bo'yicha yangilaydi (yangilangan bo'lsa `True`)."""
    from .models import QuotaLog, notify

    now = now or timezone.now()
    if not (limit.auto_renew and limit.period_days and limit.expires_at):
        return False
    if limit.expires_at > now:
        return False

    limit.expires_at = _advance(limit.expires_at, limit.period_days, now)
    limit.used = 0
    limit.renewed_count = (limit.renewed_count or 0) + 1
    limit.last_renewed_at = now
    limit.is_active = True
    limit.save(update_fields=[
        'expires_at', 'used', 'renewed_count', 'last_renewed_at', 'is_active',
    ])
    remaining = limit.remaining or 0
    QuotaLog.objects.create(
        user=limit.user, kind='limit', action='limit_renewed',
        used=0, limit=limit.quantity, remaining=remaining,
        detail=f"«{limit.name or 'Limit'}» avtomatik yangilandi "
               f"({limit.renewed_count}-marta)",
    )
    notify(
        limit.user, 'renewed',
        f"«{limit.name or 'Limit'}» yangilandi",
        f"Yangi davr boshlandi: {limit.quantity or 'Cheksiz'} ta joy • "
        f"muddat: {limit.period_days} kun",
        severity='info',
    )
    logger.info("limit renewed: id=%s user=%s count=%s", limit.id,
                getattr(limit.user, 'id', None), limit.renewed_count)
    return True


def renew_due_limits(user=None, now=None):
    """Muddati kelgan avtomatik yangilanadigan limitlarni yangilaydi.

    `user` berilmasa — barcha foydalanuvchilar bo'yicha (cron uchun ishlaydi).
    Yangilangan limitlar sonini qaytaradi.
    """
    from .models import UserLimit

    now = now or timezone.now()
    qs = UserLimit.objects.filter(
        is_active=True, auto_renew=True, period_days__gt=0,
        expires_at__isnull=False, expires_at__lte=now,
    ).select_related('user')
    if user is not None:
        qs = qs.filter(user=user)

    count = 0
    for limit in qs:
        if renew_limit(limit, now=now):
            count += 1
    return count
