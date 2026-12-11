"""AI Monitoring testlari — takroriy rasmlar va e'lon tahlili."""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.properties.models import Property, PropertyImage

from .views_extra import _detect_duplicate_images

User = get_user_model()

PASSWORD = 'V3ry$trongPassw0rd'
MONITORING_URL = '/api/v1/dashboard/ai-monitoring/'
ANALYZE_URL = '/api/v1/dashboard/ai-analyze/'


class AIMonitoringBaseTestCase(TestCase):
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
        self.owner = User.objects.create_user(username='ega', password=PASSWORD)

    def authenticate(self, user):
        token = str(RefreshToken.for_user(user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def make_property(self, **kwargs):
        defaults = {
            'title': 'Toshkent uy',
            'property_type': 'house',
            'price': 250000000,
            'location': 'Toshkent',
            'area': 120.0,
            'description': 'Yangi qurilgan uy',
            'owner': self.owner,
        }
        defaults.update(kwargs)
        return Property.objects.create(**defaults)


class DuplicateImageDetectionTests(AIMonitoringBaseTestCase):
    """Bir xil rasm turli e'lonlarda takrorlansa — aniqlanishi kerak."""

    def test_groups_same_digest_across_properties(self):
        p1 = self.make_property(title='Uy 1')
        p2 = self.make_property(title='Uy 2')
        PropertyImage.objects.create(property=p1, image='properties/a.jpg')
        PropertyImage.objects.create(property=p2, image='properties/b.jpg')

        with patch('apps.dashboard.views_extra._file_digest', return_value='abcdef1234567890'):
            result = _detect_duplicate_images()

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['count'], 2)
        self.assertEqual(result[0]['hash'], 'abcdef123456')

    def test_ignores_repeats_within_same_property(self):
        p1 = self.make_property(title='Uy 1')
        PropertyImage.objects.create(property=p1, image='properties/a.jpg')
        PropertyImage.objects.create(property=p1, image='properties/b.jpg')

        with patch('apps.dashboard.views_extra._file_digest', return_value='same-hash'):
            result = _detect_duplicate_images()

        self.assertEqual(result, [])


class AIMonitoringViewTests(AIMonitoringBaseTestCase):
    def test_requires_super_admin(self):
        self.authenticate(self.admin)
        resp = self.client.get(MONITORING_URL)
        self.assertEqual(resp.status_code, 403)

    def test_returns_duplicate_images_section(self):
        self.authenticate(self.super_admin)
        resp = self.client.get(MONITORING_URL)
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertIn('duplicate_images', resp.json())
        self.assertIn('total_alerts', resp.json())


class AIMonitoringAnalyzeViewTests(AIMonitoringBaseTestCase):
    def test_requires_authentication(self):
        resp = self.client.post(ANALYZE_URL, {'property_id': 1}, format='json')
        self.assertEqual(resp.status_code, 401)

    def test_rejects_non_super_admin(self):
        self.authenticate(self.admin)
        resp = self.client.post(ANALYZE_URL, {'property_id': 1}, format='json')
        self.assertEqual(resp.status_code, 403)

    def test_requires_property_id(self):
        self.authenticate(self.super_admin)
        resp = self.client.post(ANALYZE_URL, {}, format='json')
        self.assertEqual(resp.status_code, 400)

    def test_returns_404_for_missing_property(self):
        self.authenticate(self.super_admin)
        resp = self.client.post(ANALYZE_URL, {'property_id': 999999}, format='json')
        self.assertEqual(resp.status_code, 404)

    @override_settings(AI_ENABLED=False)
    def test_returns_503_when_ai_not_configured(self):
        self.authenticate(self.super_admin)
        prop = self.make_property()
        resp = self.client.post(ANALYZE_URL, {'property_id': prop.id}, format='json')
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()['code'], 'ai_not_configured')

    @override_settings(AI_ENABLED=True)
    @patch('apps.ai.services.analyze_listing', return_value={
        'score': 82, 'risk': 'high', 'reasons': ['juda past narx'], 'summary': 'shubhali',
    })
    def test_returns_analysis_for_super_admin(self, mock_analyze):
        self.authenticate(self.super_admin)
        prop = self.make_property()
        resp = self.client.post(ANALYZE_URL, {'property_id': prop.id}, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.json()['property_id'], prop.id)
        self.assertEqual(resp.json()['risk'], 'high')
        self.assertEqual(resp.json()['score'], 82)
        mock_analyze.assert_called_once()

    @override_settings(AI_ENABLED=True)
    @patch('apps.ai.services.analyze_listing')
    def test_returns_503_on_ai_error(self, mock_analyze):
        from apps.ai.services import AIError
        mock_analyze.side_effect = AIError('boom')
        self.authenticate(self.super_admin)
        prop = self.make_property()
        resp = self.client.post(ANALYZE_URL, {'property_id': prop.id}, format='json')
        self.assertEqual(resp.status_code, 503)
        self.assertEqual(resp.json()['code'], 'ai_error')
