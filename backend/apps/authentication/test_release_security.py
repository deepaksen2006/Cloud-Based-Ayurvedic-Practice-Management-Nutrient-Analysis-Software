"""Synthetic release boundaries: real shared DB quotas and signed JWTs."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from io import StringIO
import logging
import os
import secrets
import subprocess
import sys
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection,close_old_connections,DatabaseError
from django.http import HttpResponse
from django.middleware.security import SecurityMiddleware
from django.test import TestCase,TransactionTestCase,RequestFactory,override_settings,skipUnlessDBFeature
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework.exceptions import Throttled

from .models import AuthRateBucket
from .rate_limits import POLICIES,enforce,bucket_key,RateLimitUnavailable
from .sessions import SessionRefreshToken
from .transport import TrustedTransportMiddleware
from .logging_filters import PrivateRequestLogFilter

POLICY=deepcopy(POLICIES)
for value in POLICY.values():
    value['ip']=[(30,60)]
    value['account']=[(3,60)]
    if 'session' in value:value['session']=[(3,60)]
PASSWORD='Synthetic-Release-Only-964!'


@override_settings(AUTH_RATE_LIMITS_ENABLED=True,AUTH_RATE_LIMIT_POLICIES=POLICY)
class ReleaseAuthenticationTests(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user('release@example.invalid',email='release@example.invalid',password=PASSWORD)
        self.client=APIClient()

    def login(self,identifier='release@example.invalid',ip='192.0.2.10'):
        return self.client.post('/api/auth/login/',{'identifier':identifier,'password':'incorrect'},format='json',REMOTE_ADDR=ip)

    def test_login_account_limit_is_shared_across_ips_and_normalized(self):
        for index in range(3):self.assertEqual(self.login('RELEASE@EXAMPLE.INVALID',f'192.0.2.{index}').status_code,400)
        response=self.login(ip='198.51.100.5')
        self.assertEqual(response.status_code,429);self.assertGreater(int(response['Retry-After']),0)
        self.assertEqual(response['Cache-Control'],'private, no-store')

    def test_login_ip_limit_cannot_be_evaded_by_changing_accounts_or_forwarded_headers(self):
        small=deepcopy(POLICY);small['login']['ip']=[(2,60)]
        with override_settings(AUTH_RATE_LIMIT_POLICIES=small,AUTH_TRUSTED_PROXY_CIDRS=()):
            for index in range(2):self.assertEqual(self.login(f'unknown{index}@example.invalid').status_code,400)
            response=self.client.post('/api/auth/login/',{'identifier':'another@example.invalid','password':'incorrect'},format='json',
                REMOTE_ADDR='192.0.2.10',HTTP_X_FORWARDED_FOR='203.0.113.99',HTTP_X_FORWARDED_PROTO='https')
            self.assertEqual(response.status_code,429)

    def test_doctor_phone_email_and_patient_login_alias_share_one_account_budget(self):
        from apps.agentic_reports.test_review_integrity import review_fixture
        _,doctor,_,_,_=review_fixture()
        for identifier in [doctor.email,doctor.phone,doctor.email.upper()]:
            self.assertEqual(self.client.post('/doctor/login',{'identifier':identifier,'password':'wrong'},format='json').status_code,400)
        self.assertEqual(self.client.post('/api/auth/login/',{'identifier':doctor.user.username,'password':'wrong'},format='json').status_code,429)

    def test_throttled_ip_does_not_allocate_new_account_buckets(self):
        small=deepcopy(POLICY);small['login']['ip']=[(1,60)]
        with override_settings(AUTH_RATE_LIMIT_POLICIES=small):
            self.login('first@example.invalid');before=AuthRateBucket.objects.count()
            for index in range(8):self.assertEqual(self.login(f'unknown{index}@example.invalid').status_code,429)
            self.assertEqual(AuthRateBucket.objects.count(),before)

    def test_unknown_existing_and_inactive_login_errors_do_not_enumerate(self):
        known=self.login();unknown=self.login('unknown@example.invalid')
        self.user.is_active=False;self.user.save(update_fields=['is_active'])
        inactive=self.login()
        self.assertEqual(known.status_code,unknown.status_code)
        self.assertEqual(known.data,unknown.data);self.assertEqual(inactive.data,known.data)

    def test_unknown_login_runs_the_password_hasher(self):
        from django.contrib.auth.models import User
        original=User.set_password
        with patch.object(User,'set_password',autospec=True,side_effect=original) as burn:
            self.assertEqual(self.login('missing@example.invalid').status_code,400)
        self.assertEqual(burn.call_count,1)

    def test_registration_new_and_duplicate_are_identical_without_tokens_or_ids(self):
        credentials={'identifier':'new-release@example.invalid','password':PASSWORD}
        first=self.client.post('/api/auth/register/',credentials,format='json')
        duplicate=self.client.post('/api/auth/register/',credentials,format='json')
        self.assertEqual(first.status_code,202);self.assertEqual(first.data,duplicate.data)
        self.assertEqual(set(first.data),{'message'})
        self.assertEqual(get_user_model().objects.filter(username=credentials['identifier']).count(),1)
        login=self.client.post('/api/auth/login/',credentials,format='json')
        self.assertEqual(login.status_code,200);self.assertIn('access',login.data)

    def test_doctor_registration_hides_duplicate_email_phone_and_medical_registration(self):
        from apps.doctors.test_workflow import registration
        first=self.client.post('/doctor/register',registration(),format='json')
        self.assertEqual(first.status_code,202);self.assertEqual(set(first.data),{'message'})
        for index,changes in enumerate([
            {'phone':'9000000091','bams_registration_number':'TEST-NEW-REG-99'},
            {'email':'second@example.invalid','bams_registration_number':'TEST-NEW-REG-98'},
            {'email':'third@example.invalid','phone':'9000000092'}]):
            # Distinct IPs isolate the shared registration-IP quota from this assertion.
            data=registration();data.update(changes)
            response=self.client.post('/doctor/register',data,format='json',REMOTE_ADDR=f'198.51.100.{index}')
            self.assertEqual(response.status_code,202);self.assertEqual(first.data,response.data)
        from apps.doctors.models import DoctorProfile
        self.assertEqual(DoctorProfile.objects.count(),1)

    def test_registration_limits_existing_and_unknown_accounts_identically(self):
        for identifier in [self.user.email,'not-registered@example.invalid']:
            for _ in range(3):
                self.assertEqual(self.client.post('/api/auth/register/',{'identifier':identifier,'password':PASSWORD},format='json').status_code,202)
            self.assertEqual(self.client.post('/api/auth/register/',{'identifier':identifier,'password':PASSWORD},format='json').status_code,429)

    def test_refresh_and_logout_have_ip_account_and_session_budgets(self):
        for path in ['token/refresh/','logout/']:
            token=SessionRefreshToken.for_user(self.user)
            for _ in range(3):
                self.assertIn(self.client.post('/api/auth/'+path,{'refresh':str(token)},format='json').status_code,(200,204))
            self.assertEqual(self.client.post('/api/auth/'+path,{'refresh':str(token)},format='json').status_code,429)

    def test_invalid_refresh_gets_only_an_ip_bucket_and_no_raw_token_storage(self):
        raw='invalid-sensitive-token-fixture'
        self.assertEqual(self.client.post('/api/auth/token/refresh/',{'refresh':raw},format='json').status_code,401)
        self.assertEqual(AuthRateBucket.objects.count(),1)
        values=str(list(AuthRateBucket.objects.values()))
        self.assertNotIn(raw,values);self.assertNotIn('127.0.0.1',values)

    def test_password_change_is_limited_without_revoking_on_wrong_password(self):
        token=SessionRefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION='Bearer '+str(token.access_token))
        for _ in range(3):self.assertEqual(self.client.post('/api/auth/password/change/',{'current_password':'wrong','new_password':PASSWORD},format='json').status_code,400)
        self.assertEqual(self.client.post('/api/auth/password/change/',{'current_password':'wrong','new_password':PASSWORD},format='json').status_code,429)
        self.assertEqual(self.client.get('/api/profile/').status_code,200)

    def test_sensitive_session_management_is_limited(self):
        token=SessionRefreshToken.for_user(self.user);self.client.credentials(HTTP_AUTHORIZATION='Bearer '+str(token.access_token))
        for _ in range(3):self.assertEqual(self.client.get('/api/auth/sessions/').status_code,200)
        self.assertEqual(self.client.get('/api/auth/sessions/').status_code,429)

    def test_doctor_credentials_and_submission_are_limited(self):
        from apps.agentic_reports.test_review_integrity import review_fixture
        _,doctor,_,_,_=review_fixture()
        token=SessionRefreshToken.for_user(doctor.user);self.client.credentials(HTTP_AUTHORIZATION='Bearer '+str(token.access_token))
        for path,method in [('/doctor/profile/update','patch'),('/doctor/credentials/submit','post')]:
            for _ in range(3):getattr(self.client,method)(path,{},format='json')
            self.assertEqual(getattr(self.client,method)(path,{},format='json').status_code,429)

    def test_admin_login_and_existing_admin_password_reset_routes_are_limited(self):
        for _ in range(3):self.client.post('/admin/login/',{'username':'synthetic-admin','password':'wrong'})
        self.assertEqual(self.client.post('/admin/login/',{'username':'synthetic-admin','password':'wrong'}).status_code,429)
        for _ in range(30):self.client.post('/admin/auth/user/1/password/',{'password1':'wrong'})
        self.assertEqual(self.client.post('/admin/auth/user/1/password/',{'password1':'wrong'}).status_code,429)

    def test_absent_public_password_reset_remains_disabled(self):
        self.assertEqual(self.client.post('/api/auth/password/reset/',{'email':self.user.email}).status_code,404)

    def test_rate_storage_failure_returns_503_instead_of_unprotected_authentication(self):
        with patch('apps.authentication.rate_limits.consume',side_effect=DatabaseError('secret SQL must not be logged')):
            response=self.login()
        self.assertEqual(response.status_code,503);self.assertNotIn('SQL',str(response.data))

    def test_rate_rows_are_hmacs_and_cleanup_is_dry_run_by_default(self):
        self.login();self.assertTrue(all(len(key)==64 for key in AuthRateBucket.objects.values_list('key',flat=True)))
        old=AuthRateBucket.objects.create(key='a'*64,hits=1,expires_at=timezone.now()-timedelta(hours=2))
        call_command('purge_auth_rate_limits',stdout=StringIO());self.assertTrue(AuthRateBucket.objects.filter(pk=old.pk).exists())
        call_command('purge_auth_rate_limits',execute=True,stdout=StringIO());self.assertFalse(AuthRateBucket.objects.filter(pk=old.pk).exists())


class TransportBoundaryTests(TestCase):
    def setUp(self):self.factory=RequestFactory()
    def run_boundary(self,request,**settings):
        with override_settings(**settings):
            return TrustedTransportMiddleware(lambda req:HttpResponse(f'{req.auth_client_ip}|{req.scheme}'))(request)

    def test_untrusted_forwarded_headers_are_ignored_and_removed(self):
        request=self.factory.get('/api/profile/',REMOTE_ADDR='192.0.2.4',HTTP_X_FORWARDED_FOR='198.51.100.1',HTTP_X_FORWARDED_PROTO='https')
        response=self.run_boundary(request,AUTH_TRUSTED_PROXY_CIDRS=())
        self.assertEqual(response.content,b'192.0.2.4|http');self.assertNotIn('HTTP_X_FORWARDED_PROTO',request.META)

    def test_trusted_proxy_requires_one_valid_client_ip_and_scheme(self):
        request=self.factory.get('/api/profile/',REMOTE_ADDR='127.0.0.1',HTTP_X_FORWARDED_FOR='198.51.100.1',HTTP_X_FORWARDED_PROTO='https')
        response=self.run_boundary(request,AUTH_TRUSTED_PROXY_CIDRS=('127.0.0.1/32',))
        self.assertEqual(response.content,b'198.51.100.1|https')
        for forwarded,proto in [('198.51.100.1,192.0.2.1','https'),('bad','https'),('198.51.100.1','https,http')]:
            request=self.factory.get('/api/profile/',REMOTE_ADDR='127.0.0.1',HTTP_X_FORWARDED_FOR=forwarded,HTTP_X_FORWARDED_PROTO=proto)
            self.assertEqual(self.run_boundary(request,AUTH_TRUSTED_PROXY_CIDRS=('127.0.0.1/32',)).status_code,400)

    def test_release_http_auth_posts_are_rejected_without_a_redirect(self):
        for path in ['/api/auth/login/','/admin/login/']:
            response=self.run_boundary(self.factory.post(path),AUTH_REQUIRE_HTTPS=True)
            self.assertEqual(response.status_code,400);self.assertNotIn('Location',response)

    def test_credential_query_parameters_are_rejected_even_on_https(self):
        for key in ['password','refresh','Access_Token','new_password','api_key']:
            response=self.run_boundary(self.factory.get('/api/auth/login/',{key:'sensitive-fixture'},secure=True))
            self.assertEqual(response.status_code,400);self.assertNotIn(b'sensitive-fixture',response.content)

    def test_invalid_host_is_rejected_before_authentication(self):
        response=self.client.post('/api/auth/login/',{'identifier':'synthetic@example.invalid','password':'synthetic'},format='json',HTTP_HOST='untrusted-host.example.invalid')
        self.assertEqual(response.status_code,400)

    def test_hsts_is_absent_when_disabled_and_added_only_on_secure_responses(self):
        for secure,seconds,expected in [(True,0,False),(False,300,False),(True,300,True)]:
            with override_settings(SECURE_HSTS_SECONDS=seconds,SECURE_SSL_REDIRECT=False):
                response=SecurityMiddleware(lambda req:HttpResponse('ok'))(self.factory.get('/',secure=secure))
            self.assertEqual('Strict-Transport-Security' in response,expected)

    def test_request_logging_drops_credentials_urls_and_tracebacks(self):
        record=logging.LogRecord('django.server',40,__file__,1,'POST /?password=secret %s',('sensitive-token',),None)
        record.exc_text='sensitive traceback';PrivateRequestLogFilter().filter(record)
        self.assertNotIn('secret',record.getMessage());self.assertNotIn('token',record.getMessage());self.assertIsNone(record.exc_text)


@skipUnlessDBFeature('has_select_for_update')
@override_settings(AUTH_RATE_LIMITS_ENABLED=True,AUTH_RATE_LIMIT_POLICIES=POLICY)
class RateConcurrencyTests(TransactionTestCase):
    def setUp(self):
        # Freeze only the unit-test clock so a wall-clock window boundary cannot
        # make a correct fixed-window admission test intermittently fail.
        clock=patch('apps.authentication.rate_limits.database_time',return_value=1700000010.0)
        clock.start();self.addCleanup(clock.stop)
    def test_shared_account_counter_has_exact_admission_under_parallel_workers(self):
        barrier=Barrier(8)
        def attempt(index):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                try:enforce('login',f'192.0.2.{index}','shared@example.invalid');return 200
                except Throttled:return 429
            finally:close_old_connections()
        with ThreadPoolExecutor(8) as pool:results=list(pool.map(attempt,range(8)))
        self.assertEqual(results.count(200),3);self.assertEqual(results.count(429),5)

    def test_parallel_first_use_of_ip_bucket_is_atomic(self):
        small=deepcopy(POLICY);small['login']['ip']=[(2,60)]
        barrier=Barrier(6)
        def attempt(index):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                try:enforce('login','192.0.2.5',f'identity-{index}');return 200
                except Throttled:return 429
            finally:close_old_connections()
        with override_settings(AUTH_RATE_LIMIT_POLICIES=small),ThreadPoolExecutor(6) as pool:
            results=list(pool.map(attempt,range(6)))
        self.assertEqual(results.count(200),2);self.assertEqual(results.count(429),4)


class ReleaseConfigurationTests(TestCase):
    def probe(self,**changes):
        root=Path(os.environ['PHASE1_ROOT'])
        env=dict(os.environ,DJANGO_DEBUG='False',JWT_SIGNING_KEY=secrets.token_urlsafe(48),AUTH_RATE_LIMIT_KEY=secrets.token_urlsafe(40),
            DJANGO_ALLOWED_HOSTS='release.vedamrit.test',DOCTOR_CREDENTIAL_PRIVATE_ROOT=str(root/'credentials'),
            MEDICAL_DOCUMENT_PRIVATE_ROOT=str(root/'documents'),DJANGO_STATIC_ROOT=str(root/'static'),AUTH_TRUSTED_PROXY_CIDRS='127.0.0.1/32',DJANGO_HSTS_SECONDS='0')
        env.update(changes)
        return subprocess.run([sys.executable,'-B','-c',
            'from vedaahar_backend import release_settings as s; assert s.AUTH_REQUIRE_HTTPS and s.AUTH_RATE_LIMITS_ENABLED and s.SECURE_PROXY_SSL_HEADER is None; print("release_profile_ready")'],
            env=env,capture_output=True,text=True)

    def test_release_requires_explicit_independent_signing_and_identity_keys(self):
        self.assertEqual(self.probe().returncode,0)
        for values in [{'JWT_SIGNING_KEY':''},{'AUTH_RATE_LIMIT_KEY':''},{'JWT_SIGNING_KEY':os.environ['DJANGO_SECRET_KEY']}]:
            self.assertNotEqual(self.probe(**values).returncode,0)

    def test_release_rejects_debug_wildcard_hosts_and_universal_proxy_trust(self):
        for values in [{'DJANGO_DEBUG':'True'},{'DJANGO_ALLOWED_HOSTS':'*'},{'AUTH_TRUSTED_PROXY_CIDRS':'0.0.0.0/0'}]:
            self.assertNotEqual(self.probe(**values).returncode,0)

    def test_hsts_requires_explicit_https_verification_attestation(self):
        self.assertNotEqual(self.probe(DJANGO_HSTS_SECONDS='300',DJANGO_HTTPS_VERIFIED='false').returncode,0)
        self.assertEqual(self.probe(DJANGO_HSTS_SECONDS='300',DJANGO_HTTPS_VERIFIED='true').returncode,0)

    def test_release_rejects_sqlite_and_public_credential_storage(self):
        self.assertNotEqual(self.probe(DJANGO_DATABASE_ENGINE='sqlite').returncode,0)
        from django.conf import settings
        self.assertNotEqual(self.probe(DOCTOR_CREDENTIAL_PRIVATE_ROOT=str(Path(settings.BASE_DIR)/'media/credentials')).returncode,0)

    def test_remote_database_requires_certificate_and_hostname_validation(self):
        self.assertNotEqual(self.probe(POSTGRES_HOST='database.example.invalid').returncode,0)
        self.assertNotEqual(self.probe(POSTGRES_HOST='database.example.invalid',POSTGRES_SSLMODE='require').returncode,0)
        self.assertNotEqual(self.probe(POSTGRES_HOST='database.example.invalid',POSTGRES_SSLMODE='verify-full',POSTGRES_SSLROOTCERT='').returncode,0)

    def test_rotation_key_b_is_unable_to_validate_key_a_signature(self):
        from rest_framework_simplejwt.backends import TokenBackend
        from rest_framework_simplejwt.exceptions import TokenBackendError
        a=TokenBackend(algorithm='HS256',signing_key=secrets.token_urlsafe(48))
        b=TokenBackend(algorithm='HS256',signing_key=secrets.token_urlsafe(48))
        token=a.encode({'token_type':'access','exp':4102444800,'user_id':1})
        self.assertEqual(a.decode(token)['user_id'],1)
        with self.assertRaises(TokenBackendError):b.decode(token)

    def test_release_refuses_the_unqualified_original_auth_runtime(self):
        # Qualify the guard independently of an unrelated legacy venv/overlay.
        env=dict(os.environ,DJANGO_DEBUG='False')
        result=subprocess.run([sys.executable,'-B','-c',
            'import django; django.VERSION=(5,1,4,"final",0); from vedaahar_backend import release_settings'],
            env=env,capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('qualified Django 5.2',result.stderr)

    def test_release_refuses_unpatched_python_runtime(self):
        env=dict(os.environ,DJANGO_DEBUG='False')
        result=subprocess.run([sys.executable,'-B','-c',
            'import sys,ipaddress,importlib.metadata,django; from vedaahar_backend import settings; '
            'sys.version_info=(3,13,14,"final",0); from vedaahar_backend import release_settings'],
            env=env,capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('qualified CPython',result.stderr)


class RateMigrationTests(TransactionTestCase):
    def test_additive_rate_migration_preserves_existing_sessions_and_audit(self):
        from django.db.migrations.executor import MigrationExecutor
        from .models import AuthSession,SessionAudit
        user=get_user_model().objects.create_user('synthetic-rate-upgrade',password=PASSWORD)
        token=SessionRefreshToken.for_user(user)
        targets=MigrationExecutor(connection).loader.graph.leaf_nodes()
        try:
            MigrationExecutor(connection).migrate([('authentication','0001_initial')])
            self.assertTrue(AuthSession.objects.filter(pk=token['sid']).exists())
            self.assertEqual(SessionAudit.objects.filter(session_id=token['sid']).count(),1)
            MigrationExecutor(connection).migrate(targets)
            self.assertFalse(AuthRateBucket.objects.exists())
            client=APIClient();client.credentials(HTTP_AUTHORIZATION='Bearer '+str(token.access_token))
            self.assertEqual(client.get('/api/profile/').status_code,200)
        finally:MigrationExecutor(connection).migrate(targets)
