"""Super admin tomonidan narxlarni boshqarish tizimi testlari."""
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from .models import PriceChangeLog, MassNotification, SiteSetting
from .views_extra import get_calculator_config

User = get_user_model()

PASSWORD = 'V3ry$trongPassw0rd'


class PriceManagementBaseTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.super_admin = User.objects.create_user(
            username='super', password=PASSWORD,
            is_super_admin=True, is_admin=True, is_staff=True,
        )
        self.admin = User.objects.create_user(
            username='admin', password=PASSWORD, is_admin=True, is_staff=True,
        )
        self.plain_user = User.objects.create_user(
            username='plain', password=PASSWORD, profession='customer',
        )

    def authenticate(self, user):
        token = str(RefreshToken.for_user(user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        return self.client

    def price_change_payload(self):
        return {'calculator': {'construction': {'base_m2': 3500000}}}


class PriceWritePermissionTests(PriceManagementBaseTestCase):
    """Narxlarni kiritish/tahrirlash huquqi faqat super adminda bo'lishi kerak."""

    def test_public_can_read_settings(self):
        resp = self.client.get('/api/v1/dashboard/settings/')
        self.assertEqual(resp.status_code, 200)
        self.assertIn('calculator', resp.data)

    def test_anonymous_cannot_update_settings(self):
        resp = self.client.put(
            '/api/v1/dashboard/settings/', self.price_change_payload(), format='json',
        )
        self.assertEqual(resp.status_code, 401)

    def test_plain_user_gets_forbidden(self):
        self.authenticate(self.plain_user)
        resp = self.client.put(
            '/api/v1/dashboard/settings/', self.price_change_payload(), format='json',
        )
        self.assertEqual(resp.status_code, 403, resp.data)

    def test_non_super_admin_cannot_change_prices(self):
        self.authenticate(self.admin)
        resp = self.client.put(
            '/api/v1/dashboard/settings/', self.price_change_payload(), format='json',
        )
        self.assertEqual(resp.status_code, 403, resp.data)
        self.assertIn('Ruxsat etilmagan', str(resp.data.get('error', '')))
        # Hech qanday o'zgarish saqlanmagan bo'lishi kerak
        self.assertEqual(PriceChangeLog.objects.count(), 0)
        saved = get_calculator_config(SiteSetting.get_settings().calculator)
        self.assertEqual(saved['construction']['base_m2'], 3300000)

    def test_non_super_admin_can_still_update_text_settings(self):
        self.authenticate(self.admin)
        resp = self.client.put(
            '/api/v1/dashboard/settings/', {'hero_title': 'Yangi sarlavha'}, format='json',
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(SiteSetting.get_settings().hero_title, 'Yangi sarlavha')

    def test_admin_sending_unchanged_prices_is_allowed(self):
        self.authenticate(self.admin)
        payload = {'calculator': {'construction': {'base_m2': 3300000}}}
        resp = self.client.put('/api/v1/dashboard/settings/', payload, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(PriceChangeLog.objects.count(), 0)

    def test_super_admin_can_change_prices(self):
        self.authenticate(self.super_admin)
        resp = self.client.put(
            '/api/v1/dashboard/settings/', self.price_change_payload(), format='json',
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data['price_changes'], 1)

        log = PriceChangeLog.objects.first()
        self.assertIsNotNone(log)
        self.assertEqual(log.field_key, 'base_m2')
        self.assertEqual(log.section, 'construction')
        self.assertEqual(log.old_value, '3300000')
        self.assertEqual(log.new_value, '3500000')
        self.assertEqual(log.changed_by, self.super_admin)

        saved = get_calculator_config(SiteSetting.get_settings().calculator)
        self.assertEqual(saved['construction']['base_m2'], 3500000)

    def test_price_change_notifies_users(self):
        self.authenticate(self.super_admin)
        self.client.put(
            '/api/v1/dashboard/settings/', self.price_change_payload(), format='json',
        )
        notif = MassNotification.objects.filter(target_audience='all').first()
        self.assertIsNotNone(notif)
        self.assertIn('1 m² asosiy narx', notif.message)
        self.assertEqual(notif.sent_by, self.super_admin)
        self.assertEqual(notif.recipients_count, User.objects.count())


class PriceHistoryTests(PriceManagementBaseTestCase):
    """Tarixni faqat super admin ko'ra olishi kerak."""

    def test_anonymous_cannot_view_history(self):
        resp = self.client.get('/api/v1/dashboard/prices/history/')
        self.assertEqual(resp.status_code, 401)

    def test_non_super_admin_cannot_view_history(self):
        self.authenticate(self.admin)
        resp = self.client.get('/api/v1/dashboard/prices/history/')
        self.assertEqual(resp.status_code, 403)

    def test_super_admin_can_view_history(self):
        self.authenticate(self.super_admin)
        self.client.put(
            '/api/v1/dashboard/settings/', self.price_change_payload(), format='json',
        )
        resp = self.client.get('/api/v1/dashboard/prices/history/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.data), 1)
        self.assertEqual(resp.data[0]['field_key'], 'base_m2')
        self.assertEqual(resp.data[0]['old_value'], '3300000')
        self.assertEqual(resp.data[0]['new_value'], '3500000')



class AIApiConfigTests(PriceManagementBaseTestCase):
    """Superadmin AI API kaliti va sozlamalari testlari."""

    def test_non_superadmin_cannot_access_ai_config(self):
        # Anonim -> 401
        self.assertEqual(self.client.get('/api/v1/dashboard/ai-config/').status_code, 401)
        # Oddiy foydalanuvchi -> 403
        self.authenticate(self.plain_user)
        self.assertEqual(self.client.get('/api/v1/dashboard/ai-config/').status_code, 403)
        # Oddiy admin -> 403
        self.authenticate(self.admin)
        self.assertEqual(self.client.get('/api/v1/dashboard/ai-config/').status_code, 403)
        self.assertEqual(
            self.client.put('/api/v1/dashboard/ai-config/', {'api_key': 'sk-or-v1-1234567890'}, format='json').status_code,
            403,
        )

    def test_superadmin_can_save_and_mask_api_key(self):
        self.authenticate(self.super_admin)
        resp = self.client.put(
            '/api/v1/dashboard/ai-config/',
            {
                'api_key': 'sk-or-v1-secretkey123456',
                'api_base_url': 'https://openrouter.ai/api/v1',
                'api_model': 'deepseek/deepseek-chat:free',
                'low_credit_threshold': 2.5,
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertTrue(resp.data['api_key_set'])
        self.assertNotIn('secretkey', resp.data['api_key_masked'])
        self.assertTrue(resp.data['api_key_masked'].endswith('123456'))

        get_resp = self.client.get('/api/v1/dashboard/ai-config/')
        self.assertEqual(get_resp.status_code, 200)
        self.assertNotIn('api_key', get_resp.data)
        self.assertTrue(get_resp.data['api_key_masked'].endswith('123456'))

    def test_short_api_key_rejected(self):
        self.authenticate(self.super_admin)
        resp = self.client.put(
            '/api/v1/dashboard/ai-config/', {'api_key': 'short'}, format='json',
        )
        self.assertEqual(resp.status_code, 400)


class AICreditCheckTests(PriceManagementBaseTestCase):
    """Kredit indikatori va past kredit ogohlantirishi testlari."""

    def test_non_superadmin_cannot_check_credits(self):
        self.authenticate(self.admin)
        self.assertEqual(self.client.get('/api/v1/dashboard/ai-credits/').status_code, 403)

    def test_credit_check_requires_key(self):
        self.authenticate(self.super_admin)
        resp = self.client.get('/api/v1/dashboard/ai-credits/')
        self.assertEqual(resp.status_code, 400)

    def test_credit_check_low_warning(self):
        from unittest.mock import patch, MagicMock
        import json as _json
        self.authenticate(self.super_admin)
        self.client.put(
            '/api/v1/dashboard/ai-config/',
            {
                'api_key': 'sk-or-v1-validtestkey999',
                'api_base_url': 'https://openrouter.ai/api/v1',
                'low_credit_threshold': 2.0,
            },
            format='json',
        )

        mock_resp = MagicMock()
        mock_resp.read.return_value = _json.dumps({
            'data': {'limit': 10.0, 'usage': 9.0, 'limit_remaining': 1.0, 'is_free_tier': False}
        }).encode('utf-8')
        mock_resp.__enter__.return_value = mock_resp

        with patch('urllib.request.urlopen', return_value=mock_resp):
            resp = self.client.get('/api/v1/dashboard/ai-credits/')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data['remaining_credits'], 1.0)
        self.assertTrue(resp.data['is_low'])


class CalculatorTextsTests(PriceManagementBaseTestCase):
    """Kalkulyator matnlarini dinamik va ko'p tilli boshqarish testlari."""

    def test_public_can_read_multilang_texts(self):
        for lang in ('uz', 'ru', 'en'):
            resp = self.client.get(f'/api/v1/dashboard/calculator-texts/?lang={lang}')
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.data['lang'], lang)
            self.assertIn('page_title', resp.data['texts'])

    def test_non_superadmin_cannot_update_texts(self):
        self.authenticate(self.admin)
        resp = self.client.put(
            '/api/v1/dashboard/calculator-texts/',
            {'lang': 'uz', 'texts': {'page_title': 'Hack'}},
            format='json',
        )
        self.assertEqual(resp.status_code, 403)

    def test_superadmin_update_reflects_immediately(self):
        self.authenticate(self.super_admin)
        put_resp = self.client.put(
            '/api/v1/dashboard/calculator-texts/',
            {'lang': 'ru', 'texts': {'page_title': 'Новый заголовок калькулятора'}},
            format='json',
        )
        self.assertEqual(put_resp.status_code, 200)

        self.client.credentials()  # public read
        get_resp = self.client.get('/api/v1/dashboard/calculator-texts/?lang=ru')
        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual(get_resp.data['texts']['page_title'], 'Новый заголовок калькулятора')
