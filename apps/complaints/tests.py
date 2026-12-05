"""Funksional regressiya testlari — complaints (shikoyatlar) moduli."""
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Complaint

User = get_user_model()

PASSWORD = 'V3ry$trongPassw0rd'


class ComplaintAPITests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.user = User.objects.create_user(username='shikoyatchi', password=PASSWORD)
        self.accused = User.objects.create_user(username='ayblanuvchi', password=PASSWORD)
        token = str(RefreshToken.for_user(self.user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def test_create_complaint_defaults_status_to_pending(self):
        resp = self.client.post('/api/v1/complaints/', {
            'accused': self.accused.id, 'complaint_type': 'fraud',
            'subject': 'Aldov', 'description': 'Meni aldadi',
            'status': 'resolved', 'admin_response': 'Yaxshi',  # soxta qiymatlar
        }, format='json')
        self.assertEqual(resp.status_code, 201, resp.data)
        complaint = Complaint.objects.get(id=resp.data['id'])
        self.assertEqual(complaint.complainant, self.user)
        self.assertEqual(complaint.accused, self.accused)
        self.assertEqual(complaint.status, 'pending')   # e'tiborsiz qoldirildi
        self.assertEqual(complaint.admin_response, '')

    def test_create_complaint_without_target_is_rejected(self):
        resp = self.client.post('/api/v1/complaints/', {
            'subject': 'Nishonsiz', 'description': 'Tafsilot yo\'q',
        }, format='json')
        self.assertEqual(resp.status_code, 400, resp.data)

    def test_user_cannot_change_status_on_update(self):
        complaint = Complaint.objects.create(
            complainant=self.user, accused=self.accused,
            complaint_type='fraud', subject='Mavzu', description='Izoh',
        )
        resp = self.client.patch(
            f'/api/v1/complaints/{complaint.id}/',
            {'subject': 'Yangilangan', 'status': 'resolved', 'admin_response': 'Ok'},
            format='json',
        )
        self.assertEqual(resp.status_code, 200, resp.data)
        complaint.refresh_from_db()
        self.assertEqual(complaint.subject, 'Yangilangan')
        self.assertEqual(complaint.status, 'pending')      # o'zgarmadi
        self.assertEqual(complaint.admin_response, '')     # o'zgarmadi

    def test_complaint_requires_authentication(self):
        anon = APIClient()
        resp = anon.post('/api/v1/complaints/', {
            'subject': 'X', 'description': 'Y',
        }, format='json')
        self.assertEqual(resp.status_code, 401)
