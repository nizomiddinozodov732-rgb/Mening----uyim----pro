import datetime
import logging
import random
import secrets
from decimal import Decimal

from django.db import models
from django.db.models import Q
from django.conf import settings
from django.utils import timezone
from apps.properties.models import Property

# Obuna rejalari: narx (so'm) va davomiyligi (kun).
# Narx `Decimal` — modeldagi `amount` (decimal_places=2) bilan bir xil ko'rinishda
# saqlanadi, shunda API har doim '50000.00' kabi izchil formatni qaytaradi.
SUBSCRIPTION_PLANS = {
    'monthly': {'price': Decimal('50000.00'), 'days': 30},
    'yearly': {'price': Decimal('500000.00'), 'days': 365},
}


class Payment(models.Model):
    METHOD_CHOICES = [
        ('payme', 'Payme'),
        ('card', "Kartaga o'tkazma"),
        ('click', 'Click'),
        ('uzum', 'Uzum Bank'),
        ('visa', 'Visa'),
        ('mastercard', 'MasterCard'),
    ]
    STATUS_CHOICES = [
        ('pending', 'Kutilmoqda'),
        ('completed', 'Muvaffaqiyatli'),
        ('cancelled', 'Bekor qilingan'),
        ('failed', 'Xato'),
    ]
    PLAN_CHOICES = [
        ('monthly', 'Oylik'),
        ('yearly', 'Yillik'),
    ]
    # To'lov nima uchun amalga oshirilayotgani: obuna, limit paketi yoki
    # (eski) limitdan oshgan qo'shimcha e'lon/mahsulot kvotasi.
    KIND_CHOICES = [
        ('subscription', 'Obuna'),
        ('limit', 'Limit paketi'),
        ('listing', "Uy e'lonlari"),
        ('material', 'Qurilish materiallari'),
        ('service', "Usta/arxitektor xizmatlari"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='payments')
    property = models.ForeignKey(Property, on_delete=models.SET_NULL, null=True, blank=True, related_name='payments')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=20, choices=METHOD_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    transaction_id = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # ── Payme (Paycom) Merchant API ────────────────────────────────
    # `order_id` — Payme'ga yuboriladigan hisob raqami (account.order_id).
    # U bizning tomonda to'lovni aniqlash uchun yagona kalit bo'lib xizmat qiladi.
    order_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    plan = models.CharField(max_length=10, choices=PLAN_CHOICES, blank=True)
    # To'lov turi va sotib olinayotgan qo'shimcha kvota soni.
    kind = models.CharField(max_length=15, choices=KIND_CHOICES, default='subscription')
    credits = models.PositiveIntegerField(default=0)
    # `kind='limit'` bo'lganda — sotib olinayotgan limit paketi.
    limit_plan = models.ForeignKey(
        'LimitPlan', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='payments',
    )
    payme_transaction_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    # Vaqtlar Payme talabiga ko'ra millisekundlarda saqlanadi.
    payme_create_time = models.BigIntegerField(null=True, blank=True)
    payme_perform_time = models.BigIntegerField(null=True, blank=True)
    payme_cancel_time = models.BigIntegerField(null=True, blank=True)
    # 1 — yaratilgan, 2 — bajarilgan, -1 — bekor, -2 — bajarilgandan keyin bekor.
    payme_state = models.SmallIntegerField(null=True, blank=True)
    payme_reason = models.IntegerField(null=True, blank=True)

    # ── Kartaga o'tkazma (SMS-forward orqali tasdiqlash) ───────────
    # `payable_amount` — foydalanuvchi o'tkazishi kerak bo'lgan noyob summa
    # (obuna narxi + takrorlanmas tiyin qismi), bank SMS'idan to'lovni
    # aniq topish uchun. `amount` — obunaning haqiqiy narxi.
    payable_amount = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    user_card_last4 = models.CharField(max_length=4, blank=True)
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='confirmed_payments',
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['-created_at']),
        ]

    def __str__(self):
        return f"{self.user.username} - {self.amount} so'm ({self.method})"

    def get_plan_days(self):
        # Diqqat: `plan_days`ni @property qilib bo'lmaydi — yuqoridagi `property`
        # (ForeignKey) maydoni class nomlar fazosida builtin `property`ni soya qiladi.
        return SUBSCRIPTION_PLANS.get(self.plan, SUBSCRIPTION_PLANS['monthly'])['days']

    def activate_subscription(self):
        """To'lov muvaffaqiyatli bo'lganda foydalanuvchi obunasini uzaytiradi."""
        user = self.user
        now = timezone.now()
        current_end = user.subscription_end if user.subscription_end and user.subscription_end > now else now
        user.subscription_end = current_end + datetime.timedelta(days=self.get_plan_days())
        user.is_subscribed = True
        user.save(update_fields=['is_subscribed', 'subscription_end'])

    def grant_credits(self):
        """To'lov muvaffaqiyatli bo'lganda qo'shimcha e'lon/mahsulot kvotasini beradi."""
        if self.kind not in ('listing', 'material') or not self.credits:
            return
        field = 'bonus_materials' if self.kind == 'material' else 'bonus_listings'
        setattr(self.user, field, (getattr(self.user, field) or 0) + self.credits)
        self.user.save(update_fields=[field])
        # O'zgarishni limit jurnaliga yozamiz (kuzatuv/tarix uchun).
        QuotaLog.objects.create(
            user=self.user, kind=self.kind, action='credits_added',
            detail=f"{self.credits} ta qo'shimcha kvota qo'shildi (to'lov #{self.pk})",
        )

    def revoke_credits(self):
        """Bajarilgandan keyin bekor qilinsa — berilgan kvotani qaytarib oladi."""
        if self.kind not in ('listing', 'material') or not self.credits:
            return
        field = 'bonus_materials' if self.kind == 'material' else 'bonus_listings'
        setattr(self.user, field, max(0, (getattr(self.user, field) or 0) - self.credits))
        self.user.save(update_fields=[field])
        QuotaLog.objects.create(
            user=self.user, kind=self.kind, action='credits_revoked',
            detail=f"{self.credits} ta qo'shimcha kvota olib qo'yildi (to'lov #{self.pk} bekor qilindi)",
        )

    def apply_entitlement(self):
        """To'lov turiga qarab imtiyozni beradi (obuna, limit yoki kvota)."""
        if self.kind == 'subscription' and self.plan:
            self.activate_subscription()
        elif self.kind == 'limit' and self.limit_plan:
            self.grant_limit()
        else:
            self.grant_credits()

    def revoke_entitlement(self):
        """Bekor qilingan to'lov imtiyozini qaytarib oladi."""
        if self.kind == 'subscription' and self.plan:
            self.revoke_subscription()
        elif self.kind == 'limit':
            self.revoke_limit()
        else:
            self.revoke_credits()

    def grant_limit(self):
        """To'lov muvaffaqiyatli bo'lganda limit paketini faollashtiradi.

        Paketdan foydalanuvchi uchun faol `UserLimit` yaratiladi. Paketda
        muddat (`duration_days`) ko'rsatilgan bo'lsa, o'sha kundan keyin
        limit avtomatik kuchini yo'qotadi. Paket vaqt oralig'i bo'yicha
        (`period_days > 0`) belgilangan bo'lsa — har davr boshida limit
        avtomatik yangilanadi. Guruh uchun `auto_renew` qoidasi mavjud
        bo'lsa ham yangilanish yoqiladi. Barchasi yagona `services` kanali
        orqali bajariladi.
        """
        plan = self.limit_plan
        if plan is None:
            return None

        from .rules import renew_config
        from .services import grant_user_limit

        group = plan.group
        renew = renew_config(group) or {}

        if plan.period_days:
            # Vaqt oralig'i bo'yicha paket: qaytalanuvchi davr.
            auto_renew = True
            period_days = plan.period_days
            duration_days = plan.period_days
        else:
            duration_days = plan.duration_days
            auto_renew = bool(renew.get('auto_renew') and plan.duration_days)
            period_days = renew.get('period_days') or plan.duration_days

        return grant_user_limit(
            self.user, name=plan.name, quantity=plan.quantity,
            plan_type=plan.plan_type, duration_days=duration_days,
            auto_renew=auto_renew, period_days=period_days if auto_renew else 0,
            source='purchase', plan=plan, payment=self, notify_kind='purchased',
            note=f"To'lov #{self.pk} orqali sotib olindi",
        )

    def revoke_limit(self):
        """Bekor qilingan to'lov orqali berilgan limitni o'chiradi."""
        qs = UserLimit.objects.filter(payment=self, is_active=True)
        if qs.exists():
            qs.update(is_active=False)
            QuotaLog.objects.create(
                user=self.user, kind='limit', action='credits_revoked',
                detail=f"«{self.limit_plan.name if self.limit_plan else 'Limit'}» "
                       f"limiti bekor qilindi (to'lov #{self.pk})",
            )

    def revoke_subscription(self):
        """To'lov bajarilgandan keyin bekor qilinsa (Payme state = -2) —
        qo'shilgan kunlarni qaytarib oladi."""
        user = self.user
        if user.subscription_end:
            new_end = user.subscription_end - datetime.timedelta(days=self.get_plan_days())
        else:
            new_end = None
        if new_end and new_end > timezone.now():
            user.subscription_end = new_end
        else:
            user.subscription_end = None
            user.is_subscribed = False
        user.save(update_fields=['is_subscribed', 'subscription_end'])

    # ── Kartaga o'tkazmani tasdiqlash / rad etish ─────────────────

    def approve(self, by=None):
        """Kartaga o'tkazma tasdiqlandi (SMS yoki admin) — obuna faollashadi.

        Takroriy chaqiruvga chidamli (idempotent).
        """
        if self.status == 'completed':
            return
        self.status = 'completed'
        self.confirmed_at = timezone.now()
        if by is not None:
            self.confirmed_by = by
        self.save(update_fields=['status', 'confirmed_at', 'confirmed_by'])
        self.apply_entitlement()

    def reject(self, by=None):
        """Kartaga o'tkazma rad etildi — obuna berilmaydi."""
        if self.status in ('completed', 'failed'):
            return
        self.status = 'failed'
        self.confirmed_at = timezone.now()
        if by is not None:
            self.confirmed_by = by
        self.save(update_fields=['status', 'confirmed_at', 'confirmed_by'])


def generate_payable_amount(base_amount):
    """Noyob summa yasaydi: narxga takrorlanmas tiyin qismini qo'shadi.

    Masalan `50 000.00` → `50 000.37`. Bu bank SMS'idagi summani faol
    to'lovlardan biri bilan aniq bog'lash imkonini beradi.
    """
    base = Decimal(base_amount).quantize(Decimal('0.01'))
    used = set(
        Payment.objects.filter(method='card', status='pending')
        .exclude(payable_amount=None)
        .values_list('payable_amount', flat=True)
    )
    for _ in range(99):
        candidate = base + Decimal(random.randint(1, 99)) / 100
        if candidate not in used:
            return candidate
    # 99 ta urinishda ham noyob summa topilmadi — ogohlantirib, asosiy summani
    # qaytaramiz (funksiya ishlashda davom etadi).
    logging.getLogger(__name__).warning(
        "generate_payable_amount: noyob summa topilmadi (base=%s, faol=%s)",
        base, len(used),
    )
    return base


class PaymentSettings(models.Model):
    """To'lov qabul qilish sozlamalari (super admin boshqaradi)."""

    # E'lon joylashtirish uchun global to'lov nazorati
    listing_payment_enabled = models.BooleanField(
        default=False,
        help_text="Yoqilsa, yangi e'lon joylashtirish uchun to'lov talab qilinadi"
    )
    listing_fee = models.DecimalField(
        max_digits=12, decimal_places=2, default=Decimal('50000.00'),
        help_text="Bitta e'lon joylashtirish narxi (so'm)"
    )

    # Kartaga o'tkazma
    card_enabled = models.BooleanField(default=False)
    card_number = models.CharField(max_length=25, blank=True)
    card_holder = models.CharField(max_length=120, blank=True)
    card_bank = models.CharField(max_length=120, blank=True)

    # SMS-forward orqali avtomatik tasdiqlash
    sms_auto_confirm = models.BooleanField(default=True)
    # Android forwarder ilovasi shu token bilan autentifikatsiya qilinadi.
    sms_token = models.CharField(max_length=64, blank=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "To'lov sozlamalari"
        verbose_name_plural = "To'lov sozlamalari"

    def __str__(self):
        return "To'lov sozlamalari"

    def save(self, *args, **kwargs):
        self.pk = 1
        if not self.sms_token:
            self.sms_token = secrets.token_urlsafe(32)
        super().save(*args, **kwargs)

    @classmethod
    def get_settings(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class SmsInbox(models.Model):
    """Bank SMS xabarlari jurnali (mos kelmaganlari admin ko'rigi uchun)."""

    raw_text = models.TextField()
    parsed_amount = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    matched_payment = models.ForeignKey(
        Payment, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='sms_messages',
    )
    is_matched = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{'✓' if self.is_matched else '✗'} {self.parsed_amount or '?'} ({self.created_at:%Y-%m-%d %H:%M})"


class PaymentMethod(models.Model):
    """Admin boshqaradigan to'lov usullari (qo'shish/tahrirlash/o'chirish)."""

    code = models.SlugField(
        max_length=30, unique=True,
        help_text="Unikal kod (masalan: payme, card, click)",
    )
    name = models.CharField(max_length=100, help_text="Foydalanuvchiga ko'rinadigan nom")
    is_active = models.BooleanField(default=True)
    instructions = models.TextField(
        blank=True, help_text="To'lov bo'yicha qo'llanma (foydalanuvchiga ko'rsatiladi)"
    )
    sort_order = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['sort_order', 'name']
        verbose_name = "To'lov usuli"
        verbose_name_plural = "To'lov usullari"

    def __str__(self):
        return f"{self.name} ({self.code})"


class LimitPlan(models.Model):
    """Admin qo'lda yaratadigan limit paketi.

    Har bir paket ma'lum bir foydalanuvchi guruhiga (kasbiga) mo'ljallangan
    va barcha qiymatlari qo'lda kiritiladi (hech narsa avtomatik hisoblanmaydi).

    - `count` turi — sotuvchi va boshqa guruhlar uchun: paket `quantity` ta
      e'lon/mahsulot beradi va `duration_days` kun amal qiladi.
    - `time` turi — ustalar va me'morlar uchun: paket `duration_days` kun
      (kunlik/oylik/yillik) amal qiladi va shu muddat ichida `quantity` ta
      e'lon yuklashga ruxsat beradi (`quantity = 0` bo'lsa — muddat ichida
      cheksiz).

    Ikkita limit mezoni qo'llab-quvvatlanadi:

    - **E'lonlar soni bo'yicha** — `period_days = 0`: paket `quantity` ta
      e'lon beradi (muddatsiz yoki `duration_days` kun amal qiladi).
    - **Vaqt oralig'i bo'yicha** — `period_days > 0`: har bir davr
      (kuniga=1, haftasiga=7, oyiga=30) boshida hisob nolga tushadi va
      `quantity` ta amal qaytadan ruxsat etiladi (avtomatik yangilanadi).

    Guruh va limit turi mosligi: ustalar (`repairman`) va me'morlar
    (`architect`) — vaqt asosida (kunlik/oylik/yillik), qolgan guruhlar —
    e'lonlar soni asosida.

    `is_default` — super admin guruh uchun belgilaydigan standart paket:
    foydalanuvchi birinchi kirishida shu paketdan limit avtomatik beriladi.
    """

    PLAN_TYPE_CHOICES = [
        ('count', "E'lonlar soni asosida"),
        ('time', 'Vaqt asosida (kunlik/oylik/yillik)'),
    ]
    GROUP_CHOICES = [
        ('customer', 'Oddiy mijoz'),
        ('seller', 'Sotuvchi'),
        ('builder', 'Quruvchi'),
        ('repairman', "Ta'mirlovchi usta"),
        ('architect', "Me'mor"),
    ]
    # Guruh uchun majburiy limit turi (ustalar/me'morlar — vaqt, qolganlar — son).
    GROUP_PLAN_TYPES = {
        'repairman': 'time',
        'seller': 'count',
        'builder': 'count',
        'architect': 'time',
        'customer': 'count',
    }
    # Kontent turi (e'lon turi) — usta/arxitektor uchun `service` (vaqt
    # chegarasi), uy va qurilish materiallari uchun `listing`/`material`
    # (e'lonlar soni chegarasi).
    KIND_CHOICES = [
        ('listing', "Uy e'lonlari"),
        ('material', 'Qurilish materiallari'),
        ('service', "Usta/arxitektor xizmatlari"),
    ]
    # Guruh (foydalanuvchi turi) uchun sukut bo'yicha kontent turi.
    GROUP_DEFAULT_KIND = {
        'customer': 'listing',
        'seller': 'listing',
        'builder': 'material',
        'repairman': 'service',
        'architect': 'service',
    }

    group = models.CharField(max_length=20, choices=GROUP_CHOICES)
    # Paket qaysi turdagi e'lon uchun ekani (narx va limit turini belgilaydi).
    # Sukut bo'yicha bo'sh — saqlashda guruhga qarab avtomatik aniqlanadi.
    kind = models.CharField(
        max_length=10, choices=KIND_CHOICES, default='', blank=True,
        help_text="Paket qaysi turdagi e'lonlar uchun (uy/material/xizmat).",
    )
    name = models.CharField(max_length=120, help_text="Paket nomi (masalan: 1 oylik usta)")
    plan_type = models.CharField(max_length=10, choices=PLAN_TYPE_CHOICES)
    quantity = models.PositiveIntegerField(
        default=1,
        help_text="Paket beradigan e'lon/mahsulot soni (0 = cheksiz)",
    )
    duration_days = models.PositiveIntegerField(
        default=30, help_text="Amal qilish muddati (kun). 0 = muddatsiz",
    )
    # Takrorlanuvchi davr (kun): 0 = bir martalik (davrsiz), >0 = har davr
    # boshida hisob nolga tushadi (kuniga=1, haftasiga=7, oyiga=30). Shu
    # orqali "vaqt oralig'i bo'yicha limit" mezoni belgilanadi.
    period_days = models.PositiveIntegerField(
        default=0,
        help_text="Takrorlanuvchi davr (kun). 0 = davrsiz, 1 = kuniga, 7 = haftasiga, 30 = oyiga",
    )
    price = models.DecimalField(
        max_digits=12, decimal_places=2, help_text="Paket narxi (so'm)",
    )
    is_active = models.BooleanField(default=True)
    is_default = models.BooleanField(
        default=False,
        help_text="Guruh uchun standart paket: birinchi kirishida shu paket beriladi.",
    )
    sort_order = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['group', 'sort_order', 'price']
        verbose_name = "Limit paketi"
        verbose_name_plural = "Limit paketlari"

    def __str__(self):
        return f"{self.name} ({self.get_group_display()})"

    def save(self, *args, **kwargs):
        # Guruhga mos kontent turini va limit turini majburiy qo'llaymiz
        # (chalkashlik bo'lmasligi uchun qiymatlar saqlashda keltiriladi).
        if not self.kind:
            self.kind = self.GROUP_DEFAULT_KIND.get(self.group, 'listing')
        # Xizmat e'lonlari — vaqt chegarasi, qolganlar — e'lonlar soni.
        self.plan_type = 'time' if self.kind == 'service' else 'count'
        super().save(*args, **kwargs)
        # Har bir guruh va tur uchun faqat bitta standart paket bo'lishi kerak.
        if self.is_default:
            LimitPlan.objects.filter(
                group=self.group, kind=self.kind, is_default=True,
            ).exclude(pk=self.pk).update(is_default=False)

    @classmethod
    def default_for_group(cls, group, kind=None):
        """Guruh (va ixtiyoriy tur) uchun standart (avtomatik) faol paket."""
        qs = cls.objects.filter(group=group, is_default=True, is_active=True)
        if kind is not None:
            qs = qs.filter(kind=kind)
        return qs.first()

    @property
    def duration_label(self):
        """Muddatni o'qishga qulay ko'rinishda qaytaradi (oy/yil/kun)."""
        if not self.duration_days:
            return 'Muddatsiz'
        if self.duration_days % 365 == 0:
            years = self.duration_days // 365
            return f"{years} yil"
        if self.duration_days % 30 == 0:
            months = self.duration_days // 30
            return f"{months} oy"
        return f"{self.duration_days} kun"

    @property
    def is_recurring(self):
        """Limit vaqt oralig'i bo'yicha (takrorlanuvchi davr) belgilanganmi."""
        return bool(self.period_days)

    @property
    def period_label(self):
        """Davrni o'qishga qulay ko'rinishda qaytaradi (kuniga/haftasiga/oyiga)."""
        if not self.period_days:
            return 'Davrsiz'
        if self.period_days == 1:
            return 'Kuniga'
        if self.period_days == 7:
            return 'Haftasiga'
        if self.period_days == 30:
            return 'Oyiga'
        if self.period_days % 30 == 0:
            months = self.period_days // 30
            return f"{months} oyda bir"
        return f"{self.period_days} kunda bir"

    @classmethod
    def plans_for(cls, user):
        """Foydalanuvchi guruhi uchun faol paketlar."""
        group = getattr(user, 'profession', None) or 'customer'
        return cls.objects.filter(group=group, is_active=True)


class LimitRule(models.Model):
    """Moslashuvchan qoidalar to'plami (super admin boshqaradi).

    Har bir qoida guruh (rol) va kvota turiga bog'lanadi va avtomatik
    boshqaruv harakatlarini belgilaydi:

    - `auto_grant` — guruh uchun avtomatik beriladigan limit parametrlari
      (miqdor, muddat, avtomatik yangilanish). Standart paket mavjud
      bo'lmaganda ham limit berish imkonini yaratadi.
    - `threshold` — ogohlantirish chegarasi: foydalanish `threshold_percent`
      foizga yetganda foydalanuvchiga xabar yuboriladi (`severity` bilan).
    - `auto_renew` — vaqt asosidagi limitlar uchun avtomatik yangilanish
      davri va sukut bo'yicha yoqilgan holati.
    - `max_quantity` — berilishi mumkin bo'lgan maksimal miqdor chegarasi
      (qo'lda berishda ham qo'llaniladi).

    Qoidalar `group='all'` bo'lsa barcha guruhlarga, aks holda faqat shu
    guruhga tegishli. Bir nechta qoida mos kelsa, `priority` bo'yicha eng
    yuqorisi (`priority` katta — muhimroq) qo'llaniladi.
    """

    RULE_TYPE_CHOICES = [
        ('auto_grant', 'Avtomatik limit berish'),
        ('threshold', 'Ogohlantirish chegarasi'),
        ('auto_renew', 'Avtomatik yangilash'),
        ('max_quantity', 'Maksimal miqdor chegarasi'),
    ]
    SEVERITY_CHOICES = [
        ('info', "Ma'lumot"),
        ('warning', 'Ogohlantirish'),
        ('critical', 'Muhim'),
    ]
    KIND_CHOICES = [
        ('any', 'Barcha turlar'),
        ('listing', "Uy e'lonlari"),
        ('material', 'Qurilish materiallari'),
        ('service', "Usta/arxitektor xizmatlari"),
    ]

    # `GROUP_CHOICES` LimitPlan'dan olinadi (`all` — barcha guruhlar).
    GROUP_CHOICES = [('all', 'Barcha guruhlar')] + LimitPlan.GROUP_CHOICES

    name = models.CharField(max_length=120, help_text="Qoida nomi")
    group = models.CharField(max_length=20, choices=GROUP_CHOICES, default='all')
    rule_type = models.CharField(max_length=20, choices=RULE_TYPE_CHOICES)
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default='any')
    threshold_percent = models.PositiveSmallIntegerField(
        default=80, help_text="Ogohlantirish chegarasi (foizda, `threshold` uchun)",
    )
    severity = models.CharField(
        max_length=10, choices=SEVERITY_CHOICES, default='warning',
    )
    quantity = models.PositiveIntegerField(
        default=0, help_text="Miqdor (0 = cheksiz / cheklovsiz)",
    )
    period_days = models.PositiveIntegerField(
        default=0, help_text="Davr yangilanishi (kun). 0 = davrsiz",
    )
    auto_renew = models.BooleanField(
        default=False, help_text="Avtomatik yangilansinmi",
    )
    priority = models.IntegerField(default=0, help_text="Yuqoriroq — muhimroq")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-priority', 'group', 'rule_type']
        indexes = [
            models.Index(fields=['rule_type', 'group', 'is_active']),
        ]
        verbose_name = 'Limit qoidasi'
        verbose_name_plural = 'Limit qoidalari'

    def __str__(self):
        return f"{self.name} ({self.get_group_display()})"

    @classmethod
    def active_rules(cls):
        """Barcha faol qoidalar (priority bo'yicha — muhimrog'i oldin)."""
        return cls.objects.filter(is_active=True).order_by('-priority', 'id')

    @classmethod
    def matching(cls, rule_type, group, kind=None):
        """Turi va guruh bo'yicha mos keladigan faol qoidalar.

        `group` (rol) mos kelishi yoki `all` bo'lishi shart. `kind` berilsa,
        qoida turi `any` yoki shu turga mos bo'lishi kerak.
        """
        qs = cls.active_rules().filter(rule_type=rule_type)
        if group is not None:
            qs = qs.filter(Q(group=group) | Q(group='all'))
        if kind is not None:
            qs = qs.filter(Q(kind='any') | Q(kind=kind))
        return qs


class UserLimit(models.Model):
    """Foydalanuvchining faol limiti (sotib olingan yoki admin bergan).

    `quantity = 0` — cheksiz e'lon (odatda vaqt asosidagi paketlarda).
    `expires_at = None` — muddatsiz (odatda son asosidagi paketlarda).
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='limits'
    )
    plan = models.ForeignKey(
        LimitPlan, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='user_limits',
    )
    payment = models.ForeignKey(
        Payment, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='granted_limits',
    )
    # Limit qanday berilgani (kuzatuv va hisobot uchun muhim).
    SOURCE_CHOICES = [
        ('default', 'Standart (avtomatik)'),
        ('purchase', 'Sotib olingan'),
        ('manual', "Admin (qo'lda)"),
        ('rule', 'Qoida asosida'),
    ]
    plan_type = models.CharField(
        max_length=10, choices=LimitPlan.PLAN_TYPE_CHOICES, default='count'
    )
    # Limit qaysi turdagi e'lonlar uchun (`listing`/`material`/`service`).
    # `any` — barcha turlar uchun umumiy limit (eski yozuvlar uchun).
    KIND_CHOICES = [
        ('any', 'Barcha turlar'),
        ('listing', "Uy e'lonlari"),
        ('material', 'Qurilish materiallari'),
        ('service', "Usta/arxitektor xizmatlari"),
    ]
    kind = models.CharField(
        max_length=10, choices=KIND_CHOICES, default='any',
        help_text="Limit qaysi turdagi e'lonlarga tegishli.",
    )
    name = models.CharField(max_length=120, blank=True)
    quantity = models.PositiveIntegerField(default=0, help_text="Jami joy (0 = cheksiz)")
    used = models.PositiveIntegerField(default=0)
    starts_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    # ── Vaqt oralig'i asosida avtomatik yangilanish ─────────────
    auto_renew = models.BooleanField(
        default=False, help_text="Muddat tugaganda avtomatik yangilanadi",
    )
    period_days = models.PositiveIntegerField(
        default=0, help_text="Yangilanish davri (kun). 0 = yangilanmaydi",
    )
    renewed_count = models.PositiveIntegerField(default=0)
    last_renewed_at = models.DateTimeField(null=True, blank=True)
    source = models.CharField(max_length=10, choices=SOURCE_CHOICES, default='manual')
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'is_active', '-created_at']),
            # Avtomatik yangilanishga nomzodlarni tez topish uchun.
            models.Index(fields=['is_active', 'auto_renew', 'expires_at']),
        ]
        verbose_name = "Foydalanuvchi limiti"
        verbose_name_plural = "Foydalanuvchi limitlari"

    def __str__(self):
        return f"{self.user.username} — {self.name or 'Limit'}"

    @property
    def is_expired(self):
        return bool(self.expires_at and self.expires_at <= timezone.now())

    @property
    def remaining(self):
        """Qolgan joy soni (cheksiz bo'lsa `None`)."""
        if self.quantity == 0:
            return None
        return max(self.quantity - self.used, 0)

    @property
    def is_valid(self):
        """Limit hozir amal qiladimi (faol, muddati o'tmagan, joyi bor)."""
        if not self.is_active or self.is_expired:
            return False
        if self.quantity == 0:
            return True
        return self.used < self.quantity

    @property
    def days_left(self):
        """Muddat tugashiga qolgan kun (muddatsiz bo'lsa `None`)."""
        if not self.expires_at:
            return None
        return max((self.expires_at - timezone.now()).days, 0)

    @property
    def usage_percent(self):
        """Ishlatilish foizi (cheksiz bo'lsa `0`)."""
        if self.quantity == 0:
            return 0
        return min(int(round(self.used * 100 / self.quantity)), 100)

    @property
    def next_renewal_at(self):
        """Keyingi avtomatik yangilanish vaqti (bo'lmasa `None`)."""
        if self.auto_renew and self.period_days:
            return self.expires_at
        return None


class LimitNotification(models.Model):
    """Foydalanuvchiga limit holati o'zgarishi haqida xabar.

    Limit berilganda, sotib olinganda, kam qolganda, tugaganda yoki muddati
    o'tganda avtomatik yaratiladi. Foydalanuvchi interfeysida ko'rsatiladi.
    """

    KIND_CHOICES = [
        ('granted', 'Limit berildi'),
        ('purchased', 'Limit sotib olindi'),
        ('renewed', 'Limit yangilandi'),
        ('adjusted', "Limit o'zgartirildi"),
        ('low', 'Limit kam qoldi'),
        ('warning', 'Limit ogohlantirishi'),
        ('exhausted', 'Limit tugadi'),
        ('expired', 'Limit muddati tugadi'),
        ('blocked', "To'lov talab qilindi"),
        ('paid', "To'lov tasdiqlandi"),
        ('rejected', "To'lov rad etildi"),
    ]
    SEVERITY_CHOICES = [
        ('info', "Ma'lumot"),
        ('warning', 'Ogohlantirish'),
        ('critical', 'Muhim'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='limit_notifications',
    )
    kind = models.CharField(max_length=15, choices=KIND_CHOICES)
    title = models.CharField(max_length=200)
    message = models.TextField(blank=True)
    severity = models.CharField(
        max_length=10, choices=SEVERITY_CHOICES, default='info',
    )
    # Xabar paytida limitdan foydalanish foizi (bo'lsa).
    percent = models.PositiveSmallIntegerField(null=True, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'is_read', '-created_at']),
        ]
        verbose_name = 'Limit xabari'
        verbose_name_plural = 'Limit xabarlari'

    def __str__(self):
        return f"{self.user.username} — {self.title}"


def notify(user, kind, title, message='', severity='info', percent=None):
    """Foydalanuvchiga limit holati haqida xabar yaratadi."""
    if user is None or not getattr(user, 'pk', None):
        return None
    return LimitNotification.objects.create(
        user=user, kind=kind, title=title, message=message,
        severity=severity, percent=percent,
    )


class QuotaLog(models.Model):
    """Limit holati jurnali — kim, qachon, nima uchun to'lov so'ralgani."""

    ACTION_CHOICES = [
        ('allowed', "Ruxsat berildi (limit ichida)"),
        ('credit_used', "Qo'shimcha kvota ishlatildi"),
        ('blocked', "Limit tugadi — to'lov talab qilindi"),
        ('credits_added', "To'lovdan keyin kvota qo'shildi"),
        ('credits_revoked', "To'lov bekor qilindi — kvota olib qo'yildi"),
        ('limit_expired', "Limit muddati tugadi"),
        ('limit_renewed', 'Limit avtomatik yangilandi'),
        ('adjusted', "Limit qo'lda o'zgartirildi"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='quota_logs'
    )
    kind = models.CharField(max_length=15, choices=Payment.KIND_CHOICES)
    action = models.CharField(max_length=20, choices=ACTION_CHOICES)
    used = models.IntegerField(default=0)
    limit = models.IntegerField(default=0)
    # Hodisa paytidagi qoldiq (hisobot/grafiklar uchun).
    remaining = models.IntegerField(default=0)
    detail = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', '-created_at']),
            # Tarix/statistika so'rovlarini tezlashtirish uchun (tur va amal
            # bo'yicha filtrlar eng ko'p ishlatiladi).
            models.Index(fields=['user', 'kind', '-created_at']),
            models.Index(fields=['user', 'action', '-created_at']),
        ]

    def __str__(self):
        return f"{self.user.username} — {self.get_action_display()}"
