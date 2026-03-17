"""
config/settings_test.py
───────────────────────
Настройки для запуска тестов без PostgreSQL.

Использование:
    pytest --ds=config.settings_test
    # или через pytest.ini / pyproject.toml:
    # [pytest]
    # DJANGO_SETTINGS_MODULE = config.settings_test

FIX: os.environ.setdefault вызывается ДО from .settings import *
Иначе settings.py бросает ImproperlyConfigured при проверке SECRET_KEY
и SIGNING_KEY_ENCRYPTION_KEY раньше, чем settings_test.py успевает
переопределить эти значения.
"""
import os

# Устанавливаем тестовые значения ДО импорта основного settings.py
os.environ.setdefault('SECRET_KEY', 'test-secret-key-only-for-tests-never-use-in-prod')
os.environ.setdefault(
    'SIGNING_KEY_ENCRYPTION_KEY',
    'dGVzdC10ZXN0LXRlc3QtdGVzdC10ZXN0dGVzdA==',  # 32 байта base64
)

from .settings import *  # noqa: F401, F403, E402

# ── Переопределяем только то, что нужно для тестов ────────────────────────────

# SQLite in-memory — быстро, не требует запущенного PostgreSQL
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME':   ':memory:',
    }
}

# Отключаем Redis — тесты не требуют запущенного Redis
USE_REDIS_CACHE = False
CACHES = {
    'default': {
        'BACKEND':  'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'test-locmem',
    }
}

# Отключаем Celery — задачи выполняются синхронно в тестах
CELERY_TASK_ALWAYS_EAGER     = True
CELERY_TASK_EAGER_PROPAGATES = True

# Ускоряем хэширование паролей (MD5 вместо bcrypt/argon2)
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.MD5PasswordHasher',
]

# Отключаем SSL-redirect в тестах
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
