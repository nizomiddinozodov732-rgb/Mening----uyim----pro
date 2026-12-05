"""Mavjud limit paketlari va limitlarga to'g'ri `kind` qiymatini o'rnatadi.

`kind` maydoni keyinroq qo'shilgani uchun 0013'da yaratilgan boshlang'ich
paketlar sukut bo'yicha `listing` bo'lib qolgan edi. Ushbu migratsiya guruh
bo'yicha to'g'ri kontent turini tiklaydi:

- `repairman`, `architect` → `service` (vaqt chegarasi)
- `builder` → `material` (e'lonlar soni)
- `customer`, `seller` → `listing` (e'lonlar soni)
"""
from django.db import migrations


GROUP_KIND = {
    'repairman': 'service',
    'architect': 'service',
    'builder': 'material',
    'customer': 'listing',
    'seller': 'listing',
}


def fix_kind(apps, schema_editor):
    LimitPlan = apps.get_model('payments', 'LimitPlan')
    UserLimit = apps.get_model('payments', 'UserLimit')

    for group, kind in GROUP_KIND.items():
        plan_type = 'time' if kind == 'service' else 'count'
        LimitPlan.objects.filter(group=group).update(kind=kind, plan_type=plan_type)

    # Paketga bog'langan limitlarni paket turiga moslashtiramiz (paketsizlar
    # `any` bo'lib qoladi — bu barcha turlar uchun amal qiladi).
    for plan in LimitPlan.objects.all().iterator():
        UserLimit.objects.filter(plan=plan).update(kind=plan.kind)


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('payments', '0015_limitplan_kind_userlimit_kind_alter_limitrule_kind_and_more'),
    ]

    operations = [
        migrations.RunPython(fix_kind, noop),
    ]
