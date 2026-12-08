# VedAmrit development completion audit

Audit date: **6 November 2026 (Asia/Calcutta)**. Repository: `D:/VedAmrit`. Inspected HEAD: `442d073b3ca23951bfc1bf592698029c03965aab`, including existing modified/untracked work. The 5 November stack/architecture reports were retained; their key code paths and local metadata were rechecked for this additional audit.

Deliverables: [scorecard and formulas](VEDAMRIT_COMPLETION_SCORECARD.md), [pending issues/tasks](VEDAMRIT_PENDING_TASKS.md), [phase roadmap](VEDAMRIT_DEVELOPMENT_ROADMAP.md). Earlier detailed references: [technology stack](VEDAMRIT_TECH_STACK.md), [architecture](VEDAMRIT_ARCHITECTURE.md), [technical gaps](VEDAMRIT_TECHNICAL_GAPS.md).

## Executive assessment

VedAmrit has a substantial native Android/Django implementation. Authentication/profile/text assessment/scoring, structured plan generation, RAG, voice adapters, document upload/storage/queue integration, community APIs and draft PDF export are real code, not only plans. The defined static implementation checklist scores **82.3–83.8%**. This is **not** a fully working-feature or production-completion claim.

The core care journey remains incomplete at doctor mobile integration, safe/content-bound REST approval/revisions and approved final PDF delivery. The expected OCR source checkout is missing. Installed backend metadata differs from the manifest. A bounded read-only probe at **16:42:57 IST on 6 November** could not obtain a valid response from local Django, voice or OCR readiness endpoints; the cause was not diagnosed and no services were started.

The requested five-dimension scoring model therefore yields **evidence intervals**, not invented exact percentages. Testing/functional dimensions remain Unverified rather than being silently excluded or treated as complete. The intervals are arithmetic bounds under the stated checklist assumptions, not statistical confidence intervals or forecasts.

## VEDAMRIT — DEVELOPMENT STATUS

```text
Overall Development:       49.9–85.7% evidence interval; Low confidence
MVP Completion:            52.7–87.7% evidence interval; Low confidence
Demo Readiness:            55.5–90.5% evidence interval; Low confidence
Production Readiness:      42.6–78.2% evidence index; Low confidence
Public release decision:   BLOCKED; 0/12 production gates fully certified

Completed Features:        0/21 certified fully functional in this audit
Partially Completed:       21/21 components have partial evidence
Not Started Features:      0/21 whole components (many subfeatures are missing)
Source-complete checklist: 5/21 components meet all four implementation criteria
Critical Bugs:             2 confirmed source-level review/revision defects
Critical Work Packages:    5 P0 tasks (OCR task conditional on OCR scope)
High-Priority Tasks:       9 P1 tasks
Remaining Development:     400–704 developer-hours for full P0/P1 scope
Planning with contingency: approximately 480–850 hours; external waits excluded
```

The lower endpoint is scored evidence credit; the upper endpoint gives potential credit only to unavailable evidence. Neither says a feature worked on this audit date. Source-complete modules are models, patient authentication, profiles, text assessment and native scoring; production controls and runtime acceptance are separate. Counts use exactly the 21 requested components, not individual screens/tests/backlog tasks. “0 certified” does not mean nothing has ever worked.

MVP excludes optional voice/OCR/directory/store scope; demo uses synthetic patient/text/draft/PDF with optional qualified voice/directory and no approved-care claim. The production index weights operations/security/tests/review more heavily. All raw weights, checklist codes, calculations and 21 visual bars are in the scorecard. Public release gates override averages.

## Current technology stack

| Layer | Actual source/dependency evidence | Version/status distinction |
|---|---|---|
| Android language/platform | Kotlin, XML resources, Gradle Kotlin DSL | Kotlin 2.3.0; compile/target SDK 36; min 24; app 1.0; Java/Kotlin bytecode target 11 |
| UI/architecture | Compose, Material 3, Navigation, ViewModel/StateFlow, coroutines, repositories/manual factories | Compose BOM 2024.09.00; Navigation 2.8.5; Lifecycle 2.10.0; coroutines 1.10.2 declared |
| Client communication | Retrofit, Gson converter, OkHttp interceptors/authenticator | Retrofit/converter 2.11.0; OkHttp 4.12.0 declared |
| Identity/storage | Django auth/SimpleJWT; Android private SharedPreferences/AtomicFile/no-backup files | Tokens are ordinary private preferences, not encrypted by the unused crypto dependency; no Room/Hilt/WorkManager integration found |
| Django backend | Python, Django, DRF, ORM; modular auth/doctors/consultations/care/reports/voice/documents apps | Python 3.12 declared; backend env records 3.13.14. Django 5.2.18 / DRF 3.18.3 / SimpleJWT 5.5.1 declared versus local metadata 5.1.4 / 3.15.2 / 5.3.1 |
| Databases/files | PostgreSQL default, optional Django SQLite, private medical/report filesystem, Android local state | Live PostgreSQL version/state Unverified; SQLite file is not proof of selected DB; OCR worker requires PostgreSQL |
| Recommendation workflow | LangGraph functions, CSV filtering/ranking/portions/validation, stored AgentRun/WellnessPlan | LangGraph 1.2.12; 12 registered nodes; main path has no connected generative LLM |
| RAG | LangChain integrations, Hugging Face MiniLM embeddings, persistent Chroma, three source PDFs | LangChain 1.4.2; sentence-transformers 6.1.0; Chroma local metadata 1.5.9; stored collection 1,532 records/dimension 384 |
| Voice | External FastAPI/Uvicorn, Hindi IndicConformer, English faster-whisper, Hindi MMS, Windows System.Speech | External adapters exist; Ollama/Gemma3 help and Hindi Whisper fallback are not enabled in current Android path; current service readiness unverified |
| OCR | Android/Django private uploads, pypdf/Pillow validation, HTTPX multipart client, leased PostgreSQL worker, JSON result persistence | Upstream OCR checkout missing; Tesseract selected/Paddle disabled in launchers; upstream framework/engines/versions not independently verified |
| Reports | ReportLab, private draft download, MediaStore/SAF/FileProvider/open/share | ReportLab 5.0.1; draft export debug-only; approved REST PDF delivery missing |
| Maps/care | MapLibre, MapTiler, OSM Overpass, Wikimedia Commons; verified directory and gated booking | MapLibre 13.7.1 declared; provider availability/actual enabled booking unverified |
| Development/tests | Gradle/AGP, Git/GitHub, PowerShell/Python/ADB, JUnit/MockWebServer/Compose/Espresso, Django/unittest/pytest | Gradle 8.13, AGP 8.13.2; local supervisors exist; no qualified production deployment/CI gate |

Primary evidence: `gradle/libs.versions.toml`, `app/build.gradle.kts`, `backend/requirements.txt`, `backend/vedaahar_backend/settings.py`, `backend/.venv/Lib/site-packages/*dist-info/METADATA`, and the paths in the detailed stack report. Metadata is not proof of a deployed package set. The observed Django 5.1 series is past vendor extended support, which ended 3 December 2025 ([official support table](https://www.djangoproject.com/download/)); changing a requirements pin alone does not upgrade the environment.

## Component completion and implemented behavior

“Working features” below means **concrete behavior represented in current code**, unless explicitly described as an observed run. No complete feature was freshly executed. This avoids treating code presence as a successful live test. Each row's exact five-dimension inputs and confidence are in the scorecard; readiness confidence is Low throughout.

| Component | Completion % interval | Working features represented in code | Pending work | Critical issues / limits |
|---|---:|---|---|---|
| C01 Android frontend and UI/UX | 50.0–85.0% | Compose navigation, patient dashboards, state/repository patterns | Complete doctor/store/reminder actions; accessibility/device regression | Mocked or empty reachable controls; no qualified release journey |
| C02 Django backend and REST APIs | 54.4–89.4% | Real auth/profile/assessment/plan/voice/document/care routes and serializers | Close review/PDF contracts; production configuration and error consistency | Review transition invariants differ; synchronous graph |
| C03 PostgreSQL database and models | 58.1–93.1% | Django models, JSON snapshots, constraints, migration files, PostgreSQL worker locks | Prove chosen DB/migrations/restore in isolation and staging | Live server/version/migration state Unverified; revision provenance gap |
| C04 Authentication and session management | 61.3–96.3% | Patient registration/login, bounded refresh, saved-session retry, ownership guards | Revocation/rate/backup policy and fresh outage/device regressions | No current blanket session-restore bug established; local API unreachable in probe |
| C05 Patient profile management | 63.8–98.8% | Authenticated profile CRUD/cache, safety fields, content-version snapshots | Verify old/new profiles, unknown-vs-none values and race cases | No new current profile corruption reproduced; private backup policy incomplete |
| C06 Text-based Dosha assessment | 63.8–98.8% | Question/option UI, local drafts/results and canonical sync | Current device/restart/accessibility and source-bound acceptance | Scoring authority remains client-side; no verified current full journey |
| C07 Voice-based Dosha assessment | 56.9–91.9% | WAV capture/playback, signed gateway contexts, bilingual adapters, explicit confirmation | Qualify selected model environments, readiness/accuracy/resource/fallback cases | Private service probe unsuccessful; Windows/runtime dependencies |
| C08 Prakriti, Vikriti, and Agni scoring | 63.8–98.8% | Shared native Prakriti/Vikriti/Agni functions and result stores | Fresh parity/edge/answer-bank provenance tests and stated clinical limits | Client results are not independently recomputed by Django |
| C09 LangGraph and LangChain workflow | 54.4–89.4% | Twelve-node LangGraph, deterministic diet helpers, run/plan persistence | Unified review handoff, execution timeout/restart recovery | No connected generative LLM; no durable graph checkpoint/worker |
| C10 RAG and ChromaDB integration | 53.1–88.1% | PDF ingestion, MiniLM/Chroma, active lifestyle retrieval, stored 1,532-record index | Evaluate source support and reproduce corpus/model/index build | Retrieved citations are marked unverified; richer protocol disconnected |
| C11 Personalized diet generation | 54.4–89.4% | Food restrictions/alias logic, portions, timetable, validation/replanning | Qualify supported conditions/targets/data and consistent report context | 57-row demo data; fixed activity multiplier; not comprehensive clinical rules |
| C12 Personalized lifestyle recommendations | 49.4–84.4% | Patient-specific routine templates, RAG excerpts, fallback/review flags | Grounding evaluation and doctor-reviewed guidance lifecycle | First traceable source can be cited without proving recommendation support |
| C13 Medical document upload and OCR | 36.3–85.0% | Real upload/staging/history UI; private storage/validation; queue/client/persisted extraction contract | Restore actual OCR service; exercise extraction/retry/deletion; optional review merge | Referenced upstream checkout missing; readiness probe unsuccessful |
| C14 Doctor registration and verification | 41.9–76.9% | Backend registration/certificates/profile; independent verifier transitions/audits | Real Android identity/verification flow and fresh credential/privacy tests | Android doctor login is local state; actual external credential accuracy Unverified |
| C15 Doctor review and approval | 33.1–68.1% | Assigned-doctor REST queue/decision records and separate strong snapshot workflow | Repair revisions; unify invariants; connect real mobile review and final artifacts | D01/D02 confirmed source defects; client/workflow gaps |
| C16 Community Care and hospital directory | 56.9–91.9% | Real directory/map/discovery/geocoding/provider budgets and booking code | Fresh provider/fallback checks; intentionally enable scoped verified booking | Booking defaults disabled; discovery is not verified/bookable care |
| C17 Ayurvedic Store/product integration | 15.6–50.6% | Twenty-item static product display/search/categories and in-memory quantity UI | Explicit demo label or real catalog; later checkout/orders/stock/payments | No real commerce integration or persisted cart/fulfillment |
| C18 PDF generation and downloading | 53.8–88.8% | Assessment/standalone final renderers; real debug draft PDF bytes and private/public export | Connect immutable approved artifact to REST and release Android download | Approved route is JSON; sample/draft/final paths differ |
| C19 Security and patient data protection | 38.1–73.1% | JWT, ownership/session partitions, private document storage and bounded validators | Durable consent/withdrawal, token backup, quotas/revocation, retention and release checks | Preselected local-only consent; purge gated; deployment privacy assurance missing |
| C20 Automated and end-to-end testing | 46.9–81.9% | Unit/HTTP/negative/device/isolated worker test source and stored result artifacts | Current source-bound suites/coverage/full care journey and CI gates | Stored 348-test Android run is historical; no complete current release proof |
| C21 Deployment and production readiness | 15.6–50.6% | Gradle release type/HTTPS URL guard, WSGI entry and local service/ADB supervisors | Actual production server/TLS/signing/model/storage/DB/monitoring/recovery pipeline | No qualified public deployment; all three local probe attempts unsuccessful |

## Evidence and testing assessment

The repository was recursively inventoried, with source/dependency/configuration review and targeted reinspection of patient/doctor/product/consent/session/assessment/agent/worker/report integration. Existing user fixes were included; a route named `voice_assessment_placeholder` actually opens the implemented VoiceAssessmentScreen and is **not** evidence that voice is only a placeholder. `PrivateDocumentStorage.url()` intentionally rejects public URLs; its NotImplementedError is a protection boundary, not an OCR defect.

Stored Android JUnit XML records **47 suites / 348 tests / 0 failures / 0 errors / 0 skipped**, timestamped **1 November 2026 around 12:55 IST**. The XML was parsed as historical evidence only; it does not bind every compiled source/dependency to today's dirty tree. Additional source/historical evidence covers session recovery, negative JWT/ownership cases, assessment sync, voice matching/parity, medical upload/worker contracts, diet restrictions and PDF behavior. Some suites are mock/model-free; overlapping counts were not added together.

No current complete coverage report, full approved-care acceptance run, signed release run or model-accuracy qualification was established. Therefore T/F are **Unverified [0,100]** in the scorecard. A passing unit XML does not imply 100% coverage, a healthy server, clinically sound output or production readiness.

Current GET-only probes used configured loopback origins, no inherited proxy, bounded timeouts and private credentials only internally where required. Django unauthenticated document listing, voice capabilities and OCR readiness returned no valid response to this audit environment. No inference, upload, patient record query, service startup or application test execution followed. This observation cannot distinguish stopped services, connectivity, response/timeout problems or application faults, and is not a reason to erase sessions.

## What is already implemented, repaired or intentionally bounded

- **Session restoration:** `auth/AuthRepository.kt:34` retains credentials for transient network/server/malformed responses and clears them for explicit invalid-session responses; `AuthViewModel.kt:34` has RestoreUnavailable handling. Tests cover timeout/outage/logout/account-switch cases. A generic statement that session restoration is still broken would ignore the current code. Fresh execution remains necessary.
- **Allergies/restrictions:** ingredient/alias/intolerance filtering, uncertain composition handling, patient-context projection, unknown-vs-none fields and safety regressions are present. Do not classify this entire feature as missing. Comprehensive clinical rules and report/target qualification are still incomplete.
- **Database synchronization:** submission IDs, content versions, owner-filtered records and stale-input guards exist. The concrete confirmed break is revision assignment/run lineage, not absence of profile/assessment synchronization.
- **Doctor credential verification:** backend independent verifier permissions, revision-checked transitions and credential-review audit data exist in `backend/apps/community_care/services.py:127`. This is meaningful manual verification infrastructure; it is not proof that credentials in a live directory are accurate or that Android registration is connected.
- **Voice safety:** deterministic answer matching and explicit user confirmation preserve shared native scoring. No LLM chooses the patient's answer. A disabled optional LLM profile is not a blocker to completing the existing assessment.
- **Medical privacy:** originals have opaque private storage keys and bounded validation; worker commits use leases/tokens/revisions. Permanent purge is intentionally gated and OCR remains unverified; automatically merging it into care inputs would remove an existing protection.
- **Booking:** real backend/mobile code exists behind verification/affiliation/feature gates. Disabled rollout is not necessarily a broken implementation.
- **Report content:** recent source/tests address patient context and restriction propagation. The separate final-delivery and approval gaps remain; no new patient/report content mismatch was reproduced in this audit.

## Five most critical blockers

1. **P0-01 — Unreproducible current acceptance baseline:** declared/installed runtime drift and unsuccessful local probes prevent current verification. Establish source-bound synthetic patient flow in one selected environment.
2. **P0-02 — Review correctness:** REST approval lacks unified content/freshness invariants; request-changes loses assignment/provenance. These are the two confirmed source-level critical defects.
3. **P0-03 — Approved final PDF:** the route returns metadata rather than PDF bytes and has no release Android delivery path.
4. **P0-04 — Doctor mobile integration:** screens and identity state use fixtures/local mutations despite real backend APIs.
5. **P0-05 — OCR dependency:** referenced service checkout missing. Restore and qualify it, or explicitly exclude OCR from the initial demo/core MVP.

The first four affect the care-MVP critical path. The OCR blocker is conditional on including OCR; it should not delay a clearly scoped text-only care MVP. Full issue-level evidence/root causes and solutions are in D01–D24 in the task ledger. “Suspected” performance risks are not counted as reproduced bugs.

## Production readiness gates

**Public release is blocked. None of these twelve gates is fully certified with current evidence.** Partial source controls are credited in the scorecard; that does not imply zero implementation or 0% code completion. Release is a gate decision, not an average.

| Gate | Present evidence | Missing acceptance / decision |
|---|---|---|
| 1. Android release APK/AAB | Gradle release type, API 36/min 24, explicit HTTPS URL guard; main cleartext disabled | Protected signing/reproducible artifact, release API bindings, installed/upgrade/device acceptance; final approved actions enabled |
| 2. Backend hosting | Django WSGI and development runserver/local supervision | Production server/process topology, fail-closed environment, rollout/rollback, actual hosted acceptance |
| 3. PostgreSQL production | ORM, constraints/migrations, lock-aware workers | Proven selected runtime/migrations, isolated least-privilege roles/networking, backup and restore qualification |
| 4. AI reliability | Validated deterministic graph, structured diet, retrieval fallback, run IDs | Input completeness/approved snapshot invariants, current regression, bounded cold/warm performance and restart behavior |
| 5. Voice/OCR service hosting | Voice adapter checkout and private clients/supervisors; OCR client/queue | Missing OCR source; qualified runtime/model/binary provisioning, private deployment/resource/restart/health; Windows speech topology |
| 6. Secure file storage | Private medical root and bounded download/upload; no public medical URL | Actual target ACLs/encryption policy, final artifact lifecycle, retention/purge/backup and recovery evidence |
| 7. Auth/authorization | Patient JWT, ownership/session partitioning, verified assigned-doctor checks | Revocation/rotation/rates/password consistency, restore/account-switch regressions and review transition invariants |
| 8. HTTPS/API security | Release URL and cleartext guards, Django middleware | Live TLS/proxy/hosts/DEBUG/secrets settings and deployment checks; quotas/error sanitization verified at target |
| 9. Doctor credential verification | Independent verifier workflow and credential-review audit schema | Real mobile registration/verification state, operational evidence/SOP for credentials and revocation, actual role tests |
| 10. Privacy/consent | Patient-local onboarding and consent screen; some no-backup private files | Intentional consent defaults, durable versioned receipts/withdrawal and honest policy text; token backup/transfer and data-retention policy |
| 11. Monitoring/backups/recovery | Local logs/process status and leased OCR attempts | Sanitized production metrics/alerts, operational owners, DB/file/model restore, service failure and rollback rehearsal |
| 12. CI/CD and automated acceptance | Substantial unit/API/device/worker test source and old results | Current source/env-bound runs/coverage, full patient→doctor→final PDF, automated required checks and staged release evidence |

Django's official checklist calls for production settings checks, a production server, secrets/DEBUG/HTTPS handling and backup/error-reporting review ([deployment guidance](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)). Android backup includes SharedPreferences by default unless appropriately controlled, while no-backup directories are excluded ([platform guidance](https://developer.android.com/identity/data/autobackup)). The project's empty/template backup rules therefore deserve explicit policy work; this is not a claim that an actual data leak occurred.

The consent UI references ABDM/DPDP and withdrawal, but a local boolean is not a demonstrated backend integration or compliance certification. No legal determination, patient-data breach claim, credential authenticity guarantee or clinical validity finding is made by this software audit.

## Architectural weaknesses and sequencing implications

The largest weaknesses are divergent approval state machines, a severed revision/artifact lineage, mocked doctor identity/consumer paths, external services provisioned through machine-specific unpinned environments, and synchronous generation without a qualified restart/resource contract. Source/version/provenance and operational acceptance are uneven across modules.

These do **not** justify a broad framework migration. The existing Kotlin/Compose, Django/ORM, PostgreSQL and deterministic graph can support the scoped MVP once their contracts are connected. Add queues/cloud object storage or another vector service only when deployment/privacy/measurement requirements justify them. Keep test fixtures and old report examples away from real-success UI paths.

Performance risks include model cold loading, synchronous graph work, repeated CSV processing, provider budgets, DB/query concurrency and file/PDF memory costs. No measured bottleneck, throughput or p95 latency was established. First collect bounded synthetic measurements, then optimize the actual limiting stage.

## Answers to the twelve development questions

1. **How much is complete?** The static implementation checklist is 82.3–83.8%; overall five-dimension evidence interval is 49.9–85.7%, Low confidence. A defensible exact working-completion number is unavailable.
2. **Which features are fully functional?** None is newly certified end-to-end by this audit. Patient identity/profile/text scoring/sync, draft planning/PDF and service adapters have substantial code and past evidence; the historical XML records successful test outcomes for its recorded run only.
3. **Which are partial?** All 21 have some unverified or missing acceptance. Most material gaps are doctor mobile/review/revision/final delivery, OCR upstream availability, commerce, privacy/recovery and production operation.
4. **Which are implemented but disconnected?** Real doctor backend vs mock Android; standalone approved report vs REST metadata; richer RAG protocol vs active simple retriever; optional Ollama/Hindi Whisper profiles vs current gateway; disease-screening artifacts vs live planning; OCR reviews/verified merge vs upload results.
5. **Biggest architecture weaknesses?** Conflicting approval invariants, lost revision provenance, disconnected consumer/artifact boundaries, environment drift and unqualified execution/deployment recovery.
6. **Five most critical blockers?** P0-01 through P0-05 above; only P0-02 contains the two confirmed critical source defects. Distinguish missing integration from reproduced runtime bugs.
7. **Develop next?** Establish a trustworthy baseline, repair unified review/revisions, complete approved PDF and real doctor UI, then qualify safety/privacy/tests and deployment.
8. **Postpone?** Commerce/payment, advanced LLM help/autonomous agents, exposing experimental diagnosis, automatic OCR-to-care merge and scale rewrites. Finish visible optional stubs selectively after the core.
9. **Complete the MVP?** Real patient + real verified doctor + correct versioned review + final PDF, current restriction/identity tests and operable safe hosting. Exclude voice/OCR/store explicitly if not ready.
10. **Before public release?** Satisfy all twelve gates with current evidence and operational owners, including consent/retention, credential review, TLS, backups/restore, signed build and enabled optional services.
11. **Fastest realistic stable path?** A limited synthetic draft demo is estimated at 48–80 developer-hours under accessible-runtime assumptions; core hosted care MVP at 360–624 h base. Full P0/P1 package including voice/OCR qualification is 400–704 h base, approximately 480–850 h with contingency. These are planning ranges, not deadlines or promises.
12. **Immediate next task?** **P0-01: create a reproducible, synthetic patient-flow baseline bound to exact source/environment/device identity.** First application-code repair after preflight: P0-02 review transition invariants and revision lineage with focused regressions.

## Audit constraints and preservation

The read-only investigation used source/configuration/metadata, stored-result parsing, aggregate/reference-index queries and bounded existing-service GET probes. No application tests, model loads/inference, package installs, migrations, new services, uploads, patient-data queries or destructive commands were executed. Secrets and historical patient/login payloads are not reproduced. Only the four requested Markdown reports were added; before/after hashes protect existing source/configuration and previous reports. Completion inputs, effort ranges and confidence should be updated only when new evidence closes the stated gaps.
