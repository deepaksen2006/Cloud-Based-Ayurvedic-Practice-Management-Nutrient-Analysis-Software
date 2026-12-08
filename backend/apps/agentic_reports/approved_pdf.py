"""Private immutable approved artifacts; snapshot, render, reauthorize, publish.

No filesystem/public MEDIA_URL and no new inference. A successful download is
linearized at its final locked eligibility check; already exported bytes cannot
be revoked from a user's device.
"""
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework.exceptions import NotFound, PermissionDenied

from .models import DoctorReview, FinalReport, WellnessPlan
from .review_integrity import ReviewConflict, approval_is_current, lock_review_target, verified_doctor

MAX_PDF_BYTES = 20 * 1024 * 1024


@dataclass(frozen=True)
class ApprovedArtifact:
    data: bytes
    plan_id: int
    version: int
    content_fingerprint: str
    pdf_sha256: str
    review_id: int


def _lock_authorized(actor, plan_id, version=None, fingerprint=None):
    from apps.doctors.models import DoctorProfile
    plan = WellnessPlan.objects.filter(pk=plan_id).first()
    if plan is None:
        raise NotFound('Report not found.')
    patient = actor.pk == plan.user_id
    doctor = DoctorProfile.objects.filter(user_id=actor.pk).first()
    if not patient:
        if not verified_doctor(doctor):
            raise NotFound('Report not found.')
        assignment = plan.assignment
        if not (assignment and assignment.active and assignment.ended_at is None and
                assignment.doctor_id == doctor.pk and assignment.patient_profile.user_id == plan.user_id):
            raise NotFound('Report not found.')
    latest_review = DoctorReview.objects.filter(wellness_plan=plan).order_by('-created_at', '-pk').first()
    if latest_review is None:
        raise ReviewConflict('A current doctor approval is required.')
    try:
        locked, _ = lock_review_target(plan, latest_review.doctor if patient else doctor)
    except (NotFound, PermissionDenied) as exc:
        if patient:
            raise ReviewConflict('Approval or doctor assignment is no longer current.') from exc
        raise
    if not get_user_model().objects.get(pk=actor.pk).is_active:
        raise PermissionDenied('Active account access is required.')
    if not approval_is_current(locked):
        raise ReviewConflict('The report is pending, rejected, superseded or its approval is no longer current.')
    if version is not None and (locked.version != version or locked.content_fingerprint != fingerprint):
        raise ReviewConflict('The requested approved report version/content changed. Refresh the plan.')
    review = locked.doctor_reviews.order_by('-created_at', '-pk').first()
    return locked, review


def _check_record(record, plan, review):
    metadata = record.report_metadata
    if (record.user_id != plan.user_id or metadata.get('version') != plan.version or
            metadata.get('content_fingerprint') != plan.content_fingerprint or metadata.get('review_id') != review.pk):
        raise ReviewConflict('Stored report metadata does not match the current reviewed version.')


def _artifact(record, plan, review):
    _check_record(record, plan, review)
    data = bytes(record.pdf_content)
    if (not 8 <= len(data) <= MAX_PDF_BYTES or not data.startswith(b'%PDF-') or
            b'%%EOF' not in data[-1024:] or sha256(data).hexdigest() != record.pdf_sha256):
        raise ReviewConflict('Stored approved artifact failed its integrity check. Contact support.')
    return ApprovedArtifact(data, plan.pk, plan.version, plan.content_fingerprint, record.pdf_sha256, review.pk)


def _metadata(plan):
    # Retain the Phase 2 JSON metadata keys for explicitly negotiated JSON clients.
    return {'plan_id':plan.pk, 'version':plan.version, 'lineage_id':str(plan.lineage_id),
            'workflow_status':plan.workflow_status}


@transaction.atomic
def approved_metadata(actor, plan_id, version=None, fingerprint=None):
    from .services import finalize_report
    plan, review = _lock_authorized(actor, plan_id, version, fingerprint)
    record = finalize_report(wellness_plan=plan, report_path=f'private-db://approved-report/{plan.pk}', metadata=_metadata(plan))
    _check_record(record, plan, review)
    if record.pdf_content:
        _artifact(record, plan, review)
    return record


def approved_pdf(actor, plan_id, version=None, fingerprint=None):
    with transaction.atomic():
        plan, review = _lock_authorized(actor, plan_id, version, fingerprint)
        record = FinalReport.objects.filter(wellness_plan=plan).first()
        if record is not None:
            _check_record(record, plan, review)
            if record.pdf_content:
                return _artifact(record, plan, review)
        # Every value used by the renderer is copied under the same locks.
        values = {key: deepcopy(getattr(plan, key)) for key in ('pk','version','created_at','assessment_id',
            'agent_run_id','validation_status','doctor_status','diet_plan','lifestyle_plan','assessment_summary','validation')}
        values['assessment'] = SimpleNamespace(**{key:deepcopy(getattr(plan.assessment,key)) for key in
            ('prakriti_result','vikriti_result','agni_result')})
        values['agent_run'] = SimpleNamespace(request_payload=deepcopy(plan.agent_run.request_payload),
                                              rag_status=deepcopy(plan.agent_run.rag_status))
        approval = {'doctor_name':review.doctor.full_name, 'registration':review.doctor.bams_registration_number,
            'reviewed_at':review.reviewed_at.isoformat(), 'review_id':review.pk,
            'content_fingerprint':plan.content_fingerprint}
        binding = (plan.version, plan.content_fingerprint, review.pk)
    from .draft_pdf import render_plan_pdf
    try:
        data = render_plan_pdf(SimpleNamespace(**values), approval=approval)
    except (ValueError, KeyError, TypeError) as exc:
        raise ReviewConflict('The approved snapshot could not be rendered safely. Contact support.') from exc
    if not 8 <= len(data) <= MAX_PDF_BYTES or not data.startswith(b'%PDF-') or b'%%EOF' not in data[-1024:]:
        raise ReviewConflict('Approved PDF output failed validation.')
    with transaction.atomic():
        plan, review = _lock_authorized(actor, plan_id, version, fingerprint)
        if (plan.version, plan.content_fingerprint, review.pk) != binding:
            raise ReviewConflict('Approval changed while rendering. Refresh the plan.')
        from .services import finalize_report
        record = finalize_report(wellness_plan=plan, report_path=f'private-db://approved-report/{plan.pk}', metadata=_metadata(plan))
        if not record.pdf_content:
            record.pdf_content = data
            record.pdf_sha256 = sha256(data).hexdigest()
            record.save(update_fields=['pdf_content','pdf_sha256'])
        return _artifact(record, plan, review)
