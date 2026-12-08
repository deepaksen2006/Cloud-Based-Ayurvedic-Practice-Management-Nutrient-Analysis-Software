"""Synthetic, isolated-DB completeness/isolation tests with real deterministic graph.

Only semantic retrieval is replaced by an explicitly synthetic passage. No LLM,
OCR, patient database or model download is needed for the two-account tests.
"""
from copy import deepcopy
from io import BytesIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from django.test import SimpleTestCase, override_settings
from rest_framework.test import APITestCase
from pypdf import PdfReader
from agent_engine.agents.food_filter import FoodFilter
from agent_engine.agents.safety import safety_fact_checker_agent
from agent_engine.services.food_restrictions import matches_food_restriction
from agent_engine.services.patient_context import attach_context, report_context
from .models import PatientProfile, WellnessPlan, FinalReport, AgentRun
from .tests import sample_payload, successful_agent_response


class ConstraintTests(SimpleTestCase):
    def test_aliases_and_word_boundaries(self):
        for ingredient, allergy in [('groundnut_oil', 'Peanuts'), ('arachis oil', 'peanuts'),
                ('sodium_caseinate', 'Milk'), ('whey protein', 'milk'), ('paneer', 'milk'), ('tofu', 'soy')]:
            with self.subTest(ingredient=ingredient):
                self.assertTrue(matches_food_restriction({'ingredients': [ingredient]}, allergy))
        self.assertFalse(matches_food_restriction({'ingredients': ['eggplant']}, 'egg'))
        self.assertFalse(matches_food_restriction({'ingredients': ['chamomile']}, 'ham'))

    def test_unknown_recipe_and_generic_oil_are_not_assumed_safe(self):
        for food in [{'food_name': 'Unknown recipe'}, {'food_name': 'Recipe', 'ingredients': ['unknown']},
                     {'food_name': 'Recipe', 'ingredients': ['rice', 'oil']},
                     {'food_name': 'Recipe', 'ingredients': ['rice'], 'ingredients_complete': False}]:
            self.assertFalse(FoodFilter().filter_foods([food], {'allergies': ['Peanuts']})[0])

    def test_vegetarian_aliases_and_milk_allergy_override_wrong_diet_label(self):
        for ingredient, profile in [('egg yolk', {'dietary_preference': 'vegetarian'}),
                                     ('whey', {'allergies': ['Milk']}),
                                     ('milk', {'dietary_preference': 'vegan'})]:
            food = {'food_name': 'Synthetic dish', 'diet_type': 'vegan', 'ingredients': [ingredient]}
            self.assertFalse(FoodFilter().filter_foods([food], profile)[0])

    def test_unknown_is_distinct_from_none_and_ai_claims_are_replaced(self):
        context = report_context({'allergies': None, 'foods_to_avoid': [], 'health_conditions': ['Patient-reported condition'],
                                  'doctor_restrictions': ['low salt']})
        self.assertEqual('unknown', context['safety']['allergies']['status'])
        self.assertEqual('none_recorded', context['safety']['foods_to_avoid']['status'])
        self.assertIn('allergies', context['information_not_provided'])
        self.assertEqual([], context['foods_to_avoid'])
        self.assertEqual(['low salt'], context['safety']['doctor_restrictions']['values'])
        diet = attach_context({'foods_to_avoid': ['invented allergy'], 'patient_context': {'diagnosis': 'invented'}},
                              {'allergies': ['Peanuts'], 'health_conditions': []})
        self.assertEqual(['Peanuts'], [i['item'] for i in diet['foods_to_avoid']])
        self.assertNotIn('diagnosis', diet['patient_context'])

    def test_allergy_review_warning_cannot_downgrade_failed_ingredient_check(self):
        food = {'food_name': 'Synthetic rice dish', 'food_id': 'synthetic', 'ingredients': ['groundnuts'], 'diet_type': 'vegan'}
        state = {'patient_profile': {'allergies': ['Peanuts']}, 'food_candidates': [food],
                 'meal_plan': {'duration_days': 1, 'days': [{'day': 1, 'meals': [
                    {'meal': m, 'foods': [food]} for m in ('breakfast', 'lunch', 'snack', 'dinner')]}]}}
        value = safety_fact_checker_agent(state)['validation_result']
        self.assertEqual('FAIL', value['checks']['patient_constraints'])
        self.assertEqual('FAIL', value['status'])


@override_settings(DEBUG=True, AGENTIC_DRAFT_PREVIEW_ENABLED=True)
class PatientReportIntegrationTests(APITestCase):
    def setUp(self):
        self.folder = TemporaryDirectory(); self.addCleanup(self.folder.cleanup)
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, {'AGENT_ENGINE_REPORT_DIR': self.folder.name}).start()
        patch('agent_engine.integration_service.rag_availability_status', return_value={'available': True, 'status': 'available'}).start()
        self.retrieval = patch('agent_engine.agents.lifestyle.get_lifestyle_rag_evidence', return_value=[
            {'content': 'Synthetic controlled routine and meal timing evidence for software tests only.',
             'metadata': {'source_book': 'synthetic-review-fixture.pdf', 'page': 1}}]).start()

    def patient(self, suffix, allergy, preference):
        self.client.credentials()
        credentials = {'identifier': f'completeness-{suffix}-{uuid4().hex}@example.invalid', 'password': 'Synthetic-' + uuid4().hex}
        response = self.client.post('/api/auth/register/', credentials, format='json')
        self.assertEqual(202, response.status_code, response.data)
        response = self.client.post('/api/auth/login/', credentials, format='json')
        self.assertEqual(200, response.status_code)
        tokens = response.data
        refreshed = self.client.post('/api/auth/token/refresh/', {'refresh': tokens['refresh']}, format='json')
        self.assertEqual(200, refreshed.status_code)
        access = refreshed.data['access']; self.sign_in(access)
        profile = {'name': 'Synthetic Patient ' + suffix, 'age': 34, 'gender': 'female', 'height_cm': '164', 'weight_kg': '58',
            'dietary_preference': preference, 'goal': 'general wellness', 'activity_level': 'moderate',
            'allergies': [allergy], 'food_intolerances': [], 'foods_to_avoid': [], 'health_conditions': [],
            'current_medicines': [], 'medicine_allergies': [], 'medication_restrictions': [], 'doctor_restrictions': [],
            'pregnancy_information': 'not_pregnant'}
        saved = self.client.put('/api/profile/', profile, format='json')
        self.assertEqual(200, saved.status_code)
        assessment = self.client.post('/api/agentic/assessments/', {'assessment': sample_payload()['assessment']}, format='json')
        self.assertEqual(201, assessment.status_code)
        payload = {'assessment_id': assessment.data['id'], 'assessment_version': assessment.data['assessment_version'],
            'profile_version': saved.data['profile_version'], 'generation_id': str(uuid4()), 'plan_days': 7,
            # Client-supplied medical context must never override saved patient data.
            'patient_profile': {'allergies': ['invented'], 'health_conditions': ['unverified OCR diagnosis']}}
        return access, payload

    def sign_in(self, access):
        self.client.credentials(HTTP_AUTHORIZATION='Bearer ' + access, HTTP_X_VEDAMRIT_DRAFT_PREVIEW='1')

    def test_two_patients_real_graph_persistence_refresh_logout_and_pdf(self):
        patients = []
        for label, allergy, preference in [('A', 'Peanuts', 'vegetarian'), ('B', 'Milk', 'non-vegetarian')]:
            access, payload = self.patient(label, allergy, preference)
            response = self.client.post('/api/agentic/plans/', payload, format='json')
            self.assertEqual(201, response.status_code, response.data)
            self.assertTrue(response.data['draft_view_allowed'], response.data.get('validation'))
            plan = WellnessPlan.objects.get(pk=response.data['id'])
            self.assertEqual([allergy], plan.agent_run.request_payload['patient_profile']['allergies'])
            self.assertEqual(str(plan.user_id), plan.agent_run.response_payload['workflow']['patient_id'])
            self.assertEqual([], plan.diet_plan['patient_context']['safety']['health_conditions']['values'])
            self.assertEqual('PENDING', plan.doctor_status)
            for day in plan.diet_plan['days']:
                for meal in day['meals']:
                    for food in meal['foods']:
                        self.assertFalse(matches_food_restriction(food, allergy), food['food_name'])
                        self.assertFalse(FoodFilter().filter_foods([food], plan.agent_run.request_payload['patient_profile'])[1])
            pdf = self.client.get(f'/api/agentic/plans/{plan.pk}/draft-pdf/')
            self.assertEqual(200, pdf.status_code, getattr(pdf, 'data', None))
            text = '\n'.join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
            for title in ('Patient profile', 'Dosha assessment and digestion', 'Allergies and dietary restrictions',
                          'Foods to avoid', 'Relevant health considerations', 'Information not provided', 'Doctor review status', 'Lifestyle recommendations'):
                self.assertIn(title, text)
            self.assertIn('Synthetic Patient ' + label, text)
            self.assertIn(allergy, text)
            # Keep synthetic QA artifacts only, outside test database storage.
            out = Path(__file__).resolve().parents[3] / 'build/patient-diet-audit'
            out.mkdir(parents=True, exist_ok=True)
            (out / f'Patient-{label}-synthetic.pdf').write_bytes(pdf.content)
            patients.append((access, plan.pk, plan.assessment_id, payload, pdf.content))
        self.assertEqual(2, len({p[2] for p in patients}))
        self.assertFalse(FinalReport.objects.exists())
        for index, (access, plan_id, _, payload, pdf_bytes) in enumerate(patients):
            self.client.credentials()  # Logout: no anonymous profile/report access.
            self.assertEqual(401, self.client.get(f'/api/agentic/plans/{plan_id}/').status_code)
            self.sign_in(access)
            detail = self.client.get(f'/api/agentic/plans/{plan_id}/')
            self.assertEqual(200, detail.status_code)
            self.assertEqual([plan_id], [r['id'] for r in self.client.get('/api/agentic/plans/').data])
            other_id = patients[1-index][1]
            for path in (f'/api/agentic/plans/{other_id}/', f'/api/agentic/plans/{other_id}/draft-pdf/', f'/api/agentic/plans/{other_id}/report/'):
                self.assertEqual(404, self.client.get(path).status_code)
            repeated = self.client.post('/api/agentic/plans/', payload, format='json')
            self.assertEqual(plan_id, repeated.data['id'])
            self.assertEqual(pdf_bytes, self.client.get(f'/api/agentic/plans/{plan_id}/draft-pdf/').content)
        self.assertEqual(2, AgentRun.objects.count())
        self.assertTrue(self.retrieval.called)

    def test_unanswered_allergy_blocks_generation_and_remains_unknown(self):
        access, payload = self.patient('Unknown', 'Peanuts', 'vegetarian')
        saved = self.client.patch('/api/profile/', {'allergies': None}, format='json')
        self.assertIsNone(saved.data['allergies'])
        payload['profile_version'] = saved.data['profile_version']
        with patch('apps.agentic_reports.services.generate_personalized_plan') as graph:
            response = self.client.post('/api/agentic/plans/', payload, format='json')
        self.assertEqual(400, response.status_code)
        graph.assert_not_called()

    def test_unsafe_structured_output_is_saved_as_failed_not_shown_as_safe(self):
        access, payload = self.patient('Unsafe', 'Milk', 'non-vegetarian')
        result = successful_agent_response()
        result['diet_plan']['days'][0]['meals'][0]['foods'][0]['ingredients'] = ['whey']
        with patch('apps.agentic_reports.services.generate_personalized_plan', return_value=result):
            response = self.client.post('/api/agentic/plans/', payload, format='json')
        self.assertEqual(201, response.status_code)
        self.assertFalse(response.data['draft_view_allowed'])
        self.assertIsNone(response.data['diet_plan'])
        plan = WellnessPlan.objects.get()
        self.assertEqual('FAIL', plan.validation_status)
        self.assertEqual(409, self.client.get(f'/api/agentic/plans/{plan.pk}/draft-pdf/').status_code)
