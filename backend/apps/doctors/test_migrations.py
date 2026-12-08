from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class DoctorCredentialMigrationTests(TransactionTestCase):
    def test_private_storage_upgrade_does_not_move_files_or_certify_legacy_credentials(self):
        executor=MigrationExecutor(connection); latest=executor.loader.graph.leaf_nodes()
        before=[('doctors','0002_doctorprofile_created_by_doctorprofile_is_active_and_more')]
        executor.migrate(before)
        try:
            old=executor.loader.project_state(before).apps.get_model('doctors','DoctorProfile')
            legacy=old.objects.create(full_name='Synthetic historical doctor',phone='9000000031',email='legacy-doctor@example.invalid',
                bams_registration_number='LEGACY-31',specialization='Ayurveda',experience=2,clinic_name='Synthetic legacy clinic',
                consultation_fee='0',degree_certificate='doctor_certificates/legacy.pdf',is_verified=False,verification_status='PENDING')
            executor=MigrationExecutor(connection);executor.migrate(latest)
            current=executor.loader.project_state(latest).apps.get_model('doctors','DoctorProfile').objects.get(pk=legacy.pk)
            self.assertEqual(current.registration_jurisdiction,'');self.assertEqual(current.credential_sha256,'')
            self.assertEqual(current.degree_certificate.name,'doctor_certificates/legacy.pdf')
            self.assertEqual(current.verification_status,'PENDING');self.assertFalse(current.is_verified)
            executor.migrate(before);executor=MigrationExecutor(connection);executor.migrate(latest)
            restored=executor.loader.project_state(latest).apps.get_model('doctors','DoctorProfile').objects.get(pk=legacy.pk)
            self.assertEqual(restored.email,legacy.email);self.assertEqual(restored.degree_certificate.name,'doctor_certificates/legacy.pdf')
        finally:
            MigrationExecutor(connection).migrate(latest)
