"""Fresh loopback PostgreSQL/Django/worker/OCR for synthetic Android tests only.

Never loads the backend .env, uses an existing database, exposes a public listener,
or writes a service secret to a file/argument. Stop through the owned stop.flag.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request


def main():
    parser = argparse.ArgumentParser()
    namespace = parser.add_mutually_exclusive_group(required=True)
    namespace.add_argument('--artifact-root')
    namespace.add_argument('--new-demo', action='store_true', help='Create a new disposable hackathon namespace, synthetic login and sample PNG.')
    parser.add_argument('--demo', action='store_true', help='Keep approved disposable demo services available for four hours.')
    parser.add_argument('--api-port', type=int, help='Fixed private Django port for the demo APK.')
    args = parser.parse_args()
    workspace = Path(__file__).resolve().parents[1]
    if args.new_demo:
        args.demo = True
        args.api_port = args.api_port or 8766
        artifact = workspace / 'build' / ('vedocr-hackathon-runtime-' + secrets.token_hex(8))
        artifact.mkdir(parents=True, exist_ok=False)
        (artifact / 'demo-resource-owner.json').write_text(json.dumps({'purpose': 'Disposable synthetic hackathon demo', 'loopback_only': True}), encoding='utf8')
    else:
        artifact = Path(args.artifact_root).resolve()
    if artifact.parent != workspace / 'build' or not artifact.name.startswith(('medical-documents-phase5-', 'vedocr-hackathon-')) or not (args.new_demo or (artifact / 'vedamrit-before.json').is_file()):
        raise RuntimeError('An existing task-owned Phase 5 evidence namespace is required.')
    if (artifact / 'stop.flag').exists():
        raise RuntimeError('This task sandbox is stopped. Use a fresh approved task namespace.')
    if args.api_port is not None and (not 1024 <= args.api_port <= 65535 or args.api_port in {5432,8000,8001}):
        raise RuntimeError('Use an unoccupied, nonstandard private demo port.')
    folder = workspace / 'build' / ('medical-documents-pg-' + secrets.token_hex(8))
    folder.mkdir(exist_ok=False)
    pg = Path(r'C:\Program Files\PostgreSQL\18\bin')
    ocr = Path(r'C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr')
    backend = workspace / 'backend'
    role, password, token = 'meddoc_test_' + secrets.token_hex(4), secrets.token_urlsafe(36), secrets.token_urlsafe(40)
    database = 'test_medical_documents_' + secrets.token_hex(8)
    ports = set()
    def port():
        while True:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0)); number = sock.getsockname()[1]
            if number not in ports | {5432, 8000, 8001}:
                ports.add(number); return number
    if args.api_port is not None:
        with socket.socket() as check: check.bind(('127.0.0.1', args.api_port))
        ports.add(args.api_port)
    pg_port, api_port, ocr_port = port(), args.api_port or port(), port()
    (folder / 'isolated.json').write_text(json.dumps({'port': pg_port, 'role': role, 'database': database}), encoding='utf8')
    pwfile = folder / 'init-password.txt'; pwfile.write_text(password + '\n', encoding='utf8')
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    children, logs = [], []
    started = False
    created_database = False
    result = {'cluster': str(folder), 'database': database, 'postgres_port': pg_port,
              'api_base_url': f'http://127.0.0.1:{api_port}/', 'ocr_port': ocr_port, 'loopback_only': True}
    def command(arguments, log, env=None, cwd=None):
        with (folder / log).open('ab') as output:
            code = subprocess.run(arguments, stdout=output, stderr=subprocess.STDOUT,
                                  creationflags=flags, env=env, cwd=cwd).returncode
        if code: raise RuntimeError('Owned sandbox command failed: ' + log)
    def launch(arguments, name, cwd, env):
        output = (folder / name).open('wb'); logs.append(output)
        child = subprocess.Popen(arguments, cwd=cwd, env=env, stdout=output, stderr=output, creationflags=flags)
        children.append(child); return child
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def wait_ready(url, child, authenticated=False, acceptable=200):
        for _ in range(300):
            try:
                request = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + token} if authenticated else {})
                with opener.open(request, timeout=2) as response:
                    if response.status == acceptable: return
            except urllib.error.HTTPError as error:
                if error.code == acceptable: return
            except OSError: pass
            if child.poll() is not None: break
            time.sleep(0.1)
        raise RuntimeError('Owned sandbox service did not become ready.')
    try:
        command([str(pg / 'initdb.exe'), '-D', str(folder / 'data'), '-U', role, '--pwfile=' + str(pwfile),
                 '--auth-host=scram-sha-256', '--auth-local=scram-sha-256', '--encoding=UTF8', '--no-locale'], 'bootstrap.log')
        pwfile.unlink(missing_ok=True)
        try:
            command([str(pg / 'pg_ctl.exe'), '-D', str(folder / 'data'), '-l', str(folder / 'postgres.log'), '-w', 'start',
                     '-o', f'-h 127.0.0.1 -p {pg_port} -c logging_collector=off -c log_statement=none'], 'bootstrap.log')
        finally: started = (folder / 'data/postmaster.pid').exists()
        import psycopg2
        from psycopg2 import sql
        connection = psycopg2.connect(host='127.0.0.1', port=pg_port, dbname='postgres', user=role, password=password)
        connection.autocommit = True
        with connection.cursor() as cursor:
            cursor.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(database)))
        connection.close(); created_database = True
        env = {k: v for k, v in os.environ.items() if not k.startswith(('POSTGRES_', 'DJANGO_', 'SQLITE_', 'VEDOCR_', 'VOICE_'))}
        env.update(VEDAMRIT_SKIP_ENV_FILE='1', DJANGO_DATABASE_ENGINE='postgresql', POSTGRES_DB='postgres',
            POSTGRES_HOST='127.0.0.1', POSTGRES_PORT=str(pg_port), POSTGRES_USER=role, POSTGRES_PASSWORD=password,
            DJANGO_SECRET_KEY=secrets.token_urlsafe(48), DJANGO_DEBUG='False',
            DJANGO_SETTINGS_MODULE='vedaahar_backend.medical_document_test_settings', MEDDOC_ISOLATED_ROOT=str(folder),
            MEDDOC_WORKER_TEST_DATABASE='1', MEDDOC_WORKER_PRIVATE_ROOT=str(folder / 'private-documents'),
            VEDOCR_ENABLED='true', VEDOCR_SERVICE_URL=f'http://127.0.0.1:{ocr_port}', VEDOCR_SERVICE_TOKEN=token,
            PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
        command([sys.executable, '-B', 'manage.py', 'migrate', '--noinput'], 'migrations.log', env, backend)
        allowed = {'SYSTEMROOT', 'WINDIR', 'PATH', 'TEMP', 'TMP', 'LOCALAPPDATA', 'APPDATA', 'USERPROFILE', 'PROGRAMFILES', 'PROGRAMFILES(X86)', 'PROGRAMDATA', 'COMSPEC'}
        ocr_env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
        ocr_env.update(VEDOCR_SERVICE_TOKEN=token, TESSERACT_CMD=r'C:\Program Files\Tesseract-OCR\tesseract.exe',
            PADDLE_ENABLED='false', VEDOCR_ENABLE_DOCS='false', MAX_UPLOAD_MB='10', MAX_PDF_PAGES='20',
            PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
        ocr_child = launch([str(ocr / '.venv/Scripts/python.exe'), '-B', '-m', 'uvicorn', 'main:app',
            '--host', '127.0.0.1', '--port', str(ocr_port), '--no-access-log', '--no-proxy-headers', '--log-level', 'critical'],
            'ocr.log', ocr, ocr_env)
        wait_ready(f'http://127.0.0.1:{ocr_port}/ready', ocr_child, True)
        api_child = launch([sys.executable, '-B', 'manage.py', 'runserver', f'127.0.0.1:{api_port}', '--noreload'], 'django.log', backend, env)
        wait_ready(f'http://127.0.0.1:{api_port}/api/medical-documents/', api_child, acceptable=401)
        launch([sys.executable, '-B', 'manage.py', 'process_medical_documents', '--poll-interval', '0.2'], 'worker.log', backend, env)
        if args.new_demo:
            # Real public registration, confined to the fresh guarded database.
            # Only generated disposable patient credentials are retained locally.
            email = 'demo-' + secrets.token_hex(8) + '@example.invalid'
            patient_password = 'Synthetic-demo-' + secrets.token_urlsafe(20)
            request = urllib.request.Request(result['api_base_url'] + 'api/auth/register/',
                data=json.dumps({'identifier': email, 'password': patient_password}).encode(),
                headers={'Content-Type': 'application/json'}, method='POST')
            with opener.open(request, timeout=15) as response:
                if response.status != 201: raise RuntimeError('Synthetic demo account creation failed.')
            (artifact / 'demo-login.txt').write_text('DISPOSABLE SYNTHETIC PATIENT ONLY\nEmail: ' + email +
                '\nPassword: ' + patient_password + '\nComplete the normal consent/profile screens on first login.\n', encoding='utf8')
            from PIL import Image, ImageDraw, ImageFont
            image = Image.new('RGB', (1800, 1000), 'white')
            draw = ImageDraw.Draw(image)
            font = ImageFont.truetype(r'C:\Windows\Fonts\arial.ttf', 40)
            for index, line in enumerate(['SYNTHETIC DEMO - NOT A REAL PATIENT', 'Patient Name: Avery Example',
                    'Hospital Name: Synthetic Test Laboratory', 'Report Date: 12/06/2026',
                    'Test Name | Result | Reference Range',
                    'Hemoglobin | 13.5 | 12.0 - 16.0 g/dL', 'Glucose | 95 | 70 - 100 mg/dL']):
                draw.text((60, 60 + index * 110), line, font=font, fill='black')
            image.save(artifact / 'DemoSynthetic-Avery.png')
        (artifact / 'sandbox.json').write_text(json.dumps(result, indent=2), encoding='utf8')
        print(json.dumps({'ready': True, 'api_base_url': result['api_base_url'], 'cluster': str(folder),
                          'artifact_root': str(artifact), 'lifetime_hours': 4 if args.demo else 2/3}), flush=True)
        deadline = time.monotonic() + (14400 if args.demo else 2400)
        while not (artifact / 'stop.flag').exists() and time.monotonic() < deadline:
            if any(child.poll() is not None for child in children): raise RuntimeError('Owned test service exited.')
            time.sleep(0.2)
    finally:
        pwfile.unlink(missing_ok=True)
        for child in reversed(children):
            if child.poll() is None:
                if os.name == 'nt':
                    subprocess.run(['taskkill', '/PID', str(child.pid), '/T', '/F'], stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, creationflags=flags, timeout=15)
                else: child.terminate()
            child.wait(timeout=15)
        for log in logs: log.close()
        if created_database:
            try:
                connection = psycopg2.connect(host='127.0.0.1', port=pg_port, dbname='postgres', user=role, password=password)
                connection.autocommit = True
                with connection.cursor() as cursor: cursor.execute(sql.SQL('DROP DATABASE {}').format(sql.Identifier(database)))
                connection.close(); result['test_database_dropped'] = True
            except Exception: result['test_database_dropped'] = False
        if started:
            with (folder / 'bootstrap.log').open('ab') as log:
                result['cluster_stop_exit_code'] = subprocess.run([str(pg / 'pg_ctl.exe'), '-D', str(folder / 'data'),
                    '-w', 'stop', '-m', 'fast'], stdout=log, stderr=log, creationflags=flags).returncode
        result['children_stopped'] = all(child.poll() is not None for child in children)
        (artifact / 'sandbox-final.json').write_text(json.dumps(result, indent=2), encoding='utf8')
        print(json.dumps({'stopped': result['children_stopped'], 'cluster_stop_exit_code': result.get('cluster_stop_exit_code')}), flush=True)


if __name__ == '__main__':
    main()
