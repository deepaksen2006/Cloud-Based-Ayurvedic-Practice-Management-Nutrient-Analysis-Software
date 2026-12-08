# VedAmrit: verified technology stack

Audit date: **5 November 2026 (Asia/Calcutta)**. Workspace: `D:\VedAmrit`. Branch: `agentic-ai-integration`; inspected HEAD: `442d073b3ca23951bfc1bf592698029c03965aab`, **including existing tracked and untracked local changes**.

Companion reports: [architecture and integration traces](VEDAMRIT_ARCHITECTURE.md) and [technical gaps](VEDAMRIT_TECHNICAL_GAPS.md).

## Scope, evidence, and status definitions

This is a source/configuration audit, not an execution certification. The repository was inventoried recursively; Python imports/ASTs, Kotlin imports, manifests, routes, models, service clients, workers, and important calling paths were inspected. The inventory included 133 main Android Kotlin files, 47 Kotlin unit-test files, 24 Android instrumentation-test files, and 50 Python test files across the backend and scripts. These are file counts, not passing-test counts. Generated builds, caches, virtual-environment package source, and output artifacts were excluded from application-source review; environment metadata was inspected separately.

No application code was changed, packages installed, migrations run, models loaded, inference performed, servers started, or application tests executed. Database inspection was limited to read-only SQLite schema/Chroma aggregate queries; no patient records or PostgreSQL data were queried. Secret values are intentionally omitted.

**Version evidence has three different meanings:** a manifest declares an intended dependency; `.dist-info/METADATA` identifies a package present in a particular local environment; neither proves that the deployed application uses that environment. Local `pyvenv.cfg` identifies the environment's recorded interpreter version. APK dependency resolution and production runtime versions remain **Unverified**.

| Status | Meaning in this report |
|---|---|
| Fully implemented | A concrete implementation and its callers exist for the stated scope, with no identified missing link in that scope. Runtime behavior remains Unverified unless separately stated. |
| Partially implemented | Substantial code exists, but a required flow, behavior, or integration is missing. |
| Configured but not integrated | A dependency, adapter, feature flag, or deployment setting exists without the relevant application integration/enabling. |
| Planned only | Found in plans/comments without an implementation. |
| Deprecated or unused | Compatibility, demo, unreferenced, empty, or superseded code; does not necessarily mean the upstream library is deprecated. |
| Unverified | The required source, exact version, runtime, or evidence is unavailable. This is an evidence qualifier, not a successful implementation status. |

Evidence abbreviations below are literal path prefixes: **A/** = `app/src/main/java/com/example/vedaahar/`; **B/** = `backend/`; **V/** = the separately located `D:/vedamrit-voice-assistant/`. Relative paths without a prefix are relative to VedAmrit. `path:line` identifies a source location. V/ is an external checkout, not code contained in this repository.

## A. Executive summary

VedAmrit is a **native Kotlin Android application** using **Jetpack Compose/Material 3**, Navigation Compose, ViewModels, StateFlow, and coroutines. Retrofit, Gson conversion, and OkHttp connect it to a **Python Django REST Framework API** authenticated with SimpleJWT. Patient-specific SharedPreferences and private files retain profiles, assessment drafts/results, generation state, document-upload recovery state, and downloaded draft PDFs. There is no verified Room database, DataStore, Hilt/Dagger/Koin container, or WorkManager integration.

The main server is a modular Django application using the Django ORM, PostgreSQL by default, and optional SQLite. The backend includes authentication, profiles, doctors, consultations/booking, community care, agentic reports, a voice gateway, and medical documents. JSON fields retain assessment snapshots, agent inputs/outputs, plans, validation, review records, and OCR results. Medical originals use a separate private filesystem root.

The recommendation engine is a **LangGraph workflow of ordinary Python functions**. It normalizes Android-computed Prakriti/Vikriti/Agni results, calculates nutrition targets, filters/ranks a 57-row local food CSV, builds and validates meal plans, retrieves Ayurvedic passages, and creates templated lifestyle suggestions. **No LLM provider or generative LLM call is connected to the main Django diet/lifestyle graph.** LangChain integrations provide PDF loading, chunking, Hugging Face embeddings, and Chroma retrieval. The local `ayurveda_sources` collection contains **1,532 indexed records with dimension 384**; this verifies stored index data, not retrieval quality or medical validity.

Voice assessment uses an authenticated Django gateway to a separate local FastAPI/Uvicorn service. Its configured profiles are Hindi IndicConformer, English faster-whisper, Hindi MMS TTS, and Windows English System.Speech. It deterministically matches spoken choices, asks the user to confirm, and uses the same Android scoring functions as typed assessment. Ollama/Gemma question-help code exists in the external service but is not enabled or exposed by the current Android/Django assessment path.

OCR upload/storage/queue/client/result-persistence code is substantial and connected inside VedAmrit. However, the configured VedOCR source directory is absent locally. Tesseract selection and Paddle disabling can be verified in launchers; the OCR service's actual FastAPI implementation, OCR libraries, extraction algorithms, and versions cannot be independently verified here. OCR results are **not** consumed by the diet-generation service.

The complete doctor-approved PDF journey is **partial**: Django review APIs exist, Android doctor screens use mock/local state, a development-only personalized draft PDF endpoint returns actual PDF bytes, and the approved-report endpoint returns JSON metadata pointing at an `agentic://` reference. Standalone final-report PDF code exists but is not wired into that REST endpoint.

## B. Technology stack table

| Layer | Technology | Version | Purpose | Implementation status | Evidence |
|---|---|---|---|---|---|
| Android | Kotlin, Jetpack Compose, Material 3 | Kotlin 2.3.0; Compose BOM 2024.09.00 declared | Native screens and UI state | Fully implemented; runtime Unverified | `app/build.gradle.kts:115`; `gradle/libs.versions.toml:1`; `A/AppNavigation.kt:95` |
| Android platform | Android SDK | compile/target 36; minimum 24; app 1.0/code 1 | Platform support | Fully implemented build configuration | `app/build.gradle.kts:115` |
| Android architecture | Navigation Compose, ViewModel, StateFlow, coroutines | Navigation 2.8.5; Lifecycle 2.10.0; coroutines 1.10.2 declared | Navigation, asynchronous work, presentation state | Fully implemented | `A/AppNavigation.kt:364`; `A/agentic/AgenticPlanViewModel.kt:59` |
| API client | Retrofit, Gson converter, OkHttp | 2.11.0, 2.11.0, 4.12.0 declared | JSON/multipart/binary REST calls | Fully implemented | `A/network/ApiClient.kt:12`; `app/build.gradle.kts:188` |
| Identity | SimpleJWT, Django auth, Android token store | See declared/installed table below | Bearer tokens, refresh, ownership, doctor roles | Fully implemented patient API path; doctor Android path partial | `B/apps/authentication/`; `B/apps/doctors/permissions.py`; `A/network/TokenRefreshAuthenticator.kt` |
| Backend | Python, Django, DRF | Python 3.12 declared / local env 3.13.14; Django 5.2.18 declared / local 5.1.4 | REST API and business services | Fully implemented source; environment drift | `.python-version`; `B/requirements.txt:9`; `B/.venv/pyvenv.cfg`; `B/vedaahar_backend/urls.py` |
| Primary data | PostgreSQL, Django ORM, psycopg2 | Server version Unverified; adapter below | Relational records and durable OCR queue | Fully implemented PostgreSQL path; live DB Unverified | `B/vedaahar_backend/settings.py:64`; `B/apps/medical_documents/processing.py:34` |
| Alternate data | SQLite | Runtime SQLite library version Unverified | Optional backend/test database; local DB file exists | Fully implemented fallback; insufficient for OCR worker | `B/vedaahar_backend/settings.py:63`; `B/db.sqlite3` |
| Orchestration | LangGraph | 1.2.12 declared and in local metadata | Twelve registered state-graph nodes | Fully implemented graph; no autonomous LLM-agent loop | `B/agent_engine/graph.py:125` |
| Retrieval | LangChain integrations, Sentence Transformers, Chroma | Detailed below | PDF knowledge ingestion and similarity retrieval | Fully implemented source/index; inference quality Unverified | `B/agent_engine/rag/ingestion.py`; `B/agent_engine/rag/retriever.py` |
| Reports | ReportLab | 5.0.1 declared and local | Assessment, standalone final, and REST draft PDFs | Partially implemented end-to-end delivery | `B/agent_engine/services/two_report_pdf.py`; `B/apps/agentic_reports/views.py:345` |
| Voice | External FastAPI/Uvicorn model service | Local HTTP env: FastAPI 0.148.0, Uvicorn 0.54.0 | Hindi/English STT/TTS and deterministic answer matching | Integrated assessment clients and configured profiles; runtime Unverified | `V/voice_service/app.py`; `B/apps/voice_gateway/`; `A/voice/VoiceGatewayRepository.kt` |
| Medical OCR | Private HTTP OCR adapter and PostgreSQL worker | Contract `vedocr-phase2-v1`; upstream versions Unverified | Upload, extract, validate, persist medical document data | Partially implemented system: service checkout missing | `B/apps/medical_documents/ocr_client.py:51`; `B/apps/medical_documents/processing.py:150`; `scripts/local_vedamrit.py:322` |
| Maps/discovery | MapLibre, MapTiler, OSM Overpass, Wikimedia Commons | MapLibre 13.7.1 declared; external API versions Unverified | Maps, geocoding, nearby hospital discovery/photos | Fully implemented clients; provider availability Unverified | `A/care/HospitalMap.kt`; `A/care/MapTilerCityResolver.kt`; `B/apps/community_care/discovery.py` |
| Development | Gradle wrapper, AGP, Git, PowerShell/Python launchers | Gradle 8.13; AGP 8.13.2 | Build and local process supervision | Fully implemented development tooling; production deployment partial | `gradle/wrapper/gradle-wrapper.properties`; `scripts/local_vedamrit.py` |

## C. Architecture diagram

The complete annotated Mermaid diagrams and endpoint-by-endpoint data flows are in [VEDAMRIT_ARCHITECTURE.md](VEDAMRIT_ARCHITECTURE.md). Solid connections there represent source-level callers, not a successful live execution. Dashed connections identify gaps or optional disconnected paths.

## D. Technology inventory

### Android application

The module is `:app`, application ID `com.vedamrit`, source namespace `com.example.vedaahar`, root Gradle name `VedAahar`. Main application implementation files are Kotlin; Java 11 is the Java compatibility/Kotlin JVM bytecode target, not evidence that the app is implemented in Java. Gradle configuration uses Kotlin DSL; resources and manifest use XML.

| Library/tool | Declared version | Verified use/status |
|---|---|---|
| Kotlin Android + Compose compiler plugins | 2.3.0 | Both applied in `app/build.gradle.kts`. |
| Android Gradle Plugin | 8.13.2 | Root plugin alias and Android module. |
| Gradle wrapper | 8.13 | `gradle/wrapper/gradle-wrapper.properties`. |
| AndroidX Core KTX | 1.18.0 | Core Android helpers, FileProvider, permissions. |
| Lifecycle runtime KTX / ViewModel Compose | 2.10.0 / 2.10.0 | ViewModels, lifecycle work, Compose ViewModel factories. |
| Activity Compose | 1.13.0 | Activity/Compose and activity-result integration. |
| Navigation Compose | 2.8.5 | `rememberNavController`, `NavHost`, typed route constants. |
| Compose UI, graphics, previews, Material 3 | BOM 2024.09.00 | Exact individual resolved versions Unverified; no build/resolution performed. |
| kotlinx-coroutines Android / test | 1.10.2 | Suspend repositories, StateFlow, `viewModelScope`, IO/Main dispatching; coroutine test support. |
| Retrofit / converter-gson | 2.11.0 / 2.11.0 | Auth/profile/assessment/plan/booking/directory/voice/document APIs. Gson's own resolved version Unverified. |
| OkHttp / MockWebServer | 4.12.0 / 4.12.0 | Interceptors/authenticator/timeouts and HTTP tests. |
| Coil Compose | 2.7.0 | Image loading in UI, including care screens. |
| MapLibre Android SDK | 13.7.1 | Native hospital map through Compose Android-view interop. |
| AndroidX Security Crypto | 1.1.0-alpha06 | Declared but no production imports/use found; does not encrypt `AuthTokenStore`. Deprecated or unused in this project. |
| JUnit | 4.13.2 | JVM test source. |
| AndroidX test JUnit / Espresso | 1.3.0 / 3.7.0 | Instrumentation tests; AndroidJUnitRunner in module config. |
| Compose UI test / test manifest / tooling | BOM-managed | UI tests, debug preview tooling. |
| org.json test dependency | 20240303 | JVM tests for Android JSON-dependent logic; Android supplies platform JSON at runtime. |

All declarations above are in `gradle/libs.versions.toml` and `app/build.gradle.kts:188`; source usage was checked. Architecture is ViewModel/repository based, with some direct Compose/local-store state. Dependency injection is **manual constructor injection and `ViewModelProvider.Factory`**, not Hilt. `A/PatientProfileViewModel.kt:290`, `A/agentic/AgenticPlanViewModel.kt:195`, and `A/AppNavigation.kt:102` show construction.

Networking uses authenticated Retrofit clients, an access-token interceptor, synchronized refresh/retry, request/session ownership checks, timeouts, and stricter redirect/retry policies for auth, voice, and document requests (`A/network/ApiClient.kt`, `AuthInterceptor.kt`, `TokenRefreshAuthenticator.kt`). Tokens are persisted in ordinary private SharedPreferences (`AuthTokenStore.kt:15`). Server JWT validation authenticates requests; locally decoding `user_id` only partitions caches (`PatientSession.kt:11`). Local data isolation includes API origin and user ID; document operations also use a session epoch. This is not application-level encryption.

Profiles, assessment drafts/results/sync versions, onboarding, and plan caches use SharedPreferences with JSON/Gson where applicable. Medical-upload state and private PDF copies use `AtomicFile`/`noBackupFilesDir`; camera previews use cache files. Legacy unowned document/demo storage remains in `A/document/MedicalDocumentStore.kt`, while the routed document history uses `A/document/ui/ServerMedicalDocumentsScreen.kt:27`. No Room/Android SQLite persistence, DataStore, SQLDelight, or Realm integration was found.

Background work is coroutine/lifecycle scoped, including polling and retries while screens are active. There is no verified WorkManager, foreground-service, or scheduled-notification worker. `A/HealthReminderScreen.kt:80` contains sample reminders and an empty Add action; its presence does not establish notification scheduling.

PDF bytes are generated server-side with ReportLab. Android's personalized draft flow downloads through `DraftPdfApi`, checks MIME/header/size, writes a private copy, exports through MediaStore Downloads on API 29+, or a Storage Access Framework Create Document picker on API 24–28. FileProvider/`PatientPdfProvider`, ACTION_VIEW, and ACTION_SEND support opening/sharing (`A/agentic/DraftPdfRepository.kt`, `PatientPdfStore.kt`, `PublicPdfDownloads.kt`, `PdfExportTransaction.kt`). The flow is disabled in release by `AGENTIC_DRAFT_PREVIEW=false`. Two separately bundled example PDFs are copied from assets by `A/DietAssessmentScreen.kt:1693`; they are not evidence of personalized generation.

Voice recording/playback uses platform `AudioRecord`, PCM16 mono 16 kHz WAV encoding, `MediaPlayer`, and in-memory `MediaDataSource` (`A/voice/AndroidVoiceAudio.kt`). The separate global English screen-reading assistant uses Android `TextToSpeech` (`A/voice/VoiceAssistant.kt`); it is not the remote MMS/System.Speech assessment audio path.

### Backend dependencies and local environment drift

Installed values below refer to **`backend/.venv` metadata**, not a running/deployed server. The separately present `.venv313` is another Python 3.13.14 environment with additional package differences; its presence does not select it as the runtime.

| Package/runtime | Manifest/constraint | Observed `.venv` metadata | Purpose/status |
|---|---|---|---|
| Python | `.python-version`: 3.12; requirements comment 3.12.x | `pyvenv.cfg`: 3.13.14 | Declared and local runtime differ. |
| Django | 5.2.18 | 5.1.4 | API application, ORM, auth, admin, migrations. |
| djangorestframework | 3.18.3 | 3.15.2 | APIView/generic/viewset routes and serializers. |
| djangorestframework-simplejwt | 5.5.1 | 5.3.1 | JWT issue/validate/refresh. |
| psycopg2-binary | 2.9.13 | 2.9.10 | PostgreSQL driver. |
| Pillow | 13.0.0 | 11.0.0 | Uploaded-image validation and Django image fields. |
| python-dotenv | 1.2.2 | 1.0.1 | Local backend `.env` loading. |
| filelock | 4.2.4 | 4.2.4 | Storage/provider locks. |
| httpx | 0.28.1 | 0.28.1 | Bounded asynchronous multipart OCR client. |
| langgraph | 1.2.12 | 1.2.12 | Recommendation state graph. |
| langchain | 1.4.2 | 1.4.2 | Dependency ecosystem; actual imports are integration/core subpackages. |
| langchain-community | Unpinned | 0.4.2 | `PyPDFLoader`. |
| langchain-huggingface | 1.2.2 | 1.2.2 | HuggingFaceEmbeddings. |
| langchain-chroma | 1.1.0 | 1.1.0 | Persistent Chroma wrapper. |
| langchain-core / text-splitters | Transitive, not directly pinned | 1.7.0 / 1.1.3 | Document objects and recursive splitter; directly imported. |
| chromadb | Transitive, not directly pinned | 1.5.9 | Embedded persisted vector database. |
| sentence-transformers | 6.1.0 | 6.1.0 | Embedding implementation. |
| torch / transformers | Transitive, not directly pinned | 2.14.1 / 5.20.2 | Embedding runtime dependencies; not a connected generative backend model. |
| pypdf | Unpinned requirement, constrained 6.21.2 | 6.21.2 | PDF loading/validation. |
| pandas / scikit-learn | Unpinned | 3.1.0 / 1.9.1 | Experimental disease-model training/prediction modules. |
| reportlab | 5.0.1 | 5.0.1 | PDF layout/generation. |
| pytest | Unpinned | 9.1.1 | Test runner dependency; many tests use Django/unittest. |
| requests | No direct requirement; installed transitively | 2.34.2 | Hospital/geocoding HTTP clients; missing explicit direct dependency declaration. |
| PyJWT | Constraint 2.15.1 | 2.15.1 | JWT dependency of authentication. |
| certifi / aiohttp / setuptools | Constraints 2026.10.23 / 3.14.4 / 84.1.0 | 2026.10.23 / 3.14.5 / 84.2.1 | More evidence that local installation is not identical to constraints. |

Evidence: `backend/requirements.txt`, `backend/security-constraints.txt`, `backend/agent_engine/requirements.txt`, `.python-version`, `backend/.venv/pyvenv.cfg`, and `backend/.venv/Lib/site-packages/<package>-<version>.dist-info/METADATA`. The agent-engine requirements file is independently unpinned. There is no complete resolved Python lockfile in the repository.

REST routing is centralized in `B/vedaahar_backend/urls.py`, then split across Django apps. Patient endpoints use default JWTAuthentication/IsAuthenticated; public directory/availability endpoints explicitly allow anonymous reads. Doctor and booking actions add verification, role, assignment, or membership checks. Passwords use Django user creation/authentication; patient registration calls Django password validation. Access tokens are configured for 8 hours, refresh tokens for 14 days. Refresh-token rotation/blacklisting and a backend logout/revocation route were not found (`B/vedaahar_backend/settings.py:105`; `B/apps/authentication/urls.py`).

Input checks use DRF serializers, Django validators/constraints, ownership-filtered queries, transaction locks, revision hashes, and idempotency keys. Voice has explicit per-user throttles; global login/plan/document throttling is not configured. Medical upload adds byte/type/page/pixel limits and isolated decoding. Logs use standard Python/Django logging, worker stdout, and locally redirected service logs. OCR/voice error paths intentionally sanitize sensitive details; agent-generation errors can retain/return arbitrary exception messages. No configured Sentry, Prometheus, application OpenTelemetry exporter, or centralized alerting was found. Installed telemetry packages alone do not prove monitoring integration.

### AI/ML, agent count, and orchestration

There are **12 registered LangGraph nodes**, of which **six are explicitly named business-agent nodes**: nutrition, condition, food retrieval, diet planning, safety, and lifestyle. The canonical normalizer, assessment-PDF step, presentation step, two response branches, and pending-review step account for the other six. The lifestyle branch traverses eleven nodes; the blocking review-response branch traverses ten because it skips lifestyle generation. There are **zero connected generative LLM agents in this graph**. This counting convention avoids equating filenames/classes with separately orchestrated agents.

| Registered graph node | Implemented responsibility | Evidence |
|---|---|---|
| `canonical_assessment_state` | Normalize/validate supplied Android Prakriti/Vikriti/Agni result fields; does not recalculate questionnaire scores. | `B/agent_engine/assessment_adapter.py:115` |
| `assessment_report` | Create assessment report state and a local ReportLab assessment PDF. | `B/agent_engine/graph.py:93` |
| `nutrition_agent` | Read nutrition/serving records from local food CSV. | `B/agent_engine/agents/nutrition.py` |
| `condition_agent` | Record declared conditions/allergies; explicitly flags condition-specific rules as unimplemented. | `B/agent_engine/agents/conditions.py:4` |
| `food_retrieval_agent` | CSV-based exclusion, diet-preference filtering, and Ayurvedic ranking; not vector retrieval. | `B/agent_engine/agents/food_retrieval.py` |
| `diet_planning_agent` | Context normalization, constraints, ranking, portion calculation, 1–7-day plan, validation, bounded replanning. | `B/agent_engine/agents/diet_planning.py:414` |
| `diet_presentation` | Project structured diet into timetable/presentation fields. | `B/agent_engine/services/diet_presentation.py` |
| `safety_fact_checker_agent` | Validate food IDs, meals, recorded restrictions, portions/nutrition findings, and review warnings. | `B/agent_engine/agents/safety.py:32` |
| `lifestyle_agent` | Retrieve passages and compose conservative, conditional lifestyle text plus review flags. | `B/agent_engine/agents/lifestyle.py:37` |
| `final_response` | Format response text after PASS/REVIEW_REQUIRED. This is not final doctor approval. | `B/agent_engine/agents/final_response.py` |
| `review_response` | Format blocking validation feedback on the alternate safety branch. | `B/agent_engine/graph.py:53` |
| `pending_doctor_review` | Mark in-memory workflow pending doctor review; does not wait for a human inside LangGraph. | `B/agent_engine/graph.py:114` |

The code also uses three product-level responsibilities: **Agent 1** means Android assessment scoring plus canonical adaptation; **Agent 2** is diet planning; **Agent 3** is lifestyle retrieval/guidance. These are not three LLM services. `LifestyleAgent` is a compatibility wrapper around the same lifestyle function, not an additional independent agent.

`graph.invoke` runs synchronously inside `create_wellness_plan`. Django persists AgentRun/WellnessPlan and input/version hashes, but `builder.compile()` has no checkpointer, durable graph resume, human interrupt, queue-backed agent worker, or parallel fan-out. Doctor review is a subsequent REST/DB operation. Diet replanning uses `MAX_RETRIES=3`, not an open-ended tool-calling LLM loop.

Nutrition targets use the coded Mifflin-St Jeor calculation, fixed activity factor 1.375, goal adjustments, and a default baseline when metrics are missing (`B/agent_engine/services/nutrition_calculator.py:33`). This describes code behavior, not validated clinical personalization. Food records include per-100g values, serving limits, ingredients/allergens, diet type, and Ayurvedic tags. The local CSV has **57 records**. Condition-specific treatment rules and a comprehensive medication/food interaction engine are not implemented.

### RAG and prompt engineering

The active path is `agents/lifestyle.py` → `agents/ayurveda_rag.py` → `rag/retriever.py` → `langchain_chroma.Chroma.similarity_search(k=5)`. Ingestion uses `PyPDFLoader`, cleaned page text, LangChain Documents, `RecursiveCharacterTextSplitter` (**1,000 characters, 150 overlap**), deterministic chunk IDs/content hashes, `HuggingFaceEmbeddings`, and idempotent Chroma insertion. Defaults are collection `ayurveda_sources` and model **`sentence-transformers/all-MiniLM-L6-v2`** (`B/agent_engine/rag/config.py`; `ingestion.py:60`). Model revision/weights provenance and current inference success are Unverified.

Three source PDFs are present under `B/agent_engine/rag/books/`:

- `Charaka-Samhita-Acharya-Charaka (1).pdf`
- `10Personalized+Ahara+and+Vihara_+Aligning(66-69).pdf`
- `40.+ijaar_vol_ii_isuue_11_1691_1695-+REVIEW.pdf`

The first is named as a classical text; the other filenames identify additional articles/review material. Source authenticity, licensing, clinical correctness, and page-level support were not certified. Read-only index inspection found `ayurveda_sources`: dimension **384**, **1,532** indexed records, and a separate empty `langchain` collection. The index is ignored by Git, so a fresh clone does not obtain it automatically.

The lifestyle function assembles a JSON patient-context retrieval query, selects topic-related or first traceable passages, and marks citations `verified=False`. Its suggestions are Python templates/conditionals. No LLM synthesizes this output. If retrieval fails or the index is unavailable, it returns conservative non-RAG draft text with explicit doctor-review flags. Retrieval count alone does not establish that a passage supports a recommendation.

`rag/rag_service.py` contains a richer query/relevance/traceability protocol, `prompts/rag_query_templates.py` contains query templates, and `rag/document_store.py` contains an in-memory knowledge store. No active graph imports of these components were found. `rag/embedding_service.py`, `rag/vector_store.py`, and four prompt modules are empty placeholders. These must not be presented as active implementation paths.

`ml/train_disease_model.py` implements pandas/scikit-learn DecisionTreeClassifier training on 31 binary symptom features; the two expected `.pkl` artifacts exist. `ml/disease_predictor.py` implements pickle loading and screening prediction, but has no caller in the live REST/graph path. It is an **experimental/disconnected screening component**; neither accuracy nor a diagnostic capability was verified. Artifacts were not deserialized.

### Voice AI: implemented, configured, fallback, experimental

The external checkout `V/voice_service` was inspected because VedAmrit launchers reference it and it exists locally. Its package is `vedamrit-voice-adapters` **0.1.0**, `requires-python >=3.11`; inference/service dependencies are optional and unpinned (`V/pyproject.toml`). This does not make its code part of the VedAmrit repository.

| Component | Model/technology | Observed integration status | Evidence |
|---|---|---|---|
| Hindi STT | `ai4bharat/indic-conformer-600m-multilingual`, Hindi RNNT | Implemented adapter; configured `indicconformer_hi`; default Hindi path | `V/voice_service/asr/indicconformer.py`; `V/voice_service/app.py` |
| English STT | faster-whisper/CTranslate2, `base.en`, CPU/int8 | Implemented adapter; configured `whisper_en`; default English path | `V/voice_service/asr/whisper.py` |
| Hindi Whisper | faster-whisper multilingual `medium` | Explicit fallback profile `whisper_hi`; not in local configured profiles; no automatic switch; current Android/gateway expects IndicConformer for Hindi | Same file; `A/voice/VoiceGatewayRepository.kt:110` |
| Hindi TTS | `facebook/mms-tts-hin`, Transformers VitsModel/AutoTokenizer, Torch | Implemented adapter; configured `mms_hi` | `V/voice_service/tts/mms_hindi.py` |
| English TTS | Windows `System.Speech`, fixed C# host, .NET compiler | Implemented adapter; configured `system_speech_en`; Windows-specific | `V/voice_service/tts/windows_english.py`; `windows_speech_host.cs` |
| Choice interpretation | Deterministic reviewed aliases/explicit choices | Integrated into Android assessment; user confirmation required | `V/voice_service/assessment/interpreter.py`; `A/voice/VoiceAssessmentViewModel.kt:88` |
| Ollama dialogue | Ollama client, `gemma3:4b`, default loopback port 11434 | Implemented question-help adapter; profile not configured locally; Django sends only `purpose=answer`; configured but not integrated in app | `V/voice_service/dialogue/ollama_client.py`; `B/apps/voice_gateway/client.py:144` |
| Standalone assistant variants | CLI microphone loops, sounddevice/soundfile, historical phase scripts and separate RAG utilities | Experimental/legacy external-project components, not Android assessment services | `V/backend/voice_assistant*.py`; `V/backend/search_rag.py` |
| Global Android screen narration | Platform `TextToSpeech`, English locale | Separately implemented UI accessibility/narration path | `A/voice/VoiceAssistant.kt:69` |

Local `backend/.env` contains enabled voice/documents/OCR flags and the four profiles `indicconformer_hi,whisper_en,mms_hi,system_speech_en`; values shown here are non-secret toggles/profile IDs. These are **configuration observations**, not live readiness results. No Ollama/Gemma model server or loaded model was verified. No OpenAI, Anthropic, Gemini, or hosted generative API client is connected to the examined main recommendation/assessment paths.

| External local environment | Recorded Python | Selected installed package metadata |
|---|---|---|
| `V/.venv` (HTTP launcher) | 3.11.9 | FastAPI 0.148.0; Starlette 1.9.0; Uvicorn 0.54.0; Pydantic 2.14.1; Ollama 0.6.3 |
| `V/.venv-1` (configured inference worker) | 3.14.3 | faster-whisper 1.2.1; CTranslate2 4.8.3; NumPy 2.5.4; Torch 2.14.1; torchaudio 2.11.0; Transformers 5.20.1; ONNX Runtime 1.31.0; Ollama 0.6.3; sounddevice 0.5.6; soundfile 0.14.0 |

Adapter source directly uses NumPy/Torch/Transformers/faster-whisper and standard-library WAV/struct processing. sounddevice/soundfile are used by standalone tools; their installation does not make them Android recording dependencies. Exact cached model revisions, System.Speech voice identity, and engine accuracy/latency are Unverified. The Torch/torchaudio version difference merits compatibility qualification rather than a claim of observed failure.

The private API exposes health/capabilities, transcribe, synthesize, and interpret-answer. It preloads configured profiles into bounded persistent subprocesses, uses watchdogs and concurrency limits, disables public API docs, and returns sanitized errors. Django uses a separate service bearer token, loopback-only origin validation, signed question contexts bound to authenticated owner/question/bank/version/expiry, WAV validation, and per-user rates of 60 requests/minute and 12 audio requests/minute (`B/apps/voice_gateway/views.py:25`). Credentials do not go to Android.

There are 53 exported assessment questions: 21 Prakriti, 21 Vikriti, 11 Agni. Static checks in this audit confirmed the source hashes and canonical manifest digest match. The Hindi catalog has a `human_reviewed` receipt and its content digest matches; this is a stored approval receipt, not a fresh linguistic review by this audit (`B/apps/voice_gateway/data/hi.review.json`, `translations.py`). Hindi and English speech routes exist; failure paths offer typed assessment. Confirmed answers are retained, scored in Android, and synced through the normal assessment API, not scored by the voice LLM.

### Medical OCR

| Area | Verified implementation | Limits/status |
|---|---|---|
| Android upload | Retrofit multipart, document picker/camera, bounded private staging, recoverable operation state, history/results/retry UI | Implemented client path; live extraction Unverified. `A/document/upload/`; `A/document/ui/ServerMedicalDocumentsScreen.kt`. |
| Django upload/storage | JWT/patient-only ownership, idempotency UUID, private storage keys, SHA-256 integrity, metadata revisions | Implemented. `B/apps/medical_documents/views.py:80`; `services.py`; `storage.py`. |
| Input validation | PDF/JPEG/PNG; 10 MiB; 20 pages; image 25-million-pixel limit; signature/MIME checks; encrypted/corrupt PDF rejection and selected active-content checks | Implemented with pypdf/Pillow in an isolated decoder subprocess with 15-second timeout; not a claim of complete malware detection. `validators.py:17`; `content_validation.py`. |
| Processing | PostgreSQL queue, `select_for_update(skip_locked=True)`, expiring leases, attempt tokens, revision fencing, backoff, retries | Implemented standalone Django management-command worker; no Celery/Redis. `processing.py`; `management/commands/process_medical_documents.py`. |
| OCR transport | HTTPX multipart POST to `/api/v1/ocr`, service auth, fixed loopback origin, redirect/proxy avoidance, total deadlines, bounded JSON | Implemented. `ocr_client.py:51`. |
| Returned extraction | Strict contract for document fields/timeline/lab rows/medications/vitals/clinical information/diagnostics/pages/raw text/warnings | Contract validation/persistence implemented; actual upstream extraction algorithms Unverified. `ocr_contracts.py`. |
| Tesseract | Launcher selects an executable/config variable | Configured service dependency; OCR engine source/version/language data Unverified in current workspace. `scripts/local_vedamrit.py:173`. |
| PaddleOCR | Launcher sets `PADDLE_ENABLED=false` | Disabled configuration, not verified active fallback code. |
| FastAPI OCR service | Launcher expects Uvicorn `main:app` | Expected external ASGI service; actual FastAPI source/version Unverified because checkout is absent. |
| PDF rasterization/image enhancement in OCR service | No available service source | Unverified. Do not infer PyMuPDF, pdf2image, OpenCV, or engine preprocessing from historical docs. |
| Clinical verification | Forced `verified=False`, `review_required=True`; append-only patient-review model exists | Clinical approval route is not implemented; no OCR-to-diet merge. |
| Deletion | Deletion request, lease revocation, gated reconciliation code | Permanent purge disabled; retention unset. |

The missing referenced directory is `C:/Users/Care/OneDrive/Desktop/vedocrfinal/vedocr` (`scripts/local_vedamrit.py:322`, `scripts/run_local_medical_documents.py:25`). Historical OCR readiness documents describe older inspections, but are not treated as proof of current service code, versions, availability, or accuracy.

## E. Database/storage and implementation status

| Store/component | What it stores / data flow | Classification and evidence |
|---|---|---|
| PostgreSQL | Django users, doctor/directory/booking records, profiles, canonical assessments, AgentRun inputs/outputs, WellnessPlan versions, assignments/reviews/final-report metadata, medical-document/attempt/retry data | Fully implemented ORM configuration; local `.env` does not select SQLite, so source defaults to PostgreSQL. Server version, applied migrations, and availability Unverified. `B/vedaahar_backend/settings.py:63`; app models. |
| SQLite backend option | Alternate Django relational database, especially isolated tests | Fully implemented fallback; `B/db.sqlite3` exists and schema was inspected read-only. Its existence does not mean it is the selected runtime. OCR processing rejects non-PostgreSQL. |
| Chroma embedded storage | Public/reference knowledge chunks, source/page metadata, vector index; internal `chroma.sqlite3` plus index files | Fully implemented persisted index; not a patient relational DB or network Chroma server. `B/agent_engine/rag/vectorstore/`. |
| Food and disease CSVs | 57 food records used by planning; separate symptom-training data | Food path fully integrated; disease path experimental/disconnected. `B/agent_engine/data/`. |
| Android SharedPreferences | Tokens, patient profile/assessment/sync/onboarding/plan state; origin/user partitioning | Fully implemented; ordinary plaintext application-private storage, not Room or encrypted preferences. `A/network/PatientSession.kt`; result/profile/assessment stores. |
| Android private files/cache | Pending upload bytes/operation JSON, camera images, private downloaded drafts and share copies | Fully implemented; new sensitive upload/PDF paths use no-backup storage, AtomicFile, and session/owner guards. `A/document/upload/DocumentUploadPlatform.kt`; `A/agentic/PatientPdfStore.kt`. |
| Android public Downloads / document-provider output | User-exported draft PDFs; separately copied example asset PDFs | Fully implemented export paths; public copies live outside app account isolation. `A/agentic/PublicPdfDownloads.kt`. |
| Private backend document root | Original medical PDF/JPEG/PNG under opaque keys; DB stores metadata/results and integrity hashes | Fully implemented storage abstraction; configured directory exists, contents/permissions not audited. Excluded from public media/report paths. `B/apps/medical_documents/storage.py:17`. |
| Backend report folders | Graph assessment PDFs; standalone approved final PDFs if separately invoked | Partially integrated: final REST route stores a logical reference instead of rendering a file. `B/agent_engine/graph.py:93`; `B/apps/agentic_reports/views.py:345`. |
| Django media / hospital images / disk cache | Doctor images/certificates, curated hospital photos, provider discovery response/budget cache | Implemented local filesystem storage; no S3/Blob/cloud object store found. `B/vedaahar_backend/settings.py`; `B/apps/community_care/discovery.py`. |
| Doctor Android module | Sample consultations/plans, local login/online/availability state | Partially implemented/mocked, disconnected from real doctor auth/review APIs. `A/doctor/data/DoctorRepository.kt`; `DoctorApiContract.kt:3`; `viewmodel/DoctorViewModel.kt`. |
| Medical document review | `DocumentReview` schema, patient-only append rules | Configured/schema only; no review route in medical-document URL table; cannot mark clinically verified. `B/apps/medical_documents/models.py`; `urls.py`. |
| Commented doctor REST interface / Hilt proposal | Proposed doctor-client contract, with no executable service or DI container | Planned only at the comment level; actual patient Retrofit integration exists independently. `A/doctor/data/DoctorApiContract.kt:3`. |
| Core generative LLM, WorkManager, cloud storage, payment/chat infrastructure | No verified production integration | Unverified/absent implementation; do not advertise as implemented or infer a concrete deployment plan. |
| Empty prompt/RAG modules and historical wrapper/CLI paths | Placeholders or alternate interfaces | Deprecated or unused in current request path; see AI inventory. |

### DevOps, deployment, development, and tests

- **Git/GitHub:** `.git` exists; remotes are `origin` → `https://github.com/deepaksen2006/Vedamrit.git` and `gdc` → `https://github.com/deepaksen2006/VedAmriti_gdc.git`. No remote push or network repository operation was performed. The starting worktree was already dirty; user changes were preserved.
- **Android tools:** Gradle wrapper 8.13, AGP 8.13.2, Kotlin DSL, Google/Maven Central/plugin portal repositories; `.idea/gradle.xml` selects `#GRADLE_LOCAL_JAVA_HOME`, while `.idea/compiler.xml` records bytecode level 21. The module explicitly targets Java/Kotlin bytecode 11. Actual Android Studio/JDK/build-tools installation versions are Unverified. AGP 8.13 requires JDK 17 to run; bytecode target 11 is a different setting ([official compatibility](https://developer.android.com/build/releases/agp-8-13-0-release-notes)).
- **Configuration:** python-dotenv loads `backend/.env`; templates are in `backend/.env.example` and `local.properties.example`. Core families include `DJANGO_*`, `POSTGRES_*`, `AGENT_ENGINE_*`, `VOICE_*`, `MEDICAL_DOCUMENT_*`, `VEDOCR_*`, `MAPTILER_*`, `HOSPITAL_DISCOVERY_*`, `BOOKING_API_ENABLED`, and `AGENTIC_DRAFT_PREVIEW_ENABLED`. Android uses `agenticApiBaseUrl`, `agenticReleaseApiBaseUrl`, debug connection options, and `MAPTILER_ANDROID_API_KEY`. No values of credentials are reproduced.
- **Local supervision:** `scripts/Start-VedAmrit.ps1`, `Status-VedAmrit.ps1`, `Stop-VedAmrit.ps1`, `VedAmrit.Local.ps1`, and `local_vedamrit.py` implement preflight checks, process ownership, log/status files, private-service startup, and USB ADB reverse/Wi-Fi modes. Django is launched with `runserver --noreload`; voice/OCR with loopback Uvicorn; OCR processing is a separate management command. These are development launchers, not a production service manager.
- **Release configuration:** Android requires an explicit valid HTTPS release API URL; release cleartext is disabled, debug allows local HTTP. Draft export is disabled in release. No release signing setup or successful release build was verified (`app/build.gradle.kts`; main/debug network security XML).
- **Deployment/CI:** No Dockerfile, Docker Compose, Kubernetes/Helm, Terraform, GitHub Actions workflow, production reverse-proxy config, Procfile, or configured production WSGI process supervisor was found in this repository. `wsgi.py` exists, but is not a deployment. No ASGI/Channels/WebSocket application is wired into the main Django project. External voice deployment includes an environment example, not a verified production rollout.
- **Testing:** Android has JUnit/coroutine/MockWebServer tests and Compose/Espresso/device integration tests. Python has Django TestCase/TransactionTestCase/unittest and pytest dependency, plus isolated PostgreSQL/SQLite/voice/document runners under `scripts/`. Examples: `B/agent_engine/tests/`, `B/apps/agentic_reports/tests.py`, `B/apps/medical_documents/tests/`, `B/apps/voice_gateway/tests.py`, `scripts/run_booking_pg_tests.py`. Tests and old reports were not treated as current pass evidence.
- **Monitoring:** standard loggers, stdout and local supervisor logs/status files exist. Production metrics, error tracking, alerts, distributed trace collection, database backup/restore automation, and release health checks remain unverified or missing configuration. Presence of installed OpenTelemetry/LangSmith packages does not establish use.
- **Other files:** root `package-lock.json` has an empty `packages` object and no companion package.json/application frontend; it does not establish a Node.js/React web stack. Firebase appears in ignore rules, without a connected Firebase client/admin integration in reviewed source.

## F. Technical gaps and currency

The prioritized evidence and completion criteria are in [VEDAMRIT_TECHNICAL_GAPS.md](VEDAMRIT_TECHNICAL_GAPS.md). Highest-impact findings are the incomplete approved PDF route, mocked doctor mobile flow, divergent approval/revision mechanisms, missing OCR checkout, dependency/runtime drift, and missing production packaging.

One verified dependency lifecycle issue: the installed Django 5.1 series ended extended support on **3 December 2025**, so local Django 5.1.4 is outside vendor support on this audit date. This is separate from the supported-line intention in requirements ([Django release notice](https://www.djangoproject.com/weblog/2025/dec/03/django-60-released/)). AndroidX Security Crypto APIs were deprecated upstream in 1.1.0, and the app's declared alpha dependency is unused ([AndroidX release notes](https://developer.android.com/jetpack/androidx/releases/security)). No fresh vulnerability scan or claim that every other dependency is current was made.

## G. Presentation-ready technology stack

> VedAmrit is a Kotlin Android wellness application built with Jetpack Compose, Material 3, ViewModel/StateFlow, coroutines, Retrofit, and OkHttp. A Django REST API with JWT authentication and PostgreSQL stores patient profiles, canonical assessments, plans, and review history. A LangGraph workflow applies nutrition and dietary rules, while LangChain, Hugging Face MiniLM embeddings, and Chroma retrieve Ayurvedic reference passages for lifestyle drafts. Voice assessment integrates Hindi IndicConformer and MMS TTS, English faster-whisper and Windows System.Speech through a private FastAPI service. Medical-document upload, private storage, OCR queue integration, and ReportLab draft PDF generation are implemented; doctor mobile integration, final approved PDF delivery, OCR service availability, and production deployment still require completion and validation.

Use the paragraph above for a hackathon slide, pitch, README, or project documentation. For a short interview answer: **native Android + Django/PostgreSQL + rule-based LangGraph workflow + MiniLM/Chroma retrieval + private bilingual voice/OCR service adapters**. Explain the boundaries: twelve graph nodes are not twelve LLM agents; stored reference retrieval is not medical evidence validation; the available personalized PDF is a development draft; a doctor approval API is not a completed doctor mobile workflow. Do not claim a clinically validated AI diagnosis, active Ollama-powered diet generation, active PaddleOCR, or a production deployment from the available evidence.
