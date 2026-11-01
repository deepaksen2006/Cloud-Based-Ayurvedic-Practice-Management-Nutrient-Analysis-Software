"""Presentation-only Hindi catalog, bound to the unchanged native manifest.

Drafts require an explicit local DEBUG preview. Nothing here scores answers or
certifies linguistic/clinical equivalence; that requires the human receipt.
"""
import hashlib
from datetime import datetime
from pathlib import Path

from django.conf import settings

from .client import strict_json
from .contracts import load_manifest
from .errors import GatewayError

CATALOG = Path(__file__).with_name("data") / "hi.json"
REVIEW = Path(__file__).with_name("data") / "hi.review.json"


def load_catalog(require_enabled=True):
    try:
        raw = CATALOG.read_bytes()
        if len(raw) > 128 * 1024:
            raise ValueError()
        value, receipt = strict_json(raw), strict_json(REVIEW.read_bytes())
        manifest = load_manifest()
        digest = hashlib.sha256(raw).hexdigest()
        if (value["schema_version"] != 1 or value["locale"] != "hi"
                or value["canonical_bank_version"] != manifest["bank_version"]
                or receipt["translation_sha256"] != digest
                or receipt["canonical_bank_version"] != manifest["bank_version"]):
            raise ValueError()
        if [c["id"] for c in value["components"]] != [c["id"] for c in manifest["components"]]:
            raise ValueError()
        for translated, native in zip(value["components"], manifest["components"]):
            if [q["id"] for q in translated["questions"]] != [q["id"] for q in native["questions"]]:
                raise ValueError()
            for q, original in zip(translated["questions"], native["questions"]):
                if [o["id"] for o in q["options"]] != [o["id"] for o in original["options"]]:
                    raise ValueError()
                for text in [q["prompt"], *(o["label"] for o in q["options"])]:
                    if not isinstance(text, str) or not text.strip() or len(text) > 1000 or not any("\u0900" <= ch <= "\u097f" for ch in text):
                        raise ValueError()
        status = receipt["status"]
        if status not in ("pending_human_review", "human_reviewed"):
            raise ValueError()
        approved = status == "human_reviewed"
        if approved:
            if not isinstance(receipt.get("reviewer"), str) or not receipt["reviewer"].strip():
                raise ValueError()
            if datetime.fromisoformat(receipt["reviewed_at"]).tzinfo is None:
                raise ValueError()
        preview = bool(not approved and settings.DEBUG and getattr(settings, "VOICE_HINDI_TRANSLATION_PREVIEW", False))
        if require_enabled and not (approved or preview):
            raise GatewayError("translation_unavailable", 422)
        return {**value, "translation_version": digest, "review_status": status, "approved": approved,
                "preview": preview, "enabled": approved or preview}
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        raise GatewayError("translation_unavailable", 422) from None


def localized_question(context, canonical):
    if context.get("question_locale", "en") != "hi":
        return canonical
    catalog = load_catalog()
    if context.get("translation_version") != catalog["translation_version"]:
        raise GatewayError("translation_mismatch", 409)
    for c in catalog["components"]:
        if c["id"] == canonical["component"]:
            for q in c["questions"]:
                if q["id"] == canonical["id"]:
                    return {"component": canonical["component"], **q}
    raise GatewayError("translation_unavailable", 422)


def metadata():
    try:
        value = load_catalog(require_enabled=False)
        return {k: value[k] for k in ("translation_version", "review_status", "approved", "preview", "enabled")}
    except GatewayError:
        return {"enabled": False, "review_status": "unavailable"}
