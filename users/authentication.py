"""
users/authentication.py
───────────────────────
FIX CRIT-5: CookieJWTAuthentication — читает JWT из httpOnly cookie.
Это защищает токен от кражи через XSS, т.к. httpOnly cookies недоступны из JS.

Порядок попытки аутентификации:
  1. Стандартный Authorization: Bearer <token> заголовок (для API-клиентов / Swagger)
  2. Cookie 'access_token' (для браузерных клиентов)

FIX drf_spectacular.W001: добавлен CookieJWTOpenApiAuthenticationExtension,
чтобы Swagger корректно документировал этот аутентификатор.
Без него drf-spectacular выдавал предупреждение на каждый ViewSet и не включал
схему безопасности 'cookieAuth' в сгенерированный OpenAPI-документ.
"""
from django.conf import settings
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from drf_spectacular.extensions import OpenApiAuthenticationExtension


class CookieJWTAuthentication(JWTAuthentication):
    """
    Расширенная JWT-аутентификация: поддерживает как Bearer-заголовок,
    так и httpOnly cookie.
    """

    def authenticate(self, request):
        # 1. Пробуем стандартный Authorization заголовок
        header = self.get_header(request)
        if header is not None:
            raw_token = self.get_raw_token(header)
            if raw_token is not None:
                try:
                    validated = self.get_validated_token(raw_token)
                    return self.get_user(validated), validated
                except (InvalidToken, TokenError):
                    pass

        # 2. Читаем из httpOnly cookie
        cookie_name = getattr(settings, 'SIMPLE_JWT', {}).get('AUTH_COOKIE', 'access_token')
        raw_token = request.COOKIES.get(cookie_name)
        if not raw_token:
            return None

        try:
            validated = self.get_validated_token(raw_token.encode())
            return self.get_user(validated), validated
        except (InvalidToken, TokenError):
            return None


class CookieJWTOpenApiAuthenticationExtension(OpenApiAuthenticationExtension):
    """
    FIX drf_spectacular.W001: регистрирует CookieJWTAuthentication в Swagger.

    Описывает два способа аутентификации:
      • Bearer-заголовок (для Swagger UI / API-клиентов)
      • httpOnly cookie access_token (для браузерных клиентов)

    В Swagger UI будет доступна кнопка "Authorize" с полем для Bearer-токена.
    Cookie-аутентификация работает автоматически при наличии cookie в браузере.
    """
    target_class = 'users.authentication.CookieJWTAuthentication'
    name = 'cookieAuth'

    def get_security_definition(self, auto_schema):
        return {
            'type': 'apiKey',
            'in': 'cookie',
            'name': getattr(settings, 'SIMPLE_JWT', {}).get('AUTH_COOKIE', 'access_token'),
            'description': (
                'JWT access token, хранящийся в httpOnly cookie. '
                'Устанавливается автоматически при логине через POST /api/v1/auth/token/. '
                'Для тестирования в Swagger используйте схему bearerAuth.'
            ),
        }
