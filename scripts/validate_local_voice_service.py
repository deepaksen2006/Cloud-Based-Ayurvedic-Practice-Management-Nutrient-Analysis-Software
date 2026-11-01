"""Explicit real-model local probes using a dedicated synthetic login fixture.

No recordings/transcripts are saved. Test-generated audio is resampled in RAM
only; production Android recording remains the unchanged canonical WAV format.
"""
import io
import json
import math
from pathlib import Path
import struct
import time
import wave
from uuid import uuid4


def main():
    import httpx
    from dotenv import dotenv_values
    root = Path(__file__).resolve().parents[1]
    config = dotenv_values(root / "backend/.env")
    assert config.get("DJANGO_DEBUG") == "True" and config.get("VOICE_GATEWAY_ENABLED") == "true"
    fixture = json.loads((root / "build/voice-repair-current/synthetic-login.json").read_text())
    assert fixture["identifier"].startswith("voice-repair-") and fixture["identifier"].endswith("@example.invalid")
    report = {"real_models":True, "audio_source":"synthetic System.Speech/MMS fixtures, not physical microphone",
              "audio_saved":False, "checks":{}}
    with httpx.Client(base_url="http://10.61.21.174:8000", headers={"Host":"172.16.106.25:8000"}, trust_env=False, timeout=40) as gateway, \
         httpx.Client(base_url="http://127.0.0.1:8765", headers={"Authorization":"Bearer " + config["VOICE_SERVICE_TOKEN"]}, trust_env=False, timeout=40) as private:
        response = gateway.post("/api/auth/login/", json=fixture)
        assert response.status_code == 200
        owner = {"Authorization":"Bearer " + response.json()["access"]}
        manifest = gateway.get("/api/voice/manifest/", headers=owner).json()
        for locale, phrase in (("en","I choose option two."),("hi","मैं विकल्प दो चुनता हूँ।")):
            context = gateway.post("/api/voice/contexts/", headers=owner, json={"client_assessment_id":str(uuid4()),
                "bank_version":manifest["bank_version"], "component":"prakriti", "question_id":"1", "locale":locale})
            assert context.status_code == 201
            context = context.json()["context"]
            generated = private.post("/api/v1/synthesize", json={"locale":locale, "text":phrase})
            assert generated.status_code == 200
            with wave.open(io.BytesIO(generated.content), "rb") as source:
                assert source.getnchannels() == 1 and source.getsampwidth() == 2
                rate, count = source.getframerate(), source.getnframes()
                samples = struct.unpack("<" + "h" * count, source.readframes(count))
            values = [samples[min(count-1,int(i*rate/16000))] for i in range(math.ceil(count*16000/rate))]
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as target:
                target.setnchannels(1); target.setsampwidth(2); target.setframerate(16000)
                target.writeframes(struct.pack("<"+"h"*len(values), *values))
            audio = bytearray(buffer.getvalue())
            start = time.monotonic()
            text = gateway.post("/api/voice/transcribe/", headers={**owner,"X-Voice-Context":context,"Content-Type":"audio/wav"}, content=bytes(audio))
            transcription_seconds = round(time.monotonic()-start,4)
            audio[:] = b"\0" * len(audio)
            assert text.status_code == 200
            start = time.monotonic()
            interpreted = gateway.post("/api/voice/interpret-answer/", headers=owner,json={"context":context,"transcript":text.json()["transcript"]})
            assert interpreted.status_code == 200
            result = interpreted.json()
            report["checks"][locale] = {"tts_http":generated.status_code,"tts_wav_sample_rate":rate,"asr_http":text.status_code,
                "asr_profile":text.json()["profile"],"transcription_seconds":transcription_seconds,"interpretation_seconds":round(time.monotonic()-start,4),
                "canonical_option":result["option_id"],"requires_confirmation":result["requires_confirmation"],
                "fixture_transcript_exact":text.json()["transcript"].strip(" .।").lower()==phrase.strip(" .।").lower()}
            report["checks"][locale]["expected_candidate"] = result["option_id"] == "B" and result["requires_confirmation"] is True
            # Accuracy misses are evidence, never permission to force an option.
            (root / "output/voice-phase9/real-models.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
            start = time.monotonic()
            playback = gateway.post("/api/voice/synthesize/", headers=owner,json={"context":context,"purpose":"question"})
            report["checks"][locale]["question_playback_http"] = playback.status_code
            if locale == "en":
                assert playback.status_code == 200
                with wave.open(io.BytesIO(playback.content),"rb") as wav:
                    report["checks"][locale]["question_wav_seconds"] = wav.getnframes()/wav.getframerate()
                report["checks"][locale]["question_synthesis_seconds"] = round(time.monotonic()-start,4)
            else:
                assert playback.status_code == 422  # Reviewed Hindi translation gate.
        path = root / "output/voice-phase9/real-models.json"
        path.write_text(json.dumps(report,indent=2),encoding="utf-8")
        print(json.dumps(report),flush=True)


if __name__ == "__main__":
    main()
