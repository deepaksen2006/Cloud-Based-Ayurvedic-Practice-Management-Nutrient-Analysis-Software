"""Read-only normal-settings probe, run only by the local Windows launcher."""
import hashlib
import json
import os
from pathlib import Path
import sys


def main():
    result = {"postgresql": False, "configuration": False}
    try:
        if os.environ.get('DJANGO_SETTINGS_MODULE', 'vedaahar_backend.settings') != 'vedaahar_backend.settings':
            raise ValueError('settings_module')
        if os.environ.get('VEDAMRIT_SKIP_ENV_FILE') == '1':
            raise ValueError('isolated_settings')
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
        os.environ['DJANGO_SETTINGS_MODULE'] = 'vedaahar_backend.settings'
        import django
        django.setup()
        from django.conf import settings
        db = settings.DATABASES['default']
        material = {k: getattr(settings, k) for k in (
            'DEBUG', 'SECRET_KEY', 'ALLOWED_HOSTS', 'MEDICAL_DOCUMENTS_ENABLED',
            'MEDICAL_DOCUMENT_PRIVATE_ROOT', 'VEDOCR_ENABLED', 'VEDOCR_SERVICE_URL',
            'VEDOCR_SERVICE_TOKEN', 'VOICE_GATEWAY_ENABLED', 'VOICE_SERVICE_URL',
            'VOICE_SERVICE_TOKEN', 'VOICE_CONTEXT_SIGNING_KEY')}
        material['database'] = db
        result.update(configuration=True, debug=settings.DEBUG,
            fingerprint=hashlib.sha256(json.dumps(material, sort_keys=True, default=str).encode()).hexdigest(),
            database_identity=hashlib.sha256('|'.join(str(db.get(k, '')) for k in ('ENGINE','HOST','PORT','NAME','USER')).encode()).hexdigest(),
            documents_enabled=settings.MEDICAL_DOCUMENTS_ENABLED, ocr_enabled=settings.VEDOCR_ENABLED,
            voice_enabled=settings.VOICE_GATEWAY_ENABLED)
        if '--identity-only' in sys.argv:
            print(json.dumps(result)); return
        from django.db import connection
        if connection.vendor != 'postgresql':
            raise ValueError('postgresql_required')
        connection.settings_dict.setdefault('OPTIONS', {})['connect_timeout'] = 3
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            result['postgresql'] = cursor.fetchone() == (1,)
            cursor.execute("SELECT name FROM django_migrations WHERE app = %s", ['medical_documents'])
            applied = {row[0] for row in cursor.fetchall()}
        result['document_migrations'] = all(name in applied for name in ('0001_initial', '0002_documentretrybinding_and_more'))
        result['document_storage'] = not settings.MEDICAL_DOCUMENTS_ENABLED
        if settings.MEDICAL_DOCUMENTS_ENABLED:
            from apps.medical_documents.storage import private_root
            private_root()  # Validate only. Never create/adopt/move a storage root.
            result['document_storage'] = True
        result['ocr_configuration'] = not settings.VEDOCR_ENABLED
        if settings.VEDOCR_ENABLED:
            from apps.medical_documents.ocr_client import configuration
            configuration()
            result['ocr_configuration'] = True
        result['voice_configuration'] = not settings.VOICE_GATEWAY_ENABLED
        if settings.VOICE_GATEWAY_ENABLED:
            from apps.voice_gateway.client import configuration
            configuration()
            result['voice_configuration'] = True
        connection.close()
    except Exception as error:
        # Never print exception messages, connection strings, paths or settings.
        result['error_type'] = type(error).__name__
    print(json.dumps(result))


if __name__ == '__main__':
    main()
