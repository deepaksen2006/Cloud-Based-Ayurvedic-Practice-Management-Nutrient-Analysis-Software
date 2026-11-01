# Phase 7: English TTS and onboarding stabilization

Report finalized 30 October 2026 (Asia/Calcutta). Live validation occurred on 29 October 2026. Scope is the user's Phase 7 stabilization request; the older roadmap's phase numbering does not replace that request.

Both reported failures were reproduced, fixed and validated. Windows System.Speech now synthesizes actual long questions through Django to the OnePlus; the user confirmed hearing the complete question and options. Completed onboarding survives upgrade, force-stop, logout/login and account switching. No full assessment or subsequent phase was started by this work.

Read before implementation: the integration plan, Phase 6 report and voice repository's Phase 3 validation report. Inspected the adapters, worker execution, navigation, persistence and existing test evidence. Existing working-tree changes were retained; the file list below identifies this phase's changes, rather than attributing the entire dirty working tree to Phase 7.

## 1. English playback: root cause and fix

The previous adapter started `powershell.exe -EncodedCommand`, with Base64 text nested in the encoded script. Reproduction used the actual exported Kotlin question text, not a replacement questionnaire:

| Before-fix fixture | Length | Result | Elapsed |
| --- | ---: | --- | ---: |
| First Prakriti question, prompt only | 31 characters | Process launch denied: `PermissionError`, WinError 5 | 0.0130 s |
| Same question and all options | 213 characters | Same process-launch denial | 0.0349 s |

Neither run reached synthesis or WAV generation. Microsoft Defender Operational event 1117 recorded `!#SLF:CMD_HSTR:General.ML.B` at the reproduction times. This supports a Defender block of the encoded PowerShell invocation. It was not a measured long-text timeout, malformed-WAV error or worker deadline. Although earlier Phase 6 short smoke synthesis succeeded, the actual short question was also blocked during Phase 7. Evidence: `output/voice-phase7/tts-before.json`; safe event metadata is in `defender-events.json`.

The replacement retains **Windows System.Speech**, the installed English voice, rate 2 and volume 100. A small fixed C# executable uses `SpeechSynthesizer.SetOutputToWaveStream` and returns binary WAV on stdout. Text arrives only as UTF-8 stdin data; executable arguments contain only a validated numeric speech rate. No PowerShell, shell interpolation, text-bearing command line, desktop speaker output or temporary audio file is used.

The adapter explicitly builds the trusted packaged helper with the **already installed** .NET Framework C# compiler and System.Speech assembly. The source-hash cache is under `%LOCALAPPDATA%/VedAmrit/voice-service/tts/`; compilation uses a temporary directory, atomic publication and a 30-second budget. Imports and adapter construction do not compile, synthesize or touch audio hardware. Worker warmup triggers explicit initialization. The helper source is included in Python package data.

Limits remain: adapter input 1–2,000 characters; helper input at most 8,000 UTF-8 bytes and 2,000 .NET characters; bounded 8 MiB WAV stream; decoded duration at most 120 seconds. The helper's UTF-16 character count can reject some supplementary-Unicode text earlier than Python's character count; the validated English question bank fits both. The adapter retains its bounded subprocess timeout, and the service retains its independent worker watchdog. Errors expose fixed messages, not text, stderr or credentials. No package, voice engine or model was installed, and Defender settings/exclusions were not changed.

The synthesis HTTP contract remains unchanged: Django receives and validates the private service WAV and returns authenticated `audio/wav` with existing size/hash/sample-rate/duration metadata. Android still talks only to Django. Hindi synthesis/recognition, English recognition, Ollama selection policy and deterministic scoring are unchanged.

### Actual synthesis and recovery results

| Real System.Speech fixture | WAV bytes | Rate | Audio duration | Total adapter time |
| --- | ---: | ---: | ---: | ---: |
| Short native question | 86,928 | 22,050 Hz | 1.970 s | 0.2453 s |
| Prakriti question 1 + options | 689,542 | 22,050 Hz | 15.635 s | 0.6881 s |
| Longest native prompt + options: Agni question 3, 350 characters | 990,654 | 22,050 Hz | 22.463 s | 0.9280 s |
| Repeated Prakriti question 1 + options | 689,542 | 22,050 Hz | 15.635 s | 0.6576 s |

All helper exits were 0 with zero stderr bytes; each returned WAV decoded successfully. These are measured synthesis/validation times, not playback durations or load-test percentiles. Evidence: `tts-after.json`.

A real worker test deliberately set a 0.001-second request budget: `voice_timeout` returned after 0.546 seconds including termination; the owned worker exited; the next call returned `model_unavailable`. A new registry explicitly restarted/warmed the profile and produced valid WAV. This preserves the existing policy: a killed profile requires operator restart, rather than automatically reloading models on a retry. The mocked adapter timeout test separately verifies a later standalone adapter call. Evidence: `worker-live.json`.

Real authenticated Django synthesis calls returned 200 for Prakriti 1, longest Agni 3 and repeated Prakriti 1 in 0.6105, 0.7314 and 0.5539 seconds respectively, with validated audio hashes. The real Android playback request returned 200 in 0.8424 seconds; MediaPlayer played the approximately 22.46-second, 22,050 Hz Agni question. The user explicitly replied: **“Yes, I heard the complete question and options.”** This was a physical-device playback check, not mocked synthesis. Phase 7 automation did not record or confirm an assessment answer.

## 2. Repeated onboarding: root cause and fix

Previously, startup initialized an empty `OnboardingState` and persisted its default false flags after authentication, overwriting saved completion. Logout also cleared completion and the patient name. The preferences were global rather than patient-scoped, and the profile ViewModel factory could retain a client bound to an earlier patient.

The fix separates authentication, onboarding progress and clinical assessment state:

- Existing JWT restoration completes before startup routing resolves. A loading destination stays visible until then; saved progress is read without writing default flags. Navigation is guarded against duplicate startup transitions.
- `PatientOnboardingStore` saves consent/profile completion and the display name in the existing `PatientSession` account/origin partitioning scheme. Synchronous preference commit must succeed before progress advances and navigation uses the new state.
- Logout clears the existing authentication/session state and transient UI state; it does not erase onboarding completion. Same-account login restores Home. An account without completion still sees its own consent/profile steps.
- Startup captures the selected owner for a one-time legacy migration, before login/refresh can change owners. Legacy flags are copied only to that selected account after successful authentication, and only once. Unowned legacy data is not assigned to a later login. Existing legacy preferences remain intact.
- Completion callbacks verify their captured owner; profile ViewModels/clients are keyed and constructed for that owner. Dashboard names come from scoped completion storage. Same-patient token refresh does not erase progress.

The existing MainActivity startup, JWT refresh mechanism, assessment repositories, banks, scoring and result synchronization remain authoritative. Onboarding completion is local per account, not a server-wide or cross-device completion flag. No user data or database was cleared. A previously completed unselected account cannot be reconstructed from old global flags; the migration deliberately avoids granting another account's consent/profile completion.

### Actual onboarding results

The installed main package `com.vedamrit` was updated using the authorized `adb install -r`, retaining its data and matching signing certificate. Upgrade went directly to Home. The final APK passed three force-stop/reopen checks: Home appeared in 5.129, 3.678 and 4.055 seconds, with neither consent nor profile shown. Main-app logout and normal login also returned to Home.

A separate fresh package, `com.vedamrit.stabilizationtest`, used the same application screens/client under a separate UID. Five onboarding instrumentation cases and four existing selection/navigation cases passed. Fresh installation showed Welcome before and after Activity recreation. Real preference tests covered commit/restoration, selected-owner legacy upgrade, rejection of unowned inheritance and account isolation with a synthetic draft sentinel.

The separate live UI matrix created **two new synthetic authentication/profile fixtures** in the existing disposable development database, then passed seven checks in 166.79 seconds: first-account UI completion; force-stop restoration; same-account relogin; second-account noninheritance; second-account UI completion; return to the first account; and patient-name isolation. No assessment was opened in this matrix. The new synthetic profiles were retained; existing patient records were not edited or deleted.

### Assessment-data preservation: precise evidence and limits

The earlier Phase 6 “six answers” snapshot was already superseded when Phase 7 began: the test patient had a completed Prakriti result and a later partial draft. Therefore this phase did **not** restore an older six-answer draft or claim those six raw answers were still individually inspectable. The native flow clears a completed component's raw draft; its result remains authoritative.

`clinical-before.json` and `clinical-after-upgrade.json` have identical clinical file hashes for both known Phase 6 synthetic accounts. Later phone activity advanced the assessment while the session was open; that newer progress was preserved. The controlled logout/login comparison (`clinical-controlled-before.json` versus `clinical-controlled-after.json`) and final audit (`clinical-final.json`) match exactly. The completed Prakriti result hash is identical throughout. The second synthetic patient's assessment partitions remained absent. No Phase 7 script writes the main app's assessment preferences or submits assessment answers/results.

These are scoped phone preference-file checks, not a claim that every patient's database record was exhaustively audited. No clinical transcript, recording, name or credential is included in the audit files; only known synthetic partition labels, completion booleans and hashes are retained.

## 3. Files changed in this phase

Paths below are relative to their stated repository. Other dirty/untracked files belong to earlier work and are not this phase's change list.

**D:/vedamrit-voice-assistant**

| File | Change |
| --- | --- |
| `voice_service/tts/windows_english.py` | Fixed helper build/cache, lazy loading, stdin-to-WAV invocation and sanitized validation/errors. |
| `voice_service/tts/windows_speech_host.cs` (new) | Bounded System.Speech WAV helper. |
| `pyproject.toml` | Package the helper source; no new dependency. |
| `tests/service/test_tts.py` | Fixed-command/input tests, WAV validation, lazy initialization, missing-framework and timeout/recovery regressions. |

**D:/VedAmrit**

| File | Change |
| --- | --- |
| `app/src/main/java/com/example/vedaahar/AppNavigation.kt` | Restore scoped progress after authentication; commit before navigation; preserve completion on logout; owner-scoped profile VM. |
| `app/src/main/java/com/example/vedaahar/PatientDashboardScreen.kt` | Read patient-scoped onboarding name. |
| `app/src/main/java/com/example/vedaahar/onboarding/OnboardingState.kt` (new) | Pure startup/progress controller and persistence interface. |
| `app/src/main/java/com/example/vedaahar/onboarding/PatientOnboardingStore.kt` (new) | Committed scoped preferences and conservative one-time legacy migration. |
| `app/build.gradle.kts` | Optional isolated stabilization debug package; reject conflicting isolation flags and release isolation. |
| `app/src/test/java/com/example/vedaahar/onboarding/OnboardingControllerTest.kt` (new) | Ten pure controller tests. |
| `app/src/androidTest/java/com/example/vedaahar/onboarding/OnboardingDeviceTest.kt` (new) | Five device cases, restricted to the isolated package/own preference fixtures. |
| `scripts/validate_phase7_tts.py` (new) | Public native question diagnostics; metadata only, audio stays in RAM. |
| `scripts/validate_phase7_workers.py` (new) | Real bounded-worker timeout and explicit restart test. |
| `scripts/run_phase7_service.py` (new) | Private replacement-service validation without resetting the active development DB/JWT keys. |
| `scripts/audit_phase7_device.py` (new) | Read-only hashes for known synthetic assessment partitions. |
| `scripts/validate_phase7_startup.py` (new) | Three actual main-app force-stop/start checks. |
| `scripts/validate_phase7_onboarding_ui.py` (new) | Two-new-account isolated live onboarding matrix. |
| `docs/PHASE_7_STABILIZATION.md` (new) | This report. |

No Django application code, model/migration, scoring formula, 53-question content, doctor-approval rule, existing CLI or source production environment file was modified in Phase 7. The protected backup was never accessed. Generated validation artifacts are under `output/voice-phase7/`; the development-only target override was confined to generated `build/voice-phase6-*/phase6_settings.py`.

## 4. Regression results and reproducibility

| Validation | Actual result | Evidence |
| --- | --- | --- |
| Final Android debug build | Successful, 20 s | `android-regressions.txt` |
| Android JVM suite | **268 passed**, 0 failed/errors/skipped; includes 10 onboarding and 24 existing Prakriti/Vikriti/Agni scoring cases | `unit-results.json` |
| Selected OnePlus instrumentation | **9 passed**, 21.394 s: 5 onboarding + 4 existing method-selection/navigation | `device-regressions.txt` |
| Django gateway regressions | **38 passed**, 3.843 s, isolated test DB; mocked service tests and existing model-free socket contract case | `django-regressions.txt` |
| Python service regressions | **79 passed**, 4.955 s; model-free/mocked adapter/API/worker tests, import-side-effect checks and Phase 2 CLI regressions | `python-regressions.txt` |
| Real standalone System.Speech | Four successful fixtures, valid WAV | `tts-after.json` |
| Real worker watchdog/restart | Expected timeout/unavailable, successful explicit restart | `worker-live.json` |
| Real Django synthesis | Three successful authenticated native-question calls | `live-service.json` |
| Real Android playback | Full question/options heard and confirmed by the user | Section 1; `final-verification.json` |
| Main-app restart / account UI matrix | Three final restarts + seven separate live matrix checks passed | `startup-live.json`, `onboarding-live.json` |
| Canonical bank freshness | 21 Prakriti / 21 Vikriti / 11 Agni; unchanged version `9585f34d5dd8313123e203a19d1e6d8215f8b31e8f0f2a3fd6b7af669909124b` | Exporter `--check` |

Device instrumentation preceded the final one-line preservation of the public doctor route; the final JVM/build checks include that routing change. The onboarding logic did not change after its device suite. The isolated fresh-Welcome test assumes a fresh unauthenticated test package; after the live account matrix, that package is authenticated. Do not clear the main app or assert the fresh-install case against its existing session.

Reproduce model-free Python tests from the voice repository using its existing HTTP environment:

```powershell
& .\.venv\Scripts\python.exe -B -m unittest discover -s tests/service
```

From the main repository, build/test the normal localhost debug APK:

```powershell
.\gradlew.bat :app:assembleDebug :app:testDebugUnitTest -PagenticApiBaseUrl=http://127.0.0.1:8000/ --offline
& .\backend\.venv\Scripts\python.exe -B .\scripts\export_voice_manifest.py --check
```

The Django suite uses `scripts/voice_gateway_test_settings.py`, not the production database. Set `PYTHONPATH` to the main `scripts` and `backend` directories, `VEDAMRIT_SKIP_ENV_FILE=1`, and `DJANGO_SETTINGS_MODULE=voice_gateway_test_settings`, then run `backend/manage.py test apps.voice_gateway`. Preserve existing shell configuration when doing so.

Build the isolated device APKs with `:app:assembleDebug :app:assembleDebugAndroidTest -PstabilizationUiTest=true -PagenticApiBaseUrl=http://127.0.0.1:8000/ --offline`. Run only `OnboardingDeviceTest` and `AssessmentMethodSelectionTest` in its AndroidJUnitRunner after checking the isolated package/session. Do not run the full-assessment device script. Diagnostics requiring real System.Speech use the existing voice `.venv-1/Scripts/python.exe` with `scripts/validate_phase7_tts.py --output <metadata-path>` or `scripts/validate_phase7_workers.py`; they do not download models.

The delivered main APK is `output/voice-phase7/vedamrit-localhost-debug.apk`, SHA-256 `49dee570014a2aeca0fc3064921b21cf0e44348845a9f1d02793ae183402fbfb`. Its signing certificate matches the installed main app. No uninstall, app-data clear or database reset was used.

## 5. Local services and OnePlus verification

For the live checks, the existing Phase 6 PostgreSQL database, users, signing keys and patient JWT partitions were retained. A replacement private API ran on **127.0.0.1:8766**, while the existing development supervisor restarted only Django with that generated local target. The old 8765 process was temporarily retained to avoid resetting the database and provide rollback. This is a validation arrangement, not a production topology or an Android service address.

`scripts/run_phase7_service.py` must use the existing voice `.venv-1` interpreter (already contains psutil/httpx) and requires the **owned, running Phase 6 development instance**. It checks the isolated database/process markers and obtains credentials only from its local process environment. It refuses an occupied replacement port. Example, only while that prerequisite instance is already running:

```powershell
& D:\vedamrit-voice-assistant\.venv-1\Scripts\python.exe -B .\scripts\run_phase7_service.py
```

The HTTP parent uses the existing voice Python 3.11 `.venv`; speech workers use the validated Python 3.14 `.venv-1`. Four existing profiles are enabled: IndicConformer Hindi, Whisper English, MMS Hindi and System.Speech English. Offline flags remain set. Startup took 33.649 seconds; no weights were installed. Internal service credentials remain only in local environments. Neither an internal token nor a direct Python API URL was added to Android.

For a clean service startup, the existing `python -B -m voice_service` launcher still binds 127.0.0.1:8765. Supply the approved private `VOICE_SERVICE_TOKEN`, `VOICE_WORKER_PYTHON`, `VOICE_PROFILES`, request/startup timeouts and offline settings described in the Phase 3/6 reports. Configure Django's development-only gateway to that loopback target using the same token; keep existing database/JWT settings intact. Do not launch against an unspecified production database. A new run of the Phase 6 harness creates a new disposable database; it does not resume the existing test patient database/session.

While the temporary Phase 7 supervisor is active, creating `build/voice-phase7-current/stop` removes only its generated override, restarts the owned Django and stops its replacement API. The old 8765 process may still have the old adapter loaded: a clean restart with the updated source is needed for its TTS fix. The Phase 6 supervisor has its own `build/voice-phase6-current/stop` for ending that owned development run. Neither mechanism clears installed app data. Retain development run directories if preserving the synthetic database for later authorized work.

**Final status on 30 October:** no OnePlus was connected (`adb devices -l` empty) and no listeners were present on 8000, 8765 or 8766. Earlier live passes above remain recorded evidence; services/device availability was not assumed after the session interruption. No database or app data was deleted during this final check. Restarting the stopped development database safely requires its retained run configuration; do not silently replace it with a fresh harness run.

When the approved local runtime is running and the OnePlus is reconnected/unlocked:

1. Check the device identity and `adb reverse tcp:8000 tcp:8000`. Do not reverse or expose inference ports.
2. Open the existing main app. Force-stop/reopen: a completed, valid session should reach Home. Logout and sign back into that same test account: completed consent/profile should not reappear.
3. A separate new synthetic account should complete its own onboarding once. Switching back must restore the original account's own greeting and progress. Do not enter real patient information or clear either account's data.
4. Home → Dosha Test → Voice Based Assessment → **Play English question**. Listen for the prompt and all options, then repeat playback. Recording/confirmation and completing all 53 questions are unnecessary for these fixes.
5. Hindi input remains supported; Hindi clinical question playback remains disabled pending reviewed translations. No Hindi question text was invented.

## 6. Remaining limits

System.Speech remains Windows-specific and depends on installed .NET Framework compiler/assembly, a writable private cache and an installed English voice under the actual service account. Missing prerequisites return unavailable; nothing is downloaded or silently substituted. Production service-account/antivirus policy qualification remains a deployment task. The fixed helper was validated on this host without changing Defender configuration.

This phase did not benchmark broad speech accuracy, concurrent load, all locales or all 53 audible questions. It tested the longest native English question, representative short/repeated cases and real phone playback. Import safety/model-free regressions are separate from the explicitly identified real TTS tests. No new ASR qualification or full patient assessment is claimed. No subsequent phase was started.
