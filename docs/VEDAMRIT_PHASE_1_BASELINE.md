# VedAmrit Phase 1 execution baseline

**Executed:** 6 November 2026, approximately 17:00–17:34 IST (11:30–12:04 UTC). **Project:** `D:/VedAmrit`. **Decision:** the synthetic patient → native scoring → Django → validated draft → draft PDF journey works in the tested local configuration, including a real Android device. Optional Hindi voice qualification remains incomplete; real OCR is blocked by a missing repository. **Phase 2 has not started.**

This report uses the user's phase numbering. The earlier [roadmap](VEDAMRIT_DEVELOPMENT_ROADMAP.md) called this baseline “Phase 0”; its review/revision implementation phase was not performed. The [development audit](VEDAMRIT_DEVELOPMENT_AUDIT.md), [scorecard](VEDAMRIT_COMPLETION_SCORECARD.md), [pending tasks](VEDAMRIT_PENDING_TASKS.md), and roadmap were read before execution. Earlier reports retain their original static-audit scope; this document adds current runtime evidence.

## Source identity and data boundaries

- HEAD: `442d073b3ca23951bfc1bf592698029c03965aab`, with the owner's existing modified and untracked work included.
- Before/after fingerprint: **643 selected source/configuration/document files**, SHA-256 **`e17c2b18a3caf69a032d90f76cb7e6a2b26a98223a6af592414d4566c1e3d99e`**, unchanged. [Individual hashes and installed backend packages](../build/phase1-baseline-9a714a315c1d/source-provenance.json).
- Fingerprint method: sorted `relative/path:sha256(bytes)` rows joined with LF, then SHA-256. Extensions: `.kt`, `.kts`, `.py`, `.toml`, `.txt`, `.md`, `.xml`, `.json`, `.properties`, `.ps1`, `.sh`, `.yml`, `.yaml`, `.csv`, `.example`. Build/cache/virtual-environment/output directories and this new report are excluded. This is a source fingerprint, not a hash of every data/model/binary/secret file.
- No application source changes, dependency installation/upgrades, deployments, production migrations, or real patient writes were made. Only this report and generated test artifacts/harnesses were added. Existing source edits were preserved.
- Existing configured PostgreSQL was inspected through a connection with `default_transaction_read_only=on` and a five-second statement timeout. Only server/migration metadata was read; patient tables were not inspected.
- All writable runtime tests used a **new task-owned PostgreSQL cluster**, loopback port **61461**, synthetic database `phase1_788eb0621272`, separate Django test databases, generated credentials, private artifact directories, and a copy of the reference Chroma index. The configured `.env` was bypassed for these services. Credentials were kept out of reports and command output.

## Environment and dependency verification

| Component | Observed execution environment | Result |
|---|---|---|
| Android | JDK 17.0.20.1; cached Gradle/Kotlin tooling; Kotlin 2.3.0; offline builds | Unit tests and isolated device APK builds succeeded |
| Backend | `backend/.venv`, Python **3.13.14**; `.venv313` also reports 3.13.14 | Runs successfully, but project declares Python **3.12** |
| Voice HTTP | `D:/vedamrit-voice-assistant/.venv`, Python **3.11.9** | Service extras present; FastAPI 0.148.0, Uvicorn 0.54.0 |
| Voice inference | External voice `.venv-1`, Python **3.14.3** | NumPy 2.5.4, Torch 2.14.1, Transformers 5.20.1, faster-whisper 1.2.1; selected models loaded |
| PostgreSQL | Installed client/server **18.6** | Existing instance reachable; isolated test cluster also worked |
| OCR | Tesseract **5.5.3.20260724** installed | Required OCR checkout/interpreter absent; executable alone is insufficient |

`pip check` passed in the backend, voice HTTP, and voice inference environments. This proves package requirement consistency within each environment, not equality with the repository's intended pins. [Backend inventory](../build/phase1-baseline-c2a659b0d209/inventory.json), [backend pip check](../build/phase1-baseline-c2a659b0d209/pip-check.log), [HTTP packages](../build/phase1-baseline-9a714a315c1d/voice-http-provenance.json), [model-worker packages](../build/phase1-baseline-9a714a315c1d/voice-model-provenance.json).

Eight backend exact-pin differences were confirmed:

| Package | Manifest/constraint | Installed |
|---|---:|---:|
| Django | 5.2.18 | 5.1.4 |
| djangorestframework | 3.18.3 | 3.15.2 |
| djangorestframework-simplejwt | 5.5.1 | 5.3.1 |
| psycopg2-binary | 2.9.13 | 2.9.10 |
| Pillow | 13.0.0 | 11.0.0 |
| python-dotenv | 1.2.2 | 1.0.1 |
| aiohttp | 3.14.4 | 3.14.5 |
| setuptools | 84.1.0 | 84.2.1 |

Checked matching pins include LangGraph 1.2.12, LangChain 1.4.2, langchain-huggingface 1.2.2, langchain-chroma 1.1.0, sentence-transformers 6.1.0, ReportLab 5.0.1 and HTTPX 0.28.1. Unpinned declarations were recorded as such, rather than counted as exact matches.

The voice `pyproject.toml` requires Python `>=3.11` and declares unpinned optional groups. Both interpreters satisfy that Python floor. The HTTP environment contains the service/test extras; the worker contains inference/CLI/test extras. Absence of FastAPI/Uvicorn from the worker and of Torch/Transformers from the HTTP environment matches the working split-process topology. There is no qualified, fully pinned voice runtime lock. A provenance helper initially attempted to import `packaging` in the minimal HTTP environment; that optional inspection-tool dependency was removed, without installing packages or changing the service.

The actual Android `debugRuntimeClasspath` resolved Kotlin stdlib **2.3.0**, Compose UI Android **1.9.2**, Material3 **1.3.0**, Retrofit/converter **2.11.0**, OkHttp **4.12.0**, Gson **2.10.1**, MapLibre **13.7.1**, and Coil Compose **2.7.0**. The declared Compose BOM **2024.09.00** alone does not describe every resolved artifact. [Resolved summary](../build/phase1-baseline-9a714a315c1d/android-resolved.json), [full dependency output](../build/phase1-baseline-9a714a315c1d/android-runtime-dependencies.log) (UTF-16).

The voice repository is present at `D:/vedamrit-voice-assistant`, HEAD `22f3e359b316cb2bcf0d796e356408cfb6e6c22e`, with existing dirty/untracked service code. Its [source hashes/status](../build/phase1-baseline-9a714a315c1d/voice-source-provenance.json) were captured at completion; no before/after external-tree hash comparison is claimed. The configured OCR repository **`C:/Users/Care/OneDrive/Desktop/vedocrfinal/vedocr` is absent**, including its expected `.venv` interpreter. No replacement checkout, model download or anonymous service fallback was attempted. No Android AVD was configured; an authorized physical test phone became available during execution. A staging/production runtime and signed release were not established by this task.

## PostgreSQL, migrations and service startup

The existing configured PostgreSQL connection succeeded: **18.6**, transaction read-only confirmed, **34 applied migrations and zero pending migrations** against the migration files. No migrations were applied to that existing database. [Read-only metadata evidence](../build/phase1-baseline-c2a659b0d209/inventory.json).

The new synthetic cluster was initialized, its fresh application database migrated successfully, and Django started on **`http://127.0.0.1:8000`**. The voice service started independently on **`http://127.0.0.1:8765`**, loading cached models offline. These addresses describe the executed test topology, not a claim that the owner's normal launcher/configuration is now running.

Readiness was demonstrated by expected protected-route responses and complete API operations. Anonymous medical-document/profile requests returned **401**, rather than a connection failure. No dedicated public `/health` route is claimed. JWT registration/login/refresh and protected owner requests succeeded. Automated tests also exercised authentication, authorization, failure handling and PostgreSQL concurrency under isolated fixtures.

## Verified patient journey

The desktop HTTP flow used generated `example.invalid` accounts, a synthetic profile and the 53 canonical first-option assessment answers. The actual Kotlin Prakriti/Vikriti/Agni scorer sources were compiled and executed offline; their hashes matched the canonical manifest. Results were **Vata / Vata / Mandagni**. This standalone scorer harness used cached Gson 2.11.0; the phone test below independently ran native scorers with the app's resolved dependencies.

| Stage | Actual observed result |
|---|---|
| Registration / login / JWT refresh | **201 / 200 / 200** |
| Profile save / version round-trip | **200**, matching saved profile version |
| Native assessment upload / replay | **201 / 200**, same persisted assessment on replay |
| Real plan generation | **201**, validation **PASS**, current input versions, doctor status **PENDING** |
| AI/RAG path | Real LangGraph workflow and cached embeddings; **5 retrieved passages**, 1,532-record index, fallback **false**; nonempty diet and lifestyle |
| Final report before approval | **409**, blocked as expected |
| Owner's debug draft PDF | **200**, `application/pdf`, **56,634 bytes**, **10 pages**, synthetic name and draft warning verified |
| Another patient's plan | **404** |
| Another patient's PDF | **403** without draft-preview header; **404** with the required header; no foreign document returned |

“AI generation” here means the implemented structured LangGraph/RAG planning pipeline. This does not establish an external generative LLM integration. The desktop generation took **67.228 seconds** during cold/concurrent work; this single observation is not a latency benchmark or SLA.

The raw HTTP probe recorded **18 passed / 1 failed assertion** because its last negative test expected 404 while omitting `X-VedAmrit-Draft-Preview`. Follow-up requests established the actual 403 preview gate and 404 ownership behavior. The raw failure is retained; it is a **harness expectation error**, not evidence of unauthorized PDF access. [Raw flow](../build/phase1-baseline-9a714a315c1d/synthetic-flow.json), [corrected negative checks](../build/phase1-baseline-9a714a315c1d/followup-diagnostics.json), [synthetic PDF](../build/phase1-baseline-9a714a315c1d/synthetic-draft.pdf).

The desktop PDF SHA-256 is `96427d41467cede06339a79067f841c951cc32e55b5b06d9ba02fef997d38817`. PDF checks covered parsing, page count, patient identification and draft warning; a complete visual/clinical review was outside this baseline.

## Real Android-to-Django evidence

An authorized **CPH2619 phone, Android API 35**, ran a separately installed **`com.vedamrit.stabilizationtest`** build and its instrumentation APK. The normal `com.vedamrit` installation/data was not replaced. A temporary ADB reverse connected device loopback port 8000 to the isolated Django server.

**Three instrumentation cases passed** in **11.458 seconds**:

1. A baseline case using the real production `ApiClient`/Retrofit/OkHttp path registered/logged in a synthetic patient, saved profile state, ran native scorers for 53 answers inside Android, uploaded results, generated a **PASS** plan and downloaded its draft PDF.
2. `SessionRestoreDeviceTest` verified the explicit retry UI after a simulated offline response and preservation of the saved session, without automatic retry. Its network fault fixture uses MockWebServer.
3. `PatientDietIsolationTest` verified account-partition behavior with its test fixtures.

The actual phone-to-Django flow downloaded **56,635 bytes / 10 pages**; synthetic patient name and draft warning were verified after pulling the file. SHA-256: `7725ef0c32cb8032268d93c3aef446963c889f0b5a402ea0e26f4a8f871d18e8`. [Device evidence](../build/phase1-baseline-9a714a315c1d/android-network.json), [instrumentation output](../build/phase1-baseline-9a714a315c1d/android-instrumentation.log), [phone PDF](../build/phase1-baseline-9a714a315c1d/android-personalized-draft.pdf), [APK identities](../build/phase1-baseline-9a714a315c1d/android-apks.json).

The extra baseline instrumentation source and Gradle init script live only under the ignored artifact directory. This verifies an actual device/API/native-scoring flow; it does not certify tapping through all 53 assessment screens, phone microphone capture, every UI route, or signed release networking. The two isolated test packages remain installed for review; the isolated application was force-stopped after testing.

## Independent voice and OCR results

The live private voice capabilities response reported **ready** for IndicConformer Hindi ASR, Whisper `base.en` English ASR, MMS Hindi TTS and Windows System.Speech English TTS. Service authentication rejected anonymous capabilities requests with **401**. Django's authenticated voice manifest and signed contexts succeeded. `whisper_hi` and Ollama remained disabled.

Synthetic TTS audio was converted to the required mono 16 kHz WAV and passed through the real Django ASR/interpretation gateway. **14/15 initial acceptance checks passed**: both languages' TTS/ASR/interpret endpoints returned 200, and English selected intended option **B**, requiring patient confirmation. **Hindi initially returned no candidate** for the intended option. A follow-up direct-text interpretation matched B; a regenerated Hindi audio round-trip also matched B with confirmation required. The first miss remains an **intermittent acceptance failure**. Its original transcript was not retained, so assigning the cause specifically to TTS, ASR or interpretation would be speculative. No option was forced. [Initial live voice results](../build/phase1-baseline-9a714a315c1d/voice-probe.json), [follow-up](../build/phase1-baseline-9a714a315c1d/followup-diagnostics.json).

This is a generated-audio smoke test, not a human speech accuracy, accent/noise or physical microphone qualification. No patient recordings were used or persisted. The independent **79 voice unit tests** use fake adapters and are reported separately from real model execution.

Offline cache identities were recorded: MiniLM `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`; IndicConformer `2a77d305038dfc502fd9464e7d028b90381976cb`; faster-whisper base.en `3d3d5dee26484f91867d81cb899cfcf72b96be6c`; MMS Hindi `1d83b223ec78e30b944f7d96bd117eb3d7023303`. These record this machine's cached snapshots; application declarations remain unpinned. [Cache provenance](../build/phase1-baseline-9a714a315c1d/model-cache-provenance.json).

**Real OCR: blocked / unverified.** Five live OCR methods were explicitly skipped because the external checkout/interpreter is missing. No OCR service/worker was started. Passing document API/queue/mock-contract tests do not prove real text extraction. Tesseract's presence does not close this gap.

## Automated test counts

The final normalized runs below are the authoritative suite totals. A passed test is not a code-coverage percentage or certification of an entire product component.

| Suite | Executed | Passed | Failed | Errors | Skipped | Evidence |
|---|---:|---:|---:|---:|---:|---|
| Django/backend, final full isolated run | 582 | **577** | **0** | **0** | **5** | [JSON](../build/phase1-baseline-9a714a315c1d/normalized-django-tests.json), [log](../build/phase1-baseline-9a714a315c1d/normalized-django-tests.log) |
| Android debug JVM, forced fresh execution | 348 | **348** | **0** | **0** | **0** | [JSON](../build/phase1-baseline-9a714a315c1d/android-unit.json), [47 XML suites](../build/phase1-baseline-9a714a315c1d/android-unit-xml/) |
| External voice service/adapters, mocked models | 79 | **79** | **0** | **0** | **0** | [JSON](../build/phase1-baseline-9a714a315c1d/voice-unit.json), [log](../build/phase1-baseline-9a714a315c1d/voice-unit.log) |
| Local launcher/supervisor unit tests | 41 | **41** | **0** | **0** | **0** | [JSON](../build/phase1-baseline-9a714a315c1d/scripts-unit.json), [log](../build/phase1-baseline-9a714a315c1d/scripts-unit.log) |
| Physical Android instrumentation | 3 | **3** | **0** | **0** | **0** | [Log](../build/phase1-baseline-9a714a315c1d/android-instrumentation.log) |
| **Final suite total** | **1,053** | **1,048** | **0** | **0** | **5** | Counts executions once per final suite |

The final backend run took **294.232 seconds**, enabled all three opt-in real graph/RAG/PDF tests, and exercised PostgreSQL concurrency using its guarded `test_booking_*` database name. Five OCR skips are the only final skips. Separate live HTTP/voice probe assertions above are deliberately excluded from this aggregate.

Earlier attempts are retained and must not be silently added to or substituted for the final counts:

- Initial default Django discovery stopped before tests because the namespace package `apps` has no `__file__`. Explicit module labels solved discovery in the harness.
- The next broad run executed **566: 542 passed, 11 failed, 5 errors, 8 skipped**. Seven concurrency tests rejected the initial test database name; seven mocked discovery/provider cases needed configured fake endpoint URLs; two loader errors needed `agent_engine/tests` on `PYTHONPATH`. Three real graph cases were not yet opted in; five OCR cases were unavailable.
- A corrected targeted run executed **52: all passed**, including the affected modules and three real graph cases. The final 582-case run then repeated the whole suite with those settings. These runs overlap. [Earlier results](../build/phase1-baseline-9a714a315c1d/broad-django-tests.json), [targeted results](../build/phase1-baseline-9a714a315c1d/targeted-django-tests.json).
- The corrected test settings use mock `example.invalid` provider endpoints and a fast test-only password hasher; live API services retained the normal PBKDF2 hasher. No application fixes were needed to obtain the final test result.
- An initial PowerShell Gradle option was misparsed; the corrected first run was cached. Neither was counted. The reported JVM result came from `--rerun-tasks`, with fresh XML timestamps on this date. [Fresh Gradle log](../build/phase1-baseline-c2a659b0d209/gradle-unit-fresh.log).
- A normalized-run launcher initially lacked its database-driver dependency in the selected controller environment; the guard was moved to the backend interpreter before execution. This was a harness error, not a backend test failure.

## Failures, blockers and readiness confidence

| Classification | Finding / cause | Consequence |
|---|---|---|
| Confirmed live acceptance miss | Hindi generated-audio option recognition missed once, then passed; exact initial failure stage undetermined | Do not certify reliable Hindi voice input; retain confirmation and qualify a repeatable corpus |
| Confirmed environment drift | Python floor/target and eight exact backend package pins differ from the manifests | This result qualifies the **installed** environment; clean manifest installation remains unverified |
| Confirmed missing dependency | OCR checkout/interpreter absent | Real OCR service/extraction remains blocked; five explicit skips |
| Resolved test-harness issues | Discovery/import path, protected test DB naming, mocked provider config, PDF preview-header expectation, shell argument quoting | Raw failures preserved; corrected execution establishes the scoped passing behavior |
| Existing product gaps, not repaired | D01/D02 review/revision invariants; D03 approved-PDF delivery; D04 real doctor Android integration, from the audit | No approved end-to-end care or production-readiness claim follows from draft-path success |
| Unverified release/operational scope | Signed release, staging/production deployment, backup/restore, operational load/recovery, broad human voice and full-screen flows | Public release remains blocked by the original qualification gates |

**Updated confidence:** high for the exercised local synthetic text/native-scoring/authentication/draft-plan/PDF/device connection; moderate for the selected voice service protocol and English synthetic smoke; low for Hindi speech robustness; unavailable for real OCR. Confidence is stronger than the earlier read-only endpoint probes, which could not establish a running stack. Those earlier failures were not reproduced as core application failures under this controlled environment.

The baseline establishes current functional evidence for specific fixtures and test cases. It does not justify converting the earlier overall completion intervals into a precise percentage, claiming numerical code coverage, certifying all 21 components, or treating final suite pass counts as production readiness. Recommendation: **suitable for further local development and a scoped synthetic draft demo; not certified for public patient release.**

**Recommended next implementation task, after review:** P0-02 / review and revision integrity. First add failing regression cases for D01/D02, then use one transactional review service to enforce current validation/input/content invariants and preserve assignment plus generation lineage through changes-requested revisions. Verify the same doctor's access to the new revision and stale/failed/unassigned approval rejection before starting approved-PDF/mobile completion. This is a recommendation only; **no Phase 2 implementation was begun**.

## Reproduction and artifact retention

Artifacts are local and ignored under `build`; preserve them with this report before cleaning build outputs. The [machine-readable final summary](../build/phase1-baseline-9a714a315c1d/final-summary.json) records final totals and cleanup. The run is reproducible on this installed machine/source/cache/device configuration, subject to the recorded package drift and intermittent voice result. It is not a portable clean-machine lock or a claim of bit-identical PDFs/model inference.

The retained original helpers preserve the executed attempts. A [replay preparation helper](../build/phase1-baseline-9a714a315c1d/prepare_replay.py) creates a **new** `build/phase1-baseline-<nonce>` directory, copies the harnesses, applies the already-verified normalized test settings and fixes the PDF negative-test header expectation. It never reuses retained cluster data. The preparation helper was syntax-checked; the full corrected configuration was exercised in the final run, but a second full runtime replay was not performed after report preparation.

From `D:/VedAmrit`, prepare and start in PowerShell:

```powershell
$run = (& backend/.venv/Scripts/python.exe -B build/phase1-baseline-9a714a315c1d/prepare_replay.py).Trim()
& backend/.venv/Scripts/python.exe -B "$run/export_scores.py"
# This owns a new cluster, migrates only that cluster, and starts Django/tests/voice.
& backend/.venv/Scripts/python.exe -B "$run/baseline_runtime.py"
```

In another terminal, use the printed new artifact path as `$run`. Once Django is ready, create `$run/run-flow.flag`; once selected voice models are ready, create `$run/probe-voice.flag`, using `Set-Content -LiteralPath ... -Value run`. Inspect `normalized-django-tests.json`, `synthetic-flow.json` and `voice-probe.json`; voice failure must remain visible. Stop with `Set-Content -LiteralPath "$run/stop.flag" -Value stop`, then wait for `runtime.json` to report `children_stopped: true` and `cluster_stop_exit: 0`. Do not reuse this run directory or normal environment database settings for writable tests. Ports 8000 and 8765 must be free; the harness refuses an occupied port rather than replacing an existing service.

Other executed commands, from the project root:

```powershell
.\gradlew.bat --offline --no-daemon '-Pandroid.builder.sdkDownload=false' :app:testDebugUnitTest --rerun-tasks
.\gradlew.bat --offline --no-daemon '-Pandroid.builder.sdkDownload=false' :app:dependencies --configuration debugRuntimeClasspath
& D:/vedamrit-voice-assistant/.venv/Scripts/python.exe -B build/phase1-baseline-9a714a315c1d/run_unittest.py voice
& backend/.venv/Scripts/python.exe -B build/phase1-baseline-9a714a315c1d/run_unittest.py scripts
```

The [device init script](../build/phase1-baseline-9a714a315c1d/baseline.init.gradle) and [baseline test source](../build/phase1-baseline-9a714a315c1d/androidTest/com/example/vedaahar/baseline/BaselineConnectionTest.kt) retain the device harness. Device build flags were `-PstabilizationUiTest=true`, `-PagenticApiBaseUrl=http://127.0.0.1:8000/`, `--init-script <baseline.init.gradle>`, with `:app:assembleDebug :app:assembleDebugAndroidTest`. Only the isolated test package was installed; instrumentation explicitly selected the baseline, session-restore and patient-isolation classes. Future execution requires an authorized test device and its own safely owned ADB reverse mapping.

**Cleanup verified:** owned Django/voice process trees stopped; owned PostgreSQL cluster stopped with exit **0**; no listeners remain on 8000/8765/61461. Existing PostgreSQL **5432 remains running**. The task-created ADB reverse was removed, the ADB server was left available, and the isolated test app was force-stopped. Synthetic databases/files remain only as stopped local test artifacts. One synthetic PDF generated by a backend test under `backend/build` was moved into the ignored evidence directory. [Runtime lifecycle](../build/phase1-baseline-9a714a315c1d/runtime.json). No further implementation proceeds until Phase 1 results are reviewed.
