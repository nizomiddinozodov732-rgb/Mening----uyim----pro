"""Boshlang'ich (standart) limit paketlarini yaratadi.

Har bir foydalanuvchi guruhi uchun:

- bitta **bepul boshlang'ich** paket (`is_default=True`) — foydalanuvchi
  birinchi kirishida avtomatik beriladi;
- sotib olish mumkin bo'lgan **pullik** paketlar — limit tugaganda
  foydalanuvchi qo'shimcha limit sotib olishi uchun.

Son asosidagi guruhlar (`count`): `customer`, `seller`, `builder`.
Vaqt asosidagi guruhlar (`time`): `repairman`, `architect` (oylik/yillik).
"""
from decimal import Decimal

from django.db import migrations


# (guruh, nom, limit turi, miqdor, muddat_kun, narx, standart?, tartib)
DEFAULT_PLANS = [
    # ── Son asosidagi guruhlar ─────────────────────────────────
    ('customer', "Mijoz — boshlang'ich (bepul)", 'count', 3, 0, '0.00', True, 10),
    ('customer', 'Mijoz — 20 ta e\'lon', 'count', 20, 0, '30000.00', False, 20),
    ('seller', "Sotuvchi — boshlang'ich (bepul)", 'count', 10, 0, '0.00', True, 10),
    ('seller', "Sotuvchi PRO — 50 ta e'lon", 'count', 50, 0, '50000.00', False, 20),
    ('builder', "Quruvchi — boshlang'ich (bepul)", 'count', 10, 0, '0.00', True, 10),
    ('builder', "Quruvchi PRO — 50 ta e'lon", 'count', 50, 0, '50000.00', False, 20),
    # ── Vaqt asosidagi guruhlar ────────────────────────────────
    ('repairman', "Usta — 1 oylik (bepul)", 'time', 5, 30, '0.00', True, 10),
    ('repairman', "Usta — 1 oylik cheksiz", 'time', 0, 30, '50000.00', False, 20),
    ('repairman', "Usta — 1 yillik cheksiz", 'time', 0, 365, '500000.00', False, 30),
    ('architect', "Me'mor — 1 oylik (bepul)", 'time', 8, 30, '0.00', True, 10),
    ('architect', "Me'mor — 1 oylik cheksiz", 'time', 0, 30, '50000.00', False, 20),
    ('architect', "Me'mor — 1 yillik cheksiz", 'time', 0, 365, '500000.00', False, 30),
]


def seed(apps, schema_editor):
    LimitPlan = apps.get_model('payments', 'LimitPlan')
    for group, name, plan_type, quantity, duration_days, price, is_default, order in DEFAULT_PLANS:
        LimitPlan.objects.get_or_create(
            group=group, name=name,
            defaults={
                'plan_type': plan_type,
                'quantity': quantity,
                'duration_days': duration_days,
                'price': Decimal(price),
                'is_active': True,
                'is_default': is_default,
                'sort_order': order,
            },
        )


def unseed(apps, schema_editor):
    LimitPlan = apps.get_model('payments', 'LimitPlan')
    for group, name, *_ in DEFAULT_PLANS:
        LimitPlan.objects.filter(group=group, name=name).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('payments', '0012_limitplan_is_default_alter_limitplan_plan_type_and_more'),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
