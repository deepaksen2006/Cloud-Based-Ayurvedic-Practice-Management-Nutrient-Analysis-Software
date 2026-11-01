# VedAmrit + VedOCR — Phase 2 Runtime Stabilization and Security

**Result: PHASE 2 COMPLETE.**  
**Report date:** 1 November 2026, Asia/Calcutta; work began under the preceding client-date context.  
**Scope:** Local VedOCR runtime/security only, plus this VedAmrit report. Phase 3 has not started.  
**References:** [Integration plan](VEDOCR_INTEGRATION_PLAN.md), [Phase 1 readiness](VEDOCR_PHASE_1_READINESS.md).

## 1. Phase 2 summary

Both original VedOCR failures were reproduced, investigated and fixed. The original test functions remain present and now pass, alongside regression coverage for missing/invalid/distinct dates and explicit/stable sorting. The active metadata/date priority remains unchanged; no clinical inference, treatment logic or AI coupling was added.

The local FastAPI service now enforces independent internal bearer authentication before body parsing, loopback-only HTTP peers, 10 MiB upload limits, actual content validation, restricted multipart parsing, safe errors and bounded isolated processing. A job runs in a short-lived subprocess with a hard deadline, process-tree cancellation and a private per-job temporary directory. PDF/ZIP export computation runs in that child too. This is runtime isolation, **not** the future Django durable queue or patient-document storage.

The final existing-environment suite passed **39 tests, 0 failures, 0 errors, 0 skipped**. Real loopback HTTP tests exercised searchable PDFs, a two-page PDF, PNG/JPEG printed OCR, a scanned PDF, a blank image and the retained PDF/batch/ZIP endpoints. Only generated synthetic documents were used. No dependency was installed/upgraded, database opened/changed, migration created, Android application changed/installed, or AI workflow modified.

This completes the requested local stabilization scope, not production/clinical certification. Extraction stays heuristic and unverified. Production memory isolation, malware scanning, deployment secret operations and representative accuracy/load validation remain separate requirements.

## 2. Root causes of existing failures

### Sorting assertion

**Reproduced before modification:** `tests/test_sorting.py::test_dates_ascending_unknown_last` failed its assertion. It supplied document_date fields and called sort_results with no options, expecting oldest-first chronology. `services/sorting.py` instead defaulted to admission_date descending and only allowed admission/discharge sort fields. Every supplied row was consequently undated under that key and input order was preserved.

**Targeted fix:** The legacy helper defaults to document_date ascending and accepts the supported report/date fields. Explicit admission/discharge sorting remains available. Unknown/invalid dates remain last and equal-date order remains stable. A strict ISO-calendar helper is shared with ZIP date handling. Active API sorting still uses its existing timeline/date controls; no laboratory/OCR recognition logic changes to solve sorting.

**Regression coverage:** original function retained, explicit admission descending, invalid/missing/equal-date stability, invalid sort controls, retained batch/ZIP HTTP response tests.

### Missing-date error

**Reproduced before modification:** `tests/test_field_extractor.py::test_extract_labeled_dates` errored with `KeyError: 'document_date'` at its original assertion. The legacy extract_fields helper extracted admission/discharge dates but had no report/document date population. This was an absent helper field, not proof that missing dates should be replaced with today's date.

**Targeted fix:** Restore strict labeled report/document date extraction using the already-existing metadata date parser. The legacy helper's historical report-to-document alias satisfies the original direct-helper contract when no explicit document date exists. A new optional keyword `report_date_alias=False` is used by the active `ocr_service` fallback, so independent report/document metadata keeps its previous meaning; a report date alone does not silently create an active document_date. Explicit document dates take precedence over the legacy alias. Absent/unparseable dates remain absent and timeline can remain null.

**Regression coverage:** original assertions unchanged; missing/invalid dates do not become fabricated dates; distinct labeled dates remain distinct; active pipeline retains report_date/date_source without creating the legacy alias.

### Findings while validating the implementation

The expanded tests caught and resolved a new ASGI streaming-disconnect handling issue and a missing ZIP helper import before completion. Windows test-server cleanup was corrected to terminate its own process tree before removing its temporary log directory. These were development failures; they are not outstanding final-suite failures.

An early synthetic fixture using the name “Sample Patient” exposed a pre-existing name heuristic that can mistake a subsequent label for a name. The smoke fixture now uses the unambiguous fictional name “Avery Example” while still asserting its actual returned name/date. No extra name-recognition rewrite was made under this runtime/security scope. This remains evidence that arbitrary names/layouts require original-document comparison, not a claim that metadata extraction is universally accurate.

## 3. Exact files modified

VedOCR root **O/** is `C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr\`. Existing user work was not reset, cleaned or cloned elsewhere. The initial OCR worktree had no tracked modifications and one existing untracked file, project_structure.txt, which remains unchanged.

| Exact file relative to O/ | Change | Purpose |
|---|---|---|
| `.env.example` | Modified | Empty service-token placeholder, configurable engine path, safe size/page/pixel/time/profile defaults. No actual credential. |
| `README.md` | Modified | Private startup/authentication, actual contracts/limits, compatibility changes and test command. |
| `config.py` | Modified | Anchored dotenv lookup, validated bounded settings, environment credential/path and optional Paddle/docs controls. |
| `main.py` | Modified | Security middleware, sanitized request-validation errors, authenticated readiness, conditional docs and OpenAPI bearer declaration. |
| `requirements.txt` | Modified | Pin inspected direct runtime versions; declare missing pytesseract and ReportLab imports. Manifest editing only; no installation. |
| `routers/ocr.py` | Modified | Retain four upload routes as thin bounded multipart/process wrappers; calendar-valid date sorting, all-part byte accounting, form cleanup. |
| `services/document_loader.py` | Modified | Signature/actual decoder agreement, encrypted/corrupt/empty checks, page/pixel budgets and resource closing while preserving text-versus-image selection. |
| `services/field_extractor.py` | Modified | Restore legacy labeled date fields and optional alias switch. |
| `services/ocr_service.py` | Modified | Disable legacy alias in active fallback; remove unsafe diagnostic printing and sanitize page error details. |
| `services/printed_ocr.py` | Modified | Configured Tesseract executable, explicit optional Paddle profile, no patient/exception diagnostic prints. Recognition algorithms/PSM/table behavior retained. |
| `services/sorting.py` | Modified | Correct default chronology; retain explicit sorts; ISO-calendar validation helper. |
| `tests/test_field_extractor.py` | Modified | Preserve original function; add date regressions and unittest discovery adapter. |
| `tests/test_sorting.py` | Modified | Preserve original function; add sorting regressions and unittest discovery adapter. |
| `services/processing.py` | Added | Relocate existing extraction/response assembly from router into a synchronous child-callable function; same field filtering/merging/warnings/schema. Close loaded images. |
| `services/readiness.py` | Added | Bounded Tesseract version/eng checks and explicit optional-profile availability, without model initialization. |
| `services/runtime.py` | Added | Single active child, deadline/cancellation/process-tree cleanup, bounded IPC and per-job TMP/TEMP isolation. |
| `services/security.py` | Added | Pre-body bearer/peer authentication, envelope bounds, deadlines, fixed safe failures and response headers. |
| `services/validation.py` | Added | Bounded upload reads, safe display filenames, MIME/signature validation and close-all-handles behavior. |
| `services/worker.py` | Added | Run OCR/batch/PDF/ZIP in the isolated child; bounded results, sanitized output, no diagnostic logs. |
| `tests/test_runtime_security.py` | Added | Standard-library unit/ASGI/actual loopback API security, cleanup and real OCR smoke tests. |

One new VedAmrit file is authored by this phase:

```text
D:\VedAmrit\docs\VEDOCR_PHASE_2_RUNTIME_SECURITY.md
```

Total authored scope: 13 modified and 7 new VedOCR files, plus this report. `schemas.py`, medical/lab/metadata/name-correction algorithms, existing sample files, backup modules and project_structure.txt were not edited. No VedAmrit source, requirements, migration, local configuration or existing documentation was edited. Selected source/config preservation verification is recorded in section 10.

## 4. OCR runtime compatibility

All versions below were observed from installed metadata/commands, not assumed from requirements or GitHub.

| Component | Verified local value |
|---|---|
| OCR interpreter | Existing `O/.venv/Scripts/python.exe`, Python 3.11.9 |
| FastAPI / Starlette | 0.162.0 / 1.10.0 |
| Uvicorn | 0.54.0 |
| Pydantic / python-multipart | 2.14.2 / 0.0.32 |
| python-dotenv | 1.2.4 |
| PyMuPDF / Pillow | 2.0 / 13.0.0 |
| OpenCV / NumPy | 5.0.0.93 / 2.4.6 |
| pytesseract / ReportLab | 0.3.13 / 5.1.0 |
| Tesseract binary | 5.5.3.20260724, at operator-supplied local path `C:\Program Files\Tesseract-OCR\tesseract.exe` |
| Language data | eng and osd listed; English eng is the required/tested OCR language |
| PaddleOCR / PaddlePaddle | Not installed; disabled by default; no optional engine/model download attempted |
| pytest / httpx | Not installed in OCR venv; tests use unittest, stdlib HTTP and direct ASGI instead |

`pip check` succeeded before and after changes: **No broken requirements found.** Requirements now pin these inspected direct dependencies, including the formerly omitted mandatory imports. This is not a fully frozen transitive lock, vulnerability audit or fresh-install validation; no new environment was created and no package operation was authorized/executed.

FastAPI imports successfully and starts with the installed packages. The HTTP test server was created on an ephemeral **127.0.0.1** port, not a public interface or the owner's port 8000. Health/readiness and all four existing OCR routes were exercised. Generated OpenAPI lists `/`, `/health`, `/ready`, `/api/v1/ocr`, `/api/v1/ocr/pdf`, `/api/v1/ocr/batch`, `/api/v1/ocr/batch/pdf-zip`; OCR security is declared as ServiceBearer. `schemas.py` was not modified.

The new configurable default executable is `tesseract` on PATH. Because this laptop's binary was not globally discoverable in the earlier inventory, tests/startup examples set TESSERACT_CMD explicitly. The Windows machine path is documentation for this laptop, not a source-code production default. Old configurations relying on a hardcoded binary path need that environment setting.

No backend Python 3.12 environment repair was attempted here. Phase 1's backend runtime/package drift remains a separate prerequisite for Django work.

## 5. Security implementation

### Internal service credentials and local-only access

- `VEDOCR_SERVICE_TOKEN` is read from the environment (or an operator-managed ignored local .env through existing dotenv behavior). The checked-in example is empty. Configured tokens must be 32–256 ASCII characters without whitespace. A missing/invalid configuration fails closed with 503 on protected routes; there is no built-in usable secret or anonymous fallback.
- Clients send `Authorization: Bearer <independent-internal-token>`. This is not a patient JWT. Missing, malformed, duplicate or wrong Authorization values are rejected with 401 and `WWW-Authenticate: Bearer`.
- `hmac.compare_digest` compares fixed-length SHA-256 credential digests. Authentication happens in ASGI middleware **before** receiving the body or parsing multipart, preventing unauthorized requests from creating upload spool files.
- HTTP peer addresses must be loopback; forwarded headers are not read by this middleware. Startup instructions bind `127.0.0.1`, disable proxy-header interpretation and use one Uvicorn worker. No CORS/public origin, internet listener, tunnel, ADB reverse or Android-to-OCR connection was configured.
- `/health` remains unauthenticated loopback liveness, returning the existing healthy object. It does not certify authentication configuration, engine availability or accuracy. `/ready` is a genuinely implemented, authenticated endpoint returning ready/unavailable after bounded Tesseract version/eng checks. Optional Paddle presence is reported, not initialized/downloaded.
- `/`, OCR routes and any enabled documentation require service authentication. Swagger/OpenAPI HTTP routes are disabled by default; `VEDOCR_ENABLE_DOCS=true` is a private-development opt-in. Authentication is an intentional breaking change for old anonymous callers; no unsafe bypass preserves their access.
- Tests generate an ephemeral random token in process memory. It is not written to a configuration file or printed. Child processing receives an empty token rather than inheriting it; no secret is passed in a process command argument.

### File/body validation and bounds

| Boundary | Implemented default/control |
|---|---|
| Accepted content | PDF, PNG, JPG/JPEG only. Extension, supplied MIME, signature and actual decoded format must agree. Octet-stream is accepted when actual supported content is validated. |
| Source size | 10 MiB = 10,485,760 bytes maximum, per file and aggregate request source bytes. All parsed file parts count, including duplicate/ignored field names. Operators may lower MAX_UPLOAD_MB; values above 10 are rejected. |
| Request envelope | Actual received multipart/body bytes capped at source limit + 1 MiB overhead (11 MiB default), including missing/false Content-Length/chunked cases. Authentication runs first. |
| Multipart | At most four file parts, eight text fields, 8 KiB per text field. Each parsed upload is closed in the route's finally block; bounded reads also close all passed handles on errors/cancellation. |
| PDF limits | Default 20 pages, reject encrypted/password-required, empty or unreadable documents. Existing embedded-text versus image-render selection is retained. |
| Raster limits | 25 million pixels per decoded image/render, 50 million cumulative rendered PDF pixels; checks occur before 3x PDF raster allocation. Pixel limits can reject a PDF below its page cap. Multi-frame images are unsupported. |
| Image decoding | PIL verify and full load, decoder-format agreement, decompression-bomb warning treated as error; no image inference/treatment logic added. |
| Output | OCR result JSON limited to 4 MiB in the child. Derived export bytes separately bounded by source cap + JSON cap + 1 MiB. Child IPC encoding is also size-checked. |
| Display filename | Strip both Windows/POSIX paths, control characters and excessive length. No patient filename is used as a filesystem path. Response filename still identifies the source; it is not logged. |

Body buffering is bounded rather than an unbounded file.read(); the multipart parser may still spool accepted authorized uploads to the system temporary area. No long-term original or OCR result storage is introduced.

### Deadlines, concurrency and cleanup

`services/runtime.py` admits one active job per API process and rejects excess work with 503/Retry-After. There is no in-process waiting queue. Use **one Uvicorn worker** for the initial global single-job local limit; multiple Uvicorn processes would each have their own slot.

The entire computation, including PDF/image load, existing OCR/section extraction and PDF/ZIP exports, runs in a short-lived child (`python -B -m services.worker`) rather than blocking the ASGI event loop. Ordinary Python helper calls are not automatically moved out of the event loop; this isolation addresses that issue. See [FastAPI async behavior](https://fastapi.tiangolo.com/async/).

Default time budgets are 30 s for body reception, 180 s for the child computation and 220 s for the application handler after body receipt. They are configurable within validated ranges, not measured service-level guarantees. Timeout/cancellation kills the owned worker process tree (including child Tesseract on Windows), waits for exit and removes the per-job private temporary directory. This avoids the unsafe assumption that timing out an await cancels native OCR work. Python's process model supports the relevant platform distinctions; see [Python process documentation](https://docs.python.org/3.11/library/multiprocessing.html).

The worker uses job-specific TMP/TEMP/TMPDIR so pytesseract intermediates are removed even after a forced job termination. Uploads and decoded images are explicitly closed. Tests verify handles, cancellation, timeout and job-directory deletion. No user directory is recursively cleaned. One empty synthetic test-log directory from an earlier development failure was removed using exact file/directory paths after checking ownership/location; final checks found no remaining job processes or job directories.

A client disconnect does not necessarily cancel an already-running computation immediately; the hard child deadline still bounds it. A timeout is retryable operationally, not proof that no extraction ever happened; Django's future idempotency/attempt tracking remains necessary.

### Errors and logging

Validation failures return fixed safe messages, not decoder/native exception text, filesystem paths or echoed patient input. Request-validation responses do not include Pydantic input values. Existing extractor diagnostic prints were removed; child stdout is reserved for bounded result IPC, stderr discarded, and intermediate Python output suppressed. The HTTP tests inspect their captured service log for the random test token, synthetic name and filename; those values did not appear.

Responses include a server-generated `X-Request-ID`, `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`. Incoming request IDs are not echoed. Use `--no-access-log` as documented so URL/query text cannot become unintended sensitive logs. No production metrics/log retention system is implied by the absence of diagnostic printing.

## 6. Verified API contract for future Django use

The following describes **implemented local behavior**, not proposed Phase 4 Django endpoints. Django must continue to own patient JWT authentication, ownership, durable storage, queue and result persistence in later approved phases.

### Primary extraction request

| Item | Actual value |
|---|---|
| Suggested same-host address | `http://127.0.0.1:8001/api/v1/ocr`; 8001 is the documented local launch port, not a permanent server left running by this phase. |
| Method | POST |
| Authentication | `Authorization: Bearer <VEDOCR_SERVICE_TOKEN>`; independent service token, never forward patient JWT. |
| Encoding | multipart/form-data with a client-generated boundary. |
| Required parameter | `file`: one PDF/JPEG/PNG upload with appropriate filename and MIME. |
| Optional parameter | `document_type`, form string, default auto. |
| Successful response | 200 application/json, existing OCRResponse with None values omitted. No task/job ID or patient owner field is added. |

Accepted document_type values: auto, lab_report, medical_report, prescription, discharge_summary, admission_record, radiology_report, medical_bill, medical_certificate, unknown. Explicit type overrides the response classification as before; it does not turn OCR into specialized diagnosis.

Illustrative request syntax, with a placeholder rather than a real credential:

```http
POST /api/v1/ocr HTTP/1.1
Authorization: Bearer <internal-service-token>
Content-Type: multipart/form-data; boundary=<generated-by-client>

file=<original bytes>; filename=report.pdf; content-type=application/pdf
document_type=auto
```

### Existing response schema, unchanged

| Field | Actual content |
|---|---|
| filename, document_type | Required strings. Filename is sanitized for display/path safety, not logged. |
| fields | Optional string metadata. Effective router/pipeline allowlist: patient_name, hospital_name, doctor_name, document_date, report_date, order_date, sample_collection_date, admission_date, discharge_date, document_time, report_time, order_time, sample_collection_time, report_id, lab_id. Schema-only patient_id/pathologist_name are still filtered; do not promise them to Android. |
| timeline | Optional date/date_source/confidence strings. high/medium are heuristic source-priority labels, not OCR accuracy scores. |
| lab_results | Required test_name plus optional category/result/unit/reference_range/reported_flag/status/sample_type/collection_date/method/notes/source_text. Strings/missing values remain source-derived. |
| medications | medicine_name_and_instructions plus optional strength/dosage/frequency/duration/route. Extraction from source, not a new prescription. |
| clinical_information, vitals, diagnostic_reports | Dictionaries; existing section merge/normalization retained. |
| pages | page, engine, status, text; internal errors are represented safely through status/warnings. No new field confidence/bounding-box guarantee. |
| raw_text | Extracted source text, potentially sensitive; return to authorized Django only, never log it. |
| warnings | Array of extraction/review warning strings. |
| review_required, verified | Always true/false respectively for this pipeline. No clinical verification is inferred. |

Observed successful synthetic response **excerpt** (raw_text and page text omitted here for brevity; they remain in the actual contract):

```json
{
  "filename": "synthetic.pdf",
  "document_type": "unknown",
  "fields": {
    "patient_name": "Avery Example",
    "hospital_name": "Synthetic Test Laboratory",
    "report_date": "2026-06-12"
  },
  "timeline": {"date": "2026-06-12", "date_source": "report_date", "confidence": "high"},
  "lab_results": [],
  "clinical_information": {},
  "medications": [],
  "vitals": {},
  "diagnostic_reports": {},
  "pages": [{"page": 1, "engine": "pymupdf_embedded_text", "status": "text_extracted"}],
  "review_required": true,
  "verified": false,
  "warnings": [
    "Doctor or consultant name not detected.",
    "No structured lab results were detected from the extracted text.",
    "OCR fields are unverified. Check names and dates against the original document."
  ]
}
```

These names/values come from a generated fictional fixture, not a patient document. No lab values or medical findings were fabricated to fill missing sections.

### Warnings, blank text and errors

A blank image was actually processed through the private HTTP service and Tesseract: HTTP 200, raw_text empty, fields empty, nonempty warnings, review_required=true, verified=false. Partially failed pages preserve available text with warnings. Downstream Django must classify useful/partial/no-text results rather than treating every 200 as successful medical extraction. Missing dates/units/results are not today's date, normal, zero or profile defaults.

Error shape is existing-style JSON, e.g. `{"detail":"Invalid service credentials."}`. Relevant implemented statuses:

| Status | Trigger/meaning |
|---|---|
| 400 | Invalid controls/multipart; empty, corrupt, encrypted, unreadable or page/pixel-over-budget document. For ZIP, decoder failure after admission can be represented as a per-file failed result inside its existing archive format. |
| 401 | Missing/wrong/malformed/duplicate service credentials; includes WWW-Authenticate: Bearer. |
| 403 | Non-loopback HTTP peer. |
| 408 | Body reception exceeded the configured upload deadline. |
| 413 | Source/request/aggregate/output byte budget exceeded. |
| 415 | Unsupported extension, wrong supplied MIME, wrong magic/format; or non-multipart OCR request. |
| 422 | Missing/invalid required multipart parameters; sanitized input-free message. |
| 503 | Service token configuration missing, required engine unavailable, or active job capacity exhausted. Busy includes Retry-After. |
| 504 | Processing deadline exceeded; runtime terminates the owned process tree and cleans temporary files. |
| 500 | Sanitized processing/schema/export/internal failure; no raw exception or patient data. |

The oversized request/source, unsupported/mismatched/corrupt/empty/encrypted input, auth/config, engine absence, capacity and timeout paths are covered by the test suite. Not every status was forced through a real TCP connection: the report's testing table distinguishes real HTTP, direct ASGI and runtime-unit fault injection.

### Retained export/batch contracts and compatibility

- `POST /api/v1/ocr/pdf`: same single-file form input; returns an unverified derived extraction PDF and safe attachment filename. Does not replace original documents or approved VedAmrit diet reports.
- `POST /api/v1/ocr/batch`: repeated files fields, same document_type, sort_by=timeline_date default, order=asc/desc; response count/sort_by/order/date_format/results/review_required. Invalid document failure can fail the batch as before.
- `POST /api/v1/ocr/batch/pdf-zip`: repeated files and controls; retains original_files/, extracted_json/ and all_results.json. It is not a collection of newly generated extraction PDFs. ZIP keeps its fixed report/document/sample/admission/order/discharge chronology (sort_by is validated but not used), undated and failed results last. Duplicate archive filenames are made unique. All computation is inside the child deadline.
- Supported sort_by fields are timeline_date, report_date, document_date, sample_collection_date, order_date, admission_date, discharge_date. Invalid calendar dates are not considered dated chronology values.
- Tightened admission is intentional: anonymous calls now fail, configured upload sizes above 10 MiB are invalid, batch count/aggregate size are limited, mismatched/unsafe contents are rejected, docs are disabled by default, and Tesseract path is configurable. Successful existing OCR schemas and valid export formats are preserved.

### Timeout guidance for the future Django client

Use separate connect/read/total deadlines and a fixed private target. Allow the client budget to include upload time, the configured 180 s worker deadline and cleanup/response margin; a client deadline exactly equal to the worker deadline can race its safe 504. A timeout must not create unlimited parallel retries. The service has no durable patient job ID or queue; Django's future attempt/idempotency model owns restart/retry behavior. Do not implement Android polling directly against FastAPI.

## 7. Test commands and results

### Before fixes — exact known failures reproduced

Working directory O/. The existing functions were wrapped without editing their assertions, matching the Phase 1 technique because pytest is not installed:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONIOENCODING='utf-8'
$repro = @'
import runpy,unittest,sys
suite=unittest.TestSuite()
for path in ('tests/test_field_extractor.py','tests/test_sorting.py'):
 for name,function in runpy.run_path(path).items():
  if name.startswith('test_') and callable(function): suite.addTest(unittest.FunctionTestCase(function,description=path+'::'+name))
result=unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(not result.wasSuccessful())
'@
.\.venv\Scripts\python.exe -B -c $repro
```

Observed: **2 executed, 0 passed, 1 assertion failure, 1 error, 0 skipped**, exit 1. Root causes are in section 2. New load_tests adapters retain these same function assertions in unittest discovery after the fix.

### Final suite — exact command

Working directory `C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr`:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONIOENCODING='utf-8'
$env:TESSERACT_CMD='C:\Program Files\Tesseract-OCR\tesseract.exe'
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

**Final observed result:** `Ran 39 tests in 39.782s` — **OK**, exit 0. **39 passed; 0 assertion failures; 0 errors; 0 skipped.** Development runs with smaller suites/failures were corrected before this final execution; their results are not added to the final passing count.

| Coverage | Actual execution mechanism and outcome |
|---|---|
| Original sorting and date regressions | Existing function assertions through unittest load_tests; pass. |
| Missing/invalid/distinct dates; active alias preservation | Actual existing metadata/field/document code on synthetic text; pass. |
| Authentication/malformed/duplicate/patient credentials; missing config | Direct ASGI tests and real loopback 401/config/liveness/readiness checks; pass. Authentication rejects before downstream parsing. |
| Byte limits | Exact limit acceptance at upload-reader boundary; over-limit file rejection; declared/actual envelope and aggregate all-part checks via unit/ASGI; real HTTP oversized file rejection; pass. |
| Format/MIME/signature/corruption/encryption | Actual decoder/unit checks and private HTTP invalid-file requests; pass with fixed safe errors. |
| Parser count and safe validation | Direct ASGI over-part/invalid-field/missing-file handling, real HTTP missing-file/invalid-controls; pass without sensitive input echo. |
| File cleanup | Upload success/failure/read-cancellation handles close; spooled-file failure closes; child timeout removes its temporary directory and releases capacity; pass. |
| Engine readiness unavailable | Configured missing executable/check and ASGI 503 injection; pass. English binary/eng presence also verified live. |
| Timeout/cancellation/capacity | Real sleeping child terminated on shortened test deadline/cancellation; direct ASGI safe HTTP 504; capacity rejects instead of queuing; pass. This does not claim a full 180-second wait was executed. |
| Searchable PDF | Real private HTTP request, actual PyMuPDF embedded text and response model validation; pass. |
| Two-page PDF | Real private HTTP request; pages 1 and 2 retained; pass. |
| PNG/JPEG/scanned PDF | Real private HTTP requests, actual Tesseract, expected synthetic readable text and unverified flags; pass. |
| Blank image | Real private HTTP/Tesseract path, 200 empty text/fields with warnings; pass. |
| PDF/batch/ZIP endpoints | Real private HTTP requests; PDF signature, batch JSON, ZIP members/exact original container verified; pass. |
| Partial page failure | Fault injection around actual document assembly preserves readable page/warnings and excludes sensitive exception text; pass. |
| Secret/source log safety | Temporary service log inspected for the random token and synthetic name/filename; none present. No real service token/patient file used. |

The test service binds an ephemeral 127.0.0.1 port, generates a random token internally and is stopped with its own process tree. It never binds publicly or installs dependencies. Temporary fixtures/logs are cleaned; no real patient samples or databases are involved.

### Actual OCR smoke timings

Final run's output reported the following for the synthetic one-page image jobs. They include local HTTP/child startup/extraction overhead, not just engine CPU time:

| Input | Observed seconds | Output |
|---|---:|---|
| PNG printed image | 4.297 | One Tesseract page, synthetic readable text, unverified |
| JPEG printed image | 4.422 | One Tesseract page, synthetic readable text, unverified |
| Scanned PDF containing synthetic image | 4.812 | One Tesseract page, synthetic readable text, unverified |

These are individual smoke observations, not p50/p95, a representative accuracy study or a capacity SLA. The fixtures are generated in memory by test_runtime_security.py and are explicitly labeled synthetic/non-patient. Existing potentially sensitive local sample reports were not needed or processed.

### Additional checks executed

```powershell
.\.venv\Scripts\python.exe -B -m pip --disable-pip-version-check check
& 'C:\Program Files\Tesseract-OCR\tesseract.exe' --version
& 'C:\Program Files\Tesseract-OCR\tesseract.exe' --list-langs
git diff --check
git status --porcelain=v1 -uall
```

Observed pip compatibility check passes, eng available, FastAPI import/OpenAPI generation and Python source AST parsing pass, and diff whitespace check passes. Git emitted ordinary LF/CRLF checkout notices; no source reset/format sweep was performed.

### Skipped versus not run

**Runner-skipped tests:** 0. **Final failing/error tests:** 0. **Known original failures remaining:** none.

Not run (not counted as passes or runner skips): fresh dependency installation/upgrade, optional Paddle initialization/model download, representative real-patient/layout accuracy evaluation, p50/p95/OS memory/load testing, malware scanning, non-Windows process-group execution, production deployment/secret rotation, real cross-host TLS, Android/device tests, Django document APIs/DB/queue/migration tests and agentic AI integration. Production hard resource quotas and a full transitive lock are not implied by the passing local suite.

## 8. Remaining risks and unresolved decisions

1. **Medical fidelity:** Names/dates/decimal values/units and section heuristics remain imperfect. The initial ambiguous synthetic-name finding is not hidden by the runtime fixes; no medical guarantee is made. Return warnings and original data for later patient/clinician review. Do not automatically feed results to diet/lifestyle/AI agents or profile diagnoses.
2. **Resource isolation:** Pixel/page/byte/timeout limits and killable subprocesses exist, but there is no OS hard memory sandbox. Malicious compressed PDF/native-decoder allocations still need process/container/Windows Job Object memory/CPU controls and an approved malware-scanning policy before production use.
3. **Dependency reproducibility:** Direct versions are pinned against the installed environment; fresh install, full transitive hash lock and vulnerability/license review remain unperformed. Any future package installation requires owner permission. Paddle is optional and deliberately not installed/enabled here; offline model provisioning must be separately approved.
4. **Same-host profile:** Loopback peer enforcement suits the initial local Django/worker topology. A private multi-host/container deployment needs explicit networking/TLS/mTLS and peer policy; do not solve it by exposing the service publicly or bypassing bearer auth. Tokens are process configuration; rotation requires controlled restart. No actual long-lived service secret has been provisioned by this task.
5. **Operational scale:** Concurrency is per API process; more Uvicorn workers create more slots. There is no durable queue, job persistence, cross-process global scheduler or long-term PHI storage here. Keep one worker for the initial budget. Future Django attempts/idempotency/recovery must tolerate a dropped HTTP response.
6. **Timeout/cleanup limits:** Request disconnects need not immediately stop all work, but child deadline remains enforced. Abrupt OS/power failure can bypass application cleanup; an operator-approved stale-temp cleanup policy remains necessary. No generic sweep of the user's temporary files is authorized or performed.
7. **Compatibility:** Old anonymous clients, old 20 MiB config, unsupported MIME/content and hardcoded-path assumptions must migrate to the documented contract. Existing successful JSON/export fields remain available. Batch source bytes are now limited in aggregate and unknown file parts count.
8. **Django readiness:** Phase 1's patient eligibility, retention/account erasure, dedicated test database/private storage and supported Python/backend environment remain unresolved. Phase 2 did not approve or provision those resources.

## 9. Phase 3 prerequisites

The OCR service contract is sufficiently stabilized to review the next phase. **Phase 3 is not started and is not unconditionally ready for execution.** Before Django persistence/upload work, obtain explicit phase approval and resolve:

- Patient/doctor/staff/dual-role eligibility and owner-only access rules using existing accounts.
- A concrete original/OCR/review/temp/log/backup retention and account-erasure policy.
- Approved private storage path/ACL and quotas outside publicly served MEDIA_ROOT; choose local sandbox versus production storage explicitly.
- An explicitly disposable PostgreSQL test database/role/cluster and isolated settings. Existing patient databases remain untouched; schema/database tests need authorization before creation/migration.
- Backend Python 3.12/support-policy alignment and a reproducible backend dependency environment, preserving existing venvs/local configuration. Ask before installs.
- Secure real service-secret injection to both OCR and future Django worker, fixed service origin, time/byte limits and safe response validation. The ephemeral test token is not a deployment credential.
- A clear feature-disabled rollout/rollback boundary and regression plan for existing JWT/session restore, text/voice scoring, AI diet/lifestyle, doctor approval, PDF export, Community Care and directory.

Initial next-phase scope remains the roadmap's Django document persistence/upload/ownership boundary, not direct Android-to-FastAPI or automatic AI consumption. No database migration, Django document endpoint, Android upload change, agent workflow or queue was implemented here.

## 10. Completion checklist and preservation

- [x] Read both existing documents and inspect actual current local source/worktree.
- [x] Confirm the original OCR directory is writable and work there in place; no clone/substitute.
- [x] Reproduce both original failures before changes; fix with focused date/sorting behavior and retained original assertions.
- [x] Add regression, security, cleanup, API and real synthetic OCR tests.
- [x] Verify existing Python/package metadata, Tesseract executable/eng, optional Paddle absence, FastAPI import/startup and unchanged response schema.
- [x] Add environment-driven constant-time internal authentication before body parsing; reject invalid configuration/credentials safely.
- [x] Preserve loopback-only access, liveness distinction and authenticated readiness/docs behavior.
- [x] Enforce 10 MiB source/all-part aggregate budget, actual content validation, parser/page/pixel limits and safe errors.
- [x] Move existing extraction/exports into bounded subprocess execution; enforce timeout/cancellation cleanup.
- [x] Keep extraction unverified, warnings/source-preserving and independent from patient diagnosis/treatment/AI workflows.
- [x] Final executed suite: 39 passed, 0 failed, 0 errors, 0 skipped; distinguish not-run work and smoke timings.
- [x] Document actual private OCR contract, breaking security changes, exact modified paths and Phase 3 gates.
- [x] No package installation, persistent credential/local-config change, DB operation, Android change/install or AI modification.
- [x] Stop after Phase 2; wait for explicit next-phase approval.

Before editing, non-generated tracked/untracked file SHA-256 manifests were captured for 622 VedAmrit and 40 VedOCR files. Generated output/tmp/data/build/cache/venv trees and this new report were excluded. The new report is the only intended VedAmrit difference; existing Android/backend/agent source and Phase 1/plan documents are protected by that comparison. The initial VedAmrit dirty worktree and OCR's pre-existing untracked project_structure.txt are preserved; nothing is committed/staged/reset/cleaned by this phase.

Final post-report verification **passed**: all 622 protected VedAmrit file hashes match the baseline; the only added nonignored VedAmrit path is this report. VedOCR has exactly the 13 modified and 7 added files listed in section 3, with no removed files and no changes to its other baseline files, including project_structure.txt. Git status comparison preserves the original VedAmrit dirty worktree; OCR diff whitespace check exits 0. No test server/processing child remains, no vedocr-job temporary directory remains, and no listener was found on the proposed ports 8000/8001. This report is excluded from its own preservation comparison so recording the result does not change protected-source hashes.

**PHASE 2 COMPLETE. Phase 3 requires explicit approval and the prerequisites above.**
