import logging

from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import ScopedRateThrottle, UserRateThrottle
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from django.conf import settings
from django.contrib.auth import get_user_model, authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils import timezone
from .middleware import (
    get_client_ip, log_security_event, register_failed_login, reset_failed_logins,
)
from .serializers import (
    RegisterSerializer, OwnUserSerializer,
    PublicUserSerializer, UserProfileUpdateSerializer, AdminUserSerializer,
)
from .permissions import IsAdmin, IsSuperAdmin

User = get_user_model()
logger = logging.getLogger(__name__)


# ── JWT cookie yordamchilari ───────────────────────────────
# S-AUTH-1: tokenlar HttpOnly cookie'ga yoziladi (localStorage emas).
def set_auth_cookies(response, access=None, refresh=None):
    """Javobga access/refresh tokenni HttpOnly cookie sifatida o'rnatadi."""
    if access:
        response.set_cookie(
            settings.JWT_ACCESS_COOKIE, access,
            max_age=settings.JWT_ACCESS_COOKIE_MAX_AGE,
            httponly=True,
            secure=settings.JWT_COOKIE_SECURE,
            samesite=settings.JWT_COOKIE_SAMESITE,
            path='/',
        )
    if refresh:
        response.set_cookie(
            settings.JWT_REFRESH_COOKIE, refresh,
            max_age=settings.JWT_REFRESH_COOKIE_MAX_AGE,
            httponly=True,
            secure=settings.JWT_COOKIE_SECURE,
            samesite=settings.JWT_COOKIE_SAMESITE,
            path='/',
        )


def clear_auth_cookies(response):
    """Auth cookie'larni o'chiradi (logout)."""
    response.delete_cookie(settings.JWT_ACCESS_COOKIE, path='/')
    response.delete_cookie(settings.JWT_REFRESH_COOKIE, path='/')


class LoginView(APIView):
    """Username yoki Email bilan login.

    Brute-force himoyasi: throttle (10/min) + 15 daqiqada 10 xatodan keyin
    IP avtomatik bloklanadi. Barcha urinishlar SecurityLog'ga yoziladi.
    """
    permission_classes = [permissions.AllowAny]
    throttle_scope = 'login'

    def post(self, request):
        credential = request.data.get('username', '').strip()
        password   = request.data.get('password', '')
        ip = get_client_ip(request)
        device = request.META.get('HTTP_USER_AGENT', '')

        if not credential or not password:
            return Response({'error': "Username/email va parol kiritish shart"}, status=400)

        # Email bilan qidiruv
        user = None
        if '@' in credential:
            # `email` maydoni unique emas — `.get()` bir nechta yozuvda
            # `MultipleObjectsReturned` (500) berishi mumkin. Shuning uchun
            # `.filter().first()` ishlatamiz.
            user_obj = User.objects.filter(email__iexact=credential).first()
            if user_obj is not None:
                user = authenticate(request, username=user_obj.username, password=password)

        # Username bilan qidiruv
        if user is None:
            user = authenticate(request, username=credential, password=password)

        # V-10: `authenticate()` nofaol (is_active=False) foydalanuvchi uchun
        # `None` qaytaradi, shu sababli bu yerda 400 (neytral xato) qaytadi —
        # nofaol akkaunt uchun alohida 403 shoxobchasi yetib bo'lmaydigan edi
        # va foydalanuvchi mavjudligini oshkor qilish xavfi bor edi.
        if user is None:
            remaining = register_failed_login(ip)
            log_security_event(
                None, 'login_failed', ip,
                details=f"Xato login urinishi: {credential[:100]}",
                device_info=device,
            )
            payload = {'error': "Username/email yoki parol noto'g'ri"}
            if isinstance(remaining, int) and remaining <= 3:
                payload['error'] += f". Diqqat: {remaining} ta urinish qoldi"
            return Response(payload, status=400)

        reset_failed_logins(ip)
        log_security_event(user, 'login_success', ip, details="Muvaffaqiyatli kirish", device_info=device)

        # Birinchi kirishni aniqlaymiz (JWT ishlatilgani uchun Django `login()`
        # chaqirilmaydi — `last_login` ni qo'lda yangilaymiz).
        is_first_login = user.last_login is None
        user.last_login = timezone.now()
        user.save(update_fields=['last_login'])

        # Birinchi kirishda super admin belgilagan standart limitni beramiz.
        if is_first_login:
            try:
                from apps.payments.quota import grant_default_limit
                grant_default_limit(user)
            except Exception:
                # Limit berish login jarayonini to'xtatmasligi kerak.
                logger.exception("Standart limit berishda xatolik (user=%s)", user.pk)

        refresh = RefreshToken.for_user(user)
        access = str(refresh.access_token)
        response = Response({
            'access':  access,
            'refresh': str(refresh),
        })
        # S-AUTH-1: tokenlarni HttpOnly cookie'ga ham yozamiz (frontend uchun).
        set_auth_cookies(response, access=access, refresh=str(refresh))
        return response


class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    throttle_scope = 'register'

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        access = str(refresh.access_token)
        response = Response({
            'user': OwnUserSerializer(user).data,
            'tokens': {
                'refresh': str(refresh),
                'access': access,
            }
        }, status=status.HTTP_201_CREATED)
        # S-AUTH-1: tokenlarni HttpOnly cookie'ga ham yozamiz (frontend uchun).
        set_auth_cookies(response, access=access, refresh=str(refresh))
        return response


class LogoutView(APIView):
    """Auth cookie'larni o'chiradi va refresh tokenni blacklist'ga qo'shadi."""
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        refresh = request.COOKIES.get(settings.JWT_REFRESH_COOKIE) or request.data.get('refresh')
        if refresh:
            try:
                RefreshToken(refresh).blacklist()
            except Exception:
                # Yaroqsiz/eskirgan token — logout'ni to'xtatmaymiz.
                pass
        response = Response({'message': 'Tizimdan chiqdingiz'})
        clear_auth_cookies(response)
        return response


class CookieTokenRefreshView(APIView):
    """Access tokenni cookie'dagi refresh token orqali yangilaydi.

    S-AUTH-1: `SimpleJWT` standart `TokenRefreshView` refresh tokenni faqat
    so'rov tanasidan o'qiydi — frontendda token `localStorage`da saqlanmagani
    sababli refresh tokenni cookie'dan o'qiymiz va yangi tokenni yana
    HttpOnly cookie'ga yozamiz.
    """
    permission_classes = [permissions.AllowAny]
    throttle_scope = 'token_refresh'

    def post(self, request):
        refresh = request.data.get('refresh') or request.COOKIES.get(settings.JWT_REFRESH_COOKIE)
        if not refresh:
            return Response({'detail': "Refresh token topilmadi"}, status=status.HTTP_401_UNAUTHORIZED)

        serializer = TokenRefreshSerializer(data={'refresh': refresh})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        response = Response(data)
        set_auth_cookies(response, access=data.get('access'), refresh=data.get('refresh'))
        return response


class ProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = OwnUserSerializer
    permission_classes = [permissions.IsAuthenticated]
    # S-2.4: parolni almashtirishda ham throttle qo'llanadi (joriy parolni
    # cheksiz urinib ko'rishning oldini oladi).
    throttle_scope = 'password_change'

    def get_throttles(self):
        """Faqat parol almashtirish (POST) qat'iy throttle ostida bo'ladi.

        Profilni o'qish (GET) va yangilash (PATCH/PUT) admin panel har
        ochilganda chaqiriladi — ular standart `UserRateThrottle` (yuqori
        limit) ostida bo'lishi kerak, aks holda `password_change` (10/soat)
        limiti tezda tugab, panelga kirish bloklanadi (429).
        """
        if self.request.method == 'POST':
            return [ScopedRateThrottle()]
        return [UserRateThrottle()]

    def get_object(self):
        return self.request.user

    def get_serializer_class(self):
        if self.request.method in ['PUT', 'PATCH']:
            return UserProfileUpdateSerializer
        return OwnUserSerializer

    def post(self, request):
        """Profil sahifasidan parolni o'zgartirish (old_password + new_password)"""
        old_password = request.data.get('old_password', '')
        new_password = request.data.get('new_password', '')

        if not request.user.check_password(old_password):
            return Response({'error': "Joriy parol noto'g'ri"}, status=status.HTTP_400_BAD_REQUEST)
        if len(new_password) < 8:
            return Response({'error': "Yangi parol kamida 8 ta belgidan iborat bo'lishi kerak"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            validate_password(new_password, user=request.user)
        except ValidationError as exc:
            return Response({'error': ' '.join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

        request.user.set_password(new_password)
        request.user.save(update_fields=['password'])
        return Response({'message': "Parol muvaffaqiyatli o'zgartirildi"})


class UserDetailView(generics.RetrieveAPIView):
    queryset = User.objects.all()
    # V-4: ommaviy tafsilot — faqat minimal (PII'siz) maydonlar
    serializer_class = PublicUserSerializer
    permission_classes = [permissions.AllowAny]


class UserListView(generics.ListAPIView):
    # V-4: ommaviy ro'yxat — PII va ochiq kalit chiqarilmaydi
    serializer_class = PublicUserSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        queryset = User.objects.filter(is_active=True)
        profession = self.request.query_params.get('profession')
        if profession:
            queryset = queryset.filter(profession=profession)
        # Faqat ruxsat etilgan maydonlar bo'yicha saralash (xato 500 ning oldini oladi)
        allowed_ordering = {'rating', '-rating', 'date_joined', '-date_joined', 'username', '-username'}
        ordering = self.request.query_params.get('ordering', '-rating')
        if ordering not in allowed_ordering:
            ordering = '-rating'
        return queryset.order_by(ordering)


class TopProfessionalsView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        top_sellers = User.objects.filter(profession='seller', is_active=True).order_by('-rating')[:6]
        top_builders = User.objects.filter(profession='builder', is_active=True).order_by('-rating')[:6]
        top_repairmen = User.objects.filter(profession='repairman', is_active=True).order_by('-rating')[:6]
        top_architects = User.objects.filter(profession='architect', is_active=True).order_by('-rating')[:6]
        return Response({
            'sellers': PublicUserSerializer(top_sellers, many=True).data,
            'builders': PublicUserSerializer(top_builders, many=True).data,
            'repairmen': PublicUserSerializer(top_repairmen, many=True).data,
            'architects': PublicUserSerializer(top_architects, many=True).data,
        })


# ===== ADMIN VIEWS =====

class AdminUserListView(generics.ListAPIView):
    serializer_class = AdminUserSerializer
    permission_classes = [IsAdmin]

    def get_queryset(self):
        return User.objects.all().order_by('-date_joined')


class AdminUserUpdateView(generics.UpdateAPIView):
    serializer_class = AdminUserSerializer
    permission_classes = [IsAdmin]
    queryset = User.objects.all()


class AdminStatsView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        from apps.properties.models import Property
        from apps.complaints.models import Complaint

        return Response({
            'total_users': User.objects.count(),
            'active_users': User.objects.filter(is_active=True).count(),
            'sellers': User.objects.filter(profession='seller').count(),
            'builders': User.objects.filter(profession='builder').count(),
            'architects': User.objects.filter(profession='architect').count(),
            'repairmen': User.objects.filter(profession='repairman').count(),
            'total_properties': Property.objects.count(),
            'active_properties': Property.objects.filter(status='active').count(),
            'pending_complaints': Complaint.objects.filter(status='pending').count(),
        })


# ===== SUPER ADMIN =====

class SuperAdminManageAdminView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request, pk):
        try:
            user = User.objects.get(pk=pk)
            action = request.data.get('action')
            if action == 'make_admin':
                user.is_admin = True
                user.save()
            elif action == 'remove_admin':
                user.is_admin = False
                user.save()
            elif action == 'deactivate':
                user.is_active = False
                user.save()
            elif action == 'activate':
                user.is_active = True
                user.save()
            else:
                # Noma'lum/noto'g'ri action — aniq xato qaytaramiz.
                return Response(
                    {'error': "Noto'g'ri amal (action)"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(AdminUserSerializer(user).data)
        except User.DoesNotExist:
            return Response({'error': 'Foydalanuvchi topilmadi'}, status=404)
