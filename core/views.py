from django.db import connection
from django.core.cache import cache
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status as drf_status


@api_view(['GET'])
@permission_classes([AllowAny])
def health_check(request):
    """
    GET /api/v1/health/

    Lightweight эндпоинт для балансировщиков нагрузки (Nginx, AWS ALB и т.д.)
    и Docker HEALTHCHECK.

    Проверяет:
      - доступность PostgreSQL (быстрый SELECT 1)
      - доступность Redis/Cache (быстрый get с fallback)

    Возвращает 200 если все сервисы живы, 503 если что-то упало.
    Не требует авторизации — балансировщик не передаёт токены.
    """
    checks = {}

    # ── PostgreSQL ────────────────────────────────────────────────────────────
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        checks['db'] = 'ok'
    except Exception as e:
        checks['db'] = f'error: {e}'

    # ── Redis / Cache ─────────────────────────────────────────────────────────
    try:
        cache.set('health_check_ping', 'pong', timeout=5)
        result = cache.get('health_check_ping')
        checks['cache'] = 'ok' if result == 'pong' else 'error: unexpected value'
    except Exception as e:
        checks['cache'] = f'error: {e}'

    # ── Итог ─────────────────────────────────────────────────────────────────
    all_ok = all(v == 'ok' for v in checks.values())
    http_status = drf_status.HTTP_200_OK if all_ok else drf_status.HTTP_503_SERVICE_UNAVAILABLE

    return Response({'status': 'ok' if all_ok else 'degraded', 'checks': checks}, status=http_status)
