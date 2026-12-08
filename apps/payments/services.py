"""Limitlarni dasturiy (programmatic) boshqarish servislari.

Bu modul limit berish, o'zgartirish va bekor qilish uchun yagona kanaldir:
admin API ham, boshqaruv buyruqlari ham, boshqa kod ham shu funksiyalardan
foydalanadi. Har bir amal `QuotaLog`ga va (kerak bo'lsa) foydalanuvchi
xabarlariga yoziladi — shu sababli o'zgarishlar to'liq kuzatiladi.
"""
import datetime
import logging

from django.utils import timezone

logger = logging.getLogger('apps.payments.quota')


def _group_of(user):
    return getattr(user, 'profession', None) or 'customer'


def grant_user_limit(user, *, name, quantity, plan_type=None, kind=None,
                     duration_days=0, auto_renew=False, period_days=0,
                     source='manual', note='', plan=None, payment=None, by=None,
                     notify_user=True, notify_kind='granted'):
    """Foydalanuvchiga yangi limit beradi (yagona kanal).

    Parametrlar
    -----------
    user : foydalanuvchi
    name : limit nomi
    quantity : jami joy (0 = cheksiz)
    plan_type : `count`/`time`; berilmasa guruhga qarab aniqlanadi.
    kind : `listing`/`material`/`service`; berilmasa paketdan yoki guruhdan
        aniqlanadi (`any` — barcha turlar uchun umumiy).
    duration_days : amal qilish muddati (kun). 0 = muddatsiz.
    auto_renew : muddat tugaganda avtomatik yangilansinmi.
    period_days : yangilanish davri (kun). `auto_renew` uchun kerak.
    source : `manual`/`rule`/`purchase`/`default`.
    note : izoh (ixtiyoriy).
    by : amalni bajargan admin (ixtiyoriy).
    notify_kind : xabar turi (`granted`/`purchased`).

    Qaytaradi: yaratilgan `UserLimit`.
    """
    from .models import LimitPlan, QuotaLog, UserLimit, notify
    from . import rules

    quantity = max(int(quantity or 0), 0)
    duration_days = max(int(duration_days or 0), 0)
    period_days = max(int(period_days or 0), 0)
    if plan_type is None:
        plan_type = LimitPlan.GROUP_PLAN_TYPES.get(_group_of(user), 'count')
    # Kontent turi: paketdan yoki foydalanuvchi guruhidan aniqlanadi.
    if not kind:
        kind = getattr(plan, 'kind', None) or LimitPlan.GROUP_DEFAULT_KIND.get(
            _group_of(user), 'any',
        )
    # `max_quantity` qoidasi bo'lsa — beriladigan miqdor shu chegara bilan
    # cheklanadi (cheksiz = 0 bundan mustasno).
    cap = rules.max_quantity(_group_of(user))
    if cap is not None and quantity > cap:
        quantity = cap
    # Avtomatik yangilanish uchun davr bo'lmasa, muddatning o'zi davr bo'ladi.
    if auto_renew and not period_days:
        period_days = duration_days

    expires_at = None
    if duration_days:
        expires_at = timezone.now() + datetime.timedelta(days=duration_days)

    limit = UserLimit.objects.create(
        user=user, plan=plan, payment=payment, plan_type=plan_type, kind=kind,
        name=name or 'Limit', quantity=quantity, expires_at=expires_at,
        auto_renew=bool(auto_renew), period_days=period_days if auto_renew else 0,
        source=source, note=note or '', is_active=True,
    )
    QuotaLog.objects.create(
        user=user, kind='limit', action='credits_added',
        limit=quantity, remaining=limit.remaining or 0,
        detail=f"«{limit.name}» limiti berildi "
               f"({limit.get_source_display().lower()})"
               + (f" — admin: {getattr(by, 'username', '')}" if by else ""),
    )
    if notify_user:
        if limit.auto_renew and limit.period_days:
            when = f"har {limit.period_days} kunda yangilanadi"
        elif duration_days:
            when = f"muddat: {duration_days} kun"
        else:
            when = 'muddatsiz'
        notify(
            user, notify_kind, f"«{limit.name}» limiti berildi",
            f"{quantity or 'Cheksiz'} ta joy • {when}",
            severity='info', percent=0,
        )
    logger.info("limit granted: user=%s name=%s qty=%s by=%s",
                getattr(user, 'id', None), limit.name, quantity,
                getattr(by, 'id', None))
    return limit


def adjust_user_limit(limit, *, quantity=None, used=None, expires_at=None,
                      auto_renew=None, period_days=None, is_active=None,
                      name=None, note=None, by=None, reason=''):
    """Mavjud limitni qo'lda yoki dasturiy o'zgartiradi."""
    from .models import QuotaLog, notify

    changed = {}
    if quantity is not None:
        limit.quantity = max(int(quantity), 0)
        changed['quantity'] = limit.quantity
    if used is not None:
        limit.used = max(int(used), 0)
        changed['used'] = limit.used
    if expires_at is not None:
        limit.expires_at = expires_at
        changed['expires_at'] = expires_at
    if auto_renew is not None:
        limit.auto_renew = bool(auto_renew)
        changed['auto_renew'] = limit.auto_renew
    if period_days is not None:
        limit.period_days = max(int(period_days), 0)
        changed['period_days'] = limit.period_days
    if is_active is not None:
        limit.is_active = bool(is_active)
        changed['is_active'] = limit.is_active
    if name is not None:
        limit.name = name
        changed['name'] = name
    if note is not None:
        limit.note = note
        changed['note'] = note

    update_fields = list(changed.keys()) or None
    if update_fields:
        limit.save(update_fields=update_fields)

    QuotaLog.objects.create(
        user=limit.user, kind='limit', action='adjusted',
        used=limit.used, limit=limit.quantity, remaining=limit.remaining or 0,
        detail=(reason or "Limit qo'lda o'zgartirildi")
               + (f" — admin: {getattr(by, 'username', '')}" if by else ""),
    )
    notify(
        limit.user, 'adjusted', f"«{limit.name or 'Limit'}» o'zgartirildi",
        reason or ("Limit parametrlari yangilandi: "
                   + ', '.join(f"{k}={v}" for k, v in changed.items())),
        severity='info', percent=limit.usage_percent,
    )
    logger.info("limit adjusted: id=%s by=%s changes=%s",
                limit.id, getattr(by, 'id', None), list(changed.keys()))
    return limit


def revoke_user_limit(limit, by=None, reason=''):
    """Limitni bekor qiladi (faolsizlantiradi)."""
    from .models import QuotaLog

    limit.is_active = False
    limit.save(update_fields=['is_active'])
    QuotaLog.objects.create(
        user=limit.user, kind='limit', action='credits_revoked',
        used=limit.used, limit=limit.quantity, remaining=limit.remaining or 0,
        detail=(reason or f"«{limit.name or 'Limit'}» bekor qilindi")
               + (f" — admin: {getattr(by, 'username', '')}" if by else ""),
    )
    logger.info("limit revoked: id=%s by=%s", limit.id, getattr(by, 'id', None))
    return limit
