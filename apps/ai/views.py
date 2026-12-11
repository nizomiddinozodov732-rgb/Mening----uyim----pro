import json
import logging

from django.conf import settings
from django.http import StreamingHttpResponse
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from . import services
from .serializers import AIChatRequestSerializer

logger = logging.getLogger(__name__)


def _sse(payload):
    """Server-Sent Events (SSE) formatidagi bitta hodisani yasaydi."""
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


class BaseAIChatView(APIView):
    """AI yordamchiga so'rov. Kalit yo'q yoki xatolik bo'lsa 503 qaytaradi —
    frontend o'zining tayyor (fallback) javoblariga o'tadi.

    `stream: true` (yoki `?stream=1`) yuborilsa — javob SSE oqimi sifatida
    bo'laklab (real vaqtda) qaytariladi."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'ai_chat'
    system_prompt = services.USER_SYSTEM_PROMPT
    # Sayt yordamchisi uchun: tilga mos prompt tanlanadi va bilim bazasi
    # (RAG-lite) qo'llaniladi. Admin yordamchisida bu o'chirilgan.
    supports_lang = False
    use_knowledge = False

    def get_system_prompt(self, lang):
        """Tilga mos system promptni qaytaradi (kerak bo'lsa)."""
        if self.supports_lang:
            return services.get_user_system_prompt(lang)
        return self.system_prompt

    def post(self, request):
        serializer = AIChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if not services.is_configured():
            return Response(
                {'error': "AI xizmati sozlanmagan.", 'code': 'ai_not_configured'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        messages = serializer.validated_data['messages']
        lang = self._resolve_lang(serializer.validated_data.get('lang'), request)
        system_prompt = self.get_system_prompt(lang)

        wants_stream = (
            request.query_params.get('stream') in ('1', 'true', 'True')
            or bool(request.data.get('stream'))
        )
        if wants_stream:
            return self.stream_response(messages, system_prompt, lang)

        try:
            reply = services.chat(
                messages, system_prompt, lang=lang, augment=self.use_knowledge,
            )
        except services.AIError as exc:
            logger.warning('AI chat xatosi: %s', exc)
            return Response(
                {'error': str(exc), 'code': 'ai_error'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        cfg = services._get_ai_config()
        return Response({'reply': reply, 'model': cfg.get('model') or settings.AI_MODEL})

    @staticmethod
    def _resolve_lang(value, request):
        """So'rovdagi tilni aniqlaydi (uz/ru/en, mos bo'lmasa — None)."""
        lang = (value or request.query_params.get('lang') or '').strip().lower()
        return lang if lang in ('uz', 'ru', 'en') else None

    def stream_response(self, messages, system_prompt, lang=None):
        """Javobni SSE oqimi (`text/event-stream`) ko'rinishida qaytaradi."""

        def event_stream():
            yield _sse({'type': 'start'})
            try:
                stream = services.chat_stream(
                    messages, system_prompt, lang=lang, augment=self.use_knowledge,
                )
                for piece in stream:
                    yield _sse({'type': 'delta', 'content': piece})
            except services.AIError as exc:
                logger.warning('AI stream xatosi: %s', exc)
                yield _sse({'type': 'error', 'message': str(exc)})
                return
            yield _sse({'type': 'done'})

        response = StreamingHttpResponse(event_stream(), content_type='text/event-stream')
        response['Cache-Control'] = 'no-cache'
        # Nginx/proxy javobni buferlab qo'ymasligi uchun.
        response['X-Accel-Buffering'] = 'no'
        return response


class AIChatView(BaseAIChatView):
    """Sayt bo'ylab suzuvchi yordamchi — anonim foydalanuvchi ham foydalanadi."""

    supports_lang = True
    use_knowledge = True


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
