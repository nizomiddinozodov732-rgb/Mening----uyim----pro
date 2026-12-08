"""`apps.payments` testlari — Payme (Paycom) Merchant API integratsiyasi."""
import base64
import json
from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from rest_framework.test import APIClient

from apps.accounts.models import User

from . import payme
from .models import (
    LimitNotification, LimitRule, Payment, PaymentSettings, QuotaLog, SmsInbox,
    UserLimit, notify,
)

PAYME_URL = '/api/v1/payments/payme/'
SUBSCRIBE_URL = '/api/v1/payments/subscribe/'
MERCHANT_KEY = 'test-secret-key'
AUTH_HEADER = 'Basic ' + base64.b64encode(f'Paycom:{MERCHANT_KEY}'.encode()).decode()


@override_settings(PAYME_ID='test-merchant-id', PAYME_KEY=MERCHANT_KEY)
class PaymeMerchantApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='seller', password='StrongPass123', profession='seller',
        )
        self.payment = Payment.objects.create(
            user=self.user, amount=50000, method='payme',
            status='pending', plan='monthly', order_id='order-1',
        )
        self.amount_tiyin = 50000 * 100

    def _call(self, method, params, auth=True, rpc_id=1):
        body = {'jsonrpc': '2.0', 'id': rpc_id, 'method': method, 'params': params}
        headers = {'HTTP_AUTHORIZATION': AUTH_HEADER} if auth else {}
        return self.client.post(
            PAYME_URL, data=json.dumps(body),
            content_type='application/json', **headers,
        )

    def _create(self, tx_id='tx-1', time_ms=1700000000000):
        return self._call(payme.METHOD_CREATE, {
            'id': tx_id, 'time': time_ms, 'amount': self.amount_tiyin,
            'account': {'order_id': 'order-1'},
        })

    # ── Autentifikatsiya ────────────────────────────────────────

    def test_auth_required(self):
        resp = self._call(payme.METHOD_CHECK, {'id': 'tx-1'}, auth=False)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['error']['code'], payme.ERR_AUTH)

    def test_unknown_method(self):
        resp = self._call('SomethingElse', {})
        self.assertEqual(resp.json()['error']['code'], payme.ERR_METHOD_NOT_FOUND)

    # ── CheckPerformTransaction ─────────────────────────────────

    def test_check_perform_allows_valid_order(self):
        resp = self._call(payme.METHOD_CHECK_PERFORM, {
            'amount': self.amount_tiyin, 'account': {'order_id': 'order-1'},
        })
        self.assertTrue(resp.json()['result']['allow'])

    def test_check_perform_unknown_order(self):
        resp = self._call(payme.METHOD_CHECK_PERFORM, {
            'amount': self.amount_tiyin, 'account': {'order_id': 'nope'},
        })
        self.assertEqual(resp.json()['error']['code'], payme.ERR_ORDER_NOT_FOUND)

    def test_check_perform_wrong_amount(self):
        resp = self._call(payme.METHOD_CHECK_PERFORM, {
            'amount': 1, 'account': {'order_id': 'order-1'},
        })
        self.assertEqual(resp.json()['error']['code'], payme.ERR_INVALID_AMOUNT)

    def test_check_perform_already_paid(self):
        self.payment.status = 'completed'
        self.payment.save(update_fields=['status'])
        resp = self._call(payme.METHOD_CHECK_PERFORM, {
            'amount': self.amount_tiyin, 'account': {'order_id': 'order-1'},
        })
        self.assertEqual(resp.json()['error']['code'], payme.ERR_ORDER_ALREADY_PAID)

    # ── CreateTransaction ───────────────────────────────────────

    def test_create_transaction(self):
        resp = self._create()
        result = resp.json()['result']
        self.assertEqual(result['state'], payme.STATE_CREATED)
        self.assertEqual(result['create_time'], 1700000000000)

        self.payment.refresh_from_db()
        self.assertEqual(self.payment.payme_transaction_id, 'tx-1')
        self.assertEqual(self.payment.payme_state, payme.STATE_CREATED)

    def test_create_transaction_is_idempotent(self):
        first = self._create().json()['result']
        second = self._create(time_ms=1800000000000).json()['result']
        self.assertEqual(first['create_time'], second['create_time'])
        self.assertEqual(Payment.objects.filter(payme_transaction_id='tx-1').count(), 1)

    def test_create_transaction_blocks_second_active_transaction(self):
        self._create(tx_id='tx-1')
        resp = self._create(tx_id='tx-2')
        self.assertEqual(resp.json()['error']['code'], payme.ERR_UNABLE_TO_PERFORM)

    # ── PerformTransaction ──────────────────────────────────────

    def test_perform_activates_subscription(self):
        self._create()
        resp = self._call(payme.METHOD_PERFORM, {'id': 'tx-1'})
        self.assertEqual(resp.json()['result']['state'], payme.STATE_COMPLETED)

        self.payment.refresh_from_db()
        self.user.refresh_from_db()
        self.assertEqual(self.payment.status, 'completed')
        self.assertTrue(self.user.is_subscribed)
        self.assertIsNotNone(self.user.subscription_end)

    def test_perform_is_idempotent(self):
        self._create()
        first = self._call(payme.METHOD_PERFORM, {'id': 'tx-1'}).json()['result']
        self.user.refresh_from_db()
        end_after_first = self.user.subscription_end

        second = self._call(payme.METHOD_PERFORM, {'id': 'tx-1'}).json()['result']
        self.user.refresh_from_db()

        self.assertEqual(first['perform_time'], second['perform_time'])
        self.assertEqual(end_after_first, self.user.subscription_end)

    def test_perform_unknown_transaction(self):
        resp = self._call(payme.METHOD_PERFORM, {'id': 'missing'})
        self.assertEqual(resp.json()['error']['code'], payme.ERR_TRANSACTION_NOT_FOUND)

    # ── CancelTransaction ───────────────────────────────────────

    def test_cancel_before_perform(self):
        self._create()
        resp = self._call(payme.METHOD_CANCEL, {'id': 'tx-1', 'reason': 3})
        self.assertEqual(resp.json()['result']['state'], payme.STATE_CANCELLED)

        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, 'cancelled')
        self.assertEqual(self.payment.payme_reason, 3)

    def test_cancel_after_perform_revokes_subscription(self):
        self._create()
        self._call(payme.METHOD_PERFORM, {'id': 'tx-1'})
        resp = self._call(payme.METHOD_CANCEL, {'id': 'tx-1', 'reason': 5})
        self.assertEqual(resp.json()['result']['state'], payme.STATE_CANCELLED_AFTER_COMPLETE)

        self.user.refresh_from_db()
        self.assertFalse(self.user.is_subscribed)
        self.assertIsNone(self.user.subscription_end)

    # ── CheckTransaction / GetStatement ─────────────────────────

    def test_check_transaction(self):
        self._create()
        resp = self._call(payme.METHOD_CHECK, {'id': 'tx-1'})
        result = resp.json()['result']
        self.assertEqual(result['state'], payme.STATE_CREATED)
        self.assertEqual(result['transaction'], str(self.payment.id))

    def test_get_statement(self):
        self._create(time_ms=1700000000000)
        resp = self._call(payme.METHOD_STATEMENT, {
            'from': 1699999999000, 'to': 1700000001000,
        })
        transactions = resp.json()['result']['transactions']
        self.assertEqual(len(transactions), 1)
        self.assertEqual(transactions[0]['account'], {'order_id': 'order-1'})
        self.assertEqual(transactions[0]['amount'], self.amount_tiyin)

    def test_get_statement_invalid_range(self):
        resp = self._call(payme.METHOD_STATEMENT, {'from': 'x', 'to': 'y'})
        self.assertEqual(resp.json()['error']['code'], payme.ERR_INVALID_REQUEST)


@override_settings(PAYME_ID='test-merchant-id', PAYME_KEY=MERCHANT_KEY)
class SubscribeEndpointTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='seller', password='StrongPass123',
            profession='seller', subscription_end=timezone.now(),
        )
        self.client.force_authenticate(user=self.user)

    def test_subscribe_returns_payme_link_and_does_not_subscribe(self):
        resp = self.client.post(SUBSCRIBE_URL, {'plan': 'monthly', 'method': 'payme'}, format='json')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['status'], 'pending')
        self.assertTrue(data['pay_link'].startswith('https://checkout.paycom.uz/'))
        self.assertEqual(data['amount'], '50000.00')

        self.user.refresh_from_db()
        self.assertFalse(self.user.is_subscribed)

        payment = Payment.objects.get(order_id=data['order_id'])
        self.assertEqual(payment.status, 'pending')
        self.assertEqual(payment.plan, 'monthly')

    def test_subscribe_rejects_unsupported_method(self):
        resp = self.client.post(SUBSCRIBE_URL, {'plan': 'monthly', 'method': 'click'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_subscribe_rejects_invalid_plan(self):
        resp = self.client.post(SUBSCRIBE_URL, {'plan': 'weekly', 'method': 'payme'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_payment_status_endpoint_reports_progress(self):
        order_id = self.client.post(
            SUBSCRIBE_URL, {'plan': 'monthly', 'method': 'payme'}, format='json',
        ).json()['order_id']

        resp = self.client.get(f'/api/v1/payments/status/{order_id}/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['status'], 'pending')

    def test_payment_status_hidden_from_other_users(self):
        order_id = self.client.post(
            SUBSCRIBE_URL, {'plan': 'monthly', 'method': 'payme'}, format='json',
        ).json()['order_id']

        stranger = User.objects.create_user(username='stranger', password='StrongPass123')
        self.client.force_authenticate(user=stranger)
        resp = self.client.get(f'/api/v1/payments/status/{order_id}/')
        self.assertEqual(resp.status_code, 403)


class CardPaymentTests(TestCase):
    """Kartaga o'tkazma oqimi (karta sozlamalari + to'lov yaratish)."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='seller', password='StrongPass123',
            profession='seller', subscription_end=timezone.now(),
        )
        self.client.force_authenticate(user=self.user)

    def _enable_card(self, number='8600123456789012'):
        settings_obj = PaymentSettings.get_settings()
        settings_obj.card_enabled = True
        settings_obj.card_number = number
        settings_obj.card_holder = 'ALI VALIYEV'
        settings_obj.card_bank = 'Xalq banki'
        settings_obj.save()
        return settings_obj

    def test_card_info_is_public(self):
        self._enable_card()
        resp = APIClient().get('/api/v1/payments/card-info/')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['enabled'])
        self.assertEqual(resp.json()['card_number'], '8600123456789012')

    def test_subscribe_card_returns_unique_payable_amount(self):
        self._enable_card()
        resp = self.client.post(SUBSCRIBE_URL, {'plan': 'monthly', 'method': 'card'}, format='json')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['method'], 'card')
        self.assertEqual(data['amount'], '50000.00')
        self.assertNotEqual(data['payable_amount'], '50000.00')
        self.assertEqual(data['card']['number'], '8600123456789012')

        self.user.refresh_from_db()
        self.assertFalse(self.user.is_subscribed)  # to'lov hali tasdiqlanmagan

        payment = Payment.objects.get(order_id=data['order_id'])
        self.assertEqual(payment.method, 'card')
        self.assertEqual(payment.status, 'pending')
        self.assertEqual(str(payment.payable_amount), data['payable_amount'])

    def test_payable_amounts_do_not_collide(self):
        self._enable_card()
        first = self.client.post(SUBSCRIBE_URL, {'plan': 'monthly', 'method': 'card'}, format='json').json()
        second = self.client.post(SUBSCRIBE_URL, {'plan': 'monthly', 'method': 'card'}, format='json').json()
        self.assertNotEqual(first['payable_amount'], second['payable_amount'])

    def test_subscribe_card_rejected_when_disabled(self):
        resp = self.client.post(SUBSCRIBE_URL, {'plan': 'monthly', 'method': 'card'}, format='json')
        self.assertEqual(resp.status_code, 400)


class SmsWebhookTests(TestCase):
    """Bank SMS'ini qabul qilib to'lovni avtomatik tasdiqlash."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='seller', password='StrongPass123',
            profession='seller', subscription_end=timezone.now(),
        )
        self.settings_obj = PaymentSettings.get_settings()
        self.settings_obj.card_enabled = True
        self.settings_obj.card_number = '8600123456789012'
        self.settings_obj.sms_auto_confirm = True
        self.settings_obj.save()
        self.payment = Payment.objects.create(
            user=self.user, amount=Decimal('50000.00'), payable_amount=Decimal('50000.37'),
            method='card', status='pending', plan='monthly', order_id='card-order-1',
        )

    def _post(self, text, token=None):
        headers = {}
        if token is not None:
            headers['HTTP_X_SMS_TOKEN'] = token
        return self.client.post(
            '/api/v1/payments/sms-webhook/', data=json.dumps({'text': text}),
            content_type='application/json', **headers,
        )

    def test_requires_valid_token(self):
        resp = self._post('Kirim 50 000,37 so\'m', token='wrong')
        self.assertEqual(resp.status_code, 403)
        self.assertFalse(Payment.objects.get(pk=self.payment.pk).status == 'completed')

    def test_matching_amount_confirms_payment(self):
        text = "Kirim: 50 000,37 so'm. Xalq banki kartangizga pul tushdi."
        resp = self._post(text, token=self.settings_obj.sms_token)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['status'], 'matched')
        self.assertEqual(resp.json()['payment_id'], self.payment.pk)

        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, 'completed')
        self.user.refresh_from_db()
        self.assertTrue(self.user.is_subscribed)

        entry = SmsInbox.objects.latest('created_at')
        self.assertTrue(entry.is_matched)

    def test_unmatched_sms_is_logged(self):
        resp = self._post("Kirim: 99 999,99 so'm", token=self.settings_obj.sms_token)
        self.assertEqual(resp.json()['status'], 'unmatched')
        self.assertEqual(SmsInbox.objects.filter(is_matched=False).count(), 1)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, 'pending')

    def test_auto_confirm_disabled_only_logs(self):
        self.settings_obj.sms_auto_confirm = False
        self.settings_obj.save()
        resp = self._post("Kirim: 50 000,37 so'm", token=self.settings_obj.sms_token)
        self.assertEqual(resp.json()['status'], 'unmatched')
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, 'pending')

    def test_old_payment_outside_window_is_not_matched(self):
        Payment.objects.filter(pk=self.payment.pk).update(
            created_at=timezone.now() - timedelta(hours=72)
        )
        resp = self._post("Kirim: 50 000,37 so'm", token=self.settings_obj.sms_token)
        self.assertEqual(resp.json()['status'], 'unmatched')

    def test_empty_text_rejected(self):
        resp = self._post('   ', token=self.settings_obj.sms_token)
        self.assertEqual(resp.status_code, 400)


class AdminPaymentManagementTests(TestCase):
    """Super admin: to'lov sozlamalari va karta to'lovini tasdiqlash."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.super_admin = User.objects.create_user(
            username='super', password='StrongPass123', is_super_admin=True,
        )
        self.seller = User.objects.create_user(
            username='seller', password='StrongPass123', profession='seller',
        )
        self.payment = Payment.objects.create(
            user=self.seller, amount=Decimal('50000.00'), payable_amount=Decimal('50000.37'),
            method='card', status='pending', plan='monthly', order_id='card-order-1',
        )
        self.client.force_authenticate(user=self.super_admin)

    def test_super_admin_can_update_card_settings(self):
        resp = self.client.put(
            '/api/v1/dashboard/payments/settings/',
            {
                'card_enabled': True,
                'card_number': '8600 1234 5678 9012',
                'card_holder': 'ALI VALIYEV',
                'card_bank': 'Xalq banki',
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['card_number'], '8600123456789012')
        self.assertTrue(resp.json()['sms_token'])
        self.assertTrue(resp.json()['sms_webhook_url'].endswith('/api/v1/payments/sms-webhook/'))

    def test_cannot_enable_card_without_number(self):
        resp = self.client.put(
            '/api/v1/dashboard/payments/settings/', {'card_enabled': True}, format='json',
        )
        self.assertEqual(resp.status_code, 400)

    def test_approve_pending_card_payment(self):
        resp = self.client.post(
            f'/api/v1/dashboard/payments/{self.payment.pk}/action/',
            {'action': 'approve'}, format='json',
        )
        self.assertEqual(resp.status_code, 200)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, 'completed')
        self.assertEqual(self.payment.confirmed_by, self.super_admin)
        self.seller.refresh_from_db()
        self.assertTrue(self.seller.is_subscribed)

    def test_reject_pending_card_payment(self):
        resp = self.client.post(
            f'/api/v1/dashboard/payments/{self.payment.pk}/action/',
            {'action': 'reject'}, format='json',
        )
        self.assertEqual(resp.status_code, 200)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, 'failed')
        self.seller.refresh_from_db()
        self.assertFalse(self.seller.is_subscribed)

    def test_regular_creator_cannot_manage_payment_settings(self):
        self.client.force_authenticate(user=self.seller)
        resp = self.client.get('/api/v1/dashboard/payments/settings/')
        self.assertIn(resp.status_code, (401, 403))


class PaymentCrudRestrictionTests(TestCase):
    """CRUD: to'lovni to'g'ridan-to'g'ri yaratish/tahrirlash taqiqlangan."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(username='buyer', password='StrongPass123')

    def test_direct_payment_creation_is_not_allowed(self):
        self.client.force_authenticate(user=self.user)
        resp = self.client.post('/api/v1/payments/', {
            'amount': '1.00', 'method': 'payme', 'status': 'completed',
        }, format='json')
        self.assertEqual(resp.status_code, 405)

    def test_payment_status_reports_owner_subscription(self):
        self.client.force_authenticate(user=self.user)
        Payment.objects.create(
            user=self.user, amount=Decimal('50000.00'), method='card',
            status='completed', plan='monthly', order_id='crud-order-1',
        )
        self.user.is_subscribed = True
        self.user.save(update_fields=['is_subscribed'])

        resp = self.client.get('/api/v1/payments/status/crud-order-1/')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['is_subscribed'])

    def test_admin_sees_payment_owner_subscription(self):
        """Admin boshqaning to'lovini so'raganda obuna holati to'lov egasiga
        tegishli bo'lishi kerak (adminning o'ziniki emas)."""
        admin = User.objects.create_user(
            username='adm', password='StrongPass123', is_admin=True,
        )
        other = User.objects.create_user(
            username='other', password='StrongPass123', is_subscribed=True,
        )
        Payment.objects.create(
            user=other, amount=Decimal('50000.00'), method='card',
            status='completed', plan='monthly', order_id='crud-order-2',
        )
        self.client.force_authenticate(user=admin)
        resp = self.client.get('/api/v1/payments/status/crud-order-2/')
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()['is_subscribed'])


class LimitTestMixin:
    """Yangi (paketga asoslangan) limit tizimi uchun umumiy yordamchilar."""

    def _make_plan(self, group='customer', name='Standart paket', quantity=2,
                   duration_days=0, price='20000.00'):
        from .models import LimitPlan
        return LimitPlan.objects.create(
            group=group, name=name, quantity=quantity,
            duration_days=duration_days, price=Decimal(price),
        )

    def _grant_limit(self, plan, user=None):
        from .models import UserLimit
        user = user or self.user
        expires_at = None
        if plan.duration_days:
            expires_at = timezone.now() + timedelta(days=plan.duration_days)
        return UserLimit.objects.create(
            user=user, plan=plan, plan_type=plan.plan_type, name=plan.name,
            quantity=plan.quantity, expires_at=expires_at,
        )


class LimitAndExtraPurchaseTests(LimitTestMixin, TestCase):
    """Limit nazorati, ogohlantirish va limit paketi sotib olish oqimi."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='customer', password='StrongPass123', profession='customer',
        )
        self.super_admin = User.objects.create_user(
            username='super', password='StrongPass123', is_super_admin=True,
        )
        # Faqat paket mavjud (hali sotib olinmagan).
        self.customer_plan = self._make_plan(quantity=2, price='20000.00')

    def _make_property(self, title):
        from apps.properties.models import Property
        return Property.objects.create(
            title=title, property_type='house', price=100000,
            location='Toshkent', area=100, description='t', owner=self.user,
        )

    def _make_material(self, name='Sement'):
        from apps.materials.models import MaterialStore, Material
        store, _ = MaterialStore.objects.get_or_create(
            name='Do\'kon', defaults={'category': 'materials', 'location': 'Toshkent',
                                      'phone': '123', 'owner': self.user},
        )
        return Material.objects.create(
            store=store, name=name, category='cement', price=1000, unit='dona',
        )

    # ── Limit holati (ogohlantirish) ────────────────────────────

    def test_quota_endpoint_reports_near_limit_warning(self):
        self._grant_limit(self.customer_plan)  # 2 ta joy
        self.client.force_authenticate(user=self.user)
        created = self.client.post('/api/v1/properties/', {
            'title': '1-uy', 'property_type': 'house', 'price': '150000',
            'location': 'Samarqand', 'area': 90, 'description': 'x',
        }, format='json')
        self.assertEqual(created.status_code, 201, created.data)

        resp = self.client.get('/api/v1/payments/quota/')
        self.assertEqual(resp.status_code, 200)
        q = resp.json()
        self.assertEqual(q['quantity'], 2)
        self.assertEqual(q['used'], 1)
        self.assertEqual(q['remaining'], 1)
        self.assertTrue(q['near_limit'])
        self.assertFalse(q['exhausted'])

    # ── Limit tugaganda to'lov talab qilinadi ───────────────────

    def test_material_limit_blocks_with_402(self):
        self._make_material()
        self.client.force_authenticate(user=self.user)
        from apps.materials.models import MaterialStore
        store = MaterialStore.objects.get(owner=self.user)
        resp = self.client.post('/api/v1/materials/items/', {
            'store': store.id, 'name': 'G\'isht', 'category': 'brick',
            'price': '500', 'unit': 'dona',
        }, format='json')
        self.assertEqual(resp.status_code, 402, resp.data)
        self.assertEqual(resp.json()['kind'], 'material')

    def test_quota_log_records_block(self):
        from .models import QuotaLog
        self._make_property('1-uy')
        self._make_property('2-uy')
        self.client.force_authenticate(user=self.user)
        self.client.post('/api/v1/properties/', {
            'title': '3-uy', 'property_type': 'house', 'price': '150000',
            'location': 'Samarqand', 'area': 90, 'description': 'x',
        }, format='json')
        self.assertTrue(QuotaLog.objects.filter(user=self.user, action='blocked').exists())

    # ── To'lov va limitdan keyingi harakat ──────────────────────

    def test_buy_plan_then_payment_grants_limit_and_allows_create(self):
        plan = self._make_plan(quantity=1, name="Bitta e'lon", price='20000.00')
        self.client.force_authenticate(user=self.user)

        # 0) Birinchi e'lon bepul — faol limit bo'lmasa ham ruxsat beriladi.
        free = self.client.post('/api/v1/properties/', {
            'title': '1-uy', 'property_type': 'house', 'price': '150000',
            'location': 'Samarqand', 'area': 90, 'description': 'x',
        }, format='json')
        self.assertEqual(free.status_code, 201, free.data)

        # 1) Bepul imkoniyat tugadi, faol limit yo'q — yaratish 402
        blocked = self.client.post('/api/v1/properties/', {
            'title': '2-uy', 'property_type': 'house', 'price': '150000',
            'location': 'Samarqand', 'area': 90, 'description': 'x',
        }, format='json')
        self.assertEqual(blocked.status_code, 402)

        # 2) Limit paketini sotib olish uchun to'lov yaratamiz
        resp = self.client.post('/api/v1/payments/buy-plan/', {
            'plan_id': plan.id, 'method': 'payme',
        }, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        data = resp.json()
        self.assertIn('pay_link', data)
        self.assertEqual(data['amount'], '20000.00')

        payment = Payment.objects.get(order_id=data['order_id'])
        self.assertEqual(payment.kind, 'limit')
        self.assertEqual(payment.limit_plan_id, plan.id)

        # 3) Admin to'lovni tasdiqlaydi → limit faollashadi
        self.client.force_authenticate(user=self.super_admin)
        approve = self.client.post(
            f'/api/v1/dashboard/payments/{payment.pk}/action/',
            {'action': 'approve'}, format='json',
        )
        self.assertEqual(approve.status_code, 200)
        from .models import UserLimit
        self.assertTrue(UserLimit.objects.filter(user=self.user, is_active=True).exists())

        # 4) Endi yaratish mumkin (limitdagi joy ishlatiladi)
        self.client.force_authenticate(user=self.user)
        created = self.client.post('/api/v1/properties/', {
            'title': '3-uy', 'property_type': 'house', 'price': '150000',
            'location': 'Samarqand', 'area': 90, 'description': 'x',
        }, format='json')
        self.assertEqual(created.status_code, 201, created.data)

        # 5) Limitdagi yagona joy tugadi — keyingi urinish 402
        again = self.client.post('/api/v1/properties/', {
            'title': '4-uy', 'property_type': 'house', 'price': '150000',
            'location': 'Samarqand', 'area': 90, 'description': 'x',
        }, format='json')
        self.assertEqual(again.status_code, 402)

    def test_payment_approval_grants_limit(self):
        plan = self._make_plan(quantity=3)
        payment = Payment.objects.create(
            user=self.user, amount=plan.price, method='payme',
            status='pending', kind='limit', limit_plan=plan, order_id='limit-1',
        )
        payment.apply_entitlement()
        from .models import UserLimit
        limit = UserLimit.objects.get(user=self.user, payment=payment)
        self.assertEqual(limit.quantity, 3)
        self.assertTrue(limit.is_valid)

    def test_buy_plan_rejects_unknown_plan(self):
        self.client.force_authenticate(user=self.user)
        resp = self.client.post('/api/v1/payments/buy-plan/',
                                {'plan_id': 999}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_buy_plan_rejects_wrong_group(self):
        plan = self._make_plan(group='seller', name='Sotuvchi paketi')
        self.client.force_authenticate(user=self.user)  # customer
        resp = self.client.post('/api/v1/payments/buy-plan/',
                                {'plan_id': plan.id}, format='json')
        self.assertEqual(resp.status_code, 400)

    # ── Admin: to'lov usullari va limitlar boshqaruvi ───────────

    def test_super_admin_can_manage_payment_methods(self):
        self.client.force_authenticate(user=self.super_admin)
        create = self.client.post('/api/v1/dashboard/payment-methods/', {
            'code': 'uzum', 'name': 'Uzum Bank', 'sort_order': 5,
            'instructions': 'Uzum orqali to\'lang',
        }, format='json')
        self.assertEqual(create.status_code, 201, create.data)
        method_id = create.json()['id']

        update = self.client.put(f'/api/v1/dashboard/payment-methods/{method_id}/',
                                 {'name': 'Click (yangi)', 'is_active': False}, format='json')
        self.assertEqual(update.status_code, 200)
        self.assertEqual(update.json()['name'], 'Click (yangi)')
        self.assertFalse(update.json()['is_active'])

        delete = self.client.delete(f'/api/v1/dashboard/payment-methods/{method_id}/')
        self.assertEqual(delete.status_code, 200)

    def test_regular_user_cannot_manage_payment_methods(self):
        self.client.force_authenticate(user=self.user)
        resp = self.client.get('/api/v1/dashboard/payment-methods/')
        self.assertIn(resp.status_code, (401, 403))

    def test_active_methods_are_public(self):
        from .models import PaymentMethod
        PaymentMethod.objects.update_or_create(code='payme', defaults={'name': 'Payme', 'is_active': True})
        resp = APIClient().get('/api/v1/payments/methods/')
        self.assertEqual(resp.status_code, 200)
        codes = [m['code'] for m in resp.json()]
        self.assertIn('payme', codes)

    def test_super_admin_can_manage_limit_plans(self):
        self.client.force_authenticate(user=self.super_admin)
        created = self.client.post('/api/v1/dashboard/limits/', {
            'group': 'seller', 'name': 'Sotuvchi 10', 'quantity': 10,
            'price': '50000.00',
        }, format='json')
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.json()['plan_type'], 'count')
        self.assertEqual(created.json()['duration_days'], 0)
        plan_id = created.json()['id']

        listed = self.client.get('/api/v1/dashboard/limits/')
        self.assertEqual(listed.status_code, 200)
        self.assertIn(plan_id, {p['id'] for p in listed.json()})

        updated = self.client.put(f'/api/v1/dashboard/limits/{plan_id}/', {
            'quantity': 20, 'price': '70000.00',
        }, format='json')
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(updated.json()['quantity'], 20)
        self.assertEqual(updated.json()['price'], '70000.00')

        deleted = self.client.delete(f'/api/v1/dashboard/limits/{plan_id}/')
        self.assertEqual(deleted.status_code, 200)
        after = self.client.get('/api/v1/dashboard/limits/')
        self.assertNotIn(plan_id, {p['id'] for p in after.json()})

    def test_regular_user_cannot_view_limit_policies(self):
        self.client.force_authenticate(user=self.user)
        resp = self.client.get('/api/v1/dashboard/limits/')
        self.assertIn(resp.status_code, (401, 403))

    # ── Super admin: limit paketini qo'shish / o'chirish ────────

    def test_super_admin_can_create_time_based_plan(self):
        self.client.force_authenticate(user=self.super_admin)
        created = self.client.post('/api/v1/dashboard/limits/', {
            'group': 'repairman', 'name': '1 oylik usta', 'quantity': 0,
            'duration_days': 30, 'price': '100000.00',
        }, format='json')
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.json()['plan_type'], 'time')
        self.assertEqual(created.json()['duration_label'], '1 oy')

    def test_create_time_plan_requires_duration(self):
        self.client.force_authenticate(user=self.super_admin)
        resp = self.client.post('/api/v1/dashboard/limits/', {
            'group': 'repairman', 'name': 'Usta paketi', 'quantity': 0,
            'duration_days': 0, 'price': '100000.00',
        }, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_add_limit_plan_rejects_unknown_group(self):
        self.client.force_authenticate(user=self.super_admin)
        resp = self.client.post('/api/v1/dashboard/limits/',
                                {'group': 'unknown', 'name': 'x'}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_count_group_plan_forces_no_duration(self):
        """Son asosidagi guruhlar uchun muddat majburiy ravishda 0 qilinadi."""
        self.client.force_authenticate(user=self.super_admin)
        created = self.client.post('/api/v1/dashboard/limits/', {
            'group': 'seller', 'name': 'Sotuvchi paketi', 'quantity': 5,
            'duration_days': 30, 'price': '50000.00',
        }, format='json')
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.json()['duration_days'], 0)
        self.assertEqual(created.json()['plan_type'], 'count')

    def test_regular_user_cannot_add_or_delete_limit_plans(self):
        self.client.force_authenticate(user=self.user)
        create = self.client.post('/api/v1/dashboard/limits/', {
            'group': 'seller', 'name': 'x', 'quantity': 1, 'price': '1.00',
        }, format='json')
        self.assertIn(create.status_code, (401, 403))
        delete = self.client.delete('/api/v1/dashboard/limits/1/')
        self.assertIn(delete.status_code, (401, 403))

    # ── Turli guruhlar uchun paketlar ───────────────────────────

    def test_limit_plans_endpoint_filters_by_group(self):
        self._make_plan(group='customer', name='Mijoz paketi')
        self._make_plan(group='seller', name='Sotuvchi paketi')
        self.client.force_authenticate(user=self.user)  # customer
        resp = self.client.get('/api/v1/payments/limit-plans/')
        self.assertEqual(resp.status_code, 200)
        names = {p['name'] for p in resp.json()}
        self.assertIn('Mijoz paketi', names)
        self.assertNotIn('Sotuvchi paketi', names)

    def test_time_based_plan_allows_unlimited_in_period(self):
        plan = self._make_plan(
            group='repairman', name='1 oylik', quantity=0,
            duration_days=30, price='100000.00',
        )
        repairman = User.objects.create_user(
            username='usta', password='StrongPass123', profession='repairman',
        )
        self._grant_limit(plan, user=repairman)
        self.client.force_authenticate(user=repairman)

        q = self.client.get('/api/v1/payments/quota/').json()
        self.assertEqual(q['plan_type'], 'time')
        self.assertTrue(q['unlimited_in_period'])
        self.assertFalse(q['exhausted'])

        # Muddat ichida bir necha e'lon joylash mumkin (cheklovsiz).
        for i in range(3):
            resp = self.client.post('/api/v1/properties/', {
                'title': f'{i}-uy', 'property_type': 'house', 'price': '150000',
                'location': 'Samarqand', 'area': 90, 'description': 'x',
            }, format='json')
            self.assertEqual(resp.status_code, 201, resp.data)


class QuotaExtensionTests(LimitTestMixin, TestCase):
    """Kengaytirilgan kvota: sinonimlar, `amount`, tarix, statistika va jurnal."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='customer', password='StrongPass123', profession='customer',
        )
        self.super_admin = User.objects.create_user(
            username='super', password='StrongPass123', is_super_admin=True,
        )
        # Mijozga faol limit beramiz (2 ta joy).
        self._grant_limit(self._make_plan(quantity=2, price='20000.00'))

    def _make_property(self, title):
        from apps.properties.models import Property
        return Property.objects.create(
            title=title, property_type='house', price=100000,
            location='Toshkent', area=100, description='t', owner=self.user,
        )

    # ── Kirish parametrlarini normallashtirish ──────────────────

    def test_normalize_kind_accepts_synonyms(self):
        from .quota import InvalidQuotaKind, normalize_kind
        self.assertEqual(normalize_kind('property'), 'listing')
        self.assertEqual(normalize_kind('PROPERTIES'), 'listing')
        self.assertEqual(normalize_kind('product'), 'material')
        self.assertEqual(normalize_kind("e'lon"), 'listing')
        for bad in ('bogus', '', None):
            with self.assertRaises(InvalidQuotaKind):
                normalize_kind(bad)

    def test_normalize_amount_validation(self):
        from .quota import InvalidQuotaKind, normalize_amount
        self.assertEqual(normalize_amount('5'), 5)
        self.assertEqual(normalize_amount(1000), 1000)
        for bad in (0, -3, 'x', 1001, None):
            with self.assertRaises(InvalidQuotaKind):
                normalize_amount(bad)

    # ── `amount` — bir vaqtda bir nechta joy ────────────────────

    def test_enforce_quota_amount_consumes_slots(self):
        from .quota import enforce_quota
        result = enforce_quota(self.user, 'listing', amount=2)
        self.assertTrue(result['allowed'])
        self.assertEqual(result['used'], 2)
        self.assertEqual(result['remaining'], 0)

    def test_enforce_quota_amount_blocks_when_insufficient(self):
        from .quota import PaymentRequired, enforce_quota
        with self.assertRaises(PaymentRequired) as ctx:
            enforce_quota(self.user, 'listing', amount=3)
        # DRF `detail`dagi qiymatlarni `ErrorDetail`ga o'raydi — matnga keltiramiz.
        self.assertEqual(int(str(ctx.exception.detail['missing'])), 1)
        self.assertEqual(str(ctx.exception.detail['kind']), 'listing')

    def test_enforce_quota_invalid_kind_raises(self):
        from .quota import InvalidQuotaKind, enforce_quota
        with self.assertRaises(InvalidQuotaKind):
            enforce_quota(self.user, 'bogus')

    def test_enforce_quota_unlimited_for_admin(self):
        from .quota import enforce_quota
        result = enforce_quota(self.super_admin, 'listing')
        self.assertTrue(result['allowed'])
        self.assertTrue(result['unlimited'])

    # ── Limit tarixi (quota/history) ────────────────────────────

    def test_quota_history_filters_and_pagination(self):
        from .models import QuotaLog
        QuotaLog.objects.create(user=self.user, kind='listing', action='allowed')
        QuotaLog.objects.create(user=self.user, kind='listing', action='blocked')
        QuotaLog.objects.create(user=self.user, kind='material', action='allowed')
        self.client.force_authenticate(user=self.user)

        resp = self.client.get('/api/v1/payments/quota/history/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['count'], 3)

        blocked = self.client.get('/api/v1/payments/quota/history/', {'action': 'blocked'})
        self.assertEqual(blocked.json()['count'], 1)
        self.assertEqual(blocked.json()['results'][0]['action'], 'blocked')

        listings = self.client.get('/api/v1/payments/quota/history/', {'kind': 'property'})
        self.assertEqual(listings.json()['count'], 2)

        page = self.client.get('/api/v1/payments/quota/history/', {'limit': 1, 'offset': 1})
        self.assertEqual(page.json()['count'], 3)
        self.assertEqual(len(page.json()['results']), 1)

    def test_quota_history_invalid_filter_returns_400(self):
        self.client.force_authenticate(user=self.user)
        bad_action = self.client.get('/api/v1/payments/quota/history/', {'action': 'nope'})
        self.assertEqual(bad_action.status_code, 400)
        bad_kind = self.client.get('/api/v1/payments/quota/history/', {'kind': 'nope'})
        self.assertEqual(bad_kind.status_code, 400)

    def test_quota_history_requires_authentication(self):
        resp = APIClient().get('/api/v1/payments/quota/history/')
        self.assertIn(resp.status_code, (401, 403))

    # ── Statistika (quota/stats) ────────────────────────────────

    def test_quota_stats_aggregates_actions(self):
        from .models import QuotaLog
        QuotaLog.objects.create(user=self.user, kind='listing', action='allowed')
        QuotaLog.objects.create(user=self.user, kind='listing', action='blocked')
        QuotaLog.objects.create(user=self.user, kind='listing', action='blocked')
        self.client.force_authenticate(user=self.user)

        resp = self.client.get('/api/v1/payments/quota/stats/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['total'], 3)
        self.assertEqual(resp.json()['blocked'], 2)
        self.assertEqual(resp.json()['allowed'], 1)

    # ── Bitta tur uchun holat (quota?kind=...) ──────────────────

    def test_quota_endpoint_single_kind(self):
        self.client.force_authenticate(user=self.user)
        resp = self.client.get('/api/v1/payments/quota/', {'kind': 'property'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['kind'], 'listing')
        self.assertEqual(resp.json()['slot']['limit'], 2)

        bad = self.client.get('/api/v1/payments/quota/', {'kind': 'nope'})
        self.assertEqual(bad.status_code, 400)

    # ── Xabar tizimi (limit-notifications) ──────────────────────

    def test_expired_limit_is_closed_and_notified(self):
        from .models import QuotaLog, UserLimit
        # Mavjud faol limitning muddatini o'tmishga surib, muddati o'tgan qilamiz.
        UserLimit.objects.filter(user=self.user).update(
            expires_at=timezone.now() - timedelta(days=1)
        )
        self.client.force_authenticate(user=self.user)
        q = self.client.get('/api/v1/payments/quota/').json()
        self.assertFalse(q['has_limit'])
        self.assertTrue(q['exhausted'])
        self.assertTrue(
            QuotaLog.objects.filter(user=self.user, action='limit_expired').exists()
        )

    def test_limit_notifications_endpoint_and_mark_read(self):
        from .models import notify
        notify(self.user, 'purchased', 'Limit sotib olindi', 'xabar')
        self.client.force_authenticate(user=self.user)
        resp = self.client.get('/api/v1/payments/limit-notifications/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['count'], 1)
        self.assertEqual(resp.json()['unread'], 1)
        notification_id = resp.json()['results'][0]['id']

        marked = self.client.post(
            '/api/v1/payments/limit-notifications/read/',
            {'ids': [notification_id]}, format='json',
        )
        self.assertEqual(marked.status_code, 200)
        self.assertEqual(marked.json()['updated'], 1)
        again = self.client.get('/api/v1/payments/limit-notifications/')
        self.assertEqual(again.json()['unread'], 0)

    # ── Limit berilishi/qaytarilishi jurnalga yoziladi ──────────

    def test_grant_and_revoke_limit_are_logged(self):
        from .models import QuotaLog, UserLimit
        plan = self._make_plan(name="Qo'shimcha paket", quantity=2)
        payment = Payment.objects.create(
            user=self.user, amount=plan.price, method='payme',
            status='pending', kind='limit', limit_plan=plan, order_id='grant-1',
        )
        payment.apply_entitlement()
        self.assertTrue(
            UserLimit.objects.filter(user=self.user, payment=payment, is_active=True).exists()
        )
        self.assertTrue(
            QuotaLog.objects.filter(
                user=self.user, action='credits_added', kind='limit',
            ).exists()
        )

        payment.revoke_entitlement()
        self.assertFalse(
            UserLimit.objects.filter(user=self.user, payment=payment, is_active=True).exists()
        )
        self.assertTrue(
            QuotaLog.objects.filter(
                user=self.user, action='credits_revoked', kind='limit',
            ).exists()
        )

    # ── Super admin: limit jurnali (quota-logs) ─────────────────

    def test_super_admin_can_view_quota_logs(self):
        from .models import QuotaLog
        QuotaLog.objects.create(user=self.user, kind='listing', action='blocked')
        self.client.force_authenticate(user=self.super_admin)
        resp = self.client.get('/api/v1/dashboard/quota-logs/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['count'], 1)
        self.assertEqual(resp.json()['results'][0]['username'], self.user.username)

    def test_quota_logs_support_filters(self):
        from .models import QuotaLog
        QuotaLog.objects.create(user=self.user, kind='listing', action='blocked')
        QuotaLog.objects.create(user=self.user, kind='material', action='allowed')
        self.client.force_authenticate(user=self.super_admin)

        blocked = self.client.get('/api/v1/dashboard/quota-logs/', {'action': 'blocked'})
        self.assertEqual(blocked.json()['count'], 1)

        search = self.client.get('/api/v1/dashboard/quota-logs/', {'q': 'custom'})
        self.assertEqual(search.json()['count'], 2)

        bad = self.client.get('/api/v1/dashboard/quota-logs/', {'action': 'nope'})
        self.assertEqual(bad.status_code, 400)

    def test_regular_user_cannot_view_quota_logs(self):
        self.client.force_authenticate(user=self.user)
        resp = self.client.get('/api/v1/dashboard/quota-logs/')
        self.assertIn(resp.status_code, (401, 403))


class LimitArchitectureV2Tests(LimitTestMixin, TestCase):
    """Yangi limit arxitekturasi: qoidalar, yangilanish, hisobot va boshqaruv."""

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='customer', password='StrongPass123', profession='customer',
        )
        self.super_admin = User.objects.create_user(
            username='super', password='StrongPass123', is_super_admin=True,
        )

    # ── Admin: limit qoidalari (CRUD) ───────────────────────────

    def test_super_admin_can_crud_limit_rules(self):
        self.client.force_authenticate(user=self.super_admin)
        created = self.client.post('/api/v1/dashboard/limit-rules/', {
            'name': '60% ogohlantirish', 'group': 'all', 'rule_type': 'threshold',
            'kind': 'any', 'threshold_percent': 60, 'severity': 'warning',
        }, format='json')
        self.assertEqual(created.status_code, 201, created.data)
        rule_id = created.json()['id']
        self.assertEqual(created.json()['threshold_percent'], 60)

        listed = self.client.get('/api/v1/dashboard/limit-rules/')
        self.assertEqual(listed.status_code, 200)
        self.assertIn(rule_id, {r['id'] for r in listed.json()})

        updated = self.client.put(f'/api/v1/dashboard/limit-rules/{rule_id}/', {
            'threshold_percent': 75, 'severity': 'critical',
        }, format='json')
        self.assertEqual(updated.status_code, 200, updated.data)
        self.assertEqual(updated.json()['threshold_percent'], 75)
        self.assertEqual(updated.json()['severity'], 'critical')

        deleted = self.client.delete(f'/api/v1/dashboard/limit-rules/{rule_id}/')
        self.assertEqual(deleted.status_code, 200)
        self.assertFalse(LimitRule.objects.filter(pk=rule_id).exists())

    def test_limit_rule_validation_errors(self):
        self.client.force_authenticate(user=self.super_admin)
        no_name = self.client.post(
            '/api/v1/dashboard/limit-rules/', {'rule_type': 'threshold'}, format='json')
        self.assertEqual(no_name.status_code, 400)

        bad_type = self.client.post(
            '/api/v1/dashboard/limit-rules/',
            {'name': 'x', 'rule_type': 'bogus'}, format='json')
        self.assertEqual(bad_type.status_code, 400)

        bad_threshold = self.client.post(
            '/api/v1/dashboard/limit-rules/',
            {'name': 'x', 'rule_type': 'threshold', 'threshold_percent': 150},
            format='json')
        self.assertEqual(bad_threshold.status_code, 400)

    def test_regular_user_cannot_manage_limit_rules(self):
        self.client.force_authenticate(user=self.user)
        resp = self.client.get('/api/v1/dashboard/limit-rules/')
        self.assertIn(resp.status_code, (401, 403))

    # ── Rollarga qarab dinamik qoidalar ─────────────────────────

    def test_threshold_rule_sends_warning(self):
        LimitRule.objects.create(
            name='50% chegara', group='customer', rule_type='threshold',
            kind='any', threshold_percent=50, severity='warning', is_active=True,
        )
        self._grant_limit(self._make_plan(quantity=4))
        from .quota import enforce_quota
        enforce_quota(self.user, 'listing', amount=2)  # 50% ishlatildi

        warning = LimitNotification.objects.filter(
            user=self.user, kind='warning', percent=50,
        ).first()
        self.assertIsNotNone(warning)
        self.assertEqual(warning.severity, 'warning')

        # Takroriy ishlatishda qayta xabar yuborilmaydi.
        enforce_quota(self.user, 'listing', amount=1)
        self.assertEqual(
            LimitNotification.objects.filter(
                user=self.user, kind='warning', percent=50).count(),
            1,
        )

    def test_max_quantity_rule_caps_grant(self):
        LimitRule.objects.create(
            name='Maks 5', group='customer', rule_type='max_quantity',
            kind='any', quantity=5, is_active=True,
        )
        from .services import grant_user_limit
        limit = grant_user_limit(self.user, name='Katta paket', quantity=50)
        self.assertEqual(limit.quantity, 5)

    def test_auto_grant_rule_creates_default_limit(self):
        from .models import LimitPlan
        # Standart paket bo'lmasa — `auto_grant` qoidasi ishlaydi.
        LimitPlan.objects.filter(group='customer', is_default=True).delete()
        LimitRule.objects.create(
            name='Standart 3', group='customer', rule_type='auto_grant',
            kind='any', quantity=3, period_days=30, auto_renew=True, is_active=True,
        )
        from .quota import grant_default_limit
        limit = grant_default_limit(self.user)
        self.assertIsNotNone(limit)
        self.assertEqual(limit.quantity, 3)
        self.assertEqual(limit.source, 'rule')
        self.assertTrue(limit.auto_renew)
        # Takroriy chaqiruv yangi limit yaratmaydi.
        self.assertIsNone(grant_default_limit(self.user))

    # ── Vaqt oralig'i asosida avtomatik yangilanish ─────────────

    def test_auto_renew_on_lazy_expire(self):
        plan = self._make_plan(quantity=2, name='Oylik paket')
        limit = UserLimit.objects.create(
            user=self.user, plan=plan, plan_type=plan.plan_type, name=plan.name,
            quantity=2, used=2, auto_renew=True, period_days=30,
            expires_at=timezone.now() - timedelta(days=1),
        )
        from .quota import get_quota_status
        status = get_quota_status(self.user)
        limit.refresh_from_db()

        self.assertTrue(limit.is_active)
        self.assertEqual(limit.renewed_count, 1)
        self.assertEqual(limit.used, 0)
        self.assertGreater(limit.expires_at, timezone.now())
        self.assertTrue(status['active'])
        self.assertTrue(status['auto_renew'])
        self.assertTrue(
            QuotaLog.objects.filter(user=self.user, action='limit_renewed').exists()
        )
        self.assertTrue(
            LimitNotification.objects.filter(user=self.user, kind='renewed').exists()
        )

    def test_renew_due_limits_batch(self):
        from .renewal import renew_due_limits
        UserLimit.objects.create(
            user=self.user, plan_type='count', name='Avto', quantity=3, used=3,
            auto_renew=True, period_days=30,
            expires_at=timezone.now() - timedelta(days=2),
        )
        # Yangilanmaydigan (auto_renew=False) limit tegilmaydi.
        UserLimit.objects.create(
            user=self.user, plan_type='count', name='Oddiy', quantity=1,
            expires_at=timezone.now() - timedelta(days=2),
        )
        self.assertEqual(renew_due_limits(), 1)
        self.assertEqual(
            UserLimit.objects.get(user=self.user, name='Avto').renewed_count, 1
        )

    def test_renew_limits_management_command(self):
        from io import StringIO
        from django.core.management import call_command

        UserLimit.objects.create(
            user=self.user, plan_type='count', name='Avto', quantity=3, used=3,
            auto_renew=True, period_days=30,
            expires_at=timezone.now() - timedelta(days=2),
        )
        out = StringIO()
        call_command('renew_limits', stdout=out)
        self.assertIn('1', out.getvalue())
        self.assertTrue(
            UserLimit.objects.filter(user=self.user, renewed_count=1).exists()
        )

    # ── Admin: foydalanuvchi limitini boshqarish ────────────────

    def test_admin_grant_adjust_and_revoke_user_limit(self):
        self.client.force_authenticate(user=self.super_admin)
        created = self.client.post('/api/v1/dashboard/user-limits/', {
            'user_id': self.user.id, 'name': "Qo'lda limit", 'quantity': 5,
            'duration_days': 30, 'auto_renew': True, 'period_days': 30,
        }, format='json')
        self.assertEqual(created.status_code, 201, created.data)
        data = created.json()
        limit_id = data['id']
        self.assertEqual(data['quantity'], 5)
        self.assertTrue(data['auto_renew'])
        self.assertEqual(data['source'], 'manual')
        self.assertIsNotNone(data['next_renewal_at'])

        patched = self.client.patch('/api/v1/dashboard/user-limits/', {
            'id': limit_id, 'quantity': 8, 'used': 2, 'reason': "Ko'paytirildi",
        }, format='json')
        self.assertEqual(patched.status_code, 200, patched.data)
        self.assertEqual(patched.json()['quantity'], 8)
        self.assertEqual(patched.json()['used'], 2)
        self.assertEqual(patched.json()['remaining'], 6)

        deleted = self.client.delete(f'/api/v1/dashboard/user-limits/{limit_id}/')
        self.assertEqual(deleted.status_code, 200)
        self.assertFalse(UserLimit.objects.get(pk=limit_id).is_active)
        self.assertTrue(
            QuotaLog.objects.filter(user=self.user, action='adjusted').exists()
        )

    def test_regular_user_cannot_manage_user_limits(self):
        self.client.force_authenticate(user=self.user)
        resp = self.client.get('/api/v1/dashboard/user-limits/')
        self.assertIn(resp.status_code, (401, 403))

    # ── Admin: hisobot ──────────────────────────────────────────

    def test_quota_report_grouping_and_csv(self):
        QuotaLog.objects.create(user=self.user, kind='listing', action='allowed')
        QuotaLog.objects.create(user=self.user, kind='listing', action='blocked')
        self.client.force_authenticate(user=self.super_admin)

        resp = self.client.get('/api/v1/dashboard/quota/report/', {'group_by': 'action'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['summary']['total'], 2)
        labels = {r['label'] for r in resp.json()['rows']}
        self.assertIn('allowed', labels)
        self.assertIn('blocked', labels)

        bad = self.client.get('/api/v1/dashboard/quota/report/', {'group_by': 'nope'})
        self.assertEqual(bad.status_code, 400)

        csv_resp = self.client.get(
            '/api/v1/dashboard/quota/report/', {'group_by': 'day', 'export': 'csv'})
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn('text/csv', csv_resp['Content-Type'])

    # ── Foydalanuvchi: real vaqt holati va xabarlar ─────────────

    def test_quota_live_endpoint(self):
        self._grant_limit(self._make_plan(quantity=4))
        from .quota import enforce_quota
        enforce_quota(self.user, 'listing', amount=1)
        self.client.force_authenticate(user=self.user)

        resp = self.client.get('/api/v1/payments/quota/live/')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data['used'], 1)
        self.assertEqual(data['usage_percent'], 25)
        self.assertIn('severity', data)
        self.assertIn('unread_notifications', data)

    def test_limit_notifications_severity_filter(self):
        notify(self.user, 'warning', 'Kam qoldi', 'x', severity='warning', percent=80)
        notify(self.user, 'granted', 'Berildi', 'y', severity='info')
        self.client.force_authenticate(user=self.user)

        resp = self.client.get(
            '/api/v1/payments/limit-notifications/', {'severity': 'warning'})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()['count'], 1)
        self.assertEqual(resp.json()['results'][0]['severity'], 'warning')
        self.assertEqual(resp.json()['unread'], 2)

        unread = self.client.get(
            '/api/v1/payments/limit-notifications/', {'unread': '1'})
        self.assertEqual(unread.json()['count'], 2)


class PeriodLimitTests(LimitTestMixin, TestCase):
    """Vaqt oralig'i (kuniga/haftasiga/oyiga) bo'yicha limitlar.

    Ikki xil limit mezoni tekshiriladi:

    - **E'lonlar soni bo'yicha** (`period_days == 0`) — muddatsiz N ta e'lon.
    - **Vaqt oralig'i bo'yicha** (`period_days > 0`) — har davr boshida (kuniga=1,
      haftasiga=7, oyiga=30) hisob nolga tushib, N ta amal qaytadan ruxsat etiladi.
    """

    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(
            username='customer', password='StrongPass123', profession='customer',
        )
        self.super_admin = User.objects.create_user(
            username='super', password='StrongPass123', is_super_admin=True,
        )

    def _grant_period_limit(self, quantity, period_days=1, used=0, expires_in=None):
        from .models import UserLimit
        delta = period_days if expires_in is None else expires_in
        return UserLimit.objects.create(
            user=self.user, plan_type='count', name='Davr paketi', kind='listing',
            quantity=quantity, used=used, auto_renew=True, period_days=period_days,
            expires_at=timezone.now() + timedelta(days=delta), source='manual',
        )

    def _property_payload(self, title):
        return {
            'title': title, 'property_type': 'house', 'price': '150000',
            'location': 'Toshkent', 'area': 90, 'description': 'x',
        }

    # ── Davr ko'rinishlari (label / recurring) ──────────────────

    def test_period_labels_and_recurring_flag(self):
        from .models import LimitPlan
        cases = ((0, 'Davrsiz', False), (1, 'Kuniga', True),
                 (7, 'Haftasiga', True), (30, 'Oyiga', True))
        for days, label, recurring in cases:
            plan = LimitPlan(group='customer', name=f'p{days}', quantity=1,
                             period_days=days, price=0)
            self.assertEqual(plan.period_label, label)
            self.assertEqual(plan.is_recurring, recurring)

    # ── Admin: davr bilan paket yaratish/tahrirlash ─────────────

    def test_admin_creates_period_plan(self):
        self.client.force_authenticate(user=self.super_admin)
        resp = self.client.post('/api/v1/dashboard/limits/', {
            'group': 'customer', 'kind': 'listing', 'name': 'Kuniga 2 ta',
            'quantity': 2, 'period_days': 1, 'price': '10000',
        }, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        data = resp.json()
        self.assertEqual(data['period_days'], 1)
        self.assertTrue(data['is_recurring'])
        self.assertEqual(data['period_label'], 'Kuniga')
        # Davr uzunligi muddat sifatida ham ishlatiladi.
        self.assertEqual(data['duration_days'], 1)

    def test_admin_creates_one_time_count_plan(self):
        self.client.force_authenticate(user=self.super_admin)
        resp = self.client.post('/api/v1/dashboard/limits/', {
            'group': 'seller', 'kind': 'listing', 'name': "10 ta e'lon",
            'quantity': 10, 'period_days': 0, 'price': '50000',
        }, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        data = resp.json()
        self.assertEqual(data['period_days'], 0)
        self.assertFalse(data['is_recurring'])
        self.assertEqual(data['duration_days'], 0)  # e'lonlar soni — muddatsiz

    def test_admin_rejects_invalid_period(self):
        self.client.force_authenticate(user=self.super_admin)
        base = {'group': 'customer', 'kind': 'listing', 'name': 'x',
                'quantity': 1, 'price': '1'}
        negative = self.client.post(
            '/api/v1/dashboard/limits/', {**base, 'period_days': -1}, format='json')
        self.assertEqual(negative.status_code, 400)
        non_int = self.client.post(
            '/api/v1/dashboard/limits/', {**base, 'period_days': 'abc'}, format='json')
        self.assertEqual(non_int.status_code, 400)

    def test_admin_updates_plan_period(self):
        plan = self._make_plan(quantity=1, name='Oddiy paket')
        self.client.force_authenticate(user=self.super_admin)
        resp = self.client.put(f'/api/v1/dashboard/limits/{plan.id}/', {
            'period_days': 7,
        }, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.json()['period_days'], 7)
        self.assertTrue(resp.json()['is_recurring'])
        self.assertEqual(resp.json()['duration_days'], 7)

    # ── Avtomatik berish (default paket) ────────────────────────

    def test_default_period_plan_is_granted_recurring(self):
        from .models import LimitPlan
        from .quota import grant_default_limit
        LimitPlan.objects.filter(group='customer', is_default=True).delete()
        LimitPlan.objects.create(
            group='customer', kind='listing', name='Kuniga 5', quantity=5,
            period_days=1, price=0, is_default=True,
        )
        limit = grant_default_limit(self.user)
        self.assertIsNotNone(limit)
        self.assertTrue(limit.auto_renew)
        self.assertEqual(limit.period_days, 1)
        self.assertEqual(limit.quantity, 5)
        self.assertIsNotNone(limit.expires_at)

    # ── Limit ishlashi (ruxsat → tugash → bloklash) ─────────────

    def test_period_limit_allows_then_blocks(self):
        from .quota import PaymentRequired, enforce_quota
        from apps.properties.models import Property
        # Avval mavjud e'lon (aks holda tugagach "birinchi bepul" yo'li ishga tushadi).
        Property.objects.create(
            title='mavjud', property_type='house', price=100000,
            location='Toshkent', area=100, description='t', owner=self.user,
        )
        self._grant_period_limit(quantity=2, period_days=1)
        first = enforce_quota(self.user, 'listing')
        second = enforce_quota(self.user, 'listing')
        self.assertTrue(first['allowed'])
        self.assertEqual(second['remaining'], 0)
        with self.assertRaises(PaymentRequired):
            enforce_quota(self.user, 'listing')
        self.assertTrue(
            QuotaLog.objects.filter(user=self.user, action='blocked').exists()
        )

    def test_period_limit_zero_quantity_is_unlimited(self):
        from .quota import enforce_quota
        self._grant_period_limit(quantity=0, period_days=1)
        result = enforce_quota(self.user, 'listing')
        self.assertTrue(result['allowed'])
        self.assertTrue(result['unlimited_in_period'])

    def test_period_limit_via_api(self):
        self._grant_period_limit(quantity=2, period_days=7)
        self.client.force_authenticate(user=self.user)
        first = self.client.post(
            '/api/v1/properties/', self._property_payload('1-uy'), format='json')
        self.assertEqual(first.status_code, 201, first.data)
        second = self.client.post(
            '/api/v1/properties/', self._property_payload('2-uy'), format='json')
        self.assertEqual(second.status_code, 201, second.data)
        third = self.client.post(
            '/api/v1/properties/', self._property_payload('3-uy'), format='json')
        self.assertEqual(third.status_code, 402, third.data)

    # ── Avtomatik yangilanish (davr boshi) ──────────────────────

    def test_period_limit_renews_and_resets_usage(self):
        from .quota import get_quota_status
        limit = self._grant_period_limit(
            quantity=1, period_days=1, used=1, expires_in=-1)
        status = get_quota_status(self.user)
        limit.refresh_from_db()
        self.assertEqual(limit.renewed_count, 1)
        self.assertEqual(limit.used, 0)
        self.assertGreater(limit.expires_at, timezone.now())
        self.assertTrue(status['active'])
        self.assertTrue(
            QuotaLog.objects.filter(user=self.user, action='limit_renewed').exists()
        )
        self.assertTrue(
            LimitNotification.objects.filter(user=self.user, kind='renewed').exists()
        )

    # ── Sotib olish orqali davr limiti ──────────────────────────

    def test_payment_grants_recurring_limit(self):
        plan = self._make_plan(quantity=3, name='Oylik 3')
        plan.period_days = 30
        plan.save()
        payment = Payment.objects.create(
            user=self.user, amount=plan.price, method='payme', status='pending',
            kind='limit', limit_plan=plan, order_id='period-1',
        )
        payment.apply_entitlement()
        limit = UserLimit.objects.get(user=self.user, payment=payment, is_active=True)
        self.assertTrue(limit.auto_renew)
        self.assertEqual(limit.period_days, 30)
        self.assertEqual(limit.quantity, 3)
        self.assertIsNotNone(limit.expires_at)

