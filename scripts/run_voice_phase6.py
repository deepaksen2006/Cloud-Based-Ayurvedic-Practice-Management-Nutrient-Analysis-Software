"""Explicit local Phase 6 harness: isolated PostgreSQL, real Django and models.

No live database credentials are read. Secrets exist only in child environments;
the temporary device-login file contains synthetic patient credentials only and
is removed on shutdown. Create build/voice-phase6-current/stop to stop this run.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
VOICE = Path(r"D:\vedamrit-voice-assistant")
PG = Path(r"C:\Program Files\PostgreSQL\18\bin")
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    for port in (8000, 8765):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", port))  # Never replace another listener.
    marker = secrets.token_hex(8)
    run = ROOT / "build" / ("voice-phase6-" + marker)
    run.mkdir(parents=True, exist_ok=False)
    pointer = ROOT / "build/voice-phase6-current"
    pointer.mkdir(exist_ok=True)
    (pointer / "stop").unlink(missing_ok=True)
    (pointer / "path.txt").write_text(str(run), encoding="utf-8")
    db_password = secrets.token_urlsafe(40)
    patient_password = secrets.token_urlsafe(24) + "aA7!"
    token = secrets.token_urlsafe(48)
    bootstrap = run / "init-password"
    device_login = run / "device-login.json"
    report = {"started_utc": datetime.now(timezone.utc).isoformat(), "stage": "starting",
              "live_database_used": False, "stores_audio_or_transcripts": False,
              "checks": {}, "timings_seconds": {}, "run_directory": str(run.relative_to(ROOT))}
    processes = []
    logs = []
    cluster_started = False

    def save(stage):
        report["stage"] = stage
        (run / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(stage, flush=True)

    def command(args, name, *, cwd=ROOT, env=None):
        with (run / name).open("ab") as log:
            result = subprocess.run([str(a) for a in args], cwd=cwd, env=env, stdout=log,
                                    stderr=subprocess.STDOUT, creationflags=FLAGS)
        if result.returncode:
            raise RuntimeError("Local command failed; inspect " + name)

    def start(args, name, cwd, env):
        log = (run / name).open("ab")
        logs.append(log)
        process = subprocess.Popen([str(a) for a in args], cwd=cwd, env=env, stdout=log,
                                   stderr=subprocess.STDOUT, creationflags=FLAGS)
        processes.append(process)
        return process

    import requests
    http = requests.Session()
    http.trust_env = False

    def call(name, path, *, method="GET", base="http://127.0.0.1:8000", **kwargs):
        started = time.monotonic()
        response = http.request(method, base + path, timeout=(2, 40), **kwargs)
        report["timings_seconds"][name] = round(time.monotonic() - started, 4)
        return response

    def wait_http(process, url, budget):
        deadline = time.monotonic() + budget
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError("Owned service exited before readiness")
            try:
                response = http.get(url, timeout=2)
                if response.status_code in (200, 401):
                    return
            except requests.RequestException:
                pass
            time.sleep(.5)
        raise RuntimeError("Local startup deadline expired")

    env = dict(os.environ, VEDAMRIT_SKIP_ENV_FILE="1", PYTHONDONTWRITEBYTECODE="1",
               HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
               PYTHONIOENCODING="utf-8", VOICE_SERVICE_TOKEN=token)
    save("starting")
    try:
        # initdb needs a password file; restrict its ACL and remove immediately.
        bootstrap.write_text(db_password + "\n", encoding="utf-8")
        command(["icacls", run, "/inheritance:r", "/grant:r", os.environ["USERNAME"] + ":(OI)(CI)F"], "acl.log")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            pg_port = sock.getsockname()[1]
        assert pg_port not in (5432, 8000, 8765)
        report["postgres_port"] = pg_port
        database = "voice_phase6_" + marker
        command([PG/"initdb.exe", "-D", run/"pgdata", "-U", "voice_test", "--pwfile=" + str(bootstrap),
                 "--auth-host=scram-sha-256", "--auth-local=scram-sha-256", "--encoding=UTF8", "--no-locale"], "cluster.log")
        bootstrap.unlink()
        command([PG/"pg_ctl.exe", "-D", run/"pgdata", "-l", run/"postgres.log", "-w", "start", "-o",
                 f"-h 127.0.0.1 -p {pg_port} -c log_statement=none"], "cluster.log")
        cluster_started = True
        import psycopg2
        from psycopg2 import sql
        conn = psycopg2.connect(host="127.0.0.1", port=pg_port, dbname="postgres", user="voice_test", password=db_password)
        conn.autocommit = True
        with conn.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
            cursor.execute("SHOW server_version")
            report["postgres_version"] = cursor.fetchone()[0]
        conn.close()
        settings_path = run / "phase6_settings.py"
        settings_path.write_text('''import os
assert os.environ["VEDAMRIT_SKIP_ENV_FILE"] == "1"
assert os.environ["POSTGRES_DB"].startswith("voice_phase6_")
assert os.environ["POSTGRES_HOST"] == "127.0.0.1"
assert os.environ["POSTGRES_PORT"] != "5432"
from vedaahar_backend.settings import *
DEBUG = False
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "testserver"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
MAPTILER_API_KEY = ""
BOOKING_API_ENABLED = False
VOICE_GATEWAY_ENABLED = True
import json
import time
from pathlib import Path
class TimingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
    def __call__(self, request):
        start = time.monotonic()
        response = self.get_response(request)
        response["X-Phase6-Run"] = os.environ["PHASE6_RUN_MARKER"]
        if request.path.startswith("/api/voice/") or request.path == "/api/auth/login/":
            record = {"method":request.method, "path":request.path, "status":response.status_code,
                "seconds":round(time.monotonic()-start, 4),
                "client":"android" if request.headers.get("User-Agent", "").startswith("okhttp/") else "local_probe",
                "request_id":response.get("X-Request-ID", "")}
            with Path(__file__).with_name("request-timings.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record)+"\\n")
        return response
MIDDLEWARE = ["phase6_settings.TimingMiddleware"] + MIDDLEWARE
''', encoding="utf-8")
        env.update(DJANGO_DATABASE_ENGINE="postgresql", POSTGRES_HOST="127.0.0.1", POSTGRES_PORT=str(pg_port),
                   POSTGRES_DB=database, POSTGRES_USER="voice_test", POSTGRES_PASSWORD=db_password,
                   DJANGO_SECRET_KEY=secrets.token_urlsafe(64), DJANGO_DEBUG="False", DJANGO_ALLOWED_HOSTS="127.0.0.1,localhost",
                   DJANGO_SETTINGS_MODULE="phase6_settings", PYTHONPATH=str(run) + os.pathsep + str(ROOT/"backend"),
                   PHASE6_RUN_MARKER=marker,
                   VOICE_GATEWAY_ENABLED="true", VOICE_SERVICE_URL="http://127.0.0.1:8765",
                   VOICE_CONTEXT_SIGNING_KEY=secrets.token_urlsafe(48), VOICE_SERVICE_TIMEOUT="25",
                   VOICE_PROFILES="indicconformer_hi,whisper_en,mms_hi,system_speech_en",
                   VOICE_WORKER_PYTHON=str(VOICE/".venv-1/Scripts/python.exe"), VOICE_REQUEST_TIMEOUT="20", VOICE_STARTUP_TIMEOUT="120")
        command([sys.executable, "-B", "manage.py", "migrate", "--noinput"], "migrations.log", cwd=ROOT/"backend", env=env)
        # The production preference partition is origin + user ID. Never assign
        # 1/2 again in a fresh fixture DB at the same localhost origin; otherwise
        # a different synthetic account could inherit a previous run's drafts.
        used_ids = {1, 2}
        for path in (ROOT/"build").glob("voice-phase6-*/report.json"):
            old = json.loads(path.read_text(encoding="utf-8"))
            base = old.get("synthetic_user_id_base", 1)
            used_ids.update((base, base+1))
        while True:
            id_base = 100_000_000 + secrets.randbelow(1_000_000_000)
            if id_base not in used_ids and id_base+1 not in used_ids:
                break
        with psycopg2.connect(host="127.0.0.1", port=pg_port, dbname=database,
                              user="voice_test", password=db_password) as fixture_db:
            with fixture_db.cursor() as cursor:
                cursor.execute("SELECT setval('auth_user_id_seq', %s, false)", [id_base])
        report["synthetic_user_id_base"] = id_base
        command([sys.executable, "-B", "manage.py", "check"], "django-check.log", cwd=ROOT/"backend", env=env)
        save("starting-models")
        started = time.monotonic()
        voice_env = {key:value for key,value in env.items() if not key.startswith(("POSTGRES_", "DJANGO_"))
                     and key not in ("VOICE_CONTEXT_SIGNING_KEY", "PYTHONPATH", "MAPTILER_API_KEY")}
        voice = start([VOICE/".venv/Scripts/python.exe", "-B", "-m", "voice_service"], "voice.log", VOICE, voice_env)
        wait_http(voice, "http://127.0.0.1:8765/api/v1/health", 240)
        report["timings_seconds"]["voice_startup_all_four_profiles"] = round(time.monotonic() - started, 3)
        internal = {"Authorization": "Bearer " + token}
        health = call("health", "/api/v1/health", base="http://127.0.0.1:8765")
        assert health.status_code == 200
        report["health"] = health.json()
        capabilities = call("service_capabilities", "/api/v1/capabilities", base="http://127.0.0.1:8765", headers=internal)
        assert capabilities.status_code == 200
        report["service_capabilities"] = capabilities.json()
        assert report["service_capabilities"]["ready"]
        assert call("private_auth_rejection", "/api/v1/capabilities", base="http://127.0.0.1:8765").status_code == 401
        server = start([sys.executable, "-B", "manage.py", "runserver", "--noreload", "127.0.0.1:8000"], "django.log", ROOT/"backend", env)
        wait_http(server, "http://127.0.0.1:8000/api/voice/manifest/", 30)
        probe = http.get("http://127.0.0.1:8000/api/voice/manifest/", timeout=3)
        assert probe.headers.get("X-Phase6-Run") == marker, "Refusing a foreign server on port 8000"
        patients = []
        for label in ("patient", "other"):
            identifier = "phase6-" + marker + "-" + label + "@example.invalid"
            payload = {"identifier": identifier, "password": patient_password}
            response = call("register_" + label, "/api/auth/register/", method="POST", json=payload)
            assert response.status_code == 201
            response = call("login_" + label, "/api/auth/login/", method="POST", json=payload)
            assert response.status_code == 200
            patients.append({**payload, "headers": {"Authorization": "Bearer " + response.json()["access"]}})
        # Only synthetic login credentials; no JWT/internal tokens in this file.
        device_login.write_text(json.dumps({"identifier": patients[0]["identifier"], "other_identifier": patients[1]["identifier"],
                                           "password": patient_password}), encoding="utf-8")
        owner, other = patients
        assert call("gateway_auth_rejection", "/api/voice/manifest/").status_code == 401
        cap = call("gateway_capabilities", "/api/voice/capabilities/", headers=owner["headers"])
        assert cap.status_code == 200
        report["gateway_capabilities"] = cap.json()
        manifest = call("manifest", "/api/voice/manifest/", headers=owner["headers"]).json()
        report["bank_version"] = manifest["bank_version"]
        report["checks"]["authenticated_django_to_real_service"] = True
        for locale, phrase in (("en", "I choose option two."), ("hi", "मैं विकल्प दो चुनता हूँ।")):
            context = call(locale + "_context", "/api/voice/contexts/", method="POST", headers=owner["headers"],
                           json={"client_assessment_id": str(uuid4()), "bank_version": manifest["bank_version"],
                                 "component": "prakriti", "question_id": "1", "locale": locale})
            assert context.status_code == 201
            context = context.json()["context"]
            request_id = str(uuid4())
            speech = call(locale + "_synthetic_tts", "/api/v1/synthesize", method="POST", base="http://127.0.0.1:8765",
                          headers={**internal, "X-Request-ID": request_id}, json={"locale": locale, "text": phrase})
            assert speech.status_code == 200
            # Explicit test-fixture resampling only: production Android emits 16k.
            import io
            import wave
            import math
            import struct
            with wave.open(io.BytesIO(speech.content), "rb") as wav:
                rate = wav.getframerate()
                count = wav.getnframes()
                values = struct.unpack("<" + "h" * count, wav.readframes(count))
            samples = [values[min(count-1, int(i*rate/16000))] for i in range(math.ceil(count*16000/rate))]
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as wav:
                wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(16000)
                wav.writeframes(struct.pack("<" + "h"*len(samples), *samples))
            audio = bytearray(buffer.getvalue())
            transcribed = call(locale + "_gateway_transcribe", "/api/voice/transcribe/", method="POST",
                               headers={**owner["headers"], "X-Voice-Context": context, "Content-Type": "audio/wav"}, data=audio)
            audio[:] = b"\0" * len(audio)
            assert transcribed.status_code == 200
            value = transcribed.json()
            interpreted = call(locale + "_gateway_interpret", "/api/voice/interpret-answer/", method="POST", headers=owner["headers"],
                               json={"context": context, "transcript": value["transcript"]})
            assert interpreted.status_code == 200
            decision = interpreted.json()
            report["checks"][locale + "_synthetic_real_models"] = {
                "profile": value["profile"], "transcribed": value["status"] == "transcribed",
                "transcript_matches_fixture": value["transcript"].rstrip(".। ") == phrase.rstrip(".। "),
                "interpret_status": decision["status"], "option_id": decision["option_id"],
                "requires_confirmation": decision["requires_confirmation"], "synthetic_audio": True}
            report["checks"][locale + "_synthetic_real_models"]["expected_candidate"] = (
                decision["option_id"] == "B" and decision["requires_confirmation"])
            # An accuracy miss is evidence, not permission to guess/force an ID.
            # Keep the real service available for human microphone qualification.
            isolation = call(locale + "_foreign_context", "/api/voice/interpret-answer/", method="POST", headers=other["headers"],
                             json={"context": context, "transcript": "option two"})
            assert isolation.status_code == 404
            report["checks"][locale + "_foreign_context_rejected"] = True
            ambiguous = call(locale + "_ambiguous", "/api/voice/interpret-answer/", method="POST", headers=owner["headers"],
                             json={"context": context, "transcript": "one or two" if locale == "en" else "एक या दो"})
            assert ambiguous.status_code == 200 and ambiguous.json()["option_id"] is None
            if locale == "hi":
                playback = call(locale + "_gateway_playback", "/api/voice/synthesize/", method="POST", headers=owner["headers"],
                                json={"context": context, "purpose": "question"})
                report["checks"][locale + "_question_playback_status"] = playback.status_code
                assert playback.status_code == 422  # Reviewed-translation gate.
            else:
                # Prior run proved a Defender block for this exact long encoded
                # question command. Do not repeatedly trigger it or bypass policy.
                report["checks"][locale + "_question_playback"] = "blocked_in_prior_run_by_Windows_Defender"
            del speech, samples, values, buffer, transcribed, value, interpreted, decision, audio
        save("ready-for-device")
        # Keep every owned service alive for actual human microphone participation.
        while not (pointer/"stop").exists():
            if (pointer/"restart-django").exists():
                (pointer/"restart-django").unlink()
                subprocess.run(["taskkill", "/PID", str(server.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, creationflags=FLAGS)
                server.wait(timeout=10)
                processes.remove(server)
                server = start([sys.executable, "-B", "manage.py", "runserver", "--noreload", "127.0.0.1:8000"],
                               "django.log", ROOT/"backend", env)
                wait_http(server, "http://127.0.0.1:8000/api/voice/manifest/", 30)
                save("ready-for-device")
            if any(p.poll() is not None for p in processes):
                raise RuntimeError("An owned service exited during device validation")
            time.sleep(1)
    except Exception as exc:
        report["failure"] = type(exc).__name__ + ": " + str(exc)
        save("failed")
        raise
    finally:
        bootstrap.unlink(missing_ok=True)
        device_login.unlink(missing_ok=True)
        for process in reversed(processes):
            if process.poll() is None:
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, creationflags=FLAGS)
        for log in logs:
            log.close()
        if cluster_started:
            try:
                command([PG/"pg_ctl.exe", "-D", run/"pgdata", "-w", "stop", "-m", "fast"], "cluster.log")
                report["cluster_stopped"] = True
            except RuntimeError:
                report["cluster_stopped"] = False
        report["finished_utc"] = datetime.now(timezone.utc).isoformat()
        save("stopped" if "failure" not in report else "failed-stopped")


if __name__ == "__main__":
    main()
