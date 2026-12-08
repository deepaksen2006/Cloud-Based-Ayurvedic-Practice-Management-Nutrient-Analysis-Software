"""Fail-closed production profile. Import with DJANGO_SETTINGS_MODULE explicitly.

Nothing here deploys, migrates, sets up a proxy, or verifies a public domain.
"""
from .settings import *
from django.core.exceptions import ImproperlyConfigured
import ipaddress
import django
import sys
from importlib.metadata import version


def required(name,minimum=1):
    value=os.getenv(name,'').strip()
    if len(value)<minimum:raise ImproperlyConfigured(f'{name} must be explicitly configured for release.')
    return value


if DEBUG:raise ImproperlyConfigured('Release requires DJANGO_DEBUG=False.')
if not ((3,13,18)<=sys.version_info[:3]<(3,14,0)):
    raise ImproperlyConfigured('Release requires the qualified CPython 3.13 patch line, at least 3.13.18.')
if not ((5,2,19)<=django.VERSION[:3]<(5,3,0)):
    raise ImproperlyConfigured('Release requires the qualified Django 5.2 LTS patch line, at least 5.2.19.')
for package,minimum in [('djangorestframework',(3,18,3)),('djangorestframework-simplejwt',(5,5,1)),('PyJWT',(2,15,1))]:
    try:current=tuple(int(part) for part in version(package).split('.')[:3])
    except ValueError:raise ImproperlyConfigured(f'Use a qualified stable {package} release.')
    if current<minimum:raise ImproperlyConfigured(f'{package} is older than the qualified release baseline.')
SECRET_KEY=required('DJANGO_SECRET_KEY',50)
if SECRET_KEY=='dev-only-change-this':raise ImproperlyConfigured('Development secret is not allowed.')
JWT_SIGNING_KEY=required('JWT_SIGNING_KEY',50)
if JWT_SIGNING_KEY==SECRET_KEY:raise ImproperlyConfigured('Use a separate JWT signing key.')
AUTH_RATE_LIMIT_KEY=required('AUTH_RATE_LIMIT_KEY',32)
if AUTH_RATE_LIMIT_KEY in (SECRET_KEY,JWT_SIGNING_KEY):raise ImproperlyConfigured('Use a separate rate-limit identity key.')
ALLOWED_HOSTS=[value.strip() for value in required('DJANGO_ALLOWED_HOSTS').split(',') if value.strip()]
if not ALLOWED_HOSTS or any('*' in host or '/' in host for host in ALLOWED_HOSTS):raise ImproperlyConfigured('Release requires explicit allowed hosts.')
if DATABASES['default']['ENGINE']!='django.db.backends.postgresql':raise ImproperlyConfigured('Release rate limits require PostgreSQL.')
required('POSTGRES_DB');required('POSTGRES_USER');required('POSTGRES_HOST');required('POSTGRES_PASSWORD',16)
database_host=os.environ['POSTGRES_HOST'].strip()
database_sslmode=os.getenv('POSTGRES_SSLMODE','disable' if database_host in ('127.0.0.1','localhost','::1') else '')
if database_sslmode not in ('disable','verify-full') or (database_host not in ('127.0.0.1','localhost','::1') and database_sslmode!='verify-full'):
    raise ImproperlyConfigured('Remote PostgreSQL requires certificate and hostname validation with verify-full.')
DATABASES['default']['OPTIONS']={**DATABASES['default'].get('OPTIONS',{}),'sslmode':database_sslmode}
if database_sslmode=='verify-full':
    database_ca=Path(required('POSTGRES_SSLROOTCERT'))
    if not database_ca.is_absolute() or not database_ca.is_file():raise ImproperlyConfigured('Configure an absolute PostgreSQL CA certificate file.')
    DATABASES['default']['OPTIONS']['sslrootcert']=str(database_ca)
for name in ('MEDICAL_DOCUMENT_PRIVATE_ROOT','DOCTOR_CREDENTIAL_PRIVATE_ROOT'):
    path=Path(required(name))
    if not path.is_absolute() or path.resolve().is_relative_to(Path(MEDIA_ROOT).resolve()):
        raise ImproperlyConfigured(f'{name} must be an absolute private path outside public media.')
for network in AUTH_TRUSTED_PROXY_CIDRS:
    parsed=ipaddress.ip_network(network)
    if parsed.prefixlen==0:raise ImproperlyConfigured('Do not trust all proxy addresses.')

AGENTIC_DRAFT_PREVIEW_ENABLED=False
STATIC_ROOT=Path(required('DJANGO_STATIC_ROOT'))
if not STATIC_ROOT.is_absolute() or STATIC_ROOT.resolve().is_relative_to(Path(MEDIA_ROOT).resolve()):
    raise ImproperlyConfigured('DJANGO_STATIC_ROOT must be an absolute path outside public media.')
for private_root in (DOCTOR_CREDENTIAL_PRIVATE_ROOT,MEDICAL_DOCUMENT_PRIVATE_ROOT):
    private_path=Path(private_root).resolve();static_path=STATIC_ROOT.resolve()
    if private_path.is_relative_to(static_path) or static_path.is_relative_to(private_path):
        raise ImproperlyConfigured('Static and private storage must not overlap.')
STORAGES={'default':{'BACKEND':'django.core.files.storage.FileSystemStorage'},
    'staticfiles':{'BACKEND':'django.contrib.staticfiles.storage.ManifestStaticFilesStorage'}}
AUTH_REQUIRE_HTTPS=True
AUTH_RATE_LIMITS_ENABLED=True
SECURE_PROXY_SSL_HEADER=None  # Validated middleware updates the trusted request scheme.
USE_X_FORWARDED_HOST=False
SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
SESSION_COOKIE_HTTPONLY=True
SESSION_COOKIE_SAMESITE='Lax'
CSRF_COOKIE_SECURE=True
CSRF_COOKIE_HTTPONLY=True
SECURE_CONTENT_TYPE_NOSNIFF=True
X_FRAME_OPTIONS='DENY'
SIMPLE_JWT={**SIMPLE_JWT,'ALGORITHM':'HS256','SIGNING_KEY':JWT_SIGNING_KEY}
SECURE_HSTS_SECONDS=int(os.getenv('DJANGO_HSTS_SECONDS','0'))
if not 0<=SECURE_HSTS_SECONDS<=31536000:raise ImproperlyConfigured('Invalid HSTS lifetime.')
if SECURE_HSTS_SECONDS and os.getenv('DJANGO_HTTPS_VERIFIED','').lower()!='true':
    raise ImproperlyConfigured('Enable HSTS only after HTTPS verification.')
SECURE_HSTS_INCLUDE_SUBDOMAINS=False
SECURE_HSTS_PRELOAD=False
CSRF_TRUSTED_ORIGINS=[value.strip() for value in os.getenv('DJANGO_CSRF_TRUSTED_ORIGINS','').split(',') if value.strip()]
if any(not origin.startswith('https://') or '*' in origin for origin in CSRF_TRUSTED_ORIGINS):
    raise ImproperlyConfigured('CSRF trusted origins must use explicit HTTPS hosts.')
LOGGING={
    'version':1,'disable_existing_loggers':False,
    'filters':{'private_request':{'()':'apps.authentication.logging_filters.PrivateRequestLogFilter'}},
    'handlers':{'private_console':{'class':'logging.StreamHandler','filters':['private_request']}},
    'loggers':{name:{'handlers':['private_console'],'level':'WARNING','propagate':False}
               for name in ('django.request','django.server','django.security','waitress')},
}
AUTH_RELEASE_PROFILE_VALIDATED=True
