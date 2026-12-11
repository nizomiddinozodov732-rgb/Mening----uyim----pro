"""
House Shop - Django Settings
Professional Real Estate & Construction Platform
"""
import os
from pathlib import Path
from datetime import timedelta
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env_file(path: Path) -> None:
    """Mahalliy `.env` faylini o'qiydi (mavjud muhit o'zgaruvchilarini
    ustidan yozmaydi). `python-dotenv`/`python-decouple`ga bog'liqlik
    qo'shmaslik uchun stdlib bilan amalga oshirilgan.
    """
    if not path.exists():
        return
    try:
        for raw in path.read_text(encoding='utf-8').splitlines():
            line = raw.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, _, value = line.partition('=')
            key = key.strip()
            if key.startswith('export '):
                key = key[len('export '):].strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        pass


_load_env_file(BASE_DIR / '.env')

IS_VERCEL = os.environ.get('VERCEL') == '1' or bool(os.environ.get('VERCEL_URL'))
DEBUG = os.environ.get(
    'DEBUG', 'False' if IS_VERCEL else 'True'
).lower() in ('true', '1', 'yes')

# ── SECRET_KEY ──────────────────────────────────────────────────
# Production'da (DEBUG=False) zaif yoki standart kalitdan foydalanish taqiqlanadi.
_INSECURE_DEFAULT_KEY = 'django-insecure-houseshop-dev-key-change-in-production-2024'
_secret_key = os.environ.get('SECRET_KEY', '').strip()
if not _secret_key:
    if DEBUG:
        _secret_key = _INSECURE_DEFAULT_KEY
    else:
        raise ImproperlyConfigured(
            "SECRET_KEY muhit o'zgaruvchisi DEBUG=False bo'lganda majburiy."
        )
if not DEBUG and _secret_key == _INSECURE_DEFAULT_KEY:
    raise ImproperlyConfigured(
        "Production'da standart (zaif) SECRET_KEY ishlatilishi mumkin emas."
    )
SECRET_KEY = _secret_key

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get(
        'ALLOWED_HOSTS', 'localhost,127.0.0.1,0.0.0.0'
    ).split(',')
    if host.strip()
]

# Hosting platforms provide their assigned domain through environment variables.
RAILWAY_PUBLIC_DOMAIN = os.environ.get('RAILWAY_PUBLIC_DOMAIN', '').strip()
VERCEL_HOSTS = [
    os.environ.get(name, '').strip().split('/')[0]
    for name in (
        'VERCEL_URL',
        'VERCEL_BRANCH_URL',
        'VERCEL_PROJECT_PRODUCTION_URL',
    )
    if os.environ.get(name, '').strip()
]
ALLOWED_HOSTS.extend(
    host for host in [RAILWAY_PUBLIC_DOMAIN, *VERCEL_HOSTS] if host
)

# HTTPS proxy orqasida (Railway) ishlaganda sxemani aniqlash uchun
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Next.js (bitta domenda) `X-Forwarded-Host` orqali asl hostni uzatadi.
# Bu media/rasm uchun to'g'ri (public) absolute URL yasash uchun kerak.
USE_X_FORWARDED_HOST = True

CSRF_TRUSTED_ORIGINS = [
    o for o in os.environ.get(
        'CSRF_TRUSTED_ORIGINS',
        'http://localhost:3000,http://127.0.0.1:3000,http://localhost:8000'
    ).split(',') if o
]
CSRF_TRUSTED_ORIGINS.extend(
    f'https://{host}'
    for host in [RAILWAY_PUBLIC_DOMAIN, *VERCEL_HOSTS]
    if host
)

# ── Xavfsizlik sarlavhalari ─────────────────────────────────────
# Cookie'lar faqat HTTPS orqali uzatiladi (production'da)
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'

# MIME sniffing va clickjacking himoyasi
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'same-origin'
X_FRAME_OPTIONS = 'DENY'

# HTTPS majburiy va HSTS (faqat production'da)
SECURE_SSL_REDIRECT = not DEBUG
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG
SECURE_HSTS_PRELOAD = not DEBUG
# Proksi orqasidagi sog'liqni tekshirish (health check) uchun istisno
SECURE_REDIRECT_EXEMPT = [r'^api/v1/health/']

# Application definition
INSTALLED_APPS = [
    'daphne',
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
    'corsheaders',
    'django_filters',
    'channels',
    # Local apps
    'apps.accounts',
    'apps.properties',
    'apps.materials',
    'apps.services',
    'apps.chat',
    'apps.ratings',
    'apps.payments',
    'apps.complaints',
    'apps.calculator',
    'apps.dashboard',
    'apps.ai',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    # Bloklangan IP'larni rad etish
    'apps.accounts.middleware.BlockedIPMiddleware',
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
ASGI_APPLICATION = 'config.asgi.application'

# Database - SQLite (dev) or PostgreSQL (prod)
DATABASE_URL = os.environ.get('DATABASE_URL', '')

if DATABASE_URL and DATABASE_URL.startswith('postgresql'):
    import re
    match = re.match(r'postgresql://([^:]+):([^@]+)@([^:]+):(\d+)/(.+)', DATABASE_URL)
    if match:
        DATABASES = {
            'default': {
                'ENGINE': 'django.db.backends.postgresql',
                'USER': match.group(1),
                'PASSWORD': match.group(2),
                'HOST': match.group(3),
                'PORT': match.group(4),
                'NAME': match.group(5),
            }
        }
    else:
        DATABASES = {
            'default': {
                'ENGINE': 'django.db.backends.sqlite3',
                'NAME': BASE_DIR / 'db.sqlite3',
            }
        }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# Channel Layers
CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels.layers.InMemoryChannelLayer',
    }
}

# Custom User Model
AUTH_USER_MODEL = 'accounts.User'

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
     'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ── Proksi (X-Forwarded-For) ishonch sozlamalari ────────────────
# V-2: XFF sarlavhasi faqat ishonchli proksilardan (masalan, Next.js/Nginx
# bir xostda) kelganda hisobga olinadi; aks holda e'tiborsiz qoldirilib,
# to'g'ridan-to'g'ri REMOTE_ADDR ishlatiladi. Aks holda XFF'ni soxtalashtirib
# IP asosidagi bloklash (brute-force) va throttling chetlab o'tiladi.
TRUSTED_PROXY_IPS = [
    ip.strip() for ip in os.environ.get('TRUSTED_PROXY_IPS', '127.0.0.1,::1').split(',')
    if ip.strip()
]
# Oldimizdagi ishonchli proksilar soni — XFF ro'yxatidan haqiqiy mijoz
# manzilini tanlash uchun (DRF NUM_PROXIES mantig'i bilan bir xil).
try:
    NUM_PROXIES = max(0, int(os.environ.get('NUM_PROXIES', '1')))
except (TypeError, ValueError):
    NUM_PROXIES = 1

# REST Framework
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        # S-AUTH-1: access/refresh tokenlar HttpOnly cookie orqali ham beriladi.
        # Cookie avval tekshiriladi, so'ng sarlavha (Authorization: Bearer) —
        # shu tariqa eski API mijozlar va testlar ham ishlashda davom etadi.
        'apps.accounts.authentication.CookieJWTAuthentication',
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    # Throttling ham XFF'ni faqat shu sondagi proksilar orqasida hisobga oladi.
    'NUM_PROXIES': NUM_PROXIES,
    # Default — autentifikatsiya talab qilinadi (defense-in-depth). Ochiq
    # (public) endpoint'larga `permission_classes = [AllowAny]` alohida
    # belgilanadi. Aks holda yangi qo'shilgan endpoint e'tibordan chetda qolib,
    # avtomatik himoyasiz bo'lib qolishi mumkin edi.
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_FILTER_BACKENDS': (
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ),
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 12,
    # ── So'rovlar chastotasini cheklash (brute-force/DoS himoyasi) ──
    'DEFAULT_THROTTLE_CLASSES': (
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
        'rest_framework.throttling.ScopedRateThrottle',
    ),
    'DEFAULT_THROTTLE_RATES': {
        'anon': '200/hour',
        'user': '5000/hour',
        'login': '10/min',
        'register': '10/hour',
        'password_change': '10/hour',
        'ai_chat': '60/hour',
        # E'lonni AI orqali soxtalik bo'yicha tahlil qilish (admin).
        'ai_analyze': '120/hour',
        # To'lov/limit paketi yaratish (subscribe, pay-listing, buy-plan).
        'payment_create': '20/hour',
        # SMS to'lov webhook'i (SMS-shlyuz orqali keladi) — replay/spam himoyasi.
        'sms_webhook': '120/min',
        # Payme merchant API — to'lov tizimi serverlari uchun.
        'payme': '300/min',
        # Access tokenni yangilash (cookie asosida).
        'token_refresh': '60/min',
    },
}

# JWT Settings
SIMPLE_JWT = {
    # S-JWT-1: access token qisqartirildi (o'g'irlangan tokendan foydalanish
    # oynasini kamaytirish uchun), refresh 7 kunga tushirildi.
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=30),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    # Yangilangan (rotate qilingan) refresh token eski nusxasini bekor qiladi
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': SECRET_KEY,
    'VERIFYING_KEY': None,
    'AUTH_HEADER_TYPES': ('Bearer',),
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
    'TOKEN_TYPE_CLAIM': 'token_type',
}

# ── JWT cookie sozlamalari (HttpOnly) ──────────────────────
# S-AUTH-1: localstorage o'rniga tokenlar HttpOnly cookie'da saqlanadi —
# XSS orqali o'g'irlanishning oldini oladi. SameSite=Lax cross-site POST
# so'rovlarida cookie yuborilishini bloklaydi (CSRF himoyasi). Turli
# domenlarda joylashganda `JWT_COOKIE_SAMESITE=None` + `JWT_COOKIE_SECURE=true`
# o'rnating.
JWT_ACCESS_COOKIE = os.environ.get('JWT_ACCESS_COOKIE', 'hs_access')
JWT_REFRESH_COOKIE = os.environ.get('JWT_REFRESH_COOKIE', 'hs_refresh')
JWT_COOKIE_SECURE = os.environ.get('JWT_COOKIE_SECURE', 'false').lower() == 'true'
JWT_COOKIE_SAMESITE = os.environ.get('JWT_COOKIE_SAMESITE', 'Lax')
JWT_ACCESS_COOKIE_MAX_AGE = int(os.environ.get('JWT_ACCESS_COOKIE_MAX_AGE', str(60 * 30)))
JWT_REFRESH_COOKIE_MAX_AGE = int(
    os.environ.get('JWT_REFRESH_COOKIE_MAX_AGE', str(60 * 60 * 24 * 7))
)

# ── Kesh (caching) ─────────────────────────────────────────
# Bosh sahifa statistikasi kabi kam o'zgaradigan ma'lumotlar uchun.
# S-CACHE-1: production'da ko'p ishchi jarayon (worker) bo'lganda `LocMemCache`
# har bir jarayonda alohida yashaydi — brute-force hisoblagichi va IP-bloklash
# ishonchsiz bo'lib qoladi. Shu sababli `DEBUG=False` bo'lganda `REDIS_URL`
# majburiy qilinadi.
_redis_url = os.environ.get('REDIS_URL')
if _redis_url:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': _redis_url,
        }
    }
elif not DEBUG:
    raise ImproperlyConfigured(
        "REDIS_URL muhit o'zgaruvchisi DEBUG=False bo'lganda majburiy "
        "(brute-force hisoblagichi va IP-bloklash ishonchli ishlashi uchun)."
    )
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'houseshop-cache',
            'TIMEOUT': 300,
            'OPTIONS': {'MAX_ENTRIES': 2000},
        }
    }

# CORS
CORS_ALLOWED_ORIGINS = os.environ.get(
    'CORS_ALLOWED_ORIGINS',
    'http://localhost:3000,http://127.0.0.1:3000'
).split(',')
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS']
CORS_ALLOW_HEADERS = [
    'accept', 'accept-encoding', 'authorization', 'content-type',
    'dnt', 'origin', 'user-agent', 'x-csrftoken', 'x-requested-with',
]

# ── AI yordamchi (OpenAI-mos Chat Completions API) ──────────────
# Kalit `.env` yoki hosting muhit o'zgaruvchilari orqali beriladi.
# `AI_API_KEY` bo'sh bo'lsa AI o'chirilgan hisoblanadi va frontend o'zining
# tayyor (fallback) javoblariga qaytadi.
AI_API_KEY = os.environ.get('AI_API_KEY', '').strip()
# Provider bazaviy manzili (misol: DeepSeek https://api.deepseek.com/v1).
AI_API_BASE = os.environ.get(
    'AI_API_BASE', 'https://api.openai.com/v1'
).strip().rstrip('/')
AI_MODEL = os.environ.get('AI_MODEL', 'gpt-4o-mini').strip()
try:
    AI_TIMEOUT = float(os.environ.get('AI_TIMEOUT', '30'))
except (TypeError, ValueError):
    AI_TIMEOUT = 30.0
try:
    AI_MAX_TOKENS = int(os.environ.get('AI_MAX_TOKENS', '800'))
except (TypeError, ValueError):
    AI_MAX_TOKENS = 800
try:
    AI_TEMPERATURE = float(os.environ.get('AI_TEMPERATURE', '0.6'))
except (TypeError, ValueError):
    AI_TEMPERATURE = 0.6
# Suhbat tarixidan AI'ga yuboriladigan maksimal xabarlar soni (token nazorati).
AI_MAX_HISTORY = 12
# AI javoblarini keshlash muddati (sekund). Bir xil savol qayta so'ralsa —
# AI'ga murojaat qilinmaydi (tezlikni oshiradi, kreditni tejaydi).
# 0 yoki manfiy bo'lsa kesh o'chiriladi.
try:
    AI_CACHE_TTL = int(os.environ.get('AI_CACHE_TTL', '3600'))
except (TypeError, ValueError):
    AI_CACHE_TTL = 3600
# Kalit mavjudligiga qarab AI yoqilgan/o'chirilganini aniqlaymiz.
AI_ENABLED = bool(AI_API_KEY)

# ── AI bilim bazasi (knowledge base) va vektor (embedding) qidiruv ──
# Bilim bazasi yoqilgan/o'chirilgan. O'chirilganda AI javobi oddiy
# system prompt bilan qaytariladi (mavjud xatti-harakat saqlanadi).
AI_KB_ENABLED = os.environ.get('AI_KB_ENABLED', 'True').lower() in ('true', '1', 'yes')
# Javobga qo'shiladigan eng mos bilim bo'laklari soni.
try:
    AI_KB_TOP_K = int(os.environ.get('AI_KB_TOP_K', '4'))
except (TypeError, ValueError):
    AI_KB_TOP_K = 4
# Bilim bazasi indeksi (vektorlar) keshining muddati (sekund).
try:
    AI_KB_INDEX_TTL = int(os.environ.get('AI_KB_INDEX_TTL', '300'))
except (TypeError, ValueError):
    AI_KB_INDEX_TTL = 300
# Embedding modeli (OpenAI-mos `/embeddings`). Bo'sh bo'lsa — tashqi
# kalit/limit talab qilmaydigan mahalliy (offline) hashing-embedding
# ishlatiladi va AI_EMBEDDING_BASE e'tiborga olinmaydi.
AI_EMBEDDING_MODEL = os.environ.get('AI_EMBEDDING_MODEL', '').strip()
# Embedding endpoint bazaviy manzili. Bo'sh bo'lsa AI_API_BASE ishlatiladi.
AI_EMBEDDING_BASE = os.environ.get('AI_EMBEDDING_BASE', '').strip().rstrip('/')
# Mahalliy embedding vektor o'lchami (dimension).
try:
    AI_EMBEDDING_DIM = int(os.environ.get('AI_EMBEDDING_DIM', '512'))
except (TypeError, ValueError):
    AI_EMBEDDING_DIM = 512

# Internationalization
LANGUAGE_CODE = 'uz'
TIME_ZONE = 'Asia/Tashkent'
USE_I18N = True
USE_TZ = True

# Static files
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Whitenoise — production'da statik fayllarni siqib xizmat qiladi
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
    },
}

# Media files
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# File upload settings
# V-9: yuklanadigan fayl hajmi cheklanadi (DoS/xotira va disk suiiste'molini
# kamaytirish uchun). Tur va hajm allowlist'i serializer darajasida ham
# tekshiriladi.
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024  # 10MB
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024  # 10MB
