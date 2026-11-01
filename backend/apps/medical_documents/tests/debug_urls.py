"""Exercise the real DEBUG public-media mapping without exposing private roots."""
from django.conf import settings
from django.conf.urls.static import static
from vedaahar_backend.urls import urlpatterns as application_patterns

urlpatterns = list(application_patterns) + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
