"""Durable recovery for synchronous generation, using existing AgentRun JSON."""
from django.db import transaction
from django.contrib.auth import get_user_model
from rest_framework.exceptions import APIException
from .assessment_sync import content_version, AssessmentConflict
from .models import AgentRun, AgentRunStatus
from agent_engine.gender import normalize_gender


def canonical_profile_payload(payload):
    result = dict(payload)
    result.setdefault('date_of_birth', None)
    if "gender" in result:
        result["gender"] = normalize_gender(result["gender"])
    return result


def profile_payload(profile):
    fields = ("name", "age", "gender", "dietary_preference", "goal", "activity_level", "allergies",
              "foods_to_avoid", "health_conditions", "current_medicines", "medicine_allergies",
              "medication_restrictions", "doctor_restrictions")
    result = {field: getattr(profile, field) for field in fields}
    result.update(height_cm=float(profile.height_cm) if profile.height_cm is not None else None,
                  weight_kg=float(profile.weight_kg) if profile.weight_kg is not None else None,
                  date_of_birth=profile.date_of_birth.isoformat() if profile.date_of_birth else None,
                  food_intolerances=profile.intolerances, pregnancy_information=profile.pregnancy_status)
    return canonical_profile_payload(result)


def profile_version(profile):
    return content_version(profile_payload(profile))


def compatible_profile_version(run):
    """Read-only semantic version of an authentic old or new snapshot.

    Keep the original payload/hash intact. Never promote a mismatched snapshot
    merely because its normalized content happens to match today's profile.
    """
    if run is None:
        return None
    payload = run.request_payload or {}
    snapshot = payload.get("patient_profile")
    declared = (payload.get("runtime") or {}).get("profile_version")
    if not isinstance(snapshot, dict) or not isinstance(declared, str):
        return None
    try:
        if content_version(snapshot) != declared:
            return None
        return content_version(canonical_profile_payload(snapshot))
    except (TypeError, ValueError):
        return None


def inputs_current(plan):
    from .assessment_sync import assessment_version
    from .models import AssessmentResult, PatientProfile
    latest = AssessmentResult.objects.filter(user_id=plan.user_id).order_by("-created_at", "-pk").first()
    profile = PatientProfile.objects.filter(user_id=plan.user_id).first()
    runtime = (plan.agent_run.request_payload.get("runtime") or {}) if plan.agent_run_id else {}
    return bool(latest and profile and latest.pk == plan.assessment_id
                and latest.user_id == plan.assessment.user_id
                and assessment_version(latest) == runtime.get("assessment_version")
                and plan.agent_run_id and plan.agent_run.user_id == plan.user_id
                and plan.agent_run.assessment_id == plan.assessment_id
                and content_version(plan.agent_run.request_payload.get('assessment')) == runtime.get('assessment_version')
                and profile_version(profile) == compatible_profile_version(plan.agent_run))


def generation_fingerprint(payload, *, canonical=True):
    values = {key: payload.get(key, 7 if key == "plan_days" else None)
              for key in ("patient_profile", "assessment", "plan_days")}
    if canonical and isinstance(values["patient_profile"], dict):
        values["patient_profile"] = canonical_profile_payload(values["patient_profile"])
    return content_version(values)


class GenerationPending(APIException):
    status_code = 202
    default_detail = "Generation is already running. Check generation status instead of starting another run."


@transaction.atomic
def claim_generation(user, assessment, engine_payload, generation_id):
    get_user_model().objects.select_for_update().get(pk=user.pk)
    fingerprint = generation_fingerprint(engine_payload)
    if generation_id:
        existing = AgentRun.objects.filter(user=user, request_payload__runtime__generation_id=str(generation_id)).first()
        if existing:
            saved = existing.request_payload
            if (saved["runtime"].get("generation_fingerprint") != generation_fingerprint(saved, canonical=False)
                    or generation_fingerprint(saved) != fingerprint):
                raise AssessmentConflict("This generation ID belongs to different patient inputs. Reload profile/assessments before generating again.")
            return existing, False
    engine_payload["runtime"].update(generation_id=str(generation_id) if generation_id else None,
                                     generation_fingerprint=generation_fingerprint(engine_payload, canonical=False))
    return AgentRun.objects.create(user=user, assessment=assessment, status=AgentRunStatus.RUNNING, request_payload=engine_payload), True


def generation_status(run):
    plan = getattr(run, "wellness_plan", None)
    runtime = run.request_payload.get("runtime") or {}
    return {"generation_id": runtime.get("generation_id"), "status": run.status, "plan_id": plan.pk if plan else None,
            "assessment_id": run.assessment_id, "assessment_version": runtime.get("assessment_version"),
            "profile_version": compatible_profile_version(run), "error_code": run.error_code,
            "message": "Generation failed. Review the profile/assessment and start a new attempt." if run.status == AgentRunStatus.FAILED else ""}
