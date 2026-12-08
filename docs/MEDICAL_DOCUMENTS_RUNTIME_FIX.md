# Medical Documents runtime repair

Date: 1 November 2026, Asia/Calcutta.

**Server configuration repaired; real OnePlus upload → OCR → results verified twice.** USB disconnected again after the successful repeat, then reconnected; the guarded watcher reports the port forwarding ready. The physical USB connection remains intermittent. No production deployment was performed.

## Confirmed cause

`MedicalDocumentRepository.kt:147` maps HTTP **503** to “Document upload or processing is unavailable on this server.” HTTP 401/403 has a separate authentication message. With the main app's existing JWT, `/api/profile/` returned **200**, while `/api/medical-documents/` returned **503**, `error.code=documents_disabled`.

`backend/apps/medical_documents/views.py:35–38` authenticates and checks patient eligibility first, then checks `MEDICAL_DOCUMENTS_ENABLED` and private storage. Consequently, anonymous **401** and applied migrations did not establish that uploads were enabled.

The normal backend `.env` lacked all five document/OCR runtime settings. Intake and OCR defaulted off; no private document root, OCR service or processing worker was configured/running. Both document migrations were already applied. The initial database contained zero medical-document rows.

A stale second Django `--noreload` process also retained the disabled configuration. Its exact verified Django process tree was stopped. The remaining autoreload server subsequently stopped; a single controlled `--noreload` server was started with the same existing `.env`, JWT configuration and database. The final native test passed against this server, not just the earlier autoreload process.

Android's canonical API identity remains `http://172.16.106.25:8000/`; its existing debug interceptor connects to `127.0.0.1:8000` through ADB reverse while preserving the canonical HTTP Host and patient-session identity. Authenticated requests verified the JWT and route. Neither Android authentication nor API identity required another change.

## Changes made

- Appended local-development configuration to the **ignored** `backend/.env`: `MEDICAL_DOCUMENTS_ENABLED=true`, private storage root, `VEDOCR_ENABLED=true`, private OCR URL, and a fresh independent random service token. All original file bytes remain an exact prefix; existing database, JWT and voice configuration was preserved. No credential is included in this report or new source files.
- Created `C:\Users\Care\AppData\Local\VedAmrit\medical-documents`, outside public media/static/reports, OneDrive and build directories. Initialized the existing storage ownership marker. NTFS inheritance is disabled; allowed identities are the current Windows user, SYSTEM, Administrators and the Windows OWNER RIGHTS identity. The directory owner is the current user. No existing originals were relocated.
- Started VedOCR privately on **127.0.0.1:8001**, with existing dependencies/Tesseract and service authentication, plus the existing separately supervised Django document worker. OCR access logging and public API documentation are disabled by the launcher.
- Added `scripts/run_local_medical_documents.py`: validates normal Django settings, local-development flags, private OCR address, service credential, expected PostgreSQL identity and already-applied migrations before starting the existing OCR/worker. It uses a lock to reject another supervisor, rejects readiness redirects to prevent credential forwarding, and cleans up only its owned children. It never starts/stops PostgreSQL, migrates, purges documents or resets data. Its stop marker is `stop-services.flag` in the selected artifact directory.
- Added model/database-free supervisor regression tests and a synthetic native Android integration test. No production Android, Django API or extraction-engine source was changed.
- Restored the existing OnePlus `tcp:8000 → tcp:8000` route. The existing watcher now guards the final Django listener PID, refuses conflicting mappings and runs for six hours; it cannot repair a physically absent USB device.

Permanent purge remains **disabled**, retention remains **unset**, and production activation remains gated.

## Executed verification

Evidence directory: `build/medical-documents-live-fix-4cc379fd9480/` (ignored).

| Check | Actual result |
| --- | --- |
| Main app's existing JWT, before repair | Profile 200; documents 503 `documents_disabled` |
| Main app's existing JWT, final server | Profile 200; document list 200; owner's list still empty |
| Anonymous document request | 401, authentication retained |
| Other patient's synthetic document detail/original | 404 / 404 with the main app's different patient's JWT |
| PostgreSQL identity and migrations | Same identity fingerprint before/after; `0001_initial`, `0002_documentretrybinding_and_more` unchanged |
| Host synthetic PNG workflow | Registration 201; upload 202; genuine Tesseract text; `completed_with_warnings`; two structured lab rows; history and exact original bytes verified |
| Private OCR `/ready` | Correct service token 200; missing token 401; invalid token 401 |
| Supervisor regression suite | **5 passed**, exit 0, 0.814 seconds |
| Isolated debug app + test APK build | **BUILD SUCCESSFUL**, 16 seconds |
| OnePlus native workflow, initial API | **OK (1 test)**, 16.398 seconds |
| OnePlus native workflow, final controlled API | **OK (1 test)**, 16.236 seconds |
| Main installed app preservation | All **38** checked private files byte-identical; package update time still `2026-11-01 08:52:43` |
| Existing workspace preservation | **676** baseline files checked; only `backend/.env` content changed; no baseline files removed; original `.env` prefix identical and file still git-ignored |

The native test runs only in `com.vedamrit.stabilizationtest`, using a newly registered synthetic account with JWTs held in memory. It exercises the production Home upload section, native PNG file picker, real upload model/screen and results screen. It waits for genuine terminal OCR, checks the extracted Avery Example fields/raw text and **“OCR Extracted — Not Medically Verified”**, verifies server history through the API, and compares securely retrieved original bytes. The final PNG completed with warnings because the synthetic fixture intentionally contains no doctor or lab table. Values were not fabricated.

This test does not claim to retest the owner's login/NavHost, the history screen, PDF/camera capture or account-switch UI. The separate existing-owner JWT and foreign-document 404 checks establish authenticated access and ownership boundaries for this repair.

No main app reinstall, uninstall, data clear, owner-app preference rewrite, existing account/password update, migration, database reset or dependency install occurred. Fresh synthetic accounts and three synthetic documents were added by the successful host/native checks; the initial medical-document table was empty. No real medical documents were used. Existing assessment, voice, account and session data was not rewritten. The existing voice service on port 8765 remained running.

### Commands executed

From `D:\VedAmrit\scripts`:

```powershell
..\backend\.venv\Scripts\python.exe -B -m unittest test_local_medical_documents -v
```

From `D:\VedAmrit`:

```powershell
.\gradlew.bat --offline :app:assembleDebug :app:assembleDebugAndroidTest '-PstabilizationUiTest=true'
$adb = 'C:\Users\Care\AppData\Local\Android\Sdk\platform-tools\adb.exe'
& $adb -s 6dea27cd reverse tcp:8000 tcp:8000
& $adb -s 6dea27cd install --no-streaming -r app\build\outputs\apk\debug\app-debug.apk
& $adb -s 6dea27cd install --no-streaming -r app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk
& $adb -s 6dea27cd shell am instrument -w -r -e class com.example.vedaahar.document.MedicalDocumentsRuntimeTest com.vedamrit.stabilizationtest.test/androidx.test.runner.AndroidJUnitRunner
```

APK metadata was checked before installing **only** the separate test identity and its runner. Do not use the build/install commands without that isolated build property and identity check.

The authenticated HTTP probes, read-only Django migration/configuration audits and private-file SHA-256 comparisons were executed using Python/ADB with credentials held transiently in memory. Redacted JSON outcomes and build/instrumentation logs are retained in the evidence directory. Synthetic screenshots and extraction JSON are under `device-evidence/` and `device-evidence-final/`. The final results screenshot was visually inspected and shows the genuine synthetic fields, terminal status, warnings and unverified badge.

### Failed attempts and tests not run

- The first supervisor test iteration had a fixture mock error; it was corrected, and the final five-test suite passed. This was not an OCR pipeline failure.
- Several inspection attempts failed because USB vanished. One repeat instrumentation command produced an empty log during disconnection; it was not counted as a pass. The subsequent captured instrumentation run returned exit 0 and `OK (1 test)`.
- An initial ACL audit omitted Windows OWNER RIGHTS and was corrected without loosening access. Some diagnostic snippets initially had quoting/settings-name errors and were rerun correctly.
- A post-test HTTP probe found the autoreload API had stopped. The final controlled API restart and complete repeated native test address this; the earlier run alone was not used to establish final readiness.
- Copying the repeat run's screenshots was initially interrupted by another USB disconnect. After reconnection, the correctly named screenshots and extraction JSON were copied and validated. An intermediate copy used incorrect screenshot names; its diagnostic text was retained as `.copy-error.txt`, and the actual PNG files were copied separately.
- No full Django suite was run against the existing database. No additional full Android JVM suite was run for this configuration-only production fix. PDF/camera, production deployment and retention/purge were not tested or enabled.

## Starting the repaired local runtime later

The API, OCR and worker are already running at handoff. Do **not** start duplicate servers/workers. PostgreSQL remains the existing Windows service. If these processes are stopped, use separate PowerShell terminals:

```powershell
Set-Location D:\VedAmrit\backend
.\.venv\Scripts\python.exe -B manage.py runserver --noreload 0.0.0.0:8000
```

```powershell
Set-Location D:\VedAmrit
$runtimeDir = 'D:\VedAmrit\build\medical-documents-live-fix-4cc379fd9480'
.\backend\.venv\Scripts\python.exe -B .\scripts\run_local_medical_documents.py --artifact-root $runtimeDir --expected-db-hash 73cd5c23e02e7bbf6075eac95f9bf67ae16d1d871d6bde98973570d885a93572
```

The selected directory must exist and must not contain `stop-services.flag`. A stopped runtime requires a fresh `build/medical-documents-live-fix-<unique-id>` directory, as the launcher intentionally refuses its stop marker. No migration command is needed or authorized for this repair.

With OnePlus connected/unlocked and USB debugging authorized:

```powershell
$adb = 'C:\Users\Care\AppData\Local\Android\Sdk\platform-tools\adb.exe'
& $adb devices -l
& $adb -s 6dea27cd reverse tcp:8000 tcp:8000
```

The current six-hour reconnect watcher is recorded in `final-processes.json` and `usb-final-status.json`; it must be rebound to the actual new listener PID after a future Django restart. It does not change accounts, application data or conflicting routes.

## Exact files changed in this repair

Modified:

- `backend/.env` — ignored local configuration, append-only; secret omitted.

Added:

- `scripts/run_local_medical_documents.py`
- `scripts/test_local_medical_documents.py`
- `app/src/androidTest/java/com/example/vedaahar/document/MedicalDocumentsRuntimeTest.kt`
- `docs/MEDICAL_DOCUMENTS_RUNTIME_FIX.md`

`backend/vedaahar_backend/settings.py` was touched to prompt the old autoreloader; its bytes are unchanged. `local.properties`, production Android/backend files and all other baseline contents are unchanged. Generated build/test evidence, runtime stop/status/log files and new private synthetic originals are separate from source changes. Existing unrelated uncommitted work was preserved.

The remaining operational limitation is the recurring physical USB disconnect. Backend authorization and processing were verified end to end; the local phone route still requires the computer, Django, PostgreSQL, OCR, worker and USB connection to remain available.
