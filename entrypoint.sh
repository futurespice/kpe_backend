#!/bin/sh
# entrypoint.sh — выполняется при каждом старте контейнера
set -e

echo "──────────────────────────────────────────────"
echo "  KPI OshSU Backend — Запуск контейнера"
echo "──────────────────────────────────────────────"

# 1. Ждём PostgreSQL
if [ -n "$POSTGRES_HOST" ]; then
    echo "→ Ожидаем PostgreSQL ($POSTGRES_HOST:${POSTGRES_PORT:-5432})..."
    until python -c "
import socket, sys, os, time
host = os.environ.get('POSTGRES_HOST', 'db')
port = int(os.environ.get('POSTGRES_PORT', 5432))
for i in range(30):
    try:
        s = socket.create_connection((host, port), timeout=2)
        s.close()
        sys.exit(0)
    except (socket.error, OSError):
        time.sleep(1)
sys.exit(1)
" ; do
        echo "  PostgreSQL ещё не готов, ждём..."
        sleep 2
    done
    echo "  ✓ PostgreSQL доступен."
fi

# 2. Применяем миграции
# MED-B: включает таблицы token_blacklist (OutstandingToken, BlacklistedToken),
# которые появились после добавления 'rest_framework_simplejwt.token_blacklist'
# в INSTALLED_APPS. Без migrate --noinput все refresh-запросы падали бы с:
#   OperationalError: no such table: token_blacklist_outstandingtoken
echo "→ Применяем миграции (включая token_blacklist)..."
python manage.py migrate --noinput
echo "  ✓ Миграции применены."

# 3. Собираем статику
echo "→ Собираем статику..."
python manage.py collectstatic --noinput --clear 2>/dev/null || true
echo "  ✓ Статика собрана."

echo "──────────────────────────────────────────────"

# 4. Запускаем переданную команду (CMD из docker-compose)
exec "$@"
