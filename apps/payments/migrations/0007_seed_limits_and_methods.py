"""Boshlang'ich limit siyosatlari va to'lov usullarini yaratadi."""
from decimal import Decimal

from django.db import migrations


DEFAULT_POLICIES = [
    # (guruh, e'lon limiti, mahsulot limiti, e'lon narxi, mahsulot narxi)
    ('default', 3, 3, '20000.00', '10000.00'),
    ('customer', 3, 3, '20000.00', '10000.00'),
    ('seller', 10, 20, '15000.00', '5000.00'),
    ('builder', 10, 10, '15000.00', '10000.00'),
    ('repairman', 5, 5, '20000.00', '10000.00'),
    ('architect', 8, 8, '18000.00', '10000.00'),
]

DEFAULT_METHODS = [
    ('payme', 'Payme', 1, "Payme orqali to'lovni onlayn amalga oshiring."),
    ('card', "Kartaga o'tkazma", 2, "Karta raqamiga o'tkazma qilib, chekni yuklang."),
    ('click', 'Click', 3, "Click orqali to'lovni amalga oshiring."),
]


def seed(apps, schema_editor):
    LimitPolicy = apps.get_model('payments', 'LimitPolicy')
    PaymentMethod = apps.get_model('payments', 'PaymentMethod')

    for group, max_l, max_m, price_l, price_m in DEFAULT_POLICIES:
        LimitPolicy.objects.get_or_create(
            group=group,
            defaults={
                'max_listings': max_l,
                'max_materials': max_m,
                'extra_listing_price': Decimal(price_l),
                'extra_material_price': Decimal(price_m),
                'is_active': True,
            },
        )

    for code, name, order, instructions in DEFAULT_METHODS:
        PaymentMethod.objects.get_or_create(
            code=code,
            defaults={
                'name': name,
                'sort_order': order,
                'is_active': True,
                'instructions': instructions,
            },
        )


def unseed(apps, schema_editor):
    LimitPolicy = apps.get_model('payments', 'LimitPolicy')
    PaymentMethod = apps.get_model('payments', 'PaymentMethod')
    LimitPolicy.objects.filter(group__in=[g for g, *_ in DEFAULT_POLICIES]).delete()
    PaymentMethod.objects.filter(code__in=[c for c, *_ in DEFAULT_METHODS]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('payments', '0006_limitpolicy_paymentmethod_payment_credits_and_more'),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
