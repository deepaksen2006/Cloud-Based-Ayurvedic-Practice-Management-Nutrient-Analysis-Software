"""Explicit real-model question WAV probes; no saved audio or assessment writes.

Uses only the existing synthetic review fixture and JWT-protected Django API.
This is synthesis/contract validation, not human translation/audio approval.
"""
import hashlib
import io
import json
from pathlib import Path
import time
from uuid import uuid4
import wave


def main():
    import httpx
    root = Path(__file__).resolve().parents[1]
    out = root / "output/voice-only-phase9"
    fixture_dir = Path((root / "build/voice-only-current/path.txt").read_text().strip())
    fixture = json.loads((fixture_dir / "login.json").read_text())
    assert fixture["identifier"].startswith("voice-only-") and fixture["identifier"].endswith("@example.invalid")
    report = {"real_models": True, "human_audio_review": "pending", "human_translation_review": "pending",
              "microphone_tests": 0, "audio_saved": False, "checks": []}
    def save():
        (out / "hindi-real-synthesis.json").write_text(json.dumps(report, indent=2))
    with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=35) as client:
        response = client.post("/api/auth/login/", json={k:fixture[k] for k in ("identifier", "password")})
        assert response.status_code == 200 and response.json()["user"]["id"] == fixture["user_id"]
        headers = {"Authorization": "Bearer " + response.json()["access"]}
        catalog = client.get("/api/voice/translations/hi/", headers=headers)
        assert catalog.status_code == 200
        catalog = catalog.json()
        assert ((catalog["preview"] and not catalog["approved"] and catalog["review_status"] == "pending_human_review")
                or (catalog["approved"] and not catalog["preview"] and catalog["review_status"] == "human_reviewed"))
        report["human_translation_review"] = catalog["review_status"]
        report["translation_version"] = catalog["translation_version"]
        manifest = client.get("/api/voice/manifest/", headers=headers).json()
        bank = manifest["bank_version"]
        for component in catalog["components"]:
            for q in component["questions"]:
                context = client.post("/api/voice/contexts/", headers=headers, json={
                    "client_assessment_id": str(uuid4()), "bank_version": bank, "component": component["id"],
                    "question_id": q["id"], "locale": "hi", "question_locale": "hi",
                    "translation_version": catalog["translation_version"]})
                assert context.status_code == 201
                start = time.monotonic()
                audio = client.post("/api/voice/synthesize/", headers=headers,
                                    json={"context": context.json()["context"], "purpose": "question"})
                item = {"component": component["id"], "question_id": q["id"], "http": audio.status_code,
                        "request_seconds": round(time.monotonic()-start, 4)}
                report["checks"].append(item)
                if audio.status_code != 200:
                    item["error_code"] = audio.json().get("error", {}).get("code")
                    save()
                    raise RuntimeError("Hindi question synthesis failed; inspect safe report; no fallback attempted.")
                assert audio.headers["X-Voice-Question-Locale"] == "hi"
                assert audio.headers["X-Voice-Translation-Version"] == catalog["translation_version"]
                assert audio.headers["X-Audio-SHA256"] == hashlib.sha256(audio.content).hexdigest()
                with wave.open(io.BytesIO(audio.content), "rb") as wav:
                    assert wav.getnchannels() == 1 and wav.getsampwidth() == 2 and wav.getframerate() == 16000
                    item.update(sample_rate=wav.getframerate(), audio_seconds=round(wav.getnframes()/wav.getframerate(), 3),
                                wav_bytes=len(audio.content), valid_wav=True)
                save()
                if len(report["checks"]) % 5 == 0:
                    print(json.dumps({"valid_hindi_question_wavs": len(report["checks"])}), flush=True)
        # Keep existing System.Speech English question playback intact.
        context = client.post("/api/voice/contexts/", headers=headers, json={"client_assessment_id": str(uuid4()),
            "bank_version": bank, "component": "prakriti", "question_id": "2", "locale": "en"})
        assert context.status_code == 201
        english = client.post("/api/voice/synthesize/", headers=headers, json={"context": context.json()["context"], "purpose": "question"})
        assert english.status_code == 200
        with wave.open(io.BytesIO(english.content), "rb") as wav:
            report["english_regression"] = {"http": 200, "sample_rate": wav.getframerate(),
                "audio_seconds": round(wav.getnframes()/wav.getframerate(), 3), "valid_wav": True}
        report["hindi_question_wavs_passed"] = len(report["checks"])
        save()
        print(json.dumps({"hindi_question_wavs_passed": len(report["checks"]), "english_playback_wav": "passed",
                          "translation_review_status": catalog["review_status"], "microphone_tests": 0}), flush=True)


if __name__ == "__main__":
    main()
