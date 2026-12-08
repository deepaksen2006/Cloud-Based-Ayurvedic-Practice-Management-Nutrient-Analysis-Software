from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class ApprovedPdfMigrationTests(TransactionTestCase):
    def test_upgrade_preserves_legacy_metadata_without_inventing_pdf_bytes(self):
        before=[('agentic_reports','0004_doctorreview_content_fingerprint_and_more')]
        after=[('agentic_reports','0005_finalreport_pdf_content_finalreport_pdf_sha256')]
        executor=MigrationExecutor(connection);executor.migrate(before)
        try:
            apps=executor.loader.project_state(before).apps
            patient=apps.get_model('auth','User').objects.create(username='synthetic-legacy-pdf')
            assessment=apps.get_model('agentic_reports','AssessmentResult').objects.create(user_id=patient.pk,
                prakriti_result={},vikriti_result={},agni_result={})
            plan=apps.get_model('agentic_reports','WellnessPlan').objects.create(user_id=patient.pk,assessment_id=assessment.pk)
            record=apps.get_model('agentic_reports','FinalReport').objects.create(user_id=patient.pk,
                wellness_plan_id=plan.pk,report_path='legacy://synthetic',report_metadata={'version':1})
            MigrationExecutor(connection).migrate(after)
            from .models import FinalReport
            upgraded=FinalReport.objects.get(pk=record.pk)
            self.assertEqual(upgraded.report_metadata,{'version':1})
            self.assertEqual(bytes(upgraded.pdf_content),b'');self.assertEqual(upgraded.pdf_sha256,'')
            MigrationExecutor(connection).migrate(before);MigrationExecutor(connection).migrate(after)
            self.assertEqual(FinalReport.objects.get(pk=record.pk).report_path,'legacy://synthetic')
        finally:
            executor=MigrationExecutor(connection);executor.migrate(executor.loader.graph.leaf_nodes())
