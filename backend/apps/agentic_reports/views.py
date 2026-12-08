from __future__ import annotations

from django.shortcuts import get_object_or_404
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import F
from rest_framework import permissions, status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework import serializers as request_serializers

from agent_engine.contracts import AgentEngineInputError
from apps.agentic_reports.assessment_sync import persist_assessment

from apps.agentic_reports.models import (
    AgentRunStatus,
    AssessmentResult,
    DoctorAssignment,
    DoctorReviewStatus,
    PatientProfile,
    WellnessPlan,
)
from apps.agentic_reports.serializers import (
    AgenticPlanGenerationRequestSerializer,
    AssessmentResultSerializer,
    CanonicalAssessmentRequestSerializer,
    DoctorChangesRequestSerializer,
    DoctorDecisionRequestSerializer,
    DoctorReviewSerializer,
    FinalReportSerializer,
    PatientProfileSerializer,
    DoctorAssignmentSerializer,
    WellnessPlanListSerializer,
    WellnessPlanSerializer,
    WellnessPlanStatusSerializer,
)
from apps.agentic_reports.services import (
    AgentRunFailed,
    create_plan_revision,
    create_wellness_plan,
    finalize_report,
    record_doctor_review,
)
from .review_integrity import approval_is_current, report_fingerprint, verified_doctor


def _is_verified_doctor(user) -> bool:
    return bool(
        user
        and user.is_authenticated
        and hasattr(user, "doctor_profile")
        and user.is_active and verified_doctor(user.doctor_profile)
    )


def _patient_queryset(user):
    return (
        WellnessPlan.objects.filter(user=user)
        .select_related("assessment", "agent_run", "parent_plan")
        .order_by("-created_at")
    )


def _doctor_queryset():
    return (
        WellnessPlan.objects.select_related(
            "assessment", "agent_run", "user", "parent_plan", "assignment"
        )
        .filter(doctor_status=DoctorReviewStatus.PENDING,
                assignment__patient_profile__user_id=F('user_id'), assignment__ended_at__isnull=True)
        .exclude(revisions__isnull=False)
        .order_by("-created_at")
    )


class PatientProfileView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        profile, _created = PatientProfile.objects.get_or_create(user=self.request.user)
        return profile

    def get(self, request):
        serializer = PatientProfileSerializer(self.get_object())
        return Response(serializer.data)

    @transaction.atomic
    def put(self, request):
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        serializer = PatientProfileSerializer(self.get_object(), data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @transaction.atomic
    def patch(self, request):
        get_user_model().objects.select_for_update().get(pk=request.user.pk)
        serializer = PatientProfileSerializer(self.get_object(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class DoctorAssignmentListCreateView(APIView):
    permission_classes = [permissions.IsAdminUser]

    def get(self, request):
        assignments = DoctorAssignment.objects.select_related(
            "patient_profile", "doctor"
        ).order_by("-created_at")
        return Response(DoctorAssignmentSerializer(assignments, many=True).data)

    @transaction.atomic
    def post(self, request):
        serializer = DoctorAssignmentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        get_user_model().objects.select_for_update().get(pk=serializer.validated_data['patient_profile'].user_id)
        from apps.doctors.models import DoctorProfile
        doctor = DoctorProfile.objects.select_for_update().get(pk=serializer.validated_data['doctor'].pk)
        if not verified_doctor(doctor):
            raise PermissionDenied('The assigned doctor is no longer verified.')
        assignment = serializer.save()
        if assignment.active and assignment.ended_at is None:
            for plan in WellnessPlan.objects.select_for_update(of=('self',)).filter(
                user=assignment.patient_profile.user, assignment__isnull=True,
                doctor_status=DoctorReviewStatus.PENDING, doctor_reviews__isnull=True,
            ):
                was_bound = bool(plan.content_fingerprint and plan.content_fingerprint == report_fingerprint(plan))
                plan.assignment = assignment
                if was_bound:
                    plan.content_fingerprint = report_fingerprint(plan)
                plan.save(update_fields=['assignment', 'content_fingerprint', 'updated_at'])
        return Response(
            DoctorAssignmentSerializer(assignment).data,
            status=status.HTTP_201_CREATED,
        )


class AssessmentResultListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        assessments = AssessmentResult.objects.filter(user=request.user).order_by("-created_at")
        return Response(AssessmentResultSerializer(assessments, many=True).data)

    def post(self, request):
        serializer = CanonicalAssessmentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        assessment, created = persist_assessment(request.user, data)
        return Response(AssessmentResultSerializer(assessment).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class LatestAssessmentResultView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        assessment = AssessmentResult.objects.filter(user=request.user).order_by("-created_at", "-pk").first()
        if assessment is None:
            raise NotFound("Assessment result not found.")
        return Response(AssessmentResultSerializer(assessment).data)


def _get_plan_for_user_or_doctor(request, pk: int) -> WellnessPlan:
    queryset = WellnessPlan.objects.select_related("assessment", "agent_run", "user", "parent_plan")
    try:
        plan = queryset.get(pk=pk)
    except WellnessPlan.DoesNotExist as exc:
        raise NotFound("Plan not found.") from exc
    if plan.user_id == request.user.id:
        return plan
    if (
        _is_verified_doctor(request.user)
        and plan.assignment_id
        and plan.assignment.doctor_id == request.user.doctor_profile.id
        and plan.assignment.active
        and plan.assignment.ended_at is None
        and plan.assignment.patient_profile.user_id == plan.user_id
    ):
        return plan
    raise NotFound("Plan not found.")


def _get_plan_for_verified_doctor(request, pk: int) -> WellnessPlan:
    if not _is_verified_doctor(request.user):
        raise PermissionDenied("Verified doctor access is required.")
    return get_object_or_404(
        WellnessPlan.objects.select_related(
            "assessment", "agent_run", "user", "parent_plan", "assignment"
        ).filter(
            assignment__doctor=request.user.doctor_profile,
            assignment__active=True,
            assignment__ended_at__isnull=True,
            assignment__patient_profile__user_id=F('user_id'),
        ),
        pk=pk,
    )


class AgenticPlanListCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = WellnessPlanListSerializer(_patient_queryset(request.user), many=True)
        return Response(serializer.data)

    def post(self, request):
        serializer = AgenticPlanGenerationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        payload = dict(serializer.validated_data)
        if not all(payload.get(field) for field in ("assessment_id", "assessment_version")):
            raise ValidationError({"detail": "Sync all three assessments and send their exact assessment_id and assessment_version."})
        if not payload.get("profile_version"):
            raise ValidationError({"detail": "Reload/save your health profile to obtain its current profile_version."})
        try:
            result = create_wellness_plan(request.user, payload)
        except AgentEngineInputError as exc:
            raise ValidationError(exc.as_dict()) from exc
        except AgentRunFailed as exc:
            return Response(
                {
                    "detail": "Agent execution failed.",
                    "agent_run_id": exc.agent_run.id,
                    "error_code": exc.agent_run.error_code,
                    "error_message": exc.agent_run.error_message,
                },
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(
            WellnessPlanSerializer(result.wellness_plan, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class GenerationStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, generation_id):
        from .models import AgentRun
        from .generation import generation_status
        run = get_object_or_404(AgentRun.objects.filter(user=request.user), request_payload__runtime__generation_id=str(generation_id))
        return Response(generation_status(run))


class AgenticPlanDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk: int):
        plan = _get_plan_for_user_or_doctor(request, pk)
        return Response(WellnessPlanSerializer(plan, context={"request": request}).data)


class AgenticPlanStatusView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk: int):
        plan = _get_plan_for_user_or_doctor(request, pk)
        return Response(WellnessPlanStatusSerializer(plan).data)


class DoctorReviewQueueView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        if not _is_verified_doctor(request.user):
            raise PermissionDenied("Verified doctor access is required.")
        serializer = WellnessPlanListSerializer(
            _doctor_queryset().filter(
                assignment__doctor=request.user.doctor_profile,
                assignment__active=True,
            ),
            many=True,
        )
        return Response(serializer.data)


class DoctorPlanDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk: int):
        from apps.doctors.reports import DoctorReportDetailSerializer
        plan = _get_plan_for_verified_doctor(request, pk)
        response = Response(DoctorReportDetailSerializer(plan, context={"request": request}).data)
        response['Cache-Control'] = 'private, no-store'
        return response


class DoctorApprovePlanView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk: int):
        plan = _get_plan_for_verified_doctor(request, pk)
        serializer = DoctorDecisionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review = record_doctor_review(
            wellness_plan=plan,
            doctor=request.user.doctor_profile,
            decision=DoctorReviewStatus.APPROVED,
            feedback=serializer.validated_data.get("feedback", ""),
            comments=serializer.validated_data.get("comments", ""),
            expected_version=serializer.validated_data['version'],
            expected_content_fingerprint=serializer.validated_data['content_fingerprint'],
            acknowledge_warnings=serializer.validated_data['acknowledge_warnings'],
        )
        plan.refresh_from_db()
        return Response(
            {
                "plan": WellnessPlanStatusSerializer(plan).data,
                "review": DoctorReviewSerializer(review).data,
            }
        )


class DoctorRequestChangesView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk: int):
        plan = _get_plan_for_verified_doctor(request, pk)
        serializer = DoctorChangesRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        revision = create_plan_revision(
            parent_plan=plan, doctor=request.user.doctor_profile,
            expected_version=serializer.validated_data['version'],
            expected_content_fingerprint=serializer.validated_data['content_fingerprint'],
            feedback=serializer.validated_data['feedback'],
            comments=serializer.validated_data.get('comments', ''),
            diet_plan=serializer.validated_data.get('diet_plan'),
            lifestyle_plan=serializer.validated_data.get('lifestyle_plan'),
        )
        return Response(
            {
                "review": DoctorReviewSerializer(revision.origin_review).data,
                "revision": WellnessPlanSerializer(revision, context={"request": request}).data,
            },
            status=status.HTTP_201_CREATED,
        )


class DoctorRejectPlanView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk: int):
        plan = _get_plan_for_verified_doctor(request, pk)
        serializer = DoctorDecisionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        review = record_doctor_review(
            wellness_plan=plan,
            doctor=request.user.doctor_profile,
            decision=DoctorReviewStatus.REJECTED,
            feedback=serializer.validated_data.get("feedback", ""),
            comments=serializer.validated_data.get("comments", ""),
            expected_version=serializer.validated_data['version'],
            expected_content_fingerprint=serializer.validated_data['content_fingerprint'],
        )
        plan.refresh_from_db()
        return Response(
            {
                "plan": WellnessPlanStatusSerializer(plan).data,
                "review": DoctorReviewSerializer(review).data,
            }
        )


class ApprovedPDFRenderer(BaseRenderer):
    media_type = 'application/pdf'
    format = 'pdf'
    charset = None

    def render(self, data, accepted_media_type=None, renderer_context=None):
        return data if isinstance(data, bytes) else JSONRenderer().render(data)


class ApprovedReportQuery(request_serializers.Serializer):
    version = request_serializers.IntegerField(min_value=1, required=False)
    content_fingerprint = request_serializers.RegexField(r'^[0-9a-f]{64}$', required=False)

    def validate(self, attrs):
        if ('version' in attrs) != ('content_fingerprint' in attrs):
            raise ValidationError('Supply version and content_fingerprint together.')
        return attrs


class AgenticPlanReportView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    renderer_classes = [ApprovedPDFRenderer, JSONRenderer]

    def finalize_response(self, request, response, *args, **kwargs):
        # Authentication/permission/validation errors are always JSON, including
        # when a caller requested a PDF. They must never masquerade as a document.
        if isinstance(response, Response):
            request.accepted_renderer = JSONRenderer()
            request.accepted_media_type = 'application/json'
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'private, no-store, max-age=0'
        response['Pragma'] = 'no-cache'
        response['X-Content-Type-Options'] = 'nosniff'
        return response

    def get(self, request, pk: int):
        from django.http import HttpResponse
        from .approved_pdf import approved_metadata, approved_pdf
        query = ApprovedReportQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        expected = query.validated_data
        if request.accepted_renderer.format == 'json':
            report = approved_metadata(request.user, pk, expected.get('version'), expected.get('content_fingerprint'))
            return Response(FinalReportSerializer(report, context={'request':request}).data)
        artifact = approved_pdf(request.user, pk, expected.get('version'), expected.get('content_fingerprint'))
        response = HttpResponse(artifact.data, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="VedAmrit-Approved-Plan-{artifact.plan_id}-v{artifact.version}.pdf"'
        response['X-Report-Version'] = str(artifact.version)
        response['X-Report-Content-SHA256'] = artifact.content_fingerprint
        response['X-Report-PDF-SHA256'] = artifact.pdf_sha256
        response['X-Report-Review-ID'] = str(artifact.review_id)
        return response


class AgenticPlanDraftPdfView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk: int):
        from django.http import HttpResponse
        from .draft_pdf import development_preview, pdf_block_reasons, render_draft_pdf
        if not development_preview(request):
            raise PermissionDenied("Draft PDF export is available only in development preview.")
        plan = get_object_or_404(_patient_queryset(request.user), pk=pk)
        reasons = pdf_block_reasons(plan)
        if reasons:
            return Response({"detail": "Personalized PDF is blocked until review requirements are resolved.",
                             "reasons": reasons}, status=status.HTTP_409_CONFLICT)
        try:
            data = render_draft_pdf(plan)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
        # A concurrent profile/assessment update or review must not publish a stale export.
        refreshed = get_object_or_404(_patient_queryset(request.user), pk=pk)
        reasons = pdf_block_reasons(refreshed)
        if reasons:
            return Response({"detail": "Plan eligibility changed during PDF export.", "reasons": reasons},
                            status=status.HTTP_409_CONFLICT)
        response = HttpResponse(data, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="VedAmrit-Draft-Plan-{plan.pk}-v{plan.version}.pdf"'
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response
