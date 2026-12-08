"""Windows development supervisor; normal Django settings, no migrations/resets.

Existing healthy processes are observed, never stopped or adopted. Stop signals
the supervisor, which owns actual Popen handles rather than stale saved PIDs.
Private service credentials travel only in their respective environments.
"""
import argparse
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class RuntimeFailure(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(url, token=None, expected=200):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + token} if token else {})
    try:
        with opener.open(request, timeout=4) as response:
            raw = response.read(32769)
            return response.status == expected and len(raw) <= 32768, json.loads(raw)
    except urllib.error.HTTPError as error:
        error.close()
        return error.code == expected, {}
    except (OSError, ValueError):
        return False, {}


def private_port(value):
    try:
        url = urlsplit(value)
        if (url.scheme != 'http' or url.hostname != '127.0.0.1' or not url.port or
                url.username or url.password or url.path not in ('', '/') or url.query or url.fragment):
            raise ValueError()
        return url.port
    except ValueError:
        raise RuntimeFailure('Private service URLs must use http://127.0.0.1:<port>.') from None


def inventory():
    # Do not print/save command lines; unrelated processes may contain secrets.
    command = "@{processes=@(Get-CimInstance Win32_Process | Where-Object {$_.Name -match '^python'} | ForEach-Object {@{pid=$_.ProcessId; parent=$_.ParentProcessId; born=$_.CreationDate.ToUniversalTime().ToString('o'); command=$_.CommandLine}}); listeners=@(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | ForEach-Object {@{port=$_.LocalPort; address=$_.LocalAddress; pid=$_.OwningProcess}})} | ConvertTo-Json -Depth 4 -Compress"
    result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', command],
                            capture_output=True, text=True, timeout=20, creationflags=FLAGS)
    if result.returncode:
        raise RuntimeFailure('Windows process/port inventory failed.')
    return json.loads(result.stdout)


def same_process(entry, processes):
    return any(p['pid'] == entry.get('pid') and p['born'] == entry.get('born') for p in processes)


def process_entry(pid, processes):
    return next(({k: p[k] for k in ('pid', 'born')} for p in processes if p['pid'] == pid), {})


def matches(name, process, processes, args):
    command = (process.get('command') or '').lower().replace('\\', '/')
    marker = {'django': 'manage.py', 'worker': 'process_medical_documents', 'ocr': 'uvicorn', 'voice': 'voice_service'}[name]
    if marker not in command or (name == 'django' and 'runserver' not in command):
        return False
    if name == 'worker' and '--once' in command:
        return False  # Isolated integration tests also run one-shot workers.
    # Windows venv redirectors can launch a base interpreter without a repo path.
    ancestors, current = command, process
    for _ in range(4):
        current = next((p for p in processes if p['pid'] == current.get('parent')), None)
        if current is None: break
        ancestors += ' ' + (current.get('command') or '').lower().replace('\\', '/')
    root = args.root / 'backend' if name in ('django', 'worker') else getattr(args, name + '_root')
    return str(root).lower().replace('\\', '/') in ancestors


def observed(name, port, snapshot, args):
    processes = snapshot['processes']
    if port is not None:
        listeners = [l for l in snapshot['listeners'] if l['port'] == port]
        if not listeners: return None
        owners = [p for p in processes if any(l['pid'] == p['pid'] for l in listeners)]
        if not owners or any(not matches(name, p, processes, args) for p in owners):
            raise RuntimeFailure(f'{name}: port {port} belongs to another process; nothing was stopped.')
        if name in ('ocr', 'voice') and any(l['address'] not in ('127.0.0.1', '::1') for l in listeners):
            raise RuntimeFailure(f'{name}: private inference must listen only on loopback.')
        if name == 'django' and args.connection_mode == 'wifi' and not any(l['address'] in ('0.0.0.0', args.lan_address) for l in listeners):
            raise RuntimeFailure('Existing Django is loopback-only. Restart it explicitly for Wi-Fi.')
        return process_entry(owners[0]['pid'], processes)
    candidates = [p for p in processes if matches(name, p, processes, args)]
    leaves = [p for p in candidates if not any(c['parent'] == p['pid'] for c in candidates)]
    if len(leaves) > 1:
        raise RuntimeFailure('Multiple document workers found; inspect them before starting another.')
    return process_entry(leaves[0]['pid'], processes) if leaves else None


def load_configuration(args):
    if os.environ.get('DJANGO_SETTINGS_MODULE', 'vedaahar_backend.settings') != 'vedaahar_backend.settings' or os.environ.get('VEDAMRIT_SKIP_ENV_FILE') == '1':
        raise RuntimeFailure('Use normal local Django settings, outside isolated test environments.')
    sys.path.insert(0, str(args.root / 'backend'))
    os.environ['DJANGO_SETTINGS_MODULE'] = 'vedaahar_backend.settings'
    import django
    django.setup()
    from django.conf import settings
    if not settings.DEBUG:
        raise RuntimeFailure('This launcher requires DJANGO_DEBUG=True; it is not a production server.')
    if settings.VEDOCR_ENABLED and not settings.MEDICAL_DOCUMENTS_ENABLED:
        raise RuntimeFailure('VEDOCR_ENABLED requires MEDICAL_DOCUMENTS_ENABLED.')
    probe = subprocess.run([sys.executable, '-B', str(args.root / 'scripts/local_vedamrit_backend_probe.py')],
        capture_output=True, text=True, timeout=25, creationflags=FLAGS)
    try: checks = json.loads(probe.stdout)
    except ValueError: raise RuntimeFailure('Django configuration probe failed; run manage.py check.') from None
    required = ['configuration', 'postgresql', 'document_storage', 'ocr_configuration', 'voice_configuration']
    if settings.MEDICAL_DOCUMENTS_ENABLED: required.append('document_migrations')
    failed = [k for k in required if not checks.get(k)]
    if failed:
        raise RuntimeFailure('Preflight failed: ' + ', '.join(failed) + '. Check backend/.env and PostgreSQL; no migrations were run.')
    ports = {'django': 8000}
    if settings.VEDOCR_ENABLED: ports.update(ocr=private_port(settings.VEDOCR_SERVICE_URL), worker=None)
    if settings.VOICE_GATEWAY_ENABLED: ports['voice'] = private_port(settings.VOICE_SERVICE_URL)
    numbers = [p for p in ports.values() if p is not None]
    if len(numbers) != len(set(numbers)):
        raise RuntimeFailure('Django, OCR and voice require distinct ports.')
    return settings, ports, checks


def service_ready(name, settings):
    if name == 'django':
        return request_json('http://127.0.0.1:8000/api/medical-documents/', expected=401)[0]
    if name == 'ocr':
        ok, body = request_json(settings.VEDOCR_SERVICE_URL.rstrip('/') + '/ready', settings.VEDOCR_SERVICE_TOKEN)
        return ok and body.get('status') == 'ready'
    if name == 'voice':
        ok, body = request_json(settings.VOICE_SERVICE_URL.rstrip('/') + '/api/v1/capabilities', settings.VOICE_SERVICE_TOKEN)
        states = {p.get('profile'): p.get('state') for p in body.get('profiles', [])}
        return ok and body.get('api_version') == '1' and body.get('ready') is True and all(states.get(p) == 'ready' for p in ('mms_hi', 'system_speech_en'))
    return True  # Liveness only. Synthetic upload checks establish worker progress.


def service_command(name, args, settings, port):
    from dotenv import dotenv_values
    cfg = {**dotenv_values(args.root / 'backend/.env'), **os.environ}
    allowed = {'SYSTEMROOT','WINDIR','PATH','PATHEXT','COMSPEC','TEMP','TMP','USERPROFILE','HOME','LOCALAPPDATA','APPDATA','PROGRAMDATA','PROGRAMFILES','PROGRAMFILES(X86)','SYSTEMDRIVE','HF_HOME','HF_HUB_CACHE','HUGGINGFACE_HUB_CACHE','TORCH_HOME','XDG_CACHE_HOME'}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    env.update(PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
    if name in ('django', 'worker'):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
        bind = '0.0.0.0' if args.connection_mode == 'wifi' else '127.0.0.1'
        if args.connection_mode == 'wifi':
            env['DJANGO_ALLOWED_HOSTS'] = ','.join(dict.fromkeys([*settings.ALLOWED_HOSTS, args.lan_address]))
        command = [sys.executable, '-B', 'manage.py'] + (['runserver', '--noreload', f'{bind}:8000'] if name == 'django' else ['process_medical_documents'])
        return command, args.root / 'backend', env
    repo = getattr(args, name + '_root')
    python = repo / '.venv/Scripts/python.exe'
    if not python.is_file():
        raise RuntimeFailure(f'{name}: existing .venv/Scripts/python.exe is missing; install the documented dependencies first.')
    if name == 'ocr':
        env.update(VEDOCR_SERVICE_TOKEN=settings.VEDOCR_SERVICE_TOKEN, PADDLE_ENABLED='false', VEDOCR_ENABLE_DOCS='false')
        tesseract = cfg.get('TESSERACT_CMD') or shutil.which('tesseract')
        candidate = Path(os.environ.get('PROGRAMFILES', 'C:/Program Files')) / 'Tesseract-OCR/tesseract.exe'
        if not tesseract and candidate.is_file(): tesseract = str(candidate)
        if not tesseract: raise RuntimeFailure('OCR requires installed Tesseract and English data; set TESSERACT_CMD.')
        env['TESSERACT_CMD'] = tesseract
        target = ['main:app']
    else:
        profiles = cfg.get('VOICE_PROFILES', '') or ''
        if not {'mms_hi', 'system_speech_en'} <= set(profiles.split(',')):
            raise RuntimeFailure('Set VOICE_PROFILES with mms_hi and system_speech_en in backend/.env; include the configured ASR profiles too.')
        worker = Path(cfg.get('VOICE_WORKER_PYTHON') or repo / '.venv-1/Scripts/python.exe')
        if not worker.is_file(): raise RuntimeFailure('VOICE_WORKER_PYTHON must point to the existing compatible model environment.')
        env.update(VOICE_SERVICE_TOKEN=settings.VOICE_SERVICE_TOKEN, VOICE_PROFILES=profiles, VOICE_WORKER_PYTHON=str(worker),
            VOICE_REQUEST_TIMEOUT=cfg.get('VOICE_REQUEST_TIMEOUT') or '20', VOICE_STARTUP_TIMEOUT=cfg.get('VOICE_STARTUP_TIMEOUT') or '120',
            HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
        target = ['voice_service.app:create_app', '--factory']
    return [str(python), '-B', '-m', 'uvicorn', *target, '--host', '127.0.0.1', '--port', str(port), '--no-access-log', '--no-proxy-headers'], repo, env


def adb_status(args, repair=False):
    executable = args.adb or shutil.which('adb') or str(Path.home() / 'AppData/Local/Android/Sdk/platform-tools/adb.exe')
    if args.connection_mode != 'usb': return 'not_required'
    if not Path(executable).is_file(): return 'adb_missing'
    try:
        def run(*parts):
            return subprocess.run([executable, '-s', args.serial, *parts], capture_output=True, text=True, timeout=8, creationflags=FLAGS)
        device = run('get-state')
        if device.returncode or device.stdout.strip() != 'device': return 'device_unavailable'
        result = run('reverse', '--list')
        if result.returncode: return 'probe_failed'
        for line in result.stdout.splitlines():
            fields = line.split()
            if len(fields) >= 2 and fields[-2] == 'tcp:8000':
                return 'ready' if fields[-1] == 'tcp:8000' else 'conflict'
        if repair:
            result = run('reverse', '--no-rebind', 'tcp:8000', 'tcp:8000')
            return adb_status(args) if result.returncode == 0 else 'restore_failed'
        return 'missing'
    except (OSError, subprocess.TimeoutExpired): return 'probe_failed'


def read_state(folder):
    try: return json.loads((folder / 'status.json').read_text(encoding='utf8'))
    except (OSError, ValueError): return {}


def write_state(folder, state):
    state['updated_utc'] = datetime.now(timezone.utc).isoformat()
    temp = folder / 'status.tmp'
    temp.write_text(json.dumps(state, indent=2), encoding='utf8'); temp.replace(folder / 'status.json')


def terminate_owned(child):
    if child.poll() is None:
        subprocess.run(['taskkill', '/PID', str(child.pid), '/T', '/F'], capture_output=True, timeout=15, creationflags=FLAGS)
    child.wait(timeout=15)


def supervise(args, folder):
    from filelock import FileLock, Timeout
    lock = FileLock(str(folder / 'supervisor.lock'))
    try: lock.acquire(timeout=0)
    except Timeout: return 1
    children, logs, attempts = {}, [], {}
    state = {'schema': 2, 'phase': 'starting', 'services': {}, 'connection_mode': args.connection_mode}
    try:
        state['supervisor'] = process_entry(os.getpid(), inventory()['processes'])
        write_state(folder, state)
        settings, ports, checks = load_configuration(args)
        state.update(database='ready', configuration_fingerprint=checks['fingerprint'])
        commands = {name: service_command(name, args, settings, port) for name, port in ports.items()}
        while not (folder / 'stop.flag').exists():
            snapshot = inventory(); ready = True
            for name, port in ports.items():
                child = children.get(name)
                if child and child.poll() is not None:
                    state['services'][name] = {'state': 'exited', 'exit_code': child.returncode, 'port': port}
                    write_state(folder, state); children.pop(name); child = None
                entry = observed(name, port, snapshot, args)
                if child is None and entry is None:
                    if name == 'worker' and 'ocr' in ports and state['services'].get('ocr', {}).get('state') != 'ready':
                        state['services'][name] = {'state': 'waiting_for_ocr', 'port': None, 'managed': False}
                        ready = False
                        continue
                    recent = [t for t in attempts.get(name, []) if time.monotonic() - t < 60]
                    if len(recent) >= 3:
                        raise RuntimeFailure(f'{name} exited repeatedly; inspect build/local-runtime/{name}.log before retrying.')
                    recent.append(time.monotonic()); attempts[name] = recent
                    command, cwd, env = commands[name]
                    log = (folder / f'{name}.log').open('ab'); logs.append(log)
                    child = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=FLAGS)
                    children[name] = child
                    state['services'][name] = {'state': 'starting', 'pid': child.pid, 'port': port, 'managed': True, 'started': time.monotonic()}
                    write_state(folder, state); ready = False; continue
                healthy = entry is not None and service_ready(name, settings)
                previous = state['services'].get(name, {})
                now = time.monotonic()
                started = previous.get('started', now)
                # A service can become unavailable after hours of uptime. Its
                # recovery deadline starts at that outage, not its original start.
                unready_since = (previous.get('unready_since') or started) if previous.get('state') in ('starting', 'not_ready') else now
                if not healthy and now - unready_since > (300 if name == 'voice' else 40):
                    raise RuntimeFailure(f'{name} is running but not ready; inspect its log and configuration.')
                state['services'][name] = {'state': 'ready' if healthy else 'not_ready', 'port': port, 'managed': name in children,
                    **(entry or {'pid': child.pid}), 'started': started, 'unready_since': None if healthy else unready_since,
                    'restarts': max(0, len(attempts.get(name, [])) - 1)}
                ready &= healthy
            state['phase'] = 'ready' if ready else 'starting'
            state['adb'] = adb_status(args, repair=ready)
            write_state(folder, state)
            for _ in range(20):
                if (folder / 'stop.flag').exists(): break
                time.sleep(.25)
    except Exception as error:
        state['phase'] = 'failed'
        state['error'] = str(error) if isinstance(error, RuntimeFailure) else 'Runtime probe failed (' + type(error).__name__ + '); inspect local configuration.'
        write_state(folder, state); return 1
    finally:
        try:
            for name, child in reversed(list(children.items())):
                try: terminate_owned(child)
                except (OSError, subprocess.TimeoutExpired): pass
                state['services'][name]['state'] = 'stopped' if child.poll() is not None else 'stop_failed'
            for log in logs:
                try: log.close()
                except OSError: pass
            if state['phase'] != 'failed': state['phase'] = 'stopped'
            state['owned_children_stopped'] = all(c.poll() is not None for c in children.values())
            write_state(folder, state)
        finally:
            lock.release()
    return 0


def output(args, state):
    if args.json: print(json.dumps(state, indent=2)); return
    print('Runtime: ' + state.get('phase', 'not managed'))
    if state.get('error'): print(state['error'])
    for name, item in state.get('services', {}).items():
        print(f"{name}: {item['state']}; port={item.get('port')}; PID={item.get('pid')}; " + ('managed' if item.get('managed') else 'external (left running by Stop)'))
    print('USB route: ' + state.get('adb', 'not checked'))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('start', 'status', 'stop', 'supervise'))
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--ocr-root', type=Path, default=Path('C:/Users/Care/OneDrive/Desktop/vedocrfinal/vedocr'))
    parser.add_argument('--voice-root', type=Path)
    parser.add_argument('--serial', default='6dea27cd')
    parser.add_argument('--adb')
    parser.add_argument('--connection-mode', choices=('usb', 'wifi', 'emulator'), default='usb')
    parser.add_argument('--lan-address', default='')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    args.root = args.root.resolve(); args.ocr_root = args.ocr_root.resolve()
    args.voice_root = (args.voice_root or args.root.parent / 'vedamrit-voice-assistant').resolve()
    folder = args.root / 'build/local-runtime'; folder.mkdir(parents=True, exist_ok=True)
    try:
        if args.action == 'supervise': return supervise(args, folder)
        snapshot = inventory(); state = read_state(folder)
        active = same_process(state.get('supervisor', {}), snapshot['processes'])
        if args.action == 'stop':
            if active:
                (folder / 'stop.flag').touch()
                for _ in range(45):
                    state = read_state(folder)
                    if state.get('phase') in ('stopped', 'failed') and state.get('owned_children_stopped'): break
                    time.sleep(1)
                else: raise RuntimeFailure('Supervisor shutdown did not finish; no unrelated process was killed.')
            else: state = {'phase': 'not managed', 'services': {}}
            output(args, state); return 0
        if args.connection_mode == 'wifi':
            try: address = ipaddress.IPv4Address(args.lan_address)
            except ValueError: raise RuntimeFailure('Wi-Fi requires --lan-address with the current private laptop IPv4 address.') from None
            if not address.is_private or address.is_loopback or address.is_link_local or address.is_unspecified:
                raise RuntimeFailure('Wi-Fi address must be a private LAN IPv4 address.')
        settings, ports, checks = load_configuration(args)
        if args.action == 'status':
            state.pop('error', None)
            live = {}
            for name, port in ports.items():
                entry = observed(name, port, snapshot, args)
                healthy = bool(entry and service_ready(name, settings))
                live[name] = {**(entry or {}), 'state': 'ready' if healthy else 'unavailable', 'port': port,
                    'managed': bool(active and state.get('services', {}).get(name, {}).get('managed'))}
            state.update(phase='ready' if all(s['state'] == 'ready' for s in live.values()) else 'degraded', services=live, database='ready', supervisor_active=active, adb=adb_status(args))
            output(args, state); return 0 if state['phase'] == 'ready' else 1
        if active:
            if state.get('connection_mode') != args.connection_mode:
                raise RuntimeFailure('A supervisor is already running in another connection mode. Stop it before changing modes.')
            if state.get('configuration_fingerprint') != checks['fingerprint']:
                raise RuntimeFailure('Django configuration changed. Stop the supervisor and restart affected external services before starting again.')
            output(args, state); return 0 if state.get('phase') == 'ready' else 1
        for name, port in ports.items():
            entry = observed(name, port, snapshot, args)
            service_command(name, args, settings, port)
            if entry and not service_ready(name, settings):
                raise RuntimeFailure(f'Existing {name} is not ready; no duplicate was started.')
        from filelock import FileLock
        with FileLock(str(folder / 'start.lock'), timeout=0):
            # A second caller can finish preflight after the first starts.
            # Recheck identity under the start lock before touching its state.
            latest = read_state(folder)
            if same_process(latest.get('supervisor', {}), inventory()['processes']):
                output(args, latest)
                return 0 if latest.get('phase') == 'ready' else 1
            (folder / 'stop.flag').unlink(missing_ok=True)
            (folder / 'status.json').unlink(missing_ok=True)
            tail = list(argv if argv is not None else sys.argv[1:])[1:]
            command = [sys.executable, '-B', str(Path(__file__).resolve()), 'supervise', *tail]
            with (folder / 'supervisor.log').open('ab') as log:
                child = subprocess.Popen(command, cwd=args.root, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                    creationflags=FLAGS | getattr(subprocess, 'DETACHED_PROCESS', 0))
            for _ in range(360):
                state = read_state(folder)
                if state.get('phase') == 'ready': output(args, state); return 0
                if child.poll() is not None or state.get('phase') == 'failed': output(args, state); return 1
                time.sleep(1)
            raise RuntimeFailure('Startup is still pending; check Status-VedAmrit.ps1 and build/local-runtime logs.')
    except Exception as error:
        message = str(error) if isinstance(error, RuntimeFailure) else 'Runtime check failed (' + type(error).__name__ + '); check local configuration.'
        output(args, {'phase': 'failed', 'error': message}); return 1


if __name__ == '__main__':
    sys.exit(main())
