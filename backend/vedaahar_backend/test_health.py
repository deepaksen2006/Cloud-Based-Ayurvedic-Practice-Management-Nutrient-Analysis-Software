from unittest.mock import patch
from django.db import DatabaseError
from django.test import TestCase,override_settings

@override_settings(ALLOWED_HOSTS=['testserver'],DEBUG=True)
class HealthTests(TestCase):
    def test_liveness_is_public_minimal_and_non_cacheable(self):
        response=self.client.get('/health/live/')
        self.assertEqual(response.status_code,200);self.assertEqual(response.json(),{'status':'ok'})
        self.assertEqual(response['Cache-Control'],'no-store')
    def test_readiness_checks_migrated_shared_storage(self):
        self.assertEqual(self.client.get('/health/ready/').status_code,200)
    def test_database_failure_has_no_sensitive_error(self):
        with patch('vedaahar_backend.health.connection.cursor',side_effect=DatabaseError('sensitive credential and SQL')):
            response=self.client.get('/health/ready/')
        self.assertEqual(response.status_code,503);self.assertEqual(response.json(),{'status':'unavailable'})
    def test_health_has_no_mutating_methods(self):
        self.assertEqual(self.client.post('/health/ready/').status_code,405)
    @override_settings(DEBUG=False,DOCTOR_CREDENTIAL_PRIVATE_ROOT='/nonexistent-phase7-probe-directory')
    def test_missing_production_private_storage_is_unready(self):
        response=self.client.get('/health/ready/')
        self.assertEqual(response.status_code,503);self.assertEqual(response.json(),{'status':'unavailable'})
