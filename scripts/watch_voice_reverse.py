"""Keep only this OnePlus development route after USB reconnects.

No credentials, patient reads, model imports, app actions or service restarts.
Restore only a missing tcp:8000 mapping, guarded by the known normal Django PID.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
ADB = Path(r"C:\Users\Care\AppData\Local\Android\Sdk\platform-tools\adb.exe")
POWERSHELL = r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"


def mapping_state(text):
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[-2] == "tcp:8000":
            return "ready" if fields[-1] == "tcp:8000" else "conflict"
    return "missing"


def repair_once(serial, backend_pid, runner=subprocess.run):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", serial) or not isinstance(backend_pid, int) or backend_pid <= 0:
        raise ValueError("Explicit device and normal Django PID required")
    def invoke(args):
        return runner(args, capture_output=True, text=True, timeout=12)
    base = [str(ADB), "-s", serial]
    try:
        state = invoke(base + ["get-state"])
        if state.returncode or state.stdout.strip() != "device":
            return "device_unavailable"
        reverse = invoke(base + ["reverse", "--list"])
        if reverse.returncode:
            return "probe_failed"
        current = mapping_state(reverse.stdout)
        if current != "missing":
            return current  # Do not replace an unrelated/conflicting mapping.
        # Numeric PID is not shell/user text. Never map to the old isolated
        # loopback database/server, a different process or a stopped backend.
        command = (
            f"$p=Get-CimInstance Win32_Process -Filter 'ProcessId={backend_pid}'; "
            f"$l=Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue | "
            f"Where-Object {{ $_.LocalAddress -eq '0.0.0.0' -and $_.OwningProcess -eq {backend_pid} }}; "
            "if ($l -and $p.CommandLine -match 'manage.py.*runserver.*0.0.0.0:8000') { $p.ProcessId }"
        )
        backend = invoke([POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", command])
        if backend.returncode or backend.stdout.strip() != str(backend_pid):
            return "backend_changed_or_unavailable"
        restored = invoke(base + ["reverse", "tcp:8000", "tcp:8000"])
        if restored.returncode:
            return "restore_failed"
        check = invoke(base + ["reverse", "--list"])
        return "restored" if check.returncode == 0 and mapping_state(check.stdout) == "ready" else "restore_failed"
    except (OSError, subprocess.TimeoutExpired):
        return "probe_failed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", default="6dea27cd")
    parser.add_argument("--backend-pid", type=int, required=True)
    parser.add_argument("--minutes", type=int, default=360)
    parser.add_argument("--stop-file", type=Path, required=True)
    parser.add_argument("--status-file", type=Path, help="Optional task-owned status JSON under build/.")
    args = parser.parse_args()
    if not 1 <= args.minutes <= 720 or not args.stop_file.resolve().is_relative_to(ROOT / "build"):
        raise ValueError("Bounded lifetime and a build-only stop marker required")
    if args.status_file is not None and not args.status_file.resolve().is_relative_to(ROOT / "build"):
        raise ValueError("Custom watcher status must remain under build/.")
    status = args.status_file.resolve() if args.status_file else ROOT / "output/voice-only-phase9/usb-route-watcher.json"
    status.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + args.minutes * 60
    previous = None
    while time.monotonic() < deadline and not args.stop_file.exists():
        event = repair_once(args.serial, args.backend_pid)
        if event != previous:
            value = {"utc": datetime.now(timezone.utc).isoformat(), "event": event,
                     "serial": args.serial, "guarded_backend_pid": args.backend_pid, "port": 8000}
            temporary = status.with_suffix(".tmp")
            temporary.write_text(json.dumps(value, indent=2))
            temporary.replace(status)
            print(json.dumps(value), flush=True)
            previous = event
        time.sleep(2)
    print(json.dumps({"event": "stopped_or_lifetime_elapsed"}), flush=True)


if __name__ == "__main__":
    main()
