"""Validate the fixed service without resetting Phase 6's DB/JWT/patient data.

Starts a private replacement on 8766 and asks the existing owned development
supervisor to restart only Django with that target. No credentials are printed
or written. Create build/voice-phase7-current/stop to revert the local target.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import time
from uuid import uuid4

import psutil
import httpx

ROOT = Path(__file__).resolve().parents[1]
VOICE = ROOT.parent / "vedamrit-voice-assistant"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
OVERRIDE = "\n# Phase 7 local validation target; no production configuration change.\nVOICE_SERVICE_URL = 'http://127.0.0.1:8766'\n"


def main():
    run = Path((ROOT/"build/voice-phase6-current/path.txt").read_text(encoding="utf-8")).resolve()
    assert run.is_relative_to((ROOT/"build").resolve())
    pids = [c.pid for c in psutil.net_connections(kind="tcp") if c.status == "LISTEN" and c.laddr.ip == "127.0.0.1" and c.laddr.port == 8000]
    assert len(pids) == 1
    env = psutil.Process(pids[0]).environ()
    assert env["VEDAMRIT_SKIP_ENV_FILE"] == "1" and env["POSTGRES_DB"].startswith("voice_phase6_")
    assert env["POSTGRES_HOST"] == "127.0.0.1" and env["POSTGRES_PORT"] != "5432"
    assert env["DJANGO_SETTINGS_MODULE"] == "phase6_settings" and str(run) in env["PYTHONPATH"]
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 8766))
    pointer = ROOT/"build/voice-phase7-current"
    pointer.mkdir(exist_ok=True)
    (pointer/"stop").unlink(missing_ok=True)
    settings = run/"phase6_settings.py"
    original = settings.read_text(encoding="utf-8")
    assert OVERRIDE not in original
    child_env = {k:v for k,v in env.items() if not k.startswith(("POSTGRES_", "DJANGO_"))
                 and k not in ("VOICE_CONTEXT_SIGNING_KEY", "PYTHONPATH", "MAPTILER_API_KEY")}
    child_env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    child_env["VOICE_PROFILES"] = "indicconformer_hi,whisper_en,mms_hi,system_speech_en"
    report = {"started_utc":datetime.now(timezone.utc).isoformat(), "private_port":8766,
              "database_preserved":True, "jwt_keys_preserved":True, "audio_saved":False, "checks":{}}
    out = ROOT/"output/voice-phase7"
    out.mkdir(parents=True, exist_ok=True)
    session = httpx.Client(trust_env=False)
    internal = {"Authorization":"Bearer " + env["VOICE_SERVICE_TOKEN"]}
    child = None
    redirected = False
    def save(stage):
        report["stage"] = stage
        (out/"live-service.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(stage, flush=True)
    try:
        save("starting-fixed-service")
        with (pointer/"voice.log").open("ab") as log:
            child = subprocess.Popen([str(VOICE/".venv/Scripts/python.exe"), "-B", "-c",
                "import uvicorn; from voice_service.app import create_app; uvicorn.run(create_app(),host='127.0.0.1',port=8766,workers=1,access_log=False,proxy_headers=False,limit_concurrency=16,timeout_keep_alive=5)"],
                cwd=VOICE, env=child_env, stdout=log, stderr=subprocess.STDOUT, creationflags=FLAGS)
        start = time.monotonic()
        while time.monotonic()-start < 260:
            assert child.poll() is None, "Owned fixed service exited"
            try:
                cap = session.get("http://127.0.0.1:8766/api/v1/capabilities", headers=internal, timeout=2)
                if cap.status_code == 200:
                    report["capabilities"] = cap.json()
                    assert cap.json()["ready"]
                    break
            except httpx.RequestError:
                pass
            time.sleep(.5)
        else:
            raise RuntimeError("Fixed service startup exceeded its validation budget")
        report["startup_seconds"] = round(time.monotonic()-start,3)
        settings.write_text(original + OVERRIDE, encoding="utf-8")
        redirected = True
        (ROOT/"build/voice-phase6-current/restart-django").touch()
        credentials = json.loads((run/"device-login.json").read_text(encoding="utf-8"))
        assert credentials["identifier"].startswith("phase6-") and credentials["identifier"].endswith("@example.invalid")
        for attempt in range(60):
            try:
                response = session.post("http://127.0.0.1:8000/api/auth/login/", json={k:credentials[k] for k in ("identifier", "password")}, timeout=3)
                if response.status_code == 200:
                    # Ensure the old Django process has actually been replaced.
                    active = [c.pid for c in psutil.net_connections(kind="tcp") if c.status == "LISTEN" and c.laddr.port == 8000 and c.laddr.ip == "127.0.0.1"]
                    if active and active[0] != pids[0]:
                        patient = {"Authorization":"Bearer " + response.json()["access"]}
                        break
            except httpx.RequestError:
                pass
            time.sleep(.5)
        else:
            raise RuntimeError("Local Django target restart failed")
        capabilities = session.get("http://127.0.0.1:8000/api/voice/capabilities/", headers=patient, timeout=10)
        assert capabilities.status_code == 200
        report["gateway_capabilities"] = capabilities.json()
        manifest = session.get("http://127.0.0.1:8000/api/voice/manifest/", headers=patient, timeout=10).json()
        questions = [(c["id"],q) for c in manifest["components"] for q in c["questions"]]
        def size(item):
            return len(item[1]["prompt"]) + sum(len(o["label"]) for o in item[1]["options"])
        selected = [questions[0], max(questions,key=size), questions[0]]
        for i,(component,question) in enumerate(selected):
            response = session.post("http://127.0.0.1:8000/api/voice/contexts/", headers=patient,
                json={"client_assessment_id":str(uuid4()), "bank_version":manifest["bank_version"], "component":component,
                      "question_id":question["id"], "locale":"en"}, timeout=10)
            assert response.status_code == 201
            start = time.monotonic()
            response = session.post("http://127.0.0.1:8000/api/voice/synthesize/", headers=patient,
                json={"context":response.json()["context"],"purpose":"question"}, timeout=30)
            elapsed = round(time.monotonic()-start,4)
            assert response.status_code == 200
            assert response.headers["Content-Type"].startswith("audio/wav")
            assert hashlib.sha256(response.content).hexdigest() == response.headers["X-Audio-SHA256"]
            report["checks"]["gateway_question_"+str(i+1)] = {"status":200, "bytes":len(response.content),
                "sample_rate":response.headers["X-Audio-Sample-Rate"], "duration":response.headers["X-Audio-Duration-Seconds"],
                "seconds":elapsed, "question_component":component, "question_id":question["id"]}
        save("ready-for-android-playback")
        while not (pointer/"stop").exists():
            assert child.poll() is None, "Owned fixed service exited"
            time.sleep(1)
    except Exception as exc:
        report["failure_type"] = type(exc).__name__
        save("failed")
        raise
    finally:
        if redirected:
            settings.write_text(settings.read_text(encoding="utf-8").replace(OVERRIDE,""), encoding="utf-8")
            (ROOT/"build/voice-phase6-current/restart-django").touch()
        if child is not None and child.poll() is None:
            subprocess.run(["taskkill","/PID",str(child.pid),"/T","/F"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=FLAGS)
        save("stopped")


if __name__ == "__main__":
    main()
