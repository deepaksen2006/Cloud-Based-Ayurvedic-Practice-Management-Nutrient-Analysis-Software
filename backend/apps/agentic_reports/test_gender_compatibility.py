"""Synthetic JWT/ORM regressions. No live patients, speech models or engine calls."""
from copy import deepcopy
from unittest.mock import patch
from uuid import uuid4
from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APITestCase
from . import test_draft_generation as fixtures
from . import test_draft_pdf as pdf_fixtures
from .assessment_sync import content_version
from .generation import profile_payload, profile_version
from .models import AgentRun, AssessmentResult, PatientProfile, WellnessPlan, FinalReport
from .tests import successful_agent_response, sample_payload


@override_settings(DEBUG=True, AGENTIC_DRAFT_PREVIEW_ENABLED=True)
class GenderCompatibilityTests(APITestCase):
    setUp = fixtures.DraftGenerationTests.setUp
    sign_in = fixtures.DraftGenerationTests.sign_in
    generate = fixtures.DraftGenerationTests.generate
    plan = pdf_fixtures.DraftPdfTests.plan

    def legacy_plan(self, gender="Male"):
        # Construct a pre-fix persisted snapshot in the isolated test database.
        self.profile.gender = gender
        self.profile.save(update_fields=["gender"])
        self.payload["profile_version"] = profile_version(self.profile)
        plan = self.plan()
        run = plan.agent_run
        payload = deepcopy(run.request_payload)
        payload["patient_profile"]["gender"] = gender
        payload["runtime"]["profile_version"] = content_version(payload["patient_profile"])
        payload["runtime"]["generation_fingerprint"] = content_version({k:payload[k] for k in ("patient_profile","assessment","plan_days")})
        run.request_payload = payload
        run.save(update_fields=["request_payload"])
        return plan

    def test_case_only_profile_save_preserves_version_and_plan(self):
        plan = self.legacy_plan()
        version = self.client.get("/api/profile/").data["profile_version"]
        saved = self.client.patch("/api/profile/", {"gender":"male"}, format="json")
        self.assertEqual(saved.data["profile_version"], version)
        self.assertTrue(self.client.get(f"/api/agentic/plans/{plan.pk}/").data["inputs_current"])

    def test_supported_api_variants_are_canonical_with_equal_versions(self):
        for canonical in ("male", "female", "other"):
            versions = []
            for spelling in (canonical.title(), canonical, canonical.upper(), " " + canonical + " "):
                with self.subTest(spelling=spelling):
                    response = self.client.patch("/api/profile/", {"gender":spelling}, format="json")
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.data["gender"], canonical)
                    self.profile.refresh_from_db()
                    self.assertEqual(self.profile.gender, canonical)
                    versions.append(response.data["profile_version"])
            self.assertEqual(len(set(versions)), 1)

    def test_legacy_database_values_are_normalized_on_read_without_writes(self):
        for value in ("Male", "MALE", "Female", "FEMALE"):
            self.profile.gender = value
            self.profile.save(update_fields=["gender"])
            response = self.client.get("/api/profile/")
            self.assertEqual(response.data["gender"], value.lower())
            self.profile.refresh_from_db()
            self.assertEqual(self.profile.gender, value)

    def test_legacy_plan_detail_list_status_generation_and_pdf_remain_compatible(self):
        from io import BytesIO
        from pypdf import PdfReader
        for spelling in ("Male", "FEMALE"):
            with self.subTest(spelling=spelling):
                plan = self.legacy_plan(spelling)
                run = plan.agent_run
                run.refresh_from_db()
                original_snapshot = deepcopy(run.request_payload)
                original_plan = WellnessPlan.objects.values().get(pk=plan.pk)
                source_version = original_snapshot["runtime"]["profile_version"]
                saved = self.client.patch("/api/profile/", {"gender":spelling.lower()}, format="json")
                current_version = saved.data["profile_version"]
                for path in (f"/api/agentic/plans/{plan.pk}/",):
                    result = self.client.get(path)
                    self.assertEqual(result.status_code, 200)
                    self.assertTrue(result.data["inputs_current"])
                    self.assertEqual(result.data["profile_version"], current_version)
                status_only = self.client.get(f"/api/agentic/plans/{plan.pk}/status/")
                self.assertEqual(status_only.status_code, 200)
                self.assertEqual(status_only.data["doctor_status"], "PENDING")
                listing = self.client.get("/api/agentic/plans/").data
                self.assertEqual(next(p for p in listing if p["id"] == plan.pk)["profile_version"], current_version)
                status = self.client.get(f"/api/agentic/generations/{self.payload['generation_id']}/")
                self.assertEqual(status.data["profile_version"], current_version)
                pdf = self.client.get(f"/api/agentic/plans/{plan.pk}/draft-pdf/")
                self.assertEqual(pdf.status_code, 200, getattr(pdf, "data", None))
                text = "\n".join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
                self.assertIn("AI-GENERATED DRAFT", text)
                self.assertIn(source_version, text)  # Original provenance, not rewritten.
                self.assertEqual(self.client.get(f"/api/agentic/plans/{plan.pk}/report/").status_code, 409)
                run.refresh_from_db()
                self.assertEqual(run.request_payload, original_snapshot)
                self.assertEqual(WellnessPlan.objects.values().get(pk=plan.pk), original_plan)
                self.assertFalse(FinalReport.objects.exists())

    def test_legacy_generation_retry_reuses_run_without_regeneration(self):
        plan = self.legacy_plan("MALE")
        saved = self.client.patch("/api/profile/", {"gender":"male"}, format="json")
        result, engine = self.generate({**self.payload, "profile_version":saved.data["profile_version"]})
        self.assertEqual(result.status_code, 201, result.data)
        self.assertEqual(result.data["id"], plan.pk)
        engine.assert_not_called()
        self.assertEqual(AgentRun.objects.count(), 1)
        self.assertEqual(WellnessPlan.objects.count(), 1)

    def test_new_raw_capitalized_generation_fingerprint_is_repeatable(self):
        from .generation import claim_generation
        from .services import _persisted_engine_payload
        assessment = AssessmentResult.objects.get(pk=self.payload["assessment_id"])
        payload = _persisted_engine_payload(self.profile, assessment, self.payload)
        payload["patient_profile"]["gender"] = "Female"
        first, created = claim_generation(self.patient, assessment, deepcopy(payload), self.payload["generation_id"])
        self.assertTrue(created)
        payload["patient_profile"]["gender"] = "FEMALE"
        again, created = claim_generation(self.patient, assessment, payload, self.payload["generation_id"])
        self.assertFalse(created)
        self.assertEqual(first.pk, again.pk)

    def test_corrupt_generation_fingerprint_cannot_be_reused(self):
        plan = self.legacy_plan()
        run = plan.agent_run
        run.request_payload["runtime"]["generation_fingerprint"] = "0" * 64
        run.save(update_fields=["request_payload"])
        result, engine = self.generate()
        self.assertEqual(result.status_code, 409)
        engine.assert_not_called()

    def test_real_gender_change_invalidates_old_plan(self):
        plan = self.legacy_plan("Male")
        before = self.client.get("/api/profile/").data["profile_version"]
        saved = self.client.patch("/api/profile/", {"gender":"FEMALE"}, format="json")
        self.assertNotEqual(before, saved.data["profile_version"])
        self.assertFalse(self.client.get(f"/api/agentic/plans/{plan.pk}/").data["inputs_current"])
        self.assertEqual(self.client.get(f"/api/agentic/plans/{plan.pk}/draft-pdf/").status_code, 409)

    def test_other_relevant_changes_are_not_hidden_by_compatibility(self):
        plan = self.legacy_plan()
        for field, changed, original in (("weight_kg", "64", "58"), ("allergies", ["peanut"], []), ("age", 35, 34)):
            with self.subTest(field=field):
                self.assertEqual(self.client.patch("/api/profile/", {field:changed}, format="json").status_code, 200)
                detail = self.client.get(f"/api/agentic/plans/{plan.pk}/").data
                self.assertFalse(detail["inputs_current"])
                self.assertIsNone(detail["diet_plan"])
                self.assertEqual(self.client.get(f"/api/agentic/plans/{plan.pk}/draft-pdf/").status_code, 409)
                self.client.patch("/api/profile/", {field:original}, format="json")

    def test_unknown_or_unsupported_write_is_rejected_without_changing_profile(self):
        for value in (None, "unknown", "UNKNOWN", "nonbinary", "prefer not to say", "M", 42, {}, []):
            with self.subTest(value=value):
                before = self.client.get("/api/profile/").data
                response = self.client.patch("/api/profile/", {"gender":value}, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertEqual(self.client.get("/api/profile/").data, before)

    def test_missing_or_blank_is_unanswered_not_other_and_cannot_generate(self):
        saved = self.client.patch("/api/profile/", {"gender":""}, format="json")
        self.assertEqual(saved.data["gender"], "")
        self.assertEqual(self.client.patch("/api/profile/", {"name":"Changed name"}, format="json").data["gender"], "")
        result, engine = self.generate({**self.payload, "profile_version":self.client.get("/api/profile/").data["profile_version"]})
        self.assertEqual(result.status_code, 400)
        engine.assert_not_called()

    def test_unknown_legacy_read_is_preserved_not_coerced_to_other(self):
        self.profile.gender = "Unknown Legacy"
        self.profile.save(update_fields=["gender"])
        self.assertEqual(self.client.get("/api/profile/").data["gender"], "Unknown Legacy")
        self.assertEqual(profile_payload(self.profile)["gender"], "Unknown Legacy")
        self.assertEqual(self.client.patch("/api/profile/", {"name":"New name"}, format="json").data["gender"], "Unknown Legacy")

    def test_snapshot_hash_mismatch_is_not_promoted_by_gender_normalization(self):
        plan = self.legacy_plan()
        run = plan.agent_run
        run.refresh_from_db()
        # Snapshot was edited without updating its original provenance hash.
        run.request_payload["patient_profile"]["gender"] = "male"
        run.save(update_fields=["request_payload"])
        self.client.patch("/api/profile/", {"gender":"male"}, format="json")
        detail = self.client.get(f"/api/agentic/plans/{plan.pk}/").data
        self.assertFalse(detail["inputs_current"])
        self.assertIsNone(detail["profile_version"])
        self.assertEqual(self.client.get(f"/api/agentic/plans/{plan.pk}/draft-pdf/").status_code, 409)

    def test_profile_update_then_idempotent_assessment_sync_keeps_legacy_plan_current(self):
        assessment = AssessmentResult.objects.get(pk=self.payload["assessment_id"])
        assessment.canonical_payload["sync"]["submission_id"] = str(uuid4())
        assessment.save(update_fields=["canonical_payload"])
        plan = self.legacy_plan()
        original = self.client.get("/api/agentic/assessments/latest/").data
        self.client.patch("/api/profile/", {"gender":"MALE"}, format="json")
        sync = self.client.post("/api/agentic/assessments/", {"assessment":sample_payload()["assessment"],
            "submission_id":original["submission_id"]}, format="json")
        self.assertEqual(sync.status_code, 200)
        self.assertEqual(sync.data["id"], original["id"])
        self.assertEqual(sync.data["assessment_version"], original["assessment_version"])
        self.assertEqual(AssessmentResult.objects.count(), 1)
        self.assertTrue(self.client.get(f"/api/agentic/plans/{plan.pk}/").data["inputs_current"])

    def test_case_change_during_generation_is_equivalent(self):
        def case_only(_payload):
            self.client.patch("/api/profile/", {"gender":"FEMALE"}, format="json")
            return successful_agent_response()
        with patch("apps.agentic_reports.services.generate_personalized_plan", side_effect=case_only):
            result = self.client.post("/api/agentic/plans/", self.payload, format="json")
        self.assertEqual(result.status_code, 201, result.data)

    def test_other_patients_cannot_access_compatible_plan_generation_or_pdf(self):
        plan = self.legacy_plan()
        generation_id = self.payload["generation_id"]
        other = get_user_model().objects.create_user(username="other-gender-fixture", password="test-only")
        self.sign_in(other)
        for path in (f"/api/agentic/plans/{plan.pk}/", f"/api/agentic/plans/{plan.pk}/draft-pdf/",
                     f"/api/agentic/generations/{generation_id}/"):
            self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get("/api/agentic/plans/").data, [])
        self.client.credentials()
        self.assertEqual(self.client.get(f"/api/agentic/plans/{plan.pk}/").status_code, 401)
