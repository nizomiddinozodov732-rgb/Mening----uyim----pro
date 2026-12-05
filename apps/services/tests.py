"""Funksional regressiya testlari — services (xizmat ko'rsatuvchilar) moduli."""
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from .models import ServiceProvider, ServiceRequest

User = get_user_model()

PASSWORD = 'V3ry$trongPassw0rd'


class ServiceBaseTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.provider_user = User.objects.create_user(
            username='usta', password=PASSWORD, profession='builder',
        )
        self.client_user = User.objects.create_user(
            username='mijoz', password=PASSWORD, profession='customer',
        )
        self.third = User.objects.create_user(
            username='begona', password=PASSWORD, profession='customer',
        )
        self.provider = ServiceProvider.objects.create(
            user=self.provider_user, specialization='Quruvchi', experience_years=5,
        )

    def authenticate(self, user):
        token = str(RefreshToken.for_user(user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        return self.client


class ServiceProviderRatingTests(ServiceBaseTestCase):
    def test_rate_updates_provider_user_rating(self):
        self.authenticate(self.client_user)
        resp = self.client.post(
            f'/api/v1/services/providers/{self.provider.id}/rate/',
            {'stars': 5, 'comment': 'Ajoyib'}, format='json',
        )
        self.assertEqual(resp.status_code, 201, resp.data)
        self.provider_user.refresh_from_db()
        self.assertEqual(self.provider_user.rating, 5.0)
        self.assertEqual(self.provider_user.rating_count, 1)

    def test_delete_rating_resets_provider_user_rating(self):
        self.authenticate(self.client_user)
        self.client.post(
            f'/api/v1/services/providers/{self.provider.id}/rate/', {'stars': 4}, format='json',
        )
        resp = self.client.delete(f'/api/v1/services/providers/{self.provider.id}/delete_rating/')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.provider_user.refresh_from_db()
        self.assertEqual(self.provider_user.rating, 0)
        self.assertEqual(self.provider_user.rating_count, 0)

    def test_anonymous_rate_is_rejected(self):
        resp = self.client.post(
            f'/api/v1/services/providers/{self.provider.id}/rate/', {'stars': 5}, format='json',
        )
        self.assertEqual(resp.status_code, 401)

    def test_provider_cannot_rate_self(self):
        self.authenticate(self.provider_user)
        resp = self.client.post(
            f'/api/v1/services/providers/{self.provider.id}/rate/', {'stars': 5}, format='json',
        )
        self.assertEqual(resp.status_code, 400)


class ServiceRequestTests(ServiceBaseTestCase):
    def _create_request(self, user):
        self.authenticate(user)
        return self.client.post('/api/v1/services/requests/', {
            'provider': self.provider.id, 'description': 'Uy qurish', 'budget': '5000000.00',
        }, format='json')

    def test_client_can_create_request(self):
        resp = self._create_request(self.client_user)
        self.assertEqual(resp.status_code, 201, resp.data)
        obj = ServiceRequest.objects.get(pk=resp.data['id'])
        self.assertEqual(obj.client, self.client_user)

    def test_provider_can_see_request(self):
        req_id = self._create_request(self.client_user).data['id']
        self.authenticate(self.provider_user)
        resp = self.client.get(f'/api/v1/services/requests/{req_id}/')
        self.assertEqual(resp.status_code, 200)

    def test_non_participant_cannot_access_request(self):
        req_id = self._create_request(self.client_user).data['id']
        self.authenticate(self.third)
        self.assertEqual(self.client.get(f'/api/v1/services/requests/{req_id}/').status_code, 404)
        self.assertEqual(self.client.delete(f'/api/v1/services/requests/{req_id}/').status_code, 404)

    def test_anonymous_cannot_access_requests(self):
        self.assertEqual(self.client.get('/api/v1/services/requests/').status_code, 401)


class ServiceProviderCreateTests(ServiceBaseTestCase):
    """CRUD: foydalanuvchi bir nechta xizmat e'lonini joylashtirishi mumkin."""

    def test_second_provider_profile_requires_limit(self):
        # `setUp`da `provider_user` uchun allaqachon bitta e'lon bor (birinchi
        # bepul). Ikkinchi e'lon esa faol xizmat limitini talab qiladi.
        self.authenticate(self.provider_user)
        resp = self.client.post('/api/v1/services/providers/', {
            'specialization': 'Yana bir', 'experience_years': 1, 'kind': 'architect',
        }, format='json')
        self.assertEqual(resp.status_code, 402, resp.data)
        self.assertEqual(resp.json()['kind'], 'service')

    def test_user_can_create_provider_profile(self):
        self.authenticate(self.client_user)
        resp = self.client.post('/api/v1/services/providers/', {
            'specialization': 'Santexnik', 'experience_years': 3,
        }, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        self.assertTrue(ServiceProvider.objects.filter(user=self.client_user).exists())


class ServiceRequestUpdateTests(ServiceBaseTestCase):
    """CRUD: so'rovni faqat mijoz/admin mazmunan o'zgartiradi."""

    def _create_request(self):
        self.authenticate(self.client_user)
        return self.client.post('/api/v1/services/requests/', {
            'provider': self.provider.id, 'description': 'Uy qurish', 'budget': '5000000.00',
        }, format='json').data['id']

    def test_provider_cannot_change_budget(self):
        req_id = self._create_request()
        self.authenticate(self.provider_user)
        resp = self.client.patch(
            f'/api/v1/services/requests/{req_id}/',
            {'budget': '1.00', 'status': 'accepted'}, format='json',
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        obj = ServiceRequest.objects.get(pk=req_id)
        self.assertEqual(str(obj.budget), '5000000.00')  # byudjet o'zgarmadi
        self.assertEqual(obj.status, 'accepted')         # holat o'zgardi

    def test_client_can_change_budget(self):
        req_id = self._create_request()
        self.authenticate(self.client_user)
        resp = self.client.patch(
            f'/api/v1/services/requests/{req_id}/', {'budget': '7000000.00'}, format='json',
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        obj = ServiceRequest.objects.get(pk=req_id)
        self.assertEqual(str(obj.budget), '7000000.00')
