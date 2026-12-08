"""Reverse/reapply schema ONLY on the fresh, still-empty owned cluster."""
from pathlib import Path
import json,os
import django
from .common import write_json

def main():
    django.setup()
    from django.conf import settings
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor
    from django.db.migrations.recorder import MigrationRecorder
    from django.contrib.auth import get_user_model
    root=Path(os.environ['PHASE7_ROOT']);proof=json.loads((root/'postgres-owned.json').read_text());db=settings.DATABASES['default']
    assert db['HOST']=='127.0.0.1' and str(db['PORT'])==str(proof['port'])!='5432' and db['NAME']==proof['database']
    assert db['NAME'].startswith('phase7_') and not get_user_model().objects.exists(),'Refuse rollback of populated or foreign data.'
    executor=MigrationExecutor(connection);targets=executor.loader.graph.leaf_nodes();before=set(MigrationRecorder(connection).applied_migrations())
    executor.migrate([(app,None) for app in sorted(executor.loader.migrated_apps)])
    assert not MigrationRecorder(connection).applied_migrations()
    MigrationExecutor(connection).migrate(targets)
    assert set(MigrationRecorder(connection).applied_migrations())==before
    write_json(root/'migration-roundtrip.json',{'reversed_and_reapplied':True,'applied_migrations':len(before),
        'database_was_empty':True,'configured_database_modified':False,'production_data_rollback_qualified':False})
    return 0

if __name__=='__main__':raise SystemExit(main())
