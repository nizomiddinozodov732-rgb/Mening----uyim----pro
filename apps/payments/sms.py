"""Bank SMS xabarlarini tahlil qilib, kartaga o'tkazmani to'lovga bog'lash.

Telefondagi forwarder ilova bank SMS'ini `/api/v1/payments/sms-webhook/`ga
yuboradi. Bu modul SMS matnidan to'lovni topadi va uni tasdiqlaydi.

Moslashtirish usuli: har bir karta to'loviga **noyob summa** beriladi
(`generate_payable_amount`). SMS matnidagi summalar shu noyob summalar bilan
solishtiriladi — bu karta raqami/telefon raqamlari bilan adashtirmaslikni
ta'minlaydi va noto'g'ri moslashtirish ehtimolini yo'q qiladi.
"""
import re
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from .models import Payment, SmsInbox

# To'lov yaratilganidan keyin qancha vaqt ichida SMS kelishi mumkin.
MATCH_WINDOW_HOURS = 48

# Bo'shliq turlari (oddiy, NBSP, narrow NBSP).
_SPACE_RE = re.compile(r'[\s\u00a0\u202f]')
_AMOUNT_RE = re.compile(
    r'(\d[\d\s\u00a0\u202f]{2,15}[.,]\d{2})\s*(?:so\'?m|сум|uzs)',
    re.IGNORECASE,
)


def normalize(text):
    """SMS matnini solishtirishga tayyorlaydi (bo'shliqlarsiz, nuqtali)."""
    return _SPACE_RE.sub('', text or '').replace(',', '.')


def find_matching_payment(text):
    """Matnda kutilayotgan noyob summani qidiradi. `Payment` yoki `None`."""
    normalized = normalize(text)
    if not normalized:
        return None
    since = timezone.now() - timedelta(hours=MATCH_WINDOW_HOURS)
    candidates = Payment.objects.filter(
        method='card',
        status='pending',
        payable_amount__isnull=False,
        created_at__gte=since,
    ).order_by('created_at')
    for payment in candidates:
        if f'{payment.payable_amount:.2f}' in normalized:
            return payment
    return None


def extract_amount(text):
    """SMS matnidan taxminiy summani ajratadi (faqat jurnal uchun)."""
    match = _AMOUNT_RE.search(text or '')
    if not match:
        return None
    try:
        return Decimal(normalize(match.group(1))).quantize(Decimal('0.01'))
    except (InvalidOperation, ValueError):
        return None


def register_sms(text):
    """SMS'ni jurnalga yozadi va (topilsa) to'lovni avtomatik tasdiqlaydi."""
    payment = find_matching_payment(text)
    entry = SmsInbox.objects.create(
        raw_text=text or '',
        parsed_amount=extract_amount(text),
        matched_payment=payment,
        is_matched=payment is not None,
    )
    if payment is not None:
        payment.approve()
    return entry
