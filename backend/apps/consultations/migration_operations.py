from django.db.migrations.operations.models import AddConstraint
from django.contrib.postgres.operations import BtreeGistExtension


class PostgresBtreeGistExtension(BtreeGistExtension):
    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        # Extensions are shared database infrastructure, not owned by this app.
        # Roll back our constraints/tables without dropping another app's extension.
        pass


class PostgresAddConstraint(AddConstraint):
    """Keep exclusion state portable; only PostgreSQL provides its DB guarantee."""
    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        if schema_editor.connection.vendor == "postgresql":
            super().database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        if schema_editor.connection.vendor == "postgresql":
            super().database_backwards(app_label, schema_editor, from_state, to_state)
