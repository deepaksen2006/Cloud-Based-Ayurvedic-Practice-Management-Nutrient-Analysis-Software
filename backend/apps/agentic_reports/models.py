from __future__ import annotations

import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.utils import timezone

from apps.doctors.models import DoctorProfile


class AgentRunStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    RUNNING = "RUNNING", "Running"
    COMPLETED = "COMPLETED", "Completed"
    FAILED = "FAILED", "Failed"


class ValidationStatus(models.TextChoices):
    PASS = "PASS", "Pass"
    REVIEW_REQUIRED = "REVIEW_REQUIRED", "Review required"
    FAIL = "FAIL", "Fail"


class DoctorReviewStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    APPROVED = "APPROVED", "Approved"
    CHANGES_REQUESTED = "CHANGES_REQUESTED", "Changes requested"
    REJECTED = "REJECTED", "Rejected"


class PatientProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="patient_profile",
    )
    name = models.CharField(max_length=180, blank=True)
    age = models.PositiveSmallIntegerField(
        blank=True,
        null=True,
        validators=[MinValueValidator(1), MaxValueValidator(120)],
    )
    date_of_birth = models.DateField(blank=True, null=True)
    gender = models.CharField(max_length=40, blank=True)
    height_cm = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(Decimal("50.00")), MaxValueValidator(Decimal("250.00"))],
    )
    weight_kg = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(Decimal("10.00")), MaxValueValidator(Decimal("300.00"))],
    )
    dietary_preference = models.CharField(max_length=80, blank=True)
    goal = models.CharField(max_length=120, blank=True)
    activity_level = models.CharField(max_length=80, blank=True)
    allergies = models.JSONField(blank=True, null=True, default=None)
    intolerances = models.JSONField(blank=True, null=True, default=None)
    foods_to_avoid = models.JSONField(blank=True, null=True, default=None)
    health_conditions = models.JSONField(blank=True, null=True, default=None)
    current_medicines = models.JSONField(blank=True, null=True, default=None)
    medicine_allergies = models.JSONField(blank=True, null=True, default=None)
    medication_restrictions = models.JSONField(blank=True, null=True, default=None)
    doctor_restrictions = models.JSONField(blank=True, null=True, default=None)
    pregnancy_status = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["user_id"]
        indexes = [
            models.Index(fields=["user"]),
        ]

    def clean(self) -> None:
        list_fields = [
            "allergies",
            "intolerances",
            "foods_to_avoid",
            "health_conditions",
            "current_medicines",
            "medicine_allergies",
            "medication_restrictions",
            "doctor_restrictions",
        ]
        errors = {}
        for field in list_fields:
            value = getattr(self, field)
            if value is None:
                continue
            if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
                errors[field] = "Expected a list of strings, [] for none, or null when not answered."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        label = self.name or f"user {self.user_id}"
        return f"PatientProfile for {label}"


class AssessmentResult(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="agentic_assessment_results",
    )
    prakriti_result = models.JSONField()
    vikriti_result = models.JSONField()
    agni_result = models.JSONField()
    canonical_payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "-created_at"]),
        ]

    def __str__(self) -> str:
        return f"AssessmentResult {self.pk} for user {self.user_id}"


class AgentRun(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="agentic_runs",
    )
    assessment = models.ForeignKey(
        AssessmentResult,
        on_delete=models.PROTECT,
        related_name="agent_runs",
    )
    status = models.CharField(
        max_length=20,
        choices=AgentRunStatus.choices,
        default=AgentRunStatus.PENDING,
        db_index=True,
    )
    started_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(blank=True, null=True)
    error_code = models.CharField(max_length=120, blank=True)
    error_message = models.TextField(blank=True)
    error_details = models.JSONField(default=dict, blank=True)
    rag_status = models.JSONField(default=dict, blank=True)
    request_payload = models.JSONField(default=dict, blank=True)
    response_payload = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["user", "-started_at"]),
            models.Index(fields=["assessment", "status"]),
        ]

    def mark_completed(self, response_payload: dict, rag_status: dict | None = None) -> None:
        self.status = AgentRunStatus.COMPLETED
        self.completed_at = timezone.now()
        self.response_payload = response_payload
        self.rag_status = rag_status or {}
        self.save(update_fields=["status", "completed_at", "response_payload", "rag_status"])

    def mark_failed(
        self,
        *,
        code: str,
        message: str,
        details: dict | None = None,
        response_payload: dict | None = None,
        rag_status: dict | None = None,
    ) -> None:
        self.status = AgentRunStatus.FAILED
        self.completed_at = timezone.now()
        self.error_code = code
        self.error_message = message
        self.error_details = details or {}
        self.response_payload = response_payload or {}
        self.rag_status = rag_status or {}
        self.save(
            update_fields=[
                "status",
                "completed_at",
                "error_code",
                "error_message",
                "error_details",
                "response_payload",
                "rag_status",
            ]
        )

    def __str__(self) -> str:
        return f"AgentRun {self.pk} ({self.status})"

    @property
    def wellness_plan(self):
        # Preserve generation retry/status callers while revisions share provenance.
        return self.wellness_plan_versions.filter(parent_plan__isnull=True).first()


class DoctorAssignment(models.Model):
    patient_profile = models.ForeignKey(
        PatientProfile,
        on_delete=models.PROTECT,
        related_name="doctor_assignments",
    )
    doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.PROTECT,
        related_name="patient_assignments",
    )
    active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["patient_profile", "doctor"],
                condition=models.Q(active=True),
                name="unique_active_patient_doctor_assignment",
            ),
        ]
        indexes = [
            models.Index(fields=["doctor", "active"]),
            models.Index(fields=["patient_profile", "active"]),
        ]

    def __str__(self) -> str:
        return f"Assignment patient={self.patient_profile_id} doctor={self.doctor_id}"


class WellnessPlan(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="wellness_plans",
    )
    assessment = models.ForeignKey(
        AssessmentResult,
        on_delete=models.PROTECT,
        related_name="wellness_plans",
    )
    agent_run = models.ForeignKey(
        AgentRun,
        on_delete=models.PROTECT,
        related_name="wellness_plan_versions",
        blank=True,
        null=True,
    )
    assignment = models.ForeignKey(
        DoctorAssignment,
        on_delete=models.PROTECT,
        related_name="wellness_plans",
        blank=True,
        null=True,
    )
    lineage_id = models.UUIDField(default=uuid.uuid4, db_index=True)
    parent_plan = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="revisions",
        blank=True,
        null=True,
    )
    version = models.PositiveIntegerField(default=1)
    content_fingerprint = models.CharField(max_length=64, blank=True, editable=False)
    origin_review = models.ForeignKey(
        "DoctorReview", on_delete=models.PROTECT, null=True, blank=True,
        related_name="created_revisions",
    )
    diet_plan = models.JSONField(default=dict, blank=True)
    lifestyle_plan = models.JSONField(default=dict, blank=True)
    assessment_summary = models.JSONField(default=dict, blank=True)
    validation = models.JSONField(default=dict, blank=True)
    validation_status = models.CharField(
        max_length=24,
        choices=ValidationStatus.choices,
        default=ValidationStatus.REVIEW_REQUIRED,
        db_index=True,
    )
    workflow_status = models.CharField(max_length=80, blank=True)
    doctor_status = models.CharField(
        max_length=24,
        choices=DoctorReviewStatus.choices,
        default=DoctorReviewStatus.PENDING,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["lineage_id", "-version"]
        constraints = [
            models.UniqueConstraint(
                fields=["lineage_id", "version"],
                name="unique_wellness_plan_lineage_version",
            ),
            models.UniqueConstraint(
                fields=["agent_run"], condition=models.Q(parent_plan__isnull=True),
                name="unique_root_plan_agent_run",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["assessment", "lineage_id"]),
            models.Index(fields=["doctor_status", "validation_status"]),
        ]

    def __str__(self) -> str:
        return f"WellnessPlan {self.lineage_id} v{self.version}"

    def save(self, *args, **kwargs):
        from .review_integrity import report_fingerprint
        if self._state.adding:
            self.content_fingerprint = report_fingerprint(self)
            return super().save(*args, **kwargs)
        with transaction.atomic():
            from django.contrib.auth import get_user_model
            owner = type(self).objects.values_list('user_id', flat=True).get(pk=self.pk)
            get_user_model().objects.select_for_update().get(pk=owner)
            previous = type(self).objects.select_for_update().get(pk=self.pk)
            if previous.doctor_reviews.exists() and report_fingerprint(self) != report_fingerprint(previous):
                raise ValidationError("Reviewed content is immutable. Create a new revision.")
            return super().save(*args, **kwargs)

    @property
    def original_plan_id(self):
        if self.parent_plan_id is None:
            return self.pk
        return type(self).objects.filter(lineage_id=self.lineage_id).order_by('version').values_list('pk', flat=True).first()


class ReviewHistoryQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Review history is append-only.")

    def delete(self):
        raise ValidationError("Review history is append-only.")

    def bulk_update(self, *args, **kwargs):
        raise ValidationError("Review history is append-only.")


class DoctorReview(models.Model):
    objects = ReviewHistoryQuerySet.as_manager()
    wellness_plan = models.ForeignKey(
        WellnessPlan,
        on_delete=models.PROTECT,
        related_name="doctor_reviews",
    )
    doctor = models.ForeignKey(
        DoctorProfile,
        on_delete=models.PROTECT,
        related_name="agentic_reviews",
    )
    decision = models.CharField(
        max_length=24,
        choices=DoctorReviewStatus.choices,
        default=DoctorReviewStatus.PENDING,
        db_index=True,
    )
    feedback = models.TextField(blank=True)
    comments = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    plan_version = models.PositiveIntegerField(default=0, editable=False)
    content_fingerprint = models.CharField(max_length=64, blank=True, editable=False)
    provenance = models.JSONField(default=dict, editable=False)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["doctor", "-created_at"]),
            models.Index(fields=["wellness_plan", "decision"]),
        ]

    def __str__(self) -> str:
        return f"DoctorReview {self.pk} ({self.decision})"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Review history is append-only.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Review history is append-only.")


class FinalReport(models.Model):
    wellness_plan = models.OneToOneField(
        WellnessPlan,
        on_delete=models.PROTECT,
        related_name="final_report_record",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="final_wellness_reports",
    )
    report_path = models.CharField(max_length=500)
    report_metadata = models.JSONField(default=dict, blank=True)
    pdf_content = models.BinaryField(default=bytes, blank=True, editable=False)
    pdf_sha256 = models.CharField(max_length=64, blank=True, editable=False)
    finalized_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-finalized_at"]
        indexes = [
            models.Index(fields=["user", "-finalized_at"]),
        ]

    def clean(self) -> None:
        from .review_integrity import approval_is_current
        if not approval_is_current(self.wellness_plan):
            raise ValidationError("Final report requires current, content-bound doctor approval.")
        if self.user_id and self.wellness_plan.user_id and self.user_id != self.wellness_plan.user_id:
            raise ValidationError("Final report user must match the wellness plan user.")

    def save(self, *args, **kwargs):
        if not self._state.adding:
            previous = type(self).objects.get(pk=self.pk)
            if previous.pdf_content and any(getattr(previous, field) != getattr(self, field)
                    for field in ('pdf_content', 'pdf_sha256', 'report_metadata', 'report_path', 'wellness_plan_id', 'user_id')):
                raise ValidationError("An approved PDF artifact is immutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"FinalReport for WellnessPlan {self.wellness_plan_id}"
