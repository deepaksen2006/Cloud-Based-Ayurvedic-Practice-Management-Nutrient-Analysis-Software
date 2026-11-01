"""Stateless signed question capabilities; no audio/transcript/server session store."""
from uuid import uuid4

from django.conf import settings
from django.core import signing

from apps.agentic_reports.assessment_sync import assessment_version
from apps.agentic_reports.models import AssessmentResult
from .contracts import load_manifest, resolve
from .errors import GatewayError
from .translations import localized_question, load_catalog

SALT = "vedamrit.voice.question-context.v1"


def check_assessment(user, value):
    if value.get("assessment_id") is None:
        return
    assessment = AssessmentResult.objects.filter(user=user, pk=value["assessment_id"]).first()
    if assessment is None:
        raise GatewayError("not_found", 404)
    if assessment_version(assessment) != value["assessment_version"]:
        raise GatewayError("stale_assessment", 409)


def issue(user, data):
    manifest = load_manifest()
    if data["bank_version"] != manifest["bank_version"]:
        raise GatewayError("bank_mismatch", 409)
    question = resolve(manifest, data["component"], data["question_id"])
    if data.get("question_locale") == "hi":
        localized_question(data, question)
    check_assessment(user, data)
    value = {**data, "client_assessment_id": str(data["client_assessment_id"]), "owner": user.pk,
             "locale": "hi" if data["locale"].startswith("hi") else "en", "revision": 0,
             "context_id": str(uuid4()), "schema": 1}
    token = signing.dumps(value, key=settings.VOICE_CONTEXT_SIGNING_KEY, salt=SALT, compress=False)
    result = {"context": token, "expires_in_seconds": settings.VOICE_CONTEXT_MAX_AGE,
              **public_binding(value), "question_locale": value.get("question_locale", "en"), "question": question}
    if value.get("question_locale") == "hi":
        catalog = load_catalog()
        result.update(translation_version=catalog["translation_version"], translation_preview=catalog["preview"])
    return result


def validate(user, token):
    if not isinstance(token, str) or not 1 <= len(token) <= 4096:
        raise GatewayError("invalid_context")
    try:
        value = signing.loads(token, key=settings.VOICE_CONTEXT_SIGNING_KEY, salt=SALT, max_age=settings.VOICE_CONTEXT_MAX_AGE,
                              fallback_keys=[])
    except signing.SignatureExpired:
        raise GatewayError("context_expired", 410) from None
    except (signing.BadSignature, ValueError, TypeError):
        raise GatewayError("invalid_context") from None
    if not isinstance(value, dict) or value.get("owner") != user.pk:
        # Staff/doctor status never overrides the owner, including superusers.
        raise GatewayError("not_found", 404)
    manifest = load_manifest()
    if value.get("schema") != 1 or value.get("bank_version") != manifest["bank_version"]:
        raise GatewayError("bank_mismatch", 409)
    question = resolve(manifest, value["component"], value["question_id"])
    if value.get("question_locale", "en") == "hi":
        localized_question(value, question)
    check_assessment(user, value)
    return value, question


def public_binding(value):
    return {k: value[k] for k in ("context_id", "client_assessment_id", "bank_version", "locale", "revision")}
