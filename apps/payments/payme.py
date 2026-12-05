"""Payme (Paycom) Merchant API integratsiyasi.

Payme bizning bitta endpointga `JSON-RPC 2.0` so'rovlarini yuboradi:
`POST /api/v1/payments/payme/`. Autentifikatsiya — HTTP Basic, login har doim
`Paycom`, parol esa merchant kaliti (`settings.PAYME_KEY`).

Oqim: CheckPerformTransaction → CreateTransaction → PerformTransaction
(kerak bo'lsa CancelTransaction / CheckTransaction / GetStatement).

Diqqat: Payme summani **tiyin**da yuboradi (1 so'm = 100 tiyin).
"""
import base64
import hmac
import logging
from decimal import Decimal

from django.conf import settings
from django.db import transaction as db_transaction
from django.utils import timezone

from .models import Payment

logger = logging.getLogger(__name__)

# ── So'rov metodlari ────────────────────────────────────────────
METHOD_CHECK_PERFORM = 'CheckPerformTransaction'
METHOD_CREATE = 'CreateTransaction'
METHOD_PERFORM = 'PerformTransaction'
METHOD_CANCEL = 'CancelTransaction'
METHOD_CHECK = 'CheckTransaction'
METHOD_STATEMENT = 'GetStatement'

# ── Tranzaksiya holatlari ───────────────────────────────────────
STATE_CREATED = 1
STATE_COMPLETED = 2
STATE_CANCELLED = -1
STATE_CANCELLED_AFTER_COMPLETE = -2

# ── Xato kodlari ────────────────────────────────────────────────
ERR_AUTH = -32504
ERR_METHOD_NOT_FOUND = -32601
ERR_INVALID_REQUEST = -32600
ERR_INTERNAL = -32603
ERR_INVALID_AMOUNT = -31001
ERR_TRANSACTION_NOT_FOUND = -31003
ERR_UNABLE_TO_PERFORM = -31008
ERR_ORDER_NOT_FOUND = -31050
ERR_ORDER_ALREADY_PAID = -31051

ACCOUNT_FIELD = 'order_id'


def _msg(uz, ru, en):
    return {'uz': uz, 'ru': ru, 'en': en}


def _error(rpc_id, code, message, data=None):
    error = {'code': code, 'message': message}
    if data is not None:
        error['data'] = data
    return {'jsonrpc': '2.0', 'id': rpc_id, 'error': error}


def _result(rpc_id, result):
    return {'jsonrpc': '2.0', 'id': rpc_id, 'result': result}


def _amount_tiyin(amount):
    """So'mdagi summani tiyinga o'giradi (Payme tiyinda ishlaydi)."""
    return int((Decimal(amount) * 100).to_integral_value())


def build_pay_link(payment, lang='uz'):
    """Payme to'lov sahifasiga havola yasaydi.

    Format: https://checkout.paycom.uz/<base64(m=..;ac.order_id=..;a=..;l=..;c=..)>
    `a` — summa tiyinda (majburiy, aks holda Payme summani so'rab qoladi).
    """
    merchant_id = getattr(settings, 'PAYME_ID', '')
    if not merchant_id or not payment.order_id:
        return ''
    parts = [
        f'm={merchant_id}',
        f'ac.{ACCOUNT_FIELD}={payment.order_id}',
        f'a={_amount_tiyin(payment.amount)}',
        f'l={lang}',
    ]
    return_url = getattr(settings, 'PAYME_RETURN_URL', '')
    if return_url:
        parts.append(f'c={return_url}')
    raw = ';'.join(parts)
    encoded = base64.b64encode(raw.encode('utf-8')).decode('ascii')
    return f'https://checkout.paycom.uz/{encoded}'


def check_auth(request):
    """HTTP Basic sarlavhasi orqali Payme'ni tekshiradi."""
    key = getattr(settings, 'PAYME_KEY', '')
    if not key:
        logger.error("PAYME_KEY sozlanmagan — Payme so'rovi rad etildi.")
        return False
    header = request.META.get('HTTP_AUTHORIZATION', '')
    if not header.startswith('Basic '):
        return False
    try:
        decoded = base64.b64decode(header[len('Basic '):]).decode('utf-8')
    except (ValueError, UnicodeDecodeError):
        return False
    login, _, password = decoded.partition(':')
    return hmac.compare_digest(login, 'Paycom') and hmac.compare_digest(password, key)


class PaymeMerchantService:
    """Payme Merchant API metodlarini bajaradi."""

    def dispatch(self, method, params, rpc_id):
        handler = {
            METHOD_CHECK_PERFORM: self.check_perform_transaction,
            METHOD_CREATE: self.create_transaction,
            METHOD_PERFORM: self.perform_transaction,
            METHOD_CANCEL: self.cancel_transaction,
            METHOD_CHECK: self.check_transaction,
            METHOD_STATEMENT: self.get_statement,
        }.get(method)
        if handler is None:
            return _error(rpc_id, ERR_METHOD_NOT_FOUND, _msg('Metod topilmadi', 'Метод не найден', 'Method not found'))
        try:
            return handler(params, rpc_id)
        except (KeyError, TypeError, ValueError) as exc:
            logger.warning("Payme %s so'rovi noto'g'ri: %s", method, exc)
            return _error(rpc_id, ERR_INVALID_REQUEST, _msg("Noto'g'ri so'rov", 'Неверный запрос', 'Invalid request'))

    # ── Yordamchilar ────────────────────────────────────────────

    def _get_payment(self, params):
        """`account.order_id` bo'yicha to'lovni topadi. Topilmasa `None`."""
        account = params.get('account') or {}
        order_id = account.get(ACCOUNT_FIELD)
        if not order_id:
            return None
        return Payment.objects.filter(order_id=order_id).first()

    def _validate(self, payment, params, rpc_id):
        """To'lov va summani tekshiradi. Xato bo'lsa JSON-RPC javobi, aks holda None."""
        if payment is None:
            return _error(
                rpc_id, ERR_ORDER_NOT_FOUND,
                _msg('Hisob topilmadi', 'Счёт не найден', 'Account not found'),
                ACCOUNT_FIELD,
            )
        if payment.status == 'completed':
            return _error(
                rpc_id, ERR_ORDER_ALREADY_PAID,
                _msg("Hisob allaqachon to'langan", 'Счёт уже оплачен', 'Account already paid'),
                ACCOUNT_FIELD,
            )
        amount = params.get('amount')
        if amount is None or int(amount) != _amount_tiyin(payment.amount):
            return _error(
                rpc_id, ERR_INVALID_AMOUNT,
                _msg("Noto'g'ri summa", 'Неверная сумма', 'Invalid amount'),
                'amount',
            )
        return None

    def _transaction_payload(self, payment):
        return {
            'create_time': payment.payme_create_time or 0,
            'perform_time': payment.payme_perform_time or 0,
            'cancel_time': payment.payme_cancel_time or 0,
            'transaction': str(payment.id),
            'state': payment.payme_state or 0,
            'reason': payment.payme_reason,
        }

    # ── Asosiy metodlar ─────────────────────────────────────────

    def check_perform_transaction(self, params, rpc_id):
        payment = self._get_payment(params)
        error = self._validate(payment, params, rpc_id)
        if error:
            return error
        return _result(rpc_id, {'allow': True})

    def create_transaction(self, params, rpc_id):
        tx_id = params.get('id')
        if not tx_id:
            return _error(rpc_id, ERR_INVALID_REQUEST, _msg('Tranzaksiya ID yo\'q', 'Нет ID транзакции', 'Transaction id missing'))

        with db_transaction.atomic():
            payment = Payment.objects.select_for_update().filter(
                payme_transaction_id=tx_id
            ).first()
            # Idempotentlik: shu ID bilan tranzaksiya allaqachon yaratilgan.
            if payment is not None:
                return _result(rpc_id, {
                    'create_time': payment.payme_create_time or 0,
                    'transaction': str(payment.id),
                    'state': payment.payme_state,
                })

            payment = self._get_payment(params)
            error = self._validate(payment, params, rpc_id)
            if error:
                return error

            # Shu hisob bo'yicha boshqa faol tranzaksiya bo'lsa — bajarib bo'lmaydi.
            if payment.payme_state == STATE_CREATED and payment.payme_transaction_id:
                return _error(
                    rpc_id, ERR_UNABLE_TO_PERFORM,
                    _msg('Boshqa tranzaksiya faol', 'Есть активная транзакция', 'Another transaction is active'),
                )

            create_time = int(params.get('time') or timezone.now().timestamp() * 1000)
            payment.payme_transaction_id = tx_id
            payment.payme_create_time = create_time
            payment.payme_state = STATE_CREATED
            payment.payme_perform_time = None
            payment.payme_cancel_time = None
            payment.payme_reason = None
            payment.save(update_fields=[
                'payme_transaction_id', 'payme_create_time', 'payme_state',
                'payme_perform_time', 'payme_cancel_time', 'payme_reason',
            ])

        return _result(rpc_id, {
            'create_time': create_time,
            'transaction': str(payment.id),
            'state': STATE_CREATED,
        })

    def perform_transaction(self, params, rpc_id):
        tx_id = params.get('id')
        with db_transaction.atomic():
            payment = Payment.objects.select_for_update().filter(
                payme_transaction_id=tx_id
            ).first()
            if payment is None:
                return _error(
                    rpc_id, ERR_TRANSACTION_NOT_FOUND,
                    _msg('Tranzaksiya topilmadi', 'Транзакция не найдена', 'Transaction not found'),
                )
            # Idempotentlik: allaqachon bajarilgan.
            if payment.payme_state == STATE_COMPLETED:
                return _result(rpc_id, {
                    'perform_time': payment.payme_perform_time or 0,
                    'transaction': str(payment.id),
                    'state': STATE_COMPLETED,
                })
            if payment.payme_state != STATE_CREATED:
                return _error(
                    rpc_id, ERR_UNABLE_TO_PERFORM,
                    _msg('Tranzaksiyani bajarib bo\'lmaydi', 'Невозможно выполнить транзакцию', 'Unable to perform transaction'),
                )

            perform_time = int(timezone.now().timestamp() * 1000)
            payment.payme_perform_time = perform_time
            payment.payme_state = STATE_COMPLETED
            payment.status = 'completed'
            payment.save(update_fields=['payme_perform_time', 'payme_state', 'status'])

            # To'lov tasdiqlandi — obuna yoki qo'shimcha kvota beriladi.
            payment.apply_entitlement()

        return _result(rpc_id, {
            'perform_time': perform_time,
            'transaction': str(payment.id),
            'state': STATE_COMPLETED,
        })

    def cancel_transaction(self, params, rpc_id):
        tx_id = params.get('id')
        reason = params.get('reason')
        with db_transaction.atomic():
            payment = Payment.objects.select_for_update().filter(
                payme_transaction_id=tx_id
            ).first()
            if payment is None:
                return _error(
                    rpc_id, ERR_TRANSACTION_NOT_FOUND,
                    _msg('Tranzaksiya topilmadi', 'Транзакция не найдена', 'Transaction not found'),
                )
            # Allaqachon bekor qilingan — holatni o'zgarishsiz qaytaramiz.
            if payment.payme_state in (STATE_CANCELLED, STATE_CANCELLED_AFTER_COMPLETE):
                return _result(rpc_id, {
                    'cancel_time': payment.payme_cancel_time or 0,
                    'transaction': str(payment.id),
                    'state': payment.payme_state,
                })

            was_completed = payment.payme_state == STATE_COMPLETED
            cancel_time = int(timezone.now().timestamp() * 1000)
            payment.payme_cancel_time = cancel_time
            payment.payme_reason = reason
            payment.payme_state = (
                STATE_CANCELLED_AFTER_COMPLETE if was_completed else STATE_CANCELLED
            )
            payment.status = 'cancelled'
            payment.save(update_fields=[
                'payme_cancel_time', 'payme_reason', 'payme_state', 'status',
            ])

            # To'lov bajarilgandan keyin bekor qilinsa — imtiyoz qaytarib olinadi.
            if was_completed:
                payment.revoke_entitlement()

        return _result(rpc_id, {
            'cancel_time': cancel_time,
            'transaction': str(payment.id),
            'state': payment.payme_state,
        })

    def check_transaction(self, params, rpc_id):
        payment = Payment.objects.filter(payme_transaction_id=params.get('id')).first()
        if payment is None:
            return _error(
                rpc_id, ERR_TRANSACTION_NOT_FOUND,
                _msg('Tranzaksiya topilmadi', 'Транзакция не найдена', 'Transaction not found'),
            )
        return _result(rpc_id, self._transaction_payload(payment))

    def get_statement(self, params, rpc_id):
        try:
            time_from = int(params.get('from'))
            time_to = int(params.get('to'))
        except (TypeError, ValueError):
            return _error(
                rpc_id, ERR_INVALID_REQUEST,
                _msg("Vaqt oralig'i noto'g'ri", 'Неверный интервал времени', 'Invalid time range'),
            )
        payments = Payment.objects.filter(
            payme_create_time__gte=time_from,
            payme_create_time__lte=time_to,
        ).select_related('user').order_by('payme_create_time')
        transactions = [
            {
                'id': p.payme_transaction_id,
                'time': p.payme_create_time,
                'amount': _amount_tiyin(p.amount),
                'account': {ACCOUNT_FIELD: p.order_id},
                **self._transaction_payload(p),
            }
            for p in payments
        ]
        return _result(rpc_id, {'transactions': transactions})
