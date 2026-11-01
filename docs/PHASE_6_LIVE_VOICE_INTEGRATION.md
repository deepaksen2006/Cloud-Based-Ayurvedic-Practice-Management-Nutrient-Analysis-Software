# Phase 6 — live OnePlus voice integration validation

Validated 29 October 2026 (Asia/Calcutta). Scope: the latest Phase 6 request, using the implemented synchronous Phase 3/4 contracts and Phase 5 Android client. The older roadmap's job protocol is not implemented or assumed. Read the integration plan and Phase 3, 4 and 5 reports and inspected the actual implementations before execution.

**Outcome:** real phone microphone → authenticated Django → English Whisper / Hindi IndicConformer → deterministic interpretation → explicit confirmation → native Android draft succeeded. The reported “Voice processing is unavailable” failure was traced to, and fixed in, Django's JSON media-type check. This is a successful local speech-input integration test with the limitations below, not a production release approval or a broad speech-accuracy qualification.

## Changed files

| File | Change |
| --- | --- |
| `backend/apps/voice_gateway/views.py` | Accept the parsed JSON media type rather than comparing DRF's entire raw Content-Type header. |
| `backend/apps/voice_gateway/tests.py` | Regression for actual Android `application/json; charset=UTF-8` on context, interpretation and synthesis; continue rejecting text/plain. |
| `app/src/test/java/com/example/vedaahar/voice/VoiceGatewayHttpTest.kt` | Assert the actual Gson JSON header on context and interpretation requests. No Android runtime/UI code changed in Phase 6. |
| `D:/vedamrit-voice-assistant/voice_service/assessment/interpreter.py` | Narrow full-utterance Hindi choice grammar and Hindi danda punctuation normalization. Retains canonical IDs, negation rejection, ambiguity and explicit confirmation. |
| `D:/vedamrit-voice-assistant/tests/service/test_interpreter.py` | Two regressions for explicit Hindi sentences, punctuation, incidental numbers, negation and ambiguity. |
| `scripts/run_voice_phase6.py` | Explicit development-only harness for a new disposable PostgreSQL cluster, real service/Django startup, authenticated synthetic accounts, in-memory synthetic model checks, body-free timing metadata and cleanup. |
| `scripts/drive_voice_phase6.py` | Explicit ADB UI actions, normal synthetic-account login/profile setup, transcript comparisons in RAM and inspection limited to the known synthetic draft partitions. |
| `docs/PHASE_6_LIVE_VOICE_INTEGRATION.md` | This report. |

Artifacts are under `output/voice-phase6/`; disposable run data/logs are under `build/voice-phase6-*`. No scoring formula, question bank, database model/migration, doctor-approval rule, existing Python CLI, environment/package/model weights or production environment file was changed. The protected backup was never accessed.

Final scoped SHA-256 preservation audit: 476 of 480 pre-existing main-project source/configuration/documentation files are byte-identical. Three intentional differences are the Django view/test and Android HTTP test above. The active integration plan's hash also changed during the session without an edit from this task; that separate change was left intact. In the voice repository, 95 of 97 inventoried files are identical; only the interpreter and its tests changed. Scoring engines remain identical. Details: `output/voice-phase6/preservation.json`.

## Runtime and local service setup

| Component | Actual runtime / result |
| --- | --- |
| Voice HTTP parent | Existing voice `.venv`, Python 3.11.9; FastAPI 0.148.0, Uvicorn 0.54.0, Ollama SDK 0.6.3. |
| Speech workers | Existing voice `.venv-1`, Python 3.14.3; NumPy 2.5.4, Torch 2.14.1 CPU, torchaudio 2.11.0 CPU, Transformers 5.20.1, faster-whisper 1.2.1, CTranslate2 4.8.3, ONNX Runtime 1.31.0. Existing caches only; offline flags enforced. |
| Django | Existing main `backend/.venv`, Python 3.13.14; Django 5.1.4, DRF 3.15.2, SimpleJWT 5.3.1, psycopg2-binary 2.9.10. |
| PostgreSQL | Existing PostgreSQL 18.6 binaries. The normal Windows PostgreSQL service was already running and `pg_isready` succeeded on 5432. Tests use a newly initialized loopback cluster on a different ephemeral port; no SQL/migrations were run against the existing patient database. |
| Hindi input | `ai4bharat/indic-conformer-600m-multilingual`, retained Hindi/RNNT adapter; ready and performed real physical-device transcription. |
| English input | faster-whisper `base.en`, existing CPU/int8 options; ready and performed real physical-device transcription. |
| Hindi TTS | Existing cached `facebook/mms-tts-hin`; warmed and generated real in-memory synthetic-fixture WAV. Clinical question playback remains disabled. |
| English TTS | Existing Windows System.Speech; short warmup/fixture synthesis succeeded. Long question playback hit the Defender blocker below. |
| Hindi Whisper fallback | Existing `medium` cache remains available but disabled. No silent fallback/substitution was used. |
| Ollama | Existing localhost server 0.40.12; inventory includes `gemma3:4b` (`68ceab7e468a`), qwen2.5:3b, vedamrit-hindi, qwen3:4b and qwen3:1.7b. This phase checked connectivity/inventory, not a new generation benchmark. Ollama was deliberately disabled in the inference profile list: the actual answer endpoint is deterministic and does not need LLM answer selection. |

All four selected speech profiles warmed. Final integrated run startup took **61.750 seconds**, including sequential initialization/warmup. A later sampled API-process-tree resident working set was **2,814.4 MiB**; this is not a peak, load test or total-host measurement and excludes Ollama. Detailed sample: `output/voice-phase6/memory-sample.json`.

Start from a PowerShell in `D:/VedAmrit`:

```powershell
& .\backend\.venv\Scripts\python.exe -B .\scripts\run_voice_phase6.py
```

The harness refuses occupied API ports; initializes its own PostgreSQL cluster/database; applies existing migrations there; and launches:

```powershell
# Child working directory: D:/vedamrit-voice-assistant
& .\.venv\Scripts\python.exe -B -m voice_service

# Separate child working directory: D:/VedAmrit/backend
& .\.venv\Scripts\python.exe -B manage.py runserver --noreload 127.0.0.1:8000
```

Do not run those child commands without their required local environment. The harness supplies it without writing actual secrets to a source/environment file:

| Setting | Local value / handling |
| --- | --- |
| `VOICE_SERVICE_TOKEN` | Fresh random private credential, shared only through local child environments; never Android, a URL or the report. |
| `VOICE_WORKER_PYTHON` | `D:/vedamrit-voice-assistant/.venv-1/Scripts/python.exe` |
| `VOICE_PROFILES` | `indicconformer_hi,whisper_en,mms_hi,system_speech_en` |
| `VOICE_REQUEST_TIMEOUT` / `VOICE_STARTUP_TIMEOUT` | 20 / 120 seconds |
| Offline flags | `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, telemetry off; no downloads. |
| `VOICE_GATEWAY_ENABLED` | `true` in the owned development process only. |
| `VOICE_SERVICE_URL` | `http://127.0.0.1:8765` — not an Android address. |
| `VOICE_CONTEXT_SIGNING_KEY`, `DJANGO_SECRET_KEY` | Independent fresh random secrets in process environment. |
| `VOICE_SERVICE_TIMEOUT` | 25 seconds |
| Django isolation | `VEDAMRIT_SKIP_ENV_FILE=1`, generated `phase6_settings`, DEBUG false, literal loopback binding, fresh PostgreSQL DB/port/password; local email backend, booking disabled, no live geocoding credential. |

`build/voice-phase6-current/path.txt` points to the owned run. Its access-restricted `device-login.json` holds only two synthetic test-patient login credentials, not internal service tokens/JWTs. They were submitted through the normal app login screen. Synthetic profiles were initialized through the existing JWT-protected profile API. No real medical information was entered.

The final reproducible harness also reserves a fresh synthetic user-ID range, checking earlier run reports, so a later fresh DB at the same localhost origin does not reuse the original 1/2 fixture IDs and inherit their phone preference partitions. It removes backend credentials from the inference child's environment and verifies a development-run marker before fixture registration. These are harness safeguards; they do not change production identity or question ownership.

Those final launcher-only guard additions were syntax-checked/reviewed after the already-running live session started; a fresh full launcher run with those additions was not used to inflate the inference/device results reported here.

To stop the owned services and disposable cluster:

```powershell
New-Item -ItemType File -Path D:\VedAmrit\build\voice-phase6-current\stop -Force
```

Cleanup removes temporary bootstrap/login credential files and stops only owned process trees/cluster. It does not reset the normal PostgreSQL service, delete existing patient records, clear the installed app or recursively delete directories. Initial failed probe runs were stopped this way. The validated final local services are intentionally left running for continued use of the installed localhost debug build; this is not a production deployment.

## OnePlus and installation

Device: OnePlus **CPH2619**, serial `6dea27cd`, Android API 35, connected over USB. The main installed package was `com.vedamrit`, initially last updated `2026-10-29 09:36:53`.

The user explicitly approved **updating the installed main app without clearing data**. Before `adb install -r`, the existing APK was copied as `output/voice-phase6/installed-before.apk` (application code only). Both APKs had the same signing certificate SHA-256:

```text
4fafc748ee0df15e27499a6043974168d88b3be2e4630d9ba72c9ad5f62d0d66
```

Build/install/configuration actually used:

```powershell
.\gradlew.bat :app:assembleDebug :app:testDebugUnitTest -PagenticApiBaseUrl=http://127.0.0.1:8000/ --offline --console=plain
adb -s 6dea27cd install -r output/voice-phase6/vedamrit-localhost-debug.apk
adb -s 6dea27cd reverse tcp:8000 tcp:8000
adb -s 6dea27cd shell am start -n com.vedamrit/com.example.vedaahar.MainActivity
```

APK SHA-256: `9fe404c9b45846349216553ece5c578696dc67b93b5a3f87f40945a2c2f4e53a`. This uses the existing debug Gradle API override; `local.properties` was not rewritten. No internal service URL/credential was added to Android. No app data clearing/uninstall occurred.

ADB reverse disappeared during a later transport reset (observed transport ID changed); login then reported a connection error although both servers were still listening. Restoring **only** `tcp:8000` fixed this. Recheck `adb reverse --list` after USB/ADB reconnection. No inference-service port was reversed or exposed.

## Actual physical-device results

| Scenario | Observed result |
| --- | --- |
| Normal login / navigation | Dedicated test patient authenticated through existing login/JWT flow. Home → Dosha Test → Voice Assessment opened actual production Compose UI/client. |
| Initial English attempt | Failed before upload: context endpoint returned 415. No ASR execution was claimed for this failed attempt. |
| English after fix | Real physical microphone requests reached Whisper, then deterministic interpretation with HTTP 200. The human explicitly reported that the displayed transcript matched the requested English option-two phrase. No synthetic input was presented as this human test. |
| Hindi input | Human spoke the requested short Hindi option-two command. The displayed nine-character transcript was checked **in RAM** and exactly matched the test prompt. IndicConformer request and interpretation both returned 200. Current Prakriti question 5 proposed **canonical B**. |
| Explicit confirmation | Before Hindi Confirm, native draft/UI remained at four confirmed choices. The human tapped Confirm once; draft became five. Receipt of the ASR/interpretation response did not auto-advance. |
| Voice → text → voice | Existing text flow resumed at Prakriti question 6, `5/21 answered`; voice resumed the same native question/draft. |
| Retry | A manual unconfirmed candidate was selected, then Retry cleared the proposal. Stored draft remained five. |
| Type Instead | Selected the existing native B option for question 6, explicitly confirmed, and verified six saved choices. No ASR request or permission was needed for this fallback. |
| Back / active recording cancellation | Android AppOps showed real capture running. Back released it (reported capture duration 314 ms), returned to method selection and did not upload that cancelled clip. No capture remained active. |
| Patient isolation | Logged into the second synthetic patient through normal login. Its actual voice UI showed question 1 with **0/53**; the first patient's partition retained six answers. Foreign signed contexts also returned 404 through real Django/service validation. |
| Return / restoration | After switching back and relaunching, the first patient's actual voice UI showed **6/53**, Prakriti question 7. Confirmed progress survived process termination and account round trip. Existing onboarding had to be completed again; see limitation below. |

The final first-patient draft contains native choices `1:B, 2:C, 3:B, 4:B, 5:B, 6:B`; the second patient's draft is empty. These are synthetic assessment fixtures, not a claim that every exploratory English utterance was identical or recognized perfectly. The human exercised additional English choices while testing. No accuracy percentage is inferred from this session.

No human audio, transcript file, UI XML file or human-transcript screenshot was saved. UI XML was read through `/dev/tty`; transcript comparison discarded the text and emitted only match/length/candidate metadata. Confirmed canonical choices persist through the existing authorized Android stores. Evidence summary: `output/voice-phase6/device-evidence.json`.

## Request timings and real-model versus synthetic boundaries

The development-only timing middleware records method, fixed API path, status, client category, correlation UUID and elapsed time. It records no body, audio, transcript, Authorization header, context token or patient identifier.

| Android-initiated live operation | Context | Transcription including inference | Interpretation | Sum of measured Django stages |
| --- | --- | --- | --- | --- |
| First successful English turn | 0.0365 s | 0.5553 s | 0.1613 s | 0.7531 s; initial manifest additionally 0.0370 s |
| Subsequent English turn | 0.0391 s | 0.5818 s | 0.0475 s | 0.6684 s |
| Human Hindi turn | 0.0489 s | 6.4363 s | 0.2754 s | 6.7606 s |

These measure real Android-triggered gateway → model → gateway work, not total tap-to-render time or human speaking duration. USB/client scheduling/UI overhead was not separately instrumented. They are individual observations, not p50/p95 benchmarks.

Separate PC-side **synthetic** checks used actual System.Speech/MMS WAV in memory, explicit test-fixture resampling to 16 kHz, real model transcription and Django interpretation. In the final run, English matched the fixture and proposed B with confirmation. The Hindi synthesized fixture produced a differing recognition and correctly remained `no_match`, with no candidate; it is an accuracy miss, not a passed interpretation. The earlier exact Hindi full-sentence recognition exposed the grammar gap fixed below. The successful short **human** Hindi test is separate evidence, not a reclassification of that synthetic miss.

## Failures diagnosed and minimal fixes

1. **Django JSON Content-Type mismatch (fixed).** Android/Gson sends `application/json; charset=UTF-8`. DRF exposes that full value, while the gateway compared it to bare `application/json` and returned 415 on context creation. Using Django's already-parsed media type accepts legal JSON parameters without weakening JWT, context, body/schema or ownership checks. A Django regression covers context/interpretation/synthesis with that header and rejects text/plain. The Android HTTP test now asserts the actual header. Live phone transcription passed after the fix; no replacement Android APK was required for it.
2. **Hindi full-sentence choice grammar (fixed).** Actual IndicConformer correctly recognized the known full-sentence synthetic prompt, but the old parser accepted only short Hindi forms. Added a fully anchored choice-verb grammar with canonical ordinal resolution and danda normalization. Negated/corrective/incidental-number sentences remain unselected; multi-choice phrases remain ambiguous. No question, score, LLM authority or ASR model was changed. Later synthesized-fixture recognition variation still legitimately returns no_match; the parser does not guess to force a pass.
3. **Windows English long-question TTS (unresolved host-security blocker).** Short System.Speech warmup/option-command WAV succeeded, but a full native question request returned 503. A direct adapter diagnostic raised Windows access-denied; Defender Operational events 1116/1117 identified its encoded PowerShell command as `!#SLF:CMD_HSTR:General.ML.B`. No Defender setting/exclusion was changed, blocked command retried indefinitely, or TTS technology substituted. Host-security review of this legitimate TTS execution is required before long English question playback is qualified. It remains visibly fallible, not a successful playback test.
4. **USB networking (restored).** ADB reverse was absent following a transport reset; services were healthy. Reapplied the Django reverse mapping. No firewall/public binding change was made.
5. **Existing onboarding restoration limitation (documented, not expanded into an auth rewrite).** `AppNavigation` initializes `OnboardingState()` with false completion flags on process creation and its restoration callback persists those defaults. Thus successful JWT refresh still reopens consent/profile. The native six-answer draft survived and resumed correctly after onboarding. Seamless process-start navigation is not a passed check; phase 6 did not change this pre-existing code or reuse another patient's consent.

## Regression and automated checks

| Check | Actual final result | Boundary |
| --- | --- | --- |
| Android debug APK | Build passed offline | Main localhost debug package installed only after explicit user approval/certificate check. |
| Full Android JVM suite | **258 passed**, zero failures/errors/skips, 35 suites | Includes 32 existing voice tests and **24 existing native scoring tests** (14 Prakriti, 5 Vikriti, 5 Agni). These are subsets, not extra totals. Gateway HTTP tests use MockWebServer. |
| Django gateway / assessment regressions | **103 run: 101 passed, 2 skipped**, zero failures/errors, 6.049 s | Explicit module labels, isolated SQLite test settings. Includes mocked upstream cases and a real model-free Phase 3 HTTP contract test. The skips are existing opt-in real-agent/RAG smoke tests. |
| Python service suite after parser fix | **77 passed**, 3.812 s | Existing Python 3.11 API environment. Includes import-side-effect audit, parser/negation/ambiguity, mocked inference/WAV/API and model-free process tests. No model loading/download by discovery. |
| OnePlus regression instrumentation | **7 passed**, zero failures/skips, 22.839 s | Three selected voice cases plus four method-navigation cases, existing separate `com.vedamrit.voicetest` UID. Does not overwrite/use main-patient preferences. |
| Native all-53 device check | Passed within those seven | Synthetic owner-scoped store bridge supplies actual native IDs, compares saved results with existing Kotlin scorers and checks outbox staging/isolation. This is not a 53-question human-spoken completion or live final-result synchronization claim. |
| Physical recorder regression | Passed within those seven | Actual 16 kHz mono PCM16 capture, cancellation and reacquisition; WAV remains in RAM. |
| Native bank export freshness | Passed | Still 21 + 21 + 11 questions and bank `9585f34d5dd8313123e203a19d1e6d8215f8b31e8f0f2a3fd6b7af669909124b`. No competing bank or scoring engine. |

The first package-only Django discovery invocation encountered the already documented namespace-package discovery error before tests ran; explicit module labels passed. ADB harness attempts on the wrong/locked screen and before a normal Logout confirmation were corrected; they are not counted as passed application tests. The final human tests, seven instrumentation tests and regression counts above are kept distinct.

Regression commands:

```powershell
.\gradlew.bat :app:testDebugUnitTest -PagenticApiBaseUrl=http://127.0.0.1:8000/ --offline --console=plain

$env:VEDAMRIT_SKIP_ENV_FILE='1'
$env:DJANGO_SETTINGS_MODULE='voice_gateway_test_settings'
$env:PYTHONPATH='D:/VedAmrit/scripts;D:/VedAmrit/backend;D:/vedamrit-voice-assistant'
& .\backend\.venv\Scripts\python.exe -B backend/manage.py test apps.voice_gateway.tests apps.voice_gateway.test_phase3_contract apps.agentic_reports.test_assessment_sync apps.agentic_reports.tests apps.agentic_reports.test_draft_generation --noinput --verbosity=1

# In a separate shell, from D:/vedamrit-voice-assistant:
& .\.venv\Scripts\python.exe -B -m unittest discover -s tests/service -t .
```

Evidence: `output/voice-phase6/unit-results.json`, `android-regressions.txt`, `django-regressions.txt`, `device-regressions.txt`, `memory-sample.json`, `device-evidence.json`; safe capability/timing summaries in `live-service-results.json` and `request-timings.jsonl`. No internal credentials are included.

## Remaining scope and operating state

* Both requested speech-input technologies were exercised on the actual phone with human participation. One session/two languages do not qualify accents, noise, clinical phrasing, sustained load or speech accuracy generally.
* Long English question playback remains blocked by host security. Hindi clinical playback remains intentionally disabled until reviewed translations exist; no translations were invented. Short real Hindi/English WAV synthesis was exercised only as a synthetic fixture.
* Ollama is available but this Android assessment answer route does not invoke it. No Dosha result is selected/calculated by Python or an LLM.
* Confirmed partial progress is local Android state by the implemented contract. The real human flow reached six choices, not a complete synchronized 53-question assessment. Scoring/store/outbox parity was separately checked automatically on all 53 native IDs; no real final assessment POST, agentic plan or doctor approval was triggered.
* JWT refresh and draft restoration succeeded, with the onboarding navigation caveat above. Process restart deliberately discards unconfirmed attempts/language selection. Account switching was validated using two synthetic accounts and relaunch, not another person's existing account.
* Local services remain private and running for the installed localhost debug build. After stopping them, voice availability errors are expected; restart the harness and reapply ADB reverse for another isolated session. A fresh harness creates fresh accounts rather than restoring a stopped run's patient database/session. No production configuration was enabled.
* No Phase 7 or subsequent integration work was begun.
