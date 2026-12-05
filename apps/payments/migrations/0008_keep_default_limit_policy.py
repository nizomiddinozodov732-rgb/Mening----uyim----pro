"""Limit siyosatlarini faqat `default`ga qoldiradi.

Sabab: limitlar super admin tomonidan boshqarilishi kerak. Boshida faqat
`default` (barcha foydalanuvchilar uchun umumiy) siyosat mavjud bo'ladi,
qolgan guruhlar uchun limitlar super admin tomonidan qo'lda qo'shiladi.
Guruh uchun alohida siyosat bo'lmasa, `LimitPolicy.for_user` avtomatik
`default`ga qaytadi.
"""
from django.db import migrations


def keep_default(apps, schema_editor):
    LimitPolicy = apps.get_model('payments', 'LimitPolicy')
    LimitPolicy.objects.exclude(group='default').delete()
    LimitPolicy.objects.get_or_create(group='default')


def noop(apps, schema_editor):
    """Orqaga qaytarishda guruhlar tiklanmaydi (seed migratsiyasi 0007da)."""
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('payments', '0007_seed_limits_and_methods'),
    ]

    operations = [
        migrations.RunPython(keep_default, noop),
    ]
