# VedAmrit — Complete Application Flow

Verified against the **current working tree** in `D:\VedAmrit` and the connected service source in `D:\vedamrit-voice-assistant` on **31 October 2026**. This is a source audit, not a certification that every optional service is running. Existing uncommitted application changes are included in the analysis.

[Open high-resolution PNG](../output/diagrams/VEDAMRIT_COMPLETE_APP_FLOW.png) · [Open vector SVG](../output/diagrams/VEDAMRIT_COMPLETE_APP_FLOW.svg)

The following is the **single editable Mermaid source** used for both exports. Solid arrows show implemented navigation, processing, or data dependencies. Dashed arrows identify conditional capabilities, backend-only workflows, or status/storage links; their labels state the distinction. Green = Android, blue = Django/private services, purple = AI processing, orange = storage, teal = reports, yellow = decisions, grey = local/demo limitations.

```mermaid
---
title: VedAmrit — Complete Application Flow
config:
  layout: elk
  theme: base
  look: classic
  htmlLabels: false
  fontFamily: Segoe UI, Arial, sans-serif
  themeVariables:
    fontSize: 19px
    primaryTextColor: '#203D35'
    lineColor: '#515B58'
    clusterBkg: '#FAFCFB'
    clusterBorder: '#91ADA1'
    titleColor: '#183F32'
    edgeLabelBackground: '#FFFFFF'
  flowchart:
    curve: linear
    wrappingWidth: 380
    minNodeWidth: 0
    nodeSpacing: 35
    rankSpacing: 35
    padding: 18
  elk:
    mergeEdges: false
    preset: modelOrder
    straightenEdges: true
    lineHops: gap
    orientFeedbackEdges: true
    keepEntryNodeOnTop: true
---
flowchart TB
  subgraph ENTRY["1 · User Entry & Authentication"]
    direction LR
    START(["START · Open VedAmrit"])
    LOAD("Loading route<br/>Read saved JWT session")
    SESSION{"JWT session<br/>restored?"}
    LOGIN("Welcome → Login / Register<br/>Registration returns to sign-in")
    ONBOARD{"Consent + profile<br/>complete?"}
    PROFILE("Consent → Patient Profile<br/>Save profile to Django")
    START --> LOAD --> SESSION
    SESSION -->|No saved session / refresh fails| LOGIN
    LOGIN -->|Login succeeds · JWT access + refresh| ONBOARD
    SESSION -->|Yes · restore patient onboarding| ONBOARD
    ONBOARD -->|No · complete missing steps| PROFILE
  end

  subgraph HOMEGROUP["2 · Android Home Dashboard"]
    direction LR
    HOME("PATIENT HOME<br/>Home · Wellness · Shopping · Consult · Profile")
    OTHER("Other local screens<br/>Symptoms · Yoga · Reminders<br/>Ingredient Book · Shopping / cart")
    DOCTORDEMO("Doctor module · DEMO<br/>Local account / sample consultations<br/>No live review API connection")
    HOME --> OTHER
  end
  ONBOARD -->|Yes| HOME
  PROFILE -->|Profile saved| HOME
  LOGIN -->|Join as Doctor from Welcome| DOCTORDEMO
  HOME -.->|Logout · clear JWTs| LOGIN

  subgraph ASSESS["3 · Dosha Assessment"]
    direction TB
    MODE{"Assessment mode<br/>Text or voice?"}
    TEXT("Text questionnaire<br/>Prakriti → Vikriti → Agni")
    VOICE("Voice assessment · OPT-IN<br/>Record / play question · Hindi / English")
    CONFIRM("Review transcript / candidate option<br/>User confirms answer<br/>Retry or type instead")
    SCORE("SHARED NATIVE KOTLIN SCORERS<br/>Prakriti · Vikriti · Agni<br/>Three independent scoring algorithms")
    LOCALRESULTS("Save patient-scoped results / drafts<br/>Assessment summary<br/>Return from voice to assessment / diet")
    MODE -->|Text| TEXT
    MODE -->|Voice| VOICE
    TEXT --> SCORE
    CONFIRM --> SCORE
    SCORE --> LOCALRESULTS
  end
  HOME -->|Dosha Test| MODE

  subgraph DOCUMENTS["4 · Medical Document Processing"]
    direction TB
    UPLOAD("Select file / camera photo<br/>PDF / JPG / PNG · Upload Document screen")
    DOCVALID{"Valid type<br/>and ≤10 MiB?"}
    DOCSTORE[("LOCAL ONLY · App files + metadata<br/>Simulated upload progress<br/>No Django upload / OCR / AI connection")]
    DOCHISTORY("My Medical Documents<br/>Search · sort · rename · delete<br/>Demo clinical viewer; share/download simulated")
    UPLOAD --> DOCVALID
    DOCVALID -->|Yes| DOCSTORE --> DOCHISTORY
    DOCVALID -->|No · select another file| UPLOAD
  end
  HOME -->|Upload / My Medical Documents| UPLOAD
  HOME -->|Profile · saved document list| DOCHISTORY

  subgraph BACKEND["5 · Backend & Agentic AI"]
    direction LR
    AUTHAPI("Django JWT authentication<br/>POST /api/auth/login/ · register/<br/>POST /api/auth/token/refresh/")
    PROFILEAPI("Patient profile API<br/>GET / PUT / PATCH /api/profile/")
    SYNCAPI("Assessment sync / restore API<br/>POST /api/agentic/assessments/<br/>GET assessments/latest/ · retry on failure")
    VOICEAPI("Django voice gateway · OPT-IN<br/>/api/voice/* · JWT + signed context")
    VOICESERVICE("Separate loopback FastAPI voice_service<br/>Hindi IndicConformer / English Whisper<br/>TTS + deterministic answer interpretation")
    PLANAPI("Plan generation API<br/>POST /api/agentic/plans/<br/>Saved profile + synced assessment versions")
    RUN("Idempotent AgentRun<br/>Input-version checks · synchronous LangGraph<br/>Generation status / recovery API")
    AGENT1("AGENT 1 · Assessment summary role<br/>Normalize canonical results; no rescoring<br/>Generate assessment PDF on server disk")
    AGENT2("AGENT 2 · Personalized diet pipeline<br/>Nutrition → condition context → CSV food ranking<br/>Meal planning → presentation → safety<br/>Deterministic portions; validate / replan ≤3 attempts")
    SAFETY{"PASS /<br/>REVIEW_REQUIRED?"}
    AGENT3("AGENT 3 · Lifestyle recommendations<br/>Ayurvedic RAG retrieval + patient context<br/>Conservative fallback when unavailable")
    RESPONSE("Final response<br/>Doctor verification required")
    BLOCKED("Review response<br/>Safety blocked; skip lifestyle generation")
    PENDING("Pending doctor review<br/>Terminal graph state; no automatic approval")
    SYNCAPI -->|User chooses Generate after sync| PLANAPI
    PLANAPI --> RUN --> AGENT1 --> AGENT2 --> SAFETY
    SAFETY -->|Yes| AGENT3 --> RESPONSE --> PENDING
    SAFETY -->|No| BLOCKED --> PENDING
    VOICEAPI <-->|Private token · no patient JWT forwarded| VOICESERVICE
  end
  LOGIN -.->|Real authentication requests| AUTHAPI
  SESSION -.->|Refresh token| AUTHAPI
  PROFILE --> PROFILEAPI
  PROFILEAPI -.->|Saved patient context| PLANAPI
  LOCALRESULTS -->|Sync / restore in assessment or diet screen| SYNCAPI
  HOME -->|Personalized Diet · Generate / Refresh / Restore| PLANAPI
  VOICE -->|Mic WAV / question playback| VOICEAPI
  VOICEAPI -->|Transcript + candidate option| CONFIRM

  subgraph STORAGE["6 · Knowledge Base & Data Storage"]
    direction LR
    POSTGRES[("PostgreSQL · Django ORM<br/>Users · PatientProfile · AssessmentResult<br/>AgentRun · WellnessPlan · DoctorReview<br/>FinalReport · Care directory · Appointments")]
    CSV[("Food dataset<br/>agent_engine/data/demo_foods.csv")]
    BOOKS[("Ayurvedic source PDFs<br/>agent_engine/rag/books")]
    INGEST("Offline RAG ingestion<br/>LangChain PDF loader → chunks<br/>HuggingFace MiniLM embeddings")
    CHROMA[("Persistent local ChromaDB<br/>ayurveda_sources collection<br/>Lifestyle similarity search · top 5")]
    BOOKS --> INGEST --> CHROMA
  end
  BACKEND -.->|Django ORM · users / profiles / assessments / runs| POSTGRES
  CSV --> AGENT2
  CHROMA -->|Retrieved passages + source metadata| AGENT3

  subgraph REPORTS["7 · Personalized Reports"]
    direction LR
    SAVEDPLAN[("Saved WellnessPlan · validation retained<br/>Assessment summary + diet + lifestyle<br/>Doctor status initially PENDING")]
    PATIENTVIEW("Personalized Diet screen<br/>Generate · Refresh · Restore saved plan<br/>Content shown if valid and approved / dev preview")
    DOCTORREVIEW("BACKEND ONLY · Assigned verified doctor<br/>Queue / detail / approve / request-changes / reject<br/>Admin manages active doctor assignments")
    REVIEWDECISION{"Doctor<br/>decision?"}
    REVISION("Changes requested<br/>Create a new plan version, PENDING<br/>No automatic agent rerun")
    METADATA("Approved final report API<br/>GET /plans/{id}/report/ → JSON metadata<br/>No final PDF byte-stream endpoint")
    REJECTED("Rejected / unapproved<br/>Final report unavailable")
    PDFGATE{"Eligible<br/>draft PDF?"}
    DRAFTPDF("Personalized DRAFT PDF<br/>GET /plans/{id}/draft-pdf/<br/>ReportLab renders persisted data")
    DOWNLOAD("Android PDF save / open / share<br/>Private patient copy → Downloads<br/>MediaStore or system Save As picker")
    NOEXPORT("PDF export unavailable<br/>Show validation / eligibility reasons")
    EXAMPLES("Separate bundled example PDFs<br/>Example assessment / diet documents<br/>Not the patient's generated report")
    SAVEDPLAN -->|GET list / detail / status| PATIENTVIEW
    SAVEDPLAN -.->|Active assignment + verified doctor| DOCTORREVIEW
    DOCTORREVIEW --> REVIEWDECISION
    REVIEWDECISION -->|Approved| METADATA
    REVIEWDECISION -->|Changes requested| REVISION
    REVIEWDECISION -->|Rejected| REJECTED
    REVISION -->|New version| SAVEDPLAN
    PATIENTVIEW --> PDFGATE
    PDFGATE -->|Yes| DRAFTPDF --> DOWNLOAD
    PDFGATE -->|No| NOEXPORT
    PATIENTVIEW -->|General guidance / examples| EXAMPLES
    METADATA -->|View Final Report · metadata only| PATIENTVIEW
  end
  PENDING -->|Persist output + validation| SAVEDPLAN
  SAVEDPLAN -.->|Stored using ORM| POSTGRES

  subgraph CARE["8 · Community Care"]
    direction LR
    CAREHOME("Community Care<br/>Consult tab / community_care route")
    FINDHOSP("Find Hospitals<br/>City lookup using MapTiler")
    DISCOVERY("Hospital discovery API<br/>GET /api/care/discovery/hospitals/<br/>Overpass / OSM; not verified directory data")
    DIRECTIONS("Hospital result details<br/>Open directions in maps / browser")
    HOSPDIR("BACKEND DIRECTORY CAPABILITY<br/>GET /api/care/hospitals/ and detail<br/>Verified active records; separate from discovery")
    DOCTORS("Verified doctor directory / profile<br/>GET /api/care/doctors/ and detail<br/>Search · specialty · verified affiliations")
    SLOTS{"Booking<br/>eligible?"}
    APPOINTMENT("Request appointment · JWT<br/>POST /api/booking/appointments/<br/>Idempotency + conflict checks")
    MYAPPTS("My Appointments<br/>GET appointments / detail<br/>View status / cancel; no video consultation")
    UNAVAILABLE("Booking unavailable<br/>No eligible time shown")
    CAREHOME --> FINDHOSP --> DISCOVERY --> DIRECTIONS
    CAREHOME --> DOCTORS --> SLOTS
    CAREHOME -->|Appointments| MYAPPTS
    CAREHOME -.->|Existing API; no current finder navigation| HOSPDIR
    SLOTS -->|Yes · select available slot| APPOINTMENT --> MYAPPTS
    SLOTS -->|No| UNAVAILABLE
  end
  HOME -->|Consult| CAREHOME
  CARE -.->|Verified directory / booking records only| POSTGRES

  classDef android fill:#E7F5E9,stroke:#42845B,color:#203D35,stroke-width:1.6px,rx:10,ry:10;
  classDef backend fill:#E6F1FC,stroke:#527FA4,color:#233D50,stroke-width:1.6px,rx:10,ry:10;
  classDef ai fill:#F0E8FA,stroke:#8B6BA6,color:#463151,stroke-width:1.6px,rx:10,ry:10;
  classDef data fill:#FFF0DB,stroke:#BF8C47,color:#68461E,stroke-width:1.6px;
  classDef report fill:#E0F4F1,stroke:#4E9690,color:#214C48,stroke-width:1.6px,rx:10,ry:10;
  classDef decision fill:#FFF7CF,stroke:#B39A46,color:#51471F,stroke-width:1.6px;
  classDef limitation fill:#F0F2F2,stroke:#8C9692,color:#4A5550,stroke-width:1.3px,rx:10,ry:10;
  class START,LOAD,LOGIN,PROFILE,HOME,OTHER,TEXT,VOICE,CONFIRM,SCORE,LOCALRESULTS,UPLOAD,CAREHOME,FINDHOSP,DIRECTIONS,DOCTORS,MYAPPTS android;
  class AUTHAPI,PROFILEAPI,SYNCAPI,VOICEAPI,VOICESERVICE,PLANAPI,RUN,DOCTORREVIEW,DISCOVERY,HOSPDIR,APPOINTMENT backend;
  class AGENT1,AGENT2,AGENT3,RESPONSE,PENDING,INGEST ai;
  class DOCSTORE,POSTGRES,CSV,BOOKS,CHROMA,SAVEDPLAN data;
  class PATIENTVIEW,REVISION,METADATA,DRAFTPDF,DOWNLOAD report;
  class SESSION,ONBOARD,MODE,DOCVALID,SAFETY,REVIEWDECISION,PDFGATE,SLOTS decision;
  class DOCTORDEMO,DOCHISTORY,BLOCKED,REJECTED,NOEXPORT,EXAMPLES,UNAVAILABLE limitation;
  linkStyle default stroke:#515B58,stroke-width:1.6px;
```

## Implementation boundaries

- **Entry:** `MainActivity` starts the Compose navigation host with a loading route. Restoration refreshes saved JWTs. Consent and profile completion are tracked per patient; completion of a Dosha test is not required to enter Home. Registration creates the account but Android deliberately returns to sign-in.
- **Shared scoring:** text and voice call the same `generatePrakritiResult`, `generateVikritiResult`, and `generateAgniResult` functions. Voice only transcribes and maps a candidate to a valid option; the patient must confirm it before native scoring. The backend adapts canonical Android results; it does not calculate new Dosha scores from audio or questionnaire answers. A completed voice assessment is staged/synced when the assessment or diet screen invokes the existing sync coordinator.
- **Voice connection:** `voice_assessment_placeholder` is a retained route name that actually opens `VoiceAssessmentScreen`. Android calls the Django gateway, which calls the separate `voice_service` FastAPI application on loopback. The gateway is off by default and requires service configuration. Standalone CLI conversational RAG and Ollama in the voice repository are not part of this Android assessment path. Hindi question presentation has its own translation readiness/preview controls.
- **Documents / OCR:** file selection, native photo capture, type/size checks, image preview, local file writes, and local metadata operations exist. Progress is simulated; history seeds demo records; the clinical viewer renders placeholder content; sharing records text metadata and downloading displays a toast. There is no medical-document Django app, upload endpoint, OCR call, extracted-information review/save pipeline, or document-to-plan mapper in the current implementation. The VedOCR integration document describes planned work and is not a live connection. The separate scanner composable is not invoked by the active upload screen.
- **Agent roles:** “Agent 1” in this diagram is the assessment normalization/report **role**, implemented by two graph nodes; there is no standalone LLM summary agent. “Agent 2” spans nutrition, condition context, CSV food retrieval, deterministic diet planning, presentation, and safety. “Agent 3” is the lifestyle RAG node. The graph is sequential; food retrieval uses CSV data, and Chroma retrieval is used by lifestyle. The condition node records explicit patient information and does not implement condition-specific diagnosis/diet rules.
- **Generation and history:** the Android mapper requires a saved profile version and all three synced assessment results. Django checks lineage, versions, ownership, and generation idempotency; execution is synchronous, with status/recovery endpoints. Exceptions fail the run; validation failures can retain a plan with content/export gates closed. Assessment history and plan list/detail APIs exist; Android restores the latest assessment and a matching saved plan, rather than offering a separate comprehensive assessment-history/reports navigation screen.
- **Report lifecycle:** plans start with `doctor_status=PENDING`. Assigned verified doctors can approve, reject, or request changes using backend APIs. A changes request creates a new pending revision, without rerunning the graph. The Android doctor module is a local demo and does not invoke these review endpoints. The approved `report/` endpoint creates/returns `FinalReport` metadata referencing an `agentic://` path; it does not stream the final PDF. Engine-side two-report/final-PDF utilities exist but are not wired to that download endpoint.
- **PDF export:** personalized draft PDF bytes come from the separate authenticated `draft-pdf/` endpoint. Both development flags and the preview request header are required, along with current lineage, a pending plan, nutrition/safety checks, and resolved export restrictions. Android can save, open, and share eligible draft PDFs. Bundled example PDFs are a different path. No arrow from doctor approval directly to a personalized final-PDF download is drawn.
- **Care:** the current Find Hospitals navigation uses MapTiler city lookup and public OSM/Overpass discovery with external directions; it does not present those results as verified hospital records. Verified hospital directory APIs and retained map components exist, but the current finder does not navigate to a separate verified-directory map screen. Verified doctor profiles and appointment requests/list/detail/cancellation are wired. Booking is off by default and also depends on hospital activation, verified/active affiliations, future slots, and conflict checks. Staff management APIs can confirm, decline, cancel, complete, or mark no-show; there is no implemented video consultation or payment flow.
- **Storage:** Django defaults to PostgreSQL, with an explicit SQLite configuration alternative. Chroma is a local persistent vector store. Assessment/profile/plan caches are patient/backend scoped. The medical-document local list is not patient partitioned. No Firebase/Firestore implementation or dependency was found in the app/backend paths reviewed. These are implementation/configuration findings; no production database or account data was changed.

## Source traceability

| Flow area | Verified implementation sources |
|---|---|
| Launch, routes, dashboard branches, patient gate | [MainActivity](../app/src/main/java/com/example/vedaahar/MainActivity.kt), [AppNavigation](../app/src/main/java/com/example/vedaahar/AppNavigation.kt), [OnboardingState](../app/src/main/java/com/example/vedaahar/onboarding/OnboardingState.kt), [PatientDashboardScreen](../app/src/main/java/com/example/vedaahar/PatientDashboardScreen.kt) |
| Registration, JWT login, restoration | [AuthViewModel](../app/src/main/java/com/example/vedaahar/auth/AuthViewModel.kt), [AuthRepository](../app/src/main/java/com/example/vedaahar/auth/AuthRepository.kt), [AuthApi](../app/src/main/java/com/example/vedaahar/network/AuthApi.kt), [Django authentication views](../backend/apps/authentication/views.py) |
| Patient profile and generation prerequisites | [PatientProfileRepository](../app/src/main/java/com/example/vedaahar/profile/PatientProfileRepository.kt), [AgenticPlanRequestMapper](../app/src/main/java/com/example/vedaahar/agentic/AgenticPlanRequestMapper.kt) |
| Text mode and individual scorers | [DietAssessmentScreen](../app/src/main/java/com/example/vedaahar/DietAssessmentScreen.kt), [PrakritiAssessmentEngine](../app/src/main/java/com/example/vedaahar/prakriti/PrakritiAssessmentEngine.kt), [VikritiAssessmentEngine](../app/src/main/java/com/example/vedaahar/vikriti/VikritiAssessmentEngine.kt), [AgniAssessmentEngine](../app/src/main/java/com/example/vedaahar/agni/AgniAssessmentEngine.kt) |
| Voice navigation, confirmation, shared scoring | [AssessmentMethodNavigation](../app/src/main/java/com/example/vedaahar/assessment/AssessmentMethodNavigation.kt), [VoiceAssessmentScreen](../app/src/main/java/com/example/vedaahar/voice/VoiceAssessmentScreen.kt), [VoiceAssessmentViewModel](../app/src/main/java/com/example/vedaahar/voice/VoiceAssessmentViewModel.kt), [AndroidVoiceProgress](../app/src/main/java/com/example/vedaahar/voice/AndroidVoiceProgress.kt) |
| Gateway and separate service | [VoiceGatewayApi](../app/src/main/java/com/example/vedaahar/network/VoiceGatewayApi.kt), [gateway views](../backend/apps/voice_gateway/views.py), [loopback client](../backend/apps/voice_gateway/client.py); separate repository: `D:\vedamrit-voice-assistant\voice_service\app.py`, `assessment\interpreter.py`, `registry.py` |
| Local documents and OCR boundary | [UploadMedicalDocumentScreen](../app/src/main/java/com/example/vedaahar/document/ui/UploadMedicalDocumentScreen.kt), [MedicalDocumentStore](../app/src/main/java/com/example/vedaahar/document/MedicalDocumentStore.kt), [MyMedicalDocumentsScreen](../app/src/main/java/com/example/vedaahar/document/ui/MyMedicalDocumentsScreen.kt), [VedOCR plan](VEDOCR_INTEGRATION_PLAN.md) |
| Assessment sync and records | [AssessmentSyncSection](../app/src/main/java/com/example/vedaahar/assessment/AssessmentSyncSection.kt), [AssessmentSyncCoordinator](../app/src/main/java/com/example/vedaahar/assessment/AssessmentSyncCoordinator.kt), [assessment_sync.py](../backend/apps/agentic_reports/assessment_sync.py) |
| Actual graph and canonical adapter | [graph.py](../backend/agent_engine/graph.py), [assessment_adapter.py](../backend/agent_engine/assessment_adapter.py), [integration_service.py](../backend/agent_engine/integration_service.py) |
| Agent 2 and safety | [nutrition.py](../backend/agent_engine/agents/nutrition.py), [conditions.py](../backend/agent_engine/agents/conditions.py), [food_retrieval.py](../backend/agent_engine/agents/food_retrieval.py), [diet_planning.py](../backend/agent_engine/agents/diet_planning.py), [diet_replanner.py](../backend/agent_engine/agents/diet_replanner.py), [safety.py](../backend/agent_engine/agents/safety.py) |
| Agent 3, LangChain and Chroma | [lifestyle.py](../backend/agent_engine/agents/lifestyle.py), [ayurveda_rag.py](../backend/agent_engine/agents/ayurveda_rag.py), [ingestion.py](../backend/agent_engine/rag/ingestion.py), [retriever.py](../backend/agent_engine/rag/retriever.py), [RAG config](../backend/agent_engine/rag/config.py) |
| Backend routes, model persistence, generation | [root URLs](../backend/vedaahar_backend/urls.py), [agentic URLs](../backend/apps/agentic_reports/urls.py), [models](../backend/apps/agentic_reports/models.py), [services](../backend/apps/agentic_reports/services.py), [generation](../backend/apps/agentic_reports/generation.py), [settings](../backend/vedaahar_backend/settings.py) |
| Review, content gates and final metadata | [agentic views](../backend/apps/agentic_reports/views.py), [serializers](../backend/apps/agentic_reports/serializers.py), [engine report workflow](../backend/agent_engine/services/report_workflow.py), [demo DoctorRepository](../app/src/main/java/com/example/vedaahar/doctor/data/DoctorRepository.kt), [commented Doctor API contract](../app/src/main/java/com/example/vedaahar/doctor/data/DoctorApiContract.kt) |
| Personalized draft PDF and Android export | [draft_pdf.py](../backend/apps/agentic_reports/draft_pdf.py), [PatientDraftPdfActions](../app/src/main/java/com/example/vedaahar/agentic/PatientDraftPdfActions.kt), [PublicPdfDownloads](../app/src/main/java/com/example/vedaahar/agentic/PublicPdfDownloads.kt), [PatientPdfStore](../app/src/main/java/com/example/vedaahar/agentic/PatientPdfStore.kt) |
| Hospital discovery versus verified directory | [CommunityCareScreen](../app/src/main/java/com/example/vedaahar/CommunityCareScreen.kt), [FindHospitalsScreen](../app/src/main/java/com/example/vedaahar/care/FindHospitalsScreen.kt), [HospitalFinderViewModel](../app/src/main/java/com/example/vedaahar/care/HospitalFinderViewModel.kt), [discovery views](../backend/apps/community_care/discovery_views.py), [directory views](../backend/apps/community_care/views.py) |
| Doctor profile and real booking | [DoctorDirectoryScreen](../app/src/main/java/com/example/vedaahar/care/DoctorDirectoryScreen.kt), [BookingApi](../app/src/main/java/com/example/vedaahar/network/BookingApi.kt), [BookingViewModel](../app/src/main/java/com/example/vedaahar/booking/BookingViewModel.kt), [booking views](../backend/apps/consultations/booking_views.py), [booking services](../backend/apps/consultations/booking_services.py) |

## Rendering and validation

Both images are rendered from the single Mermaid block above using Mermaid CLI 12 and its ELK layout, with a white background. The SVG is scalable; the PNG is rendered with a longest side of at least 4K. The diagram deliberately uses a large documentation canvas rather than reducing its text to fit a crowded 16:9 poster. It remains one connected flowchart with eight main subgraphs, and the Markdown contains no alternative diagrams.
