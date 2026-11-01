"""Fresh PostgreSQL cluster only; no fallback to live services or credentials.

Run from D:\\VedAmrit with backend/.venv/Scripts/python.exe -B -m
apps.medical_documents.tests.run_isolated (working directory backend).
All generated resources/logs stay in a newly created ignored build namespace.
"""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import argparse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase4', action='store_true', help='Include OCR client/worker, live synthetic and expanded regressions.')
    options = parser.parse_args()
    workspace = Path(__file__).resolve().parents[4]
    backend = workspace / 'backend'
    pg_bin = Path(os.environ.get('MEDDOC_TEST_PG_BIN', r'C:\Program Files\PostgreSQL\18\bin'))
    for binary in ('initdb.exe', 'pg_ctl.exe'):
        if not (pg_bin / binary).is_file():
            raise RuntimeError('Isolated PostgreSQL binaries unavailable; no live fallback.')
    folder = workspace / 'build' / ('medical-documents-pg-' + secrets.token_hex(8))
    folder.mkdir(parents=True, exist_ok=False)
    password = secrets.token_urlsafe(36)
    pwfile = folder / 'init-password.txt'
    pwfile.write_text(password + '\n', encoding='utf8')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    if port == 5432:
        pwfile.unlink()
        raise RuntimeError('Refusing port 5432.')
    marker = {'port': port, 'role': 'meddoc_test_' + secrets.token_hex(4),
              'database': 'test_medical_documents_' + secrets.token_hex(8)}
    (folder / 'isolated.json').write_text(json.dumps(marker), encoding='utf8')
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    result = {'started_at_utc': datetime.now(timezone.utc).isoformat(), 'cluster': str(folder),
              'loopback_only': True, 'port': port, 'database': marker['database'], 'commands': []}
    started = False

    def run(args, name, *, env=None, cwd=None):
        with (folder / name).open('ab') as output:
            return subprocess.run(args, stdout=output, stderr=subprocess.STDOUT, creationflags=flags,
                                  env=env, cwd=cwd).returncode

    try:
        code = run([str(pg_bin / 'initdb.exe'), '-D', str(folder / 'data'), '-U', marker['role'],
                    '--pwfile=' + str(pwfile), '--auth-host=scram-sha-256', '--auth-local=scram-sha-256',
                    '--encoding=UTF8', '--no-locale'], 'bootstrap.log')
        pwfile.unlink(missing_ok=True)
        if code:
            raise RuntimeError('Fresh initdb failed; inspect isolated bootstrap log.')
        code = run([str(pg_bin / 'pg_ctl.exe'), '-D', str(folder / 'data'), '-l', str(folder / 'server.log'),
                    '-w', 'start', '-o', f'-h 127.0.0.1 -p {port} -c logging_collector=off -c log_statement=none'],
                   'bootstrap.log')
        started = (folder / 'data' / 'postmaster.pid').exists()
        if code:
            raise RuntimeError('Fresh cluster failed to start; no live fallback.')
        env = {k: v for k, v in os.environ.items() if not k.startswith(
            ('POSTGRES_', 'DJANGO_', 'SQLITE_', 'VEDOCR_', 'VOICE_', 'MAPTILER_', 'HOSPITAL_DISCOVERY_'))}
        env.update(VEDAMRIT_SKIP_ENV_FILE='1', DJANGO_DATABASE_ENGINE='postgresql', POSTGRES_DB='postgres',
                   POSTGRES_HOST='127.0.0.1', POSTGRES_PORT=str(port), POSTGRES_USER=marker['role'],
                   POSTGRES_PASSWORD=password, DJANGO_SECRET_KEY=secrets.token_urlsafe(48), DJANGO_DEBUG='False',
                   DJANGO_SETTINGS_MODULE='vedaahar_backend.medical_document_test_settings',
                   MEDDOC_ISOLATED_ROOT=str(folder), PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
        import psycopg2
        with psycopg2.connect(host='127.0.0.1', port=port, dbname='postgres', user=marker['role'], password=password) as conn:
            with conn.cursor() as cursor:
                cursor.execute('SELECT EXISTS(SELECT 1 FROM pg_database WHERE datname=%s)', [marker['database']])
                if cursor.fetchone()[0]:
                    raise RuntimeError('Refusing to reuse an existing test database.')
        commands = [
            ['check'],
            ['makemigrations', 'medical_documents', '--noinput'],
            ['makemigrations', 'medical_documents', '--check', '--dry-run'],
            ['test', 'apps.medical_documents.tests.test_api', 'apps.authentication.tests', 'apps.agentic_reports.test_assessment_sync',
             'apps.agentic_reports.test_gender_compatibility', '--noinput', '--verbosity=2'],
        ]
        if options.phase4:
            commands[-1] = ['test', 'apps.medical_documents.tests.test_api',
                'apps.medical_documents.tests.test_ocr_client', 'apps.medical_documents.tests.test_processing',
                'apps.medical_documents.tests.test_live_ocr', 'apps.authentication.tests',
                'apps.agentic_reports.tests', 'apps.agentic_reports.test_assessment_sync',
                'apps.agentic_reports.test_gender_compatibility', 'apps.agentic_reports.test_draft_generation',
                '--noinput', '--verbosity=2']
        for index, arguments in enumerate(commands):
            log = f'{index + 1:02d}-{arguments[0]}.log'
            code = run([sys.executable, '-B', 'manage.py', *arguments], log, env=env, cwd=backend)
            result['commands'].append({'arguments': arguments, 'exit_code': code, 'log': log})
            print(f'{arguments[0]}: exit={code}; log={folder / log}', flush=True)
            if code:
                break
    finally:
        pwfile.unlink(missing_ok=True)
        if started:
            result['cluster_stop_exit_code'] = run([str(pg_bin / 'pg_ctl.exe'), '-D', str(folder / 'data'),
                                                    '-w', 'stop', '-m', 'fast'], 'bootstrap.log')
        result['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
        (folder / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf8')
        print(json.dumps(result, indent=2), flush=True)
    return max([entry['exit_code'] for entry in result['commands']] + [result.get('cluster_stop_exit_code', 0)])


if __name__ == '__main__':
    sys.exit(main())
