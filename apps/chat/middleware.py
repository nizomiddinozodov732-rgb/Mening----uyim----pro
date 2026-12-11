from http.cookies import SimpleCookie
from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from rest_framework_simplejwt.tokens import AccessToken
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

User = get_user_model()


@database_sync_to_async
def get_user_from_token(token_str):
    try:
        access_token = AccessToken(token_str)
        user_id = access_token.get('user_id')
        if user_id:
            return User.objects.get(id=user_id)
    except (InvalidToken, TokenError, User.DoesNotExist, Exception):
        pass
    return AnonymousUser()


class JWTAuthMiddleware:
    """
    Custom Channels middleware that authenticates users via JWT token
    passed in the query string (?token=...), Authorization header, or the
    HttpOnly access cookie (S-AUTH-1).
    """
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        query_string = scope.get('query_string', b'').decode('utf-8')
        query_params = parse_qs(query_string)
        token = query_params.get('token', [None])[0]

        # Agar query stringda bo'lmasa, headerlardan tekshirish
        if not token:
            headers = dict(scope.get('headers', []))
            auth_header = headers.get(b'authorization', b'').decode('utf-8')
            if auth_header.startswith('Bearer '):
                token = auth_header.split(' ')[1]

        # Yoki HttpOnly cookie'dan (frontend endi token bo'yicha localStorage
        # ishlatmaydi — brauzer cookie'ni WebSocket handshake'da yuboradi).
        if not token:
            headers = dict(scope.get('headers', []))
            cookie_header = headers.get(b'cookie', b'').decode('utf-8', 'ignore')
            if cookie_header:
                try:
                    cookies = SimpleCookie()
                    cookies.load(cookie_header)
                    morsel = cookies.get(settings.JWT_ACCESS_COOKIE)
                    if morsel:
                        token = morsel.value
                except Exception:
                    token = None

        if token:
            scope['user'] = await get_user_from_token(token)
        else:
            # Agar oldingi middleware scope ga user qo'ygan bo'lsa, saqlaymiz, aks holda AnonymousUser
            if 'user' not in scope:
                scope['user'] = AnonymousUser()

        return await self.app(scope, receive, send)


def JWTAuthMiddlewareStack(app):
    return JWTAuthMiddleware(app)

