"""Synthetic signed JWT tests: never force_authenticate the session boundary."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest import skipUnless

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import connection, close_old_connections
from django.test import TestCase, TransactionTestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken, AccessToken

from .models import AuthSession, SessionAudit
from .sessions import SessionRefreshToken, refresh_access, logout_refresh, revoke_all

PASSWORD='Synthetic-Session-938!safe'
NEW_PASSWORD='Synthetic-Changed-739!safe'


class SessionSecurityTests(TestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user('session@example.invalid',email='session@example.invalid',password=PASSWORD)
        self.client=APIClient()

    def issue(self,user=None):
        token=SessionRefreshToken.for_user(user or self.user)
        return {'refresh':str(token),'access':str(token.access_token),'sid':token['sid']}

    def protected(self,access,path='/api/profile/'):
        client=APIClient();client.credentials(HTTP_AUTHORIZATION='Bearer '+access)
        return client.get(path)

    def post(self,path,data=None,access=None):
        client=APIClient()
        if access:client.credentials(HTTP_AUTHORIZATION='Bearer '+access)
        return client.post('/api/auth/'+path,data or {},format='json')

    def test_logout_rejects_access_and_refresh_replay_idempotently(self):
        pair=self.issue();self.assertEqual(self.protected(pair['access']).status_code,200)
        for _ in range(2):self.assertEqual(self.post('logout/',{'refresh':pair['refresh']}).status_code,204)
        self.assertEqual(self.protected(pair['access']).status_code,401)
        self.assertEqual(self.post('token/refresh/',{'refresh':pair['refresh']}).status_code,401)
        self.assertEqual(SessionAudit.objects.filter(session_id=pair['sid'],action='LOGOUT').count(),1)

    def test_refresh_is_bound_to_same_session_and_absolute_expiry(self):
        pair=self.issue();before=AuthSession.objects.get(pk=pair['sid']).expires_at
        result=self.post('token/refresh/',{'refresh':pair['refresh']})
        self.assertEqual(result.status_code,200)
        self.assertEqual(AccessToken(result.data['access'])['sid'],pair['sid'])
        self.assertEqual(AuthSession.objects.get(pk=pair['sid']).expires_at,before)
        self.assertEqual(self.protected(result.data['access']).status_code,200)

    def test_access_expiry_can_refresh_but_session_expiry_cannot(self):
        pair=self.issue();token=AccessToken(pair['access']);token.set_exp(lifetime=timedelta(seconds=-1))
        self.assertEqual(self.protected(str(token)).status_code,401)
        self.assertEqual(self.post('token/refresh/',{'refresh':pair['refresh']}).status_code,200)
        AuthSession.objects.filter(pk=pair['sid']).update(expires_at=timezone.now()-timedelta(seconds=1))
        self.assertEqual(self.protected(pair['access']).status_code,401)
        self.assertEqual(self.post('token/refresh/',{'refresh':pair['refresh']}).status_code,401)

    def test_legacy_stateless_tokens_are_never_adopted(self):
        token=RefreshToken.for_user(self.user)
        self.assertEqual(self.protected(str(token.access_token)).status_code,401)
        self.assertEqual(self.post('token/refresh/',{'refresh':str(token)}).status_code,401)
        self.assertFalse(AuthSession.objects.exists())

    def test_wrong_session_user_and_refresh_jti_are_rejected(self):
        one=self.issue();other=get_user_model().objects.create_user('other-session')
        token=RefreshToken(one['refresh']);token['user_id']=other.pk
        self.assertEqual(self.protected(str(token.access_token)).status_code,401)
        self.assertEqual(self.post('token/refresh/',{'refresh':str(token)}).status_code,401)
        token=RefreshToken(one['refresh']);token.set_jti()
        self.assertEqual(self.post('token/refresh/',{'refresh':str(token)}).status_code,401)
        self.assertEqual(self.post('logout/',{'refresh':str(token)}).status_code,401)

    def test_malformed_claims_fail_closed_without_server_error(self):
        pair=self.issue()
        for name,value in [('user_id',True),('user_id',{}),('user_id',-1),('sid','invalid'),('sv',True),('sv',2)]:
            token=RefreshToken(pair['refresh']);token[name]=value
            self.assertEqual(self.protected(str(token.access_token)).status_code,401)
            self.assertEqual(self.post('token/refresh/',{'refresh':str(token)}).status_code,401)

    def test_multiple_devices_single_logout_preserves_other_device(self):
        first=self.issue();second=self.issue()
        self.post('logout/',{'refresh':first['refresh']})
        self.assertEqual(self.protected(first['access']).status_code,401)
        self.assertEqual(self.protected(second['access']).status_code,200)
        self.assertEqual(self.post('token/refresh/',{'refresh':second['refresh']}).status_code,200)

    def test_logout_all_revokes_all_devices(self):
        first=self.issue();second=self.issue()
        self.assertEqual(self.post('logout-all/',access=first['access']).status_code,204)
        for pair in [first,second]:
            self.assertEqual(self.protected(pair['access']).status_code,401)
            self.assertEqual(self.post('token/refresh/',{'refresh':pair['refresh']}).status_code,401)

    def test_session_listing_and_remote_revoke_are_account_scoped(self):
        first=self.issue();second=self.issue();other=get_user_model().objects.create_user('other-device-owner')
        foreign=self.issue(other)
        rows=self.protected(first['access'],'/api/auth/sessions/')
        self.assertEqual(rows.status_code,200);self.assertEqual(len(rows.data),2)
        self.assertEqual(set(rows.data[0]),{'id','purpose','created_at','expires_at','revoked_at','revoke_reason'})
        self.assertEqual(self.post(f"sessions/{foreign['sid']}/revoke/",access=first['access']).status_code,404)
        self.assertEqual(self.post(f"sessions/{second['sid']}/revoke/",access=first['access']).status_code,204)
        self.assertEqual(self.protected(second['access']).status_code,401)
        self.assertEqual(self.protected(foreign['access']).status_code,200)

    def test_password_change_revokes_all_sessions_and_requires_fresh_login(self):
        pairs=[self.issue(),self.issue()]
        response=self.post('password/change/',{'current_password':PASSWORD,'new_password':NEW_PASSWORD},pairs[0]['access'])
        self.assertEqual(response.status_code,204)
        for pair in pairs:
            self.assertEqual(self.protected(pair['access']).status_code,401)
            self.assertEqual(self.post('token/refresh/',{'refresh':pair['refresh']}).status_code,401)
        self.assertEqual(self.post('login/',{'identifier':self.user.email,'password':NEW_PASSWORD}).status_code,200)
        self.assertEqual(self.post('login/',{'identifier':self.user.email,'password':PASSWORD}).status_code,400)
        self.assertEqual(SessionAudit.objects.filter(action='PASSWORD_CHANGED').count(),2)

    def test_bad_or_weak_password_change_does_not_revoke(self):
        pair=self.issue()
        for current,new in [('wrong',NEW_PASSWORD),(PASSWORD,'123')]:
            self.assertEqual(self.post('password/change/',{'current_password':current,'new_password':new},pair['access']).status_code,400)
        self.assertEqual(self.protected(pair['access']).status_code,200)

    def test_admin_password_reset_revokes_sessions(self):
        pair=self.issue();self.user.set_password(NEW_PASSWORD);self.user.save(update_fields=['password'])
        self.assertEqual(self.protected(pair['access']).status_code,401)
        self.assertEqual(self.post('token/refresh/',{'refresh':pair['refresh']}).status_code,401)
        self.assertEqual(AuthSession.objects.get(pk=pair['sid']).revoke_reason,'PASSWORD_CHANGED')

    def test_privileged_bulk_password_write_still_invalidates_by_stamp(self):
        pair=self.issue();self.user.set_password(NEW_PASSWORD)
        get_user_model().objects.filter(pk=self.user.pk).update(password=self.user.password)
        self.assertEqual(self.protected(pair['access']).status_code,401)
        self.assertEqual(self.post('token/refresh/',{'refresh':pair['refresh']}).status_code,401)

    def test_deactivation_cannot_resurrect_after_reactivation(self):
        pair=self.issue();self.user.is_active=False;self.user.save(update_fields=['is_active'])
        self.assertEqual(self.protected(pair['access']).status_code,401)
        self.user.is_active=True;self.user.save(update_fields=['is_active'])
        self.assertEqual(self.protected(pair['access']).status_code,401)
        self.assertEqual(self.post('token/refresh/',{'refresh':pair['refresh']}).status_code,401)

    def test_deleting_user_preserves_anonymous_audit_and_rejects_tokens(self):
        pair=self.issue();self.user.delete()
        self.assertEqual(self.protected(pair['access']).status_code,401)
        self.assertIsNone(AuthSession.objects.get(pk=pair['sid']).user_id)
        self.assertTrue(SessionAudit.objects.filter(session_id=pair['sid']).exists())

    def test_audit_is_append_only_and_contains_no_raw_credentials(self):
        pair=self.issue();self.post('token/refresh/',{'refresh':pair['refresh']});self.post('logout/',{'refresh':pair['refresh']})
        fields={field.name for field in SessionAudit._meta.fields}
        self.assertEqual(fields,{'id','session','action','created_at'})
        data=str(list(AuthSession.objects.values()))+str(list(SessionAudit.objects.values()))
        self.assertNotIn(pair['access'],data);self.assertNotIn(pair['refresh'],data);self.assertNotIn(PASSWORD,data)
        row=SessionAudit.objects.first()
        with self.assertRaises(ValidationError):row.save()
        with self.assertRaises(ValidationError):row.delete()

    def test_sensitive_auth_responses_are_not_cacheable(self):
        for response in [self.post('login/',{'identifier':self.user.email,'password':PASSWORD}),
                         self.post('token/refresh/',{'refresh':'malformed'})]:
            self.assertEqual(response['Cache-Control'],'private, no-store')

    def test_expired_and_revoked_credentials_share_the_same_error_contract(self):
        pair=self.issue();expired=AccessToken(pair['access']);expired.set_exp(lifetime=timedelta(seconds=-1))
        expired_response=self.protected(str(expired))
        self.post('logout/',{'refresh':pair['refresh']})
        revoked_response=self.protected(pair['access'])
        self.assertEqual(expired_response.status_code,401)
        self.assertEqual(expired_response.data,revoked_response.data)
        expired_refresh=RefreshToken(pair['refresh']);expired_refresh.set_exp(lifetime=timedelta(seconds=-1))
        expired_response=self.post('token/refresh/',{'refresh':str(expired_refresh)})
        revoked_response=self.post('token/refresh/',{'refresh':pair['refresh']})
        self.assertEqual(expired_response.status_code,401)
        self.assertEqual(expired_response.data,revoked_response.data)

    def test_revoked_jwt_cannot_bypass_voice_documents_reports_or_doctor_routes(self):
        pair=self.issue();self.post('logout/',{'refresh':pair['refresh']})
        for path in ['/api/voice/manifest/','/api/medical-documents/','/api/agentic/plans/',
                     '/api/agentic/plans/999/draft-pdf/','/api/agentic/plans/999/report/',
                     '/doctor/profile','/api/agentic/doctor/reports/']:
            self.assertEqual(self.protected(pair['access'],path).status_code,401,path)
        for path in ['doctor/plans/999/approve/','doctor/plans/999/request-changes/','doctor/plans/999/reject/']:
            client=APIClient();client.credentials(HTTP_AUTHORIZATION='Bearer '+pair['access'])
            self.assertEqual(client.post('/api/agentic/'+path,{},format='json').status_code,401)

    def test_anonymous_and_malformed_requests_are_consistent(self):
        for path in ['logout-all/','password/change/']:
            self.assertEqual(self.post(path).status_code,401)
        for value in ['malformed','',None]:
            response=self.post('token/refresh/',{'refresh':value})
            self.assertEqual(response.status_code,401 if value=='malformed' else 400)
        self.assertEqual(self.client.get('/api/auth/sessions/').status_code,401)

    def test_doctor_suspension_blocks_existing_jwt_clinical_operations(self):
        from apps.agentic_reports.test_review_integrity import review_fixture
        patient,doctor,profile,assignment,plan=review_fixture()
        pair=self.issue(doctor.user)
        self.assertEqual(self.protected(pair['access'],'/api/agentic/doctor/reports/').status_code,200)
        doctor.verification_status='SUSPENDED';doctor.is_verified=False;doctor.save()
        self.assertEqual(self.protected(pair['access'],'/api/agentic/doctor/reports/').status_code,403)
        self.assertEqual(self.protected(pair['access'],f'/api/agentic/doctor/plans/{plan.pk}/').status_code,403)
        # Identity/status remains accessible to show suspension; no patient records.
        self.assertEqual(self.protected(pair['access'],'/doctor/profile').status_code,200)


@skipUnless(connection.vendor=='postgresql','Real row locks require PostgreSQL')
class SessionConcurrencyTests(TransactionTestCase):
    def setUp(self):
        self.user=get_user_model().objects.create_user('race@example.invalid',password=PASSWORD)
        self.token=SessionRefreshToken.for_user(self.user)

    def race(self,left,right):
        barrier=Barrier(2)
        def run(action):
            close_old_connections()
            try:
                barrier.wait(timeout=10)
                try:return action()
                except Exception as exc:
                    from rest_framework_simplejwt.exceptions import InvalidToken
                    if isinstance(exc,InvalidToken):return 'revoked'
                    raise
            finally:close_old_connections()
        with ThreadPoolExecutor(2) as pool:
            futures=[pool.submit(run,action) for action in [left,right]]
            return [future.result(timeout=20) for future in futures]

    def test_refresh_racing_logout_never_restores_access(self):
        results=self.race(lambda:refresh_access(str(self.token)),lambda:logout_refresh(str(self.token)))
        row=AuthSession.objects.get(pk=self.token['sid']);self.assertIsNotNone(row.revoked_at)
        for result in results:
            if isinstance(result,str) and result!='revoked':
                client=APIClient();client.credentials(HTTP_AUTHORIZATION='Bearer '+result)
                self.assertEqual(client.get('/api/profile/').status_code,401)
        from rest_framework_simplejwt.exceptions import InvalidToken
        with self.assertRaises(InvalidToken):refresh_access(str(self.token))

    def test_two_concurrent_refreshes_remain_revocable(self):
        results=self.race(lambda:refresh_access(str(self.token)),lambda:refresh_access(str(self.token)))
        self.assertTrue(all(isinstance(result,str) and result!='revoked' for result in results))
        logout_refresh(str(self.token))
        for access in results:
            client=APIClient();client.credentials(HTTP_AUTHORIZATION='Bearer '+access)
            self.assertEqual(client.get('/api/profile/').status_code,401)

    def test_stale_login_racing_password_reset_cannot_survive(self):
        stale=get_user_model().objects.get(pk=self.user.pk)
        def change():
            from django.db import transaction
            with transaction.atomic():
                user=get_user_model().objects.select_for_update().get(pk=self.user.pk)
                user.set_password(NEW_PASSWORD);user.save(update_fields=['password'])
        self.race(lambda:SessionRefreshToken.for_user(stale),change)
        self.assertFalse(AuthSession.objects.filter(user=self.user,revoked_at__isnull=True).exists())

    def test_logout_all_racing_refresh_revokes_all_devices(self):
        SessionRefreshToken.for_user(self.user)
        self.race(lambda:refresh_access(str(self.token)),lambda:revoke_all(self.user.pk))
        self.assertFalse(AuthSession.objects.filter(user=self.user,revoked_at__isnull=True).exists())
