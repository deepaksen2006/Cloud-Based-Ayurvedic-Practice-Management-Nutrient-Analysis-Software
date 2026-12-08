"""A single synthetic verification operator on the explicitly owned test DB."""
import json,os,secrets
from pathlib import Path
import django
django.setup()
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
root=Path(os.environ['PHASE7_ROOT']);proof=json.loads((root/'postgres-owned.json').read_text())
database=settings.DATABASES['default']
assert database['HOST']=='127.0.0.1' and database['NAME']==proof['database'] and str(database['PORT'])==str(proof['port'])!='5432'
identifier='phase7-verifier-'+secrets.token_hex(8)+'@example.invalid';password=secrets.token_urlsafe(32)
user=get_user_model().objects.create_user(identifier,email=identifier,password=password,is_staff=True)
user.user_permissions.add(Permission.objects.get(codename='verify_directory'))
(root/'release-fixtures.private.json').write_text(json.dumps({'verifier_identifier':identifier,'verifier_password':password}))
