"""Real System.Speech worker deadline/restart check; no audio or text saved."""
import asyncio
import base64
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
VOICE = ROOT.parent/"vedamrit-voice-assistant"
sys.path.insert(0, str(VOICE))
from voice_service.registry import ModelRegistry
from voice_service.settings import Settings
from voice_service.schemas import ServiceError
from voice_service.audio.wav import decode_wav


async def main():
    worker_python = str(VOICE/".venv-1/Scripts/python.exe")
    registry = ModelRegistry(Settings("synthetic-internal-fixture-"+"x"*40, profiles=("system_speech_en",),
        worker_python=worker_python, request_timeout=.001))
    result = {"real_system_speech":True, "audio_saved":False}
    try:
        await registry.start()
        assert registry.states["system_speech_en"] == "ready"
        process = registry.workers["system_speech_en"].process
        start = time.monotonic()
        try:
            await registry.invoke("system_speech_en", {"text":"What is your skin usually like?"})
            raise AssertionError("The artificial deadline should expire")
        except ServiceError as exc:
            result["deadline_error"] = exc.code
            assert exc.code == "voice_timeout"
        result["deadline_elapsed_seconds"] = round(time.monotonic()-start,4)
        assert process.poll() is not None
        try:
            await registry.invoke("system_speech_en", {"text":"Ready."})
        except ServiceError as exc:
            result["next_request_error"] = exc.code
            assert exc.code == "model_unavailable"
        else:
            raise AssertionError("An unavailable worker must not silently reload")
    finally:
        await registry.close()
    recovered = ModelRegistry(Settings("synthetic-internal-fixture-"+"y"*40, profiles=("system_speech_en",), worker_python=worker_python))
    try:
        await recovered.start()
        output = await recovered.invoke("system_speech_en", {"text":"What is your skin usually like?"})
        wav = base64.b64decode(output["audio"], validate=True)
        clip = decode_wav(wav)
        result.update(recovered_after_explicit_restart=True, wav_bytes=len(wav), sample_rate=clip.sample_rate)
    finally:
        await recovered.close()
    (ROOT/"output/voice-phase7/worker-live.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result))


if __name__ == "__main__":
    asyncio.run(main())
