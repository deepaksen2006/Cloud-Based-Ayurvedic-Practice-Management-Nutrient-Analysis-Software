# VedOCR Integration Plan for VedAmrit

**Status:** Planning only; integration is not implemented.  
**Audit date:** 31 October 2026, Asia/Calcutta.  
**Authorized output:** `D:\VedAmrit\docs\VEDOCR_INTEGRATION_PLAN.md` only.  
**Implementation gate:** Stop after this document. Explicit owner approval is required before Phase 1 implementation.

## 1. Executive Summary

Integrate the **existing Home -> Upload Medical Document -> My Medical Documents** experience with Django-owned document storage and a private VedOCR service. Retain the Kotlin/Compose application, Django JWT authentication, PostgreSQL, existing patient identity, and all unrelated features.

The most consequential verified finding is that Android upload/history currently operates on **device-local files and SharedPreferences**, with simulated upload progress. It does not call a medical-document backend. History displays a simulated clinical sheet containing fixed medical information and verification claims rather than the original file. No patient medical-document model, upload endpoint, or uploaded-document summarization pipeline was found in the inspected Django source. Existing doctor certificate uploads and agentic report PDFs serve different purposes and must not be reused as patient-document storage.

Local VedOCR is a working-shaped FastAPI extraction implementation, not a patient records service. It supports PDF/JPEG/PNG, embedded PDF text, Tesseract, optional PaddleOCR fallback, metadata, laboratory rows, additional medical sections, warnings, and unverified results. Operational readiness is **unproven**: runtime dependencies are incompletely declared, the Tesseract path is hardcoded, endpoints lack service authentication, and no latency measurements were executed in this audit.

**Recommendation:** Android sends a bounded multipart upload to Django. Django stores the original privately and creates a durable queued document record. A separately supervised Django worker calls the existing synchronous VedOCR single-file endpoint, validates the response, and saves the result in PostgreSQL. Android polls authenticated Django document detail and displays the genuine original beside explicitly unverified extraction. Start with a PostgreSQL-backed worker to avoid introducing a broker into this Windows development setup; revisit a supported task-queue platform when workload measurements justify it. The worker, leasing, and recovery are proposed new infrastructure, not existing capabilities.

Do not expose FastAPI to Android, automatically import legacy unowned files into the next logged-in account, treat extraction as diagnosis, or feed OCR automatically into diet/treatment generation.

## 2. Verified Current Architecture

### Evidence conventions and audit limits

- **Verified** means source inspected in the local working tree, not that behavior passed a runtime test.
- **Proposed** means a future change requiring approval and implementation.
- **Unmeasured/unverified** means runtime state, performance, deployment behavior, or an acceptance test was not exercised.
- VedAmrit root: `D:\VedAmrit`. All VedAmrit paths below are relative to that root.
- Android source shorthand **A/** means `app/src/main/java/com/example/vedaahar/`.
- Backend shorthand **B/** means `backend/`.
- VedOCR shorthand **O/** means `C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr\`. Every referenced active OCR module below was verified locally. GitHub was not substituted for local code and no clone was created.
- Source discovery excluded virtual environments, Git internals, build output, compiled files, and caches. Existing generated sample-response/test-result files were not accepted as proof of execution. No real patient document contents or live credential files were needed.
- No applicable `AGENTS.md` was found in the searched project trees or checked ancestor locations. The workspace already contained extensive user changes; this plan describes the current working tree, not a clean upstream revision.
- No dependencies were installed; no services, application tests, benchmarks, migrations, or database-changing commands were run. No Android device was queried. Database configuration is verified; database contents and applied migrations are not.
- The configured Tesseract executable path exists on disk (read-only path check). Executability, version, English language data, Python package availability, and Paddle model availability remain unverified. Virtual environments were not audited.

### Source-backed architecture inventory

| Area | Verified source | Finding |
|---|---|---|
| Home | `A/PatientDashboardScreen.kt`, especially `VedamritHomeContent` and `UploadDocumentCard` | Home upload card invokes `onUploadDocumentClick`; profile also exposes document navigation. |
| Navigation | `A/AppNavigation.kt:646`, `:666`, `:700`, `:736` | Existing upload route plus history routes, including optional `docId`; callbacks use local `MedicalDocument` IDs. |
| Upload | `A/document/ui/UploadMedicalDocumentScreen.kt:263` | OpenDocument picker, native camera, selected image preview, 10 MiB validation, local save, simulated progress. |
| Scanner | `A/document/ui/MedicalDocumentScanner.kt:83` | Separate camera-preview modal; multi-page UI but first-page-only JPEG export. Not called by the active upload screen. |
| History/store | `A/document/ui/MyMedicalDocumentsScreen.kt:203`, `A/document/MedicalDocumentStore.kt:12` | Global local preference list, seeded entries, local rename/delete/share records; simulated viewer/download. |
| HTTP/JWT | `A/network/ApiClient.kt`, `AuthInterceptor.kt`, `TokenRefreshAuthenticator.kt`, `AuthTokenStore.kt`, `AuthApi.kt` | Retrofit/OkHttp with bearer tokens, refresh and session-change protections. No document API. |
| Patient cache precedent | `A/network/PatientSession.kt`, `A/profile/PatientProfileRepository.kt` | Existing account partition uses API origin plus JWT user ID. It partitions caches; Django remains authorization authority. |
| Django apps | `B/vedaahar_backend/settings.py` | Django contrib apps, DRF, authentication, doctors, consultations, dietplans, agentic_reports, community_care, voice_gateway. No medical_documents app. |
| Django auth/database | `B/vedaahar_backend/settings.py`, `B/apps/authentication/{urls,views,serializers}.py` | Default JWT + IsAuthenticated; PostgreSQL default, optional SQLite; access lifetime 8 hours and refresh lifetime 14 days in source. Login/register return access, refresh, user. |
| Patient ownership | `B/apps/agentic_reports/models.py`, `views.py` | `PatientProfile.user` is OneToOne to AUTH_USER_MODEL; assessments/plans/runs reference users; patient queries filter `request.user`. |
| Existing file uploads | `B/apps/doctors/models.py`, `serializers.py`, `migrations/0001_initial.py` | Doctor profile image and degree certificate only; not patient reports. |
| Agentic/reporting | `B/apps/agentic_reports/{models,views,services,generation,urls}.py`, `B/agent_engine/{contracts,graph}.py` | Assessment-driven generation, patient queries, doctor-review gates, final-report metadata and gated draft PDF endpoint. |
| Private service precedent | `B/apps/voice_gateway/client.py`, `views.py` | Opt-in service boundary with private bearer token, fixed target, limits, safe errors and request IDs. Voice's raw WAV/no-spooling protocol must remain separate. |
| Local VedOCR | `O/main.py`, `routers/ocr.py`, `schemas.py`, `config.py`, active `services/*.py` listed in section 4 | Stateless synchronous processing behind async FastAPI routes; no database, patient auth, durable queue, or result history. |

Existing `B/apps/agentic_reports/migrations/0001_initial.py` creates assessments, AgentRun, WellnessPlan, DoctorReview and FinalReport; `0002_patientprofile.py` adds PatientProfile; `0003_doctorassignment_wellnessplan_assignment.py` adds assignment relationships. These are not uploaded-document models. Models in consultations and dietplans also do not hold patient-uploaded originals. Migration application state was not checked.

## 3. Existing Medical Document Upload Flow

### Verified current trace

1. Home `UploadDocumentCard` calls `onUploadDocumentClick`; `A/AppNavigation.kt` navigates to `upload_medical_document`.
2. `UploadMedicalDocumentScreen` keeps selected file and step state in Compose `remember`, not a document ViewModel. PDF/JPEG/PNG selection uses `ActivityResultContracts.OpenDocument`. Camera uses `TakePicture`, a `camera_documents` cache URI, and the existing FileProvider.
3. `parseUriToFileDetails` reads provider display name, advertised size, MIME and extension. It then reads **all bytes** into memory, including before final size rejection. It accepts MIME **or** extension; it does not validate true content. Unknown size falls back to byte count. Missing bytes are nullable; the current upload guards do not guarantee a readable non-empty source.
4. Image preview decodes bytes with `BitmapFactory`. PDF selection shows metadata/type; no PDF-page rendering was found. Camera capture creates a JPEG file; cancellation/old camera cache cleanup is not comprehensively handled.
5. `uploadSelectedDocument` runs delays (400/350/400/300/200 ms) and advances progress values. This is **not network transfer or OCR latency**. It calls `MedicalDocumentStore.addDocument`, hardcodes `pageCount=1`, and saves generic document metadata. Some form state exists, but the handler derives the title from the filename and does not forward doctor/notes input.
6. Store generates a UUID, attempts to write bytes to `context.filesDir/medical_documents`, and writes JSON metadata into `vedamrit_medical_documents/documents_list`. File-write failure is swallowed with `runCatching`, so success can be shown with no local file. No patient/account key is included.
7. Success UI claims the record was securely added; after 1.2 seconds it navigates to history. These claims do not establish server persistence or encryption.
8. History reads the same global store. Search/filter/newest-oldest sorting work on local metadata. First access seeds three fictional records. Rename and delete alter that local list/file. Share only appends recipient/purpose/duration text; it creates no actual permission or recipient delivery. Download shows a toast.
9. `DocumentViewerModal -> ClinicalDocumentSheet` renders fixed patient demographics, fixed lab/prescription/radiology details, accreditation, signature and VERIFIED RECORD text. It does **not** render `localPath`. This must never serve as a real patient's original or extracted result.
10. `AuthRepository.logout` clears JWTs and navigation resets onboarding; it does not account-partition the medical-document store. Account switching can therefore expose another account's local document metadata.

### Scanner reality

`MedicalDocumentScannerModal` captures `TakePicturePreview` bitmaps and allows add/retake thumbnails. Flash and detection feedback are UI state/decoration, not verified camera flash or document detection. Export compresses only `capturedPages.firstOrNull()` as JPEG while reporting the count of all pages. A sample-bitmap fallback also exists. The active upload screen does not reference this modal. Do not promise a live multi-page scanner today.

| Capability | Current classification |
|---|---|
| Home navigation, file picker, native photo capture | Source-implemented; device behavior not tested here |
| Image preview | Implemented locally; bounded decoding and lifecycle handling need work |
| PDF preview | Metadata only; actual page viewer missing |
| Upload progress/server persistence/OCR | Frontend simulation/local-only; backend integration missing |
| History/search/rename/delete | Functional local logic; no server synchronization or account isolation |
| Share/download | Simulation; no secure sharing grant or real download |
| Clinical document display | Placeholder content; unsafe to reuse for genuine records |
| Document repository/ViewModel/API | Not found for this feature; patterns exist in other features |

`app/src/test/java/com/example/vedaahar/MedicalDocumentTest.kt` covers model defaults, formatting, options and simulated search/share logic. Several checks duplicate rules outside production handlers. It does not establish actual upload, viewer accuracy, storage isolation, OCR, or network correctness. It was read, not executed.

## 4. VedOCR Codebase Findings

### Active code and responsibilities

| Verified local file | Actual behavior and relevant limit |
|---|---|
| `O/main.py` | FastAPI version string 0.2.0, router prefix `/api/v1`, custom OpenAPI file-picker schema, root and health endpoints. `/health` returns a constant healthy object without checking engines. |
| `O/routers/ocr.py` | Validates filename suffix, document_type and bytes after reading the whole upload. Calls loader and processing inline; filters fields, merges fallback sections, normalizes diagnostic list to dictionary, constructs response, PDF and ZIP exports. No service authentication. |
| `O/schemas.py` | Pydantic response models for fields/timeline/labs/medications/pages; free-form dicts for some medical sections. Defaults review_required=true, verified=false. No contract-version field or overall processing-status enum. |
| `O/config.py` | dotenv-backed `MAX_UPLOAD_MB=20`, `MAX_PDF_PAGES=100` defaults. No OCR credential, engine path configuration, concurrency limit or aggregate deadline. |
| `O/requirements.txt` | fastapi, uvicorn[standard], python-multipart, pydantic, python-dotenv, pymupdf, pillow, opencv-python, numpy; versions unpinned. Missing unconditional `pytesseract` and `reportlab` imports; PaddleOCR/PaddlePaddle and pytest are also undeclared. |
| `O/services/document_loader.py` | PyMuPDF opens PDF bytes; rejects over configured pages; pages with **any image** are rendered at matrix 3x3 even if rich embedded text exists. Text-only pages use embedded text; blank/vector-only pages render for OCR. PIL decodes image. All pages collected in memory. |
| `O/services/ocr_service.py` | Sequential page extraction; catches page errors, combines text, metadata-first fields then fallback fields, cleans names, builds timeline, optional medical extraction. Returns warnings and unverified flags. |
| `O/services/printed_ocr.py` | Unconditional pytesseract import, hardcoded `C:\Program Files\Tesseract-OCR\tesseract.exe`; English language check; image variants and PSM 11/6. Six possible main Tesseract passes, each timeout 20 s. Optional Paddle fallback instantiates PaddleOCR on demand; coordinate/cell lab OCR adds calls with 10/20 s timeouts. No whole-document deadline. |
| `O/services/image_preprocessor.py` | EXIF transpose, grayscale/autocontrast/sharpening, RGB NumPy conversion, max side 2600 after decoding. Loader can allocate large rendered images before this limit. |
| `O/services/field_extractor.py` | Heuristic labeled metadata/date extraction, document-type inference and additional section parsers. Its date normalizer can return an unparsed original string. |
| `O/services/lab_results_extractor.py` | Heuristic inline/table-cell parsing, test/result de-duplication, source_text, result/reference separation and missing/not_performed handling. Unit extraction currently derives from reference-range text; do not assume independently verified units or complete column fidelity. |
| `O/services/medical_extractor.py` | Explicit labels/sections for clinical information, vitals, medications and diagnostics. These are extracted source assertions, not generated advice or image interpretation. |
| `O/services/metadata_extractor.py` | Label/layout heuristics, name checks, document type from filename/text, day-first date parsing and timeline selection. Preserves original date internally, but active public pipeline removes it. |
| `O/services/name_corrector.py` | Title-cases names and uses a small correction map; output can differ from exact source spelling. |
| `O/services/pdf_report.py` | ReportLab generates a **derived extraction PDF**, with unverified/manual-review notice and escaped text; it is not the uploaded original and not an approved wellness report. |
| `O/services/sorting.py`, `tests/test_sorting.py` | Separate helper defaults to admission_date descending and accepts admission/discharge sorting only; active router has its own logic. The test calls the default helper with document_date inputs and expects ascending order, a visible source/expectation mismatch. Not run; no pass/fail execution claimed. |
| `O/tests/test_field_extractor.py` | One labeled-field/date test expects document_date from extract_fields, but the current extract_fields body does not populate that field; active metadata extraction lives elsewhere. Treat as a stale-test baseline issue, not runtime evidence. No comprehensive image/PDF/API/engine failure coverage found. Not run. |

Backup modules and alternate names (`*_backup*`, `printed_1ocr.py`, `ocr_service1.py`, `field_extractor.py1`) exist but are not the imports followed by the active router/pipeline. Do not plan around them.

### Files, pages, fallbacks and uncertainty

- **Searchable PDF:** text-only pages bypass OCR with engine `pymupdf_embedded_text`; a logo/image makes the loader render that page for OCR. Embedded text is a fallback after image OCR where available. Embedded text is not inherently verified.
- **Scanned PDF:** rendered per page at 3x, then preprocessing, Tesseract, optional PaddleOCR and optional table OCR. Multi-page PDFs are processed sequentially and text concatenated. Page response retains page number/engine/status/text, not field-level bounding boxes.
- **JPG/JPEG/PNG:** single PIL-decoded image, English printed OCR. Animation/multi-frame image iteration is not implemented. No verified handwriting/Hindi OCR capability is established by this code.
- **Fallback:** Tesseract first tries RGB/PSM11 and returns early for heuristic quality; otherwise multiple image/PSM candidates. Paddle is tried for inadequate text and selected only if its heuristic quality is better. Paddle failures are printed and return empty text. Both engines may fail yet the HTTP request can still succeed with empty extraction.
- **Timeline:** report_date -> document_date -> sample_collection_date -> admission_date -> order_date -> discharge_date. `high`/`medium` are heuristic date-source labels, not numeric OCR accuracy or medical confidence. Missing dates remain absent; upload date must not substitute for report date.
- **Metadata mismatch:** schema declares `patient_id`, `pathologist_name` and a nested document_type, but the router allowlist drops those keys. Original date fields are stripped by `_clean_fields`. Do not promise them to Android without a future additive contract change. Top-level document_type remains available.
- **Partial failure:** page errors/setup_required/no_text_detected add warnings. No readable text adds warnings and empty fields; OCRResponse still returns review_required=true, verified=false. HTTP 200 therefore does not mean useful extraction or all engines ready.
- **Schema loss:** OCRPage does not declare the internal page `error` field, so public output does not reliably preserve detailed page errors. Warnings are necessary but should be sanitized before display.
- **Data fidelity:** combined text loses precise field/page provenance; fallback extractors may disagree; unit inference, decimal OCR, name correction, date ambiguity, and deduplication can alter/lose detail. Preserve original and raw text and require human comparison. Missing results are not zero or normal.

### Operational findings

No measured latency distribution exists from this audit. Main OCR can attempt up to 6 x 20 s per page before extra table calls or Paddle initialization; this is a static timeout exposure, **not measured duration or a total upper bound**. With 100 pages and eager rendering, CPU/RAM/time can be large. The router's `async def` functions directly invoke blocking OCR without moving it off the event loop. Ordinary helper calls are not automatically offloaded by FastAPI; this supports the concurrency risk assessment. See [FastAPI async behavior](https://fastapi.tiangolo.com/async/).

Existing tests cannot be assumed green: the two source-level expectation mismatches above must be reproduced in an isolated environment, then corrected against the intended active contract. Do not change correct extraction behavior merely to satisfy obsolete helper tests. Add route-level coverage because the active router does not call services.sorting.sort_results.

Runtime engine/package versions, cold model downloads, processor/memory requirements, extraction accuracy and p50/p95 latency must be measured on synthetic/de-identified fixtures in Phase 2. A successful health response does not establish readiness. README startup says port 8000 and describes fewer document types/endpoints than source; the integration must explicitly use port 8001 for OCR to avoid Django's proposed 8000.

## 5. Integration Gap Analysis

| Gap | Reuse | Required future work | Priority |
|---|---|---|---|
| Simulated upload/progress | Existing picker, camera and screen | Real multipart transfer, response-driven states, bounded staging | Release blocker |
| No patient document backend | JWT, request.user ownership pattern, PostgreSQL | Focused medical_documents app; no duplicate PatientProfile or auth system | Release blocker |
| Global local records/legacy ambiguity | PatientSession pattern | Partition/cancel/purge feature caches; never auto-assign unowned legacy data | Release blocker |
| Fabricated clinical viewer | Existing screen layout/theme | Render original bytes and actual OCR values; remove false verification claims | Release blocker |
| Scanner first-page export | Existing capture/review concept | Full-resolution capture and real multi-page PDF, or clearly single-page capture until implemented | High |
| OCR incomplete dependencies/path | Existing active engines | Pin required imports, configurable binary, preloaded optional model profile | High |
| OCR unauthenticated/blocking/unbounded | Existing extraction endpoint | Private auth, resource/process limits, bounded concurrency, readiness | Release blocker |
| No processing lifecycle | Existing generation status concepts only | Durable queue, leases, attempts, deadlines, retry and restart recovery | High |
| No verified medical provenance | Original file and OCR warnings | Immutable OCR payload plus explicit patient correction/review overlay | High |
| Public development media mapping | Existing Django storage configuration | Separate private root/storage backend, authorized content response | Release blocker |
| Simulated sharing/download | Existing buttons | Real private original download; retain sharing as unavailable until a real grant workflow is approved | High |

## 6. Recommended Architecture

### Synchronous versus asynchronous

| Option | Benefits | Costs/failure behavior | Decision |
|---|---|---|---|
| Android waits for Django -> OCR -> response | Fewer moving parts for a single tiny fixture | Android general authenticated read timeout is 60 s; OCR may exceed it. Disconnection creates ambiguous success and duplicate uploads; web workers blocked. | Use only a controlled service-contract experiment; not patient-facing architecture. |
| Django durable queue + worker -> synchronous private OCR | Upload acknowledged after durable persistence; Android reconnects; retry/recovery independent of activity/app lifetime | New worker supervision, row claims, leases and recovery must be implemented/tested. | Recommended initial integration. |
| Broker/task framework + workers | Useful scaling/routing/retry tooling | No verified broker/task-worker infrastructure in current requirements/settings; adds deployment and Windows development complexity. | Reassess for multi-host/high-volume deployment after benchmark and operations review. |

**Initial proposed implementation:** a PostgreSQL-backed queue represented by document state plus attempt records, consumed by a separately supervised Django management command `process_medical_documents`. It polls eligible rows and atomically claims them. Do not start tasks in a request-thread, `asyncio.create_task`, or web-process background thread. A row remains discoverable after upload commit even if the web process dies; no broker publish can be lost.

Use `select_for_update(skip_locked=True)` only in short PostgreSQL transactions; commit before network OCR, and fence completion using an attempt token/revision. SQLite does not validate this locking design. [Django's select_for_update documentation](https://docs.djangoproject.com/en/5.2/ref/models/querysets/#select-for-update) describes backend support and transaction testing considerations.

Keep FastAPI's synchronous single-file contract; Django's asynchronous API is separate. Refactor private OCR execution off the ASGI event loop or isolate processing in a bounded subprocess executor. Begin with one OCR job at a time on the laptop. Reject excess service work with retryable capacity status. Worker HTTP timeout alone cannot kill upstream computation; add a real service job deadline and process termination/recycling before enabling automatic retries under load.

**Proposed starting limits, to calibrate:** one file/request, 10 MiB original (matches Android), 20 pages, 25 megapixels/image, 4 MiB JSON response, bounded text/rows/depth, 1 active OCR job, 5 s connect timeout and 180 s whole-attempt deadline. These are engineering budgets, not measured capacity. Raster memory must be bounded per page before rendering. Phase 2 may reduce limits; a 20-page acceptance target is invalid unless representative cases meet the deadline. Service, worker lease and proxy timeouts must agree; choose lease >= deadline + cleanup margin, with safe expiry recovery.

Default new feature disabled using proposed `MEDICAL_DOCUMENTS_ENABLED=false` and `VEDOCR_ENABLED=false`. Do not silently fall back to simulated server success when disabled. Keep other endpoints and workloads independent.

## 7. Mermaid Architecture Diagram

```mermaid
flowchart TD
    A[Existing Android Home and Upload screen] -->|HTTPS multipart and JWT| D[Django document API]
    D -->|request.user and document ownership| P[(PostgreSQL document and attempt records)]
    D -->|validated original bytes| S[(Private original storage)]
    D -->|202 document ID| A
    W[Supervised Django document worker] -->|claim committed queued row and lease| P
    W -->|read validated original| S
    W -->|private multipart and service credential| O[VedOCR FastAPI]
    O --> E[Bounded PDF text or printed OCR extraction]
    E -->|Unverified structured JSON and warnings| W
    W --> V[Validate contract and quality state]
    V -->|fenced update| P
    A -->|JWT detail and history requests| D
    D -->|owner-checked results and original| A
    R[Patient review and corrections] -->|versioned review overlay| D
    L[Possible later approved AI consumer] -.->|separate reviewed-data contract| P
```

All boxes involving document APIs, private storage integration, queue, worker, and review overlay are proposed. VedOCR extraction and Android selection UI exist separately today. No arrow to AI is enabled by this plan.

## 8. End-to-End Document Flow

1. Authenticated patient enters existing upload route. Capture an immutable account/session generation and API origin for this operation.
2. Picker/photo/scanner yields an owned staged URI/file. Validate non-empty stream, byte count, signature/parser, dimensions/pages and type. Preview real image/PDF; user confirms upload.
3. Create a stable upload idempotency UUID before network I/O, scoped to account and content fingerprint. Stream bounded multipart to Django; report bytes sent. Repeating a lost-response upload uses the same key.
4. Django authenticates JWT before feature handling, enforces patient eligibility/quota and validates request fields/file. Ignore/reject supplied owner/user/patient IDs. Owner is `request.user`; OCR patient-name text never changes it.
5. Store the original under a server-generated opaque key in private storage; compute size/hash; transactionally create document queued state and idempotency binding. If DB commit fails, remove staged object; a reconciliation job removes orphan objects after a grace period. Respond only after storage and metadata succeed.
6. Return 202 with ID/status/detail/content links and poll guidance. Android distinguishes “Uploaded” from “Processing”; unknown response outcome remains recoverable via the idempotency lookup/retry.
7. Worker claims row under a lease, creates attempt, opens stored file handle, and forwards `file` plus `document_type=auto` to fixed private `/api/v1/ocr`. Use an opaque filename with correct suffix rather than patient's original filename. Send service credential, never patient JWT or account details.
8. VedOCR extracts text/sections without long-term patient storage. Authentication/resource limits proposed in Phase 2 must run before expensive processing.
9. Django bounds/parses/schema-validates JSON, preserves raw extracted data and raw text, classifies useful/partial/no-text result, and saves timestamps/warnings/review state with compare-and-set attempt token. Stale/deleted jobs cannot write.
10. Android polls detail at 2/4/8 s, then at most every 15 s with jitter; honor Retry-After. Stop when terminal, backgrounded, logged out or screen disposed. Resume from server state on return, not elapsed progress animation.
11. Patient views original and extracted values, compares missing/uncertain fields, saves a review/correction overlay. Reviewed by patient does not mean clinically verified.
12. History fetches paginated owner-scoped server records and shows upload date separately from extracted report date. Original remains viewable after OCR failure. Retry queues a new attempt for the same document; delete hides/revokes access immediately and schedules reliable physical purge.

## 9. Android Integration Design

### Existing screens and proposed files

Reuse `A/document/ui/UploadMedicalDocumentScreen.kt`, `MyMedicalDocumentsScreen.kt`, `MedicalDocumentScanner.kt`, `A/PatientDashboardScreen.kt` and `A/AppNavigation.kt`. Reuse shared JWT/OkHttp patterns, account cache precedent and VedAmrit cream/forest-green/olive theme. No separate OCR app or parallel upload entry point.

Add proposed `A/network/MedicalDocumentApi.kt`, `A/network/dto/MedicalDocumentDtos.kt`, `A/document/MedicalDocumentRepository.kt`, `MedicalDocumentViewModel.kt`, `DocumentUploadSource.kt`, `DocumentSessionCache.kt`, `DocumentFileStore.kt`, and `A/document/ui/MedicalDocumentResultsScreen.kt`, `MedicalDocumentOriginalViewer.kt`. Distinguish server UUID from local staging ID; document IDs in navigation are strings, not integer plan IDs.

### Selection, preview and transfer

- Continue OpenDocument with PDF/JPEG/PNG MIME filters. Copy to bounded private staging on Dispatchers.IO when needed for repeatable refresh/idempotent upload. Do not trust advertised size or extension alone; stop copying at limit+1. Reject absent streams/zero bytes, check actual bytes and decoded content. Avoid `readBytes()` of arbitrary provider content and UI-thread decoding.
- Native full-resolution photo capture remains the minimum supported camera path. Preserve EXIF rotation, offer retake and delete cancelled/old staged photos. Show permission-denied recovery and camera-unavailable state.
- Keep scanner entry inside the same upload screen. Only enable multi-page output after it creates a real PDF from every captured page in order with bounded pages/resolution. Replace `TakePicturePreview` thumbnails as upload source with full-resolution files; remove sample bitmap fallback. If deferred, label capture single-page and do not show a false page count/detection/flash capability.
- PDF preview uses a local descriptor/PdfRenderer page viewer, with corruption/encryption errors and bounded raster dimensions; do not use HTML/WebView to execute document content. Image preview uses sampled decoding. Allow page navigation/zoom and remove/reselect.
- Map user metadata (`title`, document category, optional patient-reported date, notes/provider) distinctly from OCR fields. Keep upload timestamp server-owned. Vaccination Record/Other may map to auto/unknown; Android labels must not be sent as unsupported VedOCR enum values.
- Stream multipart with an OkHttp RequestBody that counts actual bytes written. “100% sent” does not mean stored or processed. A refresh replay must reopen staging safely, retain same idempotency key, and verify unchanged account. Do not increase all API timeouts globally to accommodate OCR.

### State and session behavior

Proposed UI states: Selecting -> PreviewReady -> Uploading(bytes,total) -> UploadOutcomeUnknown or Queued(documentId) -> Processing -> Completed / CompletedWithWarnings / NoReadableText / Failed. UploadFailure is separate from OCR failure. A document persists when its processing fails.

Repository owns networking/mapping and typed errors; ViewModel exposes StateFlow and survives rotation; collect with lifecycle awareness. Do not put files/bytes/tokens in navigation arguments or saved instance state. Pass ID only and reload with ownership checks. Poll while visible; use no background transfer framework initially unless process-death upload continuation becomes a requirement. An interrupted transfer retries from staged bytes; accepted server work continues independently.

Capture `PatientSession.currentKey` and a session generation for each request/poll/staging handle. Reuse AuthInterceptor expectedPatientKey and refresh-session tags, but also check session generation before applying results, opening files or updating cache. Same-user logout/login must invalidate stale callbacks too. On token store invalidation/logout/account switch: cancel feature jobs, clear visible results, revoke file grants, remove ephemeral originals/preview caches, and construct a new owner-bound repository/ViewModel. Never show previous account fallback data on 401/403.

`MedicalDocumentStore`'s global legacy list cannot safely identify ownership. Do not automatically migrate it to the logged-in patient or upload seed records. Quarantine legacy entries from authenticated history; offer explicit user-selected re-import of a genuine local original with ownership confirmation. Retain legacy files until the owner chooses removal or an approved retention policy applies. New patient history starts empty unless Django holds records.

## 10. Django Integration Design

### Reuse and new boundary

No suitable patient medical-document model/API exists. Propose focused `B/apps/medical_documents/` rather than placing OCR into authentication, doctor certificates, voice_gateway or AgentRun. Reuse AUTH_USER_MODEL, PatientProfile identity, DRF JWT, PostgreSQL and request.user filtering. Do not create another patient table. PatientProfile may be linked through user; document upload should not depend on an assessment/wellness plan being present.

Proposed modules: `apps.py`, `models.py`, `serializers.py`, `views.py`, `urls.py`, `permissions.py`, `validators.py`, `storage.py`, `services.py`, `ocr_client.py`, `ocr_contracts.py`, `processing.py`, `errors.py`, `management/commands/process_medical_documents.py`, `management/commands/purge_medical_documents.py`, `migrations/0001_initial.py`, `tests/` and required package `__init__.py` files. Names are proposals; none were created in this planning task.

Add only app registration, document URL include, feature/storage/service settings and environment placeholders to existing backend configuration. Use explicit permissions on each view as well as defaults. Patient eligibility must be explicit; existing authentication has no verified universal patient-role flag. Initial policy can exclude staff/doctor-only identities while accepting authenticated patient login accounts, with tests for dual-role accounts once policy is settled. IsAuthenticated alone proves login, not a clinical role.

### Proposed public API (not existing endpoints)

All paths below have trailing slashes, require `Authorization: Bearer <patient-access-token>`, and owner-scope lookup before action. No public response includes storage keys, server filesystem paths, service URL or secrets.

| Method/path | Proposed request | Proposed result |
|---|---|---|
| `POST /api/medical-documents/` | multipart `file` required; `title`, `document_type=auto`, optional user metadata; required `Idempotency-Key` UUID | 202 queued; `Location` detail URL. Identical replay returns original document (202 active, 200 terminal); conflicting key/body gives 409. |
| `GET /api/medical-documents/` | bounded cursor/limit, optional status/category/search/sort | 200 owner-only page; default newest upload first; no raw text/large JSON in list. |
| `GET /api/medical-documents/{uuid}/` | none | 200 state, metadata, latest validated extraction/review overlay, warnings, permitted actions. Auth failure 401; absent/foreign UUID 404. |
| `GET /api/medical-documents/{uuid}/content/` | none | Authorized stream of exact original with safe Content-Type/Content-Disposition, no-store/nosniff. No unauthenticated MEDIA_URL. |
| `POST /api/medical-documents/{uuid}/retry/` | JSON `{ "expected_revision": 3 }`; idempotency UUID | 202 same document/new attempt if eligible; 409 if active/stale/nonretryable, 429 quota. |
| `PATCH /api/medical-documents/{uuid}/` | `{ "title": "Annual report", "expected_revision": 3 }` | 200 metadata only; owner/status/result/storage fields read-only. |
| `POST /api/medical-documents/{uuid}/reviews/` | versioned patient acknowledgment/corrections, see below | 201 immutable patient review overlay, optimistic concurrency check. Does not set verified=true. |
| `DELETE /api/medical-documents/{uuid}/` | optional expected revision | 202 deletion accepted, immediately inaccessible; repeat delete of own tombstone is safe. Purge is tracked/retried; foreign ID remains 404. |
| `GET /api/medical-documents/uploads/{idempotency_uuid}/` | none | Owner-scoped resolution of an uncertain upload response; 200 known document, 404 unknown. Never reveal another patient's key. |

Example upload (illustrative HTTP; not executed):

```http
POST /api/medical-documents/ HTTP/1.1
Authorization: Bearer <patient-access-token>
Idempotency-Key: 74ac5903-0858-4a32-b8f7-4d398a962ecc
Content-Type: multipart/form-data; boundary=<generated-by-client>

file=<original PDF bytes>; filename=report.pdf; content-type=application/pdf
title=Annual report
document_type=auto
```

Example 202 response, proposed only (IDs/timestamps are fictional contract examples):

```json
{
  "id": "5b8a1284-c092-4ca8-8b88-7bc577f3b09d",
  "title": "Annual report",
  "status": "queued",
  "uploaded_at": "2026-10-31T09:00:00Z",
  "file": {"name": "report.pdf", "mime_type": "application/pdf", "size_bytes": 248012, "page_count": 2},
  "revision": 1,
  "review_required": true,
  "verified": false,
  "detail_url": "/api/medical-documents/5b8a1284-c092-4ca8-8b88-7bc577f3b09d/",
  "content_url": "/api/medical-documents/5b8a1284-c092-4ca8-8b88-7bc577f3b09d/content/",
  "poll_after_seconds": 2
}
```

Example terminal detail excerpt, proposed, deliberately containing no invented medical findings:

```json
{
  "id": "5b8a1284-c092-4ca8-8b88-7bc577f3b09d",
  "status": "no_readable_text",
  "revision": 3,
  "review_required": true,
  "verified": false,
  "processing": {"attempt_count": 1, "started_at": "2026-10-31T09:00:02Z", "completed_at": "2026-10-31T09:00:12Z"},
  "extraction": {"fields": {}, "timeline": {}, "lab_results": [], "clinical_information": {}, "medications": [], "vitals": {}, "diagnostic_reports": {}, "pages": [], "raw_text": ""},
  "warnings": [{"code": "no_readable_text", "message": "No readable text was extracted. Compare with the original or upload a clearer copy."}],
  "patient_review": {"state": "unreviewed", "corrections": {}},
  "failure": null,
  "can_retry": false,
  "content_url": "/api/medical-documents/5b8a1284-c092-4ca8-8b88-7bc577f3b09d/content/"
}
```

Example list: `{ "results": [], "next_cursor": null }`. Example retry response: `{ "id": "5b8a1284-c092-4ca8-8b88-7bc577f3b09d", "status": "queued", "revision": 4, "poll_after_seconds": 2 }`. Example error envelope:

```json
{
  "error": {"code": "file_too_large", "message": "Choose a document of 10 MiB or less.", "retryable": false},
  "request_id": "57212d5d-25ca-44c4-b346-6b8d9c060f4a"
}
```

Patient correction example: `{ "expected_revision": 3, "extraction_version": 1, "acknowledged": true, "corrections": { "fields.report_date": { "value": null, "reason": "Date is unreadable in the original" } } }`. Allow only typed supported paths; bound values/reasons; record actor/time/base extraction version. A new OCR attempt makes an old review stale, never silently reapplies it to different data. Patient acknowledgment can set `patient_review.state=reviewed`; extraction's `verified=false` remains invariant and missing/failed fields may keep `review_required=true`. Do not expose a doctor-verification API until a separate clinical review policy is approved.

### Private client and response handling

Use fixed configured base URL plus fixed `/api/v1/ocr`, explicit multipart `file` and form `document_type`, an independent service credential, correlation ID, connect/read/total deadline, no redirects and bounded response read. Choose and pin a multipart-capable client (proposed `httpx`) in backend requirements later; do not depend accidentally on an AI library's transitive HTTP package. Reuse voice gateway security ideas, not its WAV serialization or strict same-host-only production assumptions.

Validate MIME/JSON shape, types, bounded strings/arrays/nesting, legal page numbers/status values and real calendar dates. Retain raw date text in extraction if returned; put invalid/unparsed date in a warning/manual-review value, not a DateField. Missing fields become null/empty as appropriate for public DTOs; they are never replaced with patient profile name, upload date, normal results or default units. Keep lab result strings including inequalities/text; no float coercion, unit conversion or clinical range interpretation in this integration.

Reject malformed required response structure as `upstream_contract_error`; preserve original, sanitized diagnostic code and retry policy. Force extraction unverified regardless of upstream flags. Classify no text versus engine failure using page statuses/readiness evidence; do not infer empty image means engine outage. Partial page errors produce completed_with_warnings when useful text survives. Every completed result still needs review because current VedOCR always returns unverified flags/warnings.

## 11. VedOCR API Contract

### Existing local API, verified in source

| Endpoint | Existing request | Existing response/behavior |
|---|---|---|
| `GET /` | None | Running message and docs path. |
| `GET /health` | None | `{ "status": "healthy" }`; liveness only, no engine check. |
| `POST /api/v1/ocr` | Multipart single `file`, form `document_type` default `auto` | `OCRResponse`, excluding None; synchronous completion, no task ID. Recommended internal integration target. |
| `POST /api/v1/ocr/pdf` | Same | Derived extraction PDF, `application/pdf`; not original. |
| `POST /api/v1/ocr/batch` | Repeated multipart `files`, document_type, sort_by default timeline_date, order asc/desc | Count/sort/date_format/results/review_required. Sequential; one unhandled document failure can fail whole batch. |
| `POST /api/v1/ocr/batch/pdf-zip` | Repeated files, document_type, sort_by, order | ZIP with exact originals, per-file JSON, all_results.json. Despite route name, active contents are originals/JSON, not generated per-document PDFs. Preserves failed file results and archives original uploads; high memory/aggregate-risk path. |

No existing OCR endpoint requires patient JWT or service credentials. API docs/OpenAPI are available by FastAPI defaults; restrict these in production. Batch routes are unnecessary for initial integration; disable/restrict externally and enforce aggregate limits if retained internally.

Existing `document_type` values: `auto`, `lab_report`, `medical_report`, `prescription`, `discharge_summary`, `admission_record`, `radiology_report`, `medical_bill`, `medical_certificate`, `unknown`. Explicit type overrides response classification; it does not create specialized diagnostic interpretation.

Existing `sort_by`: `timeline_date`, `report_date`, `document_date`, `sample_collection_date`, `order_date`, `admission_date`, `discharge_date`. Single-file endpoint has no sort parameters. Batch JSON sorts by chosen field with timeline fallback and unknowns last. ZIP validates sort_by for compatibility but uses fixed report/document/sample/admission/order/discharge priority and places undated/failed results last.

Existing effective response fields:

| Key | Existing type/content |
|---|---|
| `filename`, `document_type` | Required strings. |
| `fields` | Optional strings allowed through router: patient_name, hospital_name, doctor_name, document_date, report_date, order_date, sample_collection_date, admission_date, discharge_date, document_time, report_time, order_time, sample_collection_time, report_id, lab_id. Schema-only patient_id/pathologist_name are currently filtered out. |
| `timeline` | Optional date/date_source/confidence strings; semantic date validation remains needed downstream. |
| `lab_results` | List: required test_name; optional category/result/unit/reference_range/reported_flag/status/sample_type/collection_date/method/notes/source_text. |
| `clinical_information`, `vitals`, `diagnostic_reports` | Dictionaries of arbitrary JSON-shaped content; normalize/whitelist before UI. Diagnostic lists wrapped as reports where needed. |
| `medications` | List requiring medicine_name_and_instructions with optional strength/dosage/frequency/duration/route. |
| `pages` | List of page integer, engine/status strings, text default empty; no declared field confidence/coordinates/error. |
| `raw_text`, `warnings` | Text and list of warning strings. Sensitive; no request/response-body logging. |
| `review_required`, `verified` | Existing pipeline always true/false respectively. |

Illustrative shape conforming to the existing model, **not a captured response**:

```json
{
  "filename": "opaque-document.pdf",
  "document_type": "unknown",
  "fields": {},
  "timeline": {},
  "lab_results": [],
  "clinical_information": {},
  "medications": [],
  "vitals": {},
  "diagnostic_reports": {},
  "pages": [{"page": 1, "engine": "tesseract", "status": "no_text_detected", "text": ""}],
  "raw_text": "",
  "review_required": true,
  "verified": false,
  "warnings": ["No readable text was extracted."]
}
```

Existing single-file errors: 415 unsupported suffix; 400 invalid document_type/empty upload/loader ValueError/no pages; 413 configured byte limit; 500 uncaught processing/schema/PDF creation failures; framework 422 for missing multipart fields. No-readable-text can be HTTP 200. Content magic is not comprehensively enforced at route boundary. All bytes are read before length check, and page rendering can exhaust resources before lower-level catches.

### Proposed additive hardening contract

Add independent service bearer authentication (or mTLS at an internal gateway), `X-Request-ID` echo, contract version header, request/response caps, readiness endpoint checking selected engine profile, explicit sanitized engine error codes, and per-job capacity/deadline handling. Existing `/health` stays liveness. Configuration proposals include `VEDOCR_SERVICE_TOKEN`, `TESSERACT_CMD`, `OCR_ENGINE_PROFILE`, max pages/pixels/concurrency/deadline. They do not exist today.

Do not mandate Paddle in readiness if the approved profile is Tesseract-only; report it as unavailable capability. Missing unconditional imports still prevent boot even for searchable PDFs, so requirements must first be repaired. Pin a compatible PaddleOCR/inference runtime combination only after validating this code's predict/ocr APIs and offline models; use the official [PaddleOCR installation guide](https://www.paddleocr.ai/main/en/version3.x/installation.html) rather than untested latest-version assumptions.

Preserve backward compatibility for existing response fields. If provenance fields/original date text/patient_id/pathologist_name are later exposed, add a versioned contract and fixtures first; initial Android integration must use the current effective schema.

## 12. Database and Storage Design

### Proposed models; no schema change performed

| Entity | Fields and purpose |
|---|---|
| `MedicalDocument` | UUID primary key; immutable owner FK to AUTH_USER_MODEL (matching existing patient ownership); private original FileField/storage reference; safe original display filename; title; declared/detected MIME; exact byte count; SHA-256; page_count nullable until known; patient-selected category and OCR document_type separately; optional patient-reported date/notes/provider metadata; uploaded_at/updated_at; status; revision; attempt_count; current attempt token; next_attempt_at; lease_expires_at; started_at/completed_at; sanitized failure_code/message/retryable; extraction_version; validated OCR JSON including raw_text; warnings JSON; review_required default true; verified default false; contract/engine version metadata; deletion_requested_at/purged_at. |
| `DocumentProcessingAttempt` | UUID/token, document FK, unique document/attempt_number, queued/started/finished timestamps, lease/heartbeat as needed, terminal code, worker correlation ID, engine profile/contract version and metrics. Avoid duplicating PHI in attempt logs. Retain prior extraction versions only if approved retention requires them; version references must remain resolvable for reviews. |
| `DocumentReview` | document FK, actor FK, base extraction_version, document revision, correction JSON, acknowledgment/review type, created_at; append-only provenance. Patient corrections are distinct from immutable extracted data and clinical verification. Purge PHI with document; keep only policy-approved non-identifying audit event. |
| Upload idempotency binding | Unique `(owner, idempotency_key)` with content+metadata fingerprint and document reference; may be columns on document plus a minimal tombstone to retain deletion replay semantics. A deleted record's old key must never resurrect it. Retention window must cover client retries. |

Initial migration in a new app depends on swappable AUTH_USER_MODEL; no new PatientProfile is required. UUIDs provide non-guessable identifiers, not authorization. Index `(owner, -uploaded_at, id)` for stable pagination, `(status, next_attempt_at)` for queue, lease expiry for recovery and owner/key uniqueness. Enforce statuses/revision invariants and owner read-only behavior in services/serializers/tests. Use PROTECT owner deletion until the explicit document erasure workflow completes; decide account-erasure integration before production.

States: queued -> processing -> completed / completed_with_warnings / no_readable_text / failed. Retryable failure can transition to queued with backoff. Deletion_requested overrides all processing; purged tombstone is terminal. Do not conflate review state with processing status. A clean completed state is reserved for a future extractor with no review/quality warnings; current VedOCR usually yields completed_with_warnings even when text is useful.

### Private storage and deletion consistency

- Current `B/vedaahar_backend/settings.py` has MEDIA_ROOT=`backend/media`, MEDIA_URL=`/media/`; `urls.py` serves media when DEBUG. **Do not put patient originals in that tree.** Proposed `MEDICAL_DOCUMENT_PRIVATE_ROOT` resolves outside MEDIA_ROOT/STATIC_ROOT and any public server alias. Validate configuration fails closed if overlapping.
- Local private root can be an ignored directory such as `backend/private_medical_documents`, added to `.gitignore` only in a later approved phase. Random object keys, no user-supplied path components. Restrict Windows ACLs to service/operator; production private encrypted object bucket or restricted volume.
- Do not serialize `file.url` or expose local paths. Authorize request.user then stream with [Django FileResponse](https://docs.djangoproject.com/en/5.2/ref/request-response/#fileresponse-objects), or authorize a restricted internal proxy redirect. Temporary signed download URLs require separate expiry/revocation tradeoff review; choose authenticated streaming initially.
- Stage/quarantine original, validate and security-scan before processing, persist metadata and queued state atomically, then respond. Storage and PostgreSQL are not one transaction: handle rollback cleanup and reconcile orphans/missing objects.
- Deletion transaction marks tombstone/increments revision and cancels lease before physical purge. Every read checks deletion flag. Worker writes require matching live attempt/revision; no late OCR result may restore a deleted document.
- Purge command removes original, derived results/reviews, local server temporary files and eligible metadata; retry failed object deletion. Keep idempotency/deletion tombstone free of medical content for a bounded period. Return deletion pending honestly until purge succeeds.
- Define retention for originals, OCR text, corrections, attempts, rejected files, caches, backups and logs. Backups cannot always be edited instantly: expire on documented schedule and reapply deletion tombstones after restoration. Do not invent a legally mandated duration.

## 13. Security and Privacy

1. **Access:** JWT auth plus owner-filtered querysets for list/detail/content/rename/retry/review/delete and upload-key lookup. Test forged owner fields and UUID guessing across two accounts. No staff/doctor bypass by default; later clinician access needs explicit patient relationship/grant policy.
2. **File bounds:** enforce the same 10 MiB accepted-product limit at edge, Django upload handler and application stream, then VedOCR as defense in depth. Existing OCR 20 MiB/100-page defaults must be overridden/reduced for the integration. Do not rely on Content-Length; stop actual streamed bytes and constrain multipart overhead/body time and simultaneous uploads.
3. **Content:** validate extension, MIME, magic and decoder agreement; parse PDF safely, reject unsupported encrypted/corrupt/empty formats, constrain page/pixel/render budgets, reject mislabeled archives/executables and decompression bombs. Use CPU/memory/time-limited processing sandbox and approved malware quarantine/scan before original viewing or OCR. Never execute PDF scripts or embedded files.
4. **Service boundary:** private same-host loopback for development; restricted network/mTLS or TLS+rotatable service token in production. Allowlist configured service origin, reject redirects/client URL inputs and SSRF. Android never receives service secret or contacts FastAPI. Enforce auth on PDF/batch routes too, or disable them.
5. **Secrets:** environment/secret manager, separate patient JWT and service credentials, no checked-in values, no actual secret copied into this plan. Existing `.env.example` templates are placeholders; fail closed on missing integration credentials. Do not use Django's development secret default in production.
6. **Logging:** correlate opaque request/document/attempt IDs, status, duration, byte/page counts and sanitized codes. No original filename, patient name, OCR text, file body, bearer token or full upstream exception/body in app/ASGI/edge logs. Existing OCR prints filename/exceptions; replace before production. Disable body logging/crash-report payloads for this feature.
7. **Transport/cache:** production HTTPS Android -> Django; protect internal traffic across hosts; response Cache-Control private,no-store and nosniff. Do not put tokens in content URLs or rely on browser navigation to attach JWT. Download with authenticated client then local viewer.
8. **Device storage:** app-private owner-partitioned files with expiry and OS-backed protection; revoke grants/clear ephemeral caches on logout. Existing `allowBackup=true` and sample-only `backup_rules.xml`/`data_extraction_rules.xml` need explicit exclusions for JWTs, staged originals, cached OCR and medical documents in cloud backup/device transfer. This is part of integration privacy, not an instruction to change all app storage now.
9. **FileProvider:** existing provider is `PatientPdfProvider` defined inside `A/agentic/PatientPdfStore.kt`; it protects only `patient_draft_reports`, while camera URIs have existing behavior. New document paths require their own owner/read-mode checks and short read grants; never add broad filesDir/root mappings. Do not weaken draft PDF guards. Revoking a grant cannot recall a file already copied by a viewer; user export consent must reflect that limitation.
10. **Cleanup/retention:** close descriptors/uploads/PIL/PDF resources, bounded private temp directories, cleanup on success/failure/cancellation/restart, no cross-patient deduplication disclosure. Disk encryption, bucket policies, backup restoration and erasure tests are production gates.
11. **Abuse:** per-owner upload/bytes/storage quota, retry quota and global concurrency/backpressure, poll limits, failed-auth monitoring without PHI. Include parser/resource attacks and malicious OCR text as untrusted data; never turn it into an executable prompt/tool instruction.
12. **Clinical meaning:** unverified extraction is neither identity proof nor diagnosis. OCR patient name mismatch prompts review but cannot reassign document ownership. No automatic health-condition/profile update, prescriptions, advice, notifications or AI training/retrieval ingestion.

## 14. OCR Results UI

Use existing cream Surface, forest-green headers, rounded cards, serif page title and accessible body text. Status uses text/icons as well as color. Show actual original/extraction in two tabs on phones; optionally side by side on wider screens.

```text
< Back                 Medical Document
Annual report          Uploaded <server upload time>
[Needs review]         Extracted text is unverified.

[Original] [Extracted information]

Patient and report details
Patient name           <extracted value or Not detected>
Report date            <extracted date or Not detected>
Hospital / Laboratory  <extracted value or Not detected>
Doctor                 <extracted value or Not detected>

Laboratory results
<only returned rows: test, reported result, unit, range, reported flag>

Warnings / missing information
<bounded human-readable warnings with original available>

[Review fields] [Open original] [Retry extraction if eligible]
```

Show report date, sample date, admission/discharge dates separately when returned; provenance includes date_source and heuristic confidence explanation. Keep extracted patient name independent from signed-in account display. Hide unsupported schema-only fields rather than claiming they were extracted. Page details/raw text belong in an expandable section with a privacy-conscious copy action.

Lab rows preserve strings, missing units/ranges and `not_performed` states; show only source-reported flags, labeled “Reported flag”. Do not calculate “normal” status or add standard reference ranges. Clinical/medication/diagnostic sections appear only if returned, with “Extracted from document” label; extracted recommendations are quotations/source content, not new VedAmrit advice.

Patient review offers original comparison, missing/incorrect markers, explicit corrections and timestamped acknowledgment. Never show VERIFIED RECORD, accreditation, fake signatures or invented values. A patient-reviewed badge states the reviewer role. On blank extraction: “No readable text was extracted”; keep original visible and offer clearer re-upload. On partial extraction: show actual surviving values and page warnings. On service failure: show stored original and safe retry status, not empty fabricated fields.

History cards show real title/type/size/upload timestamp, separate report date if detected, processing badge and review state. Refresh server history after upload/delete/rename. Keep existing navigation and upload button. Real server sharing permissions are out of initial scope: remove false “Shared securely” behavior from live patient flow and explain unavailability until actual grants are implemented; original export can use explicit OS consent.

## 15. Error Handling

| Trigger | Proposed backend outcome | Android behavior | Retry policy |
|---|---|---|---|
| Unsupported/corrupt/empty/encrypted/oversized file | 400/413/415 with safe code; no queued document | Stay on preview/select; precise validation message | Choose valid file, no automatic retry |
| JWT expired, refresh valid | Existing refresh flow replays same-account repeatable upload | Continue without losing staged source | Same upload idempotency key |
| Refresh rejected/logout/account change | 401/session cancellation; no new-owner replay | Clear visible sensitive state, sign-in prompt | Require current account; no background stale replay |
| Phone offline before acknowledgment | Upload may be unknown; no fabricated success | Retain owner-bound staging/idempotency key, show resolve/retry | Resolve key or replay same key |
| OCR connect refusal/timeout | Original persists; attempt safe error, backoff | Uploaded; delayed/retry available | Bounded exponential backoff/jitter |
| OCR 401/403 | Service configuration failure, alert operator | Safe unavailable status | Do not loop patient retries until config repaired |
| OCR 429/503 capacity | Retry-After if valid, queued/backoff state | Waiting to process | Respect retry budget/global capacity |
| OCR malformed/oversized/non-JSON response | failed upstream_contract_error; no trusted result saved | Original available; extraction unavailable | Operator/contract repair; no blind retry loop |
| Page OCR error with useful other text | completed_with_warnings, review_required | Show partial data and page warnings | Manual retry only where useful |
| All text blank | no_readable_text unless explicit engine failure evidence | Show original, clearer scan guidance | Not automatically retried as outage |
| Engine missing despite liveness | failed engine_unavailable/readiness false | Safe unavailable explanation | Operator repair, then bounded retry |
| Storage write/DB commit failure | Upload fails; compensation/reconciliation | No server-success claim | Same key; check for committed document first |
| Worker crash/lease expiry | Reclaim after deadline/termination check | Queued/delayed, not stuck forever | New fenced attempt; old result rejected |
| Concurrent retry/delete/review | Row locks/revision checks; 409 stale or 404 deleted | Refresh detail; preserve typed user edits safely | No duplicate active attempt |
| Delete object purge failure | Hidden tombstone plus retryable purge task | Deletion pending; content inaccessible | Operator-visible bounded purge retries |

Initial proposed automatic budget: 3 total attempts for transport/capacity/transient 5xx only, starting ~15 s then ~60 s with jitter, constrained by upstream Retry-After and max backoff. An OCR client disconnect does not prove execution stopped; confirm job deadline/termination before retry. Retry does not create another original/document. Manual retry requires terminal eligible status, revision and quota; do not allow unlimited expensive reprocessing. Original-invalid errors require re-upload, not re-running the same bytes.

## 16. Agentic AI Compatibility

The inspected code has assessment/profile-driven agentic generation and report production, **not an uploaded-medical-document summarization workflow**. `B/agent_engine/rag/ingestion.py` ingests reference PDFs for RAG; it is not a patient-document upload/summarization API. `WellnessPlan.assessment_summary` and AI PDF generation summarize assessment/planning state, not OCR originals. The Android “Uploaded Document Summary” is UI metadata, not AI analysis.

Keep extraction outside `B/agent_engine/contracts.py`, `graph.py`, agents, report_workflow and `B/apps/agentic_reports/services.py`. Current doctor review/final-report approval gates remain independent. Never store an OCR upload as FinalReport, AgentRun, WellnessPlan or doctor degree certificate. Existing `AgenticPlanReportView` checks APPROVED; development draft PDF has its own eligibility checks. OCR-derived PDF is a third, unverified extraction artifact and must not bypass those checks.

A later separately approved AI phase may consume an explicit immutable snapshot of reviewed values with document/extraction/review provenance and appropriate permission. It must treat raw text as untrusted source data, exclude unreviewed uncertain values, preserve doctor approval and never infer patient consent from upload alone. This plan does not enable it.

Regression boundary: dosha and voice assessments, diet/lifestyle generation, profile/authentication, doctor assignments/reviews, PDF export and Community Care retain their existing routes/contracts. Use a disabled document feature flag and isolated tests; changes to ApiClient/provider/logout hooks must prove no regression to these consumers.

## 17. Implementation Phases

**All phases below are future work. None is marked implemented, executed or passed by this audit.** This document supplies the Phase 1 audit input, but Phase 1 also includes owner decisions, controlled baselines and contract/limit freeze. Approval to create this plan is not approval to implement any phase. Phases 3 and 4 intentionally establish persistence and isolation before processing integration; unsafe storage must not be an interim patient-facing release.

Testing commands refer to proposed test modules that must first be created in the indicated phase. Commands run from the roots specified in section 20 with isolated test settings; they must never target the owner's patient database/device profile. `TEST_DJANGO` below means `python -B manage.py test <labels> --settings=vedaahar_backend.medical_document_test_settings` from `backend`, after that proposed settings module exists. Angle-bracket labels are instructions, not literal shell input.

### Phase 1 — Readiness decisions and controlled baseline

| Required item | Plan |
|---|---|
| Objective | Freeze actual scope, identity/storage policy, limits and rollback boundaries before implementation. |
| Existing code | All source in sections 2–4; `.python-version`, `backend/.env.example`, `local.properties.example`, existing MedicalDocumentTest and report/auth tests. |
| Planned changes | Approve contract examples, asynchronous worker choice, patient eligibility, legacy-record quarantine, retention and scanner minimum scope. Record local revision/worktree baseline without discarding user edits. No agent modifications. |
| New files required | No application files for the audit itself. After explicit approval, proposed synthetic fixture inventory/test settings and later test files are prepared; any evidence documentation beyond this file needs separately authorized output scope. |
| Dependencies | Explicit approval to start Phase 1; permission to run isolated tests and later install tooling; available PostgreSQL test database and owner-selected OnePlus test strategy. |
| Implementation steps | 1. Recheck current source diff. 2. Resolve release-blocking questions in section 23. 3. Select safe fixture corpus and versions. 4. Set feature-disabled baseline. 5. Establish baseline auth/assessment/report tests with dedicated test resources. 6. Freeze API/storage/worker decision. |
| Testing commands | Read-only `git status --short`; `rg --files app/src/main backend/apps` with cache exclusions. Once isolated settings exist: `TEST_DJANGO apps.authentication apps.agentic_reports`; Android `gradlew.bat testDebugUnitTest --tests 'com.example.vedaahar.MedicalDocumentTest'`. Existing tests are not proof of OCR integration. |
| Acceptance criteria | No duplicate patient/auth/document backend discovered; owner agrees to missing-backend scope, genuine original viewer, isolation policy and non-AI scope; baseline failures are classified before new work. |
| Rollback strategy | No migration/data changes needed. Stop at decisions; retain this plan and user working-tree edits. Do not reset or clean existing changes. |
| Completion checklist | [ ] Approval recorded; [ ] source baseline; [ ] fixture/privacy policy; [ ] storage/identity decisions; [ ] baseline evidence; [ ] contract/limits frozen. |

### Phase 2 — VedOCR runtime readiness and private contract validation

| Required item | Plan |
|---|---|
| Objective | Prove local service behavior and bound latency/resources before connecting patient workflows. |
| Existing code | `O/main.py`, `routers/ocr.py`, `schemas.py`, `config.py`, `requirements.txt`, active loader/OCR/extractor modules and current tests. |
| Planned changes | Declare/pin unconditional imports; configurable Tesseract; selected optional Paddle profile; private authentication; meaningful readiness; request IDs, safe errors/logging, byte/page/pixel/JSON caps; whole-job deadline and bounded execution outside ASGI event loop. Preserve current JSON behavior unless additive/versioned. |
| New files required | Proposed `O/tests/test_api_contract.py`, `test_document_loader.py`, `test_printed_ocr.py`, `test_security_limits.py`, `O/services/runtime.py` for bounded executor/readiness/deadline, and synthetic fixtures. No new OCR router is necessary. |
| Dependencies | Approved dependency installation in separate venv; validated Python 3.11 profile; approved Tesseract binary/eng data; optional compatible Paddle runtime/model provisioning. |
| Implementation steps | 1. Resolve package import closure. 2. Run engine self-checks. 3. Add auth and caps before decoder/OCR. 4. Separate expensive execution. 5. Add process deadline/cancellation and readiness. 6. Validate all effective schemas. 7. Benchmark cold/warm fixtures by type/pages, CPU/RAM and extraction accuracy. 8. Calibrate limits/deadlines. |
| Testing commands | From O root, `python -B -m pytest -p no:cacheprovider tests/test_field_extractor.py tests/test_sorting.py tests/test_api_contract.py tests/test_document_loader.py tests/test_printed_ocr.py tests/test_security_limits.py`; engine checks and loopback startup in section 20. Benchmark only synthetic/de-identified corpus, with explicit recorded wall time and memory. |
| Acceptance criteria | Service boots from declared dependencies; missing primary engine fails readiness; optional Paddle absence is explicit; unauthorized calls fail; correct original formats/pages produce contract-valid unverified output; no-text is distinguishable; limits and job termination proven. Record measured p50/p95 rather than estimating. |
| Rollback strategy | Keep original service revision recoverable; stop new instance and restore previous configuration if contract breaks. No patient data migration. Keep integration disabled until fixed. |
| Completion checklist | [ ] imports pinned; [ ] engine profile; [ ] auth/readiness; [ ] bounded execution; [ ] empty/partial/corrupt tests; [ ] cold/warm latency/resource report; [ ] contract frozen. |

### Phase 3 — Django document persistence, upload and patient isolation

| Required item | Plan |
|---|---|
| Objective | Store/retrieve genuine originals under the authenticated owner before enabling OCR. |
| Existing code | `B/vedaahar_backend/{settings,urls}.py`, auth serializers/views, `B/apps/agentic_reports/models.py` and owner-filtered view patterns, existing media configuration. |
| Planned changes | Focused medical_documents app, models/migration, private storage, multipart validation, idempotent upload, owner-only list/detail/content, metadata rename, deletion tombstone/purge and disabled processing UI state. Never expose queued records without a worker rollout plan. |
| New files required | Proposed app package, models/serializers/views/urls/permissions/validators/storage/services/errors, initial migration and purge command; `B/vedaahar_backend/medical_document_test_settings.py`; `tests/test_upload.py`, `test_ownership.py`, `test_storage.py`, `test_deletion.py`, `test_idempotency.py`. |
| Dependencies | Phase 1 contract/policies, dedicated PostgreSQL database/storage, feature flag default false. Phase 2 finalized file caps. |
| Implementation steps | 1. Add additive schema/permissions. 2. Prove private storage cannot be publicly served. 3. Stream/quarantine/validate actual bytes. 4. Bind owner and idempotency fingerprint server-side. 5. Implement authorized original/history endpoints. 6. Handle DB/storage compensation. 7. Tombstone/purge with race tests. 8. Apply migration only to sandbox for validation. |
| Testing commands | `python -B manage.py makemigrations --check --dry-run`; `TEST_DJANGO apps.medical_documents.tests.test_upload apps.medical_documents.tests.test_ownership apps.medical_documents.tests.test_storage apps.medical_documents.tests.test_deletion apps.medical_documents.tests.test_idempotency`. Migration install/reversal rehearsal is on disposable DB only, after authorization. |
| Acceptance criteria | Same accepted bytes can be downloaded only by owner; anonymous/foreign IDs blocked; nonexistent and foreign IDs indistinguishable; no public media leak; byte/page limits and compensation work; idempotent replay creates one document; deletion hides immediately and purge evidence is honest. |
| Rollback strategy | Disable document API; retain additive tables/private originals safely. Do not reverse migrations or delete user data as operational rollback. Clean only sandbox fixtures through approved purge workflow. |
| Completion checklist | [ ] model/identity reuse; [ ] migration tested; [ ] private originals; [ ] cross-patient tests; [ ] idempotency; [ ] deletion/reconciliation; [ ] no OCR dependency on upload request. |

### Phase 4 — Django-to-VedOCR worker and durable processing

| Required item | Plan |
|---|---|
| Objective | Complete server-side extraction without blocking Android/Django requests. |
| Existing code | Phase 3 documents; `B/apps/voice_gateway/client.py` for security patterns only; existing `B/apps/agentic_reports/generation.py` for ID/status concepts, not job execution reuse. |
| Planned changes | Fixed multipart OCR client, strict validated response mapping, claim/attempt/lease/fencing, supervised worker, result persistence, quality classification and timestamps. No direct patient JWT forwarding or auto-AI consumption. |
| New files required | Proposed `ocr_client.py`, `ocr_contracts.py`, `processing.py`, `management/commands/process_medical_documents.py`, `tests/test_ocr_client.py`, `test_processing.py`, `test_worker_recovery.py`; explicit HTTP client requirement. |
| Dependencies | Phases 2 and 3; service credentials/deadlines and result schema frozen; real PostgreSQL locking tests, controlled worker storage access. |
| Implementation steps | 1. Implement bounded client and mock contract cases. 2. Discover committed queued rows. 3. Claim atomically and release DB transaction before HTTP. 4. Validate/map/save fenced result. 5. Exercise service auth/deadline/failure paths. 6. Recover crashed leases. 7. Confirm repeated processing cannot duplicate documents or restore deletion. |
| Testing commands | `TEST_DJANGO apps.medical_documents.tests.test_ocr_client apps.medical_documents.tests.test_processing apps.medical_documents.tests.test_worker_recovery`; proposed `python -B manage.py process_medical_documents --once` against sandbox only; controlled real-service synthetic upload from section 20. |
| Acceptance criteria | Upload acknowledges independently of OCR duration; worker restart recovers; useful/partial/empty/error JSON classified correctly; original remains accessible after failure; one active attempt/document; stale result rejected; output strictly owner-bound. |
| Rollback strategy | Stop worker, disable VEDOCR_ENABLED, keep originals/rows retrievable. Mark/recover active leases on restart; no reupload needed. Roll back client mapping independently from stored originals. |
| Completion checklist | [ ] fixed private client; [ ] contract validation; [ ] durable claim; [ ] deadlines/fencing; [ ] crash recovery; [ ] result states; [ ] sandbox server-side end-to-end evidence. |

### Phase 5 — Existing Android upload connected to Django

| Required item | Plan |
|---|---|
| Objective | Replace simulated upload in the existing screen with real patient-bound transfer and processing status. |
| Existing code | UploadMedicalDocumentScreen, ApiClient/JWT refresh, PatientSession, AppNavigation, native camera and selected image preview. |
| Planned changes | Repository/ViewModel/API/DTO layer, bounded repeatable staging, real PDF/image preview, byte progress and server-acknowledgment states, idempotency resolution, lifecycle/session guards. Retain same Home entry. |
| New files required | Proposed MedicalDocumentApi/DTOs, MedicalDocumentRepository/ViewModel, DocumentUploadSource/SessionCache/FileStore and original viewer; `app/src/test/java/com/example/vedaahar/document/MedicalDocumentRepositoryTest.kt`, `DocumentSessionTest.kt`, `app/src/androidTest/java/com/example/vedaahar/document/MedicalDocumentUploadTest.kt`. |
| Dependencies | Phase 3 public API and Phase 4 worker; agreed supported minimum camera/scanner scope. Dedicated fixture accounts. |
| Implementation steps | 1. Add API factory following existing auth patterns. 2. Move selection/transfer state to ViewModel. 3. Bound/copy/reopen source streams. 4. Preview actual bytes. 5. Replace delays/store save with multipart request. 6. Add same-key recovery and lifecycle polling. 7. Enforce logout/account-generation invalidation. |
| Testing commands | `gradlew.bat testDebugUnitTest --tests 'com.example.vedaahar.document.MedicalDocumentRepositoryTest' --tests 'com.example.vedaahar.document.DocumentSessionTest'`; `gradlew.bat assembleDebug -PagenticApiBaseUrl=http://127.0.0.1:8000/`; isolated instrumentation for MedicalDocumentUploadTest after test-build identity is approved. |
| Acceptance criteria | PDF/JPEG/PNG/photo transfers genuine bounded bytes; no simulated success/progress; refresh retries same operation; server state resumes after navigation/rotation; foreign account cannot receive late results; unsupported/empty/unknown-size sources handled. |
| Rollback strategy | Disable new server feature entry with clear unavailable state; retain genuine files privately. Never revert live users to fabricated upload-success claims. Shared API/auth changes must be individually revertible. |
| Completion checklist | [ ] same entry; [ ] real preview; [ ] streamed progress; [ ] server acknowledgment; [ ] lifecycle polling; [ ] token refresh; [ ] session-switch isolation. |

### Phase 6 — Actual OCR results and patient review

| Required item | Plan |
|---|---|
| Objective | Display only genuine source/extraction with explicit uncertainty and versioned patient corrections. |
| Existing code | MedicalDocument model/history viewer, VedAmrit theme, proposed detail API and original viewer. |
| Planned changes | Results route by UUID, metadata/lab/warnings UI, original/extracted tabs, no-text/partial states; replace ClinicalDocumentSheet for genuine records. Implement DocumentReview endpoint/overlay and stale review rejection. |
| New files required | Proposed MedicalDocumentResultsScreen and results/review DTO/state code; `B/apps/medical_documents/tests/test_reviews.py`; `app/src/test/java/com/example/vedaahar/document/MedicalDocumentResultMappingTest.kt`; `app/src/androidTest/java/com/example/vedaahar/document/MedicalDocumentResultsTest.kt`. |
| Dependencies | Phases 4 and 5; correction policy and distinction between patient review and clinical verification approved. |
| Implementation steps | 1. Map effective fields only. 2. Render actual original. 3. Add missing/partial/warning labels. 4. Preserve lab strings and reported flags. 5. Save typed correction overlay with extraction version/revision. 6. Remove fake patient/medical/verification content from production document path. |
| Testing commands | `TEST_DJANGO apps.medical_documents.tests.test_reviews`; `gradlew.bat testDebugUnitTest --tests 'com.example.vedaahar.document.MedicalDocumentResultMappingTest'`; isolated instrumentation MedicalDocumentResultsTest using synthetic complete/partial/empty/stale fixtures and the command template below. |
| Acceptance criteria | No invented medical values/accreditation/signatures; no unsupported confidence claim; no normal-value or upload-date substitution; patient review does not set clinical verified; original and correction provenance preserved; stale reviews fail safely. |
| Rollback strategy | Hide extracted/review tab if mapping fails; owner may still access original. Keep stored extraction/review versions intact; no fallback clinical template. |
| Completion checklist | [ ] actual source; [ ] effective fields; [ ] lab fidelity; [ ] uncertainty; [ ] patient correction audit; [ ] fake claims removed from real records. |

### Phase 7 — Server history, originals and complete scanner output

| Required item | Plan |
|---|---|
| Objective | Make uploaded records reliably retrievable across sessions/devices and eliminate scanner page loss. |
| Existing code | MyMedicalDocumentsScreen, MedicalDocumentStore, MedicalDocumentScanner, AppNavigation, PatientPdfStore/provider and file_paths.xml. |
| Planned changes | Paginated owner history/search/sort, server rename/delete, authorized original download/open, safe file grants, legacy quarantine, real full-resolution multi-page PDF scanner within existing upload flow. Keep sharing unavailable until a genuine server-grant design is separately approved. |
| New files required | Proposed scanner PDF encoder (`A/document/ScannedDocumentEncoder.kt`) and owner-checked original provider/store additions; `test_history.py`, Android DocumentHistoryTest, ScannerExportTest, MedicalDocumentOriginalAccessTest. |
| Dependencies | Phases 3/5/6; agreed retention/cache/provider/legacy policy; original viewer and scanner pixel/page budgets. |
| Implementation steps | 1. Replace global local history reads with owner-scoped repository. 2. Refresh after write actions. 3. Download/open exact original with account check at every open. 4. Revoke grants/cache at logout/delete. 5. Quarantine seed/unowned legacy entries. 6. Encode every captured page in order to genuine PDF. 7. Verify page count/content preservation and cancellation cleanup. |
| Testing commands | `TEST_DJANGO apps.medical_documents.tests.test_history`; `gradlew.bat testDebugUnitTest --tests 'com.example.vedaahar.document.ScannerExportTest'`; device DocumentHistoryTest/MedicalDocumentOriginalAccessTest via command template below with multi-page unique page markers; compare original downloaded hash against uploaded hash in sandbox. |
| Acceptance criteria | Re-login retrieves same server documents; account B sees none of A; pagination stable; deletes revoke content; scanner exports all selected pages at usable resolution; no sample bitmap; original content matches upload; no false secure-sharing promise. |
| Rollback strategy | Disable scanner enhancement or history write actions individually; preserve originals and server metadata. Do not auto-import/quarantine-delete ambiguous legacy data. |
| Completion checklist | [ ] paginated history; [ ] real originals; [ ] rename/delete sync; [ ] grant isolation; [ ] legacy quarantine; [ ] scanner all-page fidelity. |

### Phase 8 — Failure recovery, retries and concurrency

| Required item | Plan |
|---|---|
| Objective | Prove restart/network/failure recovery, not just happy-path extraction. |
| Existing code | New document client/worker/queue/ViewModel and existing refresh authenticator. |
| Planned changes | Calibrated retry budget/backoff, capacity handling, lease recovery and safe purge retry; user-visible failed/delayed states; unknown upload outcome reconciliation; same-user relogin cancellation. |
| New files required | Proposed `test_retries.py`, `test_races.py`, `test_failure_recovery.py`; Android MedicalDocumentRecoveryTest and device session-race scenarios. |
| Dependencies | Phases 2–7; controllable synthetic fault injection; genuine PostgreSQL transaction tests; upstream process cancellation proven. |
| Implementation steps | 1. Inject timeout/unavailable/bad JSON/engine failures. 2. Kill/restart sandbox workers mid-job. 3. Race retry/delete and two workers. 4. Drop upload response after commit. 5. Switch account/logout during transfer/poll/file-open. 6. Verify no duplicate original, no stale write and no privacy leak. 7. Calibrate time budgets from data. |
| Testing commands | `TEST_DJANGO apps.medical_documents.tests.test_retries apps.medical_documents.tests.test_races apps.medical_documents.tests.test_failure_recovery`; Android MedicalDocumentRecoveryTest; controlled process restarts on sandbox only. |
| Acceptance criteria | Retries bounded and meaningful; poisoned jobs reach visible terminal state; worker loss recovers; transient failures do not erase JWTs; deleted work never reappears; HTTP timeout cannot produce unbounded concurrent OCR retries. |
| Rollback strategy | Disable auto-retry, reduce concurrency to one and pause worker claims while preserving queue/originals. Resolve leases by audited recovery, not deleting rows. |
| Completion checklist | [ ] all failure classes; [ ] reconnect/idempotency; [ ] worker restart; [ ] two-worker race; [ ] delete fencing; [ ] account/refresh races. |

### Phase 9 — Security and production readiness

| Required item | Plan |
|---|---|
| Objective | Satisfy privacy, operational and deployment gates before real-patient release. |
| Existing code | Django settings/URLs/.env.example, OCR config/logging/runtime, Android manifests/network security/backup XML, file provider and feature boundary. |
| Planned changes | Private TLS/service auth/secret rotation, storage ACL/encryption, malware/resource sandbox, quota/rate limits, dependency locking and license review, no PHI logs, backup exclusions, deletion/retention/recovery operations, monitored worker supervision. |
| New files required | Proposed `tests/test_security.py`, `test_retention.py`, `test_configuration.py`; deployment/worker configuration and runbooks only in a later authorized location. New Android document test build identity/config if not already supplied. |
| Dependencies | Prior functional phases, owner privacy/retention decisions, approved hosting/worker technology and secret provisioning. |
| Implementation steps | 1. Review attack surface. 2. Verify no public document paths. 3. Exercise 401/403/auth rotation and malicious inputs. 4. Scan app/server logs and APK for secrets/PHI. 5. Validate backup exclusions, grant revocation, purge/orphan/restore handling. 6. Load-test budgets and service liveness/readiness separation. 7. Regress protected existing features. |
| Testing commands | `TEST_DJANGO apps.medical_documents.tests.test_security apps.medical_documents.tests.test_retention apps.medical_documents.tests.test_configuration apps.authentication apps.agentic_reports`; `python -B manage.py check --deploy` with staging settings; Android `testDebugUnitTest` plus approved release build with HTTPS URL and no debug flags. Review failures, do not treat command completion alone as pass. |
| Acceptance criteria | Private owner-only data paths, encrypted production transport/storage, resource limits under attack, no sensitive logs/backup leakage, tested purge/restore policy, isolated service credentials, healthy supervised worker and unchanged approval gates. |
| Rollback strategy | Disable feature and stop intake/claims, revoke integration credentials, retain protected originals, investigate safely. Do not roll back to public media storage or unauthenticated OCR. |
| Completion checklist | [ ] access/abuse review; [ ] production secrets/TLS; [ ] storage/backup; [ ] safe logs; [ ] deletion/restore drill; [ ] bounded load; [ ] existing-feature regression. |

### Phase 10 — Physical OnePlus end-to-end acceptance

| Required item | Plan |
|---|---|
| Objective | Validate Android -> Django -> VedOCR -> Django -> Android on actual OnePlus with safe accounts/files. |
| Existing code | Completed document feature, Gradle debug URL settings, USB ADB reverse and backend/service/worker processes. |
| Planned changes | No new product scope; fix only observed integration defects within approved changes. Record physical-device evidence and release decision. |
| New files required | Proposed `app/src/androidTest/java/com/example/vedaahar/document/MedicalDocumentEndToEndTest.kt` if automation is practical; sanitized evidence in a subsequently authorized location. No evidence file beyond this Markdown is authorized now. |
| Dependencies | Phases 1–9, authorized OnePlus USB debugging, selected device serial, isolated app identity and two synthetic patient accounts, dedicated PostgreSQL/private storage. |
| Implementation steps | 1. Confirm test app cannot access owner's existing session. 2. Reverse Django 8000 only. 3. Sign in test A. 4. Upload PDF, scanned photo and real multi-page scanner output. 5. Observe upload/queued/processing/actual results. 6. Compare original and fields. 7. Reopen history/restart. 8. Exercise service outage/retry/delete. 9. Switch A->B and same-user relogin during pending work. 10. Regress voice/dosha/AI approval/PDF/Community Care/auth paths. |
| Testing commands | Section 20 ADB commands and isolated instrumentation `MedicalDocumentEndToEndTest`; server test commands from prior phases; record exact serial/model/OS/app/API revision and each observed result. |
| Acceptance criteria | All final criteria in section 24 observed on physical device; no cross-account data, no lost pages/fabricated values, reliable original/history/recovery, sanitized evidence and owner sign-off. |
| Rollback strategy | Turn off integration flags, remove only test-owned device build/network mapping if approved, stop sandbox services and retain safe diagnostic evidence. Never uninstall/reset the owner's production app or erase their data. |
| Completion checklist | [ ] actual OnePlus evidence; [ ] all supported sources; [ ] true results/original; [ ] history/restart; [ ] failures/retry; [ ] two-account isolation; [ ] unchanged existing features; [ ] release sign-off. |

## 18. File-by-File Change Matrix

**Every change below is proposed.** “Existing” means found/read locally. Abbreviations A/B/O are expanded in section 2. No application changes in this table were made by the planning task.

| File/path | Existence | Planned action and purpose | Phase |
|---|---|---|---|
| `A/PatientDashboardScreen.kt` | Existing | Keep Home entry/callback; only adapt live history/status if needed. | 5/7 |
| `A/AppNavigation.kt` | Existing | Inject owner-bound document VM, results-by-UUID route, session invalidation and existing history callbacks. | 5/6 |
| `A/document/ui/UploadMedicalDocumentScreen.kt` | Existing | Replace delays/local success with real source preview/upload/status; retain picker/photo design. | 5 |
| `A/document/ui/MedicalDocumentScanner.kt` | Existing | Integrate capture flow when complete; all-page PDF, full resolution, no sample/detection/flash claims unsupported by hardware. | 7 |
| `A/document/ui/MyMedicalDocumentsScreen.kt` | Existing | Server history/actions and genuine original/results; retire ClinicalDocumentSheet for patient records and simulated download/share. | 6/7 |
| `A/document/ui/UploadMedicalDocumentSection.kt` | Existing | Keep current banner; adapt only if used by integrated route, no duplicate upload flow. | 5 if needed |
| `A/document/MedicalDocument.kt` | Existing | Server ID/status/extraction/review metadata or separate DTO mapping; do not retain fictional defaults as real findings. | 5/6 |
| `A/document/MedicalDocumentStore.kt` | Existing | Retire global store from live history; quarantine unowned legacy entries; patient-scoped cache facade only if still needed. | 5/7 |
| `A/network/ApiClient.kt` | Existing | Add document API factory using expected owner; document-specific transfer limits, preserve other clients. | 5 |
| `A/network/AuthInterceptor.kt`, `TokenRefreshAuthenticator.kt` | Existing | Reuse; alter only if session-race tests expose a gap. Repeatable body/idempotency remains document-layer responsibility. | 5/8 |
| `A/network/AuthTokenStore.kt`, `PatientSession.kt` | Existing | Reuse invalidation observer/partition key; do not expose tokens to UI. New feature adds generation guard. | 5 |
| `A/auth/AuthRepository.kt`, `AuthViewModel.kt` | Existing | Preserve auth contracts; integrate document cache cancellation at existing logout boundary only if VM observer is insufficient. | 5/8 if needed |
| `A/profile/PatientProfileRepository.kt` | Existing | Pattern reference only; no modification required for OCR. | None |
| `A/network/MedicalDocumentApi.kt`, `A/network/dto/MedicalDocumentDtos.kt` | New, proposed | Retrofit multipart/list/detail/content/retry/review/delete contracts and DTOs. | 5/6 |
| `A/document/MedicalDocumentRepository.kt`, `MedicalDocumentViewModel.kt` | New, proposed | API mapping, upload recovery, lifecycle polling and account-bound state. | 5 |
| `A/document/DocumentUploadSource.kt`, `DocumentSessionCache.kt`, `DocumentFileStore.kt` | New, proposed | Bounded staging/replay, session guard, private preview/download cache and grant cleanup. | 5/7 |
| `A/document/ScannedDocumentEncoder.kt` | New, proposed | Real multi-page bounded PDF encoding from full-resolution captures. | 7 |
| `A/document/ui/MedicalDocumentResultsScreen.kt`, `MedicalDocumentOriginalViewer.kt` | New, proposed | Accurate extraction/review UI and real local PDF/image preview. | 5/6 |
| `A/agentic/PatientPdfStore.kt` | Existing | Carefully extend provider access checks for new document root or separate provider; preserve draft-only rules. | 7/9 |
| `app/src/main/res/xml/file_paths.xml` | Existing | Narrow document-cache mapping only with provider ownership guard. | 7 |
| `app/src/main/res/xml/backup_rules.xml`, `data_extraction_rules.xml` | Existing | Exclude medical files/results/staging and tokens from backup/transfer as required by approved policy. | 9 |
| `app/src/main/AndroidManifest.xml` | Existing | Reuse existing camera/network/provider; declare new narrow provider only if chosen; review backup behavior. | 7/9 |
| `app/src/debug/AndroidManifest.xml`, `app/src/debug/res/xml/debug_network_security_config.xml`, `app/src/main/res/xml/network_security_config.xml` | Existing | Existing debug HTTP/release deny-cleartext configuration; preserve, validate. No production HTTP exception. | 9/10 |
| `app/build.gradle.kts` | Existing | Reuse agenticApiBaseUrl/release HTTPS settings. Add proposed documentUiTest flag with .documenttest identity and release-exclusion guard if approved; do not reuse booking/voice identity implicitly. | 5/10 |
| `app/src/test/java/com/example/vedaahar/MedicalDocumentTest.kt` | Existing | Retain useful model coverage; replace mock-only clinical assumptions with production handler/repository behavior coverage. | 5–8 |
| `app/src/test/java/com/example/vedaahar/document/` | New, proposed | Repository/session/result/scanner/retry behavior tests named in phases. | 5–8 |
| `app/src/androidTest/java/com/example/vedaahar/document/` | New, proposed | Picker/preview/results/history/grant/account/OnePlus scenarios named in phases. | 5–10 |
| `B/apps/medical_documents/{__init__,apps,models,serializers,views,urls,permissions}.py` | New, proposed | Focused app, owner model, authorized public API. | 3/6 |
| `B/apps/medical_documents/{validators,storage,services,errors}.py` | New, proposed | Real file limits, private persistence, idempotency/actions, safe failures. | 3 |
| `B/apps/medical_documents/{ocr_client,ocr_contracts,processing}.py` | New, proposed | Fixed private multipart client, bounded response validation, worker state machine. | 4 |
| `B/apps/medical_documents/management/commands/process_medical_documents.py`, `purge_medical_documents.py` | New, proposed | Separate supervised queue worker, purge/orphan reconciliation; package init files required. | 3/4/8 |
| `B/apps/medical_documents/migrations/0001_initial.py` | New, proposed | Add document/attempt/review/idempotency schema with existing user identity. | 3 |
| `B/apps/medical_documents/tests/` | New, proposed | Test modules named in phases, with isolated fixtures/storage and real PostgreSQL transaction cases. | 3–9 |
| `B/vedaahar_backend/medical_document_test_settings.py` | New, proposed | Isolated PostgreSQL test DB, temporary private storage and fail-closed test settings. No live secrets file. | 1/3 |
| `B/vedaahar_backend/settings.py` | Existing | Register app, explicit feature/private storage/worker/OCR settings; no broad media-serving changes needed for unrelated files. | 3/4/9 |
| `B/vedaahar_backend/urls.py` | Existing | Add `/api/medical-documents/` include; keep unrelated routes. | 3 |
| `B/.env.example` | Existing | Add empty integration credential/private-storage settings and documented safe defaults. | 3/4 |
| `B/requirements.txt` | Existing | Pin explicit chosen private HTTP client; no OCR engines in Django environment. | 4 |
| `.gitignore` | Existing | Ignore new private/temp/test storage and isolated environments after actual location decision; never commit patient bytes. | 3 |
| `B/apps/agentic_reports/{models,services,generation,views}.py`, `B/agent_engine/` | Existing | Reference only; no AI contract/gate modifications in initial OCR integration. | None |
| `O/main.py` | Existing | Engine readiness/lifespan and restricted docs behavior; keep liveness distinct. | 2 |
| `O/routers/ocr.py` | Existing | Internal auth/deadline/capacity/error/request-ID boundary; keep single-file schema stable. Disable unused batch/PDF routes where appropriate. | 2/9 |
| `O/config.py`, `.env.example` | Existing | Engine path/profile, service credential, limits/deadline/concurrency configuration. | 2 |
| `O/requirements.txt` | Existing | Pin complete mandatory runtime and approved optional OCR/test dependencies. | 2 |
| `O/schemas.py` | Existing | Preserve current effective schema; add versioned error/provenance fields only with contract tests. | 2 if necessary |
| `O/services/document_loader.py`, `image_preprocessor.py` | Existing | Page-at-a-time resource bounds, pixel limits before heavy render/decode, close resources, safe encrypted/corrupt handling. | 2/9 |
| `O/services/printed_ocr.py` | Existing | Remove hardcoded path, bounded job execution, deliberate engine lifecycle/cold model handling, safe logging. | 2 |
| `O/services/ocr_service.py` | Existing | Stable warning codes/quality signals and controlled provenance; preserve unverified result semantics. | 2 |
| `O/services/{field_extractor,lab_results_extractor,medical_extractor,metadata_extractor,name_corrector}.py` | Existing | Initial reuse; change only proven fidelity defects under fixtures (dates/units/source names), not speculative medical inference. | 2/6 if needed |
| `O/services/pdf_report.py` | Existing | Retain as optional derived output, declare ReportLab import; do not replace original or approved AI PDF. | 2/9 |
| `O/services/runtime.py` | New, proposed | Bounded executor, readiness, capacity and actual job-deadline enforcement. | 2 |
| `O/tests/test_api_contract.py`, `test_document_loader.py`, `test_printed_ocr.py`, `test_security_limits.py` | New, proposed | Missing runtime/API/page/error/security coverage and synthetic fixtures. | 2 |
| `docs/VEDOCR_INTEGRATION_PLAN.md` | Created by this planning task | Sole authorized artifact; contains analysis and future roadmap. | Planning only |

## 19. Testing Matrix

**Execution status for every row: NOT RUN in this planning audit.** Existing test source is evidence of intent only. Proposed tests are future files, not installed or passing tests. Use synthetic or specifically authorized de-identified reports, two test users and disposable PostgreSQL/private storage. Record expected/actual outcomes, code revision, engine profile/version, timings and sanitized artifact IDs; avoid real document screenshots in logs.

| Layer/case | Expected observation and evidence |
|---|---|
| VedOCR valid scanned image | Engine reports actual engine; source-grounded text/fields and unverified flags. Golden labels compared, not just HTTP 200. |
| VedOCR searchable PDF | Embedded text path for image-free PDF, image/logo mixed path accounted for; output compared with source. |
| VedOCR scanned PDF | Raster/OCR path, no text substitution; decimal/name/date errors measured. |
| VedOCR multi-page | Distinct page markers all present/in order; partial page failure preserves successful pages and warnings. |
| VedOCR empty/no readable text | Empty fields/lists, explicit no-text warnings, unverified true/false flags, no fabricated diagnosis. |
| VedOCR unsupported file | 415 or agreed hardened error before expensive processing, safe response. |
| VedOCR corrupted/encrypted file | Safe 400 validation result or versioned error; no crash/hang/leaked exception. |
| VedOCR primary engine unavailable | Readiness rejects selected required profile; processing failure explicit, no false clean success. |
| VedOCR Paddle missing | Tesseract-only profile works; optional capability absent; declared fallback behavior tested. |
| VedOCR missing unconditional import | Fresh locked environment catches missing pytesseract/reportlab before release. |
| VedOCR type/schema filtering | Effective router allowlist tested; patient_id/pathologist_name not promised; pages/defaults match actual model. |
| VedOCR extraction fidelity | Ambiguous dates, inequalities, not_performed, units, table columns, duplicate tests, correction/name normalization and page provenance limitations documented. |
| VedOCR resource/deadline/capacity | Large page/pixel/bomb/slow jobs bounded before allocation; process actually terminates; concurrent job refusal/readiness behavior measured. |
| VedOCR HTTP 200 with page errors | Django classifies useful partial vs blank failure correctly instead of success from status code alone. |
| Django successful upload | Exact original persisted privately, owner set from JWT, queued ID/idempotency binding durable before 202. |
| Django JWT missing/invalid | 401 before feature work; no public content. |
| Django expired token | 401 then Android refresh same-account replay; invalid refresh fails safely. |
| Django patient ownership | Client owner/patient fields cannot choose or change owner; no OCR-name ownership assignment. |
| Django cross-patient denial | B cannot list/detail/content/rename/retry/review/delete A's UUID or resolve A's upload key; foreign/nonexistent responses match. |
| Django OCR timeout | Original retained; failed/delayed state and bounded retries; late result cannot overwrite new attempt. |
| Django service unavailable | Clear status/backoff, no impact on upload authentication or other APIs. |
| Django invalid upstream auth/JSON/size/schema | Sanitized errors, no unvalidated payload saved as trusted result; no endless automatic retry. |
| Django database persistence | Reconnect/restart retains metadata/extraction/status; actual PostgreSQL FK/index/constraint/locking behavior exercised. |
| Django upload idempotency | Simulated response loss + replay yields same document; conflicting payload key yields 409; owner scope verified. |
| Django retry processing | Same document/original, incremented attempt, one active claim, quota/backoff enforced. |
| Django two workers/crash | TransactionTestCase or equivalent real connections; exclusive claim, lease recovery, stale completion fencing. |
| Django deletion | Content inaccessible immediately; purge eventually removes file/JSON/reviews; retries handle object deletion failure. |
| Django delete vs OCR/retry | No resurrected results/original links; deleted old upload key cannot recreate document. |
| Django review | Typed patient overlay, actor/version provenance, raw OCR immutable; stale revision/extraction rejected; verified remains false. |
| Django private media/storage | Anonymous `/media/...` guesses cannot retrieve originals even DEBUG; no private path serialized; orphan cleanup tested. |
| Android file selection | PDF/JPEG/PNG, cancel/reselect, unknown-size/misleading provider/empty URI, over-limit stop and useful errors. |
| Android preview | Genuine PDF pages/image orientation, corruption/permission failure and large-image bounds; no fixed clinical sheet. |
| Android scanner | Full-resolution all-page output with unique page markers, retake/order/cancel, no sample fallback or inflated page count. |
| Android upload progress | Real bytes sent and separate server acknowledgment; network loss does not show success or create duplicate upload. |
| Android processing status | Queued/processing/partial/no-text/failure reflect backend; poll stops on background/logout and resumes safely. |
| Android results display | Only actual effective fields; nulls, missing units and reported flags shown truthfully; patient review distinct from doctor verification. |
| Android errors/retry | Refresh, Wi-Fi loss, timeout, offline, 413, 429, upstream failure and unknown response outcomes have distinct recovery. |
| Android history | Server data after relaunch/login; pagination/search/filter/sort consistency, rename/delete refresh. |
| Android logout/account switch | A->B and A logout->A relogin during request/poll/file-open; no stale content/cache/grants/replay. |
| Android backup/export | Medical caches/tokens excluded per policy; narrow provider roots/read-only grants, foreign owner open denied. |
| Existing-feature regression | Auth/refresh, profile/dosha, voice, diet/lifestyle, doctor-review gates, PDF export and Community Care unchanged by shared-client/provider changes. |
| OnePlus end-to-end | Actual test app -> Django:8000 -> private OCR:8001 -> DB -> test app results, originals and history; service stop/retry/delete/account isolation observed. |

Do not use simple response equality as clinical accuracy proof. Measure per-field extraction error/missingness against a curated expected source transcription. Agree release thresholds after representative layouts exist; no justified numeric accuracy target can be derived from this audit.

## 20. Local Development Commands

**Runbook only: none of these setup/start/test/device commands was executed during planning.** Execute applicable blocks only after explicit phase approval. Environment setup installs packages, startup may use test databases, and future migrations require separately authorized sandbox/deployment actions. Paths below identify the requested existing projects for this Windows laptop; they are not production defaults. Do not overwrite existing venvs, `.env`, `local.properties` or credentials.

### A. Establish read-only prerequisites

```powershell
Set-Location -LiteralPath 'D:\VedAmrit'
git status --short
py --list
Get-Command adb -ErrorAction SilentlyContinue
Get-NetTCPConnection -State Listen -LocalPort 8000,8001 -ErrorAction SilentlyContinue
```

Do not kill an existing listener without identifying its purpose. Ports 8000/8001 here are proposed local ports, not verified running processes. Android Gradle defaults to `http://10.0.2.2:8000/` for an emulator; actual ignored local property overrides were deliberately not inspected. OCR README uses port 8000; override to 8001 for this topology. Django has no verified dedicated health endpoint in the inspected root URL/auth routes.

### B. VedOCR separate environment and engine verification

After Phase 2 has repaired and pinned dependencies, create a **new** environment only if this chosen directory does not already exist:

```powershell
Set-Location -LiteralPath 'C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr'
if (Test-Path -LiteralPath '.venv-integration') { throw 'Choose an unused integration environment directory.' }
py -3.11 -m venv .venv-integration
.\.venv-integration\Scripts\python.exe -m pip install -r requirements.txt
.\.venv-integration\Scripts\python.exe -m pip check
.\.venv-integration\Scripts\python.exe -B -c "import fastapi, uvicorn, multipart, pydantic, dotenv, pymupdf, PIL, cv2, numpy, pytesseract, reportlab; print('Required imports loaded')"
```

Current requirements are insufficient, so the install block must not be mistaken for a guaranteed boot recipe today. Optional Paddle installation belongs in an approved compatible lock/profile, not a blind upgrade. Pre-provision approved models before readiness testing; model download can consume network/disk even without patient input.

Set an operator-selected executable path, not a production hardcode. In current source only the hardcoded path is honored; environment-driven path becomes effective **after Phase 2 changes**:

```powershell
$env:TESSERACT_CMD = 'C:\Program Files\Tesseract-OCR\tesseract.exe'
& $env:TESSERACT_CMD --version
& $env:TESSERACT_CMD --list-langs
.\.venv-integration\Scripts\python.exe -B -c "import os,pytesseract; pytesseract.pytesseract.tesseract_cmd=os.environ['TESSERACT_CMD']; print(pytesseract.get_tesseract_version()); print(pytesseract.get_languages(config=''))"
# Only for the approved Paddle profile:
.\.venv-integration\Scripts\python.exe -B -c "import paddle,paddleocr; print(paddle.__version__); print(paddleocr.__version__)"
```

Verify `eng` is listed and both synthetic scanned/text PDFs work. Optional imports alone do not establish model readiness or engine accuracy. No Tesseract/Paddle installation was performed by this audit.

### C. FastAPI startup on loopback 8001

Current config recognizes MAX_UPLOAD_MB/MAX_PDF_PAGES only. The remaining variables below are **proposed Phase 2 settings**; current code ignores them. Do not assume setting a token protects the unmodified service.

```powershell
Set-Location -LiteralPath 'C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr'
$env:MAX_UPLOAD_MB = '10'
$env:MAX_PDF_PAGES = '20'
$env:OCR_ENGINE_PROFILE = 'tesseract'
$env:OCR_MAX_IMAGE_PIXELS = '25000000'
$env:OCR_MAX_CONCURRENCY = '1'
$env:OCR_JOB_DEADLINE_SECONDS = '180'
if ([string]::IsNullOrWhiteSpace($env:VEDOCR_SERVICE_TOKEN)) { throw 'Provision an independent integration service token securely first.' }
.\.venv-integration\Scripts\python.exe -B -m uvicorn main:app --host 127.0.0.1 --port 8001
```

Use a dedicated terminal. Avoid reload/multiple OCR processes initially; model initialization and memory per process must be measured. In another terminal:

```powershell
Invoke-RestMethod -Uri 'http://127.0.0.1:8001/health'
$ocrHeaders = @{ Authorization = 'Bearer ' + $env:VEDOCR_SERVICE_TOKEN }
# Proposed readiness route after Phase 2; this route does not exist today:
Invoke-RestMethod -Uri 'http://127.0.0.1:8001/ready' -Headers $ocrHeaders
```

Current `/health` is a constant liveness response. Readiness must verify required engine/profile and bounded runtime initialization, without uploading patient data.

For direct synthetic contract testing on Windows PowerShell 5.1 use `curl.exe` (not the `curl` alias). This passes the service token to a process argument; use a short-lived **test-only** token and never paste resolved values into evidence/logs. A safer approved test harness should load credentials directly from the environment:

```powershell
# Select an authorized synthetic fixture; do not point at a real patient's file.
$ocrFixturePath = 'D:\VedAmrit\backend\apps\medical_documents\tests\fixtures\synthetic_searchable.pdf'
curl.exe --fail-with-body --silent --show-error --max-time 190 `
  -H "Authorization: Bearer $env:VEDOCR_SERVICE_TOKEN" `
  -F "file=@$ocrFixturePath;type=application/pdf" `
  -F 'document_type=auto' 'http://127.0.0.1:8001/api/v1/ocr'
```

The fixture path is proposed and does not exist until test creation. Do not rely on generated historical PASS CSV/JSON files as fresh evidence. Do not forward port 8001 to Android.

### D. Django separate environment, private config and startup

Backend source specifies Python 3.12 (`.python-version`, requirements comment). Keep its environment separate from VedOCR Python 3.11. After dependency/phase approval:

```powershell
Set-Location -LiteralPath 'D:\VedAmrit\backend'
if (Test-Path -LiteralPath '.venv-ocr-integration') { throw 'Choose an unused backend integration environment directory.' }
py -3.12 -m venv .venv-ocr-integration
.\.venv-ocr-integration\Scripts\python.exe -m pip install -r requirements.txt
.\.venv-ocr-integration\Scripts\python.exe -m pip check
```

Configure dedicated sandbox PostgreSQL credentials using the existing POSTGRES_* settings; do not reuse a real-patient database or change its credentials. For isolated runners use existing `VEDAMRIT_SKIP_ENV_FILE=1` so settings do not load the owner's `.env`. Provision a non-default Django secret securely. These values and proposed feature settings must be supplied to **both API and worker terminals**:

```powershell
$env:VEDAMRIT_SKIP_ENV_FILE = '1'
$env:DJANGO_DATABASE_ENGINE = 'postgresql'
$env:POSTGRES_DB = 'vedamrit_ocr_sandbox'
$env:DJANGO_DEBUG = 'True'
$env:DJANGO_ALLOWED_HOSTS = 'localhost,127.0.0.1,[::1]'
# POSTGRES_USER/PASSWORD/HOST/PORT and DJANGO_SECRET_KEY must already be securely provisioned.
$env:MEDICAL_DOCUMENTS_ENABLED = 'true'
$env:VEDOCR_ENABLED = 'true'
$env:VEDOCR_BASE_URL = 'http://127.0.0.1:8001'
$env:VEDOCR_CONNECT_TIMEOUT_SECONDS = '5'
$env:VEDOCR_JOB_TIMEOUT_SECONDS = '180'
$env:MEDICAL_DOCUMENT_MAX_BYTES = '10485760'
$env:MEDICAL_DOCUMENT_MAX_PAGES = '20'
$env:MEDICAL_DOCUMENT_PRIVATE_ROOT = 'D:\VedAmrit\backend\private_medical_documents_sandbox'
if ([string]::IsNullOrWhiteSpace($env:VEDOCR_SERVICE_TOKEN)) { throw 'Match the securely provisioned private OCR test-service token.' }
.\.venv-ocr-integration\Scripts\python.exe -B manage.py check
.\.venv-ocr-integration\Scripts\python.exe -B manage.py runserver 127.0.0.1:8000 --noreload
```

Feature/OCR/storage setting names here are proposals to implement in phases 3–4; they do nothing in current Django. Do not start with these switches until private storage/schema/worker code exists and sandbox migrations were separately authorized/applied. No migrate command was run in planning. The sandbox database must be explicitly provisioned; `runserver` does not do that.

In a third terminal, with the same sandbox configuration (future command):

```powershell
Set-Location -LiteralPath 'D:\VedAmrit\backend'
.\.venv-ocr-integration\Scripts\python.exe -B manage.py process_medical_documents --poll-interval 2 --concurrency 1
```

`--once`, `--poll-interval` and `--concurrency` are proposed worker options, not existing commands. Supervise API, worker and OCR independently; production needs a supported Windows service wrapper or Linux/container supervisor, not a web request spawning a background job.

Django reachability without changing data can be checked against an existing authenticated route:

```powershell
# Expected HTTP 401 without JWT; proves HTTP routing only, not full readiness.
curl.exe --silent --show-error -o NUL -w '%{http_code}' 'http://127.0.0.1:8000/api/agentic/assessments/latest/'
# Proposed document list after Phase 3, using a synthetic test account token:
$patientHeaders = @{ Authorization = 'Bearer ' + $env:VEDAMRIT_TEST_ACCESS_TOKEN }
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/medical-documents/' -Headers $patientHeaders
```

Do not use `GET /api/profile/` as a read-only health check: current `PatientProfileView.get_object()` can create a profile. A new explicit non-PHI readiness route may be added later if needed. Authenticated document upload/detail/content and worker persistence tests establish actual Django-to-OCR readiness; a bare HTTP response does not.

For future Django unit/integration tests, create the proposed `medical_document_test_settings.py` with explicit disposable PostgreSQL test DB and temporary storage, no live `.env`, and safety guards against live credentials/storage. Run from backend:

```powershell
.\.venv-ocr-integration\Scripts\python.exe -B manage.py test apps.medical_documents `
  --settings=vedaahar_backend.medical_document_test_settings
```

Use real PostgreSQL `TransactionTestCase`/separate connections for row locks and races. SQLite-only passes cannot prove the queue/ownership transaction design. Do not point tests at the owner's data or use `--keepdb` without understanding which test database is retained.

### E. OnePlus USB and Android-to-Django connectivity

Android localhost is the phone itself; Windows localhost is the laptop. `10.0.2.2` is the Android emulator's host mapping and is not a universal physical OnePlus address. USB ADB reverse can map the phone's port 8000 to Windows port 8000. Android Debug Bridge device selection and communication are described in the official [ADB documentation](https://developer.android.com/tools/adb).

```powershell
adb devices -l
# Replace with the authorized physical OnePlus serial from the command above.
$onePlusSerial = '<selected-OnePlus-serial>'
adb -s $onePlusSerial reverse tcp:8000 tcp:8000
adb -s $onePlusSerial reverse --list
```

No `adb reverse tcp:8001` is needed or desired. Django and VedOCR communicate on Windows loopback; only Android-to-Django uses reverse. It disappears on disconnect/reboot; recheck mappings when a connection fails. Do not remove unrelated reverse mappings.

Existing Gradle supports explicit debug base URL without editing tracked code:

```powershell
Set-Location -LiteralPath 'D:\VedAmrit'
# Use a valid configured JAVA_HOME/Android SDK; do not hardcode another laptop's installation.
.\gradlew.bat assembleDebug '-PagenticApiBaseUrl=http://127.0.0.1:8000/'
```

Building is not device installation approval. Before installing tests, provide a proposed document-specific isolated test application ID (for example suffix `.documenttest`) in Phase 5/10; its flag/name must be implemented and verified first. Existing `.bookingtest`, `.voicetest`, `.stabilizationtest` belong to other test workflows. Do not install over `com.vedamrit` or reuse the owner's JWT/session without explicit authorization.

After the proposed `documentUiTest` Gradle flag exists, has release-exclusion/conflicting-test-mode guards, and isolated device installation is authorized, this is the command template for the device test names in phases 5–10. Select one test class per invocation and scope the runner to the chosen OnePlus:

```powershell
# Proposed flag and test class; neither is implemented by this planning task.
$env:ANDROID_SERIAL = $onePlusSerial
.\gradlew.bat connectedDebugAndroidTest '-PdocumentUiTest=true' `
  '-PagenticApiBaseUrl=http://127.0.0.1:8000/' `
  '-Pandroid.testInstrumentationRunnerArguments.class=com.example.vedaahar.document.MedicalDocumentEndToEndTest'
```

Replace the fully qualified class with MedicalDocumentUploadTest, MedicalDocumentResultsTest, DocumentHistoryTest, MedicalDocumentOriginalAccessTest or MedicalDocumentRecoveryTest for the corresponding phase. Run with synthetic test data only. This is a future instrumentation command, not a claim those tests or the isolation flag exist today.

Debug manifest already permits cleartext; release network configuration denies it and release Gradle validates an HTTPS base URL. Preserve those properties. Alternative USB debug mode can keep a stable API origin with `agenticApiConnectHost=127.0.0.1` (existing interceptor) if the current local workflow requires it; validate expected owner/API partition and do not change origins during an in-flight upload. For LAN mode use the laptop LAN address, bind Django deliberately and configure Windows firewall/ALLOWED_HOSTS; keep OCR private. USB loopback is the recommended first physical-device path.

## 21. Production Considerations

- **Deployment topology:** public Django HTTPS API, private originals/database, separately supervised worker and private OCR. Separate process/container CPU/RAM quotas so OCR cannot starve voice, agentic generation, PostgreSQL or authentication. Local localhost works only on the same machine/network namespace; in containers use configured internal service DNS, never the Android URL or container-local 127.0.0.1 for another container.
- **Worker operations:** bounded concurrency, queue depth/age, lease recovery, attempt duration, readiness, engine-version tagging and a dead-letter/operator intervention view. For PostgreSQL queue MVP, index scans/backoff, graceful draining and heartbeat/restart policy are mandatory. Reassess broker/task tooling if queue volume, scheduling or multi-host recovery exceeds this design.
- **Performance gate:** cold/warm mixed corpus; searchable vs logo-bearing vs scanned PDFs; pages/resolution; table/decimal fidelity; CPU/RAM/disk; storage/JSON sizes; service failure rate. Limit admission based on measured budgets. Set queue-age targets independently of per-job processing deadlines.
- **Resource security:** stream uploads and process pages incrementally; decoder/render sandbox, malware policy, no unexpected engine model downloads in production, outbound network restricted. Any commercial/document-rendering dependency licensing review remains an operational decision, not a legal conclusion in this plan.
- **Configuration:** feature flags, explicit service URL/credential, engine profile/path, limits and private storage root through environment/secret manager. Fail boot/readiness if required values absent. Pin compatible dependencies separately for Django and OCR and maintain patch/retest process.
- **Storage/privacy:** no public media URLs, encrypted disks/buckets and backups, limited service accounts, documented retention/erasure/restore and incident response; log access by opaque IDs without full report contents. Jurisdiction/legal obligations need organization-specific review before release; this audit does not determine them.
- **Rollout:** additive schema before enabled intake; deploy worker/service contracts and private storage before Android feature flag. Canary only synthetic then authorized test patients, monitor and expand gradually. Old clients must not be told local simulation equals server upload. Rollback disables intake/claims without losing stored originals.
- **Compatibility:** no AI contract change, no automatic profile updates, no modification of doctor-approval/PDF restrictions or Community Care. Shared client/provider changes need focused regressions. A clinical verification capability, secure recipient sharing, longitudinal analytics, AI summarization and extraction-PDF export to patients are separate later scopes.

## 22. Risks and Mitigations

| Risk | Evidence/impact | Mitigation/release gate |
|---|---|---|
| Scope underestimated as an API URL change | Android has local persistence and no Django document API | Build explicit persistence/ownership/worker layers first; keep current entry/screens. |
| Fabricated medical record shown as fact | ClinicalDocumentSheet has fixed demographics, results and verification claims | Replace real-record viewer; synthetic fixtures only in tests; audit every rendered value. |
| Cross-account leakage | Global document preference/files not owner-partitioned | PatientSession + generation guards, owner-filtered APIs/provider, legacy quarantine, race tests. |
| Missing/unstable engine dependencies | requirements omit imports; hardcoded Tesseract; optional Paddle/model APIs | Dedicated locked profile, readiness/engine tests, configurable path and offline model provisioning. |
| CPU/RAM exhaustion/long requests | Eager 3x page rendering, multiple OCR passes, cell calls, async route blocks | Page/pixel/byte/response caps, separate worker/runtime, whole-job termination, calibrated concurrency. |
| Loss of scanner pages | Multi-page count but first JPEG only | Export full PDF with per-page marker tests; until ready expose honest single-page capture. |
| Unsupported precision/meaning claims | Units derived heuristically; raw dates/name corrections and no field confidence | Preserve raw/original, mark unverified, typed review overlay, no clinical interpretation. |
| Private documents accidentally public | DEBUG media mapping and possible FileField.url exposure | Separate private storage, no public URL serializer, unauthorized URL probes under DEBUG and production. |
| Duplicate or stuck jobs | No current OCR queue/idempotency; mobile networks and process restarts | Durable queued rows, unique upload key, attempt leases/fencing/recovery; actual PostgreSQL race tests. |
| Deleted data restored by late OCR | Worker response can arrive after deletion/retry | Tombstone/revision/attempt-token conditions; purge race tests and retention reconciliation. |
| Token/session replay across accounts | Multipart refresh and background callbacks | Repeatable staged body, existing refresh-session tag plus feature generation checks; no cache fallback on auth failure. |
| PHI in logs/backups/model downloads | OCR filename/exception prints; Android default sample backup XML | Opaque names/logs, body redaction, explicit backup exclusions, controlled engine model provisioning. |
| Mistaking liveness for readiness | /health always healthy | Separate engine/runtime readiness plus real synthetic contract tests. |
| Existing user work damaged | Large pre-existing dirty working tree | No reset/cleanup; only this document written during planning; future changes separately reviewable. |
| Operational policy unresolved | Patient eligibility, retention, clinical review and host budgets not given | Freeze decisions in Phase 1 before real patient release; no invented legal/clinical policy. |

## 23. Open Questions

These do not prevent writing this plan. They become implementation/release decisions; defaults below allow a concrete proposal without pretending policy is approved.

| Decision | Proposed starting assumption | When to resolve |
|---|---|---|
| Patient eligibility and dual-role users | Authenticated patient login accounts own uploads; no automatic doctor/staff access. Define explicit eligibility rules without creating a duplicate identity system. | Phase 1, before permission implementation |
| Worker/hosting operations | Single PostgreSQL-backed worker locally; supervised service in production; benchmark before broker adoption. | Phase 1/2; production by 9 |
| Actual OCR latency and useful limits | 10 MiB/20 pages/25 MP, single job, 180 s starting budget; no measured SLA claimed. | Phase 2 calibration |
| Mandatory OCR engines/languages | Tesseract English required, Paddle optional selected profile; handwriting/Hindi not guaranteed. | Phase 1/2 |
| Legacy unowned local files | Quarantine from authenticated history; explicit reselect/re-import only, never infer owner from current login. | Phase 1/7 |
| Scanner requirement at initial rollout | Native single photo can ship earlier honestly; multi-page scanner must preserve every page before enabled. | Phase 1/5/7 |
| Patient review semantics | Corrections/acknowledgment separate from clinical verification; raw OCR immutable; no treatment effect. | Phase 1/6 |
| Original export and recipient sharing | Owner-only viewing/download; secure recipient sharing deferred until real grants/expiry/access policy exists. | Phase 1/7 |
| Retention and account deletion | Explicit policy required for originals/JSON/reviews/temp/backups; no legal duration assumed; purge workflow before account removal. | Phase 1, finalized by 9 |
| Storage provider/security scan | Private restricted local volume for sandbox; production provider/region/encryption/scan process chosen by operator. | Phase 1/3/9 |
| Device installation/test account resources | Dedicated test app ID and two synthetic accounts; do not overwrite owner installation or database. | Before device tests |
| Required accuracy thresholds | Agree on representative layouts and per-field golden labels; no defensible target from source alone. | Phase 2/6 |
| Future AI consumption | Disabled; requires separate reviewed-snapshot/privacy/approval contract. | Separate later project |

## 24. Final Acceptance Criteria

None is marked complete by this planning task.

- [ ] Existing Home upload route is retained; no standalone OCR app or duplicate upload workflow.
- [ ] PDF, JPEG/PNG and honest native photo/scanner paths preview actual contents; all exported scanner pages preserved.
- [ ] Real upload progress/acknowledgment and backend processing state replace delay-based simulation.
- [ ] Django authenticates JWT, assigns immutable owner from request.user and stores exact original in private storage.
- [ ] No unauthenticated, foreign-patient, arbitrary doctor/staff, public-media or broad FileProvider access to medical content.
- [ ] Android communicates only with Django; private VedOCR service authenticated and bounded, no service secret in APK.
- [ ] Original storage, database row/idempotency binding and queued processing survive connection/server/worker restart.
- [ ] OCR response schema/size/dates/quality validated; missing/partial/no-text/engine failure differentiated; no invented values, normal ranges or diagnosis.
- [ ] Original and source text/provenance remain available for comparison; patient corrections are versioned overlays, never clinical verification.
- [ ] No document, result, staged file, cache, poll response or file grant crosses accounts or survives logout as visible stale data.
- [ ] History, original retrieval, rename, retry and deletion operate on the correct server-owned record; purge/retention are honest and testable.
- [ ] Retry budget, deadlines, capacity, crash recovery, two-worker claim, stale completion and delete races proven on PostgreSQL.
- [ ] Fresh declared OCR environment starts reliably; primary engine readiness/optional fallback and cold/warm performance measured.
- [ ] Production HTTPS, private storage, secrets, resource/malware safeguards, PHI-safe logs, backup exclusions and deletion/restore controls validated.
- [ ] Dosha, voice, diet/lifestyle, doctor approval, PDF export, Community Care, profile and authentication regression checks pass with actual evidence.
- [ ] Physical OnePlus demonstrates the complete Android -> Django -> VedOCR -> Django -> Android journey and failure/account-switch scenarios using isolated data/build.
- [ ] No integration acceptance claim is based on historical generated PASS files or unexecuted test commands.
- [ ] Owner explicitly approves rollout after reviewing observed acceptance evidence and unresolved risks.

## 25. Recommended Next Action

Review this plan and approve **Phase 1 — Readiness decisions and controlled baseline** before any implementation. Start by agreeing on patient eligibility, legacy-data handling, private storage/retention, worker operations, and the minimum scanner scope. Then Phase 2 should prove a reproducible private VedOCR contract and measured resource/latency limits before adding Django or Android integration code.

This planning task created only `D:\VedAmrit\docs\VEDOCR_INTEGRATION_PLAN.md`. No Android, Django or VedOCR application source was modified; no dependencies were installed, migrations/database changes performed, credentials changed, services started, or application/device tests reported as passed. Integration remains unimplemented. Stop here and wait for explicit approval to begin Phase 1.

