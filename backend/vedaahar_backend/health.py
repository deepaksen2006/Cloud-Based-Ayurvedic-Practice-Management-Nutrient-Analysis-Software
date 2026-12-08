"""Minimal probes; never return dependency names, exception text or patient data."""
from pathlib import Path
from django.conf import settings
from django.db import DatabaseError,connection
from django.http import JsonResponse
from django.views.decorators.http import require_safe

def response(ready,status=200):
    result=JsonResponse({'status':'ok' if ready else 'unavailable'},status=status)
    result['Cache-Control']='no-store';return result

@require_safe
def live(request):return response(True)

@require_safe
def ready(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1 FROM authentication_authratebucket LIMIT 1')
            cursor.fetchone()
        # These are provisioned by operations; probes never create directories.
        if not settings.DEBUG:
            for name in ['DOCTOR_CREDENTIAL_PRIVATE_ROOT','MEDICAL_DOCUMENT_PRIVATE_ROOT']:
                if not Path(getattr(settings,name)).is_dir():return response(False,503)
        return response(True)
    except (DatabaseError,OSError,ValueError,TypeError):return response(False,503)
