"""Disposable PostgreSQL + real HTTP server. Never connects to the live cluster.

Run with the isolated readiness venv. Creates its own cluster; writes only ignored
build artifacts. Create build/booking-readiness-current/stop to finish. Secrets
remain in process memory or the temporary device bootstrap file, never reports.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from types import SimpleNamespace
from uuid import uuid4

if not __debug__:
    raise RuntimeError('The isolated harness requires Python assertions enabled')
sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / 'build' / ('booking-readiness-' + secrets.token_hex(6))
RUN.mkdir(parents=True, exist_ok=False)
POINTER = ROOT / 'build/booking-readiness-current'
POINTER.mkdir(exist_ok=True)
(POINTER / 'stop').unlink(missing_ok=True)
(POINTER / 'path.txt').write_text(str(RUN))
PG = Path(os.environ.get('BOOKING_TEST_PG_BIN', r'C:\Program Files\PostgreSQL\18\bin'))
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
MARKER = secrets.token_hex(16)
(RUN / 'isolation-marker').write_text(MARKER)
PASSWORD = secrets.token_urlsafe(40)
BOOT = RUN / 'init-password'
BOOT.write_text(PASSWORD + '\n')


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    assert port not in (5432, 8000)
    return port


PORT, HTTP_PORT = free_port(), free_port()
DB = 'booking_e2e_' + MARKER
REPORT = {'started_at_utc': datetime.now(timezone.utc).isoformat(), 'isolated_cluster': True,
          'database': DB, 'pg_port': PORT, 'http_port': HTTP_PORT, 'marker': MARKER,
          'uses_live_credentials': False, 'checks': {}, 'stage': 'starting'}


def save(stage):
    REPORT['stage'] = stage
    temporary = RUN / 'report.json.tmp'
    temporary.write_text(json.dumps(REPORT, indent=2) + '\n')
    temporary.replace(RUN / 'report.json')
    print(stage, flush=True)


def command(args, name, cwd=ROOT, extra_env=None):
    with (RUN / name).open('ab') as log:
        return subprocess.run([str(x) for x in args], cwd=cwd, env=dict(os.environ, **(extra_env or {})),
                              stdout=log, stderr=subprocess.STDOUT, creationflags=FLAGS).returncode


started = False
server = None
save('starting')
try:
    assert command([PG/'initdb.exe', '-D', RUN/'data', '-U', 'booking_test', '--pwfile='+str(BOOT),
                    '--auth-host=scram-sha-256', '--auth-local=scram-sha-256', '--encoding=UTF8', '--no-locale'], 'cluster.log') == 0
    BOOT.unlink()
    assert command([PG/'pg_ctl.exe', '-D', RUN/'data', '-l', RUN/'postgres.log', '-w', 'start', '-o',
                    f'-h 127.0.0.1 -p {PORT} -c log_statement=none'], 'cluster.log') == 0
    started = True
    import psycopg2
    from psycopg2 import sql
    conn = psycopg2.connect(host='127.0.0.1', port=PORT, dbname='postgres', user='booking_test', password=PASSWORD)
    try:
        conn.autocommit = True
        with conn.cursor() as c:
            c.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(DB)))
            c.execute(sql.SQL('COMMENT ON DATABASE {} IS {}').format(sql.Identifier(DB), sql.Literal('vedamrit-isolation:'+MARKER)))
    finally:
        conn.close()
    os.environ.update(VEDAMRIT_SKIP_ENV_FILE='1', DJANGO_DATABASE_ENGINE='postgresql', POSTGRES_HOST='127.0.0.1',
        POSTGRES_PORT=str(PORT), POSTGRES_DB=DB, POSTGRES_USER='booking_test', POSTGRES_PASSWORD=PASSWORD,
        DJANGO_SECRET_KEY=secrets.token_urlsafe(64), DJANGO_DEBUG='False', BOOKING_ISOLATION_MARKER=MARKER,
        BOOKING_ISOLATION_ROOT=str(RUN), DJANGO_SETTINGS_MODULE='booking_isolation_settings',
        PYTHONPATH=str(ROOT/'scripts')+os.pathsep+str(ROOT/'backend'), MAPTILER_API_KEY='', BOOKING_API_ENABLED='True', PYTHONDONTWRITEBYTECODE='1')
    sys.path[:0] = [str(ROOT/'backend'), str(ROOT/'scripts')]
    import django
    django.setup()
    from booking_isolation_urls import assert_isolated
    from django.db import connection
    from django.contrib.auth import get_user_model
    from django.utils import timezone as tz
    from apps.consultations.test_booking import setup_fixtures
    from apps.consultations import booking_services as service
    from apps.consultations.models import Appointment, AppointmentAudit
    from apps.community_care.models import Hospital, DoctorHospitalAffiliation
    from apps.doctors.models import DoctorProfile
    from rest_framework_simplejwt.tokens import RefreshToken
    assert_isolated()
    save('isolation-proven')
    assert command([sys.executable, 'manage.py', 'migrate', '--noinput'], 'migrations.log', ROOT/'backend') == 0
    assert command([sys.executable, 'manage.py', 'makemigrations', '--check', '--dry-run'], 'migration-check.log', ROOT/'backend') == 0
    # Reverse only this empty disposable database, before synthetic activation.
    for app, target in [('consultations', '0001'), ('community_care', '0004')]:
        assert command([sys.executable, 'manage.py', 'migrate', app, target, '--noinput'], 'reversal.log', ROOT/'backend') == 0
    assert command([sys.executable, 'manage.py', 'migrate', '--noinput'], 'reversal.log', ROOT/'backend') == 0
    with connection.cursor() as c:
        c.execute("SELECT conname, contype FROM pg_constraint WHERE connamespace='public'::regnamespace AND conname LIKE 'booking_%' ORDER BY conname")
        REPORT['constraints'] = c.fetchall()
        c.execute("SELECT indexname FROM pg_indexes WHERE schemaname='public' AND indexname LIKE 'booking_%' ORDER BY indexname")
        REPORT['indexes'] = [r[0] for r in c.fetchall()]
        c.execute('SHOW server_version')
        REPORT['postgresql_version'] = c.fetchone()[0]
    REPORT['checks']['migration_forward_reverse_forward'] = True
    REPORT['system_check_exit'] = command([sys.executable,'manage.py','check'], 'system-check.log', ROOT/'backend')
    REPORT['deploy_check_exit'] = command([sys.executable,'manage.py','check','--deploy'], 'deploy-check.log', ROOT/'backend')
    # Real PostgreSQL test database is created only in this new cluster.
    modules = ['apps.consultations.test_booking', 'apps.consultations.test_booking_postgres', 'apps.community_care.test_migrations']
    REPORT['postgres_test_exit'] = command([sys.executable, 'manage.py', 'test', *modules, '--noinput', '--verbosity=2'], 'postgres-tests.log', ROOT/'backend',
                                         {'DJANGO_SETTINGS_MODULE':'booking_isolation_test_settings'})
    assert REPORT['postgres_test_exit'] == 0
    assert_isolated()
    assert get_user_model().objects.count() == 0 and Hospital.objects.count() == 0
    fixtures = SimpleNamespace()
    setup_fixtures(fixtures)
    # Replace known fixture passwords with fresh synthetic-only credentials.
    for user in get_user_model().objects.all():
        user.set_password(PASSWORD)
        user.save(update_fields=['password'])
    device_user = get_user_model().objects.create_user('booking-device-patient', password=PASSWORD)
    device_other = get_user_model().objects.create_user('booking-device-other', password=PASSWORD)
    # Enough real future slots for UI conflict + success tests and retries.
    slots = [fixtures.slot]
    for offset in range(1, 9):
        slots.append(service.create_slot(fixtures.clinician, doctor_id=fixtures.doctor.pk, hospital_id=fixtures.hospital.pk,
            starts_at=fixtures.start+timedelta(hours=offset), ends_at=fixtures.start+timedelta(hours=offset, minutes=30), time_zone='Asia/Kolkata'))
    with (RUN/'http-server.log').open('ab') as log:
        server = subprocess.Popen([sys.executable, 'manage.py', 'runserver', '--noreload', f'127.0.0.1:{HTTP_PORT}'],
            cwd=ROOT/'backend', env=os.environ, stdout=log, stderr=subprocess.STDOUT, creationflags=FLAGS)
    import requests
    BASE = f'http://127.0.0.1:{HTTP_PORT}/'
    HEADERS = {'X-VedAmrit-Isolation-Marker': MARKER}
    for _ in range(100):
        try:
            if requests.get(BASE+'api/test-isolation/', headers=HEADERS, timeout=1).status_code == 200:
                break
        except requests.RequestException:
            time.sleep(.1)
    else:
        raise RuntimeError('Isolated HTTP server unavailable; no fallback')

    def http(method, path, expected, token=None, data=None):
        headers = dict(HEADERS)
        if token:
            headers['Authorization'] = 'Bearer '+token
        r = requests.request(method, BASE+path, headers=headers, json=data, timeout=30)
        if r.status_code not in ([expected] if isinstance(expected, int) else expected):
            raise AssertionError(f'{method} {path}: expected {expected}, got {r.status_code}')
        return r.json()

    def login(user):
        return http('POST', 'api/auth/login/', 200, data={'identifier': user.username, 'password': PASSWORD})

    a, b, manager = login(fixtures.patient), login(fixtures.other), login(fixtures.manager)
    refreshed = http('POST', 'api/auth/token/refresh/', 200, data={'refresh': a['refresh']})
    a['access'] = refreshed['access']
    checks = REPORT['checks']
    checks['login_jwt_refresh'] = True
    assert requests.get(BASE+'api/test-isolation/', timeout=10).status_code == 403
    checks['marker_required'] = True
    assert http('GET', 'api/booking/availability/', 200)['count'] == len(slots)
    key = str(uuid4())
    payload = {'slot_id': slots[0].pk, 'idempotency_key': key}
    created = http('POST', 'api/booking/appointments/', 201, a['access'], payload)
    repeated = http('POST', 'api/booking/appointments/', 200, a['access'], payload)
    assert created['id'] == repeated['id']
    assert AppointmentAudit.objects.filter(appointment_id=created['id']).count() == 1
    checks['stable_idempotency_single_audit'] = True
    path = f"api/booking/appointments/{created['id']}/"
    assert http('GET', path, 200, a['access'])['status'] == 'REQUESTED'
    http('GET', path, 404, b['access'])
    http('POST', path+'cancel/', 404, b['access'], {'expected_revision': 1})
    assert http('GET', 'api/booking/manage/appointments/', 200, a['access'])['count'] == 0
    checks['patient_object_and_staff_scope'] = True
    accepted = http('POST', f"api/booking/manage/appointments/{created['id']}/transition/", 200, manager['access'],
                    {'expected_revision': 1, 'status': 'CONFIRMED', 'reason': 'ACCEPTED'})
    http('POST', path+'cancel/', 409, a['access'], {'expected_revision': 1})
    cancelled = http('POST', path+'cancel/', 200, a['access'], {'expected_revision': accepted['revision'], 'reason': 'PATIENT_REQUEST'})
    assert cancelled['status'] == 'CANCELLED'
    assert http('GET', path+'history/', 200, a['access'])['count'] == 3
    checks['confirm_revision_conflict_cancel_audit'] = True
    race_slot = slots[1]
    def race(token):
        r = requests.post(BASE+'api/booking/appointments/', headers={**HEADERS, 'Authorization':'Bearer '+token},
            json={'slot_id':race_slot.pk, 'idempotency_key':str(uuid4())}, timeout=30)
        return r.status_code
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(race, [a['access'], b['access']]))
    assert sorted(results) == [201, 409]
    assert Appointment.objects.filter(slot=race_slot, status__in=['REQUESTED','CONFIRMED']).count() == 1
    checks['real_http_concurrent_single_capacity'] = results
    # Committed synthetic-only negative scenarios; always restore original values.
    affiliation = DoctorHospitalAffiliation.objects.get(doctor=fixtures.doctor, hospital=fixtures.hospital)
    negatives = [('booking_disabled', Hospital, fixtures.hospital.pk, {'booking_enabled':False}),
        ('draft_hospital', Hospital, fixtures.hospital.pk, {'verification_status':'DRAFT','booking_enabled':False}),
        ('inactive_hospital', Hospital, fixtures.hospital.pk, {'is_active':False,'booking_enabled':False}),
        ('unverified_doctor', DoctorProfile, fixtures.doctor.pk, {'verification_status':'DRAFT','is_verified':False}),
        ('inactive_doctor', DoctorProfile, fixtures.doctor.pk, {'is_active':False}),
        ('inactive_affiliation', DoctorHospitalAffiliation, affiliation.pk, {'is_active':False})]
    for label, model, pk, values in negatives:
        assert_isolated()
        original = model.objects.filter(pk=pk).values(*values).get()
        try:
            model.objects.filter(pk=pk).update(**values)
            http('POST', 'api/booking/appointments/', 409, a['access'], {'slot_id':slots[2].pk,'idempotency_key':str(uuid4())})
            assert http('GET','api/booking/availability/',200)['count'] == 0
            checks[label] = True
        finally:
            model.objects.filter(pk=pk).update(**original)
    # Fault injection on this synthetic affiliation only; assert the missing-row case.
    original_affiliation = DoctorHospitalAffiliation.objects.filter(pk=affiliation.pk).values().get()
    try:
        DoctorHospitalAffiliation.objects.filter(pk=affiliation.pk).delete()
        http('POST','api/booking/appointments/',409,a['access'],{'slot_id':slots[2].pk,'idempotency_key':str(uuid4())})
        assert http('GET','api/booking/availability/',200)['count'] == 0
        checks['missing_affiliation'] = True
    finally:
        DoctorHospitalAffiliation.objects.create(**original_affiliation)
    same_key = str(uuid4())
    def same_request(_):
        return requests.post(BASE+'api/booking/appointments/',headers={**HEADERS,'Authorization':'Bearer '+a['access']},
            json={'slot_id':slots[2].pk,'idempotency_key':same_key},timeout=30).status_code
    with ThreadPoolExecutor(2) as pool:
        same_results = list(pool.map(same_request,range(2)))
    assert sorted(same_results) == [200,201]
    same_record = Appointment.objects.get(patient=fixtures.patient,idempotency_key=same_key)
    assert same_record.audits.count() == 1
    service.transition_appointment(fixtures.patient,same_record.pk,status='CANCELLED',expected_revision=same_record.revision,reason='PATIENT_REQUEST',patient_action=True)
    checks['concurrent_idempotency'] = same_results
    # Remove occupancy left by HTTP race so UI slots start independently.
    occupied = Appointment.objects.get(slot=race_slot, status__in=['REQUESTED','CONFIRMED'])
    service.transition_appointment(occupied.patient, occupied.pk, status='CANCELLED', expected_revision=occupied.revision, reason='PATIENT_REQUEST', patient_action=True)
    expired = RefreshToken.for_user(device_user).access_token
    expired.set_exp(from_time=tz.now()-timedelta(hours=2), lifetime=timedelta(seconds=1))
    expired_refresh = RefreshToken.for_user(device_user)
    expired_refresh.set_exp(from_time=tz.now()-timedelta(days=30), lifetime=timedelta(seconds=1))
    bootstrap = {'base':BASE, 'marker':MARKER, 'username':device_user.username, 'other_username':device_other.username,
                 'password':PASSWORD, 'expired_access':str(expired), 'expired_refresh':str(expired_refresh), 'doctor_id':fixtures.doctor.pk,
                 'hospital_id':fixtures.hospital.pk, 'slot_ids':[s.pk for s in slots]}
    (RUN/'device-bootstrap.json').write_text(json.dumps(bootstrap))
    REPORT['device_user_id'] = device_user.pk
    save('ready-for-oneplus')
    # No unbounded orphan cluster: at most 90 minutes, stop file ends early.
    deadline = time.monotonic()+5400
    while not (POINTER/'stop').exists() and time.monotonic()<deadline:
        if server.poll() is not None:
            raise RuntimeError('Isolated HTTP process stopped unexpectedly')
        if (POINTER/'run-regression').exists():
            (POINTER/'run-regression').unlink()
            modules = sorted('apps.community_care.'+p.stem for p in (ROOT/'backend/apps/community_care').glob('test*.py'))
            modules += ['apps.consultations.test_booking','apps.consultations.test_booking_postgres','apps.authentication.tests',
                        'apps.agentic_reports.tests','apps.agentic_reports.test_assessment_sync',
                        'apps.agentic_reports.test_draft_generation','apps.agentic_reports.test_draft_pdf']
            REPORT['regression_modules'] = modules
            REPORT['regression_exit'] = command([sys.executable,'manage.py','test',*modules,'--noinput','--verbosity=2'],
                'regression.log',ROOT/'backend', {'DJANGO_SETTINGS_MODULE':'booking_isolation_test_settings'})
            save('ready-for-oneplus')
        time.sleep(.5)
    assert_isolated()
    REPORT['device_appointments'] = list(Appointment.objects.filter(patient=device_user).values('id','slot_id','status','revision'))
    REPORT['device_audits'] = list(AppointmentAudit.objects.filter(appointment__patient=device_user).values('appointment_id','previous_status','new_status','reason','revision'))
    from apps.agentic_reports.models import PatientProfile
    REPORT['synthetic_patient_profiles'] = PatientProfile.objects.count()
    save('finishing')
except Exception as exc:
    # No payloads, connection DSNs, secrets or tokens in shared report.
    REPORT['failure_type'] = type(exc).__name__
    print('FAILED: '+type(exc).__name__, flush=True)
    import traceback
    # Stack locations only: exception messages can contain DSNs or response data.
    REPORT['failure_locations'] = [f'{Path(f.filename).name}:{f.lineno}:{f.name}' for f in traceback.extract_tb(exc.__traceback__)]
finally:
    BOOT.unlink(missing_ok=True)
    (RUN/'device-bootstrap.json').unlink(missing_ok=True)
    if server is not None:
        server.terminate()
        server.wait(timeout=20)
    if started:
        REPORT['cluster_stop_exit'] = command([PG/'pg_ctl.exe','-D',RUN/'data','-w','stop','-m','fast'], 'cluster.log')
    adb = Path.home()/'AppData/Local/Android/Sdk/platform-tools/adb.exe'
    if adb.is_file():
        cleanup = subprocess.run([str(adb),'-s','6dea27cd','reverse','--remove',f'tcp:{HTTP_PORT}'],
            stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=FLAGS,timeout=10)
        REPORT['test_reverse_removed'] = cleanup.returncode == 0
    REPORT['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
    save('stopped')
sys.exit(1 if 'failure_type' in REPORT or REPORT.get('cluster_stop_exit',0) != 0 else 0)
