import logging
from django.db import connection
from django.core.cache import cache
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status as drf_status

logger = logging.getLogger(__name__)


@api_view(['GET'])
@permission_classes([AllowAny])
def health_check(request):
    """
    GET /api/v1/health/

    Lightweight эндпоинт для балансировщиков нагрузки и Docker HEALTHCHECK.
    Не требует авторизации.

    LOW-1 FIX: детали ошибок подключения больше не раскрываются в HTTP-ответе.
    Раньше при сбое PostgreSQL ответ содержал строку вида:
      "error: could not connect to server at host kpe_db, port 5432"
    — что раскрывает топологию инфраструктуры внешним наблюдателям.
    Теперь клиент видит только "error", подробности идут только в логи.
    """
    checks = {}

    # ── PostgreSQL ────────────────────────────────────────────────────────────
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        checks['db'] = 'ok'
    except Exception:
        # LOW-1 FIX: детали ошибки только в логи, не в HTTP-ответ
        logger.exception("Health check: database unavailable")
        checks['db'] = 'error'

    # ── Redis / Cache ─────────────────────────────────────────────────────────
    try:
        cache.set('health_check_ping', 'pong', timeout=5)
        result = cache.get('health_check_ping')
        checks['cache'] = 'ok' if result == 'pong' else 'error'
        if result != 'pong':
            logger.error("Health check: cache returned unexpected value: %r", result)
    except Exception:
        # LOW-1 FIX: детали ошибки только в логи
        logger.exception("Health check: cache unavailable")
        checks['cache'] = 'error'

    # ── Итог ─────────────────────────────────────────────────────────────────
    all_ok      = all(v == 'ok' for v in checks.values())
    http_status = drf_status.HTTP_200_OK if all_ok else drf_status.HTTP_503_SERVICE_UNAVAILABLE

    return Response(
        {'status': 'ok' if all_ok else 'degraded', 'checks': checks},
        status=http_status,
    )
