"""Synthetic review security regressions; use isolated PostgreSQL for concurrency."""
from copy import deepcopy
from decimal import Decimal
import os
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as ModelValidationError
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APITestCase

from .models import AssessmentResult, DoctorAssignment, DoctorReview, PatientProfile, WellnessPlan, FinalReport
from apps.doctors.models import DoctorProfile
from .services import create_wellness_plan, record_doctor_review
from .tests import sample_payload, successful_agent_response
from .review_integrity import ReviewConflict, approval_is_current, report_fingerprint
from .serializers import WellnessPlanSerializer, WellnessPlanListSerializer, WellnessPlanStatusSerializer


def review_fixture():
    User = get_user_model()
    patient = User.objects.create_user(username='synthetic-review-patient')
    account = User.objects.create_user(username='synthetic-review-doctor')
    doctor = DoctorProfile.objects.create(user=account, full_name='Synthetic Reviewer',
        phone='9000000001', email='review@example.invalid', bams_registration_number='TEST-REVIEW-1',
        specialization='Ayurveda', experience=2, clinic_name='Synthetic Clinic',
        consultation_fee=Decimal('0'), is_verified=True)
    profile = PatientProfile.objects.create(user=patient, name='Synthetic Patient', age=34,
        gender='female', height_cm=164, weight_kg=58, dietary_preference='vegetarian',
        goal='general wellness', activity_level='moderate', allergies=[], intolerances=[],
        foods_to_avoid=[], health_conditions=[], current_medicines=[], medicine_allergies=[],
        medication_restrictions=[], doctor_restrictions=[], pregnancy_status='not_pregnant')
    assignment = DoctorAssignment.objects.create(patient_profile=profile, doctor=doctor)
    payload = sample_payload()
    AssessmentResult.objects.create(user=patient, prakriti_result=payload['assessment']['prakriti'],
        vikriti_result=payload['assessment']['vikriti'], agni_result=payload['assessment']['agni'])
    with patch('apps.agentic_reports.services.generate_personalized_plan', return_value=successful_agent_response()):
        plan = create_wellness_plan(patient, payload).wellness_plan
    return patient, doctor, profile, assignment, plan


class ReviewIntegrityTests(APITestCase):
    def setUp(self):
        self.patient, self.doctor, self.profile, self.assignment, self.plan = review_fixture()
        self.client.force_authenticate(self.doctor.user)

    def decide(self, action='approve', plan=None, **extra):
        plan = plan or self.plan
        data = {'version': plan.version, 'content_fingerprint': getattr(plan, 'content_fingerprint', '0'*64),
                'acknowledge_warnings': True, **extra}
        return self.client.post(f'/api/agentic/doctor/plans/{plan.pk}/{action}/', data, format='json')

    def test_failed_validation_cannot_be_approved(self):
        WellnessPlan.objects.filter(pk=self.plan.pk).update(validation_status='FAIL', validation={'status':'FAIL'})
        self.assertEqual(self.decide().status_code, 409)
        self.assertFalse(DoctorReview.objects.exists())

    def test_profile_change_cannot_be_approved(self):
        self.profile.allergies = ['peanut']; self.profile.save()
        self.assertEqual(self.decide().status_code, 409)

    def test_rejection_is_terminal(self):
        self.assertEqual(self.decide('reject').status_code, 200)
        self.assertEqual(self.decide().status_code, 409)

    def test_request_changes_preserves_assignment_and_generation(self):
        response = self.decide('request-changes', feedback='Synthetic revision request')
        self.assertEqual(response.status_code, 201, response.data)
        revision = WellnessPlan.objects.get(pk=response.data['revision']['id'])
        self.assertEqual(revision.assignment_id, self.assignment.pk)
        self.assertEqual(revision.agent_run_id, self.plan.agent_run_id)
        self.assertEqual(self.client.get(f'/api/agentic/doctor/plans/{revision.pk}/').status_code, 200)

    def test_direct_service_cannot_bypass_doctor_verification(self):
        self.doctor.is_verified = False; self.doctor.save(update_fields=['is_verified'])
        with self.assertRaises(PermissionDenied):
            record_doctor_review(wellness_plan=self.plan, doctor=self.doctor, decision='APPROVED')
        self.assertFalse(DoctorReview.objects.exists())

    def approve(self):
        response = self.decide()
        self.assertEqual(response.status_code, 200, response.data)
        self.plan.refresh_from_db()
        self.assertTrue(approval_is_current(self.plan))
        return response

    def rebind_fixture(self, **changes):
        # Model an authentically persisted server output, rather than bulk tampering.
        for name, value in changes.items():
            setattr(self.plan, name, value)
        self.plan.content_fingerprint = report_fingerprint(self.plan)
        self.plan.save()

    def test_unauthenticated_decisions_and_history(self):
        self.client.force_authenticate(None)
        for action in ('approve', 'reject', 'request-changes'):
            self.assertEqual(self.decide(action, feedback='Synthetic').status_code, 401)
        self.assertEqual(self.client.get(f'/api/agentic/doctor/plans/{self.plan.pk}/').status_code, 401)
        self.assertFalse(DoctorReview.objects.exists())

    def test_patient_cannot_make_any_decision(self):
        self.client.force_authenticate(self.patient)
        for action in ('approve', 'reject', 'request-changes'):
            self.assertEqual(self.decide(action, feedback='Synthetic').status_code, 403)

    def test_doctor_cannot_review_self_even_with_assignment(self):
        DoctorProfile.objects.filter(pk=self.doctor.pk).update(user=self.patient)
        self.client.force_authenticate(self.patient)
        self.assertEqual(self.decide().status_code, 403)
        self.assertFalse(DoctorReview.objects.exists())

    def test_unverified_doctor(self):
        self.doctor.is_verified = False; self.doctor.save(update_fields=['is_verified'])
        self.client.force_authenticate(get_user_model().objects.get(pk=self.doctor.user_id))
        self.assertEqual(self.decide().status_code, 403)

    def test_inactive_doctor(self):
        self.doctor.is_active = False; self.doctor.save(update_fields=['is_active'])
        self.client.force_authenticate(get_user_model().objects.get(pk=self.doctor.user_id))
        self.assertEqual(self.decide().status_code, 403)

    def test_inactive_doctor_account(self):
        self.doctor.user.is_active = False; self.doctor.user.save(update_fields=['is_active'])
        self.client.force_authenticate(get_user_model().objects.get(pk=self.doctor.user_id))
        self.assertEqual(self.decide().status_code, 403)

    def test_unassigned_verified_doctor(self):
        account = get_user_model().objects.create_user(username='synthetic-other-doctor')
        doctor = DoctorProfile.objects.create(user=account, full_name='Synthetic Other', phone='9000000002',
            email='other@example.invalid', bams_registration_number='TEST-REVIEW-2', specialization='Ayurveda',
            experience=2, clinic_name='Synthetic', consultation_fee=0, is_verified=True)
        self.client.force_authenticate(account)
        self.assertEqual(self.decide().status_code, 404)
        with self.assertRaises(Exception) as error:
            record_doctor_review(wellness_plan=self.plan, doctor=doctor, decision='APPROVED',
                expected_version=1, expected_content_fingerprint=self.plan.content_fingerprint)
        self.assertEqual(error.exception.status_code, 404)
        self.assertFalse(DoctorReview.objects.exists())

    def test_ended_assignment(self):
        from django.utils import timezone
        DoctorAssignment.objects.filter(pk=self.assignment.pk).update(ended_at=timezone.now())
        self.assertEqual(self.decide().status_code, 404)

    def test_inactive_assignment(self):
        DoctorAssignment.objects.filter(pk=self.assignment.pk).update(active=False)
        self.assertEqual(self.decide().status_code, 404)

    def test_assignment_to_other_patient_is_denied(self):
        other = get_user_model().objects.create_user(username='synthetic-other-patient')
        profile = PatientProfile.objects.create(user=other)
        DoctorAssignment.objects.filter(pk=self.assignment.pk).update(patient_profile=profile)
        self.assertEqual(self.decide().status_code, 404)

    def test_identifiers_and_preconditions_are_required(self):
        url = f'/api/agentic/doctor/plans/{self.plan.pk}/approve/'
        for data in ({}, {'version': 1}, {'version': 0, 'content_fingerprint':'bad'},
                     {'version':'bad', 'content_fingerprint':'0'*64},
                     {'version':1, 'content_fingerprint':None}):
            self.assertEqual(self.client.post(url, data, format='json').status_code, 400)
        for identifier in ('missing', '-1', '999999999'):
            self.assertEqual(self.client.post(f'/api/agentic/doctor/plans/{identifier}/approve/', {}, format='json').status_code, 404)
        self.assertFalse(DoctorReview.objects.exists())

    def test_wrong_version_and_fingerprint(self):
        self.assertEqual(self.decide(version=2).status_code, 409)
        self.assertEqual(self.decide(content_fingerprint='0'*64).status_code, 409)
        self.assertFalse(DoctorReview.objects.exists())

    def test_new_assessment_blocks_approval(self):
        data = sample_payload()['assessment']
        AssessmentResult.objects.create(user=self.patient, prakriti_result=data['prakriti'],
            vikriti_result=data['vikriti'], agni_result=data['agni'])
        self.assertEqual(self.decide().status_code, 409)

    def test_in_place_assessment_edit_blocks_approval(self):
        AssessmentResult.objects.filter(pk=self.plan.assessment_id).update(prakriti_result={'changed':True})
        self.assertEqual(self.decide().status_code, 409)

    def test_generation_snapshot_tampering_blocks_approval(self):
        run = self.plan.agent_run
        request = deepcopy(run.request_payload);request['assessment']['agni']['changed'] = True
        type(run).objects.filter(pk=run.pk).update(request_payload=request)
        self.assertEqual(self.decide().status_code, 409)

    def test_failed_generation_cannot_be_approved(self):
        run = self.plan.agent_run
        type(run).objects.filter(pk=run.pk).update(status='FAILED')
        self.assertEqual(self.decide().status_code, 409)

    def test_bound_failed_validation_is_not_overridden_by_warning_acknowledgment(self):
        self.rebind_fixture(validation_status='FAIL', validation={'status':'FAIL', 'failed_checks':['Synthetic failure']})
        self.assertEqual(self.decide().status_code, 409)

    def test_empty_or_unsafe_bound_content_is_not_approvable(self):
        self.rebind_fixture(diet_plan={})
        self.assertEqual(self.decide().status_code, 409)

    def test_warnings_need_explicit_acknowledgment(self):
        self.assertEqual(self.decide(acknowledge_warnings=False).status_code, 409)
        self.approve()

    def test_positive_review_is_bound_and_auditable(self):
        self.approve()
        review = DoctorReview.objects.get()
        self.assertEqual(review.plan_version, self.plan.version)
        self.assertEqual(review.content_fingerprint, self.plan.content_fingerprint)
        self.assertEqual(review.provenance['agent_run_id'], self.plan.agent_run_id)
        self.assertEqual(review.provenance['assignment_id'], self.assignment.pk)
        self.assertEqual(review.doctor_id, self.doctor.pk)
        self.assertEqual(len(review.provenance['validation_fingerprint']), 64)
        self.assertIsNotNone(review.reviewed_at)
        self.assertNotIn('patient_profile', review.provenance)

    def test_duplicate_approval_conflicts_without_duplicate_history(self):
        self.approve()
        self.assertEqual(self.decide().status_code, 409)
        self.assertEqual(DoctorReview.objects.count(), 1)

    def test_approved_version_requires_revision_for_further_decisions(self):
        self.approve()
        self.assertEqual(self.decide('reject').status_code, 409)
        self.assertEqual(self.decide('request-changes', feedback='Synthetic correction').status_code, 201)
        self.plan.refresh_from_db()
        self.assertFalse(approval_is_current(self.plan))
        self.assertEqual(list(DoctorReview.objects.order_by('pk').values_list('decision', flat=True)),
                         ['APPROVED', 'CHANGES_REQUESTED'])

    def test_revision_copy_is_not_presented_as_completed_correction(self):
        response = self.decide('request-changes', feedback='Synthetic correction')
        revision = WellnessPlan.objects.get(pk=response.data['revision']['id'])
        self.assertTrue(revision.validation['revision_requires_update'])
        self.assertEqual(self.decide(plan=revision).status_code, 409)
        self.assertEqual(revision.origin_review.content_fingerprint, self.plan.content_fingerprint)
        self.assertEqual(revision.origin_review.provenance['assignment_id'], self.assignment.pk)

    def test_edits_revalidate_and_complete_v1_v2_v3_lineage(self):
        first = self.decide('request-changes', feedback='Synthetic correction')
        v2 = WellnessPlan.objects.get(pk=first.data['revision']['id'])
        edited = deepcopy(v2.lifestyle_plan)
        edited['recommendations'].append({'category':'synthetic-reviewed-routine'})
        second = self.decide('request-changes', plan=v2, feedback='Synthetic edited routine', lifestyle_plan=edited)
        self.assertEqual(second.status_code, 201, second.data)
        v3 = WellnessPlan.objects.get(pk=second.data['revision']['id'])
        self.assertEqual((v3.parent_plan_id, v3.version, v3.lineage_id), (v2.pk, 3, self.plan.lineage_id))
        self.assertEqual(v3.original_plan_id, self.plan.pk)
        self.assertEqual(v3.agent_run_id, self.plan.agent_run_id)
        self.assertEqual(v3.assignment_id, self.assignment.pk)
        self.assertFalse(v3.validation['revision_requires_update'])
        approval = self.decide(plan=v3)
        self.assertEqual(approval.status_code, 200, approval.data)
        self.assertEqual(self.decide(plan=v2).status_code, 409)
        self.assertEqual(DoctorReview.objects.count(), 3)
        queue = self.client.get('/api/agentic/doctor/review-queue/')
        self.assertEqual(queue.data, [])

    def test_invalid_revision_edits_never_inherit_pass(self):
        response = self.decide('request-changes', feedback='Synthetic bad edit', diet_plan={})
        self.assertEqual(response.status_code, 201, response.data)
        revision = WellnessPlan.objects.get(pk=response.data['revision']['id'])
        self.assertEqual(revision.validation_status, 'FAIL')
        self.assertEqual(self.decide(plan=revision).status_code, 409)

    def test_revision_failure_rolls_back_decision_and_history(self):
        save = WellnessPlan.save
        def fail_revision(instance, *args, **kwargs):
            if instance._state.adding and instance.parent_plan_id:
                raise RuntimeError('synthetic revision storage failure')
            return save(instance, *args, **kwargs)
        with patch.object(WellnessPlan, 'save', fail_revision):
            with self.assertRaises(RuntimeError):
                self.decide('request-changes', feedback='Synthetic correction')
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.doctor_status, 'PENDING')
        self.assertFalse(DoctorReview.objects.exists())
        self.assertEqual(WellnessPlan.objects.count(), 1)

    def test_review_history_cannot_be_edited_or_deleted_through_orm(self):
        self.approve();review = DoctorReview.objects.get()
        review.feedback = 'Changed'
        for operation in (review.save, review.delete,
                          lambda: DoctorReview.objects.filter(pk=review.pk).update(decision='REJECTED'),
                          lambda: DoctorReview.objects.filter(pk=review.pk).delete()):
            with self.assertRaises(ModelValidationError):
                operation()
        self.assertEqual(DoctorReview.objects.get().decision, 'APPROVED')

    def test_reviewed_content_requires_new_revision(self):
        self.approve();self.plan.diet_plan = {}
        with self.assertRaises(ModelValidationError):
            self.plan.save()

    def test_bulk_content_tamper_invalidates_every_patient_approval_projection(self):
        self.approve()
        WellnessPlan.objects.filter(pk=self.plan.pk).update(diet_plan={'tampered':True})
        self.plan.refresh_from_db()
        for serializer in (WellnessPlanSerializer, WellnessPlanListSerializer, WellnessPlanStatusSerializer):
            data = serializer(self.plan).data
            self.assertEqual(data['doctor_status'], 'CHANGES_REQUESTED')
            self.assertFalse(data['approval_current'])
        self.client.force_authenticate(self.patient)
        self.assertEqual(self.client.get(f'/api/agentic/plans/{self.plan.pk}/report/').status_code, 409)

    def test_profile_change_invalidates_existing_approval_and_final_record(self):
        self.approve();self.client.force_authenticate(self.patient)
        url = f'/api/agentic/plans/{self.plan.pk}/report/'
        self.assertEqual(self.client.get(url).status_code, 200)
        changed = self.client.patch('/api/profile/', {'allergies':['peanut']}, format='json')
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.client.get(url).status_code, 409)
        data = self.client.get(f'/api/agentic/plans/{self.plan.pk}/').data
        self.assertEqual(data['doctor_status'], 'CHANGES_REQUESTED')
        self.assertNotEqual(data['draft_label'], 'Doctor Reviewed')
        self.assertFalse(data['draft_view_allowed'])
        self.assertEqual(FinalReport.objects.count(), 1)  # Historical record retained, inaccessible.

    def test_revoked_assignment_or_doctor_invalidates_approval(self):
        self.approve()
        DoctorAssignment.objects.filter(pk=self.assignment.pk).update(active=False)
        self.plan.refresh_from_db();self.assertFalse(approval_is_current(self.plan))
        DoctorAssignment.objects.filter(pk=self.assignment.pk).update(active=True)
        DoctorProfile.objects.filter(pk=self.doctor.pk).update(is_active=False)
        self.plan.refresh_from_db();self.assertFalse(approval_is_current(self.plan))

    def test_finalization_is_idempotent_and_fingerprint_bound(self):
        self.approve();self.client.force_authenticate(self.patient)
        url = f'/api/agentic/plans/{self.plan.pk}/report/?format=json'
        first = self.client.get(url);second = self.client.get(url)
        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(first.data['id'], second.data['id'])
        self.assertEqual(first.data['report_metadata']['content_fingerprint'], self.plan.content_fingerprint)
        FinalReport.objects.filter(pk=first.data['id']).update(report_metadata={})
        self.assertEqual(self.client.get(url).status_code, 409)

    def test_other_patient_cannot_read_review_history_or_report(self):
        other = get_user_model().objects.create_user(username='synthetic-cross-patient')
        self.client.force_authenticate(other)
        for suffix in ('', 'status/', 'report/'):
            self.assertEqual(self.client.get(f'/api/agentic/plans/{self.plan.pk}/{suffix}').status_code, 404)

    def test_corrected_failed_content_gets_fresh_validation_not_parent_failures(self):
        good = deepcopy(self.plan.diet_plan)
        self.rebind_fixture(diet_plan={}, validation_status='FAIL',
            validation={'status':'FAIL', 'failed_checks':['Synthetic original missing diet']})
        response = self.decide('request-changes', feedback='Restore synthetic complete diet', diet_plan=good)
        self.assertEqual(response.status_code, 201, response.data)
        revision = WellnessPlan.objects.get(pk=response.data['revision']['id'])
        self.assertEqual(revision.validation['failed_checks'], [])
        self.assertEqual(self.decide(plan=revision).status_code, 200)
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.validation['failed_checks'], ['Synthetic original missing diet'])

    def test_recomputed_portion_totals_cannot_bypass_calorie_target(self):
        diet = deepcopy(self.plan.diet_plan);diet['daily_target'] = {'calories': 2000}
        self.rebind_fixture(diet_plan=diet)
        self.assertEqual(self.decide().status_code, 409)

    def test_malformed_lifestyle_entries_are_not_approvable(self):
        self.rebind_fixture(lifestyle_plan={'recommendations':'malformed'})
        self.assertEqual(self.decide().status_code, 409)

    def test_new_assessment_invalidates_prior_approval(self):
        self.approve()
        data = sample_payload()['assessment']
        AssessmentResult.objects.create(user=self.patient, prakriti_result=data['prakriti'],
            vikriti_result=data['vikriti'], agni_result=data['agni'])
        self.plan.refresh_from_db();self.assertFalse(approval_is_current(self.plan))
        self.assertEqual(WellnessPlanStatusSerializer(self.plan).data['doctor_status'], 'CHANGES_REQUESTED')

    def test_stale_in_memory_instance_cannot_overwrite_a_reviewed_version(self):
        old = WellnessPlan.objects.get(pk=self.plan.pk)
        self.approve();old.lifestyle_plan = {'recommendations':[{'changed':True}]}
        with self.assertRaises(ModelValidationError):
            old.save(update_fields=['lifestyle_plan'])

    def test_legacy_unbound_approval_is_never_certified(self):
        WellnessPlan.objects.filter(pk=self.plan.pk).update(content_fingerprint='', doctor_status='APPROVED')
        self.plan.refresh_from_db()
        self.assertFalse(approval_is_current(self.plan))
        self.assertEqual(WellnessPlanStatusSerializer(self.plan).data['doctor_status'], 'CHANGES_REQUESTED')

    def assign_previously_unassigned_plan(self, *, unbound=False):
        self.assignment.active = False;self.assignment.save(update_fields=['active'])
        self.plan.assignment = None
        self.plan.content_fingerprint = '' if unbound else report_fingerprint(self.plan)
        self.plan.save()
        administrator = get_user_model().objects.create_user(username='synthetic-assignment-admin', is_staff=True)
        self.client.force_authenticate(administrator)
        response = self.client.post('/api/agentic/doctor/assignments/',
            {'patient_profile':self.profile.pk, 'doctor':self.doctor.pk}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.plan.refresh_from_db()
        self.client.force_authenticate(self.doctor.user)
        return response

    def test_admin_assignment_binds_current_unreviewed_plan(self):
        assigned = self.assign_previously_unassigned_plan()
        self.assertEqual(self.plan.assignment_id, assigned.data['id'])
        self.approve()

    def test_admin_assignment_does_not_certify_unbound_legacy_content(self):
        self.assign_previously_unassigned_plan(unbound=True)
        self.assertEqual(self.plan.content_fingerprint, '')
        response = self.decide(content_fingerprint='0'*64)
        self.assertEqual(response.status_code, 409)

    def test_real_graph_review_revision_and_stale_approval(self):
        if os.getenv('RUN_AGENTIC_REAL_SMOKE') != '1':
            self.skipTest('Enable RUN_AGENTIC_REAL_SMOKE=1 with the qualified offline RAG cache')
        from .assessment_sync import assessment_version
        from .generation import profile_version
        self.client.force_authenticate(self.patient)
        payload = {'assessment_id':self.plan.assessment_id,
                   'assessment_version':assessment_version(self.plan.assessment),
                   'profile_version':profile_version(self.profile), 'plan_days':7}
        generated = self.client.post('/api/agentic/plans/', payload, format='json')
        self.assertEqual(generated.status_code, 201, generated.data)
        actual = WellnessPlan.objects.get(pk=generated.data['id'])
        self.assertEqual(generated.data['rag_status']['status'], 'retrieved')
        self.assertGreater(generated.data['rag_status']['evidence_count'], 0)
        self.client.force_authenticate(self.doctor.user)
        approved = self.decide(plan=actual)
        self.assertEqual(approved.status_code, 200, approved.data)
        edited = deepcopy(actual.lifestyle_plan)
        edited['recommendations'][0]['personalized_recommendation'] += ' Synthetic reviewer annotation.'
        changes = self.decide('request-changes', plan=actual, feedback='Synthetic reviewer annotation', lifestyle_plan=edited)
        self.assertEqual(changes.status_code, 201, changes.data)
        revision = WellnessPlan.objects.get(pk=changes.data['revision']['id'])
        reapproved = self.decide(plan=revision)
        self.assertEqual(reapproved.status_code, 200, reapproved.data)
        self.client.force_authenticate(self.patient)
        final_url = f'/api/agentic/plans/{revision.pk}/report/'
        self.assertEqual(self.client.get(final_url).status_code, 200)
        self.assertEqual(self.client.get(f'/api/agentic/plans/{actual.pk}/report/').status_code, 409)
        self.assertEqual(self.client.patch('/api/profile/', {'allergies':['peanut']}, format='json').status_code, 200)
        self.assertEqual(self.client.get(final_url).status_code, 409)
        print('REAL_GRAPH_REVIEW_REVISION synthetic_only=True source=offline_RAG versions=2 stale_approval=blocked')
