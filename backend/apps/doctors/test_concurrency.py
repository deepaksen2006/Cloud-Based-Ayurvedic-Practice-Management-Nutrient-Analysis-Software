from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event, current_thread
from time import monotonic, sleep
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.db import close_old_connections, connection
from django.test import TransactionTestCase, skipUnlessDBFeature
from rest_framework.test import APIClient
from .models import DoctorProfile
from .test_workflow import registration, evidence
from apps.community_care.models import VerificationAudit


@skipUnlessDBFeature('has_select_for_update')
class DoctorCredentialConcurrencyTests(TransactionTestCase):
    def test_profile_edit_racing_verification_cannot_leave_changed_credentials_verified(self):
        admin=get_user_model().objects.create_superuser('synthetic-race-verifier',password='synthetic-race-password')
        client=APIClient();response=client.post('/doctor/register',registration(),format='json')
        self.assertEqual(response.status_code,202,response.data)
        doctor=DoctorProfile.objects.get(email=registration()['email']);client.force_authenticate(doctor.user)
        self.assertEqual(client.post('/doctor/credentials/submit',{'expected_revision':doctor.revision,'reason':'Synthetic submission'},format='json').status_code,200)
        doctor.refresh_from_db(); revision=doctor.revision; gate=Barrier(2)
        def operation(verify):
            close_old_connections()
            try:
                api=APIClient();api.force_authenticate(admin if verify else doctor.user);gate.wait(timeout=10)
                if verify:
                    return api.post(f'/api/care/admin/doctors/{doctor.pk}/verify/',{'expected_revision':revision,
                        'reason':'Independent synthetic evidence checked','credential_review':evidence()},format='json').status_code
                return api.patch('/doctor/profile/update',{'registration_jurisdiction':'IN - changed synthetic jurisdiction'},format='json').status_code
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(operation,flag) for flag in (True,False)]
            results=[future.result(timeout=30) for future in futures]
        self.assertIn(results[0],(200,409));self.assertEqual(results[1],200)
        doctor.refresh_from_db();self.assertFalse(doctor.is_verified);self.assertEqual(doctor.verification_status,'PENDING')
        self.assertEqual(doctor.registration_jurisdiction,'IN - changed synthetic jurisdiction')
        self.assertLessEqual(VerificationAudit.objects.filter(record_id=doctor.pk,record_type='DOCTOR',action='VERIFY').count(),1)

    def test_self_profile_edit_and_report_review_follow_a_deadlock_free_lock_order(self):
        from apps.agentic_reports.test_review_integrity import review_fixture
        from apps.agentic_reports.models import DoctorReview
        patient,doctor,profile,assignment,plan=review_fixture()
        editor_locked=Event();release_editor=Event();review_connected=Event();review_pid=[]
        original_save=DoctorProfile.save
        def controlled_save(record,*args,**kwargs):
            if record.pk==doctor.pk and current_thread().name=='phase4-profile-editor':
                editor_locked.set()
                if not release_editor.wait(15):raise RuntimeError('Profile/review race fixture timed out')
            return original_save(record,*args,**kwargs)
        def edit():
            close_old_connections();current_thread().name='phase4-profile-editor'
            try:
                api=APIClient();api.force_authenticate(doctor.user)
                return api.patch('/doctor/profile/update',{'bio':'Synthetic edited professional claim'},format='json').status_code
            finally:close_old_connections()
        def review():
            close_old_connections()
            try:
                connection.ensure_connection();review_pid.append(connection.connection.get_backend_pid());review_connected.set()
                api=APIClient();api.force_authenticate(doctor.user)
                return api.post(f'/api/agentic/doctor/plans/{plan.pk}/approve/',
                    {'version':plan.version,'content_fingerprint':plan.content_fingerprint,'acknowledge_warnings':True},format='json').status_code
            finally:close_old_connections()
        with patch.object(DoctorProfile,'save',controlled_save), ThreadPoolExecutor(max_workers=2) as pool:
            editing=pool.submit(edit)
            try:
                self.assertTrue(editor_locked.wait(10));reviewing=pool.submit(review);self.assertTrue(review_connected.wait(10))
                deadline=monotonic()+10;blocked=False
                while monotonic()<deadline:
                    with connection.cursor() as cursor:
                        cursor.execute('SELECT wait_event_type FROM pg_stat_activity WHERE pid = %s',[review_pid[0]])
                        row=cursor.fetchone()
                    if row and row[0]=='Lock':blocked=True;break
                    sleep(.03)
                self.assertTrue(blocked,'Review did not reach the intended row-lock boundary')
            finally:release_editor.set()
            self.assertEqual(editing.result(timeout=20),200)
            self.assertEqual(reviewing.result(timeout=20),403)
        doctor.refresh_from_db();self.assertEqual(doctor.verification_status,'PENDING');self.assertFalse(DoctorReview.objects.exists())
