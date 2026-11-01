"""Opt-in isolated test settings: never load .env or connect to a live database."""
import os

assert os.environ.get("VEDAMRIT_SKIP_ENV_FILE") == "1"
from vedaahar_backend.settings import *  # noqa: E402,F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
SECRET_KEY = "isolated-voice-tests-only-no-live-secrets-" + "x" * 32
DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "voice-tests"}}
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
MAPTILER_API_KEY = ""
VOICE_GATEWAY_ENABLED = True
VOICE_SERVICE_TOKEN = "synthetic-internal-test-credential-" + "x" * 32
VOICE_CONTEXT_SIGNING_KEY = "synthetic-context-test-credential-" + "y" * 32
VOICE_SERVICE_URL = "http://127.0.0.1:8765"
VOICE_SERVICE_TIMEOUT = 25
