import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
import yaml
from django.utils.translation import gettext_lazy as _
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

_secret_key = os.getenv('SECRET_KEY')
DEBUG = os.getenv('DEBUG', 'False') == 'True'

if not _secret_key:
    if DEBUG:
        import warnings

        _secret_key = 'django-insecure-dev-only-key-do-not-use-in-production'  # noqa: S105
        warnings.warn(
            'SECRET_KEY is not set. Using insecure default — set SECRET_KEY in .env for production.',
            stacklevel=2,
        )
    else:
        from django.core.exceptions import ImproperlyConfigured

        raise ImproperlyConfigured('SECRET_KEY environment variable must be set in production.')

SECRET_KEY = _secret_key

# config.yaml (runtime configuration)
_config_path = BASE_DIR / 'config.yaml'
if _config_path.exists():
    with open(_config_path, encoding='utf-8') as _f:
        CONFIG = yaml.safe_load(_f) or {}
else:
    CONFIG = {}

_hosts_env = os.getenv('ALLOWED_HOSTS', '')
ALLOWED_HOSTS = [h for h in _hosts_env.split(',') if h] or ['localhost', '127.0.0.1']

# Application definition
INSTALLED_APPS = [
    'daphne',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Third-party
    'channels',
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'django_filters',
    'django_ratelimit',
    'drf_spectacular',
    'whitenoise.runserver_nostatic',
    # Local apps
    'apps.users',
    'apps.notes',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'config.middleware.ContentSecurityPolicyMiddleware',
    'config.middleware.OriginValidationMiddleware',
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
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels_redis.core.RedisChannelLayer',
        'CONFIG': {
            'hosts': [os.getenv('REDIS_URL', 'redis://localhost:6379/0')],
        },
    },
}

DATABASES = {
    'default': dj_database_url.config(
        default=f'sqlite:///{BASE_DIR / "db.sqlite3"}',
        conn_max_age=60,
    )
}

# Custom user model
AUTH_USER_MODEL = 'users.CustomUser'

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 8},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
    {
        'NAME': 'apps.users.validators.ComplexityValidator',
    },
]


# Internationalization
LANGUAGE_CODE = os.getenv('LANGUAGE_CODE', 'ru')
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# Каталог переводов бэкенда (locale/en/LC_MESSAGES/django.po)
LOCALE_PATHS = [BASE_DIR / 'locale']


# Static files
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

STORAGES = {
    'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
    'staticfiles': {'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage'},
}

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

SILENCED_SYSTEM_CHECKS = ['django_ratelimit.W001']

_cors_env = os.getenv('CORS_ALLOWED_ORIGINS', '')
_cors_list = [o for o in _cors_env.split(',') if o]
if not _cors_list:
    if DEBUG:
        _cors_list = ['http://localhost:5173', 'http://localhost:3000']
    else:
        from django.core.exceptions import ImproperlyConfigured

        raise ImproperlyConfigured(
            'CORS_ALLOWED_ORIGINS environment variable is required in production. '
            'Set it to a comma-separated list of allowed origins, e.g. '
            'https://app.example.com,https://www.example.com'
        )
CORS_ALLOWED_ORIGINS = _cors_list
CORS_ALLOW_CREDENTIALS = True

# REST Framework
API_PAGE_SIZE = int(os.getenv('API_PAGE_SIZE', '20'))

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'apps.users.authentication.JWTCookieAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': API_PAGE_SIZE,
    'DEFAULT_FILTER_BACKENDS': [
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ],
    'DEFAULT_VERSIONING_CLASS': 'rest_framework.versioning.AcceptHeaderVersioning',
    'DEFAULT_VERSION': 'v1',
    'ALLOWED_VERSIONS': ['v1'],
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
}

SPECTACULAR_SETTINGS = {
    'TITLE': 'Clarix API',
    'DESCRIPTION': 'AI-заметки: аутентификация, заметки, гибридный поиск, публичные ссылки.',
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'COMPONENT_SPLIT_REQUEST': True,
}

# ─── Celery ───────────────────────────────────────────────────────────────────
CELERY_BROKER_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
CELERY_RESULT_BACKEND = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True

CELERY_BEAT_SCHEDULE = {
    'requeue-stale-ai': {
        'task': 'apps.notes.tasks.requeue_stale_ai',
        'schedule': 600,  # каждые 10 минут
    },
    'cleanup-token-blacklist': {
        'task': 'apps.users.tasks.cleanup_token_blacklist',
        'schedule': 86400,  # раз в сутки
    },
}

# ─── Groq ─────────────────────────────────────────────────────────────────────
GROQ_API_KEY = os.getenv('GROQ_API_KEY', '')
if not GROQ_API_KEY:
    if DEBUG:
        import warnings

        warnings.warn(
            'GROQ_API_KEY is not set — AI features will fail at runtime',
            RuntimeWarning,
            stacklevel=2,
        )
    else:
        from django.core.exceptions import ImproperlyConfigured

        raise ImproperlyConfigured('GROQ_API_KEY environment variable is required in production')
GROQ_MODEL = os.getenv('GROQ_MODEL', 'openai/gpt-oss-120b')
GROQ_TIMEOUT = float(os.getenv('GROQ_TIMEOUT', '30'))
GROQ_MAX_TOKENS = int(os.getenv('GROQ_MAX_TOKENS', '1024'))
GROQ_MAX_CONCURRENT = int(
    os.getenv('GROQ_MAX_CONCURRENT', '2')
)  # одновременных запросов к Groq (семафор воркера)
GROQ_QUEUE_TIMEOUT = float(
    os.getenv('GROQ_QUEUE_TIMEOUT', '20')
)  # сек ожидания слота до GroqRateLimited

# ─── SimpleJWT ────────────────────────────────────────────────────────────────
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=15),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=30),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
}

JWT_COOKIE = {
    'httponly': True,
    'secure': not DEBUG,
    'samesite': 'Lax',
    'path': '/',
}

# ─── Email ────────────────────────────────────────────────────────────────────
EMAIL_BACKEND = (
    'config.email_backends.SafeConsoleEmailBackend'
    if DEBUG
    else os.getenv('EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend')
)
EMAIL_HOST = os.getenv('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'True') == 'True'
EMAIL_TIMEOUT = int(os.getenv('EMAIL_TIMEOUT', '15'))
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'noreply@clarix.app')

PASSWORD_RESET_TIMEOUT = 3600  # 1 час

FRONTEND_URL = os.getenv('FRONTEND_URL', 'http://localhost:8000')

if not DEBUG and ('localhost' in FRONTEND_URL or '127.0.0.1' in FRONTEND_URL):
    import warnings

    warnings.warn(
        'FRONTEND_URL points to localhost — password reset / email change links '
        'will be unreachable from outside. Set the public HTTPS domain in .env.',
        RuntimeWarning,
        stacklevel=2,
    )

# ─── Cache (Redis) ────────────────────────────────────────────────────────────
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': os.getenv(
            'REDIS_CACHE_URL', os.getenv('REDIS_URL', 'redis://localhost:6379/0')
        ),
    }
}

# ─── Rate Limiting ────────────────────────────────────────────────────────────
RATELIMIT_USE_CACHE = 'default'
RATELIMIT_FAIL_OPEN = False

# Единый источник лимитов — config.yaml → settings.RATE_LIMITS.
_RATE_LIMIT_DEFAULTS = {
    'register': {'rate': '5/h', 'retry_after': 3600},
    'auth_refresh': {'rate': '30/m', 'retry_after': 60},
    'usage': {'rate': '30/m', 'retry_after': 60},
    'password_reset_validate': {'rate': '10/m', 'retry_after': 60},
    'public_note': {'rate': '30/m', 'retry_after': 60},
    'admin_login': {'rate': '10/15m', 'retry_after': 900},
    'login': {'rate': '10/15m', 'retry_after': 900},
    'login_email': {'rate': '10/15m', 'retry_after': 900},
    'password_reset': {'rate': '3/h', 'retry_after': 3600},
    'password_reset_email': {'rate': '3/h', 'retry_after': 3600},
    'password_reset_confirm': {'rate': '5/h', 'retry_after': 3600},
    'change_password': {'rate': '5/h', 'retry_after': 3600},
    'email_confirm': {'rate': '10/h', 'retry_after': 3600},
    'note_create': {'rate': '60/h', 'retry_after': 3600},
    'note_search': {'rate': '30/m', 'retry_after': 60},
    'default': {'rate': None, 'retry_after': 60},
}
RATE_LIMITS = {}
for _group, _defaults in _RATE_LIMIT_DEFAULTS.items():
    _from_yaml = (CONFIG.get('rate_limits') or {}).get(_group) or {}
    RATE_LIMITS[_group] = {
        'rate': _from_yaml.get('rate', _defaults['rate']),
        'message': _from_yaml.get('message', _('Слишком много запросов. Попробуйте позже.')),
        'retry_after': int(_from_yaml.get('retry_after', _defaults['retry_after'])),
    }

RATELIMIT_REGISTER_RATE = RATE_LIMITS['register']['rate']
RATELIMIT_LOGIN_RATE = RATE_LIMITS['login']['rate']
RATELIMIT_PASSWORD_RESET_RATE = RATE_LIMITS['password_reset']['rate']
RATELIMIT_PASSWORD_RESET_CONFIRM_RATE = RATE_LIMITS['password_reset_confirm']['rate']
RATELIMIT_CHANGE_PASSWORD_RATE = RATE_LIMITS['change_password']['rate']
RATELIMIT_NOTE_CREATE_RATE = RATE_LIMITS['note_create']['rate']
RATELIMIT_NOTE_SEARCH_RATE = RATE_LIMITS['note_search']['rate']

# Векторный (семантический) поиск
_vs = CONFIG.get('vector_search') or {}
VECTOR_SEARCH = {
    'top_k': int(_vs.get('top_k', 10)),
    'max_cosine_distance': float(_vs.get('max_cosine_distance', 0.85)),
    'ef_search': int(_vs.get('ef_search', 100)),
    'embed_timeout': int(_vs.get('embed_timeout', 10)),
    'candidates': int(_vs.get('candidates', 50)),
    'rrf_k': int(_vs.get('rrf_k', 60)),
    'worker_ping_timeout': float(_vs.get('worker_ping_timeout', 1.5)),
}

# Полнотекстовый поиск: языковая конфигурация tsvector.
# 'russian' даёт стемминг русских словоформ; латиница индексируется без стемминга.
FTS_CONFIG = (CONFIG.get('fts') or {}).get('config', 'russian')

# Security headers (production)
if not DEBUG:
    SECURE_HSTS_SECONDS = int(os.getenv('SECURE_HSTS_SECONDS', '31536000'))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = os.getenv('SECURE_SSL_REDIRECT', 'False') == 'True'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'
CSRF_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_PATH = '/'

# Число доверенных обратных прокси перед Django — по нему rate limiting
# восстанавливает реальный IP клиента из X-Forwarded-For.
# 0 = прямой доступ (X-Forwarded-For не доверяем); за nginx/traefik ставить 1.
NUM_PROXIES = int(os.getenv('NUM_PROXIES', '0'))

# Максимум активных refresh-сессий на пользователя (старые вытесняются при логине)
MAX_SESSIONS_PER_USER = int(os.getenv('MAX_SESSIONS_PER_USER', '10'))

# ─── Logging ──────────────────────────────────────────────────────────────────
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'WARNING',
    },
    'loggers': {
        'django': {
            'handlers': ['console'],
            'level': os.getenv('DJANGO_LOG_LEVEL', 'INFO'),
            'propagate': False,
        },
        'apps': {
            'handlers': ['console'],
            'level': 'DEBUG' if DEBUG else 'INFO',
            'propagate': False,
        },
    },
}
