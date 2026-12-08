# VedAmrit runtime failure diagnosis and repair

Date: 1 November 2026 (Asia/Calcutta).

**The tested USB development flows pass. This is not a certification that every application feature or Wi-Fi deployment works.** The existing Django/PostgreSQL, private OCR and private voice services were already healthy when this investigation began. The confirmed repairs concern the shared startup workflow, connection guidance, and test isolation. No working OCR engine, Hindi translation, English TTS, scoring, or JWT implementation was replaced.

## 1. Root causes and evidence

### The current Android connection depends on ADB reverse

`local.properties:11,13` and generated `app/build/generated/source/buildConfig/debug/com/example/vedaahar/BuildConfig.java:13,19` establish two different values:

| Setting | Current value | Meaning |
| --- | --- | --- |
| `AGENTIC_API_BASE_URL` | `http://172.16.106.25:8000/` | Canonical API and patient-storage identity |
| `DEBUG_API_CONNECT_HOST` | `127.0.0.1` | Actual debug socket destination on the phone |

`app/src/main/java/com/example/vedaahar/network/ApiClient.kt:116` installs `DebugApiConnectionInterceptor`. Its implementation at `network/DebugApiConnectionInterceptor.kt:15` rewrites the socket host and preserves the canonical HTTP Host. Therefore, seeing the old LAN address in the base URL does **not** mean this installed configuration connects over Wi-Fi. Without `adb reverse tcp:8000 tcp:8000`, the phone contacts its own loopback interface. Disconnecting the ADB transport can make healthy Django appear unavailable.

At inspection the OnePlus `6dea27cd`, model CPH2619, was authorized and `adb reverse --list` showed `UsbFfs tcp:8000 tcp:8000`. The earlier guarded watcher logs also contain device-unavailable events. A physical cable disconnect/reconnect was not induced during this investigation; current recovery tests include automated transport-failure tests and successful real-device HTTP calls.

### The shared launcher did not implement the workflow promised by its wrappers

The pre-existing, untracked `Start-VedAmrit.ps1`, `Status-VedAmrit.ps1` and `VedAmrit.Local.ps1` passed root paths, device serial and JSON arguments. The original `local_vedamrit.py` accepted only an action and used `parse_known_args`, printing that it ignored the remaining arguments. Its optional service commands came from `VEDAMRIT_*_CMD` shell strings. It did not load normal Django configuration into the private services, validate service credentials/readiness, supervise exits, or return failure when a child exited. Its stop operation trusted a saved PID without a creation-time identity.

The legacy `.local_vedamrit_processes.json` records OCR on **8766** and voice on **8767**, whereas normal Django currently points at **8001** and **8765**. Those old entries were not evidence of current processes. They are now ignored by the replacement manager.

Concrete log evidence:

- `logs/local-startup/voice.log` contains a startup traceback ending in `voice_service/settings.py:29`: `ValueError: Set VOICE_SERVICE_TOKEN to a private random ASCII token of at least 32 characters.` This is an actual voice startup failure, not a Django exception.
- The legacy OCR log records HTTP 503 requests. `C:/Users/Care/OneDrive/Desktop/vedocrfinal/vedocr/services/security.py:50` rejects unconfigured service authentication; the old launcher did not supply Django's configured token. The log alone does not establish the precise body of those past 503 responses. Current authenticated OCR readiness returns 200, and the missing-token failure is covered by the service's tests.
- `backend/vedaahar_backend/settings.py:144` and `:161` define the actual private service settings. `apps/voice_gateway/client.py:36` and `apps/medical_documents/ocr_client.py:57` validate their origins, credentials and bounds.

These defects could recreate unavailable services after a restart even though previously configured supervisors were still running. The repaired launcher uses the settings that Django actually reads and checks private service readiness with the corresponding credentials.

### No current Django crash was reproduced

The original Django listener remained PID **2952**, started at 09:28:55 local time, throughout the investigation. It listened on `0.0.0.0:8000`. PostgreSQL listened on 5432, and a normal-settings read-only `SELECT 1` succeeded. Both medical-document migrations were already applied, the private root passed validation, and service configuration checks passed.

The available current Django/worker logs contain no crash traceback. Django served registration, login, JWT refresh, upload, document polling and synthesis successfully. There is no observed startup exception, database outage, port mismatch for the active Django process, or resource-exhaustion termination to name as a current root cause. A point-in-time memory check showed about 1.7 GiB available; it does not establish historical memory conditions.

`docs/MEDICAL_DOCUMENTS_RUNTIME_FIX.md` describes an earlier disabled-document configuration and stale server cleanup. That is historical evidence from the previous repair, not a newly reproduced failure. Anonymous HTTP 401 proves authentication is enforced; it does not prove authenticated upload is enabled. This investigation additionally exercised authenticated upload and actual OCR.

### A separate test-only throttle-cache leak was reproduced and fixed

The combined Hindi/HTTP contract suite initially failed with HTTP **429** in `test_phase3_contract.py:52`. Django test database rollback reuses user IDs, while the throttle cache survives. The preceding all-question Hindi test left entries for the reused ID. Both affected test classes now clear their isolated cache in `setUp`. The complete 63-test gateway/authentication run then passed. Production rate limits were not changed.

## 2. Inspected architecture and resulting behavior

- **Authentication:** DRF JWT authentication and SimpleJWT refresh routes in `backend/apps/authentication`; eight-hour access and fourteen-day refresh lifetimes in normal settings. Android `AuthInterceptor`, `TokenRefreshAuthenticator` and `AuthRepository` preserve tokens on transient I/O/server failures, refresh once on eligible 401 responses, and reject account-switch replay. Existing tests cover concurrent refresh and reconnect recovery.
- **Upload:** native selection/staging → multipart with durable idempotency key → JWT and patient eligibility → private storage → durable PostgreSQL queue. `medical_documents/validators.py:15` checks extension, magic, MIME, 10 MiB size, decoder outcome and at most 20 pages. Android bounds requests, keeps upload receipts, resolves unknown upload outcomes, and polls queued/processing documents. Storage remains outside public media.
- **OCR:** `process_medical_documents` is a separate process. `processing.py` uses short transactions, skip-locked claims, attempt leases and fenced results. Network failures have bounded retry/backoff; expired leases recover. `ocr_client.py` sends a separate service credential over a fixed loopback origin, refuses redirects, and bounds time/response size. VedOCR checks authentication, request limits and installed Tesseract readiness before processing. Originals are not deleted by OCR failures.
- **Hindi:** signed, owner-bound question context → reviewed Hindi catalog and translation digest → complete Hindi prompt plus every ordered option in `voice_gateway/views.py:166` → `mms_hi` in the private voice API → mono PCM16 WAV → Android validation and `AndroidVoicePlayer` completion. Hindi does not fall back to English. The current catalog reports `human_reviewed`, enabled, with preview false. This investigation did not alter its review receipt or independently certify linguistic quality.
- **English:** continues through the existing `system_speech_en` adapter. No English synthesis implementation changed.
- **Runtime:** the inspected private service ports are **8001/8765**, not the historical attempted **8766/8767**. The new manager honors configured ports, including 8766/8767 if deliberately configured consistently later. Android contacts only Django on 8000.

## 3. Files changed

| File | Change |
| --- | --- |
| `scripts/local_vedamrit.py` | Replaced the incomplete launcher with a Windows supervisor: strict arguments, normal-settings/database/storage preflight, configured ports, authenticated readiness, process/port ownership checks, private inference environments, logs, child crash detection/restarts, bounded startup, and guarded ADB restoration. |
| `scripts/VedAmrit.Local.ps1` | Uses backend Python by default; forwards connection mode and LAN address. |
| `scripts/Start-VedAmrit.ps1`, `Status-VedAmrit.ps1`, `Stop-VedAmrit.ps1` | Expose the matching PowerShell options. |
| `scripts/test_local_vedamrit.py` | New launcher regressions, including a real disposable Windows child exit/restart/shutdown test. |
| `app/src/main/java/com/example/vedaahar/auth/AuthRepository.kt` | Connection-refused message now explains USB reverse and Wi-Fi recovery. |
| `app/src/test/java/com/example/vedaahar/auth/AuthRepositoryTest.kt` | Checks that the recovery message identifies both modes. |
| `app/src/androidTest/java/com/example/vedaahar/voice/VoiceRuntimePlaybackTest.kt` | Synthetic isolated-UID test using real Django, Hindi/English TTS and Android MediaPlayer completion; optional LAN test URL. |
| `backend/apps/voice_gateway/test_hindi_translations.py`, `test_phase3_contract.py` | Isolate throttle cache between test cases. |
| `backend/.env.example` | Documents model profiles, existing worker interpreter, bounded inference timeouts and optional Tesseract path; no real credentials. |
| `.gitignore` | Ignores legacy process state and runtime logs. |
| `README.md` | Links the unified workflow and this report. |
| `docs/RUNTIME_FAILURE_DIAGNOSIS.md` | This report. |

The PowerShell wrappers, Python launcher and `local_vedamrit_backend_probe.py` were already present as untracked work at entry. The probe was inspected and reused without modification. Earlier medical-document repair scripts/report were preserved. The external voice and OCR repositories had existing uncommitted changes; this investigation did not edit their source.

## 4. Local configuration

No new credentials are missing on this machine. The ignored `backend/.env` and `local.properties` were not edited in this investigation. Required settings on another machine are:

```dotenv
DJANGO_DEBUG=True
# Explicit local hosts only, without ports; preserve the canonical debug host.
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,<CANONICAL_DEBUG_HOST>
# Existing PostgreSQL identity/password and DJANGO_SECRET_KEY must be retained.
MEDICAL_DOCUMENTS_ENABLED=true
MEDICAL_DOCUMENT_PRIVATE_ROOT=<EXISTING_INITIALIZED_PRIVATE_ROOT>
VEDOCR_ENABLED=true
VEDOCR_SERVICE_URL=http://127.0.0.1:8001
VEDOCR_SERVICE_TOKEN=<INDEPENDENT_PRIVATE_OCR_TOKEN>
VOICE_GATEWAY_ENABLED=true
VOICE_SERVICE_URL=http://127.0.0.1:8765
VOICE_SERVICE_TOKEN=<INDEPENDENT_PRIVATE_VOICE_TOKEN>
VOICE_CONTEXT_SIGNING_KEY=<INDEPENDENT_PRIVATE_SIGNING_KEY>
VOICE_PROFILES=indicconformer_hi,whisper_en,mms_hi,system_speech_en
VOICE_WORKER_PYTHON=<ABSOLUTE_EXISTING_COMPATIBLE_PYTHON_EXE>
```

Do not paste placeholders over working settings or rotate the JWT/context keys casually. The manager validates initialized storage and existing migrations; it does not initialize/adopt storage, migrate, reset databases, download models or install packages. The OCR token must meet its existing 32–256 ASCII-character contract; voice/context secrets must meet their existing at-least-32 ASCII-character contract. No secret is passed on a command line or written into the runtime state.

On this machine the installed Tesseract executable is `C:\Program Files\Tesseract-OCR\tesseract.exe`. The manager finds it automatically if absent from PATH. Explicit OCR test commands need `TESSERACT_CMD` set. Voice uses its existing HTTP `.venv`, separately configured worker environment and offline cached models; simply choosing the default Python interpreter does not establish model compatibility.

Production remains separate: this launcher requires DEBUG, binds inference to loopback, and does not change the release HTTPS requirement or release-disabled debug routing. Permanent document purge and retention settings were not enabled.

## 5. Executed tests and actual results

Evidence: `build/runtime-investigation/` and `build/medical-documents-pg-e6a70b95973818de/` (ignored generated artifacts).

| Layer | Result |
| --- | --- |
| Launcher and existing supervisor/watcher regressions | **35 passed**; includes real owned-child restart/shutdown, lock release after status-write failure, credential transfer, wrong port ownership, disabled model detection, refused redirects, conflicting USB mapping and disconnected phone handling. |
| Android JVM | **343 passed**, zero skipped/failures/errors. Includes JWT outage/recovery, patient identity, document retry/polling and voice contracts. |
| Django gateway/authentication | **63 passed** against isolated SQLite; includes real model-disabled HTTP service, signed contexts, ordered Hindi text for all **53 questions / 169 options**, no English fallback, and English regression. |
| PostgreSQL backend/medical integration | **228 run, 226 passed, 2 optional graph/RAG tests skipped**. Fresh separate PostgreSQL cluster and test database; actual OCR PDF/PNG, invalid credentials, connection refusal, lease recovery and concurrent claims. Cluster stopped successfully. No migration changes detected. |
| Private voice service | **79 passed**; model-free adapter/transport/worker tests. |
| VedOCR service | **39 passed**, including actual synthetic PNG/JPEG/PDF OCR, authentication and request limits. |
| Live normal PostgreSQL/API probe | Synthetic registration 201, login 200, JWT refresh 200, authenticated documents 200, upload 202, genuine OCR `completed_with_warnings` in 5.58 s, polling 200 and exact original bytes retrieved. |
| Live real-model synthesis | Longest Hindi question per component: Prakriti 20, Vikriti V4, Agni 3; all 200, mono PCM16/16000 Hz, SHA-256 headers verified. Durations 26.53/17.42/25.82 s. Corresponding English WAVs all 200. |
| OnePlus native USB integration | **OK (2 tests), 64.581 s**: native picker → upload → OCR → results/history/original, plus full Hindi and English real MediaPlayer completion. Separate `com.vedamrit.stabilizationtest` UID with synthetic accounts/in-memory JWTs. |
| Final playback test after optional LAN-test support | **OK (1 test), 42.017 s**, Hindi and English MediaPlayer completion; `oneplus-playback-final.log`. |
| Unified manager start/status/stop/restart | Passed against the existing services; no duplicate was started, external services remained running after Stop, and status reported PostgreSQL/readiness and USB mapping correctly. |
| Whitespace check | `git diff --check` passed. |

The current machine's OnePlus was connected for the physical tests; those are not emulator-only results. MediaPlayer completion proves decoding/playback completed, not that a human listened to every Hindi sentence. All-question text assembly is automated; real-model synthesis sampled the longest question per component, and real-device playback used one full question in each language.

The live probe confirmed saved server assessments were unchanged during its run. Comparison with the **earlier repair's** device snapshot found all saved assessment preference files unchanged, and the owner's package update time remained `2026-11-01 08:52:43`. Of 38 historical files, 34 matched; the JWT preference and profile-install marker differed and two old staged-upload files were absent. Since that baseline predates this investigation, those differences are not attributed to this task. This investigation did not read token values, rewrite owner preferences, clear data, reinstall the owner's package, alter existing accounts or delete documents. Live validation added synthetic accounts/documents only.

Initial unsuccessful test invocations are not counted as passes: namespace-package discovery failed under Python 3.13 (rerun with explicit modules); pytest was absent from the OCR environment (used its existing unittest suite); OCR unittest without Tesseract on PATH failed (rerun with the installed executable); the combined voice suite initially exposed the cache issue described above. The isolated PostgreSQL harness ran migrations only in its newly created test database and reported no source migration changes.

### Reproducible commands

```powershell
# From D:\VedAmrit\scripts
..\backend\.venv\Scripts\python.exe -B -m unittest test_local_vedamrit test_local_medical_documents test_local_voice_launcher test_voice_reverse_watcher -v

# From D:\VedAmrit
.\gradlew.bat --offline :app:testDebugUnitTest '-PstabilizationUiTest=true'
.\gradlew.bat --offline :app:assembleDebug :app:assembleDebugAndroidTest '-PstabilizationUiTest=true'

# Separate disposable PostgreSQL cluster, not the existing database
Set-Location D:\VedAmrit\backend
.\.venv\Scripts\python.exe -B -m apps.medical_documents.tests.run_isolated --phase4

# Isolated gateway tests; use a separate terminal so these do not affect startup
Set-Location D:\VedAmrit
$env:VEDAMRIT_SKIP_ENV_FILE='1'
$env:DJANGO_SETTINGS_MODULE='voice_gateway_test_settings'
$env:PYTHONPATH='D:\VedAmrit\scripts;D:\VedAmrit\backend'
.\backend\.venv\Scripts\python.exe -B backend\manage.py test apps.voice_gateway.tests apps.voice_gateway.test_hindi_translations apps.voice_gateway.test_phase3_contract apps.authentication.tests --noinput

# Existing service environments; no dependency installs
Set-Location D:\vedamrit-voice-assistant
.\.venv\Scripts\python.exe -B -m unittest discover -s tests\service -v
Set-Location C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr
$env:TESSERACT_CMD='C:\Program Files\Tesseract-OCR\tesseract.exe'
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

For native tests, verify `app/build/outputs/apk/debug/output-metadata.json` identifies **com.vedamrit.stabilizationtest** and the test APK identifies **com.vedamrit.stabilizationtest.test** before installing. Never install a differently identified APK using these commands:

```powershell
Set-Location D:\VedAmrit
$adb='C:\Users\Care\AppData\Local\Android\Sdk\platform-tools\adb.exe'
& $adb -s 6dea27cd install --no-streaming -r app\build\outputs\apk\debug\app-debug.apk
& $adb -s 6dea27cd install --no-streaming -r app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk
& $adb -s 6dea27cd shell am instrument -w -r -e class 'com.example.vedaahar.document.MedicalDocumentsRuntimeTest,com.example.vedaahar.voice.VoiceRuntimePlaybackTest' com.vedamrit.stabilizationtest.test/androidx.test.runner.AndroidJUnitRunner
```

## 6. Remaining limits

- Physical Wi-Fi testing is **not passed**. The phone showed a cellular `rmnet_data4` route; the laptop was on a Public Wi-Fi profile with IPv4 `10.21.140.174` at inspection. Addresses change. Neither phone Wi-Fi settings nor network trust classification was silently changed.
- Existing firewall rule `VedAmrit Django Dev 8000` allows TCP 8000 on Any profile/from Any remote address. Existing Python rules also allow Public inbound traffic. These are broader than the desired trusted-LAN development scope. They were inspected, not broadened or silently rewritten. No public endpoint, router forwarding, or internet tunnel was created.
- The already-running Django process binds all interfaces. The manager reuses it; newly started USB/emulator Django binds **127.0.0.1** by default. Existing external processes are not reconfigured just by starting the manager.
- No full cold preload of all inference models through the new manager was forced against the live stack, to avoid duplicating memory-heavy models or interrupting patient services. Existing services authenticated successfully; command/environment regressions and the real disposable-child lifecycle passed. Startup reports missing caches/profiles rather than downloading them.
- No physical cable failure, human audio/clinical-language review, owner's full navigation/session login, camera path or production deployment was certified. Network recovery is covered by automated tests. Real PNG upload passed on the phone; PDF was tested in isolated backend/OCR integration.
- The remaining unexplained historical Django exits cannot be assigned a traceback/root cause from currently available logs. New managed-process logs/state make future exits observable. An external worker's status is process liveness; a synthetic end-to-end upload, not a PID alone, proves processing progress.

## 7. Start and monitor the complete local stack

Open a **normal fresh PowerShell** outside isolated-test environment variables:

```powershell
Set-Location D:\VedAmrit
.\scripts\Start-VedAmrit.ps1
.\scripts\Status-VedAmrit.ps1
# Machine-readable readiness and process ownership
.\scripts\Status-VedAmrit.ps1 -Json
# Stops only children started by this supervisor; external services stay running
.\scripts\Stop-VedAmrit.ps1
```

`-RuntimePython`, `-OcrRoot`, `-VoiceRoot`, `-DeviceSerial` and `-AdbPath` support other installations. Existing `.venv` environments are required. The default runtime Python is `backend/.venv/Scripts/python.exe`.

Logs and heartbeat/status: **`build/local-runtime/`** (`django.log`, `ocr.log`, `worker.log`, `voice.log`, `supervisor.log`, `status.json`). New launches log there; reused external services keep their original log locations. The manager checks DB/storage/configuration before detaching, refuses unrelated occupied ports, requires Hindi and English TTS readiness, waits for OCR readiness before starting a missing worker, restarts exited owned children up to three starts in a rolling minute, and fails visibly if they keep exiting. It polls process/service health and restores only a missing, nonconflicting reverse mapping after Django readiness. Offline phones are reported independently of backend readiness.

The legacy `.local_vedamrit_processes.json` is not a stop authorization. Current status distinguishes managed and external services. The original external supervisors remain in place; do not launch the older per-service helpers alongside this manager. If configuration changes, restart affected services deliberately; restarting only the manager cannot change an external process's inherited environment. PostgreSQL remains the existing Windows service and is never stopped by these scripts.

## 8. OnePlus USB and Wi-Fi connection instructions

### USB, matching the current owner app

Connect/unlock the OnePlus and authorize USB debugging:

```powershell
$adb='C:\Users\Care\AppData\Local\Android\Sdk\platform-tools\adb.exe'
& $adb devices -l
& $adb -s 6dea27cd reverse --list
# When no conflicting tcp:8000 mapping exists:
& $adb -s 6dea27cd reverse --no-rebind tcp:8000 tcp:8000
Set-Location D:\VedAmrit
.\scripts\Start-VedAmrit.ps1 -ConnectionMode usb -DeviceSerial 6dea27cd
```

Keep the current canonical base URL and `agenticApiConnectHost=127.0.0.1`. The manager repairs missing mappings after reconnect; it cannot repair a disconnected cable, unauthorized phone or stopped ADB transport. Retry the existing session/upload after reconnection; do not clear data or select a new upload solely because the connection was interrupted.

### Trusted LAN without depending on USB reverse

1. Put the phone and PC on the same trusted Wi-Fi, with client isolation disabled. Find the PC's current IPv4 using `Get-NetIPAddress -AddressFamily IPv4 -InterfaceAlias Wi-Fi`. Do not use the WSL virtual adapter, cellular address or an old screenshot's address.
2. Prefer retaining the existing canonical `agenticApiBaseUrl` and change only **ignored** `agenticApiConnectHost=<CURRENT_PC_LAN_IPV4>` in `local.properties`, or supply `-PagenticApiConnectHost=<CURRENT_PC_LAN_IPV4>` when building. This preserves the current token/assessment storage namespace. Rebuild debug after changing it. Do not change the owner's canonical identity merely to change transport; do not uninstall/clear app data. A fresh installation can choose a canonical LAN base URL with a trailing slash, but that is a different local patient-data namespace.
3. Add the LAN host without a port to `DJANGO_ALLOWED_HOSTS`, keeping the current canonical host accepted. `Start-VedAmrit.ps1 -ConnectionMode wifi -LanAddress <CURRENT_PC_LAN_IPV4>` adds it to newly owned Django's process environment and binds that process to `0.0.0.0:8000`. A pre-existing loopback Django must be stopped/restarted explicitly before LAN testing. Stop a managed supervisor before switching its connection mode.
4. On a network you trust, use a **Private** Windows network profile and scope the development firewall rule to TCP 8000, Private profile and LocalSubnet. In elevated PowerShell, after reviewing the existing rule:

```powershell
Get-NetFirewallRule -DisplayName 'VedAmrit Django Dev 8000'
Get-NetFirewallRule -DisplayName 'VedAmrit Django Dev 8000' |
    Set-NetFirewallRule -Profile Private -RemoteAddress LocalSubnet
# Inspect existing Python allow rules too; a broad overlapping rule defeats scope.
Get-NetFirewallRule -DisplayName 'Python' | Format-Table DisplayName,Profile,Enabled,Direction,Action
```

Do not disable the firewall, use `ALLOWED_HOSTS=*`, open OCR/voice to the LAN, or configure router/internet port forwarding. Use synthetic credentials/documents over development HTTP. Release keeps its separately configured trusted HTTPS endpoint.

5. Verify from the phone, not merely from the PC. The isolated voice test accepts a LAN base URL and bypasses the canonical debug interceptor when that URL differs, allowing real playback verification without reverse:

```powershell
.\scripts\Start-VedAmrit.ps1 -ConnectionMode wifi -LanAddress <CURRENT_PC_LAN_IPV4>
# After building/installing only the isolated test identities above:
& $adb -s 6dea27cd shell am instrument -w -r -e runtimeApiBaseUrl 'http://<CURRENT_PC_LAN_IPV4>:8000/' -e class com.example.vedaahar.voice.VoiceRuntimePlaybackTest com.vedamrit.stabilizationtest.test/androidx.test.runner.AndroidJUnitRunner
```

This LAN command is provided for the next same-network test; it was not counted as passed here. ADB may carry the test-control command over USB while the explicit LAN HTTP requests independently verify Wi-Fi. Android emulator `10.0.2.2` is only for emulator-to-host access; it is not the physical OnePlus's laptop address.
