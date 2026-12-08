"""Synthetic authorized binary delivery, content integrity and failure boundaries."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from unittest.mock import patch
from pathlib import Path
import os
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as ModelValidationError
from rest_framework.test import APITestCase
from pypdf import PdfReader

from .models import AssessmentResult, DoctorAssignment, FinalReport, WellnessPlan
from .test_review_integrity import review_fixture
from .services import create_plan_revision


class ApprovedPdfTests(APITestCase):
    def setUp(self):
        self.patient, self.doctor, self.profile, self.assignment, self.plan = review_fixture()

    def approve(self):
        self.client.force_authenticate(self.doctor.user)
        response = self.client.post(f'/api/agentic/doctor/plans/{self.plan.pk}/approve/',
            {'version':self.plan.version, 'content_fingerprint':self.plan.content_fingerprint,
             'acknowledge_warnings':True}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.plan.refresh_from_db()
        self.client.force_authenticate(self.patient)

    def pdf(self, **query):
        return self.client.get(f'/api/agentic/plans/{self.plan.pk}/report/', query, HTTP_ACCEPT='application/pdf')

    def assertDenied(self, response, status):
        self.assertEqual(response.status_code, status, getattr(response,'data',None))
        self.assertTrue(response['Content-Type'].startswith('application/json'))
        self.assertNotIn(b'%PDF-', response.content)
        self.assertNotIn(b'Synthetic Patient', response.content)

    def test_actual_pdf_and_secure_bound_headers(self):
        self.approve();response=self.pdf(version=1, content_fingerprint=self.plan.content_fingerprint)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'],'application/pdf')
        self.assertIn('attachment;',response['Content-Disposition'])
        self.assertIn('Approved-Plan',response['Content-Disposition'])
        self.assertIn('no-store',response['Cache-Control'])
        self.assertEqual(response['X-Content-Type-Options'],'nosniff')
        self.assertEqual(response['X-Report-Version'],'1')
        self.assertEqual(response['X-Report-Content-SHA256'], self.plan.content_fingerprint)
        self.assertEqual(response['X-Report-PDF-SHA256'],sha256(response.content).hexdigest())
        if os.getenv('PHASE1_ROOT'):
            (Path(os.environ['PHASE1_ROOT'])/'approved-synthetic.pdf').write_bytes(response.content)
        pages=PdfReader(BytesIO(response.content)).pages
        texts=[p.extract_text() for p in pages]
        self.assertGreaterEqual(len(pages),9)
        self.assertTrue(all('DOCTOR-APPROVED | Report version 1' in text for text in texts))
        self.assertIn('Synthetic Patient',texts[0]);self.assertIn(self.doctor.full_name,texts[0])
        self.assertIn(self.plan.content_fingerprint, texts[0].replace('\n',''))
        self.assertNotIn('NOT DOCTOR REVIEWED','\n'.join(texts))
        self.assertNotIn('Pending - AI-generated draft','\n'.join(texts))

    def test_default_is_pdf_and_json_metadata_is_explicit(self):
        self.approve();url=f'/api/agentic/plans/{self.plan.pk}/report/'
        self.assertEqual(self.client.get(url)['Content-Type'],'application/pdf')
        metadata=self.client.get(url, HTTP_ACCEPT='application/json')
        self.assertEqual(metadata.status_code,200,metadata.data)
        self.assertEqual(metadata.data['wellness_plan_id'],self.plan.pk)
        self.assertEqual(metadata.data['report_metadata']['plan_id'],self.plan.pk)
        self.assertEqual(metadata.data['report_metadata']['lineage_id'],str(self.plan.lineage_id))
        self.assertTrue(metadata.data['report_reference'].endswith('/report/'))
        self.assertEqual(metadata.data['pdf_sha256'],FinalReport.objects.get().pdf_sha256)
        self.assertEqual(self.client.get(url+'?format=json').data['id'],metadata.data['id'])

    def test_unauthenticated_even_with_pdf_accept(self):
        self.approve();self.client.force_authenticate(None);self.assertDenied(self.pdf(),401)

    def test_other_patient_cannot_read_cached_pdf_or_metadata(self):
        self.approve();self.assertEqual(self.pdf().status_code,200)
        other=get_user_model().objects.create_user(username='pdf-synthetic-other')
        self.client.force_authenticate(other)
        self.assertDenied(self.pdf(),404)
        self.assertDenied(self.client.get(f'/api/agentic/plans/{self.plan.pk}/report/?format=json'),404)

    def test_unassigned_staff_cannot_download(self):
        self.approve();other=get_user_model().objects.create_user(username='pdf-staff',is_staff=True)
        self.client.force_authenticate(other);self.assertDenied(self.pdf(),404)

    def test_assigned_verified_doctor_can_download(self):
        self.approve();self.client.force_authenticate(self.doctor.user)
        self.assertEqual(self.pdf().status_code,200)

    def test_other_verified_doctor_cannot_read_pdf_or_metadata(self):
        from apps.doctors.models import DoctorProfile
        self.approve()
        account=get_user_model().objects.create_user(username='pdf-other-verified-doctor')
        DoctorProfile.objects.create(user=account,full_name='Synthetic Unassigned Doctor',phone='9000000003',
            email='pdf-other@example.invalid',bams_registration_number='PDF-UNASSIGNED',specialization='Ayurveda',
            experience=2,clinic_name='Synthetic',consultation_fee=0,is_verified=True)
        self.client.force_authenticate(account)
        self.assertDenied(self.pdf(),404)
        self.assertDenied(self.client.get(f'/api/agentic/plans/{self.plan.pk}/report/?format=json'),404)

    def test_unverified_doctor_cannot_download(self):
        self.approve();self.doctor.is_verified=False;self.doctor.save(update_fields=['is_verified'])
        self.client.force_authenticate(get_user_model().objects.get(pk=self.doctor.user_id))
        self.assertDenied(self.pdf(),404)

    def test_pending_report_is_not_pdf(self):
        self.client.force_authenticate(self.patient);self.assertDenied(self.pdf(),409)
        self.assertFalse(FinalReport.objects.exists())

    def test_rejected_report_is_not_pdf(self):
        self.client.force_authenticate(self.doctor.user)
        response=self.client.post(f'/api/agentic/doctor/plans/{self.plan.pk}/reject/',
            {'version':1,'content_fingerprint':self.plan.content_fingerprint},format='json')
        self.assertEqual(response.status_code,200)
        self.client.force_authenticate(self.patient);self.assertDenied(self.pdf(),409)

    def revision(self):
        return create_plan_revision(parent_plan=self.plan,doctor=self.doctor,expected_version=1,
            expected_content_fingerprint=self.plan.content_fingerprint,feedback='Synthetic correction')

    def test_superseded_approved_report_is_blocked_even_if_cached(self):
        self.approve();self.assertEqual(self.pdf().status_code,200)
        self.revision();self.assertDenied(self.pdf(),409)

    def test_profile_change_blocks_existing_artifact(self):
        self.approve();self.assertEqual(self.pdf().status_code,200)
        self.profile.allergies=['peanut'];self.profile.save()
        self.assertDenied(self.pdf(),409)

    def test_new_assessment_blocks_pdf(self):
        self.approve();assessment=self.plan.assessment
        AssessmentResult.objects.create(user=self.patient,prakriti_result=assessment.prakriti_result,
            vikriti_result=assessment.vikriti_result,agni_result=assessment.agni_result)
        self.assertDenied(self.pdf(),409)

    def test_revoked_assignment_blocks_patient_and_doctor(self):
        self.approve();self.assertEqual(self.pdf().status_code,200)
        DoctorAssignment.objects.filter(pk=self.assignment.pk).update(active=False)
        self.assertDenied(self.pdf(),409)
        self.client.force_authenticate(self.doctor.user);self.assertDenied(self.pdf(),404)

    def test_bulk_content_tampering_never_returns_cached_approved_bytes(self):
        self.approve();self.assertEqual(self.pdf().status_code,200)
        WellnessPlan.objects.filter(pk=self.plan.pk).update(lifestyle_plan={'tampered':True})
        self.assertDenied(self.pdf(),409)

    def test_cached_artifact_is_byte_identical_without_rerender(self):
        self.approve();first=self.pdf()
        with patch('apps.agentic_reports.draft_pdf.render_plan_pdf',side_effect=AssertionError('Must not rerender')):
            second=self.pdf()
        self.assertEqual(second.status_code,200)
        self.assertEqual(first.content,second.content);self.assertEqual(FinalReport.objects.count(),1)

    def test_corrupt_pdf_record_is_rejected_without_regenerating(self):
        self.approve();self.pdf()
        FinalReport.objects.all().update(pdf_content=b'%PDF-1.4\nchanged\n%%EOF')
        self.assertDenied(self.pdf(),409)

    def test_cached_metadata_cannot_be_swapped(self):
        self.approve();self.pdf();FinalReport.objects.all().update(report_metadata={'version':2})
        self.assertDenied(self.pdf(),409)

    def test_ordinary_artifact_edits_are_rejected(self):
        self.approve();self.pdf();record=FinalReport.objects.get();record.pdf_content=b'changed'
        with self.assertRaises(ModelValidationError):record.save()

    def test_incomplete_or_malformed_preconditions_and_identifiers(self):
        self.approve()
        for data in ({'version':1},{'content_fingerprint':'0'*64},{'version':'bad','content_fingerprint':'x'},
                     {'version':0,'content_fingerprint':'0'*64}):
            self.assertDenied(self.pdf(**data),400)
        self.assertDenied(self.pdf(version=2,content_fingerprint=self.plan.content_fingerprint),409)
        self.assertDenied(self.pdf(version=1,content_fingerprint='0'*64),409)
        for pk in ('missing','-1','999999999999999999999999'):
            response=self.client.get(f'/api/agentic/plans/{pk}/report/',HTTP_ACCEPT='application/pdf')
            self.assertEqual(response.status_code,404)
            self.assertNotIn(b'%PDF-',response.content)

    def test_profile_changes_during_render_discard_output(self):
        self.approve()
        from .draft_pdf import render_plan_pdf
        def render(snapshot,**kwargs):
            self.profile.allergies=['peanut'];self.profile.save()
            return render_plan_pdf(snapshot,**kwargs)
        with patch('apps.agentic_reports.draft_pdf.render_plan_pdf',side_effect=render):
            self.assertDenied(self.pdf(),409)
        self.assertFalse(FinalReport.objects.exists())

    def test_revision_during_render_discards_the_old_pdf(self):
        self.approve()
        from .draft_pdf import render_plan_pdf
        def render(snapshot,**kwargs):
            self.revision()
            return render_plan_pdf(snapshot,**kwargs)
        with patch('apps.agentic_reports.draft_pdf.render_plan_pdf',side_effect=render):
            self.assertDenied(self.pdf(),409)
        self.assertFalse(FinalReport.objects.exists())

    def test_render_failure_returns_generic_json(self):
        self.approve()
        with patch('apps.agentic_reports.draft_pdf.render_plan_pdf',side_effect=ValueError('private fixture text')):
            response=self.pdf();self.assertDenied(response,409)
        self.assertNotIn(b'private fixture text',response.content)

    def test_approved_instructions_and_escaped_text_survive(self):
        from .review_integrity import report_fingerprint
        diet=deepcopy(self.plan.diet_plan)
        diet['days'][0]['meals'][0]['foods'][0]['notes']='Synthetic <reviewed> instruction & reminder'
        self.plan.diet_plan=diet;self.plan.content_fingerprint=report_fingerprint(self.plan);self.plan.save()
        self.approve();response=self.pdf();self.assertEqual(response.status_code,200)
        text='\n'.join(p.extract_text() for p in PdfReader(BytesIO(response.content)).pages)
        self.assertIn('Synthetic <reviewed> instruction & reminder',text)

    def test_expired_jwt_is_rejected_and_refresh_recovers_download(self):
        from apps.authentication.sessions import SessionRefreshToken as RefreshToken
        from django.utils import timezone
        self.approve();refresh=RefreshToken.for_user(self.patient)
        access=refresh.access_token
        access.set_exp(from_time=timezone.now()-timedelta(minutes=5),lifetime=timedelta(seconds=1))
        self.client.force_authenticate(None)
        self.client.credentials(HTTP_AUTHORIZATION='Bearer '+str(access))
        self.assertDenied(self.pdf(),401)
        self.client.credentials()
        renewed=self.client.post('/api/auth/token/refresh/',{'refresh':str(refresh)},format='json')
        self.assertEqual(renewed.status_code,200,renewed.data)
        self.client.credentials(HTTP_AUTHORIZATION='Bearer '+renewed.data['access'])
        self.assertEqual(self.pdf().status_code,200)
