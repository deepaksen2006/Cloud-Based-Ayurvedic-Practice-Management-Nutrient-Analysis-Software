"""Doctor workspace reads use the same verified assignment policy as decisions."""
from django.db import transaction
from django.db.models import F, Exists, OuterRef
from rest_framework import serializers, permissions
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import DoctorProfile
from .views import PrivateResponseMixin
from apps.agentic_reports.models import WellnessPlan
from apps.agentic_reports.review_integrity import verified_doctor, latest_version, binding_is_current, review_validation
from apps.agentic_reports.serializers import WellnessPlanListSerializer, WellnessPlanSerializer


def scoped_reports(user):
    doctor = DoctorProfile.objects.filter(user=user).first()
    if not verified_doctor(doctor):
        raise PermissionDenied('Verified active doctor access is required.')
    return WellnessPlan.objects.filter(assignment__doctor=doctor, assignment__active=True,
        assignment__ended_at__isnull=True, assignment__patient_profile__user_id=F('user_id')).exclude(user=user).select_related(
        'assessment', 'agent_run', 'assignment', 'parent_plan', 'user').prefetch_related('doctor_reviews__doctor').order_by('-created_at', '-pk')


class DoctorReportListSerializer(WellnessPlanListSerializer):
    patient_label = serializers.SerializerMethodField()
    latest_version = serializers.SerializerMethodField()

    def get_patient_label(self, obj):
        snapshot = obj.agent_run.request_payload.get('patient_profile') if obj.agent_run_id else None
        return (snapshot or {}).get('name') or f'Assigned patient #{obj.user_id}'

    def get_latest_version(self, obj):
        return latest_version(obj)

    class Meta(WellnessPlanListSerializer.Meta):
        fields = WellnessPlanListSerializer.Meta.fields + ['patient_label', 'latest_version']


class DoctorReportDetailSerializer(WellnessPlanSerializer):
    patient_label = serializers.SerializerMethodField()
    review_capabilities = serializers.SerializerMethodField()

    def get_patient_label(self, obj):
        return DoctorReportListSerializer().get_patient_label(obj)

    def get_review_capabilities(self, obj):
        current = latest_version(obj) and binding_is_current(obj)
        failures, warnings = review_validation(obj) if obj.agent_run_id else (['Generation is unavailable.'], [])
        pending = obj.doctor_status == 'PENDING'
        return {'latest_version':latest_version(obj), 'can_approve':current and pending and not failures,
                'can_reject':current and pending, 'can_request_revision':current and obj.doctor_status in {'PENDING','APPROVED'},
                'requires_warning_acknowledgement':bool(warnings or obj.validation_status == 'REVIEW_REQUIRED')}

    class Meta(WellnessPlanSerializer.Meta):
        fields = WellnessPlanSerializer.Meta.fields + ['patient_label', 'review_capabilities']


class DoctorReportsView(PrivateResponseMixin, APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        reports = scoped_reports(request.user)
        category = request.query_params.get('status', 'ALL')
        if category not in {'ALL','PENDING','APPROVED','REJECTED','CHANGES_REQUESTED'}:
            raise ValidationError({'status':'Unknown report status.'})
        # Keep revisions/audit versions in history. Status filtering uses the same
        # effective state as patient responses, so stale approvals are never approved.
        if category == 'PENDING':
            reports = reports.filter(doctor_status='PENDING').annotate(newer=Exists(
                WellnessPlan.objects.filter(lineage_id=OuterRef('lineage_id'), version__gt=OuterRef('version')))).filter(newer=False)
        elif category in {'APPROVED','CHANGES_REQUESTED'}:
            from apps.agentic_reports.review_integrity import effective_doctor_status
            # Workspace scale is bounded by pagination on output; qualification of
            # large practice queues remains a separate performance task.
            candidates = reports.filter(doctor_status__in=['APPROVED','CHANGES_REQUESTED'])
            reports = [plan for plan in candidates if effective_doctor_status(plan) == category]
        elif category != 'ALL':
            reports = reports.filter(doctor_status=category)
        pager = PageNumberPagination(); pager.page_size = 20
        page = pager.paginate_queryset(reports, request, view=self)
        return pager.get_paginated_response(DoctorReportListSerializer(page, many=True, context={'request':request}).data)


class DoctorReportHistoryView(PrivateResponseMixin, APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        from django.shortcuts import get_object_or_404
        reports = scoped_reports(request.user)
        selected = get_object_or_404(reports, pk=pk)
        pager = PageNumberPagination(); pager.page_size = 20
        versions = pager.paginate_queryset(reports.filter(lineage_id=selected.lineage_id).order_by('-version'), request, view=self)
        # Each version stays individually scoped; historical assignment does not
        # grant access to versions now assigned to a different doctor.
        return pager.get_paginated_response(DoctorReportDetailSerializer(versions, many=True, context={'request':request}).data)
