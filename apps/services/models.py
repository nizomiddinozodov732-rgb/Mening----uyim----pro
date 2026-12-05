from django.conf import settings
from django.db import models
from django.utils import timezone


class ServiceProvider(models.Model):
    """Xizmat ko'rsatuvchilar e'lonlari - Usta, Me'mor, Quruvchi.

    Bir foydalanuvchi bir nechta xizmat e'lonini joylashtirishi mumkin
    (masalan, ham usta, ham me'mor sifatida). Har bir e'lonning amal qilish
    muddati (`expires_at`) limit paketidan olinadi; muddat tugasa e'lon
    saytda ko'rinmaydi, yangi limit sotib olinishi bilan tiklanadi.
    """

    KIND_CHOICES = [
        ('repairman', "Ta'mirlovchi usta"),
        ('architect', "Me'mor"),
        ('builder', 'Quruvchi'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='service_providers',
    )
    # Xizmat turi (usta/me'mor/quruvchi) — qaysi bo'limda ko'rinishini belgilaydi.
    kind = models.CharField(max_length=20, choices=KIND_CHOICES, default='repairman')
    specialization = models.CharField(max_length=255)
    experience_years = models.IntegerField(default=0)
    bio = models.TextField(blank=True)
    hourly_rate = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    completed_projects = models.IntegerField(default=0)
    is_available = models.BooleanField(default=True)
    portfolio_images = models.JSONField(default=list, blank=True)
    skills = models.JSONField(default=list, blank=True)
    # E'lonning amal qilish muddati (`None` — muddatsiz).
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.get_full_name()} - {self.specialization}"

    @property
    def is_expired(self):
        """E'lon muddati tugaganmi."""
        return bool(self.expires_at and self.expires_at <= timezone.now())

    @property
    def is_visible(self):
        """E'lon saytda ko'rinadimi (faol va muddati o'tmagan)."""
        return self.is_available and not self.is_expired


class ServiceRequest(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Kutilmoqda'),
        ('accepted', 'Qabul qilindi'),
        ('in_progress', 'Jarayonda'),
        ('completed', 'Bajarildi'),
        ('cancelled', 'Bekor qilindi'),
    ]
    client = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='service_requests')
    provider = models.ForeignKey(ServiceProvider, on_delete=models.CASCADE, related_name='requests')
    description = models.TextField()
    budget = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"So'rov: {self.client} → {self.provider}"
