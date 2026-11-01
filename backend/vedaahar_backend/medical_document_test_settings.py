"""Fail-closed settings accepted only from the fresh-cluster test harness."""
import json
import os
from pathlib import Path

if os.environ.get('VEDAMRIT_SKIP_ENV_FILE') != '1':
    raise RuntimeError('Isolated tests must never load the live environment file.')
folder = Path(os.environ['MEDDOC_ISOLATED_ROOT']).resolve()
workspace = Path(__file__).resolve().parents[2]
if folder.parent != workspace / 'build' or not folder.name.startswith('medical-documents-pg-'):
    raise RuntimeError('Invalid isolated test namespace.')
marker = json.loads((folder / 'isolated.json').read_text(encoding='utf8'))
pid_lines = (folder / 'data' / 'postmaster.pid').read_text(encoding='utf8').splitlines()
if (marker['port'] == 5432 or str(marker['port']) != os.environ.get('POSTGRES_PORT') or
        pid_lines[3] != str(marker['port']) or Path(pid_lines[1]).resolve() != folder / 'data' or
        os.environ.get('POSTGRES_HOST') != '127.0.0.1' or os.environ.get('POSTGRES_DB') != 'postgres' or
        os.environ.get('POSTGRES_USER') != marker['role'] or
        not marker['database'].startswith('test_medical_documents_')):
    raise RuntimeError('Refusing an unverified PostgreSQL cluster.')

from .settings import *  # noqa: E402,F403

DATABASES['default']['TEST'] = {'NAME': marker['database']}
DEBUG = False
ALLOWED_HOSTS = ['testserver', 'localhost', '127.0.0.1']
PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
MEDIA_ROOT = folder / 'public-test-media'
MEDICAL_DOCUMENTS_ENABLED = True
MEDICAL_DOCUMENT_PRIVATE_ROOT = str(folder / 'private-test-documents')
VEDOCR_ENABLED = False
# Only the synthetic end-to-end test launches an independent worker against
# the already-created disposable test DB. The same cluster checks still apply.
if os.environ.get('MEDDOC_WORKER_TEST_DATABASE') == '1':
    worker_root = Path(os.environ['MEDDOC_WORKER_PRIVATE_ROOT']).resolve()
    if folder not in worker_root.parents:
        raise RuntimeError('Worker test storage must remain inside the owned cluster namespace.')
    DATABASES['default']['NAME'] = marker['database']
    MEDICAL_DOCUMENT_PRIVATE_ROOT = str(worker_root)
    VEDOCR_ENABLED = True
# Permanent purge stays disabled here too; individual synthetic tests opt in.
MEDICAL_DOCUMENT_PURGE_ENABLED = False
MEDICAL_DOCUMENT_RETENTION_SECONDS = None
VOICE_GATEWAY_ENABLED = False
HOSPITAL_LOCAL_PHOTOS_ENABLED = False
MAPTILER_API_KEY = ''
HOSPITAL_DISCOVERY_OVERPASS_URLS = ()
