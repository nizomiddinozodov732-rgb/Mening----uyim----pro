"""JWT autentifikatsiya: access tokenni HttpOnly cookie'dan o'qish.

S-AUTH-1: ilgari token `localStorage`da saqlanib, `Authorization: Bearer`
sarlavhasi orqali yuborilar edi — XSS orqali o'g'irlanishi mumkin edi. Endi
backend login/register paytida tokenni HttpOnly cookie'ga ham yozadi va shu
cookie orqali autentifikatsiya qiladi. Sarlavha orqali autentifikatsiya
(SimpleJWT standart klassi) zaxira sifatida saqlanadi — mavjud API mijozlar
va testlar ishlashda davom etadi.
"""
from django.conf import settings
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError


class CookieJWTAuthentication(JWTAuthentication):
    """Cookie'dagi access token bo'yicha autentifikatsiya.

    Cookie bo'lmasa `None` qaytaradi va DRF keyingi autentifikatsiya klassiga
    (sarlavha orqali) o'tadi. Cookie mavjud, lekin yaroqsiz/eskirgan bo'lsa ham
    `None` qaytaramiz — natijada himoyalangan endpoint 401 beradi va frontend
    `/auth/token/refresh/` orqali tokenni yangilaydi.
    """

    def authenticate(self, request):
        raw_token = request.COOKIES.get(settings.JWT_ACCESS_COOKIE)
        if not raw_token:
            return None
        try:
            validated_token = self.get_validated_token(raw_token)
            return self.get_user(validated_token), validated_token
        except (InvalidToken, TokenError):
            return None
