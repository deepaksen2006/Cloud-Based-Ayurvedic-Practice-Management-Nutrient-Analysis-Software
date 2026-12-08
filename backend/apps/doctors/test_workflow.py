"""Phase 4 synthetic identity, private credentials and assigned workspace tests."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase
from apps.authentication.sessions import SessionRefreshToken as RefreshToken
from reportlab.pdfgen import canvas

from .models import DoctorProfile
from apps.community_care.models import VerificationAudit
from apps.agentic_reports.test_review_integrity import review_fixture
from apps.agentic_reports.models import DoctorReview, WellnessPlan


def registration(**changes):
    return dict(full_name='Synthetic Workflow Doctor', phone='9000000021', email='phase4-doctor@example.invalid',
        password='Synthetic-Credential-927!x', bams_registration_number='TEST-COUNCIL-421',
        registration_council='Synthetic issuing council', registration_jurisdiction='IN - synthetic jurisdiction',
        qualifications=['Synthetic BAMS qualification'], specialization='Ayurveda', experience=4,
        clinic_name='Synthetic clinic', consultation_fee='0.00', bio='Synthetic test credentials only.', **changes)


def evidence():
    return dict(evidence_references=['https://council.example.invalid/controlled-fixture-421'],
        registration_checked=True, qualifications_checked=True, profile_claims_checked=True, affiliations_checked=True)


def credential_pdf():
    buffer=BytesIO(); pdf=canvas.Canvas(buffer); pdf.drawString(50,700,'SYNTHETIC credential fixture. Not a real qualification.'); pdf.save()
    return buffer.getvalue()


class DoctorIdentityTests(APITestCase):
    def setUp(self):
        self.temp=TemporaryDirectory(prefix='vedamrit-doctor-test-'); self.addCleanup(self.temp.cleanup)
        self.settings_override=override_settings(DOCTOR_CREDENTIAL_PRIVATE_ROOT=str(Path(self.temp.name)/'private'),
            MEDIA_ROOT=Path(self.temp.name)/'public')
        self.settings_override.enable(); self.addCleanup(self.settings_override.disable)
        self.verifier=get_user_model().objects.create_user('synthetic-verifier')
        self.verifier.user_permissions.add(Permission.objects.get(codename='verify_directory'))
        self.patient=get_user_model().objects.create_user('synthetic-other-patient')
        self.staff=get_user_model().objects.create_user('synthetic-staff',is_staff=True)

    def create_doctor(self):
        response=self.client.post('/doctor/register',registration(),format='json')
        self.assertEqual(response.status_code,202,response.data)
        self.doctor=DoctorProfile.objects.get(email=registration()['email'])
        self.client.force_authenticate(self.doctor.user)
        return response

    def submit(self):
        self.doctor.refresh_from_db()
        return self.client.post('/doctor/credentials/submit',{'expected_revision':self.doctor.revision,'reason':'Synthetic independent evidence review requested.'},format='json')

    def verify(self,actor=None,review=None):
        self.client.force_authenticate(actor or self.verifier); self.doctor.refresh_from_db()
        return self.client.post(f'/api/care/admin/doctors/{self.doctor.pk}/verify/',
            {'expected_revision':self.doctor.revision,'reason':'Independent synthetic credential check.',
             'credential_review':evidence() if review is None else review},format='json')

    def upload(self,data=None,**extra):
        self.doctor.refresh_from_db()
        return self.client.patch('/doctor/profile/update',{'expected_revision':self.doctor.revision,
            'degree_certificate':SimpleUploadedFile('untrusted-name.pdf',data if data is not None else credential_pdf(),'application/pdf'),**extra},format='multipart')

    def test_registration_is_draft_and_format_never_grants_verification(self):
        response=self.create_doctor()
        self.assertEqual(response.status_code,202);self.assertEqual(set(response.data),{'message'})
        profile=self.client.get('/doctor/profile').data
        self.assertEqual(profile['verification_status'],'DRAFT')
        self.assertFalse(profile['is_verified']);self.assertFalse(profile['review_access'])
        self.assertNotIn('degree_certificate',profile)
        self.assertEqual(self.client.get('/api/agentic/doctor/reports/').status_code,403)
        self.assertEqual(self.client.put('/doctor/status',{'is_online':True},format='json').status_code,403)

    def test_missing_council_jurisdiction_and_qualifications_are_rejected(self):
        for name in ('registration_council','registration_jurisdiction','qualifications'):
            data=registration(); data.pop(name)
            response=self.client.post('/doctor/register',data,format='json')
            self.assertEqual(response.status_code,400); self.assertIn(name,response.data)
        self.assertFalse(DoctorProfile.objects.exists())

    def test_invalid_registration_phone_fee_password_and_claimed_verification_rejected(self):
        for key,value in [('bams_registration_number','invalid'),('phone','xxx'),('consultation_fee','-1'),
                          ('password','12345678'),('is_verified',True),('verification_status','VERIFIED')]:
            data=registration(); data[key]=value
            self.assertEqual(self.client.post('/doctor/register',data,format='json').status_code,400,key)
        self.assertFalse(DoctorProfile.objects.exists())

    def test_duplicate_registration_does_not_create_account(self):
        self.create_doctor(); count=get_user_model().objects.count(); self.client.force_authenticate(None)
        data=registration(); data.update(email='another@example.invalid',phone='9000000022',bams_registration_number='test-council-421')
        self.assertEqual(self.client.post('/doctor/register',data,format='json').status_code,202)
        self.assertEqual(get_user_model().objects.count(),count)

    def test_case_insensitive_email_and_phone_login_pending_and_bad_password(self):
        self.create_doctor(); self.client.force_authenticate(None)
        for identifier in ('PHASE4-DOCTOR@EXAMPLE.INVALID','9000000021'):
            result=self.client.post('/doctor/login',{'identifier':identifier,'password':registration()['password']},format='json')
            self.assertEqual(result.status_code,200,result.data); self.assertTrue(result.data['access'])
        self.assertEqual(self.client.post('/doctor/login',{'identifier':registration()['email'],'password':'wrong'},format='json').status_code,400)

    def test_patient_account_cannot_login_as_doctor(self):
        self.patient.set_password('Synthetic-Credential-927!x'); self.patient.email='patient@example.invalid'; self.patient.save()
        self.assertEqual(self.client.post('/doctor/login',{'identifier':self.patient.email,'password':'Synthetic-Credential-927!x'},format='json').status_code,400)

    def test_unauthenticated_and_patient_profile_access_denied(self):
        self.assertEqual(self.client.get('/doctor/profile').status_code,401)
        self.client.force_authenticate(self.patient)
        self.assertEqual(self.client.get('/doctor/profile').status_code,403)
        self.assertEqual(self.client.post('/doctor/credentials/submit',{},format='json').status_code,403)

    def test_independent_authorized_verification_requires_evidence_and_audits_snapshot(self):
        self.create_doctor(); self.assertEqual(self.upload().status_code,200)
        self.assertEqual(self.submit().status_code,200)
        for actor in (self.doctor.user,self.staff,self.patient):
            self.assertEqual(self.verify(actor).status_code,403)
        self.assertEqual(self.verify(review={}).status_code,400)
        self.assertEqual(self.verify().status_code,200)
        self.doctor.refresh_from_db(); self.assertTrue(self.doctor.is_verified)
        audit=VerificationAudit.objects.get(record_type='DOCTOR',record_id=self.doctor.pk,action='VERIFY')
        self.assertEqual(audit.actor_id,self.verifier.pk)
        self.assertEqual(audit.details['credential_review']['credential_sha256'],self.doctor.credential_sha256)
        self.assertEqual(audit.details['credential_review']['registration_jurisdiction'],self.doctor.registration_jurisdiction)

    def test_verifier_cannot_verify_own_credentials(self):
        self.create_doctor(); self.submit()
        self.doctor.user.user_permissions.add(Permission.objects.get(codename='verify_directory'))
        self.assertEqual(self.verify(self.doctor.user).status_code,403)

    def test_rejected_can_resubmit_suspended_cannot_self_reopen(self):
        self.create_doctor(); self.submit(); self.client.force_authenticate(self.verifier); self.doctor.refresh_from_db()
        base=f'/api/care/admin/doctors/{self.doctor.pk}'
        result=self.client.post(base+'/reject/',{'expected_revision':self.doctor.revision,'reason':'Synthetic evidence incomplete.'},format='json')
        self.assertEqual(result.status_code,200)
        self.client.force_authenticate(self.doctor.user); self.assertEqual(self.submit().status_code,200)
        self.verify(); self.doctor.refresh_from_db()
        self.assertEqual(self.client.post(base+'/suspend/',{'expected_revision':self.doctor.revision,'reason':'Synthetic suspension.'},format='json').status_code,200)
        self.client.force_authenticate(self.doctor.user)
        self.assertEqual(self.submit().status_code,409)
        self.assertEqual(self.client.patch('/doctor/profile/update',{'bio':'Corrected synthetic biography'},format='json').status_code,200)
        self.doctor.refresh_from_db(); self.assertEqual(self.doctor.verification_status,'SUSPENDED')

    def test_profile_and_credential_edits_invalidate_verification_and_stale_revision_conflicts(self):
        self.create_doctor(); self.submit(); self.verify(); self.client.force_authenticate(self.doctor.user)
        self.doctor.refresh_from_db(); before=self.doctor.revision
        response=self.client.patch('/doctor/profile/update',{'expected_revision':before,'registration_jurisdiction':'IN - corrected synthetic jurisdiction'},format='json')
        self.assertEqual(response.status_code,200); self.assertEqual(response.data['verification_status'],'PENDING')
        self.assertEqual(self.client.patch('/doctor/profile/update',{'expected_revision':before,'bio':'Stale edit'},format='json').status_code,409)
        self.verify(); self.client.force_authenticate(self.doctor.user)
        self.assertEqual(self.upload().data['verification_status'],'PENDING')

    def test_owner_cannot_patch_verification_or_online_flags(self):
        self.create_doctor()
        for field,value in [('is_verified',True),('verification_status','VERIFIED'),('is_active',True),('is_online',True),('credential_sha256','a'*64)]:
            self.assertEqual(self.client.patch('/doctor/profile/update',{field:value},format='json').status_code,400)

    def test_private_certificate_download_owner_and_verifier_only_with_hash(self):
        from hashlib import sha256
        from .credentials import DoctorCredentialStorage
        self.assertEqual(DoctorCredentialStorage().generate_filename('credentials\\'+'a'*32+'.pdf'),'credentials/'+'a'*32+'.pdf')
        self.create_doctor(); raw=credential_pdf(); self.assertEqual(self.upload(raw).status_code,200)
        self.doctor.refresh_from_db(); self.assertEqual(self.doctor.credential_sha256,sha256(raw).hexdigest())
        self.assertTrue(Path(self.doctor.degree_certificate.path).is_relative_to(Path(self.temp.name)/'private'))
        url=f'/api/doctors/{self.doctor.pk}/credential/'
        for actor in (self.doctor.user,self.verifier):
            self.client.force_authenticate(actor); result=self.client.get(url)
            self.assertEqual(result.status_code,200); self.assertEqual(result.content,raw)
            self.assertEqual(result['Content-Type'],'application/pdf'); self.assertIn('no-store',result['Cache-Control'])
            self.assertEqual(result['X-Content-Type-Options'],'nosniff')
        for actor in (self.patient,self.staff):
            self.client.force_authenticate(actor); self.assertEqual(self.client.get(url).status_code,404)
        self.client.force_authenticate(None); self.assertEqual(self.client.get(url).status_code,401)

    def test_unreadable_oversized_encrypted_active_and_unsupported_uploads_rejected(self):
        from pypdf import PdfWriter
        self.create_doctor()
        writer=PdfWriter(); writer.add_blank_page(100,100); writer.encrypt('synthetic'); encrypted=BytesIO(); writer.write(encrypted)
        active=PdfWriter(); active.add_blank_page(100,100); active.add_js('app.alert("synthetic")'); active_data=BytesIO(); active.write(active_data)
        for data in (b'%PDF-fake\n%%EOF',b'x'*(5*1024*1024+1),b'<svg/>',encrypted.getvalue(),active_data.getvalue()):
            self.assertEqual(self.upload(data).status_code,400)
        self.doctor.refresh_from_db(); self.assertFalse(self.doctor.degree_certificate)

    def test_private_image_upload_sniffs_content_and_rejects_tampered_download(self):
        from PIL import Image
        self.create_doctor(); buf=BytesIO(); Image.new('RGB',(10,10),'white').save(buf,format='PNG')
        self.assertEqual(self.upload(buf.getvalue()).status_code,200)
        self.doctor.refresh_from_db(); self.assertTrue(self.doctor.degree_certificate.name.endswith('.png'))
        Path(self.doctor.degree_certificate.path).write_bytes(b'tampered synthetic file')
        self.assertEqual(self.client.get(f'/api/doctors/{self.doctor.pk}/credential/').status_code,409)

    def test_legacy_certificate_never_becomes_public_or_a_private_url(self):
        self.create_doctor(); DoctorProfile.objects.filter(pk=self.doctor.pk).update(degree_certificate='doctor_certificates/legacy.pdf')
        self.assertEqual(self.client.get(f'/api/doctors/{self.doctor.pk}/credential/').status_code,404)
        response=self.client.get('/doctor/profile'); self.assertFalse(response.data['credential_available'])
        self.assertNotIn('doctor_certificates',str(response.data))
        public=Path(self.temp.name)/'public/doctor_certificates'; public.mkdir(parents=True); (public/'legacy.pdf').write_bytes(credential_pdf())
        self.client.force_authenticate(None); self.assertEqual(self.client.get('/media/doctor_certificates/legacy.pdf').status_code,404)

    def test_expired_jwt_profile_then_refresh(self):
        from datetime import timedelta
        self.create_doctor(); self.client.force_authenticate(None)
        refresh=RefreshToken.for_user(self.doctor.user); expired=refresh.access_token; expired.set_exp(lifetime=timedelta(seconds=-30))
        self.client.credentials(HTTP_AUTHORIZATION='Bearer '+str(expired)); self.assertEqual(self.client.get('/doctor/profile').status_code,401)
        self.client.credentials(); result=self.client.post('/api/auth/token/refresh/',{'refresh':str(refresh)},format='json')
        self.assertEqual(result.status_code,200)
        self.client.credentials(HTTP_AUTHORIZATION='Bearer '+result.data['access']); self.assertEqual(self.client.get('/doctor/profile').status_code,200)

    def test_missing_or_public_storage_configuration_fails_closed(self):
        self.create_doctor()
        for root in ('', str(Path(self.temp.name)/'public/credentials')):
            with override_settings(DOCTOR_CREDENTIAL_PRIVATE_ROOT=root):
                response=self.upload()
                self.assertEqual(response.status_code,503)
                self.assertNotIn(self.temp.name,str(response.data))

    def test_registered_doctor_identity_assignment_revision_and_patient_pdf_form_one_api_journey(self):
        from uuid import uuid4
        from unittest.mock import patch
        from apps.agentic_reports.tests import sample_payload, successful_agent_response
        self.create_doctor();self.assertEqual(self.upload().status_code,200);self.assertEqual(self.submit().status_code,200)
        self.assertEqual(self.verify().status_code,200)
        self.client.force_authenticate(None);self.client.credentials()
        doctor_login=self.client.post('/doctor/login',{'identifier':registration()['email'],'password':registration()['password']},format='json')
        self.assertEqual(doctor_login.status_code,200);doctor_access=doctor_login.data['access']
        patient_credentials={'identifier':'phase4-api-patient@example.invalid','password':'Synthetic-Patient-9417!x'}
        self.assertEqual(self.client.post('/api/auth/register/',patient_credentials,format='json').status_code,202)
        patient_login=self.client.post('/api/auth/login/',patient_credentials,format='json')
        self.assertEqual(patient_login.status_code,200);patient_access=patient_login.data['access']
        self.client.credentials(HTTP_AUTHORIZATION='Bearer '+patient_access)
        saved=self.client.put('/api/profile/',{'name':'Phase Four Synthetic API Patient','age':34,'gender':'female',
            'height_cm':'164','weight_kg':'58','dietary_preference':'vegetarian','goal':'general wellness','activity_level':'moderate',
            'allergies':[],'food_intolerances':[],'foods_to_avoid':[],'health_conditions':[],'current_medicines':[],
            'medicine_allergies':[],'medication_restrictions':[],'doctor_restrictions':[],'pregnancy_information':'not_pregnant'},format='json')
        self.assertEqual(saved.status_code,200,saved.data)
        assessment=self.client.post('/api/agentic/assessments/',{'assessment_profile':sample_payload()['assessment'],'submission_id':str(uuid4())},format='json')
        self.assertEqual(assessment.status_code,201,assessment.data)
        with patch('apps.agentic_reports.services.generate_personalized_plan',return_value=successful_agent_response()):
            generated=self.client.post('/api/agentic/plans/',{'assessment_id':assessment.data['id'],
                'assessment_version':assessment.data['assessment_version'],'profile_version':saved.data['profile_version'],
                'generation_id':str(uuid4()),'plan_days':7},format='json')
        self.assertEqual(generated.status_code,201,generated.data);plan_id=generated.data['id']
        self.client.credentials(HTTP_AUTHORIZATION='Bearer '+doctor_access)
        self.assertEqual(self.client.get(f'/api/agentic/doctor/plans/{plan_id}/').status_code,404)
        self.verifier.is_staff=True;self.verifier.save(update_fields=['is_staff']);self.client.force_authenticate(self.verifier)
        assigned=self.client.post('/api/agentic/doctor/assignments/',{'patient_profile':saved.data['id'],'doctor':self.doctor.pk},format='json')
        self.assertEqual(assigned.status_code,201,assigned.data)
        self.client.force_authenticate(None);self.client.credentials(HTTP_AUTHORIZATION='Bearer '+doctor_access)
        self.assertEqual(self.client.get('/api/agentic/doctor/reports/?status=PENDING').data['count'],1)
        reviewed=self.client.get(f'/api/agentic/doctor/plans/{plan_id}/').data
        edited=deepcopy(reviewed['diet_plan']);edited['doctor_instructions']=['Synthetic correction in this API journey.']
        revision=self.client.post(f'/api/agentic/doctor/plans/{plan_id}/request-changes/',{'version':reviewed['version'],
            'content_fingerprint':reviewed['content_fingerprint'],'feedback':'Synthetic instruction revision.',
            'comments':'Registered and independently verified reviewer.','diet_plan':edited},format='json')
        self.assertEqual(revision.status_code,201,revision.data);child=revision.data['revision']
        approved=self.client.post(f'/api/agentic/doctor/plans/{child["id"]}/approve/',{'version':child['version'],
            'content_fingerprint':child['content_fingerprint'],'acknowledge_warnings':True,'comments':'Synthetic revised content reviewed.'},format='json')
        self.assertEqual(approved.status_code,200,approved.data)
        history=self.client.get(f'/api/agentic/doctor/plans/{child["id"]}/history/').data
        self.assertEqual(history['count'],2);self.assertEqual(history['results'][0]['review_history'][0]['doctor_id'],self.doctor.pk)
        self.client.credentials(HTTP_AUTHORIZATION='Bearer '+patient_access)
        status=self.client.get(f'/api/agentic/plans/{child["id"]}/').data
        self.assertTrue(status['approval_current']);self.assertTrue(status['approved_pdf_available'])
        document=self.client.get(f'/api/agentic/plans/{child["id"]}/report/?version={child["version"]}&content_fingerprint={child["content_fingerprint"]}')
        self.assertEqual(document.status_code,200);self.assertTrue(document.content.startswith(b'%PDF-'))
        self.assertEqual(self.client.get(f'/api/agentic/plans/{plan_id}/report/').status_code,409)


class DoctorWorkspaceTests(APITestCase):
    def setUp(self):
        self.patient,self.doctor,self.profile,self.assignment,self.plan=review_fixture()
        self.client.force_authenticate(self.doctor.user)

    def decision(self,action,plan=None,**extra):
        plan=plan or self.plan
        return self.client.post(f'/api/agentic/doctor/plans/{plan.pk}/{action}/',
            {'version':plan.version,'content_fingerprint':plan.content_fingerprint,'acknowledge_warnings':True,**extra},format='json')

    def test_assigned_list_detail_and_history_are_real_and_private(self):
        response=self.client.get('/api/agentic/doctor/reports/')
        self.assertEqual(response.status_code,200); self.assertEqual(response.data['count'],1)
        self.assertIn('no-store',response['Cache-Control'])
        detail=self.client.get(f'/api/agentic/doctor/plans/{self.plan.pk}/')
        self.assertTrue(detail.data['review_capabilities']['can_approve']); self.assertTrue(detail.data['diet_plan'])
        history=self.client.get(f'/api/agentic/doctor/plans/{self.plan.pk}/history/')
        self.assertEqual(history.data['count'],1)

    def test_anonymous_patient_unverified_and_unassigned_doctors_cannot_read_workspace(self):
        self.client.force_authenticate(None); self.assertEqual(self.client.get('/api/agentic/doctor/reports/').status_code,401)
        self.client.force_authenticate(self.patient); self.assertEqual(self.client.get('/api/agentic/doctor/reports/').status_code,403)
        self.client.force_authenticate(self.doctor.user); self.assignment.active=False; self.assignment.save()
        self.assertEqual(self.client.get('/api/agentic/doctor/reports/').data['count'],0)
        self.assertEqual(self.client.get(f'/api/agentic/doctor/plans/{self.plan.pk}/history/').status_code,404)
        self.doctor.is_verified=False; self.doctor.save(update_fields=['is_verified'])
        self.assertEqual(self.client.get('/api/agentic/doctor/reports/').status_code,403)

    def test_approved_filter_never_returns_invalidated_approval(self):
        self.assertEqual(self.decision('approve').status_code,200)
        self.assertEqual(self.client.get('/api/agentic/doctor/reports/?status=APPROVED').data['count'],1)
        self.profile.allergies=['peanut']; self.profile.save()
        self.assertEqual(self.client.get('/api/agentic/doctor/reports/?status=APPROVED').data['count'],0)
        self.assertEqual(self.client.get('/api/agentic/doctor/reports/?status=CHANGES_REQUESTED').data['count'],1)

    def test_revision_history_preserves_decision_assignment_and_patient_pdf(self):
        # Match Android: revise the exact authorized detail projection it reviewed.
        reviewed=self.client.get(f'/api/agentic/doctor/plans/{self.plan.pk}/').data
        revised=deepcopy(reviewed['diet_plan']); revised['doctor_instructions']=['Synthetic reviewed portion instruction.']
        response=self.decision('request-changes',feedback='Synthetic correction request.',comments='Synthetic review comment.',diet_plan=revised)
        self.assertEqual(response.status_code,201,response.data)
        child=WellnessPlan.objects.get(pk=response.data['revision']['id'])
        self.assertEqual(child.assignment_id,self.assignment.pk)
        history=self.client.get(f'/api/agentic/doctor/plans/{child.pk}/history/').data
        self.assertEqual(history['count'],2); self.assertEqual(history['results'][1]['review_history'][0]['decision'],'CHANGES_REQUESTED')
        self.assertEqual(self.client.get('/api/agentic/doctor/reports/?status=PENDING').data['count'],1)
        self.assertEqual(self.decision('approve',child).status_code,200)
        self.client.force_authenticate(self.patient)
        status=self.client.get(f'/api/agentic/plans/{child.pk}/').data
        self.assertTrue(status['approval_current']); self.assertTrue(status['approved_pdf_available'])
        self.assertEqual(self.client.get(f'/api/agentic/plans/{child.pk}/report/').status_code,200)
        self.assertEqual(self.client.get(f'/api/agentic/plans/{self.plan.pk}/report/').status_code,409)

    def test_rejection_is_listed_and_cannot_be_approved_later(self):
        self.assertEqual(self.decision('reject',feedback='Synthetic rejection.').status_code,200)
        self.assertEqual(self.client.get('/api/agentic/doctor/reports/?status=REJECTED').data['count'],1)
        self.assertEqual(self.decision('approve').status_code,409)
        self.assertEqual(DoctorReview.objects.count(),1)

    def test_status_and_identifiers_are_validated(self):
        self.assertEqual(self.client.get('/api/agentic/doctor/reports/?status=UNKNOWN').status_code,400)
        for value in ('invalid','-1','999999'):
            self.assertEqual(self.client.get(f'/api/agentic/doctor/plans/{value}/history/').status_code,404)

    def test_cross_patient_and_assignment_history_do_not_leak(self):
        other=get_user_model().objects.create_user('synthetic-stranger')
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get(f'/api/agentic/doctor/plans/{self.plan.pk}/history/').status_code,403)
        self.client.force_authenticate(self.doctor.user)
        self.assignment.ended_at=__import__('django.utils.timezone',fromlist=['now']).now(); self.assignment.save()
        self.assertEqual(self.client.get(f'/api/agentic/doctor/plans/{self.plan.pk}/history/').status_code,404)
