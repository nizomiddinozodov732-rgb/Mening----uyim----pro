import logging

from django.conf import settings
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import services
from .serializers import AIChatRequestSerializer

logger = logging.getLogger(__name__)


class BaseAIChatView(APIView):
    """AI yordamchiga so'rov. Kalit yo'q yoki xatolik bo'lsa 503 qaytaradi —
    frontend o'zining tayyor (fallback) javoblariga o'tadi."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'ai_chat'
    system_prompt = services.USER_SYSTEM_PROMPT

    def post(self, request):
        serializer = AIChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if not services.is_configured():
            return Response(
                {'error': "AI xizmati sozlanmagan.", 'code': 'ai_not_configured'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        try:
            reply = services.chat(
                serializer.validated_data['messages'], self.system_prompt,
            )
        except services.AIError as exc:
            logger.warning('AI chat xatosi: %s', exc)
            return Response(
                {'error': str(exc), 'code': 'ai_error'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        cfg = services._get_ai_config()
        return Response({'reply': reply, 'model': cfg.get('model') or settings.AI_MODEL})


class AIChatView(BaseAIChatView):
    """Sayt bo'ylab suzuvchi yordamchi — anonim foydalanuvchi ham foydalanadi."""


class AdminAIChatView(BaseAIChatView):
    """Admin panel AI yordamchisi — faqat adminlar uchun."""

    permission_classes = [IsAuthenticated]
    system_prompt = services.ADMIN_SYSTEM_PROMPT

    def post(self, request):
        user = request.user
        if not (user.is_staff or user.is_admin or user.is_super_admin):
            return Response(
                {'error': "Ruxsat yo'q.", 'code': 'forbidden'},
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().post(request)
