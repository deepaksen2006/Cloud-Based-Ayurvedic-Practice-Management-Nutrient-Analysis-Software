from __future__ import annotations

from rest_framework import serializers

from apps.agentic_reports.models import (
    AgentRun,
    AssessmentResult,
    DoctorAssignment,
    DoctorReview,
    DoctorReviewStatus,
    FinalReport,
    PatientProfile,
    WellnessPlan,
)


class DoctorAssignmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = DoctorAssignment
        fields = [
            "id",
            "patient_profile",
            "doctor",
            "active",
            "created_at",
            "ended_at",
        ]
        read_only_fields = ["id", "created_at"]

    def validate_doctor(self, doctor):
        from .review_integrity import verified_doctor
        if not verified_doctor(doctor):
            raise serializers.ValidationError("Only verified doctors can be assigned patients.")
        return doctor


class AgenticPlanGenerationRequestSerializer(serializers.Serializer):
    generation_id = serializers.UUIDField(required=False)
    profile_version = serializers.RegexField(r"^[0-9a-f]{64}$", required=False)
    assessment_id = serializers.IntegerField(required=False, min_value=1)
    assessment_version = serializers.RegexField(r"^[0-9a-f]{64}$", required=False)
    patient_profile = serializers.DictField(required=False, write_only=True)
    assessment = serializers.DictField(required=False)
    assessments = serializers.DictField(required=False)
    assessment_profile = serializers.DictField(required=False)
    plan_days = serializers.IntegerField(required=False, min_value=1, max_value=7)
    runtime = serializers.DictField(required=False)
    user_id = serializers.IntegerField(required=False, write_only=True)
    doctor_id = serializers.IntegerField(required=False, write_only=True)

    def validate(self, attrs):
        if ("assessment_id" in attrs) != ("assessment_version" in attrs):
            raise serializers.ValidationError("assessment_id and assessment_version must be supplied together.")
        attrs.pop("user_id", None)
        attrs.pop("doctor_id", None)
        # Runtime paths/datasets are server configuration, never patient input.
        attrs.pop("runtime", None)
        return attrs


class AssessmentResultSerializer(serializers.ModelSerializer):
    assessment_version = serializers.SerializerMethodField()
    submission_id = serializers.SerializerMethodField()

    def get_assessment_version(self, obj):
        from .assessment_sync import assessment_version
        return assessment_version(obj)

    def get_submission_id(self, obj):
        return (obj.canonical_payload.get("sync") or {}).get("submission_id")
    class Meta:
        model = AssessmentResult
        fields = [
            "id",
            "assessment_version",
            "submission_id",
            "prakriti_result",
            "vikriti_result",
            "agni_result",
            "canonical_payload",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


def _canonical_assessment_block(attrs):
    return (
        attrs.get("assessment")
        or attrs.get("assessments")
        or attrs.get("assessment_profile")
        or attrs
    )


def _canonical_result(block, name):
    for key in (name, f"{name}_result"):
        value = block.get(key)
        if value is None:
            continue
        if not isinstance(value, dict):
            raise serializers.ValidationError({
                key: "Expected the canonical Android result as a JSON object."
            })
        return value
    raise serializers.ValidationError({
        name: f"Canonical Android {name.title()} result is required."
    })


def _require_any(result, fields, label):
    if not any(result.get(field) not in (None, "", [], {}) for field in fields):
        raise serializers.ValidationError({
            label: f"Canonical Android assessment data is missing {label}."
        })


def _validate_canonical_assessments(prakriti, vikriti, agni):
    _require_any(
        prakriti,
        ("prakritiType", "constitution", "primaryDosha", "primary_dosha"),
        "prakriti.prakritiType",
    )
    _require_any(vikriti, ("dominantDosha", "dominant_dosha"), "vikriti.dominantDosha")
    _require_any(agni, ("dominantAgni", "status", "displayResult"), "agni.dominantAgni")
    for name, result in (("prakriti", prakriti), ("vikriti", vikriti), ("agni", agni)):
        if not isinstance(result.get("scores"), dict):
            raise serializers.ValidationError({
                f"{name}.scores": "Canonical Android scores must be present as a JSON object."
            })


class CanonicalAssessmentRequestSerializer(serializers.Serializer):
    submission_id = serializers.UUIDField(required=False)
    assessment = serializers.DictField(required=False)
    assessments = serializers.DictField(required=False)
    assessment_profile = serializers.DictField(required=False)
    prakriti = serializers.DictField(required=False)
    vikriti = serializers.DictField(required=False)
    agni = serializers.DictField(required=False)
    prakriti_result = serializers.DictField(required=False)
    vikriti_result = serializers.DictField(required=False)
    agni_result = serializers.DictField(required=False)
    symptoms_result = serializers.DictField(required=False)
    user_id = serializers.IntegerField(required=False, write_only=True)

    def validate(self, attrs):
        attrs.pop("user_id", None)
        block = _canonical_assessment_block(attrs)
        prakriti = _canonical_result(block, "prakriti")
        vikriti = _canonical_result(block, "vikriti")
        agni = _canonical_result(block, "agni")
        _validate_canonical_assessments(prakriti, vikriti, agni)
        canonical = {key: value for key, value in block.items() if key not in {"submission_id", "canonical_payload"}}
        attrs["prakriti_result"] = prakriti
        attrs["vikriti_result"] = vikriti
        attrs["agni_result"] = agni
        attrs["canonical_payload"] = canonical
        return attrs


class PatientProfileSerializer(serializers.ModelSerializer):
    profile_version = serializers.SerializerMethodField()

    def get_profile_version(self, obj):
        from .generation import profile_version
        return profile_version(obj)

    def validate_gender(self, value):
        from agent_engine.gender import normalize_gender, SUPPORTED_GENDERS
        canonical = normalize_gender(value)
        # Blank remains an unfinished profile, never an implicit "other".
        if canonical != "" and canonical not in SUPPORTED_GENDERS:
            raise serializers.ValidationError("Use male, female or other; leave blank when unanswered.")
        return canonical

    def to_representation(self, instance):
        from agent_engine.gender import normalize_gender
        data = super().to_representation(instance)
        data["gender"] = normalize_gender(data["gender"])
        return data
    user_id = serializers.IntegerField(source="user.id", read_only=True)
    food_intolerances = serializers.ListField(
        child=serializers.CharField(),
        allow_empty=True,
        allow_null=True,
        required=False,
        write_only=True,
    )
    pregnancy_information = serializers.CharField(
        allow_blank=True,
        required=False,
        write_only=True,
    )

    class Meta:
        model = PatientProfile
        fields = [
            "id",
            "user_id",
            "name",
            "age",
            "date_of_birth",
            "profile_version",
            "gender",
            "height_cm",
            "weight_kg",
            "dietary_preference",
            "goal",
            "activity_level",
            "allergies",
            "intolerances",
            "food_intolerances",
            "foods_to_avoid",
            "health_conditions",
            "current_medicines",
            "medicine_allergies",
            "medication_restrictions",
            "doctor_restrictions",
            "pregnancy_status",
            "pregnancy_information",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "user_id", "created_at", "updated_at"]

    def _normalize_aliases(self, validated_data):
        if "food_intolerances" in validated_data:
            validated_data["intolerances"] = validated_data.pop("food_intolerances")
        if "pregnancy_information" in validated_data:
            validated_data["pregnancy_status"] = validated_data.pop("pregnancy_information")
        return validated_data

    def validate(self, attrs):
        list_fields = [
            "allergies",
            "intolerances",
            "food_intolerances",
            "foods_to_avoid",
            "health_conditions",
            "current_medicines",
            "medicine_allergies",
            "medication_restrictions",
            "doctor_restrictions",
        ]
        errors = {}
        for field in list_fields:
            if field not in attrs:
                continue
            value = attrs[field]
            if value is None:
                continue
            if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
                errors[field] = "Expected a list of strings, [] for none, or null when not answered."
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def create(self, validated_data):
        return super().create(self._normalize_aliases(validated_data))

    def update(self, instance, validated_data):
        return super().update(instance, self._normalize_aliases(validated_data))


class ValidationSerializer(serializers.Serializer):
    status = serializers.CharField(required=False)
    warnings = serializers.ListField(required=False)
    failed_checks = serializers.ListField(required=False)
    issues = serializers.ListField(required=False)


class DoctorReviewSerializer(serializers.ModelSerializer):
    doctor_id = serializers.IntegerField(source="doctor.id", read_only=True)
    doctor_name = serializers.CharField(source="doctor.full_name", read_only=True)

    class Meta:
        model = DoctorReview
        fields = [
            "id",
            "doctor_id",
            "doctor_name",
            "decision",
            "feedback",
            "comments",
            "reviewed_at",
            "created_at",
            "plan_version", "content_fingerprint", "provenance",
        ]
        read_only_fields = fields


def public_rag_status(raw_status):
    if not isinstance(raw_status, dict):
        return {}
    allowed_keys = {
        "available",
        "status",
        "embedding_count",
        "chunk_count",
        "chunks",
        "source_count",
        "sources",
        "fallback",
        "evidence_count",
    }
    sanitized = {
        key: value
        for key, value in raw_status.items()
        if key in allowed_keys and value not in (None, "")
    }
    error = raw_status.get("error")
    if isinstance(error, dict):
        sanitized["error"] = {
            key: value
            for key, value in error.items()
            if key in {"code", "message"} and value not in (None, "")
        }
    return sanitized


class ReviewIntegritySerializerMixin:
    def get_doctor_status(self, obj):
        from .review_integrity import effective_doctor_status
        return effective_doctor_status(obj)

    def get_approval_current(self, obj):
        from .review_integrity import approval_is_current
        return approval_is_current(obj)


class WellnessPlanSerializer(ReviewIntegritySerializerMixin, serializers.ModelSerializer):
    original_plan_id = serializers.IntegerField(read_only=True)
    doctor_status = serializers.SerializerMethodField()
    approval_current = serializers.SerializerMethodField()
    approved_pdf_available = serializers.SerializerMethodField()

    def get_approved_pdf_available(self, obj):
        return self.get_approval_current(obj)
    review_history = DoctorReviewSerializer(source="doctor_reviews", many=True, read_only=True)
    review_checks = serializers.SerializerMethodField()

    def get_review_checks(self, obj):
        request = self.context.get('request')
        if request and request.user.pk != obj.user_id and obj.agent_run_id:
            from .review_integrity import review_validation
            failures, warnings = review_validation(obj)
            return {'failed_checks': failures, 'warnings': warnings}
        return None
    draft_pdf_available = serializers.SerializerMethodField()
    draft_pdf_block_reasons = serializers.SerializerMethodField()

    def get_draft_pdf_available(self, obj):
        return not self.get_draft_pdf_block_reasons(obj)

    def get_draft_pdf_block_reasons(self, obj):
        from .draft_pdf import development_preview, pdf_block_reasons
        if not development_preview(self.context.get("request")):
            return ["Draft PDF export is available only in development preview."]
        return pdf_block_reasons(obj)

    inputs_current = serializers.SerializerMethodField()

    def get_inputs_current(self, obj):
        from .generation import inputs_current
        return inputs_current(obj)

    profile_version = serializers.SerializerMethodField()
    generation_id = serializers.SerializerMethodField()
    draft_view_allowed = serializers.SerializerMethodField()
    draft_label = serializers.SerializerMethodField()

    def get_profile_version(self, obj):
        from .generation import compatible_profile_version
        return compatible_profile_version(obj.agent_run) if obj.agent_run_id else None

    def get_generation_id(self, obj):
        return (obj.agent_run.request_payload.get("runtime") or {}).get("generation_id") if obj.agent_run_id else None

    def get_draft_view_allowed(self, obj):
        from django.conf import settings
        from agent_engine.services.draft_validation import draft_failures
        request = self.context.get("request")
        valid = (obj.validation_status in {"PASS", "REVIEW_REQUIRED"}
                 and (obj.validation or {}).get("draft_view_allowed") is True
                 and not draft_failures(obj.diet_plan, obj.lifestyle_plan,
                    obj.agent_run.request_payload.get("patient_profile") if obj.agent_run_id else None))
        from .review_integrity import approval_is_current, binding_is_current, latest_version
        return bool(valid and (approval_is_current(obj) or (obj.doctor_status == 'PENDING' and
            binding_is_current(obj) and latest_version(obj) and
            settings.DEBUG and settings.AGENTIC_DRAFT_PREVIEW_ENABLED and request
            and request.headers.get("X-VedAmrit-Draft-Preview") == "1")))

    def get_draft_label(self, obj):
        return "Doctor Reviewed" if self.get_approval_current(obj) else "AI-Generated Draft — Not Doctor Reviewed"

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        # Doctor detail endpoints already enforce verification and assignment.
        doctor_review = request and request.user.pk != instance.user_id
        if not doctor_review and not data["draft_view_allowed"]:
            data["diet_plan"] = None
            data["lifestyle_plan"] = None
        elif data.get('diet_plan') and instance.agent_run_id:
            # Existing plans use their authentic saved snapshot, never today's
            # account/profile or a potentially invented generated summary.
            from agent_engine.services.patient_context import attach_context
            data['diet_plan'] = attach_context(data['diet_plan'],
                instance.agent_run.request_payload.get('patient_profile') or {}, data['assessment_summary'])
        return data

    assessment_version = serializers.SerializerMethodField()

    def get_assessment_version(self, obj):
        from .assessment_sync import assessment_version
        return assessment_version(obj.assessment)
    assessment_id = serializers.IntegerField(source="assessment.id", read_only=True)
    agent_run_id = serializers.IntegerField(source="agent_run.id", read_only=True)
    assignment_id = serializers.IntegerField(source="assignment.id", read_only=True)
    rag_status = serializers.SerializerMethodField()
    validation_warnings = serializers.SerializerMethodField()

    class Meta:
        model = WellnessPlan
        fields = [
            "id",
            "assessment_id",
            "assessment_version",
            "agent_run_id",
            "profile_version",
            "generation_id",
            "draft_view_allowed",
            "draft_label",
            "draft_pdf_available",
            "draft_pdf_block_reasons",
            "inputs_current",
            "assignment_id",
            "lineage_id",
            "parent_plan_id",
            "version",
            "content_fingerprint", "origin_review_id", "original_plan_id", "approval_current", "approved_pdf_available", "review_history", "review_checks",
            "assessment_summary",
            "diet_plan",
            "lifestyle_plan",
            "validation",
            "validation_status",
            "validation_warnings",
            "rag_status",
            "doctor_status",
            "workflow_status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_rag_status(self, obj: WellnessPlan):
        return public_rag_status(obj.agent_run.rag_status if obj.agent_run_id else {})

    def get_validation_warnings(self, obj: WellnessPlan):
        validation = obj.validation or {}
        return validation.get("warnings") or validation.get("safety_flags") or []


class WellnessPlanListSerializer(ReviewIntegritySerializerMixin, serializers.ModelSerializer):
    original_plan_id = serializers.IntegerField(read_only=True)
    doctor_status = serializers.SerializerMethodField()
    approval_current = serializers.SerializerMethodField()
    inputs_current = serializers.SerializerMethodField()

    def get_inputs_current(self, obj):
        from .generation import inputs_current
        return inputs_current(obj)

    profile_version = serializers.SerializerMethodField()
    assessment_version = serializers.SerializerMethodField()

    def get_profile_version(self, obj):
        from .generation import compatible_profile_version
        return compatible_profile_version(obj.agent_run) if obj.agent_run_id else None

    def get_assessment_version(self, obj):
        from .assessment_sync import assessment_version
        return assessment_version(obj.assessment)

    assessment_id = serializers.IntegerField(source="assessment.id", read_only=True)
    agent_run_id = serializers.IntegerField(source="agent_run.id", read_only=True)
    assignment_id = serializers.IntegerField(source="assignment.id", read_only=True)

    class Meta:
        model = WellnessPlan
        fields = [
            "id",
            "assessment_id",
            "assessment_version",
            "profile_version",
            "agent_run_id",
            "inputs_current",
            "assignment_id",
            "lineage_id",
            "parent_plan_id",
            "version",
            "content_fingerprint", "origin_review_id", "original_plan_id", "approval_current",
            "validation_status",
            "doctor_status",
            "workflow_status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class WellnessPlanStatusSerializer(ReviewIntegritySerializerMixin, serializers.ModelSerializer):
    doctor_status = serializers.SerializerMethodField()
    approval_current = serializers.SerializerMethodField()
    agent_run_status = serializers.CharField(source="agent_run.status", read_only=True)
    rag_status = serializers.SerializerMethodField()

    class Meta:
        model = WellnessPlan
        fields = [
            "id",
            "version",
            "agent_run_status",
            "content_fingerprint", "approval_current",
            "validation_status",
            "doctor_status",
            "workflow_status",
            "rag_status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_rag_status(self, obj: WellnessPlan):
        return public_rag_status(obj.agent_run.rag_status if obj.agent_run_id else {})


class DoctorDecisionRequestSerializer(serializers.Serializer):
    version = serializers.IntegerField(min_value=1)
    content_fingerprint = serializers.RegexField(r"^[0-9a-f]{64}$")
    acknowledge_warnings = serializers.BooleanField(required=False, default=False)
    feedback = serializers.CharField(required=False, allow_blank=True)
    comments = serializers.CharField(required=False, allow_blank=True)


class DoctorChangesRequestSerializer(DoctorDecisionRequestSerializer):
    feedback = serializers.CharField(required=True, allow_blank=False)
    diet_plan = serializers.DictField(required=False)
    lifestyle_plan = serializers.DictField(required=False)


class FinalReportSerializer(serializers.ModelSerializer):
    report_reference = serializers.SerializerMethodField()

    class Meta:
        model = FinalReport
        fields = [
            "id",
            "wellness_plan_id",
            "report_reference",
            "report_metadata",
            "pdf_sha256",
            "finalized_at",
            "created_at",
        ]
        read_only_fields = fields

    def get_report_reference(self, obj: FinalReport):
        request = self.context.get("request")
        path = f"/api/agentic/plans/{obj.wellness_plan_id}/report/"
        return request.build_absolute_uri(path) if request else path
