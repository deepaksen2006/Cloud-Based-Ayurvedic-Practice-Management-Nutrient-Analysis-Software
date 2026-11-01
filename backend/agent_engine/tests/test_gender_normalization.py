import unittest
from agent_engine.gender import normalize_gender
from agent_engine.contracts import parse_agent_engine_request, AgentEngineInputError
from test_integration_service import valid_payload


class GenderNormalizationTests(unittest.TestCase):
    def test_supported_spelling_variants_reach_engine_as_canonical_values(self):
        for value in ("Male", "male", "MALE", "Female", "female", "FEMALE", "Other", "OTHER", " mAlE "):
            with self.subTest(value=value):
                payload = valid_payload()
                payload["patient_profile"]["gender"] = value
                self.assertEqual(parse_agent_engine_request(payload).patient_profile["gender"], value.strip().lower())

    def test_unknown_values_are_never_mapped_to_other(self):
        for value in (None, "", "Unknown", "UNKNOWN", "nonbinary", 42, {}, []):
            with self.subTest(value=value):
                self.assertEqual(normalize_gender(value), value)
                payload = valid_payload()
                payload["patient_profile"]["gender"] = value
                with self.assertRaises(AgentEngineInputError):
                    parse_agent_engine_request(payload)

    def test_missing_gender_stays_a_missing_input_error(self):
        payload = valid_payload()
        del payload["patient_profile"]["gender"]
        with self.assertRaises(AgentEngineInputError):
            parse_agent_engine_request(payload)
