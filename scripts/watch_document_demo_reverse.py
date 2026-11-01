"""Recover only the approved OnePlus document-demo USB route; no credentials/data access."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
ADB = r'C:\Users\Care\AppData\Local\Android\Sdk\platform-tools\adb.exe'
PS = r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'


def mapping_state(text, port):
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[-2] == f'tcp:{port}':
            return 'ready' if parts[-1] == f'tcp:{port}' else 'conflict'
    return 'missing'


def backend_stamp(port, pid, run=subprocess.run):
    if type(port) is not int or not 1024 <= port <= 65535 or port in {5432, 8000, 8001, 8765} or type(pid) is not int or pid <= 0:
        raise ValueError('Explicit document-demo port and PID required.')
    pattern = rf'manage\.py.*runserver.*127\.0\.0\.1:{port}(?:\s|$)'
    command = (f"$p=Get-CimInstance Win32_Process -Filter 'ProcessId={pid}'; "
        f"$l=Get-NetTCPConnection -State Listen -LocalPort {port} -ErrorAction SilentlyContinue | "
        f"Where-Object {{ $_.LocalAddress -eq '127.0.0.1' -and $_.OwningProcess -eq {pid} }}; "
        f"if ($l -and $p.CommandLine -match '{pattern}') {{ $p.CreationDate.ToUniversalTime().Ticks }}")
    result = run([PS, '-NoProfile', '-NonInteractive', '-Command', command], capture_output=True, text=True, timeout=12)
    value = result.stdout.strip()
    return value if result.returncode == 0 and value.isdigit() else None


def repair_once(serial, port, pid, stamp, run=subprocess.run):
    if not re.fullmatch(r'[A-Za-z0-9_-]+', serial) or not stamp or not stamp.isdigit():
        raise ValueError('Verified device/backend identity required.')
    base = [ADB, '-s', serial]
    def invoke(tail):
        return run(base + tail, capture_output=True, text=True, timeout=12)
    try:
        device = invoke(['get-state'])
        if device.returncode or device.stdout.strip() != 'device': return 'device_unavailable'
        current = invoke(['reverse', '--list'])
        if current.returncode: return 'probe_failed'
        state = mapping_state(current.stdout, port)
        if state != 'missing': return state
        if backend_stamp(port, pid, run) != stamp: return 'backend_changed_or_unavailable'
        result = invoke(['reverse', f'tcp:{port}', f'tcp:{port}'])
        if result.returncode: return 'restore_failed'
        current = invoke(['reverse', '--list'])
        return 'restored' if current.returncode == 0 and mapping_state(current.stdout, port) == 'ready' else 'restore_failed'
    except (OSError, subprocess.TimeoutExpired): return 'probe_failed'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime-json', type=Path, required=True)
    parser.add_argument('--control-root', type=Path, required=True)
    parser.add_argument('--backend-pid', type=int, required=True)
    parser.add_argument('--serial', default='6dea27cd')
    parser.add_argument('--minutes', type=int, default=90)
    args = parser.parse_args()
    runtime, control = args.runtime_json.resolve(), args.control_root.resolve()
    if not runtime.is_relative_to(ROOT / 'build') or control.parent != ROOT / 'build' or not control.name.startswith('vedocr-connection-repair-') or not control.is_dir() or not 1 <= args.minutes <= 180:
        raise ValueError('Owned demo resources and a bounded lifetime are required.')
    data = json.loads(runtime.read_text(encoding='utf8'))
    cluster = Path(data['cluster']).resolve()
    if cluster.parent != ROOT / 'build' or not cluster.name.startswith('medical-documents-pg-') or data.get('loopback_only') is not True:
        raise ValueError('Unverified demo cluster.')
    marker = json.loads((cluster / 'isolated.json').read_text(encoding='utf8'))
    if marker['database'] != data['database'] or marker['port'] != data['postgres_port'] or not (cluster / 'data/postmaster.pid').exists():
        raise ValueError('The original demo cluster is not running.')
    url = urlsplit(data['api_base_url'])
    if url.scheme != 'http' or url.hostname != '127.0.0.1' or url.username or url.password or url.query or url.fragment or url.path != '/':
        raise ValueError('Only the original loopback Django API can be forwarded.')
    stamp = backend_stamp(url.port, args.backend_pid)
    if stamp is None: raise RuntimeError('The expected demo Django process is unavailable.')
    deadline, previous = time.monotonic() + args.minutes * 60, None
    while time.monotonic() < deadline and not (control / 'stop-watcher.flag').exists():
        event = repair_once(args.serial, url.port, args.backend_pid, stamp)
        if event != previous:
            report = {'utc': datetime.now(timezone.utc).isoformat(), 'event': event, 'port': url.port, 'backend_pid': args.backend_pid}
            (control / 'watcher-status.json').write_text(json.dumps(report, indent=2), encoding='utf8')
            print(json.dumps(report), flush=True)
            previous = event
        time.sleep(2)


if __name__ == '__main__': main()
