"""Migration rehearsal exclusively inside the Django-created synthetic test DB."""
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class ReviewMigrationTests(TransactionTestCase):
    before = [('agentic_reports', '0003_doctorassignment_wellnessplan_assignment')]
    after = [('agentic_reports', '0004_doctorreview_content_fingerprint_and_more')]

    def test_forward_reverse_forward_preserves_legacy_root_without_certifying_it(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.before)
        try:
            apps = executor.loader.project_state(self.before).apps
            User = apps.get_model('auth', 'User')
            patient = User.objects.create(username='synthetic-legacy-review')
            Assessment = apps.get_model('agentic_reports', 'AssessmentResult')
            assessment = Assessment.objects.create(user_id=patient.pk, prakriti_result={}, vikriti_result={}, agni_result={})
            Run = apps.get_model('agentic_reports', 'AgentRun')
            run = Run.objects.create(user_id=patient.pk, assessment_id=assessment.pk, status='COMPLETED')
            Plan = apps.get_model('agentic_reports', 'WellnessPlan')
            plan = Plan.objects.create(user_id=patient.pk, assessment_id=assessment.pk, agent_run_id=run.pk,
                                       doctor_status='APPROVED', diet_plan={'synthetic_legacy':True})
            executor = MigrationExecutor(connection);executor.migrate(self.after)
            from .models import WellnessPlan
            from .review_integrity import approval_is_current, effective_doctor_status
            migrated = WellnessPlan.objects.get(pk=plan.pk)
            self.assertEqual(migrated.diet_plan, {'synthetic_legacy':True})
            self.assertEqual(migrated.content_fingerprint, '')
            self.assertFalse(approval_is_current(migrated))
            self.assertEqual(effective_doctor_status(migrated), 'CHANGES_REQUESTED')
            # No shared run yet: structural downgrade is possible in this limited fixture.
            MigrationExecutor(connection).migrate(self.before)
            MigrationExecutor(connection).migrate(self.after)
            self.assertEqual(WellnessPlan.objects.get(pk=plan.pk).diet_plan, {'synthetic_legacy':True})
        finally:
            executor = MigrationExecutor(connection)
            executor.migrate(executor.loader.graph.leaf_nodes())
