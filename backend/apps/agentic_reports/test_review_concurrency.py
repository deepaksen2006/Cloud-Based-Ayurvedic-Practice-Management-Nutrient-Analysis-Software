"""Real PostgreSQL transactions; never silently substitute SQLite lock behavior."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

from django.contrib.auth import get_user_model
from django.db import close_old_connections, connection, transaction
from django.test import TransactionTestCase
from rest_framework.test import APIClient
from unittest import skipUnless

from .models import DoctorReview, WellnessPlan
from .review_integrity import approval_is_current
from .test_review_integrity import review_fixture


@skipUnless(connection.vendor == 'postgresql', 'Review concurrency requires isolated PostgreSQL')
class ReviewConcurrencyTests(TransactionTestCase):
    def setUp(self):
        if not connection.settings_dict['NAME'].startswith('test_booking_'):
            raise RuntimeError('Review concurrency requires an explicitly isolated test_booking_* database')
        self.patient, self.doctor, self.profile, self.assignment, self.plan = review_fixture()

    def worker(self, action, barrier):
        close_old_connections()
        try:
            client = APIClient()
            client.force_authenticate(get_user_model().objects.get(pk=self.doctor.user_id))
            data = {'version': self.plan.version, 'content_fingerprint': self.plan.content_fingerprint,
                    'acknowledge_warnings': True, 'feedback':'Synthetic concurrent review'}
            barrier.wait(timeout=10)
            response = client.post(f'/api/agentic/doctor/plans/{self.plan.pk}/{action}/', data, format='json')
            return response.status_code
        finally:
            close_old_connections()

    def race(self, left, right):
        barrier = Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self.worker, action, barrier) for action in (left, right)]
            return [f.result(timeout=25) for f in futures]

    def test_duplicate_approvals_commit_one_decision(self):
        self.assertEqual(sorted(self.race('approve', 'approve')), [200, 409])
        self.assertEqual(DoctorReview.objects.count(), 1)
        self.plan.refresh_from_db();self.assertTrue(approval_is_current(self.plan))

    def test_duplicate_revisions_create_one_child(self):
        self.assertEqual(sorted(self.race('request-changes', 'request-changes')), [201, 409])
        self.assertEqual(WellnessPlan.objects.filter(parent_plan=self.plan).count(), 1)
        self.assertEqual(DoctorReview.objects.count(), 1)
        child = WellnessPlan.objects.get(parent_plan=self.plan)
        self.assertEqual((child.assignment_id, child.agent_run_id, child.version),
                         (self.assignment.pk, self.plan.agent_run_id, 2))

    def test_approval_and_rejection_cannot_both_commit(self):
        self.assertEqual(sorted(self.race('approve', 'reject')), [200, 409])
        review = DoctorReview.objects.get()
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.doctor_status, review.decision)
        self.assertEqual(approval_is_current(self.plan), review.decision == 'APPROVED')

    def test_approval_and_revision_have_serializable_history(self):
        statuses = self.race('approve', 'request-changes')
        self.assertIn(statuses, ([200,201], [409,201]))
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.doctor_status, 'CHANGES_REQUESTED')
        self.assertFalse(approval_is_current(self.plan))
        self.assertEqual(WellnessPlan.objects.filter(parent_plan=self.plan).count(), 1)
        decisions = list(DoctorReview.objects.order_by('pk').values_list('decision', flat=True))
        self.assertIn(decisions, (['CHANGES_REQUESTED'], ['APPROVED','CHANGES_REQUESTED']))

    def test_profile_update_and_approval_do_not_publish_stale_approval(self):
        barrier = Barrier(2)
        def profile_change():
            close_old_connections()
            try:
                client = APIClient();client.force_authenticate(get_user_model().objects.get(pk=self.patient.pk))
                barrier.wait(timeout=10)
                return client.patch('/api/profile/', {'allergies':['peanut']}, format='json').status_code
            finally:
                close_old_connections()
        with ThreadPoolExecutor(max_workers=2) as pool:
            review = pool.submit(self.worker, 'approve', barrier)
            changed = pool.submit(profile_change)
            self.assertIn(review.result(timeout=25), (200,409))
            self.assertEqual(changed.result(timeout=25), 200)
        self.plan.refresh_from_db()
        self.assertFalse(approval_is_current(self.plan))

    def test_patient_lock_really_blocks_review_until_release(self):
        started = Event(); finished = Event()
        def review():
            barrier = Barrier(1)
            started.set()
            try:
                return self.worker('approve', barrier)
            finally:
                finished.set()
        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic():
                get_user_model().objects.select_for_update().get(pk=self.patient.pk)
                future = pool.submit(review)
                self.assertTrue(started.wait(5))
                self.assertFalse(finished.wait(.25), 'Review bypassed the held patient lock')
            self.assertEqual(future.result(timeout=25), 200)
        self.assertEqual(DoctorReview.objects.count(), 1)
