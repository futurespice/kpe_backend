import os
from pathlib import Path
from datetime import timedelta
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# ──────────────────────────────────────────────────────────────────────────────
#  SECRET_KEY — только из env, захардкоженное значение удалено
# ──────────────────────────────────────────────────────────────────────────────
SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "Переменная окружения SECRET_KEY не задана. "
        "Сгенерируй: python -c \"from django.core.management.utils import "
        "get_random_secret_key; print(get_random_secret_key())\""
    )

DEBUG = os.environ.get('DEBUG', 'False') == 'True'

_raw_hosts = os.environ.get('ALLOWED_HOSTS', 'localhost,127.0.0.1')
ALLOWED_HOSTS = [h.strip() for h in _raw_hosts.split(',') if h.strip()]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # Third party
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'drf_spectacular',
    'corsheaders',
    'django_filters',

    # Local apps
    'core',
    'users',
    'structure',
    'tasks',
    'kpi',
    'documents',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# ──────────────────────────────────────────────────────────────────────────────
#  База данных — PostgreSQL (SQLite закомментирован для локальной разработки)
# ──────────────────────────────────────────────────────────────────────────────
DATABASES = {
    'default': {
        'ENGINE':   'django.db.backends.postgresql',
        'NAME':     os.environ.get('POSTGRES_DB',       'kpe_db'),
        'USER':     os.environ.get('POSTGRES_USER',     'kpe_user'),
        'PASSWORD': os.environ.get('POSTGRES_PASSWORD', 'kpe_password'),
        'HOST':     os.environ.get('POSTGRES_HOST',     'localhost'),
        'PORT':     os.environ.get('POSTGRES_PORT',     '5432'),
        'OPTIONS':  {'connect_timeout': 10},
    }
}

# Для локальной разработки без PostgreSQL — раскомментируй:
# DATABASES = {
#     'default': {
#         'ENGINE': 'django.db.backends.sqlite3',
#         'NAME': BASE_DIR / 'db.sqlite3',
#     }
# }

# ──────────────────────────────────────────────────────────────────────────────
#  Кэш
# ──────────────────────────────────────────────────────────────────────────────
REDIS_URL        = os.environ.get('CELERY_BROKER_URL', 'redis://localhost:6379/0')
_USE_REDIS_CACHE = os.environ.get('USE_REDIS_CACHE', 'True') == 'True'

if _USE_REDIS_CACHE:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': REDIS_URL,
            'OPTIONS': {'socket_connect_timeout': 5, 'socket_timeout': 5},
            'KEY_PREFIX': 'kpe',
            'TIMEOUT': 60 * 30,
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND':  'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'kpe-locmem',
        }
    }

# ──────────────────────────────────────────────────────────────────────────────
#  Аутентификация
# ──────────────────────────────────────────────────────────────────────────────
AUTH_USER_MODEL = 'users.User'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ──────────────────────────────────────────────────────────────────────────────
#  Интернационализация
# ──────────────────────────────────────────────────────────────────────────────
LANGUAGE_CODE = 'ru-ru'
TIME_ZONE     = 'Asia/Bishkek'
USE_I18N      = True
USE_TZ        = True

# ──────────────────────────────────────────────────────────────────────────────
#  Медиа и статика
# ──────────────────────────────────────────────────────────────────────────────
STATIC_URL  = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL   = '/media/'
MEDIA_ROOT  = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# ──────────────────────────────────────────────────────────────────────────────
#  Django REST Framework
# ──────────────────────────────────────────────────────────────────────────────
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'users.authentication.CookieJWTAuthentication',
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_SCHEMA_CLASS':     'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE':                20,
    'DEFAULT_FILTER_BACKENDS':  ['django_filters.rest_framework.DjangoFilterBackend'],
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon':  '60/minute',
        'user':  '300/minute',
        # HIGH-4 FIX: специальный лимит для эндпоинта логина.
        # Без отдельного throttle brute-force получал 60 попыток/мин с одного IP.
        # LoginRateThrottle в users/views.py использует этот scope.
        # 5 попыток/мин — достаточно для нормальной работы, неприемлемо для брутфорса.
        'login': '5/minute',
    },
    'EXCEPTION_HANDLER': 'rest_framework.views.exception_handler',
}

# ──────────────────────────────────────────────────────────────────────────────
#  Simple JWT
# ──────────────────────────────────────────────────────────────────────────────
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME':    timedelta(minutes=15),
    'REFRESH_TOKEN_LIFETIME':   timedelta(days=7),
    'ROTATE_REFRESH_TOKENS':    True,
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN':        True,
    'AUTH_HEADER_TYPES':        ('Bearer',),
    'TOKEN_OBTAIN_SERIALIZER':  'users.serializers.CustomTokenObtainPairSerializer',
    'AUTH_COOKIE':           'access_token',
    'AUTH_COOKIE_REFRESH':   'refresh_token',
    'AUTH_COOKIE_SECURE':    not DEBUG,
    'AUTH_COOKIE_HTTP_ONLY': True,
    'AUTH_COOKIE_SAMESITE':  'Strict',
}

# ──────────────────────────────────────────────────────────────────────────────
#  drf-spectacular (OpenAPI 3.0 / Swagger)
# ──────────────────────────────────────────────────────────────────────────────
SPECTACULAR_SETTINGS = {
    'TITLE':       'KPI OshSU API',
    'DESCRIPTION': (
        'Информационная система управления задачами и оценки KPI ОшГУ.\n\n'
        '**Аутентификация:**\n'
        '- Браузер: JWT токен устанавливается в httpOnly cookie при логине '
        '(POST /api/v1/auth/token/). Cookie отправляется автоматически.\n'
        '- Swagger UI / API-клиенты: нажмите кнопку **Authorize** и введите '
        'Bearer-токен, полученный из POST /api/v1/auth/token/.'
    ),
    'VERSION':     '1.0.0',
    'SERVE_INCLUDE_SCHEMA':    False,
    'COMPONENT_SPLIT_REQUEST': True,
    'SECURITY': [
        {'cookieAuth': []},
        {'bearerAuth': []},
    ],
    'SECURITY_DEFINITIONS': {
        'bearerAuth': {
            'type':         'http',
            'scheme':       'bearer',
            'bearerFormat': 'JWT',
            'description':  'Введите access-токен из ответа POST /api/v1/auth/token/',
        },
    },
}

# ──────────────────────────────────────────────────────────────────────────────
#  Celery
# ──────────────────────────────────────────────────────────────────────────────
CELERY_BROKER_URL        = os.environ.get('CELERY_BROKER_URL',     'redis://localhost:6379/0')
CELERY_RESULT_BACKEND    = os.environ.get('CELERY_RESULT_BACKEND', 'redis://localhost:6379/0')
CELERY_ACCEPT_CONTENT    = ['json']
CELERY_TASK_SERIALIZER   = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE          = TIME_ZONE

# ──────────────────────────────────────────────────────────────────────────────
#  CORS
# ──────────────────────────────────────────────────────────────────────────────
if DEBUG:
    CORS_ALLOW_ALL_ORIGINS = True
else:
    CORS_ALLOW_ALL_ORIGINS  = False
    CORS_ALLOWED_ORIGINS    = [
        'https://kpi.oshsu.kg',
    ]

CORS_ALLOW_CREDENTIALS = True

# ──────────────────────────────────────────────────────────────────────────────
#  Файловая загрузка
# ──────────────────────────────────────────────────────────────────────────────
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024  # 10 МБ
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024  # 10 МБ

# ──────────────────────────────────────────────────────────────────────────────
#  Документы / Криптомодуль
# ──────────────────────────────────────────────────────────────────────────────
DOCUMENT_VERIFY_URL_BASE = os.environ.get(
    'VERIFY_URL_BASE',
    'http://localhost:3000/verify/' if DEBUG else 'https://kpi.oshsu.kg/verify/',
)

SIGNING_KEY_ENCRYPTION_KEY = os.environ.get('SIGNING_KEY_ENCRYPTION_KEY')
if not SIGNING_KEY_ENCRYPTION_KEY:
    raise ImproperlyConfigured(
        "SIGNING_KEY_ENCRYPTION_KEY не задан в переменных окружения. "
        "Генерация: python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
    )

# ──────────────────────────────────────────────────────────────────────────────
#  Cookie / CSRF
# ──────────────────────────────────────────────────────────────────────────────
CSRF_COOKIE_HTTPONLY  = False
CSRF_COOKIE_SAMESITE  = 'Strict'
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE    = not DEBUG

# ──────────────────────────────────────────────────────────────────────────────
#  Настройки безопасности HTTPS
# ──────────────────────────────────────────────────────────────────────────────
if not DEBUG:
    SECURE_SSL_REDIRECT            = True
    SECURE_PROXY_SSL_HEADER        = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_HSTS_SECONDS            = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD            = True
    SECURE_CONTENT_TYPE_NOSNIFF    = True
else:
    SECURE_SSL_REDIRECT = False
    SECURE_HSTS_SECONDS = 0
