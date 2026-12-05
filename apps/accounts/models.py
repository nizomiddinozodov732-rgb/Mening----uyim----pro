import hashlib

from django.db import models
from django.contrib.auth.models import AbstractUser


# Telegram uslubidagi avtomatik avatar uchun rang palitrasi. Foydalanuvchi
# profil rasmi yuklamaganda ismining bosh harflari shu ranglardan biri
# (foydalanuvchi uchun barqaror tarzda tanlanadi) ustida ko'rsatiladi.
AVATAR_COLORS = [
    '#1d4ed8', '#0891b2', '#0d9488', '#16a34a', '#65a30d',
    '#ca8a04', '#ea580c', '#dc2626', '#e11d48', '#c026d3',
    '#9333ea', '#7c3aed', '#4f46e5', '#0284c7', '#059669',
]


class User(AbstractUser):
    """Custom User model with profession support"""
    
    PROFESSION_CHOICES = [
        ('customer', 'Oddiy mijoz'),
        ('seller', 'Sotuvchi'),
        ('builder', 'Quruvchi'),
        ('repairman', "Ta'mirlovchi usta"),
        ('architect', "Me'mor"),
    ]
    
    phone = models.CharField(max_length=20, blank=True)
    telegram = models.CharField(max_length=100, blank=True, help_text="Telegram username yoki havola")
    whatsapp = models.CharField(max_length=50, blank=True, help_text="WhatsApp telefon raqam")
    instagram = models.CharField(max_length=100, blank=True, help_text="Instagram profil nomi")
    profession = models.CharField(max_length=20, choices=PROFESSION_CHOICES, default='customer')
    avatar = models.ImageField(upload_to='avatars/', blank=True, null=True)
    bio = models.TextField(blank=True)
    rating = models.FloatField(default=0)
    rating_count = models.IntegerField(default=0)
    is_verified = models.BooleanField(default=False)
    is_online = models.BooleanField(default=False)
    last_seen = models.DateTimeField(auto_now=True)

    # Obuna holati (to'lov tasdiqlanganda faollashadi).
    is_subscribed = models.BooleanField(default=False)
    subscription_end = models.DateTimeField(null=True, blank=True)

    # To'lovdan olingan qo'shimcha e'lon/mahsulot kvotasi (bonus).
    bonus_listings = models.IntegerField(default=0)
    bonus_materials = models.IntegerField(default=0)

    # Admin levels
    is_admin = models.BooleanField(default=False)
    is_super_admin = models.BooleanField(default=False)

    # End-to-End shifrlash (E2E) uchun ochiq kalit (ECDH P-256, JWK formatida).
    # Maxfiy kalit hech qachon serverga yuborilmaydi — faqat foydalanuvchi
    # qurilmasida (brauzerda) saqlanadi. Server faqat shifrlangan matnni ko'radi.
    public_key = models.TextField(
        blank=True, default='',
        help_text="E2E shifrlash uchun ochiq kalit (ECDH P-256, JWK)"
    )

    class Meta:
        ordering = ['-date_joined']

    def __str__(self):
        return f"{self.get_full_name()} ({self.get_profession_display()})"

    @property
    def initials(self):
        """Avatar uchun bosh harflar (ism + familiya, bo'lmasa username)."""
        first = (self.first_name or '').strip()
        last = (self.last_name or '').strip()
        if first or last:
            letters = (first[:1] + last[:1]).strip()
        else:
            letters = (self.username or '?')[:1]
        return (letters or '?').upper()

    @property
    def avatar_color(self):
        """Avatar uchun barqaror (tasodifiy ko'rinishdagi) fon rangi."""
        key = f"{self.pk or ''}:{self.username or ''}"
        index = int(hashlib.md5(key.encode('utf-8')).hexdigest(), 16) % len(AVATAR_COLORS)
        return AVATAR_COLORS[index]

    @property
    def is_admin_user(self):
        """Imtiyozli (admin yoki super admin) foydalanuvchi.

        S-AUTHZ-1: admin tekshiruvi bir joyda markazlashtiriladi — permission
        klasslari va view'lar shu property orqali ishlaydi (izchillik uchun).
        """
        return bool(
            self.is_admin or self.is_super_admin
            or self.is_staff or self.is_superuser
        )

    @property
    def is_super_admin_user(self):
        """Faqat super admin (yoki Django superuser)."""
        return bool(self.is_super_admin or self.is_superuser)

    def update_rating(self):
        from apps.ratings.models import Rating
        # Reytinglar bo'sh bo'lganda ham qiymatlarni 0ga qaytaramiz —
        # aks holda o'chirilgandan keyin eski reyting qolib ketadi.
        agg = Rating.objects.filter(target_user=self).aggregate(
            avg=models.Avg('stars'), count=models.Count('id')
        )
        avg = agg['avg']
        self.rating = round(avg, 2) if avg is not None else 0
        self.rating_count = agg['count'] or 0
        self.save(update_fields=['rating', 'rating_count'])
