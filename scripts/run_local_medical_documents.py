"""Supervise private local VedOCR + its Django worker; never migrate/reset data.

Uses the existing ignored backend/.env and existing interpreters. Django itself
is started normally on 8000. This launcher neither starts nor stops PostgreSQL
or the API. Only loopback OCR is permitted; credentials stay in environments.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from dotenv import dotenv_values
from filelock import FileLock, Timeout

ROOT = Path(__file__).resolve().parents[1]
OCR = Path(r'C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr')
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class NoReadinessRedirect(urllib.request.HTTPRedirectHandler):
    """Never forward the private bearer credential through a redirect."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def check_ocr_ready(base_url, token, *, timeout=5):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoReadinessRedirect())
    request = urllib.request.Request(base_url.rstrip('/') + '/ready',
        headers={'Authorization': 'Bearer ' + token})
    with opener.open(request, timeout=timeout) as response:
        return response.status == 200


def configure_settings_module(environ):
    module = 'vedaahar_backend.settings'
    if environ.get('DJANGO_SETTINGS_MODULE') not in (None, module):
        raise RuntimeError('The local document runtime requires the normal Django settings module.')
    environ.setdefault('DJANGO_SETTINGS_MODULE', module)


def cleanup_owned_runtime(children, logs, lock, report, out):
    """Attempt every owned resource even if a prior shutdown operation fails."""
    errors = []
    try:
        for child in reversed(children):
            try:
                if child.poll() is None:
                    subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],
                        capture_output=True,timeout=20,creationflags=FLAGS)
            except Exception as error:
                errors.append(type(error).__name__)
            try:
                child.wait(timeout=20)
            except Exception as error:
                errors.append(type(error).__name__)
                try:
                    child.kill()
                    child.wait(timeout=5)
                except Exception as error:
                    errors.append(type(error).__name__)
        stopped = []
        for child in children:
            try: stopped.append(child.poll() is not None)
            except Exception as error:
                errors.append(type(error).__name__)
                stopped.append(False)
        for log in logs:
            try: log.close()
            except Exception as error: errors.append(type(error).__name__)
        report['owned_children_stopped'] = all(stopped)
        if errors: report['cleanup_error_types'] = errors
        (out / 'services-final.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    finally:
        lock.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--artifact-root', type=Path, required=True)
    parser.add_argument('--expected-db-hash', required=True)
    args = parser.parse_args()
    out = args.artifact_root.resolve()
    if out.parent != ROOT / 'build' or not out.name.startswith('medical-documents-live-fix-') or not out.is_dir():
        raise RuntimeError('A task-owned local runtime directory is required.')
    if (out / 'stop-services.flag').exists(): raise RuntimeError('This runtime is stopped; use a fresh task directory.')
    lock = FileLock(str(ROOT / 'build/local-medical-documents.lock'))
    try: lock.acquire(timeout=0)
    except Timeout: raise RuntimeError('A local medical-document supervisor is already running.') from None
    children, logs = [], []
    report = {'started_utc': datetime.now(timezone.utc).isoformat(), 'stage': 'preflight',
        'migrations_executed': False, 'database_reset': False, 'private_ocr_only': True}
    def save(stage):
        report['stage'] = stage
        (out / 'services-status.json').write_text(json.dumps(report, indent=2), encoding='utf8')
        print(stage, flush=True)
    def launch(command, cwd, env, name):
        log = (out / name).open('ab'); logs.append(log)
        child = subprocess.Popen([str(x) for x in command], cwd=cwd, env=env,
            stdout=log, stderr=log, creationflags=FLAGS)
        children.append(child); return child
    try:
        cfg = dotenv_values(ROOT / 'backend/.env')
        if cfg.get('DJANGO_DEBUG') != 'True' or cfg.get('MEDICAL_DOCUMENTS_ENABLED','').lower() != 'true' or cfg.get('VEDOCR_ENABLED','').lower() != 'true':
            raise RuntimeError('Explicit local document and OCR configuration is required.')
        url = urlsplit(cfg.get('VEDOCR_SERVICE_URL',''))
        if url.scheme != 'http' or url.hostname != '127.0.0.1' or url.username or url.password or url.path not in ('','/') or url.query or url.fragment or not url.port or url.port in (5432,8000,8765):
            raise RuntimeError('Configure a dedicated private loopback OCR URL.')
        ocr_url = cfg['VEDOCR_SERVICE_URL'].rstrip('/')
        token = cfg.get('VEDOCR_SERVICE_TOKEN','')
        if not 32 <= len(token) <= 256 or not token.isascii() or any(c.isspace() for c in token):
            raise RuntimeError('Configure an independent private OCR service credential.')
        backend = ROOT / 'backend'
        sys.path.insert(0,str(backend))
        configure_settings_module(os.environ)
        # Existing inherited values cannot silently override the explicit local
        # document settings, but database/JWT/voice configuration is left intact.
        for key in ('MEDICAL_DOCUMENTS_ENABLED','MEDICAL_DOCUMENT_PRIVATE_ROOT','VEDOCR_ENABLED','VEDOCR_SERVICE_URL','VEDOCR_SERVICE_TOKEN'):
            os.environ[key] = cfg[key]
        import django
        django.setup()
        from django.conf import settings
        from django.db import connection
        from django.db.migrations.recorder import MigrationRecorder
        from apps.medical_documents.storage import initialize_root
        from apps.medical_documents.ocr_client import configuration
        db_hash = hashlib.sha256('|'.join(str(settings.DATABASES['default'].get(k,'')) for k in ('ENGINE','HOST','PORT','NAME','USER')).encode()).hexdigest()
        if db_hash != args.expected_db_hash or connection.vendor != 'postgresql':
            raise RuntimeError('Database identity changed; refusing to start the worker.')
        applied = MigrationRecorder(connection).applied_migrations()
        if not all(('medical_documents',name) in applied for name in ('0001_initial','0002_documentretrybinding_and_more')):
            raise RuntimeError('Existing document migrations must already be applied; this launcher never migrates.')
        configuration()
        private = initialize_root()
        connection.close()
        report.update(database_identity_hash=db_hash, private_root=str(private), ocr_url=ocr_url)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
        allowed = {'SYSTEMROOT','WINDIR','PATH','PATHEXT','COMSPEC','TEMP','TMP','LOCALAPPDATA','APPDATA','USERPROFILE','PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMDATA','SYSTEMDRIVE'}
        ocr_env = {k:v for k,v in os.environ.items() if k.upper() in allowed}
        ocr_env.update(VEDOCR_SERVICE_TOKEN=token, TESSERACT_CMD=r'C:\Program Files\Tesseract-OCR\tesseract.exe',
            PADDLE_ENABLED='false', VEDOCR_ENABLE_DOCS='false', MAX_UPLOAD_MB='10', MAX_PDF_PAGES='20',
            PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
        with socket.socket() as sock: occupied = sock.connect_ex(('127.0.0.1',url.port)) == 0
        if occupied:
            if not check_ocr_ready(ocr_url, token):
                raise RuntimeError('Occupied OCR port did not authenticate as ready.')
            report['ocr_reused'] = True
        else:
            save('starting-private-ocr')
            ocr = launch([OCR/'.venv/Scripts/python.exe','-B','-m','uvicorn','main:app','--host','127.0.0.1','--port',str(url.port),'--no-access-log','--no-proxy-headers','--log-level','critical'],OCR,ocr_env,'ocr.log')
            for _ in range(100):
                if ocr.poll() is not None: raise RuntimeError('Owned OCR startup exited.')
                try:
                    if check_ocr_ready(ocr_url, token, timeout=2): break
                except (urllib.error.URLError,TimeoutError): pass
                time.sleep(.2)
            else: raise RuntimeError('Private OCR did not become ready.')
            report['ocr_pid'] = ocr.pid
        worker = launch([backend/'.venv/Scripts/python.exe','-B','manage.py','process_medical_documents','--poll-interval','0.5'],backend,env,'worker.log')
        time.sleep(1)
        if worker.poll() is not None: raise RuntimeError('Owned document worker exited at startup.')
        report['worker_pid'] = worker.pid
        save('ready')
        while not (out / 'stop-services.flag').exists():
            if any(child.poll() is not None for child in children): raise RuntimeError('An owned OCR/worker process exited.')
            time.sleep(.5)
    except Exception as error:
        report['failure_type'] = type(error).__name__
        save('failed')
        raise
    finally:
        cleanup_owned_runtime(children, logs, lock, report, out)


if __name__ == '__main__': main()
