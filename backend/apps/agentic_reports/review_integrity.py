"""One persisted review contract: identity, freshness, exact content and lineage.

Patient-row locks serialize with profile edits, assessment submissions and generation.
Doctor/assignment locks close verification/access races. No model inference under locks.
"""
from hashlib import sha256
import json

from django.contrib.auth import get_user_model
from rest_framework.exceptions import APIException, NotFound, PermissionDenied

from .assessment_sync import assessment_version, content_version
from .generation import compatible_profile_version, inputs_current
from .models import DoctorAssignment, DoctorReviewStatus, WellnessPlan
from apps.doctors.models import DoctorProfile


class ReviewConflict(APIException):
    status_code = 409
    default_detail = "Report changed or is not eligible. Reload it before reviewing."
    default_code = "review_conflict"


def verified_doctor(doctor):
    return bool(doctor and doctor.user_id and doctor.user.is_active and doctor.is_active
                and doctor.is_verified and doctor.verification_status == 'VERIFIED')


def report_fingerprint(plan):
    run = plan.agent_run if plan.agent_run_id else None
    data = {
        'user_id': plan.user_id, 'assessment_id': plan.assessment_id,
        'assessment_version': assessment_version(plan.assessment),
        'agent_run_id': plan.agent_run_id, 'assignment_id': plan.assignment_id,
        'lineage_id': str(plan.lineage_id), 'version': plan.version,
        'parent_plan_id': plan.parent_plan_id, 'origin_review_id': plan.origin_review_id,
        'diet_plan': plan.diet_plan, 'lifestyle_plan': plan.lifestyle_plan,
        'assessment_summary': plan.assessment_summary, 'validation': plan.validation,
        'validation_status': plan.validation_status, 'workflow_status': plan.workflow_status,
        'generation_request': run.request_payload if run else None,
    }
    return sha256(json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
                            allow_nan=False).encode()).hexdigest()


def latest_version(plan):
    return not WellnessPlan.objects.filter(lineage_id=plan.lineage_id, version__gt=plan.version).exists()


def binding_is_current(plan):
    try:
        return bool(plan.content_fingerprint and plan.content_fingerprint == report_fingerprint(plan)
                    and plan.agent_run_id and plan.agent_run.status == 'COMPLETED'
                    and inputs_current(plan))
    except (TypeError, ValueError, AttributeError, KeyError):
        return False


def review_validation(plan):
    """Reuse the report engine's technical checks; never infer clinical clearance."""
    from agent_engine.services.draft_validation import draft_failures
    from agent_engine.services.report_validation import validate_report_state
    profile = plan.agent_run.request_payload.get('patient_profile') or {}
    summary = plan.assessment_summary or {}
    prakriti = summary.get('prakriti') or plan.assessment.prakriti_result
    vikriti = summary.get('vikriti') or plan.assessment.vikriti_result
    agni = summary.get('agni') or plan.assessment.agni_result
    state = {'patient_profile': profile, 'agent2_output': plan.diet_plan,
        'lifestyle_plan': plan.lifestyle_plan, 'validation_result': plan.validation,
        'prakriti_result': {**prakriti, 'primary_dosha': prakriti.get('primary_dosha', prakriti.get('primaryDosha')),
                           'secondary_dosha': prakriti.get('secondary_dosha', prakriti.get('secondaryDosha'))},
        'vikriti_result': {**vikriti, 'dominant_dosha': vikriti.get('dominant_dosha', vikriti.get('dominantDosha'))},
        'agni_result': {**agni, 'category_scores': agni.get('category_scores', agni.get('scores')),
                       'status': agni.get('status', agni.get('dominantAgni'))}}
    try:
        result = validate_report_state(state)
        failures = draft_failures(plan.diet_plan, plan.lifestyle_plan, profile) + result['failed_checks']
        recommendations = plan.lifestyle_plan.get('recommendations')
        if not isinstance(recommendations, list) or not all(isinstance(item, dict) for item in recommendations):
            failures.append('Lifestyle recommendations must be structured review entries.')
        target = (plan.diet_plan.get('daily_target') or {}).get('calories')
        if target is not None:
            if not isinstance(target, (int, float)) or isinstance(target, bool) or not 0 < target < float('inf'):
                failures.append('The daily calorie target is invalid.')
            elif any(day['daily_total']['calories'] is None or
                     abs(day['daily_total']['calories'] - target) > target * .10 for day in result['diet']['days']):
                failures.append('Daily portion nutrition falls outside the existing calorie target tolerance.')
        stored = plan.validation or {}
        failures += list(stored.get('failed_checks') or []) + list(stored.get('issues') or [])
        nested = stored.get('diet_validation') or {}
        failures += list(nested.get('issues') or [])
        if nested.get('valid') is False or any(v == 'FAIL' for v in (nested.get('checks') or {}).values()):
            failures.append('Stored diet validation failed.')
        if plan.validation_status not in ('PASS', 'REVIEW_REQUIRED') or stored.get('status') != plan.validation_status:
            failures.append('Validation is failed, missing or inconsistent.')
        if stored.get('revision_requires_update'):
            failures.append('Requested content changes have not been supplied.')
        return list(dict.fromkeys(failures)), result['warnings']
    except (TypeError, ValueError, AttributeError, KeyError):
        return ['Report content or validation is malformed.'], []


def approval_is_current(plan):
    if plan.doctor_status != DoctorReviewStatus.APPROVED or not latest_version(plan) or not binding_is_current(plan):
        return False
    review = plan.doctor_reviews.order_by('-created_at', '-pk').first()
    assignment = plan.assignment
    if not (review and assignment and assignment.active and assignment.ended_at is None
            and assignment.patient_profile.user_id == plan.user_id
            and assignment.doctor_id == review.doctor_id and review.doctor.user_id != plan.user_id
            and verified_doctor(review.doctor) and review.decision == DoctorReviewStatus.APPROVED
            and review.plan_version == plan.version and review.content_fingerprint == plan.content_fingerprint
            and review.provenance.get('assignment_id') == assignment.pk
            and review.provenance.get('assignment_doctor_id') == assignment.doctor_id
            and review.provenance.get('doctor_revision') == review.doctor.revision):
        return False
    return True


def effective_doctor_status(plan):
    if plan.doctor_status == DoctorReviewStatus.APPROVED and not approval_is_current(plan):
        return DoctorReviewStatus.CHANGES_REQUESTED
    return plan.doctor_status


def lock_review_target(plan, doctor):
    # Stable lock order shared by all review/revision/finalization operations.
    doctor_account_id = DoctorProfile.objects.filter(pk=getattr(doctor, 'pk', None)).values_list('user_id', flat=True).first()
    accounts = {plan.user_id, doctor_account_id} - {None}
    list(get_user_model().objects.select_for_update().filter(pk__in=accounts).order_by('pk'))
    locked = WellnessPlan.objects.select_for_update().get(pk=plan.pk)
    if locked.user_id != plan.user_id:
        raise ReviewConflict('Report ownership changed. Reload it before reviewing.')
    doctor = DoctorProfile.objects.select_for_update().filter(pk=getattr(doctor, 'pk', None)).first()
    if not verified_doctor(doctor) or doctor.user_id == locked.user_id or doctor.user_id not in accounts:
        raise PermissionDenied('An active, independently verified doctor is required.')
    assignment = DoctorAssignment.objects.select_for_update().filter(pk=locked.assignment_id).first()
    if not (assignment and assignment.active and assignment.ended_at is None
            and assignment.doctor_id == doctor.pk and assignment.patient_profile.user_id == locked.user_id):
        raise NotFound('Assigned report not found.')
    return locked, doctor


def check_review_target(plan, expected_version, expected_content_fingerprint):
    if expected_version != plan.version or expected_content_fingerprint != plan.content_fingerprint:
        raise ReviewConflict('The reviewed version/content does not match. Reload the report.')
    if not latest_version(plan):
        raise ReviewConflict('A newer revision exists. Review that revision instead.')
    if not plan.content_fingerprint or report_fingerprint(plan) != plan.content_fingerprint:
        raise ReviewConflict('Report content/provenance changed or is unbound. Create a validated revision.')


def review_provenance(plan, doctor, acknowledge_warnings, validation_fingerprint=''):
    return {'assessment_version': assessment_version(plan.assessment),
            'profile_version': compatible_profile_version(plan.agent_run),
            'agent_run_id': plan.agent_run_id, 'assignment_id': plan.assignment_id,
            'assignment_doctor_id': doctor.pk, 'doctor_revision': doctor.revision,
            'previous_status': plan.doctor_status, 'acknowledge_warnings': acknowledge_warnings,
            'validation_fingerprint': validation_fingerprint}
