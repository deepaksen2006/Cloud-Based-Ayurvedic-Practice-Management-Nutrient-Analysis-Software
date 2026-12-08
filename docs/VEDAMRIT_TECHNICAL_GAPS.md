# VedAmrit: technical gaps and completion criteria

Audit date: **5 November 2026 (Asia/Calcutta)**. Repository: `D:/VedAmrit`; inspected HEAD `442d073b3ca23951bfc1bf592698029c03965aab` plus the existing local working tree. Companion documents: [technology inventory](VEDAMRIT_TECH_STACK.md) and [architecture](VEDAMRIT_ARCHITECTURE.md).

Findings below come from source/configuration, local dependency metadata, and limited read-only SQLite inspection. They are **not reproduced runtime failures or penetration-test results**. No source fixes, package changes, migrations, builds, model execution, tests, or service startup were performed. Suggested completion criteria are future work, not checks claimed to have passed.

Priority meanings: **P0** blocks the described production/approved-care journey; **P1** is an important correctness, security, or operational issue; **P2** is a completeness/maintainability gap. Implementation classification and runtime verification are kept separate.

## Prioritized findings

### G01 — P0: approved-report endpoint does not deliver a PDF

**Classification: Partially implemented.** `GET /api/agentic/plans/{id}/report/` checks approval, then stores an `agentic://wellness-plans/{id}/final-report` reference and returns serialized JSON. The serializer's `report_reference` points back to that same JSON route. It does not call the final ReportLab renderer, open a file, or return PDF bytes. Android's concrete PDF client targets the separate development-only draft route.

**Evidence:** `backend/apps/agentic_reports/views.py:345`; `services.py:267`; `serializers.py` (`FinalReportSerializer`); `app/src/main/java/com/example/vedaahar/network/DraftPdfApi.kt`; `agentic/PatientDraftPdfActions.kt:29`; `backend/agent_engine/services/final_report.py`.

**Effect:** the requested journey from doctor approval to final personalized PDF download is incomplete. Standalone final-PDF code and bundled example assets do not close this gap.

**Completion criterion:** approval produces a content/version-bound private final artifact; an authorized endpoint returns or streams those exact PDF bytes; Android has a release-enabled final-report client and handles download/open/share failures. A future end-to-end check should verify patient/doctor authorization, stale approval rejection, artifact identity, and actual PDF response content.

### G02 — P0: Android doctor workspace is mocked

**Classification: Partially implemented.** DoctorRepository returns sample consultations/diet plans; DoctorViewModel login/register/availability/online functions mutate local state. DoctorApiContract contains a commented interface, not an active Retrofit service. There is no connected mobile client for the agentic doctor review queue/actions.

**Evidence:** `app/src/main/java/com/example/vedaahar/doctor/data/DoctorRepository.kt:6`; `doctor/data/DoctorApiContract.kt:3`; `doctor/viewmodel/DoctorViewModel.kt`; `AppNavigation.kt:414`; real backend review routes in `backend/apps/agentic_reports/urls.py`.

**Effect:** a visible doctor login/dashboard does not prove authentication, verification, patient assignment, editing, or review submission. Backend doctor APIs and patient directory screens do exist independently.

**Completion criterion:** connect real doctor identity/session restoration and assigned review APIs, replace fixture data, expose real decisions/edits/status/error handling, and verify that unverified/unassigned doctors cannot read or approve another patient's plan.

### G03 — P0: two approval mechanisms enforce different rules

**Classification: Partially implemented.** `TwoReportWorkflow.approve` requires reviewer details, explicit approval, successful validation, and a content-bound snapshot/hash. Django `record_doctor_review` creates a review and sets doctor_status without invoking that workflow, checking current profile/assessment versions, or rejecting failed plan validation. The REST approval view checks verified doctor/active assignment, which is useful authorization, but does not add those content-safety/freshness checks. The final metadata route only checks APPROVED.

**Evidence:** `backend/agent_engine/services/report_workflow.py:154`; `:191`; `backend/apps/agentic_reports/services.py:242`; `views.py:265`; `views.py:345`; `generation.py` (`inputs_current`).

**Effect:** a status recorded by the REST API is weaker than a valid approval in the standalone PDF workflow. Rejected/changed/stale/failed content is not protected by the same transition invariants. Review writes are atomic but do not refetch/lock the plan as a consistent decision state machine.

**Completion criterion:** one authoritative review/finalization service enforces allowed transitions, active assignment, validation, fresh inputs, immutable approved content/version/hash, and atomic competing decisions. Wire both HTTP and PDF paths to it. Verify stale, failed, rejected, concurrent, and edited-content cases before enabling approved delivery.

### G04 — P1: request-changes creates a disconnected revision

**Classification: Partially implemented; concrete source-level integration defect.** DoctorRequestChangesView records feedback then calls `create_plan_revision` with validation/workflow changes only. The helper creates a new WellnessPlan without copying `assignment`, and defaults `agent_run` to None. The assigned-doctor lookup filters by `assignment__doctor` and active assignment. No revised content is generated by this route; diet/lifestyle content is copied from the parent.

**Evidence:** `backend/apps/agentic_reports/views.py:288`; `services.py:205`; `views.py:166`; `models.py` (`WellnessPlan.assignment`, `agent_run`).

**Effect:** the new revision is expected to disappear from the assigned doctor's authorized detail/queue path, and generation/version-dependent eligibility is lost. This is a static inference from explicit fields and filters, not a reproduced API run.

**Completion criterion:** revision creation preserves authorized ownership/assignment, explicitly records provenance/current input versions, and applies reviewed edits or a defined regeneration step. Verify request-changes → revised plan → same assigned doctor's review → approval → final PDF as one journey.

### G05 — P0 for deployment: manifests and local backend environments disagree

**Classification: Configured intentions differ from installed metadata.** Python 3.12 is declared, but both backend environments record Python 3.13.14. `backend/.venv` contains Django 5.1.4/DRF 3.15.2/SimpleJWT 5.3.1 while requirements declare 5.2.18/3.18.3/5.5.1. PostgreSQL adapter, Pillow, dotenv, and some security constraints also differ. The second `.venv313` adds further drift.

**Evidence:** `.python-version`; `backend/requirements.txt`; `backend/security-constraints.txt`; `backend/.venv/pyvenv.cfg`; `backend/.venv313/pyvenv.cfg`; the respective `Lib/site-packages/*dist-info/METADATA` files. Full comparison is in the stack report.

**Currency:** Django 5.1 ended extended support on **3 December 2025** ([official Django release notice](https://www.djangoproject.com/weblog/2025/dec/03/django-60-released/)). Thus the observed local Django version is outside vendor support on this audit date. This statement is not a claim that a specific vulnerability was exploited.

**Completion criterion:** choose one supported Python/framework combination, produce a resolved repeatable dependency set, qualify it in an isolated environment, and verify deployment uses that interpreter/package set. Directly imported `requests`, LangChain core/splitters, and other required direct dependencies should be declared explicitly. Re-run appropriate tests and a current dependency audit in that selected environment; do not infer compliance from a constraints file alone.

### G06 — P0 for OCR readiness: external VedOCR checkout is missing

**Classification: Partially implemented system / upstream Unverified.** Launchers point to `C:/Users/Care/OneDrive/Desktop/vedocrfinal/vedocr`, which was absent during inspection. VedAmrit's HTTPX client, private storage, PostgreSQL queue, and result contracts exist. The OCR app, Tesseract/Paddle implementation, engine versions, rasterization, preprocessing, language packs, and medical extraction code are not available for current verification.

**Evidence:** `scripts/local_vedamrit.py:322`; `scripts/run_local_medical_documents.py:25`; `backend/apps/medical_documents/ocr_client.py:51`; `processing.py:150`. Launchers pass Tesseract configuration and `PADDLE_ENABLED=false`; they do not prove an active Paddle fallback.

**Completion criterion:** supply a version-controlled/locatable service distribution with a reproducible dependency/model/binary manifest, maintain the authenticated bounded contract, and establish service readiness and extraction behavior on non-sensitive fixtures. Historical readiness documents cannot substitute for current source/runtime qualification.

### G07 — P0 for production: development infrastructure is not a deployment

**Classification: Partially implemented operations; production infrastructure not found.** Main Django startup uses runserver; local PowerShell/Python scripts supervise Windows processes. WSGI exists but no production application server/supervisor/reverse proxy configuration is provided. No Docker/Compose, Kubernetes, IaC, CI/CD workflow, or production monitoring/backup automation was found. These technologies must not be marked implemented, or automatically marked planned merely because they are common choices.

Settings allow development defaults, including a fallback secret and DEBUG enabled unless configured otherwise. Production cookie flags change with DEBUG, but explicit HTTPS redirect/HSTS settings are absent. Android release requires an explicit HTTPS API URL and disables draft export; release signing and successful release packaging remain Unverified.

**Evidence:** `backend/vedaahar_backend/settings.py:12`; `wsgi.py`; `scripts/local_vedamrit.py:156`; `.idea/gradle.xml`; `app/build.gradle.kts:158`; main/debug network security XML; recursive infrastructure inventory.

**Completion criterion:** define an actual target environment and service manager, validated required secrets/configuration, TLS/proxy rules, migrations procedure, private storage permissions, worker restart/readiness, model provisioning, backup/restore, release signing, and deployment health verification. Docker is one possible packaging choice, not a prerequisite established by this audit.

### G08 — P1: token persistence and backup policy need hardening

**Classification: Fully implemented storage with a security-policy gap.** JWT access/refresh tokens are stored in ordinary private SharedPreferences. The declared AndroidX Security Crypto dependency is unused. Manifest `allowBackup=true` and the two backup XML files retain template content without explicit token/profile exclusions. New upload/PDF files already use no-backup directories, which does not change SharedPreferences backup policy.

**Evidence:** `app/src/main/java/com/example/vedaahar/network/AuthTokenStore.kt:15`; `PatientSession.kt`; `app/src/main/AndroidManifest.xml`; `app/src/main/res/xml/backup_rules.xml`; `data_extraction_rules.xml`; `gradle/libs.versions.toml`.

**Effect:** app-private storage and patient cache partitioning provide useful isolation, but do not establish encrypted-at-rest token protection or an intentional backup/restore policy. No extraction or backup attack was attempted.

**Completion criterion:** define the credential threat model, use an appropriate platform-keystore-backed design where required, explicitly control token/health-data backup and device transfer, and verify logout/session restoration/restore behavior. Avoid assuming the presence of a security dependency supplies encryption. AndroidX deprecated Security Crypto APIs in 1.1.0 ([official release notes](https://developer.android.com/jetpack/androidx/releases/security)); adding the old alpha API is not automatically the right fix.

### G09 — P1: authentication controls are uneven across endpoints

**Classification: Core authentication implemented; defense layers partial.** Voice endpoints have explicit throttles. Global DRF authentication is configured, but default throttle classes/rates are not. Patient login/register, expensive graph generation, and document-upload views lack equivalent configured throttles/quotas. Access lifetime is 8 hours and refresh lifetime 14 days; refresh rotation/blacklisting and a server-side logout/revocation route were not found. Patient registration validates Django password rules, whereas doctor registration's create path does not call `validate_password`.

**Evidence:** `backend/vedaahar_backend/settings.py:105`; `backend/apps/authentication/views.py`; `serializers.py`; `urls.py`; `backend/apps/doctors/serializers.py` (`DoctorRegisterSerializer`); `backend/apps/voice_gateway/views.py:25`; `backend/apps/medical_documents/views.py:27`; `backend/apps/agentic_reports/views.py:180`.

**Completion criterion:** define endpoint-appropriate login/generation/upload limits, consistent password validation, and token revocation/session policy. Verify enforcement under the chosen deployment/cache topology; the default local Django cache is not a distributed rate-limit service. This audit does not claim a working abuse exploit.

### G10 — P1: canonical assessment integrity stops at client-supplied results

**Classification: Implemented, intentional trust boundary with an unresolved assurance limit.** The backend requires result structures, scores, ownership, and saved content versions; Android remains the scoring authority. It does not independently recompute Prakriti/Vikriti/Agni from raw answers. Hashes establish that content is unchanged, not that a legitimate scorer produced it.

**Evidence:** `backend/apps/agentic_reports/serializers.py:117`; `assessment_sync.py`; `backend/agent_engine/assessment_adapter.py`; Android `assessment/CanonicalAssessment.kt`, native scoring engines.

**Completion criterion:** document this trust decision. If server-authoritative scoring is required, introduce a versioned raw-answer/scorer contract with parity tests and compatible migration, rather than silently duplicating/scoring differently on the server. This is an assessment-provenance issue, not a verified authentication bypass.

### G11 — P1: recommendation scope is narrower than clinical personalization

**Classification: Partially implemented clinical constraints.** The condition agent explicitly says condition-specific dietary rules are not implemented. There is real ingredient/allergen/intolerance/diet-preference filtering and validation, but a 57-row demo food CSV plus string-based restrictions is not a comprehensive clinical knowledge base. Energy calculation uses a fixed activity factor 1.375 despite an activity-level profile field; missing metrics have a default baseline. Disease screening code/artifacts are not connected to the actual graph/API and have no verified performance here.

**Evidence:** `backend/agent_engine/agents/conditions.py:4`; `agents/food_filter.py`; `services/food_restrictions.py`; `services/nutrition_calculator.py:33`; `data/demo_foods.csv`; `ml/disease_predictor.py`; `graph.py`.

**Completion criterion:** explicitly define supported wellness use cases and input completeness, curate/version source data, represent clinical restrictions in an auditable schema, and obtain appropriate review before making clinical efficacy or diagnosis claims. Validate personalized targets against the actual input fields. Treat the decision-tree component as experimental until it has an intended integration and independent evaluation.

### G12 — P1: retrieved passages do not verify recommendations

**Classification: Retrieval implemented; grounding assurance partial.** The active lifestyle path retrieves top-five passages without the richer protocol in `rag_service.py`. `_source` uses a topic match or the first traceable source as fallback, and marks `verified=False`. Conditional Python templates create recommendations regardless of whether those passages entail them; retrieval failure yields a review-required non-RAG fallback.

**Evidence:** `backend/agent_engine/agents/lifestyle.py:15`; `:37`; `agents/ayurveda_rag.py`; `rag/retriever.py`; disconnected `rag/rag_service.py` and `prompts/rag_query_templates.py`.

**Effect:** an index count, source filename, or citation is not proof of supported/clinically sound advice. No passage-level grounding or retrieval-quality evaluation was run.

**Completion criterion:** use one explicit retrieval/grounding policy, retain exact evidence/provenance, distinguish unsupported suggestions, and evaluate retrieval relevance/support independently. Record model revision, corpus/license provenance, and index-build metadata. The current ignored index must be rebuilt/provisioned for new environments; index existence alone does not qualify a deployment.

### G13 — P1: OCR output is isolated from verified patient/planning data

**Classification: Partially implemented workflow.** OCR results persist as `MedicalDocument.extracted_json` with review-required flags. A DocumentReview model exists, but no review endpoint is routed; the DB constraint forces `verified=False`. No agent-generation caller reads these results, so clinical document details do not become validated profile/assessment inputs.

**Evidence:** `backend/apps/medical_documents/models.py` (`DocumentReview`, `meddoc_unverified_only`); `urls.py`; `ocr_contracts.py`; `processing.py:111`; `backend/apps/agentic_reports/services.py:74`; `backend/agent_engine/contracts.py`.

**Completion criterion:** define an explicit patient/doctor correction/verification process and provenance/conflict rules before any opt-in merge into planning inputs. Preserve raw extraction and reviewer edits separately. Do not automatically treat OCR medication/lab strings as authenticated clinical facts.

### G14 — P1: deletion does not mean physical purge

**Classification: Deliberately gated partial lifecycle.** `MEDICAL_DOCUMENT_PURGE_ENABLED=False` and retention seconds are unset. Deletion requests revoke ordinary access/processing, but originals and extracted data await the gated retention/reconciliation path. DocumentReview schema and orphan-reconciliation code do not imply an operational retention process.

**Evidence:** `backend/vedaahar_backend/settings.py:157`; `backend/apps/medical_documents/services.py:88`, `:103`; `views.py:124`; `storage.py`.

**Completion criterion:** define retention/storage/backup policy and user-facing deletion semantics, validate actual Windows or production filesystem ACLs, and qualify bounded purge/reconciliation operations. Preserve the existing gate until that policy is established. Neither policy approval nor purge execution was requested/performed in this audit.

### G15 — P1: long-running graph work is synchronous and not restartable

**Classification: Implemented synchronous path; durable execution missing.** AgentRun/generation IDs support request deduplication and status recovery, but graph execution still occurs inside the HTTP process. LangGraph is compiled without a checkpointer. Android has a 180-second agent read timeout. A process crash during generation does not have a configured queue worker/checkpoint resume path. The OCR worker is a separate, more durable DB queue implementation and should not be mistaken for an agent worker.

**Evidence:** `backend/apps/agentic_reports/services.py:126`; `generation.py`; `backend/agent_engine/integration_service.py` (`graph.invoke`); `graph.py:160`; `app/src/main/java/com/example/vedaahar/network/ApiClient.kt`.

**Completion criterion:** decide acceptable request duration and concurrency. If durable generation is required, add an explicit worker/recovery model with idempotent artifacts/results, cancellation/timeouts, and failure-state transitions. Verify duplicate, timeout, restart, and stale-input cases. Adding Celery/Redis is an option, not an already implemented technology.

### G16 — P1: voice deployment is environment-dependent and incompletely locked

**Classification: Assessment integration implemented/configured; runtime and portability Unverified.** HTTP and inference use different local Python environments; inference is configured to Python 3.14.3 with Torch 2.14.1 and torchaudio 2.11.0. Optional dependencies are unpinned, and model revisions are optional/unset. IndicConformer uses `trust_remote_code=True` with offline/cache-only loading. English TTS depends on Windows/.NET/System.Speech and a local C# host build. Hindi Whisper is an explicit unused fallback; current Android/Django clients reject a different Hindi profile. Ollama/Gemma help is absent from the configured profile set and current gateway purpose.

**Evidence:** `backend/.env` (profile/path configuration inspected without reproducing credentials); `scripts/local_vedamrit.py:156`; `D:/vedamrit-voice-assistant/pyproject.toml`; `voice_service/asr/indicconformer.py`; `asr/whisper.py`; `tts/windows_english.py`; `settings.py`; `app.py`; Django `apps/voice_gateway/client.py:144`; Android `voice/VoiceGatewayRepository.kt:110`.

**Completion criterion:** pin and qualify compatible HTTP/model runtimes, model/cache revisions and hashes, Windows voice prerequisites or a portable replacement, startup memory/latency/concurrency, and decoder accuracy on approved fixtures. Define an explicit fallback contract before routing Hindi requests to Whisper. The package-version difference is a compatibility risk to test, not a failure observed by this audit.

### G17 — P2: observability and automated verification are incomplete

**Classification: Local logging/testing implemented; production automation missing.** Standard logs and owned-process status files exist, along with substantial unit/integration/device test source. No GitHub Actions workflow, current-run test results, production alerts, end-to-end telemetry, centralized error tracking, or backup/restore checks were established. Installed LangSmith/OpenTelemetry packages are not instrumentation evidence. AgentRun can store raw exception text and the view returns an error message, unlike the intentionally sanitized voice/OCR errors.

**Evidence:** recursive `.github`/infrastructure inventory; `backend/vedaahar_backend/settings.py`; `scripts/local_vedamrit.py`; `backend/apps/agentic_reports/services.py:135`; `views.py:199`; `backend/apps/voice_gateway/views.py:61`; `backend/apps/medical_documents/views.py:57`; test directories listed in the stack report.

**Completion criterion:** select required checks, run them in the selected environment, and automate the important journeys. Add sanitized structured errors/correlation IDs and the operational measurements needed for queue progress, inference readiness, generation failure, and artifact delivery. A successful historical report does not replace fresh verification.

### G18 — P2: stale/demo paths can overstate implementation completeness

**Classification: Deprecated or unused / partial UI.** Empty prompt/RAG modules coexist with working ingestion code. A richer RAG service is disconnected. Doctor samples, legacy local seed documents/scanner UI, bundled example report PDFs, and health-reminder samples remain. The active medical history is server-backed, while legacy code uses an unowned local store. The reminder Add action is empty, and no scheduled notification worker is configured. A root empty package-lock does not represent a Node application; Firebase ignore rules do not represent Firebase integration.

**Evidence:** `backend/agent_engine/prompts/` (four empty modules); `rag/embedding_service.py`; `rag/vector_store.py`; `rag/rag_service.py`; Android `document/MedicalDocumentStore.kt`; `document/ui/MyMedicalDocumentsScreen.kt` (`LegacyMyMedicalDocumentsScreen`); active `document/ui/ServerMedicalDocumentsScreen.kt`; `HealthReminderScreen.kt:80`; `DietAssessmentScreen.kt:139`; `package-lock.json`; `.gitignore`.

**Completion criterion:** label/remove unused/demo paths or route them intentionally; prevent them from appearing as implemented production features in README/pitches. Keep actual runtime entry points and dependency inventories explicit. Confirm any legacy sensitive-data lifecycle before migrating/removing it.

## Implementation claims that are supportable today

| Claim | Source-supported wording | Wording not supported by this audit |
|---|---|---|
| Android | Native Kotlin/Compose patient application with real API clients and local state | Fully production-tested application |
| Agents | LangGraph with twelve registered nodes and deterministic diet/lifestyle processing | Twelve autonomous LLM agents; LLM-generated main diet plan |
| RAG | MiniLM/Chroma retrieval and a local populated reference index | Clinically verified recommendations or guaranteed source entailment |
| Voice | Bilingual model adapters and a connected confirmation-based assessment flow | Every model is currently ready/accurate; automatic Hindi Whisper fallback |
| OCR | Real upload/storage/worker/client/contract/persistence code in VedAmrit | Current upstream FastAPI/Tesseract/Paddle stack verified or live |
| Doctor review | Assigned verified-doctor REST APIs and separate standalone approval/PDF machinery | Completed Android doctor workflow or unified approval invariants |
| PDFs | Actual development draft PDF generation/export plus standalone final rendering | Completed approved final-report REST PDF delivery |
| Databases | PostgreSQL configuration/ORM, optional SQLite, embedded Chroma | Verified live PostgreSQL version/migrations or synchronized SQL databases |
| Deployment | Local Windows/ADB supervision and Gradle build configuration | Docker/CI/CD/cloud deployment/production monitoring implemented |

## Suggested completion sequence

1. Resolve the environment/dependency selection and missing OCR service distribution so validation is reproducible.
2. Unify approval invariants and repair revision assignment/provenance; connect the real doctor client.
3. Connect approved final-PDF rendering/storage/download, then verify the full release journey.
4. Establish production configuration, storage/retention, credential/backup policy, service operation, and required automated checks.
5. Qualify recommendation grounding, voice accuracy/runtime/fallbacks, and any intended OCR-to-profile review integration within a clearly stated wellness scope.

The worktree already contained user modifications before this audit. Only the three requested Markdown reports were added; existing source/configuration and those user changes were preserved. All runtime success, clinical validity, performance, fresh vulnerability-scan results, and production deployment status not explicitly established above remain **Unverified**.
