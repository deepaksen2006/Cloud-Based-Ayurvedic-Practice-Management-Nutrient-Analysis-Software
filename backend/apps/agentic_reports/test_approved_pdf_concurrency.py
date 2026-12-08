"""Real PostgreSQL race tests: download/revision and concurrent first render."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier,Event
from unittest import skipUnless
from unittest.mock import patch
from django.db import connection,close_old_connections
from django.test import TransactionTestCase
from rest_framework.test import APIClient
from django.contrib.auth import get_user_model
from .test_review_integrity import review_fixture
from .models import FinalReport,WellnessPlan


@skipUnless(connection.vendor=='postgresql','Approved PDF races require isolated PostgreSQL')
class ApprovedPdfConcurrencyTests(TransactionTestCase):
    def setUp(self):
        if not connection.settings_dict['NAME'].startswith('test_booking_'):
            raise RuntimeError('Use an isolated test_booking_* database')
        self.patient,self.doctor,self.profile,self.assignment,self.plan=review_fixture()
        self.client=APIClient();self.client.force_authenticate(self.doctor.user)
        response=self.client.post(f'/api/agentic/doctor/plans/{self.plan.pk}/approve/',
            {'version':1,'content_fingerprint':self.plan.content_fingerprint,'acknowledge_warnings':True},format='json')
        self.assertEqual(response.status_code,200,response.data)

    def download(self,barrier=None):
        close_old_connections()
        try:
            client=APIClient();client.force_authenticate(get_user_model().objects.get(pk=self.patient.pk))
            if barrier:barrier.wait(timeout=10)
            response=client.get(f'/api/agentic/plans/{self.plan.pk}/report/',HTTP_ACCEPT='application/pdf')
            return response.status_code,response.content,response.get('X-Report-Content-SHA256')
        finally:close_old_connections()

    def revise(self,barrier=None):
        close_old_connections()
        try:
            client=APIClient();client.force_authenticate(get_user_model().objects.get(pk=self.doctor.user_id))
            if barrier:barrier.wait(timeout=10)
            return client.post(f'/api/agentic/doctor/plans/{self.plan.pk}/request-changes/',
                {'version':1,'content_fingerprint':self.plan.content_fingerprint,'feedback':'Synthetic parallel correction'},format='json').status_code
        finally:close_old_connections()

    def test_real_revision_commits_between_capture_and_publish(self):
        from .draft_pdf import render_plan_pdf
        captured=Event();release=Event()
        def blocked(snapshot,**kwargs):
            captured.set()
            if not release.wait(15):raise RuntimeError('Test render release deadline')
            return render_plan_pdf(snapshot,**kwargs)
        with patch('apps.agentic_reports.draft_pdf.render_plan_pdf',side_effect=blocked):
            with ThreadPoolExecutor(max_workers=1) as pool:
                future=pool.submit(self.download)
                try:
                    self.assertTrue(captured.wait(10));self.assertEqual(self.revise(),201)
                finally:release.set()
                status,data,_=future.result(timeout=25)
        self.assertEqual(status,409);self.assertNotIn(b'%PDF-',data)
        self.assertFalse(FinalReport.objects.exists())

    def test_cached_download_and_revision_linearize_without_mixed_versions(self):
        status,data,fingerprint=self.download();self.assertEqual(status,200)
        barrier=Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            download=pool.submit(self.download,barrier);revision=pool.submit(self.revise,barrier)
            result=download.result(timeout=25);self.assertEqual(revision.result(timeout=25),201)
        self.assertIn(result[0],(200,409))
        if result[0]==200:self.assertEqual(result[1:],(data,fingerprint))
        else:self.assertNotIn(b'%PDF-',result[1])
        self.assertEqual(self.download()[0],409)
        self.assertEqual(WellnessPlan.objects.filter(parent_plan=self.plan).count(),1)

    def test_two_first_downloads_publish_one_immutable_artifact(self):
        from .draft_pdf import render_plan_pdf
        barrier=Barrier(2)
        def render(snapshot,**kwargs):
            barrier.wait(timeout=10)
            return render_plan_pdf(snapshot,**kwargs)
        with patch('apps.agentic_reports.draft_pdf.render_plan_pdf',side_effect=render):
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures=[pool.submit(self.download) for _ in range(2)]
                results=[f.result(timeout=30) for f in futures]
        self.assertEqual([r[0] for r in results],[200,200])
        self.assertEqual(results[0][1:],results[1][1:])
        self.assertEqual(FinalReport.objects.count(),1)
