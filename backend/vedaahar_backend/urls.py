from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from apps.agentic_reports.views import PatientProfileView
from .health import live,ready

urlpatterns = [
    path("health/live/",live,name="health-live"),
    path("health/ready/",ready,name="health-ready"),
    path("admin/", admin.site.urls),
    path("", include("apps.doctors.urls")),
    path("", include("apps.consultations.urls")),
    path("", include("apps.dietplans.urls")),
    path("api/auth/", include("apps.authentication.urls")),
    path("api/profile/", PatientProfileView.as_view(), name="patient-profile"),
    path("api/agentic/", include("apps.agentic_reports.urls")),
    path("api/care/", include("apps.community_care.urls")),
    path("api/booking/", include("apps.consultations.booking_urls")),
    path("api/voice/", include("apps.voice_gateway.urls")),
    path("api/medical-documents/", include("apps.medical_documents.urls")),
]

if settings.DEBUG:
    # Old certificate paths must not remain anonymously available through Django's
    # development media server. Production web servers must deny this prefix too.
    from django.http import HttpResponseNotFound
    urlpatterns += [path(settings.MEDIA_URL.lstrip('/') + 'doctor_certificates/<path:filename>',
                         lambda request, filename: HttpResponseNotFound())]
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
