"""Funksional regressiya testlari — ratings (reytinglar) moduli."""
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Rating

User = get_user_model()

PASSWORD = 'V3ry$trongPassw0rd'


class RatingCrudTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(username='baholovchi', password=PASSWORD)
        self.target = User.objects.create_user(username='nishon', password=PASSWORD)
        self.other = User.objects.create_user(username='boshqa', password=PASSWORD)
        token = str(RefreshToken.for_user(self.user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')
        self.rating = Rating.objects.create(user=self.user, target_user=self.target, stars=4)

    def test_partial_update_changes_stars(self):
        resp = self.client.patch(f'/api/v1/ratings/{self.rating.id}/', {'stars': 2}, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)
        self.rating.refresh_from_db()
        self.assertEqual(self.rating.stars, 2)
        self.target.refresh_from_db()
        self.assertEqual(self.target.rating, 2.0)

    def test_cannot_change_target_user(self):
        resp = self.client.patch(
            f'/api/v1/ratings/{self.rating.id}/', {'target_user': self.other.id}, format='json',
        )
        self.assertEqual(resp.status_code, 400, resp.data)
        self.rating.refresh_from_db()
        self.assertEqual(self.rating.target_user, self.target)

    def test_non_owner_cannot_update_rating(self):
        self.client.force_authenticate(user=self.other)
        resp = self.client.patch(
            f'/api/v1/ratings/{self.rating.id}/', {'stars': 1}, format='json',
        )
        self.assertEqual(resp.status_code, 403, resp.data)

    def test_duplicate_rating_is_updated_not_duplicated(self):
        resp = self.client.post('/api/v1/ratings/', {
            'target_user': self.target.id, 'stars': 5, 'comment': 'Yangi',
        }, format='json')
        self.assertEqual(resp.status_code, 200, resp.data)  # update_or_create
        self.assertEqual(Rating.objects.filter(user=self.user, target_user=self.target).count(), 1)
