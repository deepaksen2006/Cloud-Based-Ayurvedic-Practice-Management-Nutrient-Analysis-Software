"""Opt-in, fail-closed settings for disposable booking integration clusters only."""
import os
from pathlib import Path

assert os.environ.get("VEDAMRIT_SKIP_ENV_FILE") == "1"
assert os.environ["POSTGRES_DB"].startswith("booking_e2e_")
assert os.environ["POSTGRES_HOST"] == "127.0.0.1"
assert os.environ["POSTGRES_PORT"] != "5432"
assert len(os.environ["BOOKING_ISOLATION_MARKER"]) == 32
assert Path(os.environ["BOOKING_ISOLATION_ROOT"], "isolation-marker").read_text() == os.environ["BOOKING_ISOLATION_MARKER"]

from vedaahar_backend.settings import *  # noqa: E402,F403

DEBUG = False
BOOKING_API_ENABLED = True
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "testserver"]
ROOT_URLCONF = "booking_isolation_urls"
MIDDLEWARE = ["booking_isolation_urls.IsolationMiddleware"] + MIDDLEWARE
DATABASES["default"]["TEST"] = {"NAME": "test_booking_" + os.environ["BOOKING_ISOLATION_MARKER"]}
# No mail delivery, external provider calls or live geocoding credentials.
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
MAPTILER_API_KEY = ""

