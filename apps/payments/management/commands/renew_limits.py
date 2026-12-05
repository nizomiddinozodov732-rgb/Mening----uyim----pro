"""Vaqt oralig'i asosida avtomatik yangilanadigan limitlarni yangilash.

Cron yoki tashqi scheduler orqali muntazam ishga tushiriladi:

    python manage.py renew_limits

Odatiy rejimda (lazy) `enforce_quota`/`get_quota_status` chaqirilganda ham
muddati kelgan limitlar yangilanadi; bu buyruq esa barcha foydalanuvchilar
bo'yicha oldindan (proaktiv) yangilab qo'yadi.
"""
from django.core.management.base import BaseCommand

from apps.payments.renewal import renew_due_limits


class Command(BaseCommand):
    help = "Muddati kelgan avtomatik yangilanadigan limitlarni yangilaydi"

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run', action='store_true',
            help="Yangilashni bajarmasdan, faqat nomzodlar sonini ko'rsatadi.",
        )

    def handle(self, *args, **options):
        if options.get('dry_run'):
            from django.utils import timezone
            from apps.payments.models import UserLimit

            now = timezone.now()
            count = UserLimit.objects.filter(
                is_active=True, auto_renew=True, period_days__gt=0,
                expires_at__isnull=False, expires_at__lte=now,
            ).count()
            self.stdout.write(f"Yangilanishga nomzod limitlar: {count}")
            return

        count = renew_due_limits()
        self.stdout.write(
            self.style.SUCCESS(f"Yangilangan limitlar soni: {count}")
        )
