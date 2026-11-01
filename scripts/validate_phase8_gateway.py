"""Opt-in local Phase 8 probes. Synthetic accounts only; never log credentials/audio.

Uses the documented Phase 6 isolated supervisor, with a generated-settings-only
development PDF preview override. Does not edit application settings or rules.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import time
from uuid import uuid4
import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/voice-phase8"


def run_info():
    run = Path((ROOT/"build/voice-phase6-current/path.txt").read_text(encoding="utf-8")).resolve()
    assert run.is_relative_to(ROOT/"build")
    report = json.loads((run/"report.json").read_text(encoding="utf-8"))
    assert report["live_database_used"] is False and report["postgres_port"] != 5432
    return run, report


def runtime():
    import psutil
    run, report = run_info()
    pids = [c.pid for c in psutil.net_connections(kind="tcp") if c.status == "LISTEN" and c.laddr.ip == "127.0.0.1" and c.laddr.port == 8000]
    assert len(pids) == 1
    env = psutil.Process(pids[0]).environ()
    assert env["VEDAMRIT_SKIP_ENV_FILE"] == "1" and env["POSTGRES_DB"].startswith("voice_phase6_")
    assert env["POSTGRES_HOST"] == "127.0.0.1" and env["POSTGRES_PORT"] != "5432" and str(run) in env["PYTHONPATH"]
    return run, pids[0]


def credentials():
    run, _ = run_info()
    with httpx.Client(trust_env=False, timeout=5) as client:
        response = client.get("http://127.0.0.1:8000/api/voice/manifest/")
        assert response.headers.get("X-Phase6-Run") == run.name.removeprefix("voice-phase6-")
    value = json.loads((run/"device-login.json").read_text(encoding="utf-8"))
    assert all(value[key].startswith("phase6-") and value[key].endswith("@example.invalid") for key in ("identifier", "other_identifier"))
    return value


def authenticated(client, value, field="identifier"):
    response = client.post("/api/auth/login/", json={"identifier":value[field], "password":value["password"]})
    assert response.status_code == 200
    return {"Authorization":"Bearer " + response.json()["access"]}


def prepare():
    import psutil
    run, previous = runtime()
    path = run/"phase6_settings.py"
    marker = "# Phase 8 isolated development preview only."
    if marker not in path.read_text(encoding="utf-8"):
        with path.open("a", encoding="utf-8") as stream:
            stream.write('\n'+marker+'\nDEBUG = True\nAGENTIC_DRAFT_PREVIEW_ENABLED = True\nos.environ["AGENT_ENGINE_REPORT_DIR"] = str(Path(__file__).parent / "phase8-agentic-reports")\n')
        (ROOT/"build/voice-phase6-current/restart-django").touch()
        for _ in range(45):
            try:
                if runtime()[1] != previous:
                    break
            except (AssertionError, OSError, psutil.Error):
                pass
            time.sleep(.5)
        else:
            raise RuntimeError("Owned Django restart did not finish")
    with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=20) as client:
        value = credentials()
        owner = authenticated(client, value)
        # New fixture account in the new disposable DB. All safety fields explicit.
        payload = dict(name="Phase Eight Synthetic Patient", age=34, gender="Male", height_cm="172", weight_kg="68",
            dietary_preference="vegetarian", goal="general wellness", activity_level="moderate",
            allergies=[], food_intolerances=[], foods_to_avoid=[], health_conditions=[], current_medicines=[],
            medicine_allergies=[], medication_restrictions=[], doctor_restrictions=[], pregnancy_information="not_applicable")
        response = client.put("/api/profile/", headers=owner, json=payload)
        assert response.status_code == 200
        assert response.json()["profile_version"]
        # This preparation precedes the phone assessment: no existing assessment.
        before = client.get("/api/agentic/assessments/", headers=owner)
        assert before.status_code == 200 and before.json() == []
        cap = client.get("/api/voice/capabilities/", headers=owner)
        assert cap.status_code == 200
        (OUT/"runtime.json").write_text(json.dumps({"isolated_run":str(run.relative_to(ROOT)),
            "postgres_port":json.loads((run/"report.json").read_text())["postgres_port"],
            "new_synthetic_patient":True, "existing_assessments_before":0, "preview_local_only":True,
            "production_settings_modified":False, "capabilities":cap.json()},indent=2),encoding="utf-8")
    print("Isolated development PDF preview and new synthetic profile ready.", flush=True)


def bank():
    fixture = json.loads((OUT/"kotlin-parity.json").read_text(encoding="utf-8"))
    with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=35) as client:
        account = {"identifier":"phase8-contract-"+uuid4().hex+"@example.invalid", "password":secrets.token_urlsafe(24)+"Aa7!"}
        assert client.post("/api/auth/register/", json=account).status_code == 201
        owner = authenticated(client, account)
        other = authenticated(client, credentials(), "other_identifier")
        manifest_response = client.get("/api/voice/manifest/", headers=owner)
        assert manifest_response.status_code == 200
        manifest = manifest_response.json()
        assert client.get("/api/voice/manifest/").status_code == 401
        rows = []
        start = time.monotonic()
        for component in manifest["components"]:
            for question in component["questions"]:
                key = component["id"]+":"+question["id"]
                expected = fixture["answers"][key]
                number = next(i+1 for i,o in enumerate(question["options"]) if o["id"] == expected)
                locale = "hi" if len(rows)%2 else "en"
                payload = dict(client_assessment_id=str(uuid4()),bank_version=manifest["bank_version"],component=component["id"],question_id=question["id"],locale=locale)
                t0 = time.monotonic()
                response = client.post("/api/voice/contexts/", headers=owner, json=payload)
                assert response.status_code == 201, response.status_code
                token = response.json()["context"]
                time.sleep(1.1)  # Respect the unchanged 60/minute per-user throttle.
                phrase = "I choose option " + str(number) if locale == "en" else "विकल्प " + {1:"एक",2:"दो",3:"तीन",4:"चार"}[number]
                result = client.post("/api/voice/interpret-answer/", headers=owner, json={"context":token,"transcript":phrase})
                assert result.status_code == 200, result.status_code
                result = result.json()
                assert result["option_id"] == expected and result["requires_confirmation"] is True
                rows.append({"question":key,"locale":locale,"expected":expected,"actual":result["option_id"],"requires_confirmation":True,
                             "seconds":round(time.monotonic()-t0-1.1,4)})
                time.sleep(1.1)
                if len(rows)%10 == 0:
                    print("Validated question contracts: "+str(len(rows)), flush=True)
        assert len(rows) == 53 and len(set(r["question"] for r in rows)) == 53
        rejection = client.post("/api/voice/interpret-answer/", headers=other, json={"context":token,"transcript":"option two"})
        assert rejection.status_code == 404
        checks = {}
        for phrase in ("one or two", "not option two", "I slept for two hours"):
            response = client.post("/api/voice/interpret-answer/", headers=owner,json={"context":token,"transcript":phrase})
            assert response.status_code == 200 and response.json()["option_id"] is None
            checks[phrase] = "no candidate"
            time.sleep(1.1)
        (OUT/"gateway-53.json").write_text(json.dumps({"mode":"real HTTP and deterministic interpreter; supplied synthetic transcripts; no microphone/ASR",
            "bank_version":manifest["bank_version"],"counts":{c["id"]:len(c["questions"]) for c in manifest["components"]},
            "questions":rows,"other_patient_context_status":rejection.status_code,"negative_cases":checks,
            "seconds_including_throttle_pacing":round(time.monotonic()-start,3)},indent=2),encoding="utf-8")
        print("All 53 canonical gateway interpretations passed.", flush=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(); parser.add_argument("action", choices=("prepare","bank")); args=parser.parse_args()
    {"prepare":prepare,"bank":bank}[args.action]()
