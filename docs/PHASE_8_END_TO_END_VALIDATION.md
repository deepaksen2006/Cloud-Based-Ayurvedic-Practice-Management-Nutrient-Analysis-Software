# Phase 8: end-to-end assessment validation

Validated 30 October 2026 (Asia/Calcutta). Read the integration plan and Phase 6/7 reports and inspected the implemented Android, Django and Python contracts before running this validation. The user's Phase 8 scope governs this report; earlier roadmap phase labels are not treated as implemented protocols.

## Outcome and qualification

**One complete 53-question mixed-input workflow was verified on the connected OnePlus:** confirmed answers → existing Kotlin scoring → real PostgreSQL/Django synchronization → Android-triggered agentic plan generation → personalized draft PDF in Downloads/VedAmrit → user-confirmed PDF opening. Restart recovery, account isolation, Retry, Type Instead, recording cancellation and network recovery were exercised.

This was **2 real microphone answers (English and Hindi), followed by 51 Type Instead confirmations through the real Compose screen**. It is not a claim that 53 different spoken answers were acoustically validated. Separate simulated confirmation/scoring runs and real HTTP interpretation checks covered all 53 canonical questions. No production release, clinical correctness, doctor approval, broad speech-accuracy or concurrent-load qualification is claimed.

One existing normalization issue was identified: completing onboarding changes an API-created profile's gender from `Male` to `male`, invalidating an earlier plan's profile version even though the meaning is unchanged. The stale-plan gate correctly withheld the contrast patient's older plan. The primary phone patient's plan was generated after onboarding and restored successfully. Details and required follow-up are below; no application fix was applied in this validation phase.

## Test matrix

| Stage | Mode and actual result | Evidence under `output/voice-phase8/` |
| --- | --- | --- |
| Android debug build | Successful, existing dependencies, offline Gradle | `android-regressions.txt` |
| Android JVM regression suite | **270 passed**, 0 failures/errors/skips, including two new parity tests | `jvm-summary.json` |
| Python voice service regressions | **79 passed**, model-free/mocked API, adapters, worker/import isolation and CLI checks | `python-regressions.txt` |
| Django gateway/auth/assessment/draft tests | **122 run: 119 passed, 3 skipped**, 0 failures | `django-regressions.txt` |
| Agent engine unittest suite | **51 passed**; existing unit-test fixtures/mocks, not 51 live generations | `agent-engine-regressions.txt` |
| Canonical bank freshness | 21 Prakriti + 21 Vikriti + 11 Agni; exporter check passed | Bank version below |
| Complete simulated voice confirmation/scoring | Five runs × 53 questions: four rotating-option patterns plus the dedicated live fixture; real ViewModel confirmation/native engines, mocked recorder/recognition | `kotlin-parity.json`; new JVM tests |
| Full-bank gateway interpretation | **53/53** canonical questions, real authenticated HTTP/private deterministic interpreter; 27 English/26 Hindi supplied synthetic transcripts, no ASR in this sweep | `gateway-53.json` |
| Real OnePlus speech | English Whisper and Hindi IndicConformer returned requested phrases; zero progress until explicit confirmation | `phone-en.json`, `phone-hi.json`, `android-voice-timings.json` |
| Complete phone assessment | **1 device test passed**, 35.532 s: resumed 2 spoken confirmations, used visible Type Instead/Confirm controls for remaining 51, asserted native results against text equivalents | `full-device-assessment.txt`, `phone-assessment.json` |
| Focused Android storage/isolation/PDF instrumentation | **17 passed**, 2.392 s: assessment patient stores, private PDF store and public Downloads export, using isolated synthetic fixtures | `device-regressions.txt` |
| Physical restart | Partial two-answer draft restored at question 3; completed results also survived restart | `phone-restart.json`, `phone-accounts.json` |
| Real network failure/recovery and cancellation | Error surfaced without lost answers; reverse restored; synthesis recovered; Retry cancelled playback; leaving recording caused no upload or answer change | `phone-resilience.json` |
| Android → Django assessment sync | Exact native canonical objects persisted as assessment #2; version-bound plan uses that record | `final-plan.json`, `phone-assessment.json` |
| Live sync idempotency | New contrast account: first POST 201, retry 200, same ID, one record | `contrast-plan.json` |
| Real agentic generation | Android Generate produced plan #2; separate contrast API generation produced plan #1; neither engine call mocked | `phone-generation.json`, both plan reports/payloads |
| Personalization | Seven days, 28 meals and three lifestyle recommendations; different profile targets/portions/meals and goal-specific reasons | `personalization.json` |
| PDF download/content/rendering | Actual phone file exists, 56,070 bytes, nine pages; matches verified HTTP PDF hash; all pages rendered and visually inspected | `phone-pdf.json`, `phone-downloaded-draft.pdf`, `phone-pdf-contact.png` |
| Physical PDF opening | User explicitly replied **“pdf opens correctly”** after being asked to verify patient name, plan #2 and draft warning | `phone-pdf.json`; conversation confirmation |
| Doctor-review boundary | PENDING; draft warnings remain; unapproved final-report GET returns 409; other patient plan GET returns 404 | Both plan reports |
| Account switch/restoration | Contrast restored its own assessment #1 without inheriting primary PDF reference; stale contrast plan withheld; return restored primary assessment/plan #2 and PDF reference | `phone-accounts.json` |
| Preservation | 502/502 inventoried existing main files and 95/95 voice files unchanged; earlier test patients' clinical phone files byte-identical | `preservation.json`, `earlier-patients-before.json`, `earlier-patients-after.json` |

The two device runs total **18 passing instrumentation tests**. The ad hoc physical microphone/network/account checks are additional observations, not added to the JUnit test count. All three skipped Django tests are opt-in real graph smokes, including one PDF smoke. Separate live PostgreSQL/generation/PDF checks above do not turn those skips into passes. The initial namespace-package discovery invocation failed before test execution; rerunning the explicit test modules produced the reported 122-test result.

## Canonical assessment and scoring parity

The unchanged bank version is:

```text
9585f34d5dd8313123e203a19d1e6d8215f8b31e8f0f2a3fd6b7af669909124b
```

`NativeVoiceQuestions` adapts the existing Kotlin banks. The gateway sweep resolved every actual component/question ID and mapped an explicit numbered answer to that question's canonical option ID. Agni question 8 retains exactly three options. Negation (`not option two`), incidental numbers (`I slept for two hours`) and ambiguous choices (`one or two`) returned no option. A context belonging to another JWT account returned 404, and unauthenticated manifest access returned 401. Every successful candidate required confirmation.

The new JVM tests drove the actual `VoiceAssessmentViewModel` through recognition/review/confirm for all 53 questions in five scenarios. They checked that progress did not advance before confirmation and compared the resulting maps and complete native scoring results with equivalent text answer maps. Recognition/audio were explicitly mocked. No test introduced scoring formulas or another question bank.

For the real phone fixture, all Prakriti answers were canonical B, all Vikriti answers `not_at_all`, and all Agni answers `samagni`. The phone instrumentation used the actual `AndroidVoiceProgress`/patient stores and compared complete stored result objects with the existing text-path functions, allowing only generated completion timestamps to differ:

| Component | Existing Kotlin result for synthetic fixture |
| --- | --- |
| Prakriti, 21 answers | Vata 0, Pitta 21, Kapha 0; Pitta 100%; type Pitta |
| Vikriti, 21 answers | Vata/Pitta/Kapha scores 7 each; Low severities; existing engine's tie result Kapha |
| Agni, 11 answers | Samagni 11, others 0; dominant Samagni; not mixed |

The Vikriti tie result is recorded as produced, not overridden or reinterpreted in Python. Canonical assessment payloads contain native scores/results; Django and the agentic pipeline consume those results without recomputing Dosha scores.

The first two phone recordings were actual human speech through the physical microphone. Requested English “I choose option two” and Hindi “विकल्प दो” matched after punctuation/case normalization. Proposed B was not saved before confirmation; successive confirmation changed the draft count 0→1 and 1→2. Audio remained in the existing bounded recording/upload path; no diagnostic recording was saved.

## Runtime, isolation and startup

The documented Phase 6 startup procedure was reused to create a **new isolated development PostgreSQL cluster**, fresh JWT/service signing keys and new synthetic accounts. Earlier clusters/records and phone preference partitions were retained. Unique synthetic user IDs avoid reusing earlier localhost-origin patient partitions. The main installed APK was used unchanged; only the test APK `com.vedamrit.test` was updated for instrumentation. No main-app uninstall, data clear or replacement was needed.

| Component | Actual configuration |
| --- | --- |
| Django | Existing `backend/.venv`, Python 3.13.14; Django 5.1.4, DRF 3.15.2, SimpleJWT 5.3.1 |
| Database | Existing PostgreSQL 18.6 binaries; this run uses loopback port **61247**, separate database/cluster; normal 5432 patient database not used |
| Voice HTTP parent | Existing voice `.venv`, Python 3.11.9; FastAPI 0.148.0, Uvicorn 0.54.0 |
| Speech workers | Existing voice `.venv-1`, Python 3.14.3; Torch 2.14.1, torchaudio 2.11.0, Transformers 5.20.1, faster-whisper 1.2.1 |
| Enabled speech | IndicConformer Hindi, `base.en` faster-whisper English, Hindi MMS, fixed Windows System.Speech English |
| Disabled profiles | Hindi Whisper fallback and Ollama inference profiles; no substitution or LLM answer selection |
| Agent engine | Existing LangGraph pipeline, native-result adapter, deterministic meal planning and local semantic retrieval; five passages retrieved from 1,532 existing embeddings |
| Food catalog | Existing default `agent_engine/data/demo_foods.csv`; generated targets/portions/meal schedules are personalized, but this is a finite development catalog |
| PDF dependencies | Existing ReportLab 5.0.1/pypdf 6.21.2 in Django environment; existing PyMuPDF in speech environment used for read-only rendering |
| Device | OnePlus CPH2619, serial `6dea27cd`; `adb reverse tcp:8000 tcp:8000` |

No dependency installation, environment upgrade, model download or engine replacement was performed. Offline model flags remained enabled. Ollama's existing local listener was present, but the actual plan workflow does not require an Ollama generation call; no new Ollama-generation claim is made.

Service startup/warmup for the four selected speech profiles took **70.259 s**. Both Django **127.0.0.1:8000** and the private voice service **127.0.0.1:8765** remained loopback-only. Android uses the Django gateway with its existing JWT/refresh mechanism, never the private service token.

The development-only PDF preview was enabled in this run's generated `build/voice-phase6-97696db4d1f874bf/phase6_settings.py` (`DEBUG=True`, `AGENTIC_DRAFT_PREVIEW_ENABLED=True`). Generated reports were routed to that run's `phase8-agentic-reports` directory. Application settings, source `.env` files, authentication, approval gates and public exposure were not changed.

For a new disposable run, from the main repository:

```powershell
& .\backend\.venv\Scripts\python.exe -B .\scripts\run_voice_phase6.py
# After that owned supervisor reports ready-for-device, in another shell:
& D:\vedamrit-voice-assistant\.venv-1\Scripts\python.exe -B .\scripts\validate_phase8_gateway.py prepare
& C:\Users\Care\AppData\Local\Android\Sdk\platform-tools\adb.exe -s 6dea27cd reverse tcp:8000 tcp:8000
```

The preparation command is intentionally restricted to the owned isolated development server and an empty new patient assessment list. Do not rerun preparation against this already completed fixture or start a new harness expecting it to resume the current database/session. The harness requires free 8000/8765 ports. It keeps secrets in child environments and its restricted synthetic login file, not source control or this report.

`build/voice-phase6-current/path.txt` identifies the active owned run. Creating `build/voice-phase6-current/stop` asks the supervisor to stop only its processes/cluster; it does not delete the database directory or phone data. Services were left running for review at the end of validation. Retain the run directory; its ephemeral credentials are not a supported cross-session database-resume mechanism. Never replace or reset an existing database merely to restart this test.

## Django synchronization and lineage

The phone's completed assessment reached Django as **assessment #2**. The validation script only read this patient's assessment; it did not POST a replacement. Each of the three returned canonical result objects exactly matched the phone's saved submission.

```text
assessment_version: 9dbfe166364683717f05932152a0b4f48e9b2b24b2133abe244aed559d048fd3
profile_version:    60ba359086da78572ce2c652353744f42fa23853603e75b6bfe8d1e9565e7a99
plan_id:            2
```

Plan #2 references that exact assessment and profile version, reports `inputs_current=true`, and its saved generation ID resolves through the existing generation-status API. The Android synced state and all three native result objects survived force-stop/reopen and normal logout/account-switch/login.

The contrast account received one new assessment #1 using Kotlin-generated synthetic results. A repeated submission with the same submission ID returned 200 after the original 201 and left one row. Cross-patient plan access returned 404. This proves sequential retry/idempotency in the real isolated PostgreSQL runtime; concurrent PostgreSQL race/load qualification was not performed here.

On restoration, PostgreSQL JSONB/Retrofit/Gson can reorder fields and represent integral numbers as floating-point JSON values. Initial byte-equality assertions in the validation helper were therefore too strict. Parsed canonical results, score values, answers, assessment IDs and versions matched; the helper now compares result values. The earlier patients' files, which were not restored/edited by this test, remained byte-identical.

## Plan generation and personalized PDF

The phone's **Generate** control created exactly one new plan #2. The observed tap-to-persisted-plan interval, including UI action and HTTP polling, was **4.091 s**. This is not a server-only latency percentile. The separate real contrast API generation took **9.672 s**, including first retrieval initialization.

Both persisted diet and lifestyle payloads were nonempty, with seven days, four meals/day and three structured lifestyle recommendations. Different synthetic profiles produced different daily targets and meal quantities/selections:

| Profile | Goal | Daily target |
| --- | --- | ---: |
| Phase Eight Synthetic Patient, 34, 172 cm, 68 kg | General wellness | 2,186.2 kcal |
| Phase Eight Contrast Patient, 45, 180 cm, 90 kg | Weight loss | 2,081.9 kcal |

Lifestyle reasons include the saved goal and current canonical assessment factors; retrieval supplied source/page references. These are actual outputs from the existing pipeline, not test response fixtures or placeholder meal cards. Retrieved text remains unverified clinical evidence and the output remains an AI draft. No doctor review was invented.

The Android download control saved the actual generated report to:

```text
Downloads/VedAmrit/VedAmrit_Diet_Plan_2_v1_1793362018063_b42e10a8.pdf
```

The exported file was pulled read-only for validation: **56,070 bytes, 9 pages**, SHA-256:

```text
7744b33286aafe5e348e04a84b88004b14e965f869db71654be0dff0cc0b432d
```

Its bytes matched the verified backend download. Text extraction confirmed the correct synthetic name, plan/assessment references, seven day schedules and draft warning on every page. All pages rendered using the existing PyMuPDF installation; visual review found no clipped or overlapping report content. The user separately confirmed successful opening on the OnePlus. This last pass is human-confirmed; no automated screenshot of the rendered external viewer is claimed.

Doctor status remained **PENDING** and validation **REVIEW_REQUIRED**. Both app and report display **AI-GENERATED DRAFT — NOT DOCTOR REVIEWED**. The final-report endpoint returned **409** without approval. Development draft export used its existing preview gate and validation rules; no approval bypass was introduced. Public Downloads files are accessible outside the app; patient isolation applies to in-app references/private storage, not to removing a publicly exported file on logout.

## Failures, recovery and follow-up

1. **Transient USB/ADB disconnect:** reverse mapping was lost and a generic PDF connectivity error appeared during the later viewer interaction. The already exported file remained valid. Device reconnection/reapplying reverse restored access; the user then confirmed opening. No APK reinstall, data clear or record reset was used.
2. **Profile case normalization invalidates an earlier plan:** the contrast profile was created through the API with `gender="Male"`. Its plan was generated before first Android onboarding. Saving that profile through Android changed only gender to `"male"`, changing profile version `5c8345…` to `a9b74c…`. The existing stale-plan guard set `inputs_current=false`, and Android withheld that older plan. Its assessment #1 restored correctly and did not inherit primary plan/PDF #2. Follow-up: normalize accepted gender representation consistently before persistence/versioning, with no-op-save/version regressions. Do not relax the stale-plan gate. No such application change or contrast-plan regeneration was performed in Phase 8.
3. **Existing safety-schema warning:** the generated draft still carries `significant dietary restrictions is unknown`. The existing development PDF logic reconciles that exact legacy warning against explicit stored intolerances/foods-to-avoid/doctor restrictions and retains the warning in the document. Follow-up: reconcile the profile/validator schema through separately approved work; do not suppress warnings or treat this export as clinical clearance.
4. **Harness assumptions corrected:** command-line patient-owner arguments required Android-shell quoting; network errors were below the current scroll viewport; JSON restoration required semantic rather than byte comparison. No application source was changed to make these checks pass. The first account-cycle expectation that an old contrast plan would restore was explicitly corrected after diagnosing the legitimate version mismatch above.
5. **Runtime-specific helper dependencies:** preparation/account UI helpers use the existing speech environment's psutil/httpx. Django/PDF probes use the backend environment. Running a helper in the wrong environment initially reported missing psutil; the correct existing interpreter was used, without installing anything.

Remaining coverage limits: 53 distinct physical spoken answers, noisy/multiple-speaker ASR, Hindi question playback/translations, production deployment, an actual clinician approval workflow and concurrency/load testing were not performed. Automated tests cover invalid answers, permission denial, stale responses and cancellation; the live recording tests used already granted microphone permission. Hindi clinical playback remains disabled. The finite development food catalog and existing safety warning remain product qualifications.

## Changed files and preservation

New validation-only files in the main repository:

```text
app/src/test/java/com/example/vedaahar/voice/Phase8ScoringParityTest.kt
app/src/androidTest/java/com/example/vedaahar/voice/Phase8FullAssessmentDeviceTest.kt
scripts/validate_phase8_gateway.py
scripts/validate_phase8_plan.py
scripts/drive_phase8_validation.py
scripts/validate_phase8_accounts.py
docs/PHASE_8_END_TO_END_VALIDATION.md
```

Evidence is under `output/voice-phase8/`; transient local settings/database/report output are confined to the new development run under `build/`. No existing application source, Django model, migration, canonical question, scoring formula, doctor-approval rule, dependency declaration, Python voice implementation or CLI was edited. All 502 inventoried pre-existing main files and 95 voice files remained unchanged. The two earlier known Phase 6 patients' clinical phone files matched before/after hashes. The protected backup was never accessed.

The completed primary fixture and its report remain available for review. No further assessment, regeneration or subsequent phase was started after validation.
