from rest_framework import viewsets, permissions, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.decorators import action
from django.db.models import Q
from django.utils import timezone
from .models import ServiceProvider, ServiceRequest
from .serializers import ServiceProviderSerializer, ServiceProviderCreateSerializer, ServiceRequestSerializer
from django.db import models as dj_models
import datetime


# Foydalanuvchi profilidan e'lon formasida yangilanishi mumkin bo'lgan maydonlar.
PROFILE_FIELDS = (
    'first_name', 'last_name', 'phone', 'telegram', 'whatsapp', 'instagram', 'email',
)


class ServiceProviderViewSet(viewsets.ModelViewSet):
    queryset = ServiceProvider.objects.filter(is_available=True).select_related('user')

    def get_serializer_class(self):
        if self.action in ['create', 'update', 'partial_update']:
            return ServiceProviderCreateSerializer
        return ServiceProviderSerializer

    def get_permissions(self):
        # `@action(permission_classes=...)` e'tiborsiz qoldirilmasligi uchun
        # `rate`/`delete_rating` ham autentifikatsiya talab qiladi.
        if self.action in ['create', 'update', 'partial_update', 'destroy', 'rate', 'delete_rating', 'my_listings']:
            return [permissions.IsAuthenticated()]
        return [permissions.AllowAny()]

    def _can_modify(self, obj):
        user = self.request.user
        return bool(
            user.is_authenticated
            and (user.is_admin or user.is_super_admin or obj.user_id == user.id)
        )

    def get_object(self):
        obj = super().get_object()
        if self.action in ('update', 'partial_update', 'destroy') and not self._can_modify(obj):
            raise PermissionDenied("Bu xizmat profilini tahrirlash yoki o'chirish huquqingiz yo'q.")
        return obj

    def perform_create(self, serializer):
        """Xizmat (usta/arxitektor) e'lonini yaratadi.

        Limitni tekshiradi (`service` turi): birinchi e'lon bepul, keyingilari
        uchun faol xizmat limiti talab qilinadi. E'lonning amal qilish muddati
        limit muddatidan (yoki bepul holatda sukut muddatdan) olinadi.
        """
        from apps.payments.quota import enforce_quota, free_service_days, is_privileged

        user = self.request.user

        # ── 1) Limitni tekshiramiz (bir yozishdan oldin, atomik emas).
        result = enforce_quota(user, 'service')

        # ── 2) Profil maydonlarini (ism, aloqa) yangilaymiz (majburiy maydonlar).
        profile_update = {}
        for field in PROFILE_FIELDS:
            if field in self.request.data:
                value = self.request.data.get(field)
                if value is not None and str(value).strip() != '':
                    profile_update[field] = value
        if profile_update:
            for field, value in profile_update.items():
                setattr(user, field, value)
            user.save(update_fields=list(profile_update.keys()))

        # ── 3) E'lonning amal qilish muddatini aniqlaymiz.
        expires_at = None
        if result.get('expires_at'):
            expires_at = result['expires_at']
        elif result.get('free_first') and not is_privileged(user):
            expires_at = timezone.now() + datetime.timedelta(days=free_service_days())
        elif result.get('free_first'):
            expires_at = None

        serializer.save(
            user=user, is_available=True, expires_at=expires_at,
        )

    def get_queryset(self):
        from apps.payments.quota import users_with_active_service_limit

        now = timezone.now()
        active_ids = list(users_with_active_service_limit())
        qs = (
            ServiceProvider.objects
            .filter(is_available=True)
            .filter(
                Q(expires_at__isnull=True)
                | Q(expires_at__gt=now)
                | Q(user_id__in=active_ids)
            )
            .select_related('user')
        )
        # Bo'lim bo'yicha filtr (`profession` — eski nom, `kind` — yangi).
        profession = self.request.query_params.get('profession') or self.request.query_params.get('kind')
        if profession:
            qs = qs.filter(Q(kind=profession) | Q(user__profession=profession))
        return qs.order_by('-user__rating')

    @action(detail=False, methods=['get'], permission_classes=[permissions.IsAuthenticated])
    def my_listings(self, request):
        """Joriy foydalanuvchining (shu jumladan muddati o'tgan) e'lonlari."""
        qs = (
            ServiceProvider.objects.filter(user=request.user)
            .select_related('user').order_by('-created_at')
        )
        serializer = ServiceProviderSerializer(qs, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'], permission_classes=[permissions.IsAuthenticated])
    def rate(self, request, pk=None):
        """Ustaga / arxitektora reyting berish"""
        provider = self.get_object()
        target_user = provider.user

        if target_user == request.user:
            return Response({'error': "O'zingizga reyting bera olmaysiz."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            stars = int(request.data.get('stars', 5))
        except (ValueError, TypeError):
            return Response({'error': "Yulduzlar soni butun son bo'lishi kerak."}, status=status.HTTP_400_BAD_REQUEST)

        if not 1 <= stars <= 5:
            return Response({'error': "Reyting 1 dan 5 gacha bo'lishi kerak."}, status=status.HTTP_400_BAD_REQUEST)

        comment = request.data.get('comment', '').strip()

        from apps.ratings.models import Rating
        rating_obj, created = Rating.objects.update_or_create(
            user=request.user,
            target_user=target_user,
            defaults={'stars': stars, 'comment': comment}
        )
        target_user.update_rating()
        target_user.refresh_from_db()

        return Response({
            'message': "Reyting saqlandi!",
            'rating': target_user.rating,
            'rating_count': target_user.rating_count,
            'user_rating': {'id': rating_obj.id, 'stars': rating_obj.stars, 'comment': rating_obj.comment},
        }, status=status.HTTP_200_OK if not created else status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'])
    def ratings(self, request, pk=None):
        """Usta / arxitektor reytinglarini olish"""
        provider = self.get_object()
        from apps.ratings.models import Rating
        from apps.accounts.serializers import UserSerializer
        ratings = Rating.objects.filter(target_user=provider.user).select_related('user')
        data = [{
            'id': r.id,
            'stars': r.stars,
            'comment': r.comment,
            'created_at': r.created_at.isoformat(),
            'user_detail': {
                'id': r.user.id,
                'username': r.user.username,
                'first_name': r.user.first_name,
                'last_name': r.user.last_name,
                'avatar': r.user.avatar.url if r.user.avatar else None,
            }
        } for r in ratings]
        # Joriy foydalanuvchining reytingi
        user_rating = None
        if request.user.is_authenticated:
            ur = ratings.filter(user=request.user).first()
            if ur:
                user_rating = {'id': ur.id, 'stars': ur.stars, 'comment': ur.comment}
        return Response({'ratings': data, 'user_rating': user_rating})

    @action(detail=True, methods=['delete'], permission_classes=[permissions.IsAuthenticated])
    def delete_rating(self, request, pk=None):
        provider = self.get_object()
        from apps.ratings.models import Rating
        Rating.objects.filter(user=request.user, target_user=provider.user).delete()
        provider.user.update_rating()
        provider.user.refresh_from_db()
        return Response({'message': "Reyting o'chirildi", 'rating': provider.user.rating})

    @action(detail=False, methods=['get'])
    def architects(self, request):
        # E'lon turi (`kind`) bo'yicha filtrlanadi — foydalanuvchi bir vaqtda
        # bir nechta rolni egallashi mumkin (masalan, ham usta, ham me'mor).
        qs = self.get_queryset().filter(kind='architect')
        serializer = ServiceProviderSerializer(qs, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def builders(self, request):
        qs = self.get_queryset().filter(kind='builder')
        serializer = ServiceProviderSerializer(qs, many=True)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def repairmen(self, request):
        qs = self.get_queryset().filter(kind='repairman')
        serializer = ServiceProviderSerializer(qs, many=True)
        return Response(serializer.data)


class ServiceRequestViewSet(viewsets.ModelViewSet):
    serializer_class = ServiceRequestSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        return ServiceRequest.objects.filter(
            dj_models.Q(client=user) | dj_models.Q(provider__user=user)
        )

    def _is_participant(self, obj):
        user = self.request.user
        return bool(
            user.is_authenticated
            and (
                user.is_admin or user.is_super_admin
                or obj.client_id == user.id
                or (obj.provider_id and obj.provider.user_id == user.id)
            )
        )

    def get_object(self):
        obj = super().get_object()
        # Faqat so'rov ishtirokchilari (mijoz, usta yoki admin) amal bajara oladi.
        if not self._is_participant(obj):
            raise PermissionDenied("Bu so'rovga ruxsatingiz yo'q.")
        return obj

    def perform_create(self, serializer):
        serializer.save(client=self.request.user)

    def perform_update(self, serializer):
        # Mijoz (yoki admin) so'rov mazmunini o'zgartiradi; xizmat ko'rsatuvchi
        # esa faqat holatni (status) yangilay oladi — provayder/byudjetni
        # o'zgartirib boshqa ustaga qayta yo'naltira olmaydi.
        user = self.request.user
        instance = serializer.instance
        if user.is_admin or user.is_super_admin or instance.client_id == user.id:
            serializer.save()
        else:
            serializer.save(
                provider=instance.provider,
                description=instance.description,
                budget=instance.budget,
            )
