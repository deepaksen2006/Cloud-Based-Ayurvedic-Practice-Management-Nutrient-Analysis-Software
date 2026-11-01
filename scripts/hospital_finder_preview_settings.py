"""Public discovery preview: database access is deliberately impossible."""
from vedaahar_backend.settings import *
DATABASES = {'default':{'ENGINE':'django.db.backends.dummy'}}
ROOT_URLCONF = 'hospital_finder_preview_urls'
MIDDLEWARE = ['django.middleware.security.SecurityMiddleware','django.middleware.common.CommonMiddleware']
ALLOWED_HOSTS = ['127.0.0.1','localhost','testserver']
BOOKING_API_ENABLED = False

