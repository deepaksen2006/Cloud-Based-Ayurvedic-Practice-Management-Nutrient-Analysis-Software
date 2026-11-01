# VedAmrit + VedOCR — Phase 4 Django OCR Integration

**PHASE 4 COMPLETE — isolated implementation and validation.**

Date: **1 November 2026, Asia/Calcutta**. Evidence timestamps are UTC on 31 October. Production remains disabled. Phase 5 Android integration has not started. No dependency was installed, existing user database migrated, credential file overwritten, or VedOCR/Android/AI source modified.

## 1. Implementation summary

Read the integration plan and Phase 1–3 reports, inspected current source/configuration and both dirty worktrees, and captured new before-edit hashes for **647 VedAmrit and 47 VedOCR files**. Actual Phase 3 source matches its report: four UUID models, owner-scoped JWT APIs, private opaque-key storage, queued uploads and processing disabled. The existing 102-test Phase 3 selection also passed after the initial additive implementation.

Phase 4 adds a fixed-origin authenticated multipart client, durable PostgreSQL claims/attempts/leases, a separate worker command, validated extraction persistence, bounded retry/recovery and an owner-only retry API. Upload still returns after durable persistence; it does not call OCR or launch a web-process task/thread. Both `MEDICAL_DOCUMENTS_ENABLED` and `VEDOCR_ENABLED` default false. Permanent purge remains disabled as agreed in Phase 3.

The installed backend already provides `httpx 0.28.1`; it is now an explicit pinned requirement. No package installation or upgrade was necessary. Existing account eligibility and the earlier authorization for fresh disposable PostgreSQL/private synthetic test resources were retained. No new production storage/retention decision was assumed.

## 2. Architecture

```mermaid
flowchart LR
    C[JWT-authenticated API caller] --> A[Django document APIs]
    A --> P[Private exact original]
    A --> D[(PostgreSQL document and attempts)]
    W[Separately launched Django worker] -->|short claim transaction| D
    W -->|authorized storage handle| P
    W -->|internal bearer multipart; bounded HTTP| O[Private loopback VedOCR]
    O -->|existing OCRResponse| W
    W -->|validate and fenced commit| D
    A -->|owner-scoped result/original| C
```

Android remains unchanged and is not connected by this phase. Patient JWTs terminate at Django. The worker sends only an independent service credential, opaque attempt filename/request ID, original bytes, MIME and selected document type. It does not send patient account IDs, display filenames, profile data or patient JWTs to VedOCR. OCR output never chooses ownership or automatically changes a profile, assessment, diet, lifestyle plan or doctor approval.

The worker is a dedicated management-command process suitable for external supervision, not a registered Windows service or an embedded web worker. Initial local operation should use one worker and one Uvicorn process, matching the service's single-job capacity. PostgreSQL concurrency is nevertheless tested with independent connections.

## 3. Exact files changed and migration scope

Modified existing files, relative to the Phase 4 starting tree:

| File | Phase 4 change |
|---|---|
| `backend/.env.example` | Append disabled OCR and bounded worker/client settings; empty service token. |
| `backend/requirements.txt` | Add only the explicit `httpx==0.28.1` client requirement and comment; preserve earlier user pins/constraints. |
| `backend/vedaahar_backend/settings.py` | Append environment-driven OCR/lease/retry configuration. |
| `backend/vedaahar_backend/medical_document_test_settings.py` | Keep OCR off for legacy tests; allow an independently launched worker only inside the verified disposable test DB/storage namespace. |
| `backend/apps/medical_documents/models.py` | Add processing lease/single-active-attempt constraints and durable `DocumentRetryBinding`. |
| `backend/apps/medical_documents/services.py` | Cancel an active attempt in the existing deletion transaction. |
| `backend/apps/medical_documents/serializers.py` | Add retry input and additive processing timestamps/eligibility; retain Phase 3 keys. |
| `backend/apps/medical_documents/views.py` | Add the owner-only retry operation. |
| `backend/apps/medical_documents/urls.py` | Add its retry route. |
| `backend/apps/medical_documents/tests/run_isolated.py` | Add `--phase4` expanded test selection; retain fail-closed fresh-cluster behavior. |

Added files:

```text
backend/apps/medical_documents/ocr_client.py
backend/apps/medical_documents/ocr_contracts.py
backend/apps/medical_documents/processing.py
backend/apps/medical_documents/management/commands/process_medical_documents.py
backend/apps/medical_documents/migrations/0002_documentretrybinding_and_more.py
backend/apps/medical_documents/tests/test_ocr_client.py
backend/apps/medical_documents/tests/test_processing.py
backend/apps/medical_documents/tests/test_live_ocr.py
docs/VEDOCR_PHASE_4_DJANGO_OCR_INTEGRATION.md
```

**10 pre-existing files modified, 9 files added; no source files removed.** Earlier user changes were preserved. No existing migration, private storage implementation, validator/parser, permission policy, Android, VedOCR, LangGraph/agent, Community Care or existing report source was edited. Earlier plan/readiness reports remain unchanged.

Migration `0002_documentretrybinding_and_more` depends on `0001_initial` and swappable AUTH_USER_MODEL. It adds the owner/key retry binding with a positive expected revision, unique owner/key, document and owner FKs; a partial unique constraint permits only one `processing` attempt per document; a check requires token+lease for processing and clears both in other states. The original four model identities are retained. No patient seed/data migration exists.

The migration was generated and applied **only inside fresh disposable PostgreSQL test resources**. No command migrated an existing development/patient database. Future rollout must review existing active-state consistency before applying the new check; this task did not rewrite live rows to satisfy it.

## 4. Private OCR client

`ocr_client.OCRClient` uses the existing **POST `/api/v1/ocr`**, defaulting to **`http://127.0.0.1:8001/api/v1/ocr`**. Configuration is the service origin plus a fixed path. Only literal loopback HTTP hosts `127.0.0.1` and `::1` are accepted in this same-host profile. Userinfo, arbitrary paths, query strings, fragments, invalid ports and other origins fail closed. There is no client-supplied target or DNS resolution of an external hostname.

The request is multipart `file`, `document_type` (default upload value `auto`), `Authorization: Bearer <independent VEDOCR_SERVICE_TOKEN>` and `X-Request-ID: <attempt UUID>`. Its filename is an opaque attempt UUID with the original format suffix. Redirect following and environment proxy/netrc use are disabled. Compression is not accepted, so expansion cannot bypass the raw response cap. Successful responses must be HTTP 200 JSON; actual streamed bytes and Content-Length are both checked.

Default limits are 3 s connect, 200 s individual read/write, **230 s overall HTTP deadline**, 4 MiB successful JSON and 8 KiB inspected 503 diagnostics. An asyncio overall deadline bounds a drip response independently of read timeouts. Responses/clients and originals close on every ordinary success/error/cancellation path. The original is never erased by an OCR failure.

HTTP 401/403 are nonretryable service authentication failures; 400/413/415/422 are nonretryable document rejection; redirects and invalid/oversized contracts are nonretryable. Network failures, 408/504, 429 and temporary 5xx are transient. Actual Phase 2 503 messages distinguish engine absence, busy capacity, and missing service authentication configuration; HTML/malformed temporary 503 bodies remain transient without being logged/persisted. Arbitrary upstream diagnostic text is not saved.

Phase 2 generates its own response `X-Request-ID` instead of echoing incoming values. Django stores/sends its attempt request ID but does not invent an echo requirement or modify VedOCR. `vedocr-phase2-v1` is a **local adapter revision** saved on attempts, not an upstream version header. Token configuration must satisfy the same 32–256 ASCII/no-whitespace profile as Phase 2. Configuration repr, failure messages and worker output contain no secret.

## 5. Worker and durable queue

The implementation is `process_medical_documents`:

```text
python -B manage.py process_medical_documents --once
python -B manage.py process_medical_documents --poll-interval 2
```

These command forms are for a separately configured, approved sandbox/deployment only; this session launched independent workers exclusively with guarded isolated settings (section 10). Do not run them with an unreviewed default development database. Continuous mode is intended for an operator-selected supervisor. No background service was left installed/running by the task.

Each iteration validates opt-in configuration/private storage/PostgreSQL, recovers up to 100 expired leases, then claims one due queued document. Claims exclude deleted records and now-ineligible inactive/staff/superuser/doctor/hospital-staff owners. A short `SELECT FOR UPDATE SKIP LOCKED ... OF self` transaction creates a unique numbered processing attempt, stores its UUID as the document token, increments revision/count, sets timestamps and a lease, and commits.

The original is opened outside that transaction, checked against stored size/SHA-256, and rewound before HTTP. A revoked pre-request claim is not sent. **No database transaction remains open during the network call**; `process_one` refuses invocation inside an outer atomic block. Finishing uses another short locked transaction and accepts only a live matching document/token/revision/unexpired lease/active attempt. It writes extraction/status/version atomically with attempt completion. Unexpected command-level SQL/OS exceptions produce a safe fixed error, allowing a supervisor restart and lease recovery rather than emitting extracted JSON in driver diagnostics.

Upload discovers work durably through the committed database row; there is no broker publish, request-thread execution, in-memory task ID or document recreation. A database/process failure can leave a lease for later recovery, not lose the queued document.

## 6. Processing state machine and public API additions

| Condition | Document state/outcome |
|---|---|
| Upload or accepted retry | `queued` |
| Successful claim | `processing` with token, lease and attempt |
| Useful source text, no processing warnings/page degradation | `completed` |
| Useful source text with warnings or partial page failure | `completed_with_warnings` |
| Valid blank result, no engine/page error or unsubstantiated findings | `no_readable_text` |
| Transient failure with automatic budget | `queued`, safe failure info and future `next_attempt_at` |
| Nonretryable failure or exhausted automatic budget | `failed`; originals remain owner-accessible |
| Deletion | `deletion_requested`; cancel active attempt, revoke token/lease/key and discard late results |

Current VedOCR always adds unverified/review warnings, so its useful real smoke outputs are `completed_with_warnings`; `completed` is supported and tested but is not presented as the current service's usual clean output. `verified=false` and `review_required=true` are enforced regardless of upstream booleans. Neither state implies a diagnosis or clinical verification.

All existing upload/list/detail/content/PATCH/DELETE/idempotency routes retain their Phase 3 fields and ownership rules. `processing_enabled` now reflects the two opt-in flags. Detail adds:

```text
can_retry: boolean
processing:
  attempt_count
  started_at: ISO timestamp or null
  completed_at: ISO timestamp or null
  next_attempt_at: ISO timestamp or null
  lease_expires_at: ISO timestamp or null
```

The existing `status`, `extraction_version`, `extraction`, `warnings` and safe `failure {code,message,retryable}` are populated from processing. Token, internal keys, service origin and credentials are not exposed. Retry eligibility is document/flag/budget eligibility, not a live readiness check.

New operation: **POST `/api/medical-documents/{uuid}/retry/`**, patient JWT, `Idempotency-Key` UUID, JSON `{ "expected_revision": <positive integer> }`. Eligible terminal transient failures requeue the same document and return 202 detail. An identical owner/key/action replay returns current detail (202 active, 200 terminal) without another requeue. Conflicting key/action, stale revision, active/nonretryable document or exhausted budget yields 409; unconfigured/disabled processing yields sanitized 503; foreign/nonexistent/deleted documents yield the same owner-scoped 404. Anonymous requests yield 401. Unknown fields are rejected. No review/share/clinical-verification endpoint was added.

## 7. OCR response mapping

The adapter follows the effective Phase 2 schema and router allowlist, not schema-only fields dropped by VedOCR. It preserves:

- `filename`, resolved `document_type`; effective `fields` for extracted patient/hospital/doctor, report/document/order/sample/admission/discharge dates, supported time fields and report/lab IDs.
- `timeline` date/source/confidence as source-reported heuristic strings.
- `lab_results` including required test name and supported source strings for result/unit/range/flag/status/sample/date/method/notes/source text.
- `medications` including required source instruction string and optional strength/dosage/frequency/duration/route.
- `clinical_information`, `vitals`, `diagnostic_reports`, page number/engine/status/text, `raw_text` and processing warnings.

There is no new patient ID/pathologist field guarantee, inferred normal result, unit conversion, default date or profile-name substitution. Missing optional schema values normalize only to their empty container/text defaults. Lab inequalities/text stay strings; absent units stay null/absent. Invalid extracted calendar text remains source text with a comparison warning, never a DateField assignment.

Validation rejects malformed/duplicate-key/nonfinite JSON, wrong types, unknown fixed-schema fields, invalid page numbers/status/count/duplicates, oversized strings/rows, depth >12 or excessive nodes, NUL/unpaired-surrogate text incompatible with PostgreSQL JSONB, and populated medical findings without readable source text. Limits include 20 pages, 1,000 labs, 500 medications, 200 upstream warnings, 2 Mi-character raw/page text and 50,000 tree nodes, within the 4 MiB wire cap. The three arbitrary JSON dictionary sections remain bounded untrusted source data; they are never executable instructions.

A result is stored in `extracted_json`, warnings separately, with an incremented extraction version. A failed later attempt preserves the previous successful extraction/version for comparison; status/failure/timestamps describe the newer attempt. There is no patient review API yet. Historical extraction retention and review-version resolution must be settled before a later review UI is enabled.

## 8. Retry, crash recovery and deletion fencing

Defaults: **three automatic attempts total**, exponential delays **5 s, 10 s** after attempts 1 and 2 (configurable base, delay capped at 300 s). A remaining transient failure becomes terminal `failed` after attempt 3. The owner can explicitly request attempts 4 and 5; failures there do not restart an automatic cycle. **Five total lifetime attempts** per document is the default hard cap. Counts are never reset by API retry. Other bounded configurations are available (1–10 total, automatic <= total).

The default lease is **300 s**, and configuration requires at least overall client deadline +30 s. A crashed worker's lease expires; recovery marks that attempt failed with `worker_lease_expired`, increments revision, removes the token and requeues with bounded backoff or leaves a terminal failure. Restart before expiry does not steal an active lease. No heartbeat prolongs a stalled request indefinitely.

Two workers cannot claim the same active row/attempt. A partial unique index additionally enforces one processing attempt. A late result after expiry, recovery, completion, newer claim or deletion cannot commit. Metadata changes during processing invalidate the claimed revision; their stale result is discarded and the attempt follows bounded recovery/retry policy. Deletion atomically marks the original inaccessible and cancels the active attempt. Purge remains a separate disabled policy-controlled operation; workers do not purge files.

This is **at-least-once computation with fenced persistence**, not a claim of exactly-once external OCR. An old expired request might still finish in FastAPI, but it cannot restore a deleted document or overwrite a newer extraction. Phase 2 independently bounds and terminates its OCR child; a Django timeout alone cannot recall work already accepted upstream. Fixed lease/deadline margins and single-worker initial operation reduce overlap. Disk/DB loss or ambiguous commits still require operator recovery.

## 9. Configuration and safe local operation

| Environment setting | Default / meaning |
|---|---|
| `MEDICAL_DOCUMENTS_ENABLED` | `false`; existing intake/access opt-in |
| `MEDICAL_DOCUMENT_PRIVATE_ROOT` | Empty; existing explicit approved private root required |
| `VEDOCR_ENABLED` | `false`; worker/retry opt-in |
| `VEDOCR_SERVICE_URL` | `http://127.0.0.1:8001`; fixed `/api/v1/ocr` appended |
| `VEDOCR_SERVICE_TOKEN` | Empty; securely inject the same independent token into worker and VedOCR |
| `VEDOCR_CONNECT_TIMEOUT` | `3` seconds |
| `VEDOCR_READ_TIMEOUT` | `200` seconds; read/write phase budget |
| `VEDOCR_TOTAL_TIMEOUT` | `230` seconds; total HTTP deadline, maximum 600 |
| `VEDOCR_MAX_RESPONSE_BYTES` | `4194304`, may be lowered |
| `MEDICAL_DOCUMENT_LEASE_SECONDS` | `300`, must exceed total by >=30 s, maximum 900 |
| `MEDICAL_DOCUMENT_AUTO_ATTEMPTS` | `3` |
| `MEDICAL_DOCUMENT_MAX_ATTEMPTS` | `5`, maximum 10 |
| `MEDICAL_DOCUMENT_RETRY_BASE_SECONDS` | `5`, range 1–300 |

Use PostgreSQL with the tested row-lock/partial-unique behavior, private originals accessible to the separate worker, secure Django JWT settings, and a supervisor that restarts safe worker failures. A storage/feature switch does not deploy migrations, start a worker or provision a secret automatically. Secret rotation requires controlled service/worker restart. Never copy a token into Android, URLs, source or console transcripts.

The reproducible **safe executed command**, from `D:\VedAmrit\backend`, is:

```powershell
.\.venv\Scripts\python.exe -B -m apps.medical_documents.tests.run_isolated --phase4
```

It provisions a new loopback cluster and generated test-only credentials, skips the live `.env`, supplies guarded test settings, launches private OCR only on an ephemeral loopback port, runs synthetic independent workers, destroys its test database and stops its own servers. It needs existing local PostgreSQL/OCR/Tesseract binaries; it never installs dependencies or falls back to a live database/service.

For a later **separately approved sandbox**, after PostgreSQL/private storage/schema and secrets are explicitly provisioned, VedOCR can be launched from its own root using its existing venv with `-B -m uvicorn main:app --host 127.0.0.1 --port 8001 --no-access-log --no-proxy-headers`, with `TESSERACT_CMD` and the internal token injected. Launch Django's worker from the backend in a separate supervised process using the command forms in section 5. These port-8001/continuous-worker deployment commands were not executed against the owner's environment here. Do not point such commands at existing patient records as a test shortcut.

## 10. Test commands and actual results

No dependency was installed. Actually tested backend: Windows, existing Python **3.13.14**, Django **5.1.4**, DRF **3.15.2**, SimpleJWT **5.3.1**, psycopg2-binary **2.9.10**, `httpx 0.28.1`, Pillow **11.0.0**, pypdf **6.21.2**, local PostgreSQL **18**. Supported/declared Python 3.12 and requirement versions still differ from that installed environment; no fresh-install/support-policy certification is claimed.

The section 9 harness executed these commands using its backend `sys.executable` and **guarded fresh-cluster settings**:

```text
python -B manage.py check
python -B manage.py makemigrations medical_documents --noinput
python -B manage.py makemigrations medical_documents --check --dry-run
python -B manage.py test apps.medical_documents.tests.test_api apps.medical_documents.tests.test_ocr_client apps.medical_documents.tests.test_processing apps.medical_documents.tests.test_live_ocr apps.authentication.tests apps.agentic_reports.tests apps.agentic_reports.test_assessment_sync apps.agentic_reports.test_gender_compatibility apps.agentic_reports.test_draft_generation --noinput --verbosity=2
```

Final cluster: `build/medical-documents-pg-2f34d71972c58ad1`, bound to `127.0.0.1:53944`; database **`test_medical_documents_101565850eafa0e3`**. Both document migrations and the project migration graph were applied only to this fresh test DB. Django destroyed it; owned cluster stop exit code **0**; password/postmaster PID files no longer exist. Earlier phase-specific disposable clusters also stopped successfully. The existing PostgreSQL 5432 service and user databases were not used.

| Final module/check | Actual result |
|---|---|
| Phase 3 medical document APIs/storage/isolation/idempotency/deletion | **65 passed** |
| OCR client/contract | **34 passed** |
| Worker/queue/recovery/retry/concurrency | **33 passed** |
| Real private OCR and independent worker smoke | **5 passed** |
| Existing authentication | **10 passed** |
| Existing agentic reports, canonical assessment persistence and doctor approval gates | **37 passed** |
| Existing assessment synchronization | **11 passed** |
| Existing gender/profile/plan/PDF compatibility | **16 passed** |
| Existing draft generation | **15 passed, 2 skipped** |
| **Final suite: 228 cases** | **226 passed, 0 failed, 0 errors, 2 skipped; 50.033 s** |
| Django system check / migration drift | Exit 0; no system issues or pending new-app changes |
| Python AST parse / diff whitespace checks | Passed for new app source / modified tracked configuration |

The two pre-existing skips are `DraftGenerationTests.test_real_graph_rag_and_orm_smoke` (installed real graph/local semantic RAG opt-in) and `test_real_graph_vegan_allergy_and_intolerance_smoke` (real graph opt-in). They were not enabled under this OCR phase. **No new medical-document test was skipped.**

Coverage exercises authenticated multipart and correlation, wrong credentials, fixed origin/redirect/proxy boundaries, real streamed response caps, MIME/compression, malformed/duplicate/nonfinite/Unicode JSON, empty/partial/error/setup responses, source strings/dates, connect/read/overall timeout handling, safe failure classification, backoff and finite lifetime budgets, same-action replay, PostgreSQL concurrent claims/SKIP LOCKED/constraints, expiry recovery, stale revision/token/deletion fencing, original preservation and safe unexpected worker errors. Crash recovery is fault-injected after a real committed PostgreSQL claim/expired lease; it does not claim a live OS crash benchmark. HTTP timeout/error variants include controlled transports; section 11 identifies what used a real service.

Development history: the 102-case legacy selection passed first. The initial expanded 222-case run reported **11 error records, 2 skips** because a new test helper named `client` collided with Django's TestCase `client` attribute (including a cascading subtest error); it did not identify an OCR/runtime compatibility failure. Renaming that helper resolved it. Subsequent runs passed 220/222 and 224/226 cases with the same 2 skips. Final review added actual busy/HTML-503 handling, PostgreSQL-compatible text checks and a safe unexpected-worker error boundary. The final 228-case result above verifies all final code. No failing test remains.

Evidence is retained in ignored `build/medical-documents-pg-2f34d71972c58ad1/`: `01-check.log`, `02-makemigrations.log`, `03-makemigrations.log`, `04-test.log`, `result.json`, bootstrap/server logs and `live-ocr/`. The before/final source manifests and preservation summary are under `build/medical-documents-phase4-25e5912a95e5/`. Generated test clusters/logs are separate from the 19 authored source/report paths.

**Not run, not counted as passes/skips:** dependency installation/upgrade/fresh lock validation; supported Python 3.12 retest; real patient documents; public/LAN/multi-host service deployment; production migrations/continuous supervisor registration; Android build/device/install/UI tests; full Community Care/voice corpora; the optional real AI/RAG smokes; sustained latency/load/memory/CPU/quota/OS crash/malware/backup/restore certification. Existing deterministic agent tests do not imply a fresh live AI run.

## 11. Real synthetic end-to-end evidence

The live tests launched the **unchanged original VedOCR checkout**, using its existing Python **3.11.9** venv, configured installed Tesseract, optional Paddle disabled, a generated ephemeral bearer token, access logs disabled and an ephemeral **127.0.0.1** port. No long-lived credential, backend environment file, port 8000/8001 listener or public interface was altered. Service readiness was authenticated before testing.

Each scenario used Django's actual JWT API request stack and PostgreSQL rows. Successful upload returned queued before OCR. An **independent backend interpreter process** ran `manage.py process_medical_documents --once` with verified test DB/storage settings, called the real FastAPI TCP endpoint, and exited 0. Detail was reread from the database afterward. This is not a mocked OCR call; the initial Django upload itself used the test API client, not a phone or public HTTP server.

| Real scenario | Observed result |
|---|---|
| Generated embedded-text PDF | `pymupdf_embedded_text`; `completed_with_warnings`; actual fictional name text and `report_date=2026-06-12`; extraction version 1; independent worker exit 0; **3.226 s** worker-plus-verification elapsed. |
| Generated printed PNG | Actual **Tesseract**; same truthful unverified result/date; independent worker exit 0; **4.353 s** worker-plus-verification elapsed. |
| Blank synthetic PNG | `no_readable_text`; empty fields/raw text, actual nonempty warnings; no invented values. |
| Wrong generated service token | Real service 401 mapped to terminal `ocr_authentication_failed`; no automatic retry or original deletion. |
| Owned bound but non-listening loopback port | Real connection refusal mapped to `ocr_unavailable`; queued backoff and exact original preserved. |

The two successful outputs preserved exact downloaded original bytes and returned 404 to the other synthetic patient. Neither was marked verified or consumed by AI. Timings are individual local observations, not p50/p95 or an SLA. No real lab values were fabricated to improve an assertion.

`live-ocr/pymupdf_embedded_text.json` and `tesseract.json` record safe counts/status/engine/timing evidence, not medical contents. `service.log` was **empty**; checks found no generated token, fictional source name or sensitive display filename in it. Worker logs contained only safe claimed/saved booleans. `shutdown.json` confirms owned service shutdown; all independent workers exited and the service process tree was reaped. No test OCR/worker service is intentionally left running.

## 12. Remaining risks and rollout gates

No implementation or isolated-test blocker remains for this Phase 4 scope. Production activation remains gated by the prior owner decisions:

- Approve actual private storage, Windows service-account ACLs/encryption, quotas, backup/restore, account erasure and retention for originals/results/reviews/attempts/logs/tombstones. Purge is still disabled; tests removed only their fresh synthetic resources. Owner-linked upload/retry tombstones are not anonymous records.
- Align declared Python/backend requirements with a supported reproducible environment and rerun tests before deployment. Existing security/dependency findings are not resolved by adding a client pin; nothing was installed or silently upgraded here.
- Select/register a worker supervisor and validate service/worker secret provisioning and rotation, PostgreSQL permissions, disk capacity and recovery. No production service secret was provisioned. Same-host loopback does not claim cross-host TLS/mTLS support.
- Calibrate timeout/lease/backoff budgets, concurrency/backpressure and storage quotas with representative authorized documents. Multiple Django workers are claim-safe but can contend for the single OCR slot. API/storage/decoder/HTTP bounds do not supply OS hard memory limits, malware certification or a guarantee against every native-decoder issue.
- Keep processing failures and unverified/source-derived information distinct in later UI. A previous extraction can remain while a retry fails; a download already handed off cannot be recalled. Historical extraction/review-version retention needs policy before review APIs/UI.
- Source/display names, unknown dates, lab strings and arbitrary section dictionaries remain untrusted OCR. Production SQL/proxy/HTTP debug/crash-body capture must not log PHI. No automatic profile/diet/AI coupling or sharing grants were added.

Rollback: stop the separate worker through its supervisor and set `VEDOCR_ENABLED=false`; private original/detail access can remain available if the approved storage/API flag stays enabled. Stop intake as well with `MEDICAL_DOCUMENTS_ENABLED=false` when needed. Preserve private originals, rows and additive schema; recover leases on a controlled restart. Do not reverse migrations/drop tables, reset the worktree, expose public media or delete patient data as routine rollback. No live DB rollback is needed for this session.

## 13. Phase 5 prerequisites

The server-side contract is ready for **Phase 5 review and separately approved isolated development**, not automatic production/device rollout. Obtain explicit approval before changing Android. Phase 5 should use the existing Home/upload route and Django JWT APIs only, add real transfer/status/idempotency recovery and session/account fencing, and render actual source/result/warning states. FastAPI service secrets/origin must remain absent from Android.

Before device testing, approve the isolated app identity/device/account strategy, sandbox API/worker/storage configuration and supported runtime plan. Preserve native single-photo capture; multi-page export must include every page correctly before being enabled. Preserve existing scoring, AI generation, doctor approval, personalized PDF, Community Care and authentication/session restoration. Production activation still requires section 12; original sharing and automatic AI consumption remain separate scopes.

## 14. Completion checklist and preservation

- [x] Read prior documents; inspect actual Phase 3/Phase 2 source, flags, runtime and dirty worktrees.
- [x] Implement private fixed-endpoint multipart/bearer client without forwarding patient JWTs or PHI filenames.
- [x] Enforce redirects/origin/proxy/compression/response/deadline boundaries and safe failures.
- [x] Add separate PostgreSQL worker, short row claims, attempts, leases and fenced completion.
- [x] Persist actual supported source data, warnings/timestamps/versions; force unverified review state.
- [x] Distinguish useful/partial/blank/engine/service/contract/timeout/deleted outcomes.
- [x] Bound automatic/manual retries; persist owner-scoped action idempotency; recover expiry safely.
- [x] Prove real PostgreSQL concurrency, stale/deletion fencing and original preservation.
- [x] Pass final **226 tests**, with **0 failures/errors** and **2 pre-existing optional skips**.
- [x] Complete five real-service synthetic scenarios, including two independent-worker extraction successes.
- [x] Destroy disposable test DBs, stop owned PostgreSQL/OCR processes, remove generated password files, retain safe ignored evidence.
- [x] Preserve all 47 VedOCR files and all unrelated pre-existing VedAmrit source/user work; no Android/AI/live DB/dependency installation change.
- [x] Keep both feature defaults off and permanent purge/production activation gated.
- [x] Stop after Phase 4; await explicit approval before Phase 5.

Final source comparison is against the Phase 4 starting tree, not clean Git HEAD: of 647 protected pre-existing VedAmrit files, only the **10 exact files in section 3** differ; none are missing. The **9 added paths** are the exact new paths listed there. All **47 VedOCR hashes match**, with no additions/removals. This report does not rewrite earlier phase evidence or attribute the owner's existing dirty changes to this phase.
