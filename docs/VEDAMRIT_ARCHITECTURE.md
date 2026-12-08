# VedAmrit: implemented architecture and integration traces

Source audit: **5 November 2026 (Asia/Calcutta)**, `D:/VedAmrit`, HEAD `442d073b3ca23951bfc1bf592698029c03965aab` plus existing local changes. See [stack/version inventory](VEDAMRIT_TECH_STACK.md) and [prioritized gaps](VEDAMRIT_TECHNICAL_GAPS.md).

This document describes verified source-level connections. **No successful live journey is implied**: services, models, tests, migrations, Android builds, and PostgreSQL were not executed. Solid arrows show implemented calls/data relationships. Dashed arrows show missing bridges or optional/disconnected paths. A service being configured is distinct from it being available.

## 1. Complete system diagram

```mermaid
flowchart TB
    subgraph Android["Native Android - Kotlin / Compose / Material 3"]
        UI["Patient screens / ViewModels / StateFlow"]
        Score["Prakriti / Vikriti / Agni native rule scoring"]
        Local["Patient-partitioned SharedPreferences / private files"]
        Client["Retrofit / Gson / OkHttp / bearer JWT"]
        Mic["AudioRecord - PCM16 mono 16 kHz WAV"]
        Player["MediaPlayer - in-memory WAV playback"]
        NativeTTS["Separate Android TextToSpeech screen narration"]
        Export["Private draft PDF / MediaStore Downloads / SAF / FileProvider"]
        MockDoctor["Doctor Android module - mock repository and local login state"]
        UI --> Score
        Score --> Local
        UI <--> Local
        UI --> Client
        UI --> Mic
        Player --> UI
        NativeTTS --> UI
        UI --> MockDoctor
    end

    subgraph Django["Django / DRF - modular monolith"]
        API["Auth / profile / assessment / plan REST APIs"]
        Guard["JWT / ownership / serializer / version and idempotency checks"]
        Engine["Synchronous LangGraph invocation"]
        Review["Assigned verified-doctor review REST APIs"]
        FinalMeta["Approved report endpoint - JSON metadata only"]
        DraftPDF["Development-only ReportLab draft PDF endpoint"]
        VG["Voice gateway - signed question contexts / throttles"]
        Upload["Medical upload / validation / private content API"]
        Worker["Separate Django OCR polling worker - leases and retries"]
        Care["Directory / hospital discovery / gated booking"]
        API --> Guard
        Guard --> Engine
        Guard --> Review
        Review --> FinalMeta
        API --> DraftPDF
    end

    subgraph Data["Local data and file storage"]
        PG[("PostgreSQL / Django ORM / JSON fields")]
        SQL[("Optional SQLite backend - not OCR worker compatible")]
        Private["Private medical originals - opaque filesystem keys"]
        Reports["Local assessment PDF and standalone report folders"]
        CSV["57-row food CSV"]
        Chroma[("Embedded Chroma - 1532 records / 384 dimensions")]
        Books["Three local reference PDFs"]
    end

    subgraph AI["Recommendation processing - no connected generative LLM"]
        Rules["Nutrition / filtering / ranking / portions / validation"]
        Lifestyle["Template-based lifestyle guidance + review flags"]
        RAG["LangChain loader/splitter / MiniLM embeddings / top-5 retrieval"]
        Ingest["Explicit knowledge ingestion management command"]
        Rules --> Lifestyle
        Lifestyle --> RAG
        RAG <--> Chroma
        Books --> Ingest
        Ingest --> Chroma
    end

    subgraph Voice["External checkout: D:/vedamrit-voice-assistant"]
        VAPI["Private FastAPI / Uvicorn service"]
        ASR["Hindi IndicConformer / English faster-whisper"]
        Match["Deterministic answer interpretation"]
        TTS["Hindi MMS / Windows English System.Speech"]
        Ollama["Optional Gemma3 4B / Ollama question-help profile - disabled locally"]
        VAPI --> ASR
        VAPI --> Match
        VAPI --> TTS
        VAPI -. "Optional help route only" .-> Ollama
    end

    OCR["Expected private VedOCR service - checkout missing; engine implementation Unverified"]
    Standalone["Standalone content-bound doctor approval / final ReportLab PDF"]
    Providers["MapTiler / OSM Overpass / Wikimedia Commons"]

    Client --> API
    API <--> PG
    API -. "Explicit alternate configuration" .-> SQL
    Engine --> Rules
    CSV --> Rules
    Engine --> Reports
    Engine --> PG
    Review <--> PG
    DraftPDF --> PG
    DraftPDF --> Export
    FinalMeta -. "Missing final PDF render/download bridge" .-> Export
    MockDoctor -. "Missing real auth/review API client" .-> Review
    Review -. "Not wired to standalone approval snapshot" .-> Standalone
    Standalone --> Reports
    Client --> VG
    Mic --> Client
    VG --> VAPI
    VAPI --> VG
    VG --> Client
    Client --> Player
    Match -. "User must confirm in Android before native scoring" .-> Score
    Client --> Upload
    Upload --> Private
    Upload --> PG
    PG --> Worker
    Worker --> Private
    Worker -. "Implemented HTTP client; upstream availability Unverified" .-> OCR
    OCR -. "Validated response required" .-> Worker
    Worker --> PG
    Client --> Care
    Care <--> PG
    Care --> Providers
```

The diagram deliberately contains **no OCR-results-to-diet arrow**: no such caller was found. PostgreSQL and SQLite are alternatives for the default Django connection; they are not synchronized replicas. Chroma's SQLite file is internal vector-store persistence, separate from the optional Django database.

## 2. Android to Django to plan

1. **Identity:** `AuthRepository` calls `api/auth/register/` or `login/`. Django authenticates/creates a user and issues SimpleJWT access/refresh tokens. Android `AuthTokenStore` saves them in private SharedPreferences; `AuthInterceptor` adds Bearer authorization. `TokenRefreshAuthenticator` handles one bounded 401 refresh/replay and checks the session has not changed. The backend, rather than local JWT decoding, authenticates the request.
2. **Patient profile:** Android `PatientProfileRepository` reads/writes `/api/profile/`. Django uses the authenticated user's `PatientProfile` and returns a deterministic `profile_version`. Known-none lists and unknown/null values are handled separately in the current profile code. The app maintains a patient-specific cache.
3. **Assessment:** native Kotlin Prakriti, Vikriti, and Agni engines calculate structured results from questionnaire answers. `AssessmentSyncCoordinator` sends canonical results and a submission UUID to `/api/agentic/assessments/`, verifies acknowledged content and version, and retains the returned assessment ID/hash. The backend validates required shapes, ownership, and versions; it does not recompute scores from raw questionnaire answers.
4. **Plan request:** the app submits the persisted assessment ID/version, current profile version, generation UUID, and requested duration to `/api/agentic/plans/`. The REST view requires those persisted identifiers. The service reconstructs inputs from the authenticated user's database records. Client-supplied user IDs do not select another patient's record.
5. **Generation identity:** `claim_generation` stores/recovers an AgentRun tied to input versions and a generation ID. A duplicate call returns its existing plan or pending/failure status. This provides request identity/recovery; it is not a durable background graph executor.
6. **Engine:** `generate_personalized_plan` checks index availability, validates input, builds canonical state, and calls `graph.invoke` synchronously. CSV planning and optional lifestyle retrieval produce draft content and validation flags. An assessment PDF is written to a local report directory during the graph.
7. **Persistence:** after generation, the service rechecks assessment/profile versions under a user-row lock, marks AgentRun complete, and stores a WellnessPlan with draft diet/lifestyle JSON, validation, lineage/version, optional doctor assignment, and pending review. Error states are stored in AgentRun. A graph-produced PDF path is not a registered patient assessment-PDF download API.
8. **Presentation:** Android uses plan DTOs/store/ViewModel to display permitted personalized content. Backend serialization hides diet/lifestyle content from the patient unless the relevant validated/approved or development-preview conditions allow it. Approved status and draft-preview status are distinct. Requesting a draft PDF does not regenerate the plan.

Key evidence: `app/src/main/java/com/example/vedaahar/network/ApiClient.kt`; `auth/AuthRepository.kt`; `assessment/AssessmentSyncCoordinator.kt:30`; `network/AgenticApi.kt`; `backend/apps/agentic_reports/views.py:180`; `services.py:74`; `generation.py`; `assessment_sync.py`; `serializers.py:317`; `backend/agent_engine/integration_service.py:196`.

## 3. Actual LangGraph execution

```mermaid
flowchart LR
    S(["START"]) --> C["canonical_assessment_state"]
    C --> A["assessment_report"]
    A --> N["nutrition_agent"]
    N --> CO["condition_agent"]
    CO --> F["food_retrieval_agent"]
    F --> D["diet_planning_agent"]
    D --> P["diet_presentation"]
    P --> V{"safety_fact_checker_agent"}
    V -->|"PASS or REVIEW_REQUIRED"| L["lifestyle_agent"]
    L --> R["final_response"]
    V -->|"other status"| RR["review_response"]
    R --> H["pending_doctor_review"]
    RR --> H
    H --> E(["END"])
```

All twelve registered nodes are defined/registered in `backend/agent_engine/graph.py:125`. The lifestyle branch traverses eleven nodes; the blocking review-response branch traverses ten because it skips lifestyle. The graph ends at pending review; it does not remain suspended awaiting a doctor. It has no persistent LangGraph checkpointer, interrupt/resume mechanism, or configured graph worker.

Food retrieval here means structured CSV filtering/ranking. Vector retrieval occurs later for lifestyle passages. FoodFilter, FoodRanker, DietValidator, DietReplanner, and portion/energy helpers are cooperating deterministic components of the diet node, not five additional orchestrated LLM agents. Replanning is bounded to three attempts (`agents/diet_planning.py:15`).

RAG ingestion is a separate explicit operation: local PDFs → page-text loading/cleanup → 1,000-character chunks with 150 overlap → metadata/content hashes → MiniLM embedding → persistent Chroma. Runtime retrieval lazy-loads embedding/retriever objects and performs top-five similarity search. The stored collection has 1,532 records/dimension 384, verified through read-only SQLite aggregation. Model loading/search were not executed. Lifestyle retrieval failure produces a flagged conservative template fallback; it does not enable a remote LLM.

## 4. Doctor review and the three different report paths

### Assigned-doctor REST path

Admin-only `/api/agentic/doctor/assignments/` creates patient/doctor assignments. A verified authenticated doctor can list their pending assigned plans and approve, request changes, or reject them. Plan reads and actions require the active assignment. Reviews persist as DoctorReview records; plan state is updated.

The Android doctor module does **not** call these APIs. Its repository returns sample data; login/register/availability functions update local ViewModel state. Its Retrofit contract is inside a comment. Real patient directory/booking clients elsewhere in the app should not be confused with the mocked doctor workspace.

### Development personalized draft PDF

`GET /api/agentic/plans/{id}/draft-pdf/` validates patient ownership, saved generation/input identity, current versions, validation/content completeness, and development preview. Both server DEBUG/preview and the Android debug header/feature flag matter. It returns `application/pdf` bytes, with no-store/nosniff headers. Android validates/bounds the response and saves a private copy; public export uses MediaStore/SAF and sharing uses FileProvider. Release builds disable this UI.

### Approved report metadata

`GET /api/agentic/plans/{id}/report/` checks doctor status APPROVED and creates a FinalReport record if needed. Its stored `report_path` is `agentic://wellness-plans/{id}/final-report`. It returns a JSON serializer whose `report_reference` points back to the same report endpoint. **This is neither PDF bytes nor a working PDF-file URL.**

### Standalone two-report workflow

`TwoReportWorkflow` independently implements richer review fields, validation, an approved content snapshot/hash, approval freshness, finalization, and a ReportLab final PDF. `doctor_console.py` can operate on serialized session state. The graph uses this workflow for assessment/pending-review state, but Django's review mutation and approved-report endpoint do not call its approval/final-PDF methods. Final-generation capability in this module therefore does not complete the REST journey.

Evidence: `backend/apps/agentic_reports/views.py:148`, `:265`, `:288`, `:345`, `:373`; `services.py:205`, `:242`, `:267`; `draft_pdf.py:66`; `models.py` (`FinalReport`); `agent_engine/services/report_workflow.py:154`; `final_report.py`; `doctor_console.py`; Android `doctor/data/DoctorRepository.kt`, `doctor/data/DoctorApiContract.kt`, `doctor/viewmodel/DoctorViewModel.kt`, `agentic/PatientDraftPdfActions.kt:29`.

Two important approval gaps follow from those exact calls. REST approval does not enforce the standalone workflow's validation/snapshot requirements. Also, request-changes creates a revision without copying the assignment; the new revision is therefore outside the assigned-doctor queryset until separately repaired/reassigned. See the gaps report for evidence and completion criteria.

## 5. Independent voice-assessment flow

```mermaid
sequenceDiagram
    actor Patient
    participant A as Android voice UI
    participant G as Django voice gateway
    participant V as Private FastAPI voice service
    participant M as Preloaded model subprocess
    participant S as Native Android scorer and stores
    participant D as Django assessment API and DB
    A->>G: JWT + canonical bank/question binding
    G-->>A: Signed owner/question/locale/expiry context
    A->>G: Context + PCM16 mono 16 kHz WAV
    G->>V: Service bearer + bounded audio + locale
    V->>M: Hindi IndicConformer or English Whisper
    M-->>V: Transcript
    V-->>G: Validated transcript/profile/status
    G-->>A: Transcript bound to request and question
    A->>G: Context + transcript to interpret-answer
    G->>V: purpose=answer + canonical options
    V-->>G: Deterministic match or ambiguity
    G-->>A: Candidate requiring confirmation
    A-->>Patient: Review transcript/choice
    Patient->>A: Explicitly confirm
    A->>S: Retain answer and score completed component
    S->>D: Normal canonical assessment synchronization
    A->>G: Question/instruction synthesis request
    G->>V: Server-selected text + locale
    V->>M: Hindi MMS or English System.Speech
    M-->>A: WAV via service and gateway
```

The last arrow compresses the implemented return chain: model → service → gateway → Android MediaPlayer. TTS and speech-input operations can occur independently; synthesis is not required to score a confirmed typed answer.

Django stores no persistent voice session/audio/transcript in this gateway. It signs stateless contexts; the Android flow retains confirmed assessment choices/results. FastAPI sends audio through bounded subprocess IPC; model code returns WAV/transcript data. This is separate from older external CLI assistants that may have their own storage/memory code.

The configured profile set contains Hindi IndicConformer, English `base.en`, Hindi MMS, and Windows English speech. Hindi `medium` Whisper exists as an explicitly selectable service fallback, but the Django/Android path expects IndicConformer and does not automatically retry it. A Gemma3/Ollama `question_help` service path exists; the current gateway sends `purpose=answer` and the local profile list omits Ollama. No LLM chooses, confirms, or scores the patient's assessment answer.

Hindi presentation is a separate versioned translation catalog with a stored `human_reviewed` receipt. This audit checked its digest and the canonical source/manifest digests. The receipt is not doctor approval of generated care advice.

Evidence: Android `voice/AndroidVoiceAudio.kt`, `VoiceGatewayRepository.kt:102`, `VoiceAssessmentViewModel.kt:88`, `AndroidVoiceProgress.kt:32`; Django `apps/voice_gateway/contexts.py`, `client.py:144`, `views.py`, `translations.py`; external `D:/vedamrit-voice-assistant/voice_service/app.py`, `registry.py`, `worker.py`, `settings.py`, `asr/`, `tts/`, `assessment/interpreter.py`.

## 6. Independent medical OCR flow

1. **Select/capture:** Android stages a PDF/JPEG/PNG in patient/session-specific private storage and maintains an operation UUID for recovery. Current history/results screens read the server API; legacy local seed-document code remains separate.
2. **Upload:** JWT-protected `/api/medical-documents/` receives multipart content and `Idempotency-Key`. The API permits patient accounts, validates bytes/metadata, and checks format/page/size through an isolated subprocess. An uploaded original is saved under an opaque private storage key; SHA-256 and metadata are committed to PostgreSQL. The normal new-upload response is 202/queued.
3. **Queue:** the upload request does not run OCR. A separately supervised `manage.py process_medical_documents` command claims eligible queued rows using PostgreSQL locks/skip-locked, creates an attempt, and records a lease/token/revision.
4. **Private request:** outside the claim transaction, the worker verifies the original's size/hash, then HTTPX posts it to the fixed loopback service `/api/v1/ocr` using service credentials. Redirects, inherited proxies, oversized/non-JSON responses, and timeout failures are handled explicitly. Default total deadline is 230 seconds; lease is 300 seconds; retries are bounded.
5. **Validate response:** `ocr_contracts.py` validates known fields, bounded tree/list/string sizes, page cardinality/status, date strings, raw source text, warning structure, and allowed document categories. It forces unverified/review-required flags. The contract does not implement upstream OCR or prove extraction accuracy.
6. **Fenced persistence:** `finish` locks the row and commits only when the attempt token, revision, lease, and non-deleted status are still valid. It stores extraction JSON/warnings/version and attempt status. Transient failures back off or enter failed/retryable state; expired work is recovered by lease.
7. **Read/retry/delete:** Android polls/loads owned history and results; authenticated content download streams the private original. Retry uses a durable idempotency binding. Delete requests revoke access/work, but physical purge remains gated with no retention policy configured.

The expected upstream checkout `C:/Users/Care/OneDrive/Desktop/vedocrfinal/vedocr` was **not present**. Thus the client/queue/persistence path can be established, while the actual FastAPI OCR app, Tesseract/Paddle integration, PDF rasterization, image preprocessing, and medical parsers cannot be certified. Launchers select Tesseract and disable Paddle. Historical documents are not substitute source evidence.

No current agent-generation import/query reads MedicalDocument.extracted_json or DocumentReview. Uploaded clinical data therefore does **not automatically enrich diet/lifestyle inputs**. The DocumentReview model has no routed review action, and a database constraint keeps `verified=False`.

Evidence: `backend/apps/medical_documents/urls.py`, `views.py`, `validators.py:17`, `content_validation.py`, `storage.py:17`, `processing.py:34`, `:80`, `:111`, `:150`, `ocr_client.py:51`, `ocr_contracts.py`, `models.py`; `scripts/local_vedamrit.py:156`, `:322`; Android `document/upload/MedicalDocumentRepository.kt`, `DocumentUploadPlatform.kt`, `MedicalDocumentViewModel.kt`, `MedicalDocumentHistory.kt`.

## 7. Stores, ownership, and operational boundaries

| Boundary | Stored data | Rules visible in source |
|---|---|---|
| Android patient partition | Profile, assessment drafts/results, sync/generation state, cached plan | Partition by API origin + user ID; local decoding partitions but does not authenticate; session checks reject stale responses. |
| Android no-backup files | Pending upload state/content and personalized draft PDFs | Atomic writes, owner hashes, explicit lifecycle/session guards. Publicly exported copies have a different lifecycle. |
| PostgreSQL ORM | Patient/doctor/directory/booking objects, snapshots, plans/reviews, document queue/results | Foreign keys, ownership filters, JSON fields, unique/check constraints, short worker transactions. |
| Embedded Chroma | Reference-text chunks, metadata, embeddings/index | Local persistent collection; index ignored by Git; explicit ingestion needed for a fresh environment. |
| Optional Django SQLite | Alternate local/test relational data | Selected only by `DJANGO_DATABASE_ENGINE=sqlite`; cannot execute the PostgreSQL-only OCR claim path. |
| Private medical root | Original uploads | Opaque generated keys, integrity hashes, no public `.url()`, no overlap with public/report folders, deletion/purge gates. |
| Report folders | Generated assessment PDFs and standalone final artifacts | Local filesystem output; no cloud artifact store or approved-report REST file mapping. |
| Public media and provider cache | Doctor images/certificates, hospital photos, external discovery/budget cache | Separate from private medical originals; production serving/access control needs deployment review. |

The project is predominantly local-development infrastructure: Django runserver, Windows PowerShell/Python supervision, loopback Uvicorn inference services, PostgreSQL, filesystem storage, and Android emulator/USB reverse/Wi-Fi connectivity. WSGI entry-point code exists. Production TLS termination, service restart policy, durable agent execution, backup/restore, object storage, CI/CD, and monitoring are not established by these development scripts.

## 8. Integration completeness at a glance

| Journey/link | Source result |
|---|---|
| Patient Android → JWT/profile/assessment REST → ORM | Concrete implementation found; runtime Unverified. |
| Persisted assessment/profile → LangGraph → saved wellness draft | Concrete synchronous implementation with input-version guards; runtime Unverified. |
| Lifestyle graph → embeddings/Chroma | Connected retrieval with flagged fallback; index data present; inference not executed. |
| Patient → personalized draft PDF download/export/share | Implemented development path; disabled in release. |
| Assigned doctor → review REST → database | Implemented API, with validation/revision gaps described in technical gaps. |
| Android doctor module → real auth/review REST | Missing; local mock state. |
| REST approval → content-bound final PDF → Android download | Missing bridge; metadata response and standalone PDF code are separate. |
| Android voice → gateway → external model service → confirmed native score | Connected code/configuration; no live readiness/accuracy claim. |
| Hindi Whisper automatic fallback | Absent; explicit service profile exists but current client expects IndicConformer. |
| OCR upload → private storage/queue → service client → result DB | Implemented VedAmrit side; actual upstream service checkout missing. |
| OCR extraction → patient/doctor verification → planning inputs | Missing clinical review/merge integration. |
| Hospital directory/discovery/maps and gated booking | Implemented clients/backend; booking flag defaults off and is absent from local `.env`; provider/live booking state Unverified. |
| Reminders → scheduled background notifications | No worker/scheduler implementation found. |
| Development tools → production deployment | Partial; no verified production packaging/pipeline. |
