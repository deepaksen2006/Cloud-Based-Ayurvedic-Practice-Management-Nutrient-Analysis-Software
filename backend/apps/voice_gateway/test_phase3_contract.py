"""Optional real HTTP contract against the unchanged Phase 3 app, models disabled."""
import json
import os
from pathlib import Path
import socket
import subprocess
import time
import unittest
import urllib.request
from uuid import uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase
from apps.authentication.sessions import SessionRefreshToken as RefreshToken

from .contracts import ROOT, load_manifest
from .tests import WAV

VOICE_ROOT = ROOT.parent / "vedamrit-voice-assistant"
VOICE_PYTHON = VOICE_ROOT / ".venv/Scripts/python.exe"


@unittest.skipUnless(VOICE_PYTHON.is_file(), "Existing Phase 3 API interpreter unavailable; no install attempted")
class Phase3HTTPContractTests(APITestCase):
    def setUp(self):
        super().setUp()
        # APITestCase rolls back users, but the throttle cache survives. A reused
        # user PK must not inherit requests from the all-question Hindi tests.
        cache.clear()

    def test_unchanged_service_real_http_deterministic_parser_and_unavailable_models(self):
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        script = "import os,uvicorn\nfrom voice_service.app import create_app\nuvicorn.run(create_app(),host='127.0.0.1',port=int(os.environ['VOICE_TEST_PORT']),access_log=False,proxy_headers=False,log_level='critical')\n"
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", VOICE_PROFILES="",
                   VOICE_SERVICE_TOKEN=settings.VOICE_SERVICE_TOKEN, VOICE_TEST_PORT=str(port))
        process = subprocess.Popen([str(VOICE_PYTHON), "-B", "-c", script], cwd=str(VOICE_ROOT), env=env,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            deadline = time.monotonic() + 15
            while True:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/health", timeout=.3) as health:
                        self.assertEqual("live", json.load(health)["status"])
                    break
                except OSError:
                    if process.poll() is not None or time.monotonic() > deadline:
                        self.fail("Phase 3 model-free HTTP app did not start")
                    time.sleep(.05)
            user = get_user_model().objects.create_user(username="synthetic-http-voice", password="synthetic")
            self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")
            with override_settings(VOICE_SERVICE_URL=f"http://127.0.0.1:{port}"):
                cap = self.client.get("/api/voice/capabilities/")
                self.assertEqual(200, cap.status_code, cap.data)
                self.assertEqual("disabled", cap.data["asr"]["en"]["state"])
                created = self.client.post("/api/voice/contexts/", {"client_assessment_id": str(uuid4()), "bank_version": load_manifest()["bank_version"],
                    "locale": "en", "component": "prakriti", "question_id": "1"}, format="json")
                self.assertEqual(201, created.status_code, created.data)
                token = created.data["context"]
                for text, status, selected in (("option two", "matched", "B"), ("one or two", "ambiguous", None),
                                                ("not option two", "no_match", None), ("I eat three meals", "no_match", None)):
                    response = self.client.post("/api/voice/interpret-answer/", {"context": token, "transcript": text}, format="json")
                    self.assertEqual(200, response.status_code, response.data)
                    self.assertEqual(status, response.data["status"])
                    self.assertEqual(selected, response.data["option_id"])
                silent = WAV[:44] + b"\0" * (len(WAV) - 44)
                response = self.client.post("/api/voice/transcribe/", silent, content_type="audio/wav", HTTP_X_VOICE_CONTEXT=token)
                self.assertEqual(200, response.status_code, response.data)
                self.assertEqual("no_speech", response.data["status"])
                response = self.client.post("/api/voice/transcribe/", WAV, content_type="audio/wav", HTTP_X_VOICE_CONTEXT=token)
                self.assertEqual(503, response.status_code, response.data)
                response = self.client.post("/api/voice/synthesize/", {"context": token, "purpose": "question"}, format="json")
                self.assertEqual(503, response.status_code, response.data)
        finally:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, timeout=5,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            else:
                process.terminate()
            process.wait(timeout=5)
