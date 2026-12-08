from django.apps import AppConfig


class AuthenticationConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.authentication"

    def ready(self):
        from . import signals
        from django.conf import settings
        from django.core.exceptions import ImproperlyConfigured
        if not settings.DEBUG and not (getattr(settings,'AUTH_RELEASE_PROFILE_VALIDATED',False) and settings.AUTH_REQUIRE_HTTPS and settings.SECURE_SSL_REDIRECT and settings.AUTH_RATE_LIMITS_ENABLED):
            raise ImproperlyConfigured('Non-debug servers require the validated release_settings profile.')
