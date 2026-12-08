import os
from pathlib import Path
from vedaahar_backend.settings import *
ROOT=Path(os.environ['PHASE7_ROOT']).resolve()
assert ROOT.parent==BASE_DIR.parent/'build' and ROOT.name.startswith('phase7-')
assert os.environ.get('VEDAMRIT_SKIP_ENV_FILE')=='1'
assert DATABASES['default']['HOST']=='127.0.0.1' and DATABASES['default']['PORT']!='5432'
assert DATABASES['default']['NAME'].startswith('phase7_')
DATABASES['default']['TEST']={'NAME':'test_booking_'+DATABASES['default']['NAME']}
DEBUG=True
ALLOWED_HOSTS=['127.0.0.1','localhost','testserver']
AGENTIC_DRAFT_PREVIEW_ENABLED=True
MEDIA_ROOT=ROOT/'test-media'
DOCTOR_CREDENTIAL_PRIVATE_ROOT=str(ROOT/'doctor-credentials')
MEDICAL_DOCUMENT_PRIVATE_ROOT=str(ROOT/'medical-documents')
MEDICAL_DOCUMENTS_ENABLED=True
VEDOCR_ENABLED=False
if os.environ.get('MEDDOC_WORKER_TEST_DATABASE')=='1':
    import json
    proof=json.loads((ROOT/'postgres-owned.json').read_text())
    pid_lines=(ROOT/'postgres-data/postmaster.pid').read_text().splitlines()
    worker_root=Path(os.environ['MEDDOC_WORKER_PRIVATE_ROOT']).resolve()
    assert str(proof['port'])==DATABASES['default']['PORT']==pid_lines[3]
    assert Path(pid_lines[1]).resolve()==ROOT/'postgres-data' and ROOT in worker_root.parents
    assert DATABASES['default']['NAME']==proof['database'] and proof['database'].startswith('phase7_')
    DATABASES['default']['NAME']=DATABASES['default']['TEST']['NAME']
    MEDICAL_DOCUMENT_PRIVATE_ROOT=str(worker_root)
    VEDOCR_ENABLED=True
VOICE_GATEWAY_ENABLED=True
VOICE_SERVICE_URL=os.environ['PHASE1_VOICE_URL']
VOICE_SERVICE_TOKEN=os.environ['PHASE1_VOICE_TOKEN']
VOICE_CONTEXT_SIGNING_KEY=os.environ['PHASE1_CONTEXT_KEY']
MAPTILER_API_KEY=''
HOSPITAL_DISCOVERY_OVERPASS_URL=''
HOSPITAL_DISCOVERY_OVERPASS_URLS=('https://first.example.invalid/api/interpreter','https://second.example.invalid/api/interpreter')
BOOKING_API_ENABLED=False
PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher']
EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'
# Functional suites must not exhaust their shared synthetic identity quotas.
# Rate/security tests explicitly opt into the real PostgreSQL implementation.
AUTH_RATE_LIMITS_ENABLED=False
TEST_RUNNER='scripts.release.test_runner.JSONRunner'
