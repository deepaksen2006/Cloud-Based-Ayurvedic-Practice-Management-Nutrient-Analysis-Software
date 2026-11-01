"""Read-only generated Kotlin presentation export, never a scoring engine."""
import hashlib
import json
from pathlib import Path

from .errors import GatewayError

MANIFEST = Path(__file__).with_name("data") / "manifest.json"
ROOT = Path(__file__).resolve().parents[3]


def load_manifest():
    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf8"))
        version = manifest.pop("bank_version")
        raw = json.dumps(manifest, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf8")
        if hashlib.sha256(raw).hexdigest() != version or manifest["schema_version"] != 1 or manifest["presentation_locale"] != "en":
            raise ValueError("Invalid generated export")
        if set(c["id"] for c in manifest["components"]) != {"prakriti", "vikriti", "agni"}:
            raise ValueError("Unexpected components")
        # Source checkout fails closed on native changes. Backend-only deployment
        # verifies the packaged artifact digest; CI must run the Kotlin --check.
        if (ROOT / "app/src").is_dir():
            for path, digest in manifest["sources"].items():
                if not path.startswith("app/src/main/java/com/example/vedaahar/") or ".." in Path(path).parts:
                    raise ValueError("Invalid source reference")
                if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != digest:
                    raise ValueError("Stale native export")
        manifest["bank_version"] = version
        return manifest
    except (OSError, ValueError, KeyError, TypeError):
        raise GatewayError("manifest_unavailable", 503, True) from None


def resolve(manifest, component, question_id):
    for block in manifest["components"]:
        if block["id"] == component:
            for question in block["questions"]:
                if question["id"] == question_id:
                    return {"component": component, **question}
    raise GatewayError("unknown_question")
