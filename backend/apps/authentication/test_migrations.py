from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase


class SessionMigrationTests(TransactionTestCase):
    def test_disposable_database_upgrade_preserves_accounts_without_adopting_tokens(self):
        executor=MigrationExecutor(connection)
        latest=executor.loader.graph.leaf_nodes()
        try:
            executor.migrate([('authentication',None)])
            old=MigrationExecutor(connection).loader.project_state([('auth','0012_alter_user_first_name_max_length')]).apps
            account=old.get_model('auth','User').objects.create(username='synthetic-upgrade-user',password='!unusable')
            executor=MigrationExecutor(connection);executor.migrate(latest)
            apps=executor.loader.project_state(latest).apps
            self.assertTrue(apps.get_model('auth','User').objects.filter(pk=account.pk).exists())
            self.assertEqual(apps.get_model('authentication','AuthSession').objects.count(),0)
            self.assertEqual(apps.get_model('authentication','SessionAudit').objects.count(),0)
        finally:MigrationExecutor(connection).migrate(latest)
