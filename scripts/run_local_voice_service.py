"""Start/reuse the private voice API from ignored local development settings.

Run with the main backend's existing Python environment. No imports of model
libraries, credentials, hardware or services occur until main() is invoked.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import urllib.error
import urllib.request


def main():
    from dotenv import dotenv_values
    root = Path(__file__).resolve().parents[1]
    voice = root.parent / "vedamrit-voice-assistant"
    config = dotenv_values(root / "backend/.env")
    if config.get("DJANGO_DEBUG") != "True" or config.get("VOICE_GATEWAY_ENABLED", "").lower() != "true":
        raise RuntimeError("Enable voice only in the local development environment first.")
    if config.get("VOICE_SERVICE_URL") != "http://127.0.0.1:8765":
        raise RuntimeError("This local launcher requires the private 127.0.0.1:8765 service URL.")
    token = config.get("VOICE_SERVICE_TOKEN", "")
    if len(token) < 32 or not token.isascii() or any(c.isspace() for c in token):
        raise RuntimeError("Configure the private service token locally; never put it in Android.")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with socket.create_connection(("127.0.0.1", 8765), timeout=1):
            pass
    except OSError:
        occupied = False
    else:
        occupied = True
    if occupied:
        try:
            request = urllib.request.Request("http://127.0.0.1:8765/api/v1/capabilities",
                                             headers={"Authorization": "Bearer " + token})
            with opener.open(request, timeout=5) as response:
                value = json.loads(response.read(32769))
            required = set(config.get("VOICE_PROFILES", "").split(",")) - {""}
            ready = {p["profile"] for p in value["profiles"] if p["state"] == "ready"}
            if value.get("api_version") != "1" or not value.get("ready") or not required.issubset(ready):
                raise ValueError()
        except (OSError, ValueError, KeyError, urllib.error.URLError):
            raise RuntimeError("The occupied private port did not authenticate as the configured ready service. Inspect it before restarting; no duplicate was started.") from None
        print("Authenticated private voice service already ready; reused without starting duplicate workers.")
        return
    parent = voice / ".venv/Scripts/python.exe"
    worker = Path(config.get("VOICE_WORKER_PYTHON", str(voice / ".venv-1/Scripts/python.exe")))
    if not parent.is_file() or not worker.is_file():
        raise RuntimeError("The existing validated HTTP/worker Python environments are required; nothing was installed.")
    # Pass OS/model-cache paths, never Django credentials or patient context keys.
    os_keys = {"SYSTEMROOT", "WINDIR", "PATH", "PATHEXT", "COMSPEC", "TEMP", "TMP", "USERPROFILE", "HOME",
               "LOCALAPPDATA", "APPDATA", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "SYSTEMDRIVE",
               "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "HF_HOME", "HF_HUB_CACHE", "HUGGINGFACE_HUB_CACHE", "TORCH_HOME", "XDG_CACHE_HOME"}
    env = {key:value for key,value in os.environ.items() if key.upper() in os_keys}
    env.update(VOICE_SERVICE_TOKEN=token, VOICE_WORKER_PYTHON=str(worker),
               VOICE_PROFILES=config.get("VOICE_PROFILES", ""),
               VOICE_REQUEST_TIMEOUT=config.get("VOICE_REQUEST_TIMEOUT", "20"),
               VOICE_STARTUP_TIMEOUT=config.get("VOICE_STARTUP_TIMEOUT", "120"),
               HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
               PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    print("Starting private inference API with existing environments and offline model caches; no downloads.", flush=True)
    result = subprocess.run([str(parent), "-B", "-m", "voice_service"], cwd=voice, env=env,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError("Private voice service exited; inspect its local startup diagnostics.")


if __name__ == "__main__":
    main()
