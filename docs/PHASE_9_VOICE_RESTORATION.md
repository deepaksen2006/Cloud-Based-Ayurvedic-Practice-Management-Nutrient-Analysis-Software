# Phase 9 prerequisite: restore local voice processing

Validated 30 October 2026 (Asia/Calcutta). Scope is the reported “Voice processing is unavailable” failure only. No shared-assessment/state/scoring implementation or subsequent Phase 9 work was started.

Read the Phase 3, 4, 6 and 7 reports, current service/gateway implementations and the integration plan's Phase 9 section. No separate Phase 9 implementation report existed when this repair began. That older roadmap section describes future shared native state work; it is not assumed implemented by this repair.

## Root cause

The OnePlus uses the normal Django development instance on port 8000, through the existing debug LAN connection override. A separate Phase 8 isolated Django instance was also running on computer loopback. Only that earlier test instance had voice configured.

The active normal Django instance had:

- `VOICE_GATEWAY_ENABLED=false` through the default setting.
- No configured internal service token or voice context signing key.
- The correct default private service URL, `http://127.0.0.1:8765`.

A new dedicated synthetic account authenticated through normal registration/login and received **503 `voice_disabled`** from `/api/voice/capabilities/`, reproducing the actual gateway failure. Android intentionally maps gateway availability errors to its generic message.

The private Python service was **already running**, not stopped. Its health returned 200; authenticated capabilities returned 200 and ready profiles; unauthenticated capabilities returned 401. Whisper English, IndicConformer Hindi, MMS Hindi and Windows System.Speech English were ready. Missing active Django configuration was the failure, not a model download, microphone, database migration, Defender block or scoring issue.

## Repair and process handling

Configured voice only in the existing, Git-ignored **local** `backend/.env`:

```text
VOICE_GATEWAY_ENABLED=true
VOICE_SERVICE_URL=http://127.0.0.1:8765
VOICE_SERVICE_TOKEN=<private existing service credential, never shown here>
VOICE_CONTEXT_SIGNING_KEY=<independent private local signing key>
VOICE_PROFILES=indicconformer_hi,whisper_en,mms_hi,system_speech_en
VOICE_WORKER_PYTHON=D:/vedamrit-voice-assistant/.venv-1/Scripts/python.exe
VOICE_REQUEST_TIMEOUT=20
VOICE_STARTUP_TIMEOUT=120
VOICE_SERVICE_TIMEOUT=25
```

The service credential was matched to the already running private service and is never sent to Android. The context key is separate from both that credential and the existing Django JWT key. Actual values were not printed, placed in command arguments, committed, or included in reports.

Restarted only the normal Django development process, retaining its existing database configuration, JWT key, allowed hosts and bind address. All non-voice `.env` settings were checked unchanged. The inference API and its four ready workers were reused; **no duplicate model processes were started**. The Phase 8 isolated database/server was not substituted for the app's database.

No Django/Python inference/Android application source fix was necessary. No authentication check, release setting, Windows Defender configuration, model weight, dependency or assessment content was changed. No APK installation or app-data clearing was performed in this repair.

## Services and health results

| Service/check | Actual result |
| --- | --- |
| Normal Django development instance | Restarted on its existing `0.0.0.0:8000` binding; same database and JWT key |
| Private inference API | Reused existing listener on **127.0.0.1:8765**, never exposed to Android/LAN |
| `GET /api/v1/health` | 200, live |
| `GET /api/v1/capabilities`, no internal token | 401, authentication retained |
| `GET /api/v1/capabilities`, configured internal token | 200, ready |
| Django `/api/voice/capabilities/`, synthetic patient JWT, before | 503 `voice_disabled` |
| Same authenticated Django capability request after restart | 200; English/Hindi ASR and TTS profiles ready |
| Whisper Hindi fallback / Ollama inference profiles | Disabled, unchanged; no silent substitution or LLM answer selection |

Evidence under `output/voice-phase9/`: `django-config-before.json`, `private-service-before.json`, `gateway-before.json`, `gateway-restored.json`.

## Real-model checks through the repaired gateway

These probes used a dedicated synthetic account, existing local models and audio generated in memory by the existing TTS adapters. They are **not physical microphone tests**. Fixture resampling to 16 kHz occurred only in the diagnostic script; Android's recorder was unchanged. No diagnostic WAV was saved.

| Check | Actual result |
| --- | --- |
| English System.Speech fixture WAV | 200; valid 22,050 Hz WAV |
| English Whisper via Django | 200; requested fixture matched; transcription 0.6511 s |
| English deterministic interpretation | Canonical **B**, requires confirmation; 0.0715 s |
| Native English question + options synthesis via Django | 200; valid WAV, 15.635 s audio; synthesis request 0.7899 s |
| Hindi MMS fixture WAV | 200; valid 16,000 Hz WAV |
| Hindi IndicConformer via Django | 200; transcription 0.8223 s |
| Synthetic Hindi fixture interpretation | No candidate; transcript did not exactly match fixture. Kept unaccepted, not forced to B |
| Hindi clinical question playback | 422, reviewed-translation gate preserved |

Evidence: `real-models.json`. The Hindi synthetic accuracy miss is retained as a limitation, not hidden by another model or a forced answer. These isolated warm-request timings are not latency percentiles or a speech-accuracy benchmark.

## Actual OnePlus checks

Device: connected OnePlus CPH2619, serial `6dea27cd`; existing installed main app and JWT session. No test script entered or confirmed an answer.

1. Cleared the stale visible error with Retry and selected English input.
2. The first requested speech attempt reached transcription and interpretation successfully; by inspection one answer was already confirmed and its review text had cleared. That saved answer was preserved, not reset.
3. A subsequent live English recording of “I choose option two” displayed the requested transcript and the current question's canonical **B** proposal. The label was checked against the actual gateway manifest: Prakriti question **2**. Progress remained **1 of 53**, and Confirm was not tapped.
4. Played the actual English question through Android → Django → System.Speech → Android playback. Django returned 200 (790,240 WAV bytes). The user explicitly confirmed hearing the **complete question and options**.
5. The user selected Hindi and recorded the requested short choice. The phone displayed Devanagari transcription and a canonical **B** proposal for the same question. The Hindi-mode notice and disabled Hindi question playback were verified. The Hindi transcript was not a verbatim match of the requested wording, so no exact-transcript claim is made; deterministic interpretation still returned the valid option. Progress remained **1 of 53** and the proposal remained unconfirmed.

Evidence: `oneplus-english.json`, `oneplus-hindi.json` and status-only development request logs under `build/voice-repair-current/django.log`. Recordings and unexpected transcript text were not exported. English/Hindi physical-device speech processing and English question playback are restored; no full assessment or scoring run was performed here.

## Regression and launcher checks

| Validation | Result |
| --- | --- |
| Django gateway regressions | **37 passed**, 2.330 s, isolated test settings/database, mocked inference |
| Actual Phase 3 wire-contract regression | **1 passed**, 1.478 s, model-free socket fixture |
| Python voice-service regressions | **79 passed**, 4.958 s; model-free/mocked tests |
| New local launcher tests | **5 passed**, 0.111 s; import isolation, authenticated reuse, unavailable occupied-port refusal, offline child environment without backend credentials, production-settings refusal |
| Launcher against existing real service | Authenticated ready service reused; no workers started |

The gateway/contract counts total 38; launcher tests are separate. Physical results above are additional checks, not added to automated unit-test counts. No Android application code changed, so this repair did not repeat the previous unrelated Android build/test suite or claim its earlier results as new tests.

## Files and local artifacts

Created:

```text
scripts/run_local_voice_service.py
scripts/validate_local_voice_service.py
scripts/test_local_voice_launcher.py
docs/PHASE_9_VOICE_RESTORATION.md
```

Local-only configuration changed: `backend/.env`, confirmed ignored and untracked. Evidence is under `output/voice-phase9/`. A restricted directory under `build/voice-repair-current/` holds the new synthetic account's login fixture and ordinary Django development logs. Credentials are not in report artifacts. Existing unrelated working-tree changes remain intact. No Python voice-assistant implementation or protected backup directory was touched.

## Starting the local runtime later

From `D:/VedAmrit`, use the main backend's existing interpreter for the launcher, which reads the ignored local voice configuration:

```powershell
& .\backend\.venv\Scripts\python.exe -B .\scripts\run_local_voice_service.py
```

If the configured service already authenticates and all requested profiles are ready, the launcher prints that it reused it and exits. If port 8765 is free, it starts the existing **voice `.venv` Python 3.11** HTTP process with the configured **`.venv-1` Python 3.14** workers, offline flags and existing cache paths. Django/PostgreSQL/context credentials are not forwarded to the inference child. It installs/downloads nothing. An occupied but unauthenticated/unready service is reported, not killed or silently replaced. Keep a newly started foreground service running.

Then start Django using its existing normal local database/configuration; do not start a fresh Phase 6 test harness to fix this app:

```powershell
Set-Location D:\VedAmrit\backend
& .\.venv\Scripts\python.exe -B manage.py runserver --noreload 0.0.0.0:8000
```

Do not launch a duplicate Django process while the repaired normal server is running. The current repaired process was started hidden using the same command; its launch PID metadata is in `build/voice-repair-current/django-launch.json`. Restart Django after local voice configuration changes. Keep the inference API on loopback; never put its token in the Android build or reverse its port to the phone.

The app still uses the previously repaired debug LAN connection override described in `LOCAL_ANDROID_CONNECTION_FIX.md`. Its API identity/patient partitions were not changed. A disconnected USB link or changed computer LAN address is a separate connectivity issue from a disabled Django gateway.

The existing voice service is currently owned by the earlier local supervisor. Stopping that supervisor will stop its inference workers; the new standalone launcher can then restart the same private service using the persistent local configuration. Do not delete either development database or clear phone data to restart voice.

## Remaining limits and stop point

The MMS-generated synthetic Hindi fixture did not produce an accepted answer, although real human Hindi input did. Broader speech accuracy/noise evaluation is still needed. Hindi clinical question audio remains disabled until translations are reviewed. A timed-out model worker still requires explicit service restart under the established watchdog policy; retries do not download or reload arbitrary models.

Voice processing is restored on the OnePlus. No further Phase 9 state/scoring work was started.
