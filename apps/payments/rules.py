"""Moslashuvchan limit qoidalari dvigateli.

`LimitRule` yozuvlaridan amaliy sozlamalarni chiqarib beradi. Qoidalar
guruh (rol) va kvota turiga bog'lanadi; bir xil turdagi bir nechta qoida mos
kelsa, eng yuqori `priority` ga ega qoida qo'llaniladi.

Qo'llab-quvvatlanadigan qoida turlari:

- `auto_grant` — guruh uchun avtomatik beriladigan limit parametrlari.
- `auto_renew` — vaqt asosidagi limitlar uchun sukut bo'yicha yangilanish.
- `threshold` — ogohlantirish chegaralari (foizda).
- `max_quantity` — berilishi mumkin bo'lgan maksimal miqdor chegarasi.
"""


def serialize_rule(rule):
    """Qoidani API uchun lug'atga aylantiradi."""
    return {
        'id': rule.id,
        'name': rule.name,
        'group': rule.group,
        'group_display': rule.get_group_display(),
        'rule_type': rule.rule_type,
        'rule_type_display': rule.get_rule_type_display(),
        'kind': rule.kind,
        'kind_display': rule.get_kind_display(),
        'threshold_percent': rule.threshold_percent,
        'severity': rule.severity,
        'severity_display': rule.get_severity_display(),
        'quantity': rule.quantity,
        'period_days': rule.period_days,
        'auto_renew': rule.auto_renew,
        'priority': rule.priority,
        'is_active': rule.is_active,
        'created_at': rule.created_at,
        'updated_at': rule.updated_at,
    }


def effective_rule(rule_type, group, kind=None):
    """Turi va guruh bo'yicha eng muhim (priority) mos qoida."""
    from .models import LimitRule
    return LimitRule.matching(rule_type, group, kind).first()


def auto_grant_config(group, kind=None):
    """Guruh uchun avtomatik limit berish sozlamalari (yoki `None`)."""
    rule = effective_rule('auto_grant', group, kind)
    if rule is None:
        return None
    return {
        'name': rule.name,
        'quantity': rule.quantity,
        'period_days': rule.period_days,
        'auto_renew': rule.auto_renew,
        'kind': rule.kind,
    }


def renew_config(group, kind=None):
    """Guruh uchun sukut bo'yicha yangilanish sozlamalari (yoki `None`)."""
    rule = effective_rule('auto_renew', group, kind)
    if rule is None:
        return None
    return {'auto_renew': rule.auto_renew, 'period_days': rule.period_days}


def threshold_rules(group, kind=None):
    """Guruh uchun faol ogohlantirish chegarasi qoidalari (priority bo'yicha)."""
    from .models import LimitRule
    return list(LimitRule.matching('threshold', group, kind))


def max_quantity(group, kind=None):
    """Berilishi mumkin bo'lgan maksimal miqdor (cheklovsiz bo'lsa `None`)."""
    rule = effective_rule('max_quantity', group, kind)
    if rule is None or rule.quantity == 0:
        return None
    return rule.quantity
