from django.urls import path
from django.http import JsonResponse
from django.conf import settings
from apps.community_care.discovery_views import HospitalDiscoveryView
from apps.community_care.hospital_photo_views import hospital_photo

def health(request):
    assert settings.DATABASES['default']['ENGINE']=='django.db.backends.dummy'
    return JsonResponse({'service':'public-hospital-discovery-preview','database_access':'disabled'})

urlpatterns = [path('api/care/discovery/hospitals/',HospitalDiscoveryView.as_view()),
               path('api/care/discovery/hospital-images/<str:osm_type>/<int:osm_id>/<str:digest>/',hospital_photo),path('health/',health)]

