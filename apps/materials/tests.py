"""Funksional regressiya testlari — materials (qurilish materiallari) moduli."""
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Material, MaterialStore

User = get_user_model()

PASSWORD = 'V3ry$trongPassw0rd'


class MaterialBaseTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.owner = User.objects.create_user(
            username='shopowner', password=PASSWORD, profession='seller', is_subscribed=True,
        )
        self.customer = User.objects.create_user(
            username='buyer', password=PASSWORD, profession='customer',
        )
        self.store = MaterialStore.objects.create(
            name="Qurilish do'koni", category='cement', location='Toshkent',
            phone='+998901112233', owner=self.owner,
        )
        self.material = Material.objects.create(
            store=self.store, name='Sement M400', category='cement',
            price='45000.00', unit='qop', quantity=100,
        )
        # Limit tizimi paketga asoslangan: mahsulot qo'shish uchun faol limit
        # bo'lishi shart. Sotuvchiga keng limit beramiz.
        self._grant_limit(self.owner)

    def _grant_limit(self, user, quantity=50):
        from apps.payments.models import LimitPlan, UserLimit
        plan = LimitPlan.objects.create(
            group=user.profession or 'customer', name='Test paketi',
            quantity=quantity, duration_days=0, price='0.00',
        )
        return UserLimit.objects.create(
            user=user, plan=plan, plan_type=plan.plan_type, name=plan.name,
            quantity=quantity,
        )

    def authenticate(self, user):
        token = str(RefreshToken.for_user(user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        return self.client


class MaterialStoreRatingTests(MaterialBaseTestCase):
    def test_rate_updates_store_and_owner_rating(self):
        self.authenticate(self.customer)
        resp = self.client.post(
            f'/api/v1/materials/stores/{self.store.id}/rate/',
            {'stars': 4, 'comment': 'Yaxshi'}, format='json',
        )
        self.assertEqual(resp.status_code, 201, resp.data)
        self.store.refresh_from_db()
        self.owner.refresh_from_db()
        self.assertEqual(self.store.rating, 4.0)
        self.assertEqual(self.owner.rating, 4.0)

    def test_delete_rating_resets_store_and_owner_rating(self):
        self.authenticate(self.customer)
        self.client.post(
            f'/api/v1/materials/stores/{self.store.id}/rate/',
            {'stars': 5}, format='json',
        )
        resp = self.client.delete(f'/api/v1/materials/stores/{self.store.id}/delete_rating/')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.store.refresh_from_db()
        self.owner.refresh_from_db()
        self.assertEqual(self.store.rating, 0.0)
        self.assertEqual(self.owner.rating, 0)
        self.assertEqual(self.owner.rating_count, 0)

    def test_rate_without_owner_returns_400(self):
        orphan = MaterialStore.objects.create(
            name="Egasi yo'q", category='other', location='Toshkent', phone='+998900000000',
        )
        self.authenticate(self.customer)
        resp = self.client.post(
            f'/api/v1/materials/stores/{orphan.id}/rate/', {'stars': 3}, format='json',
        )
        self.assertEqual(resp.status_code, 400, resp.data)

    def test_anonymous_rate_is_rejected(self):
        resp = self.client.post(
            f'/api/v1/materials/stores/{self.store.id}/rate/', {'stars': 5}, format='json',
        )
        self.assertEqual(resp.status_code, 401)


class MaterialRatingTests(MaterialBaseTestCase):
    def test_material_rate_and_delete_updates_aggregate(self):
        self.authenticate(self.customer)
        resp = self.client.post(
            f'/api/v1/materials/items/{self.material.id}/rate/',
            {'stars': 5, 'comment': "Zo'r"}, format='json',
        )
        self.assertEqual(resp.status_code, 201, resp.data)
        self.material.refresh_from_db()
        self.assertEqual(self.material.rating, 5.0)
        self.assertEqual(self.material.rating_count, 1)

        resp = self.client.delete(f'/api/v1/materials/items/{self.material.id}/delete_rating/')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.material.refresh_from_db()
        self.assertEqual(self.material.rating, 0.0)
        self.assertEqual(self.material.rating_count, 0)

    def test_anonymous_rate_is_rejected(self):
        resp = self.client.post(
            f'/api/v1/materials/items/{self.material.id}/rate/', {'stars': 5}, format='json',
        )
        self.assertEqual(resp.status_code, 401)


class MaterialCatalogTests(MaterialBaseTestCase):
    def test_categories_endpoint_is_public(self):
        resp = self.client.get('/api/v1/materials/categories/')
        self.assertEqual(resp.status_code, 200)
        self.assertGreater(len(resp.data), 0)

    def test_non_owner_cannot_modify_store(self):
        self.authenticate(self.customer)
        resp = self.client.patch(
            f'/api/v1/materials/stores/{self.store.id}/', {'name': "O'g'irlangan"}, format='json',
        )
        self.assertEqual(resp.status_code, 403)
        self.store.refresh_from_db()
        self.assertNotEqual(self.store.name, "O'g'irlangan")


class MaterialStoreCreateTests(MaterialBaseTestCase):
    """CRUD: do'kon va material yaratishda egalik/reyting validatsiyasi."""

    def test_create_store_assigns_owner_from_request(self):
        self.authenticate(self.owner)
        resp = self.client.post('/api/v1/materials/stores/', {
            'name': 'Yangi do\'kon', 'category': 'brick', 'location': 'Samarqand',
            'phone': '+998901234567',
            'owner': self.customer.id,  # soxta egasi — e'tiborsiz qoldirilishi kerak
        }, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        store = MaterialStore.objects.get(id=resp.data['id'])
        self.assertEqual(store.owner, self.owner)

    def test_create_material_in_own_store(self):
        self.authenticate(self.owner)
        resp = self.client.post('/api/v1/materials/items/', {
            'store': self.store.id, 'name': "G'isht", 'category': 'brick',
            'price': '2000.00', 'unit': 'dona', 'quantity': 50,
            'rating': 5.0, 'rating_count': 99,  # soxta reyting
        }, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        material = Material.objects.get(id=resp.data['id'])
        self.assertEqual(material.rating, 0.0)      # reyting yozilmadi
        self.assertEqual(material.rating_count, 0)

    def test_cannot_create_material_in_another_store(self):
        self.authenticate(self.customer)
        resp = self.client.post('/api/v1/materials/items/', {
            'store': self.store.id, 'name': "Sement", 'category': 'cement',
            'price': '1000.00', 'unit': 'qop', 'quantity': 1,
        }, format='json')
        self.assertEqual(resp.status_code, 403, resp.data)
