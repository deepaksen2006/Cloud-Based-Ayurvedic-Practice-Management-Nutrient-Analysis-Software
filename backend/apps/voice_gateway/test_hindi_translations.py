"""Draft gating and canonical mappings; synthesis mocked, never human review."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APITestCase
from apps.authentication.sessions import SessionRefreshToken as RefreshToken

from . import translations
from .client import VoiceClient
from .contracts import load_manifest, resolve, ROOT
from .errors import GatewayError
from .tests import fake_service, WAV


def pending_receipt_fixture(test):
    """Draft tests must not depend on the real catalog's current review status."""
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    value = json.loads(translations.REVIEW.read_text(encoding="utf8"))
    value.update(status="pending_human_review", reviewer=None, reviewed_at=None)
    path = Path(folder.name) / "synthetic-review.json"
    path.write_text(json.dumps(value), encoding="utf8")
    replacement = patch.object(translations, "REVIEW", path)
    replacement.start()
    test.addCleanup(replacement.stop)
    return path


class CatalogTests(SimpleTestCase):
    def setUp(self):
        super().setUp()
        self.review = pending_receipt_fixture(self)

    def test_all_53_questions_169_options_and_native_order(self):
        value = translations.load_catalog(False)
        native = load_manifest()
        self.assertEqual("pending_human_review", value["review_status"])
        self.assertFalse(value["approved"])
        self.assertEqual(53, sum(len(c["questions"]) for c in value["components"]))
        self.assertEqual(169, sum(len(q["options"]) for c in value["components"] for q in c["questions"]))
        for c, original in zip(value["components"], native["components"]):
            for q, nq in zip(c["questions"], original["questions"]):
                self.assertEqual([o["id"] for o in nq["options"]], [o["id"] for o in q["options"]])
        self.assertEqual(3, len(value["components"][2]["questions"][7]["options"]))

    @override_settings(DEBUG=False, VOICE_HINDI_TRANSLATION_PREVIEW=True)
    def test_preview_cannot_enable_unreviewed_production(self):
        with self.assertRaises(GatewayError): translations.load_catalog()
        self.assertFalse(translations.metadata()["enabled"])

    @override_settings(DEBUG=True, VOICE_HINDI_TRANSLATION_PREVIEW=False)
    def test_debug_requires_explicit_preview_opt_in(self):
        with self.assertRaises(GatewayError): translations.load_catalog()

    @override_settings(DEBUG=False, VOICE_HINDI_TRANSLATION_PREVIEW=False)
    def test_reviewed_receipt_enables_catalog_without_preview(self):
        value = json.loads(self.review.read_text())
        value.update(status="human_reviewed", reviewer="Synthetic test reviewer", reviewed_at="2026-01-01T00:00:00+00:00")
        self.review.write_text(json.dumps(value))
        result = translations.load_catalog()
        self.assertTrue(result["approved"])
        self.assertTrue(result["enabled"])
        self.assertFalse(result["preview"])

    @override_settings(DEBUG=False, VOICE_HINDI_TRANSLATION_PREVIEW=False)
    def test_changed_bytes_after_review_invalidate_approval(self):
        value = json.loads(self.review.read_text())
        value.update(status="human_reviewed", reviewer="Synthetic test reviewer", reviewed_at="2026-01-01T00:00:00+00:00")
        self.review.write_text(json.dumps(value))
        changed = self.review.with_name("changed-catalog.json")
        changed.write_bytes(translations.CATALOG.read_bytes()+b" ")
        with patch.object(translations, "CATALOG", changed), self.assertRaises(GatewayError):
            translations.load_catalog()

    @override_settings(DEBUG=True, VOICE_HINDI_TRANSLATION_PREVIEW=True)
    def test_altered_ids_order_receipt_or_blank_labels_fail_closed(self):
        original = json.loads(translations.CATALOG.read_text(encoding="utf8"))
        receipt = json.loads(translations.REVIEW.read_text(encoding="utf8"))
        with tempfile.TemporaryDirectory() as tmp:
            catalog, review = Path(tmp)/"hi.json", Path(tmp)/"review.json"
            for mutation in ("id", "order", "missing", "blank", "receipt", "fake_review"):
                value, signed = deepcopy(original), deepcopy(receipt)
                q = value["components"][0]["questions"][0]
                if mutation == "id": q["options"][0]["id"] = "invented"
                if mutation == "order": q["options"].reverse()
                if mutation == "missing": value["components"][1]["questions"].pop()
                if mutation == "blank": q["prompt"] = ""
                catalog.write_text(json.dumps(value, ensure_ascii=False), encoding="utf8")
                signed["translation_sha256"] = hashlib.sha256(catalog.read_bytes()).hexdigest()
                if mutation == "receipt": signed["translation_sha256"] = "0"*64
                if mutation == "fake_review": signed["status"] = "human_reviewed"
                review.write_text(json.dumps(signed), encoding="utf8")
                with patch.object(translations,"CATALOG",catalog), patch.object(translations,"REVIEW",review):
                    with self.subTest(mutation=mutation), self.assertRaises(GatewayError): translations.load_catalog()

    def test_actual_existing_python_interpreter_all_labels_numbers_and_negatives(self):
        voice = ROOT.parent/"vedamrit-voice-assistant"
        interpreter = voice/".venv/Scripts/python.exe"
        if not interpreter.is_file(): self.skipTest("Existing interpreter missing; no installation attempted")
        # Actual deterministic implementation, no ASR/TTS/model imports.
        code = '''import json,sys
from voice_service.assessment.interpreter import Question,Option,interpret_answer
v=json.load(sys.stdin);count=0
for c in v['components']:
 for q in c['questions']:
  question=Question(c['id'],q['id'],tuple(Option(o['id'],o['label']) for o in q['options']))
  for i,o in enumerate(q['options'],1):
   for text in (o['label'],'विकल्प '+str(i)):
    result=interpret_answer(text,question,locale='hi');assert result.option_id==o['id'] and result.requires_confirmation;count+=1
  for text in ('one or two','not option two','I eat three meals'):
   assert interpret_answer(text,question,locale='hi').option_id is None;count+=1
print(count)
'''
        result = subprocess.run([str(interpreter),"-B","-c",code], cwd=voice,
            input=translations.CATALOG.read_bytes(), capture_output=True, timeout=15,
            env={**os.environ,"PYTHONIOENCODING":"utf-8","PYTHONDONTWRITEBYTECODE":"1"})
        self.assertEqual(0, result.returncode, "Deterministic translation mapping failed; no model was loaded")
        self.assertEqual("497", result.stdout.decode().strip())


@override_settings(DEBUG=True, VOICE_HINDI_TRANSLATION_PREVIEW=True, VOICE_GATEWAY_RATE="10000/min")
class HindiGatewayTests(APITestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.review = pending_receipt_fixture(self)
        self.user = get_user_model().objects.create_user(username="hindi-synthetic",password="test")
        self.other = get_user_model().objects.create_user(username="hindi-other",password="test")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(self.user).access_token}")
        self.catalog = translations.load_catalog()
        self.bank = load_manifest()
        self.mock = patch.object(VoiceClient,"_request",side_effect=fake_service).start()
        self.addCleanup(patch.stopall)

    def context(self, component="prakriti", question_id="1", **extra):
        response = self.client.post("/api/voice/contexts/", {"client_assessment_id":str(uuid4()),
            "bank_version":self.bank["bank_version"],"component":component,"question_id":question_id,
            "locale":"hi","question_locale":"hi","translation_version":self.catalog["translation_version"],**extra},format="json")
        self.assertEqual(201,response.status_code,response.data)
        self.assertEqual("hi",response.data["question_locale"])
        self.assertEqual(resolve(self.bank,component,question_id),response.data["question"])
        return response.data["context"]

    def test_authenticated_catalog_and_explicit_preview_capabilities(self):
        response = self.client.get("/api/voice/translations/hi/")
        self.assertEqual(200,response.status_code)
        self.assertTrue(response.data["preview"])
        self.assertFalse(response.data["approved"])
        self.assertEqual("private, no-store",response["Cache-Control"])
        self.assertEqual(["en","hi"],self.client.get("/api/voice/capabilities/").data["question_locales"])
        self.client.credentials()
        self.assertEqual(401,self.client.get("/api/voice/translations/hi/").status_code)

    @override_settings(DEBUG=False, VOICE_HINDI_TRANSLATION_PREVIEW=False)
    def test_reviewed_catalog_and_audio_work_without_draft_flag(self):
        value = json.loads(self.review.read_text())
        value.update(status="human_reviewed", reviewer="Synthetic test reviewer", reviewed_at="2026-01-01T00:00:00+00:00")
        self.review.write_text(json.dumps(value))
        response = self.client.get("/api/voice/translations/hi/")
        self.assertEqual(200, response.status_code)
        self.assertTrue(response.data["approved"])
        self.assertFalse(response.data["preview"])
        token = self.context()
        response = self.client.post("/api/voice/synthesize/", {"context":token,"purpose":"question"}, format="json")
        self.assertEqual(200, response.status_code)
        self.assertEqual("hi", response["X-Voice-Question-Locale"])

    def test_all_question_audio_uses_exact_ordered_hindi_and_mms(self):
        for c in self.catalog["components"]:
            for q in c["questions"]:
                with self.subTest(component=c["id"],question=q["id"]):
                    token=self.context(c["id"],q["id"])
                    response=self.client.post("/api/voice/synthesize/",{"context":token,"purpose":"question"},format="json")
                    self.assertEqual(200,response.status_code)
                    self.assertEqual(WAV,response.content)
                    self.assertEqual("hi",response["X-Voice-Question-Locale"])
                    self.assertEqual(self.catalog["translation_version"],response["X-Voice-Translation-Version"])
                    body=json.loads(self.mock.call_args.kwargs["data"])
                    self.assertEqual("hi",body["locale"])
                    self.assertTrue(body["text"].startswith(q["prompt"]+"\n"))
                    offsets=[body["text"].index(o["label"]) for o in q["options"]]
                    self.assertEqual(sorted(offsets),offsets)
                    self.assertNotIn("Option ",body["text"])

    def test_translated_option_and_english_alias_keep_canonical_ids(self):
        token=self.context()
        response=self.client.post("/api/voice/interpret-answer/",{"context":token,"transcript":"विकल्प दो"},format="json")
        self.assertEqual(200,response.status_code)
        self.assertEqual("B",response.data["option_id"])
        body=json.loads(self.mock.call_args.kwargs["data"])
        self.assertEqual(["A","B","C"],[o["id"] for o in body["question"]["options"]])
        self.assertEqual(self.catalog["components"][0]["questions"][0]["options"][0]["label"],body["question"]["options"][0]["label"])
        self.assertEqual([self.bank["components"][0]["questions"][0]["options"][0]["label"]],body["question"]["options"][0]["aliases"])

    def test_wrong_digest_and_unpaired_version_are_rejected(self):
        data={"client_assessment_id":str(uuid4()),"bank_version":self.bank["bank_version"],"component":"prakriti","question_id":"1","locale":"hi","question_locale":"hi","translation_version":"0"*64}
        self.assertEqual(409,self.client.post("/api/voice/contexts/",data,format="json").status_code)
        data.pop("translation_version")
        self.assertEqual(400,self.client.post("/api/voice/contexts/",data,format="json").status_code)

    def test_disabled_after_issue_fails_without_english_fallback(self):
        token=self.context()
        self.mock.reset_mock()
        with override_settings(DEBUG=False):
            response=self.client.post("/api/voice/synthesize/",{"context":token,"purpose":"question"},format="json")
        self.assertEqual(422,response.status_code)
        self.mock.assert_not_called()

    def test_cross_patient_context_and_invalid_agni_option_stay_rejected(self):
        token=self.context("agni","8")
        self.assertEqual(400,self.client.post("/api/voice/synthesize/",{"context":token,"purpose":"option","option_id":"tikshnagni"},format="json").status_code)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {RefreshToken.for_user(self.other).access_token}")
        self.assertEqual(404,self.client.post("/api/voice/synthesize/",{"context":token,"purpose":"question"},format="json").status_code)

    def test_hindi_tts_failure_never_retries_english(self):
        token=self.context();self.mock.reset_mock();self.mock.side_effect=GatewayError("voice_timeout",504,True)
        response=self.client.post("/api/voice/synthesize/",{"context":token,"purpose":"question"},format="json")
        self.assertEqual(504,response.status_code)
        self.assertEqual(1,self.mock.call_count)
        self.assertEqual("hi",json.loads(self.mock.call_args.kwargs["data"])["locale"])
