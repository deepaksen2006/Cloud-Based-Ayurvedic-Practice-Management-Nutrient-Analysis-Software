"""JWT/ownership and raw contract tests. No inference models or live service."""
from copy import deepcopy
import hashlib
from io import BytesIO, StringIO
import json
import logging
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import Mock, patch
from uuid import uuid4
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.cache import cache
from django.db import connection
from django.test import SimpleTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APITestCase
from apps.authentication.sessions import SessionRefreshToken as RefreshToken

from apps.agentic_reports.assessment_sync import assessment_version
from apps.agentic_reports.models import AssessmentResult, PatientProfile
from . import contexts
from .client import MODELS, VoiceClient, configuration
from .contracts import ROOT, load_manifest, resolve
from .errors import GatewayError


def wav(seconds=1, rate=16000, channels=1):
    result = BytesIO()
    with wave.open(result, "wb") as output:
        output.setnchannels(channels)
        output.setsampwidth(2)
        output.setframerate(rate)
        output.writeframes(struct.pack("<h", 3200) * int(seconds * rate) * channels)
    return result.getvalue()


WAV = wav()


def capabilities():
    return {"api_version": "1", "languages": ["hi", "en"], "ready": True, "stores_audio": False,
            "profiles": [{"profile": p, "model": m, "state": "ready"} for p, m in MODELS.items()],
            "audio": {"mime_types": ["audio/wav", "audio/x-wav"], "sample_rate": 16000, "channels": 1,
                      "sample_width": 2, "min_seconds": 1, "max_seconds": 15, "max_bytes": 524288},
            "interpretation": {"deterministic": True, "llm_answer_selection": False}}


def fake_service(path, request_id, **kwargs):
    if path == "/api/v1/capabilities":
        return capabilities()
    if path.startswith("/api/v1/transcribe?"):
        language = path.rsplit("=", 1)[1]
        return {"request_id": request_id, "locale": language, "profile": "indicconformer_hi" if language == "hi" else "whisper_en",
                "status": "transcribed", "transcript": "विकल्प दो" if language == "hi" else "option two", "duration_seconds": 1.0}
    data = json.loads(kwargs["data"])
    if path == "/api/v1/synthesize":
        return WAV, {"x-voice-profile": "mms_hi" if data["locale"] == "hi" else "system_speech_en",
                     "x-audio-sample-rate": "16000", "x-audio-sha256": hashlib.sha256(WAV).hexdigest()}
    options = [o["id"] for o in data["question"]["options"]]
    status, ids = "matched", [options[1]]
    if data["transcript"] == "one or two":
        status, ids = "ambiguous", options[:2]
    if data["transcript"] in ("not option two", "I eat three meals"):
        status, ids = "no_match", []
    return {"request_id": request_id, "locale": data["locale"], "bank_version": data["bank_version"], "revision": data["revision"],
            "component": data["question"]["component"], "question_id": data["question"]["id"], "source": "deterministic",
            "status": status, "candidate_option_ids": ids, "option_id": ids[0] if status == "matched" else None,
            "requires_confirmation": status == "matched", "command": None, "reason": "explicit_option_command"}


@override_settings(VOICE_GATEWAY_RATE="10000/min", VOICE_GATEWAY_AUDIO_RATE="10000/min")
class GatewayTests(APITestCase):
    def setUp(self):
        cache.clear()
        user = get_user_model()
        self.patient = user.objects.create_user(username="voice-owner", password="synthetic")
        self.other = user.objects.create_user(username="voice-other", password="synthetic")
        self.own = AssessmentResult.objects.create(user=self.patient, prakriti_result={"synthetic": 1}, vikriti_result={}, agni_result={})
        self.foreign = AssessmentResult.objects.create(user=self.other, prakriti_result={}, vikriti_result={}, agni_result={})
        self.bank = load_manifest()
        self.sign_in(self.patient)
        self.mock = patch.object(VoiceClient, "_request", side_effect=fake_service).start()
        self.addCleanup(patch.stopall)

    def sign_in(self, user):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(user).access_token}")

    def context(self, **kwargs):
        data = {"client_assessment_id": str(uuid4()), "bank_version": self.bank["bank_version"], "component": "prakriti", "question_id": "1", "locale": "en", **kwargs}
        response = self.client.post("/api/voice/contexts/", data, format="json")
        self.assertEqual(201, response.status_code, response.data)
        return response.data["context"]

    def post_audio(self, token, data=WAV, content_type="audio/wav", **headers):
        return self.client.post("/api/voice/transcribe/", data=data, content_type=content_type, HTTP_X_VOICE_CONTEXT=token, **headers)

    def test_android_gson_json_charset_header_on_all_json_operations(self):
        def post(path, data):
            return self.client.post("/api/voice/" + path + "/", data=json.dumps(data).encode("utf-8"),
                                    content_type="application/json; charset=UTF-8")
        response = post("contexts", {"client_assessment_id": str(uuid4()), "bank_version": self.bank["bank_version"],
                                     "component": "prakriti", "question_id": "1", "locale": "en"})
        self.assertEqual(201, response.status_code, response.content)
        token = response.data["context"]
        interpreted = post("interpret-answer", {"context": token, "transcript": "option two"})
        self.assertEqual(200, interpreted.status_code, interpreted.content)
        self.assertEqual("B", interpreted.data["option_id"])
        synthesized = post("synthesize", {"context": token, "purpose": "question"})
        self.assertEqual(200, synthesized.status_code)
        self.assertEqual(WAV, synthesized.content)
        rejected = self.client.post("/api/voice/interpret-answer/", data=b'{}', content_type="text/plain; charset=UTF-8")
        self.code(rejected, 415, "unsupported_format")

    def interpret(self, token, transcript="option two", **extra):
        return self.client.post("/api/voice/interpret-answer/", {"context": token, "transcript": transcript, **extra}, format="json")

    def code(self, response, status, code):
        self.assertEqual(status, response.status_code, response.content[:800])
        self.assertEqual(code, response.data["error"]["code"])

    def test_every_endpoint_requires_jwt_even_when_disabled(self):
        self.client.credentials()
        for path, method in (("manifest", "get"), ("capabilities", "get"), ("contexts", "post"), ("transcribe", "post"), ("synthesize", "post"), ("interpret-answer", "post")):
            self.code(getattr(self.client, method)(f"/api/voice/{path}/"), 401, "unauthorized")
        with override_settings(VOICE_GATEWAY_ENABLED=False):
            self.code(self.client.get("/api/voice/manifest/"), 401, "unauthorized")
        self.mock.assert_not_called()

    def test_invalid_expired_and_inactive_jwt(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer not-a-jwt")
        self.code(self.client.get("/api/voice/capabilities/"), 401, "unauthorized")
        token = RefreshToken.for_user(self.patient).access_token
        token["exp"] = 1
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + str(token))
        self.code(self.client.get("/api/voice/capabilities/"), 401, "unauthorized")
        self.sign_in(self.patient)
        self.patient.is_active = False
        self.patient.save(update_fields=["is_active"])
        self.code(self.client.get("/api/voice/capabilities/"), 401, "unauthorized")

    def test_feature_and_credential_configuration_fail_closed(self):
        with override_settings(VOICE_GATEWAY_ENABLED=False):
            self.code(self.client.get("/api/voice/manifest/"), 503, "voice_disabled")
        with override_settings(VOICE_SERVICE_TOKEN=""):
            self.code(self.client.get("/api/voice/manifest/"), 503, "voice_unavailable")
        self.mock.assert_not_called()

    def test_manifest_is_native_derived_and_contains_no_scores(self):
        response = self.client.get("/api/voice/manifest/")
        self.assertEqual(200, response.status_code)
        self.assertEqual([21, 21, 11], [len(c["questions"]) for c in response.data["components"]])
        self.assertEqual(["mandagni", "vishamagni", "samagni"], [o["id"] for o in resolve(self.bank, "agni", "8")["options"]])
        for word in ("scores", "points", "dosha", "type"):
            self.assertNotIn('"' + word + '"', json.dumps(response.data))
        self.mock.assert_not_called()

    def test_capabilities_filters_internal_details_and_exposes_translation_gate(self):
        # This case exercises the disabled gate independently of the checked-in
        # catalog's review state; reviewed activation is covered separately.
        with patch("apps.voice_gateway.views.translations.metadata", return_value={"enabled": False, "review_status": "pending_human_review"}):
            response = self.client.get("/api/voice/capabilities/")
        self.assertEqual(200, response.status_code, response.data)
        self.assertEqual(["en"], response.data["question_locales"])
        self.assertFalse(response.data["question_help"])
        for private in (settings.VOICE_SERVICE_TOKEN, "127.0.0.1", "gemma3:4b"):
            self.assertNotIn(private, response.content.decode())

    def test_context_binds_native_ids_and_never_creates_patient_or_assessment_records(self):
        before = (PatientProfile.objects.count(), AssessmentResult.objects.count())
        token = self.context()
        decoded = signing.loads(token, key=settings.VOICE_CONTEXT_SIGNING_KEY, salt=contexts.SALT)
        self.assertEqual(self.patient.pk, decoded["owner"])
        self.assertEqual("1", decoded["question_id"])
        self.assertEqual(before, (PatientProfile.objects.count(), AssessmentResult.objects.count()))

    def test_unknown_question_wrong_bank_and_payload_injection(self):
        base = {"client_assessment_id": str(uuid4()), "bank_version": self.bank["bank_version"], "component": "agni", "question_id": "8", "locale": "en"}
        for change, status, code in (({"question_id": "99"}, 400, "unknown_question"), ({"bank_version": "0" * 64}, 409, "bank_mismatch"),
                                    ({"options": []}, 400, "invalid_request"), ({"patient_id": self.other.pk}, 400, "invalid_request"),
                                    ({"locale": "fr"}, 422, "unsupported_language")):
            self.code(self.client.post("/api/voice/contexts/", {**base, **change}, format="json"), status, code)
        self.mock.assert_not_called()

    def test_completed_assessment_owner_and_version_are_checked(self):
        self.context(assessment_id=self.own.pk, assessment_version=assessment_version(self.own))
        base = {"client_assessment_id": str(uuid4()), "bank_version": self.bank["bank_version"], "component": "agni", "question_id": "8", "locale": "en"}
        for pk, version, status, code in ((self.foreign.pk, assessment_version(self.foreign), 404, "not_found"),
                                          (999999, "a" * 64, 404, "not_found"), (self.own.pk, "a" * 64, 409, "stale_assessment")):
            self.code(self.client.post("/api/voice/contexts/", {**base, "assessment_id": pk, "assessment_version": version}, format="json"), status, code)

    def test_other_patient_cannot_reuse_context_on_any_inference_endpoint(self):
        token = self.context()
        self.sign_in(self.other)
        self.code(self.post_audio(token), 404, "not_found")
        self.code(self.interpret(token), 404, "not_found")
        self.code(self.client.post("/api/voice/synthesize/", {"context": token, "purpose": "question"}, format="json"), 404, "not_found")
        self.mock.assert_not_called()

    def test_staff_and_superuser_cannot_override_context_owner(self):
        token = self.context()
        self.other.is_staff = self.other.is_superuser = True
        self.other.save(update_fields=["is_staff", "is_superuser"])
        self.sign_in(self.other)
        self.code(self.interpret(token), 404, "not_found")
        self.mock.assert_not_called()

    def test_same_client_uuid_is_independently_bound_per_patient(self):
        identity = str(uuid4())
        one = self.context(client_assessment_id=identity)
        self.sign_in(self.other)
        two = self.context(client_assessment_id=identity)
        self.assertNotEqual(one, two)
        self.code(self.interpret(one), 404, "not_found")
        self.assertEqual(200, self.interpret(two).status_code)

    def test_tampered_expired_or_stale_bank_context(self):
        token = self.context()
        self.code(self.interpret(token + "tamper"), 400, "invalid_context")
        with patch("django.core.signing.time.time", return_value=time.time() + 2000):
            self.code(self.interpret(token), 410, "context_expired")
        changed = deepcopy(self.bank)
        changed["bank_version"] = "0" * 64
        with patch("apps.voice_gateway.contexts.load_manifest", return_value=changed):
            self.code(self.interpret(token), 409, "bank_mismatch")

    def test_assessment_change_during_upstream_call_discards_output(self):
        token = self.context(assessment_id=self.own.pk, assessment_version=assessment_version(self.own))
        def changed(*args, **kwargs):
            AssessmentResult.objects.filter(pk=self.own.pk).update(prakriti_result={"synthetic": 2})
            return fake_service(*args, **kwargs)
        self.mock.side_effect = changed
        self.code(self.interpret(token), 409, "stale_assessment")

    def test_transcription_uses_language_from_signed_context(self):
        for language in ("hi", "en"):
            token = self.context(locale=language)
            response = self.post_audio(token)
            self.assertEqual(200, response.status_code, response.data)
            self.assertEqual(language, response.data["locale"])
            self.assertTrue(self.mock.call_args.args[0].endswith("locale=" + language))
            self.assertEqual(WAV, self.mock.call_args.kwargs["data"])

    def test_invalid_audio_mime_size_duration_rate_channels_and_header(self):
        token = self.context()
        for raw, mime, status, code in ((b"bad", "audio/wav", 400, "invalid_audio"), (WAV, "audio/mp3", 415, "unsupported_format"),
                                       (b"a" * 524289, "audio/wav", 413, "payload_too_large"),
                                       (wav(.5), "audio/wav", 400, "invalid_audio"), (wav(15.01), "audio/wav", 400, "invalid_audio"),
                                       (wav(rate=8000), "audio/wav", 400, "invalid_audio"), (wav(channels=2), "audio/wav", 400, "invalid_audio"),
                                       (WAV + b"hidden", "audio/wav", 400, "invalid_audio"), (WAV[:-1], "audio/wav", 400, "invalid_audio")):
            self.code(self.post_audio(token, raw, mime), status, code)
        self.mock.assert_not_called()

    def test_content_encoding_and_query_injection_are_rejected(self):
        token = self.context()
        self.code(self.post_audio(token, HTTP_CONTENT_ENCODING="gzip"), 415, "unsupported_format")
        self.code(self.client.get("/api/voice/capabilities/?patient_id=123"), 400, "invalid_request")

    def test_interpretation_is_question_bound_and_requires_confirmation(self):
        token = self.context(component="agni", question_id="8")
        response = self.interpret(token)
        self.assertEqual(200, response.status_code, response.data)
        self.assertEqual("vishamagni", response.data["option_id"])
        self.assertTrue(response.data["requires_confirmation"])
        body = json.loads(self.mock.call_args.kwargs["data"])
        self.assertEqual("answer", body["purpose"])
        self.assertNotIn("context", body)
        self.assertEqual(["mandagni", "vishamagni", "samagni"], [o["id"] for o in body["question"]["options"]])
        self.assertNotIn("owner", body)
        self.assertNotIn("assessment_id", body)

    def test_ambiguous_negated_and_incidental_numbers_never_select_option(self):
        token = self.context()
        for transcript, status in (("one or two", "ambiguous"), ("not option two", "no_match"), ("I eat three meals", "no_match")):
            response = self.interpret(token, transcript)
            self.assertEqual(200, response.status_code)
            self.assertEqual(status, response.data["status"])
            self.assertIsNone(response.data["option_id"])
            self.assertFalse(response.data["requires_confirmation"])

    def test_invalid_upstream_option_or_question_ids_and_llm_source_are_rejected(self):
        token = self.context(component="agni", question_id="8")
        for update in ({"candidate_option_ids": ["tikshnagni"], "option_id": "tikshnagni"}, {"source": "ollama"},
                       {"question_id": "9"}, {"bank_version": "0" * 64}, {"option_id": "mandagni"},
                       {"requires_confirmation": False}, {"candidate_option_ids": ["vishamagni", "vishamagni"]},
                       {"reason": ["not-a-string"]}, {"revision": False}):
            self.mock.side_effect = lambda *a, update=update, **kw: {**fake_service(*a, **kw), **update}
            self.code(self.interpret(token), 502, "upstream_invalid")

    def test_client_cannot_supply_question_options_or_llm_mode(self):
        token = self.context()
        for extra in ({"question": {}}, {"purpose": "question_help"}, {"option_id": "A"}, {"user_id": self.other.pk}):
            self.code(self.interpret(token, **extra), 400, "invalid_request")
        self.mock.assert_not_called()

    def test_question_synthesis_uses_canonical_text_and_validates_output(self):
        token = self.context()
        response = self.client.post("/api/voice/synthesize/", {"context": token, "purpose": "question"}, format="json")
        self.assertEqual(200, response.status_code, response.content[:100])
        self.assertEqual(WAV, response.content)
        self.assertEqual(hashlib.sha256(WAV).hexdigest(), response["X-Audio-SHA256"])
        body = json.loads(self.mock.call_args.kwargs["data"])
        self.assertIn(resolve(self.bank, "prakriti", "1")["prompt"], body["text"])
        self.assertIn("Option 3.", body["text"])
        self.assertEqual("private, no-store", response["Cache-Control"])

    def test_option_synthesis_rejects_agni_question_eight_fourth_option(self):
        token = self.context(component="agni", question_id="8")
        self.code(self.client.post("/api/voice/synthesize/", {"context": token, "purpose": "option", "option_id": "tikshnagni"}, format="json"), 400, "invalid_option")
        self.mock.assert_not_called()

    def test_hindi_instructions_work_without_fabricating_question_translations(self):
        token = self.context(locale="hi")
        self.code(self.client.post("/api/voice/synthesize/", {"context": token, "purpose": "question"}, format="json"), 422, "translation_unavailable")
        response = self.client.post("/api/voice/synthesize/", {"context": token, "purpose": "instruction", "instruction": "answer_prompt"}, format="json")
        self.assertEqual(200, response.status_code)
        body = json.loads(self.mock.call_args.kwargs["data"])
        self.assertEqual("hi", body["locale"])
        self.assertEqual("कृपया अपना उत्तर बोलिए।", body["text"])

    def test_arbitrary_text_synthesis_and_duplicate_or_large_json_are_rejected(self):
        token = self.context()
        self.code(self.client.post("/api/voice/synthesize/", {"context": token, "purpose": "question", "text": "unapproved"}, format="json"), 400, "invalid_request")
        for raw in (b'{"context":"a","context":"b"}', b'{"context":NaN}', b"not json"):
            self.code(self.client.post("/api/voice/interpret-answer/", raw, content_type="application/json"), 400, "invalid_request")
        self.code(self.client.post("/api/voice/interpret-answer/", b"x" * 16385, content_type="application/json"), 413, "payload_too_large")
        self.mock.assert_not_called()

    def test_upstream_downtime_timeout_queue_and_invalid_transcript(self):
        token = self.context()
        for code, status in (("voice_unavailable", 503), ("voice_timeout", 504), ("queue_full", 429)):
            self.mock.side_effect = GatewayError(code, status, True)
            self.code(self.post_audio(token), status, code)
        self.mock.side_effect = lambda *a, **kw: {**fake_service(*a, **kw), "transcript": "x" * 501}
        self.code(self.post_audio(token), 502, "upstream_invalid")

    def test_invalid_tts_wav_hash_and_service_capabilities_fail_closed(self):
        token = self.context()
        for raw, headers in ((b"not wav", {}), (WAV, {"x-voice-profile": "system_speech_en", "x-audio-sample-rate": "16000", "x-audio-sha256": "wrong"})):
            self.mock.return_value = (raw, headers)
            self.mock.side_effect = None
            self.code(self.client.post("/api/voice/synthesize/", {"context": token, "purpose": "question"}, format="json"), 502, "upstream_invalid")
        value = capabilities()
        value["interpretation"]["llm_answer_selection"] = True
        self.mock.return_value = value
        self.code(self.client.get("/api/voice/capabilities/"), 502, "upstream_invalid")

    def test_no_audio_transcript_database_storage_upload_or_cache_persistence(self):
        token = self.context()
        text = "SENSITIVE-SYNTHETIC-TRANSCRIPT-never-store"
        before = (AssessmentResult.objects.count(), PatientProfile.objects.count())
        with patch("django.core.files.storage.FileSystemStorage._save", side_effect=AssertionError("disk write")), \
             patch("django.core.files.uploadhandler.TemporaryFileUploadHandler.new_file", side_effect=AssertionError("file upload")), \
             CaptureQueriesContext(connection) as queries:
            self.assertEqual(200, self.post_audio(token).status_code)
            self.assertEqual(200, self.interpret(token, text).status_code)
            self.assertEqual(200, self.client.post("/api/voice/synthesize/", {"context": token, "purpose": "question"}, format="json").status_code)
        self.assertFalse(any(q["sql"].lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE", "CREATE")) for q in queries))
        self.assertEqual(before, (AssessmentResult.objects.count(), PatientProfile.objects.count()))
        self.assertNotIn(text, repr(cache._cache))
        self.assertNotIn(WAV, b"".join(v for v in cache._cache.values() if isinstance(v, bytes)))

    def test_unexpected_errors_do_not_echo_or_log_sensitive_values(self):
        token = self.context()
        text = "synthetic-sensitive-utterance"
        capture = StringIO()
        handler = logging.StreamHandler(capture)
        logger = logging.getLogger("django.request")
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        self.mock.side_effect = RuntimeError(text + settings.VOICE_SERVICE_TOKEN)
        response = self.interpret(token, text)
        self.code(response, 500, "internal_error")
        for secret in (text, settings.VOICE_SERVICE_TOKEN, token):
            self.assertNotIn(secret, response.content.decode() + capture.getvalue())

    @override_settings(VOICE_GATEWAY_AUDIO_RATE="1/min")
    def test_patient_rate_limit_blocks_before_a_second_service_call(self):
        token = self.context()
        self.assertEqual(200, self.post_audio(token).status_code)
        self.code(self.post_audio(token), 429, "rate_limited")
        self.assertEqual(1, self.mock.call_count)


class ContractAndClientTests(SimpleTestCase):
    def test_gateway_imports_without_ml_network_database_or_file_writes(self):
        script = r'''
import os,sys,importlib,importlib.abc
sys.path[:0] = [ROOT + '/backend', ROOT + '/scripts']
os.environ['DJANGO_SETTINGS_MODULE'] = 'voice_gateway_test_settings'
blocked = {'torch','torchaudio','numpy','transformers','faster_whisper','ollama','sounddevice','soundfile','voice_service'}
class Guard(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in blocked: raise AssertionError('Forbidden dependency: ' + fullname)
sys.meta_path.insert(0,Guard())
def audit(event,args):
    if event in {'sqlite3.connect','socket.connect','socket.bind','subprocess.Popen','os.mkdir','os.remove','os.rename'}:
        raise AssertionError('Import side effect: ' + event)
    if event == 'open':
        mode,flags=args[1],args[2]
        if (isinstance(mode,str) and any(c in mode for c in 'wax+')) or (isinstance(flags,int) and flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT)):
            raise AssertionError('Import wrote a file')
sys.addaudithook(audit)
# This is an import-only SQLite probe, not a non-debug HTTP deployment.
# Release startup validation is exercised separately with the full profile.
from django.conf import settings
settings.DEBUG = True
import django
django.setup()
for name in ('audio','client','contexts','contracts','serializers','views','urls'):
    importlib.import_module('apps.voice_gateway.' + name)
print('GATEWAY_IMPORT_SAFE')
'''
        env = dict(os.environ, VEDAMRIT_SKIP_ENV_FILE="1", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, "-B", "-c", "ROOT=" + repr(str(ROOT)) + "\n" + script],
                                    cwd=folder, env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual("GATEWAY_IMPORT_SAFE", result.stdout.strip())
            self.assertEqual([], list(Path(folder).iterdir()))

    def test_manifest_native_hashes_are_current_and_only_presentation_fields_exported(self):
        manifest = load_manifest()
        self.assertEqual(3, len(manifest["sources"]))
        for relative, digest in manifest["sources"].items():
            self.assertEqual(digest, hashlib.sha256((ROOT / relative).read_bytes()).hexdigest())
        for component in manifest["components"]:
            for q in component["questions"]:
                self.assertEqual({"id", "prompt", "options"}, set(q))
                self.assertTrue(all(set(o) == {"id", "label"} for o in q["options"]))

    def test_stale_native_export_or_corrupt_manifest_fails_closed(self):
        with patch("apps.voice_gateway.contracts.hashlib.sha256") as digest:
            digest.return_value.hexdigest.return_value = "invalid"
            with self.assertRaises(GatewayError):
                load_manifest()

    def test_client_restricts_config_to_literal_loopback_and_requires_both_secrets(self):
        with override_settings(SECRET_KEY="dev-only-change-this"), self.assertRaises(GatewayError):
            configuration()
        for url in ("https://example.com", "http://localhost:8765", "http://127.0.0.1:8765/other", "http://secret@127.0.0.1:8765", "http://127.0.0.1:8765?url=external", "http://127.0.0.1:0"):
            with override_settings(VOICE_SERVICE_URL=url), self.assertRaises(GatewayError):
                configuration()

    @override_settings(VOICE_SERVICE_URL='http://127.0.0.1:8765')
    def test_http_client_uses_internal_auth_no_proxy_no_redirect_no_patient_identity(self):
        response = Mock(status=200)
        response.read1.side_effect = [b'{"ok":true}', b'']
        rid = str(uuid4())
        response.getheaders.return_value = [("Content-Type", "application/json"), ("X-Request-ID", rid)]
        conn = Mock()
        conn.getresponse.return_value = response
        with patch("apps.voice_gateway.client.http.client.HTTPConnection", return_value=conn) as factory:
            self.assertEqual({"ok": True}, VoiceClient()._request("/api/v1/capabilities", rid))
        factory.assert_called_once_with("127.0.0.1", 8765, timeout=2)
        headers = conn.request.call_args.kwargs["headers"]
        self.assertEqual("Bearer " + settings.VOICE_SERVICE_TOKEN, headers["Authorization"])
        self.assertEqual({"Authorization", "X-Request-ID", "Accept"}, set(headers))
        conn.close.assert_called()

    def test_http_errors_timeouts_oversize_redirects_and_malformed_responses(self):
        rid = str(uuid4())
        for status, expected in ((401, "voice_unavailable"), (503, "voice_unavailable"), (504, "voice_timeout"), (429, "queue_full"), (302, "upstream_invalid")):
            response = Mock(status=status)
            response.read1.side_effect = [b"{}", b""]
            conn = Mock()
            conn.getresponse.return_value = response
            with patch("apps.voice_gateway.client.http.client.HTTPConnection", return_value=conn), self.assertRaises(GatewayError) as error:
                VoiceClient()._request("/api/v1/capabilities", rid)
            self.assertEqual(expected, error.exception.code)
        for exception, expected in ((TimeoutError(), "voice_timeout"), (ConnectionRefusedError(), "voice_unavailable")):
            conn = Mock()
            conn.connect.side_effect = exception
            with patch("apps.voice_gateway.client.http.client.HTTPConnection", return_value=conn), self.assertRaises(GatewayError) as error:
                VoiceClient()._request("/api/v1/capabilities", rid)
            self.assertEqual(expected, error.exception.code)

    @override_settings(VOICE_SERVICE_TIMEOUT=1)
    def test_hard_deadline_stops_a_trickling_local_response(self):
        rid = str(uuid4())
        class Slow(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("X-Request-ID", rid)
                self.end_headers()
                try:
                    for chunk in (b'{"x":"', b'a', b'b', b'c', b'd', b'e', b'f', b'"}'):
                        self.wfile.write(chunk)
                        self.wfile.flush()
                        time.sleep(.25)
                except OSError:
                    pass
        server = HTTPServer(("127.0.0.1", 0), Slow)
        thread = threading.Thread(target=server.handle_request, daemon=True)
        thread.start()
        started = time.monotonic()
        try:
            with override_settings(VOICE_SERVICE_URL=f"http://127.0.0.1:{server.server_port}"), self.assertRaises(GatewayError) as error:
                VoiceClient()._request("/api/v1/capabilities", rid)
            self.assertEqual("voice_timeout", error.exception.code)
            self.assertLess(time.monotonic() - started, 1.8)
        finally:
            server.server_close()
            thread.join(3)
