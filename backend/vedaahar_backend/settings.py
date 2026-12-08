import os
from pathlib import Path
from datetime import timedelta
from dotenv import load_dotenv

# Isolated integration runners supply every setting and must never read live secrets.
if os.getenv("VEDAMRIT_SKIP_ENV_FILE") != "1":
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "dev-only-change-this")
DEBUG = os.getenv("DJANGO_DEBUG", "True") == "True"
AGENTIC_DRAFT_PREVIEW_ENABLED = DEBUG and os.getenv("AGENTIC_DRAFT_PREVIEW_ENABLED", "True") == "True"
ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1],10.0.2.2").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "apps.authentication",
    "apps.doctors",
    "apps.consultations",
    "apps.dietplans",
    "apps.agentic_reports",
    "apps.community_care",
    "apps.voice_gateway",
    "apps.medical_documents",
]

MIDDLEWARE = [
    "apps.authentication.transport.TrustedTransportMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.authentication.transport.AdminAuthenticationThrottleMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "vedaahar_backend.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": [
            "django.template.context_processors.debug",
            "django.template.context_processors.request",
            "django.contrib.auth.context_processors.auth",
            "django.contrib.messages.context_processors.messages",
        ]},
    }
]

WSGI_APPLICATION = "vedaahar_backend.wsgi.application"

if os.getenv("DJANGO_DATABASE_ENGINE") == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.getenv("SQLITE_DB_PATH", BASE_DIR / "db.sqlite3"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("POSTGRES_DB", "vedaahar"),
            "USER": os.getenv("POSTGRES_USER", "vedaahar"),
            "PASSWORD": os.getenv("POSTGRES_PASSWORD", "vedaahar"),
            "HOST": os.getenv("POSTGRES_HOST", "localhost"),
            "PORT": os.getenv("POSTGRES_PORT", "5432"),
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
VOICE_HINDI_TRANSLATION_PREVIEW = os.getenv("VOICE_HINDI_TRANSLATION_PREVIEW", "false").lower() == "true"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = False
USE_TZ = True

# Deploy migrations before opting in. This does not enable any hospital's booking.
BOOKING_API_ENABLED = os.getenv("BOOKING_API_ENABLED", "false").lower() == "true"

STATIC_URL = "static/"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
HOSPITAL_PHOTO_ROOT = BASE_DIR / "hospital_images"
HOSPITAL_LOCAL_PHOTOS_ENABLED = os.getenv("HOSPITAL_LOCAL_PHOTOS_ENABLED", "false").lower() == "true"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "apps.authentication.authentication.SessionJWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=5),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=14),
    "AUTH_HEADER_TYPES": ("Bearer",),
    "ALGORITHM": "HS256",
    "SIGNING_KEY": os.getenv("JWT_SIGNING_KEY") or SECRET_KEY,
}

AUTH_RATE_LIMITS_ENABLED = True
AUTH_RATE_LIMIT_KEY = os.getenv("AUTH_RATE_LIMIT_KEY") or SECRET_KEY
AUTH_TRUSTED_PROXY_CIDRS = tuple(value.strip() for value in os.getenv("AUTH_TRUSTED_PROXY_CIDRS", "").split(",") if value.strip())
AUTH_REQUIRE_HTTPS = False  # The explicit release profile requires HTTPS.
SECURE_PROXY_SSL_HEADER = None
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

# Backend only; never include this value in serializers, URLs in reports or logs.
MAPTILER_API_KEY = os.getenv("MAPTILER_API_KEY", "").strip()
MAPTILER_GEOCODING_TIMEOUT = float(os.getenv("MAPTILER_GEOCODING_TIMEOUT", "10"))
MAPTILER_GEOCODING_RETRIES = int(os.getenv("MAPTILER_GEOCODING_RETRIES", "2"))
MAPTILER_GEOCODING_REQUEST_BUDGET = int(os.getenv("MAPTILER_GEOCODING_REQUEST_BUDGET", "24"))
MAPTILER_GEOCODING_MIN_INTERVAL = float(os.getenv("MAPTILER_GEOCODING_MIN_INTERVAL", "1.1"))
MAPTILER_GEOCODING_DISTANCE_WARNING_KM = float(os.getenv("MAPTILER_GEOCODING_DISTANCE_WARNING_KM", "30"))

# External public discovery never publishes or inserts directory records.
HOSPITAL_DISCOVERY_OVERPASS_URL = os.getenv("HOSPITAL_DISCOVERY_OVERPASS_URL", "")
HOSPITAL_DISCOVERY_OVERPASS_URLS = tuple(filter(None, (value.strip() for value in os.getenv(
    "HOSPITAL_DISCOVERY_OVERPASS_URLS",
    "https://overpass.private.coffee/api/interpreter,https://maps.mail.ru/osm/tools/overpass/api/interpreter",
).split(","))))
HOSPITAL_DISCOVERY_USER_AGENT = os.getenv("HOSPITAL_DISCOVERY_USER_AGENT", "VedAmrit-HospitalDiscovery/1.0 (bounded development evaluation; OpenStreetMap data)")
HOSPITAL_DISCOVERY_RADIUS_KM = float(os.getenv("HOSPITAL_DISCOVERY_RADIUS_KM", "20"))
HOSPITAL_DISCOVERY_DAILY_BUDGET = int(os.getenv("HOSPITAL_DISCOVERY_DAILY_BUDGET", "40"))
HOSPITAL_DISCOVERY_CACHE_DIR = Path(os.getenv("HOSPITAL_DISCOVERY_CACHE_DIR", BASE_DIR / ".cache/hospital-discovery"))

# Private same-host synchronous voice gateway. Never expose credentials to Android.
VOICE_GATEWAY_ENABLED = os.getenv("VOICE_GATEWAY_ENABLED", "false").lower() == "true"
VOICE_SERVICE_URL = os.getenv("VOICE_SERVICE_URL", "http://127.0.0.1:8765")
VOICE_SERVICE_TOKEN = os.getenv("VOICE_SERVICE_TOKEN", "")
VOICE_CONTEXT_SIGNING_KEY = os.getenv("VOICE_CONTEXT_SIGNING_KEY", "")
VOICE_SERVICE_TIMEOUT = float(os.getenv("VOICE_SERVICE_TIMEOUT", "25"))
VOICE_CONTEXT_MAX_AGE = int(os.getenv("VOICE_CONTEXT_MAX_AGE", "900"))
VOICE_GATEWAY_RATE = "60/min"
VOICE_GATEWAY_AUDIO_RATE = "12/min"

# Phase 3 is storage/API only. No OCR client or processing worker is enabled here.
MEDICAL_DOCUMENTS_ENABLED = os.getenv("MEDICAL_DOCUMENTS_ENABLED", "false").lower() == "true"
MEDICAL_DOCUMENT_PRIVATE_ROOT = os.getenv("MEDICAL_DOCUMENT_PRIVATE_ROOT", "")
DOCTOR_CREDENTIAL_PRIVATE_ROOT = os.getenv("DOCTOR_CREDENTIAL_PRIVATE_ROOT", "")
# Owner approved leaving permanent purge gated pending retention/storage approval.
MEDICAL_DOCUMENT_PURGE_ENABLED = False
MEDICAL_DOCUMENT_RETENTION_SECONDS = None

# Phase 4: opt-in worker only; uploads never call OCR in the request process.
VEDOCR_ENABLED = os.getenv('VEDOCR_ENABLED', 'false').lower() == 'true'
VEDOCR_SERVICE_URL = os.getenv('VEDOCR_SERVICE_URL', 'http://127.0.0.1:8001')
VEDOCR_SERVICE_TOKEN = os.getenv('VEDOCR_SERVICE_TOKEN', '')
VEDOCR_CONNECT_TIMEOUT = float(os.getenv('VEDOCR_CONNECT_TIMEOUT', '3'))
VEDOCR_READ_TIMEOUT = float(os.getenv('VEDOCR_READ_TIMEOUT', '200'))
VEDOCR_TOTAL_TIMEOUT = float(os.getenv('VEDOCR_TOTAL_TIMEOUT', '230'))
VEDOCR_MAX_RESPONSE_BYTES = int(os.getenv('VEDOCR_MAX_RESPONSE_BYTES', '4194304'))
MEDICAL_DOCUMENT_LEASE_SECONDS = int(os.getenv('MEDICAL_DOCUMENT_LEASE_SECONDS', '300'))
MEDICAL_DOCUMENT_AUTO_ATTEMPTS = int(os.getenv('MEDICAL_DOCUMENT_AUTO_ATTEMPTS', '3'))
MEDICAL_DOCUMENT_MAX_ATTEMPTS = int(os.getenv('MEDICAL_DOCUMENT_MAX_ATTEMPTS', '5'))
MEDICAL_DOCUMENT_RETRY_BASE_SECONDS = int(os.getenv('MEDICAL_DOCUMENT_RETRY_BASE_SECONDS', '5'))
