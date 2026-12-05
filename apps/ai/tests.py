"""Funksional regressiya testlari — ai (AI yordamchi) moduli."""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from . import services

User = get_user_model()

PASSWORD = 'V3ry$trongPassw0rd'
CHAT_URL = '/api/v1/ai/chat/'
ADMIN_CHAT_URL = '/api/v1/ai/admin-chat/'


class AIChatViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_returns_503_when_not_configured(self):
        with override_settings(AI_ENABLED=False):
            resp = self.client.post(
                CHAT_URL, {'messages': [{'role': 'user', 'content': 'Salom'}]}, format='json',
            )
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()['code'], 'ai_not_configured')

    def test_requires_messages(self):
        resp = self.client.post(CHAT_URL, {}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_last_message_must_be_from_user(self):
        resp = self.client.post(CHAT_URL, {
            'messages': [{'role': 'assistant', 'content': 'Salom'}],
        }, format='json')
        self.assertEqual(resp.status_code, 400)

    @override_settings(AI_ENABLED=True, AI_MODEL='test-model')
    @patch('apps.ai.views.services.chat', return_value="Salom! Qanday yordam beray?")
    def test_returns_ai_reply(self, mocked_chat):
        resp = self.client.post(
            CHAT_URL, {'messages': [{'role': 'user', 'content': 'Salom'}]}, format='json',
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.json()['reply'], "Salom! Qanday yordam beray?")
        self.assertEqual(resp.json()['model'], 'test-model')
        mocked_chat.assert_called_once()

    @override_settings(AI_ENABLED=True)
    @patch('apps.ai.views.services.chat', side_effect=services.AIError('boom'))
    def test_returns_503_on_ai_error(self, mocked_chat):
        resp = self.client.post(
            CHAT_URL, {'messages': [{'role': 'user', 'content': 'Salom'}]}, format='json',
        )
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()['code'], 'ai_error')


class AdminAIChatViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(username='oddiy', password=PASSWORD)
        self.admin = User.objects.create_user(
            username='boshliq', password=PASSWORD, is_admin=True,
        )

    def authenticate(self, user):
        token = str(RefreshToken.for_user(user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def test_requires_authentication(self):
        resp = self.client.post(
            ADMIN_CHAT_URL, {'messages': [{'role': 'user', 'content': 'Salom'}]}, format='json',
        )
        self.assertEqual(resp.status_code, 401)

    def test_rejects_non_admin(self):
        self.authenticate(self.user)
        resp = self.client.post(
            ADMIN_CHAT_URL, {'messages': [{'role': 'user', 'content': 'Salom'}]}, format='json',
        )
        self.assertEqual(resp.status_code, 403)

    @override_settings(AI_ENABLED=True)
    @patch('apps.ai.views.services.chat', return_value='Tahlil tayyor')
    def test_admin_gets_reply(self, mocked_chat):
        self.authenticate(self.admin)
        resp = self.client.post(
            ADMIN_CHAT_URL, {'messages': [{'role': 'user', 'content': 'Tahlil qil'}]}, format='json',
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.json()['reply'], 'Tahlil tayyor')


class AIServiceTests(TestCase):
    def test_is_configured_reflects_settings(self):
        with override_settings(AI_ENABLED=True):
            self.assertTrue(services.is_configured())
        with override_settings(AI_ENABLED=False):
            self.assertFalse(services.is_configured())

    def test_chat_raises_when_not_configured(self):
        with override_settings(AI_ENABLED=False):
            with self.assertRaises(services.AIError):
                services.chat([{'role': 'user', 'content': 'Salom'}])

    @override_settings(AI_ENABLED=True, AI_MAX_HISTORY=3)
    def test_payload_limits_history_and_prepends_system_prompt(self):
        messages = [{'role': 'user', 'content': f'x{i}'} for i in range(10)]
        payload = services._build_payload(messages, 'SYS')
        self.assertEqual(payload['messages'][0], {'role': 'system', 'content': 'SYS'})
        # system + oxirgi 3 ta xabar
        self.assertEqual(len(payload['messages']), 4)
        self.assertEqual(payload['messages'][-1]['content'], 'x9')


    def test_sanitize_reply_removes_secrets(self):
        with override_settings(SECRET_KEY='super-secret-django-key-123'):
            cleaned = services._sanitize_reply(
                'Kalit: sk-or-test-key va super-secret-django-key-123',
                'sk-or-test-key',
            )
            self.assertNotIn('sk-or-test-key', cleaned)
            self.assertNotIn('super-secret-django-key-123', cleaned)
