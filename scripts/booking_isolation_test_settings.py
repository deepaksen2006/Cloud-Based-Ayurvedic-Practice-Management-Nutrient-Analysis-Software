"""Django's separate test DB in the newly initialized integration cluster."""
from booking_isolation_settings import *

# Unit tests use Django's test client rather than the guarded device HTTP server.
# Django creates test_booking_<nonce> on the already-proven disposable cluster.
ROOT_URLCONF = "vedaahar_backend.urls"
MIDDLEWARE = MIDDLEWARE[1:]
