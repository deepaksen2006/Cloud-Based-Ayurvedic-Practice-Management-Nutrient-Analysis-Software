# Recurring session restoration timeout — resolved

Validated **1 November 2026, Asia/Calcutta**, against the actual installed `com.vedamrit` app and the existing Django server on port **8000**. Existing databases/accounts, saved assessments and voice answers were not reset. No migration, package installation, authentication bypass or increased timeout was used.

## Confirmed root cause

The installed APK contained:

```text
AGENTIC_API_BASE_URL = http://172.16.106.25:8000/
DEBUG_API_CONNECT_HOST = 10.61.21.174
```

The PC's current Wi-Fi IPv4 address was **10.21.140.174**. Although the OnePlus had `adb reverse tcp:8000 tcp:8000`, the debug connection interceptor routed requests to the stale **10.61.21.174**, bypassing that USB connection. Startup directly calls `/api/auth/token/refresh/`, so it waited for the unreachable LAN address and surfaced a restoration timeout. The old LAN-override APK was backed up and its DEX network constants inspected; this is not inferred solely from local configuration.

Actual backend inspection found Django already running as PID **25732**, command `manage.py runserver --noreload 0.0.0.0:8000`. A request to the real refresh endpoint, retaining canonical Host `172.16.106.25:8000`, rejected a synthetic invalid JWT with **HTTP 401 in 0.045 s**. The backend route and JWT enforcement work; they were not the source of the long wait.

No refresh loop or startup coroutine timer was found:

- `AuthViewModel.restoreSession()` calls `AuthRepository.refreshSession()` once and guards concurrent loading.
- `ApiClient.createAuthApi()` builds a separate unauthenticated client, without `AuthInterceptor` or `TokenRefreshAuthenticator`; startup refresh cannot recursively authenticate itself.
- Protected requests use the existing shared refresh lock, request-session checks and response-count limit, allowing at most one refresh/retry. Existing concurrency/401/logout tests passed.
- There is no `withTimeout` around startup restoration. Previously, the network client allowed a 20-second connect timeout, 30-second read timeout and default connection retry behavior, with no total call deadline.

## Fix

**Stable USB socket routing, unchanged patient identity.** Only `agenticApiConnectHost` in the ignored `local.properties` was changed to **127.0.0.1**. The canonical API URL remains `http://172.16.106.25:8000/`, preserving the API-origin/user keys used by patient preferences, onboarding, assessments and voice drafts. The existing debug-only interceptor now connects through phone localhost:8000 while retaining the original Host header accepted by the same Django backend. Changing Wi-Fi addresses no longer requires rebuilding for another LAN IP. Release routing is unchanged.

**Recoverable offline startup.** Temporary restore failures now show **Unable to connect**, with **Retry connection** and **Use sign-in screen**. Existing tokens and local clinical data are kept; protected entry remains blocked until Django verifies the session. Retry is explicit. A malformed successful response also retains credentials rather than treating it as proof of expiry. Actual rejected/expired refresh credentials still require sign-in. Choosing the sign-in screen does not erase saved credentials or assessments.

**One bounded auth attempt.** Only the authentication client now uses a 5-second connect timeout, 10-second read/write timeouts and a **12-second total call limit**. Automatic connection retries and redirects are disabled for auth requests; redirects cannot forward a refresh credential to another origin. Hospital discovery and long-running assessment/voice/document operation timeouts were not changed. This reduces and bounds offline waiting; it does not substitute for fixing the stale address.

**Protect session changes.** A pending startup refresh checks its captured access/refresh pair before writing or clearing anything. Late success cannot resurrect logout, and a late rejection cannot erase another account's newly saved session.

**USB reconnection recovery.** Started the existing guarded port-8000 watcher, PID **18260**, for six hours from about **08:50 IST**. It restores only the missing rule for the known normal Django PID. It does not overwrite conflicting mappings or forward OCR/voice/database ports. A new optional `--status-file` keeps this task's runtime evidence separate from earlier voice reports.

## Executed verification

| Check | Actual result |
|---|---|
| Full debug JVM suite | **342 passed, 0 failures/errors/skips**, checked from JUnit XML |
| Physical OnePlus offline/retry test | **1 passed**, 4.952 s, in separate `com.vedamrit.stabilizationtest` UID |
| USB watcher tests | **11 passed**, process exit 0: six existing voice-route and five document-route checks |
| Debug assembly | Normal application, isolated test app and test runner assembled successfully |
| Real Django invalid refresh | HTTP **401**, 0.045 s; JWT rejection preserved |
| Normal app startup after update | Home upload card and Home tab observed; no login/offline/restore-timeout screen |
| Second cold start | Home observed again, no login/offline screen; 4.8 s including UI observation |
| Real saved session | Both credentials retained; refreshed access expiry set after update; Django accepted its authenticated profile request with **HTTP 200** |
| In-place update | Matching signing certificate; push install with `-r` returned **Success** |
| Data immediately after update | **All 30 pre-existing private files byte-identical** |
| Data after startup | **28 non-JWT files unchanged**; only JWT exchange and Android's profile-installer optimization marker changed |

The physical offline test closes a loopback MockWebServer, uses synthetic in-memory credentials and the real Android auth/ViewModel/UI path, verifies that protected entry is blocked and tokens retained, starts the server again and verifies that a single explicit retry succeeds. It does not stop the real Django server or manipulate the owner's session. Its screenshots contain only synthetic test UI.

Relevant new regressions cover malformed refresh responses, offline retry, retaining credentials when choosing sign-in, refusal to follow an auth redirect, a stalled real HTTP request, late refresh after logout and late rejection after account switching. Existing JWT retry/concurrency, debug-routing/patient-identity and broader assessment/voice/diet tests also passed.

### Commands executed

```powershell
# Focused authentication and routing tests.
.\gradlew.bat --offline :app:testDebugUnitTest --tests 'com.example.vedaahar.auth.*' --tests 'com.example.vedaahar.network.PatientJwtHttpTest' --tests 'com.example.vedaahar.network.DebugApiConnectionTest'

# Full suite plus isolated application/runner build.
.\gradlew.bat --offline :app:testDebugUnitTest :app:assembleDebug :app:assembleDebugAndroidTest '-PstabilizationUiTest=true'

# Physical isolated offline/recovery selection.
adb -s 6dea27cd shell am instrument -w -r -e class com.example.vedaahar.auth.SessionRestoreDeviceTest com.vedamrit.stabilizationtest.test/androidx.test.runner.AndroidJUnitRunner

# Normal APK; no isolation suffix.
.\gradlew.bat --offline :app:assembleDebug

# Actual successful main-app update, retaining data.
adb -s 6dea27cd install --no-streaming -r build/session-restore-fix-8807fd86fd21/vedamrit-session-fixed-debug.apk
```

The first streamed installation attempt returned a blank failure while the USB transport was resetting; package timestamps confirmed it had not updated the app. The non-streaming, data-preserving push installation then succeeded. No uninstall, `pm clear`, downgrade flag or credential/patient-data restoration was used.

The first read-only UI probe could not dump to `/dev/tty` without a terminal. A subsequent probe observed the notification shade rather than the application. The final terminal-backed observation, after collapsing the shade, verified the actual Home screen. Earlier failed observations are not claimed as passed startup tests. UI text was processed in RAM; patient names, answers and token values were not printed or saved to evidence.

## Installed APK and preservation

Updated package: **com.vedamrit**, version 1.0. `firstInstallTime=2026-11-01 08:28:50` remains unchanged; `lastUpdateTime=2026-11-01 08:52:43` confirms the update. Those are the actual installed application's starting/current timestamps for this task; older reports' earlier installation dates were not assumed current.

Old and new signing-certificate SHA-256 match:

```text
4fafc748ee0df15e27499a6043974168d88b3be2e4630d9ba72c9ad5f62d0d66
```

Deliverable: **`D:\VedAmrit\build\session-restore-fix-8807fd86fd21\vedamrit-session-fixed-debug.apk`**. The installed-before APK, isolated test APKs, build/test logs, source hashes and data-preservation manifests are retained in that same ignored directory.

Private data was fingerprinted only; its contents were not backed up into the repository. After update, all 30 original files matched before launching the application. After real startup, the JWT file legitimately changed and the Android profile-installer marker updated for the new APK; all other 28 files matched, including the existing saved clinical preferences. SimpleJWT can retain the original refresh token's `iat` in a refreshed access token, so successful restoration was verified using the refreshed expiry, retained pair, authenticated API acceptance and actual protected Home UI rather than assuming `iat` must change.

No backend source, environment credential, database record/schema, scoring formula, voice answer, agent workflow or doctor-approval rule was edited. The task only used existing live auth/read APIs and stateless voice diagnostics. Source/configuration preservation is recorded against the dirty starting tree, not clean Git HEAD.

## Current USB workflow

```powershell
$adb = 'C:\Users\Care\AppData\Local\Android\Sdk\platform-tools\adb.exe'
& $adb -s 6dea27cd reverse tcp:8000 tcp:8000
& $adb -s 6dea27cd shell am start -n com.vedamrit/com.example.vedaahar.MainActivity
```

Run Django normally from its existing environment/configuration. Do not repoint the canonical API identity to an unrelated test database or change JWT signing secrets as a connectivity workaround. If Django is offline, start it and use **Retry connection**; do not clear app storage. Genuine expired/rejected credentials still require normal sign-in.

The running USB watcher was started with:

```powershell
.\backend\.venv\Scripts\python.exe -B scripts\watch_voice_reverse.py --serial 6dea27cd --backend-pid 25732 --minutes 360 --stop-file D:\VedAmrit\build\session-restore-fix-8807fd86fd21\stop-usb-watcher.flag --status-file D:\VedAmrit\build\session-restore-fix-8807fd86fd21\usb-status.json
```

If the server process is restarted, use its new verified PID when restarting the watcher. It deliberately refuses a replacement backend when recovering a missing route. After a PC restart, Django and ADB must be started again; no Windows service, scheduled task, firewall change or security-setting bypass was installed.

## Earlier voice issue

The earlier temporary document demo had expired by the time this task began. The currently active main Django server on port 8000 uses the existing private voice configuration. Its voice process was stopped. Restarted **only** the existing local voice launcher, using approved cached models and existing environments:

```powershell
.\backend\.venv\Scripts\python.exe -B scripts\run_local_voice_service.py
```

It runs hidden under launcher PID **4132**, with voice HTTP on **127.0.0.1:8765**. No voice port is forwarded to Android. Private and JWT-authenticated Django capability checks both returned **200**; English Whisper, Hindi IndicConformer, English System.Speech and Hindi MMS were all **ready**.

Synthetic English and Hindi speech passed synthesis → Django transcription (**200**) → deterministic interpretation (**matched**, expected option, **confirmation required**). No answers were committed and no audio/transcript was saved. An initial English diagnostic sent the synthesizer's native WAV directly to the strict input validator and correctly received **400 invalid_audio**. Rebuilding that synthetic fixture in Android's actual 16 kHz mono PCM input format produced the successful English result; no validator or extraction/scoring engine was weakened. The real phone microphone was not re-recorded in this task; retry voice in the app to exercise that physical input.

## Exact files changed

Modified:

1. `app/src/main/java/com/example/vedaahar/AppNavigation.kt`
2. `app/src/main/java/com/example/vedaahar/auth/AuthRepository.kt`
3. `app/src/main/java/com/example/vedaahar/auth/AuthViewModel.kt`
4. `app/src/main/java/com/example/vedaahar/network/ApiClient.kt`
5. `app/src/test/java/com/example/vedaahar/auth/AuthRepositoryTest.kt`
6. `app/src/test/java/com/example/vedaahar/auth/AuthViewModelTest.kt`
7. `app/src/test/java/com/example/vedaahar/network/PatientJwtHttpTest.kt`
8. `scripts/watch_voice_reverse.py`
9. Ignored `local.properties` — only `agenticApiConnectHost`, from the stale LAN address to `127.0.0.1`; SDK, canonical URL and other local values preserved.

Added:

10. `app/src/main/java/com/example/vedaahar/auth/SessionRestoreUnavailableScreen.kt`
11. `app/src/androidTest/java/com/example/vedaahar/auth/SessionRestoreDeviceTest.kt`
12. `docs/SESSION_RESTORE_TIMEOUT_FIX.md`

No existing source file was deleted/reset. Previous dirty work and the separately installed document demo identity were preserved. Not run: a full live patient workflow, new real-agent/diet generation, release/cloud deployment or a new physical-microphone accuracy test. No unexecuted test is counted as passed.
