"""Private voice overlay for the owned synthetic document demo; no DB reset/migration.

Run with the existing VedOCR venv (psutil/python-dotenv already installed).
Runtime credentials are copied only in memory from the verified owned Django
process. No secret, patient audio, transcript or token is written to a file.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
import urllib.error
import urllib.request

import psutil
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
VOICE = ROOT.parent / 'vedamrit-voice-assistant'
ADB = r'C:\Users\Care\AppData\Local\Android\Sdk\platform-tools\adb.exe'
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
PROFILES = ('whisper_en', 'system_speech_en', 'indicconformer_hi', 'mms_hi')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime-json', type=Path, required=True)
    parser.add_argument('--artifact-root', type=Path, required=True)
    parser.add_argument('--backend-pid', type=int, required=True)
    parser.add_argument('--minutes', type=int, default=70)
    args = parser.parse_args()
    runtime, out = args.runtime_json.resolve(), args.artifact_root.resolve()
    if not runtime.is_relative_to(ROOT / 'build') or out.parent != ROOT / 'build' or not out.name.startswith('voice-demo-repair-') or not out.is_dir() or not 1 <= args.minutes <= 180:
        raise RuntimeError('An owned, bounded synthetic demo is required.')
    if (out / 'stop.flag').exists(): raise RuntimeError('This overlay was already stopped.')
    info = json.loads(runtime.read_text())
    if info.get('loopback_only') is not True or info['api_base_url'] != 'http://127.0.0.1:8766/':
        raise RuntimeError('Unexpected demo API origin.')
    cluster = Path(info['cluster']).resolve()
    if cluster.parent != ROOT / 'build' or not cluster.name.startswith('medical-documents-pg-'):
        raise RuntimeError('Unexpected demo cluster.')
    marker = json.loads((cluster / 'isolated.json').read_text())
    if marker['database'] != info['database'] or marker['port'] != info['postgres_port'] or not marker['database'].startswith('test_medical_documents_'):
        raise RuntimeError('Demo ownership marker mismatch.')
    source = psutil.Process(args.backend_pid)
    if 'manage.py' not in source.cmdline() or '127.0.0.1:8766' not in source.cmdline():
        raise RuntimeError('Unexpected source process.')
    listeners = [c for c in psutil.net_connections('tcp') if c.status == 'LISTEN' and c.laddr.ip == '127.0.0.1' and c.laddr.port == 8766]
    if len(listeners) != 1 or listeners[0].pid != source.pid: raise RuntimeError('Source listener changed.')
    env = source.environ()  # Existing task-owned secrets remain in RAM.
    if env.get('VEDAMRIT_SKIP_ENV_FILE') != '1' or env.get('DJANGO_SETTINGS_MODULE') != 'vedaahar_backend.medical_document_test_settings' or env.get('MEDDOC_WORKER_TEST_DATABASE') != '1' or Path(env.get('MEDDOC_ISOLATED_ROOT', '')).resolve() != cluster or env.get('POSTGRES_HOST') != '127.0.0.1' or env.get('POSTGRES_PORT') != str(marker['port']) or env.get('POSTGRES_USER') != marker['role']:
        raise RuntimeError('Source is not the original disposable runtime.')
    for port in (8765, 8776):
        with socket.socket() as sock: sock.bind(('127.0.0.1', port))
    config = dotenv_values(ROOT / 'backend/.env')
    token = config.get('VOICE_SERVICE_TOKEN', '')
    if config.get('VOICE_GATEWAY_ENABLED', '').lower() != 'true' or config.get('VOICE_SERVICE_URL') != 'http://127.0.0.1:8765' or len(token) < 32 or not token.isascii() or any(c.isspace() for c in token):
        raise RuntimeError('Existing private voice configuration is not ready.')
    backend_python = ROOT / 'backend/.venv/Scripts/python.exe'
    parent_python, worker_python = VOICE / '.venv/Scripts/python.exe', VOICE / '.venv-1/Scripts/python.exe'
    if not all(p.is_file() for p in (backend_python, parent_python, worker_python)):
        raise RuntimeError('Existing interpreters are unavailable; nothing was installed.')
    report = {'started_utc': datetime.now(timezone.utc).isoformat(), 'original_api_port': 8766,
        'overlay_api_port': 8776, 'private_voice_port': 8765, 'same_database': True,
        'same_jwt_signing_key': True, 'no_migrations': True, 'app_reinstalled': False,
        'voice_profiles': list(PROFILES), 'audio_saved': False, 'route_activated': False}
    children, logs = [], []
    route_active = False
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def save(stage):
        report['stage'] = stage
        (out / 'status.json').write_text(json.dumps(report, indent=2))
        print(stage, flush=True)
    def launch(arguments, cwd, child_env, name):
        log = (out / name).open('wb'); logs.append(log)
        child = subprocess.Popen([str(x) for x in arguments], cwd=cwd, env=child_env,
            stdout=log, stderr=log, creationflags=FLAGS)
        children.append(child); return child
    def call(base, path, credential=None, data=None):
        headers = {'Authorization': 'Bearer ' + credential} if credential else {}
        if data is not None: headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(base + path, data=json.dumps(data).encode() if data is not None else None, headers=headers)
        return opener.open(request, timeout=8)
    def adb(tail):
        return subprocess.run([ADB, '-s', '6dea27cd'] + tail, capture_output=True, text=True, timeout=12, creationflags=FLAGS)
    def route_state():
        result = adb(['reverse', '--list'])
        if result.returncode: return 'device_unavailable'
        for line in result.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[-2] == 'tcp:8766': return parts[-1]
        return 'missing'
    try:
        save('starting-private-voice-models')
        allowed = {'SYSTEMROOT','WINDIR','PATH','PATHEXT','COMSPEC','TEMP','TMP','USERPROFILE','HOME','LOCALAPPDATA','APPDATA','PROGRAMDATA','PROGRAMFILES','PROGRAMFILES(X86)','SYSTEMDRIVE','HF_HOME','HF_HUB_CACHE','HUGGINGFACE_HUB_CACHE','TORCH_HOME','XDG_CACHE_HOME'}
        voice_env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
        voice_env.update(VOICE_SERVICE_TOKEN=token, VOICE_WORKER_PYTHON=str(worker_python),
            VOICE_PROFILES=','.join(PROFILES), VOICE_REQUEST_TIMEOUT='20', VOICE_STARTUP_TIMEOUT='120',
            HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1',
            PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
        voice_child = launch([parent_python, '-B', '-m', 'voice_service'], VOICE, voice_env, 'voice.log')
        deadline = time.monotonic() + 330
        while time.monotonic() < deadline:
            if voice_child.poll() is not None: raise RuntimeError('Private voice startup exited.')
            try:
                with call('http://127.0.0.1:8765', '/api/v1/capabilities', token) as r: cap = json.load(r)
                states = {p['profile']: p['state'] for p in cap['profiles']}
                report['profile_states'] = states
                if not cap.get('ready') or not all(states.get(p) == 'ready' for p in PROFILES):
                    save('voice-model-unavailable')
                    raise RuntimeError('A required offline voice model could not be loaded.')
                break
            except (urllib.error.URLError, TimeoutError, ConnectionError): pass
            time.sleep(.5)
        else: raise RuntimeError('Voice startup exceeded its time budget.')
        save('voice-ready-starting-api-overlay')
        (out / 'voice_overlay_settings.py').write_text(
            "from vedaahar_backend.medical_document_test_settings import *\n"
            "if os.environ.get('VEDAMRIT_OWNED_VOICE_OVERLAY') != '1': raise RuntimeError('Owned overlay required')\n"
            "VOICE_GATEWAY_ENABLED = True\n", encoding='utf8')
        env.update(DJANGO_SETTINGS_MODULE='voice_overlay_settings', PYTHONPATH=str(out) + os.pathsep + str(ROOT / 'backend'),
            VEDAMRIT_OWNED_VOICE_OVERLAY='1', VOICE_SERVICE_URL='http://127.0.0.1:8765',
            VOICE_SERVICE_TOKEN=token, VOICE_CONTEXT_SIGNING_KEY=secrets.token_urlsafe(48),
            VOICE_SERVICE_TIMEOUT='25', VOICE_HINDI_TRANSLATION_PREVIEW=config.get('VOICE_HINDI_TRANSLATION_PREVIEW','false'))
        api_child = launch([backend_python, '-B', 'manage.py', 'runserver', '127.0.0.1:8776', '--noreload'], ROOT / 'backend', env, 'django-overlay.log')
        lines = (ROOT / 'build/vedocr-hackathon-936bd9849561/demo-login.txt').read_text().splitlines()
        email = next(x.removeprefix('Patient A: ') for x in lines if x.startswith('Patient A: '))
        password = next(x.removeprefix('Password A: ') for x in lines if x.startswith('Password A: '))
        if not email.endswith('@example.invalid'): raise RuntimeError('Synthetic demo login required.')
        for _ in range(60):
            if api_child.poll() is not None: raise RuntimeError('API overlay exited.')
            try:
                with call('http://127.0.0.1:8766', '/api/auth/login/', data={'identifier': email, 'password': password}) as r: patient_token = json.load(r)['access']
                with call('http://127.0.0.1:8776', '/api/voice/capabilities/', patient_token) as r: api_cap = json.load(r)
                break
            except (urllib.error.URLError, TimeoutError, ConnectionError): time.sleep(.5)
        else: raise RuntimeError('Overlay readiness did not complete.')
        if not all(api_cap[k][language]['state'] == 'ready' for k in ('asr','tts') for language in ('en','hi')):
            raise RuntimeError('Gateway profiles are not ready.')
        for base in ('http://127.0.0.1:8766','http://127.0.0.1:8776'):
            with call(base, '/api/medical-documents/', patient_token) as r:
                ids = {x['id'] for x in json.load(r)['results']}
            if base.endswith('8766'): old_ids = ids
            elif ids != old_ids: raise RuntimeError('Overlay document ownership mismatch.')
        report['same_patient_history_verified'] = True
        save('overlay-verified-preparing-phone-route')
        # Stop only the old USB watcher; it must not race after a reconnect.
        (ROOT / 'build/vedocr-connection-repair-4df6fe334c64/stop-watcher.flag').touch(exist_ok=False)
        time.sleep(3)
        current = route_state()
        if current not in ('missing','tcp:8766','tcp:8776'):
            raise RuntimeError('Phone unavailable or its route was changed by another task.')
        if adb(['reverse','tcp:8766','tcp:8776']).returncode: raise RuntimeError('Phone route activation failed.')
        route_active = True
        report.update(route_activated=True, phone_route='tcp:8766 -> tcp:8776', overlay_pid=api_child.pid,
            voice_pid=voice_child.pid, lifetime_minutes=args.minutes)
        save('ready')
        end = time.monotonic() + args.minutes * 60
        previous = None
        while time.monotonic() < end and not (out / 'stop.flag').exists():
            if not source.is_running() or any(c.poll() is not None for c in children):
                raise RuntimeError('An owned runtime process exited.')
            current = route_state()
            if current == 'missing':
                if adb(['reverse','tcp:8766','tcp:8776']).returncode == 0: current = 'restored'
            if current != previous:
                report['phone_route_state'] = current
                (out / 'status.json').write_text(json.dumps(report, indent=2)); previous = current
            time.sleep(2)
    except Exception as error:
        report['failure_type'] = type(error).__name__
        save('failed')
        raise
    finally:
        if route_active:
            try:
                if route_state() == 'tcp:8776' and source.is_running(): adb(['reverse','tcp:8766','tcp:8766'])
            except (OSError, subprocess.TimeoutExpired): pass
        for child in reversed(children):
            if child.poll() is None:
                subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],capture_output=True,timeout=20,creationflags=FLAGS)
            child.wait(timeout=20)
        for log in logs: log.close()
        report['children_stopped'] = all(c.poll() is not None for c in children)
        (out / 'final.json').write_text(json.dumps(report,indent=2))


if __name__ == '__main__': main()
