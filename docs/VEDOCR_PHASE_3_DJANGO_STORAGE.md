# VedAmrit + VedOCR — Phase 3 Django Storage

**PHASE 3 COMPLETE — implementation and isolated validation only.**

Date: 1 November 2026, Asia/Calcutta. Test logs use UTC, 31 October 2026. Phase 4 has not started. Intake is disabled by default; permanent purge and production activation remain gated. No existing development/patient database was migrated, queried for patient records, or changed. No dependency was installed.

## 1. Implementation summary and inspected baseline

Read the integration plan and Phase 1/2 reports, then inspected the actual backend, both worktrees, installed packages, storage, migrations, JWT endpoints, profile ownership, and available PostgreSQL binaries. The plan's earlier proposed endpoints are not treated as already implemented.

The new `apps.medical_documents` app persists exact originals and a durable owner-bound record before returning HTTP 202. It supports private original retrieval, history, metadata edits, idempotent uploads and deletion requests. It contains no VedOCR client, processing worker, background dispatch, clinical verification, sharing endpoint, AI ingestion, or Android change. Uploads remain `queued`, `review_required=true`, `verified=false`, `processing_enabled=false`.

Existing identity is Django's `AUTH_USER_MODEL`, authenticated by the existing SimpleJWT scheme. Optional `agentic_reports.PatientProfile` is owned by its existing user; a profile is not a new identity or an upload prerequisite. Doctor accounts are recognized through `DoctorProfile.user` / `doctor_profile`. Active hospital staff/admin memberships also make an account ineligible. No separate patient/auth model was added.

Owner answers recorded for this phase:

- A fresh disposable PostgreSQL cluster on loopback and a random non-5432 port, test-only credentials, and temporary private test storage are authorized.
- Only patient accounts are eligible. Staff, superusers, doctor-profile accounts and active hospital staff/admin memberships are excluded, including dual-role accounts.
- Permanent purge and production activation remain disabled pending approved retention and production storage. Purge tests may remove only freshly created synthetic files.

Git baseline: VedAmrit HEAD `e3a55d5`, with **32 modified tracked paths and 581 untracked paths already present**. VedOCR HEAD `33c696c`, with the earlier Phase 2 work present. Nothing was staged, committed, reset or cleaned. SHA-256 comparison covers 623 pre-existing non-generated VedAmrit files and 47 VedOCR files. Only the three existing VedAmrit configuration files listed in section 8 changed; all other protected hashes match and none were removed. Existing Android, assessments, AI/diet generation, doctor approval, PDF export, Community Care and voice source were preserved.

## 2. Django models

All four new models use UUID primary keys; user relationships use `settings.AUTH_USER_MODEL`.

| Model | Stored responsibility and controls |
|---|---|
| `MedicalDocument` | Immutable owner through model/service operations; opaque private original key; sanitized display filename; MIME, exact size, SHA-256 and validated page count; title/type and optional patient-reported date/provider/notes; revision/timestamps; future queue/lease/attempt/extraction/failure fields; unverified flags; deletion and purge timestamps. Owner deletion is PROTECT. |
| `DocumentProcessingAttempt` | Document, unique positive attempt number, lifecycle timestamps/lease, sanitized error code, request ID, engine profile and contract version. No attempts are created by upload. |
| `DocumentReview` | Owner actor, base extraction version and document revision, acknowledgment, correction JSON and timestamp. Model saves are append-only and enforce actor ownership. No review endpoint is enabled in this phase. |
| `UploadIdempotencyBinding` | Unique `(owner, UUID key)`, one document, content/metadata fingerprint and revocation timestamp. The binding and document tombstone survive purge so old retries remain revoked. |

Database checks enforce legal document states, 1–10,485,760 bytes, 1–20 pages, positive revision, allowed MIME, `verified=false`, consistent deletion/original/purge lifecycle, unique nonempty original keys, valid attempt state/number and positive review versions. Indexes cover owner/history, due queue entries and lease expiry. Queue/attempt fields prepare persistence only; no claim, retry, scheduler or OCR execution exists.

Owner immutability, review append-only behavior and cross-table binding/review ownership also have model/service checks. These are not PostgreSQL triggers: arbitrary privileged SQL or bulk ORM updates are outside the patient API trust boundary and must not bypass the services. UUIDs do not substitute for authorization.

## 3. Implemented API contract

Every valid patient endpoint requires `Authorization: Bearer <existing access JWT>`, an active eligible patient account, `MEDICAL_DOCUMENTS_ENABLED=true` and a valid explicit private root. Session authentication and staff bypass are not provided. No URL contains credentials.

| Method and path | Request | Actual response |
|---|---|---|
| `POST /api/medical-documents/` | `multipart/form-data`; exactly one `file`; required `Idempotency-Key` UUID header; optional `title`, `document_type`, `patient_reported_date`, `provider`, `notes` | Durable document DTO; 202 for new/queued/processing, 200 for a terminal identical replay; `Location` points to detail. Different content or normalized metadata with an existing key: 409. Deleted key: 410. |
| `GET /api/medical-documents/` | Optional `offset` >= 0, `limit` 1–100 (default 20) | 200 `{results: [summary DTO], next_offset: integer or null}`; current owner's nondeleted rows, newest upload then descending UUID. |
| `GET /api/medical-documents/{uuid}/` | None | 200 detail DTO; absent, deleted or foreign document: 404. |
| `GET /api/medical-documents/{uuid}/content/` | Optional `download=1` | Authenticated streaming of the exact original with its MIME and safe filename. Inline by default, attachment for `download=1`. Missing original: sanitized 503. |
| `PATCH /api/medical-documents/{uuid}/` | JSON; required positive `expected_revision`, plus at least one allowed metadata field | 200 updated detail and incremented revision; stale revision: 409. |
| `DELETE /api/medical-documents/{uuid}/` | No body | 202 `{id, status: "deletion_requested", purge_pending: boolean}`. Repeated own deletion requests are safe; reads are immediately revoked. This is not a claim of immediate physical erasure. |
| `GET /api/medical-documents/uploads/{key}/` | UUID key | 200 detail DTO for the caller's upload; unknown or foreign key: 404; caller's revoked key: 410. |

Upload defaults: `document_type=auto`, `provider=""`, `notes=""`, title from sanitized filename stem, patient-reported date null. Accepted types: `auto`, `lab_report`, `medical_report`, `prescription`, `discharge_summary`, `admission_record`, `radiology_report`, `medical_bill`, `medical_certificate`, `unknown`. Type is user metadata, not a clinical conclusion. Title/provider limits are 180 characters; notes 2,000; dates are actual calendar dates. PATCH permits only title/type/patient-reported date/provider/notes. Unknown fields, including supplied owner/patient/user/status/original/extraction/verification fields, are rejected with 400. Multipart repeated fields and multiple files are rejected.

Summary DTO keys: `id`, `title`, `document_type`, `status`, `revision`, `uploaded_at`, `updated_at`, `review_required`, `verified`, `processing_enabled`, `file` (`name`, `mime_type`, `size_bytes`, `page_count`), `detail_url`, `content_url`. Detail adds `patient_reported_date`, `provider`, `notes`, `extraction_version`, `extraction`, `warnings`, `failure`. Fresh uploads have extraction version 0, extraction/failure null and warnings `[]`. Owner IDs, fingerprints, storage keys, absolute paths and `FileField.url` are never serialized. Returned content URLs are API routes requiring JWT, not public links.

Handled errors use `{ "error": { "code": "...", "message": "..." }, "request_id": "opaque UUID" }`. Main statuses are 400 malformed/empty/corrupt/invalid metadata, 401 missing/invalid/expired JWT, 403 ineligible account, 404 unknown/foreign document or key, 409 idempotency/revision conflict, 410 revoked upload, 413 byte/body limit, 415 unsupported or mismatched format, and 503 disabled/unconfigured/unavailable storage or decoder. Unexpected errors return a generic 500 without exception text or document data. Framework validation details are deliberately sanitized.

All responses set `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`, `Content-Security-Policy: default-src 'none'; sandbox`, and `X-Request-ID`. A download already handed to a client cannot be recalled by a later deletion request.

## 4. Private storage and upload validation

`MEDICAL_DOCUMENTS_ENABLED=false` is the default. `MEDICAL_DOCUMENT_PRIVATE_ROOT` defaults to empty and must be an explicit absolute path. No production location or credentials were selected or overwritten.

The resolved root must not overlap MEDIA_ROOT, STATIC_ROOT, default agentic report directories or `AGENT_ENGINE_REPORT_DIR`. No public media fallback or URL is available. A namespace marker prevents silently adopting a nonempty pre-existing directory. Keys have the exact form `objects/<two hex>/<random UUID hex>.<pdf|jpg|png>`; filenames and patient identifiers never form storage paths. Traversal, symlink paths and collisions are rejected; writes use exclusive creation and fsync. Unix mode requests are 0700 directories/0600 files; **Windows ACLs require separate deployment verification** and are not established by these mode bits.

The endpoint installs its own upload handler after authentication, with private temporary spooling, one-file limit, 10 MiB streamed file bound and 11 MiB total multipart bound. Metadata JSON reads are bounded at 8 KiB. It does not rely solely on Content-Length. Spool handles close on success and failure; failed database/binding/file writes remove the newly written original. No generic sweep of user files is performed.

Validation checks suffix, declared MIME (or octet-stream), byte signature and actual decoding. Pillow verifies and loads JPEG/PNG with a 25 MP limit, no animation and decompression-bomb rejection. pypdf strictly parses unencrypted PDFs, requires 1–20 pages, bounds page dimensions and rejects detected document/page actions and embedded-file roots. The decoder runs in a separate owned subprocess with a 15-second deadline, no application credentials inherited, suppressed decoder output and Windows process-tree termination/reaping on timeout. It performs **no OCR** and writes no decoded document to disk. File bytes are preserved exactly; accepted uploads are not re-encoded.

`purge_medical_documents` defaults to dry-run, count-only reconciliation. `--execute` is rejected unless both an approved purge switch and nonnegative retention duration are set in deployment settings. The base settings hard-disable purge and leave retention unset. Only synthetic test overrides enabled it here. It removes eligible originals/reviews/attempts and sensitive metadata, preserving a revoked binding/minimal tombstone. Eligible managed orphans are removed only after the configured grace (default one day); arbitrary files and symlinks are left alone. Missing originals and failed deletions are counted; failed deletion can be retried. A PostgreSQL advisory transaction lock serializes original writes against reconciliation so uncommitted uploads are not swept. Upload lock acquisition is bounded at five seconds. This is a conservative initial global write lock, not a throughput benchmark.

Database/blob writes are not one atomic resource. Ordinary rollback cleanup and orphan/missing-file reconciliation are tested; power loss, storage loss or ambiguous database commit still require operational recovery. Storage encryption, backups, restore and erasure policies, quotas, proxy body/read limits, malware scanning and OS hard CPU/memory isolation remain production prerequisites. Parser validation and CSP do not certify an original as malware-free or guarantee detection of every malformed nested PDF stream. No new code logs filenames, contents, JWTs or extracted information; deployment database/proxy/error monitoring must also disable sensitive body/SQL capture.

## 5. Patient isolation guarantees

Ownership always comes from `request.user`. Each list/detail/content/metadata/delete/key-resolution query is owner-scoped. The client cannot set ownership. Doctor/staff/superuser accounts have no override. Authentication runs before multipart parsing. Content authorization is rechecked after opening the private handle, before handing it off.

Tests exercise two real JWT-authenticated synthetic users: own upload/list/detail/exact-byte retrieval, account switching, foreign detail/content/PATCH/DELETE denial, owner/key separation and anonymous rejection on all seven operations. Foreign and nonexistent valid UUIDs have the same 404 status and error payload; request IDs differ independently of existence. Forged ownership cannot create a document. Disabled configuration rejects intake before parsing. Public `/media/` guessing fails under both normal and actual DEBUG media URL mappings.

Identical owner/key retries return one existing record/blob; conflicting content or metadata yields 409. Separate PostgreSQL connections racing identical and conflicting requests confirm the unique binding and advisory-lock behavior. Deletion atomically revokes the key and clears lease/token eligibility; deleted records are not recreated by old retries, including after synthetic purge. No legacy local document is imported or assigned an inferred owner.

## 6. Migration and isolated database evidence

Created only `backend/apps/medical_documents/migrations/0001_initial.py`. It depends on swappable AUTH_USER_MODEL, creates the four tables, three explicit document indexes and listed constraints. No existing migration was edited. Django's normal FK/unique indexes also apply. No data migration or synthetic seed is shipped.

The fail-closed test settings require `VEDAMRIT_SKIP_ENV_FILE=1`, a fresh ignored build namespace marker, loopback host, non-5432 port, fresh role/test DB prefix, and a matching PostgreSQL `postmaster.pid` directory/port before importing base settings. The harness never falls back to a running database, generates fresh secrets without printing them, verifies the test DB does not exist, binds PostgreSQL to `127.0.0.1`, removes its password file, and stops only its own cluster in `finally`.

Final cluster: `D:\VedAmrit\build\medical-documents-pg-a0542601fa3d636b`, port **51576**, test database **`test_medical_documents_ca8e896092a86e17`**. Django applied the existing project migration graph and the new initial migration **only to that fresh test DB**, then destroyed it. Cluster stop exit code was **0**. The existing PostgreSQL service on 5432 and its databases were untouched. Earlier fresh clusters were also stopped; the initial discovery-error run created no test database. Ignored cluster/log artifacts are retained rather than deleting pre-existing work.

Runtime actually tested: Windows, `backend/.venv`, Python **3.13.14**, Django **5.1.4**, DRF **3.15.2**, SimpleJWT **5.3.1**, psycopg2-binary **2.9.10**, Pillow **11.0.0**, pypdf **6.21.2**, PostgreSQL **18** local binaries. Declared backend support remains Python 3.12 and requirements specify different Django/DRF/Pillow versions. Nothing was installed/upgraded to conceal that drift. A supported, reproducible environment and retest remain required before deployment.

## 7. Commands and actual results

Executed from `D:\VedAmrit\backend`:

```powershell
.\.venv\Scripts\python.exe -B -m apps.medical_documents.tests.run_isolated
```

Within the verified fresh-cluster environment, that command executed exactly:

```text
python -B manage.py check
python -B manage.py makemigrations medical_documents --noinput
python -B manage.py makemigrations medical_documents --check --dry-run
python -B manage.py test apps.medical_documents.tests.test_api apps.authentication.tests apps.agentic_reports.test_assessment_sync apps.agentic_reports.test_gender_compatibility --noinput --verbosity=2
```

Here `python` is the harness's `sys.executable`, the existing backend venv. These nested commands must not be copied into a live environment; use the isolated harness. Ordinary discovery with `apps.*` package labels fails in this existing Windows/Python namespace-package layout, so the harness uses explicit test-module labels without changing existing app packages.

| Final validation | Actual result |
|---|---|
| Django system check | Exit 0; no issues |
| Initial migration generation | Created on first run; final run: no changes detected |
| New-app migration drift check | Exit 0; no changes detected |
| Medical-document tests | **65 passed** |
| Existing authentication tests | **10 passed** |
| Existing assessment synchronization tests | **11 passed** |
| Existing gender/profile/plan/PDF compatibility tests | **16 passed** |
| **Final suite total** | **102 passed; 0 failures; 0 errors; 0 skipped**, 11.367 seconds |
| `git diff --check -- backend/.env.example backend/vedaahar_backend/settings.py backend/vedaahar_backend/urls.py` | Exit 0; existing Windows line-ending notices are not test failures |
| Source preservation | 623 existing VedAmrit files compared: only intended three modified; all 47 VedOCR files unchanged; none missing |

Coverage includes real PNG/JPEG/PDF decoding; empty/corrupt/encrypted/mislabeled/unsupported/oversized sources; multi-file rejection; disk spool and partial-write cleanup; database rollback cleanup; unavailable/timed-out decoder cleanup; safe filenames; private/no-public URL behavior; JWT missing/invalid/expired/inactive/staff/doctor cases; metadata allowlist/calendar/revision bounds; concurrency; database check/unique constraints; immediate deletion revocation; purge gating/retention/retry; tombstone replay; orphan and missing-file reconciliation. No network OCR or AI call is part of the new app.

Development failures are recorded rather than counted as passes: first harness attempt aborted test discovery before any tests ran; explicit module labels fixed this. The next run executed 97 tests: 83 passed, 2 failed and 12 errored. Unknown-field serializer errors incorrectly used a list-shaped exception at the serializer boundary (500 instead of 400); changed to a field-error dictionary. A streaming test closed its response twice, closing the TestCase connection and causing 12 subsequent fixture errors; removed the duplicate close. Subsequent suites passed 99 and then 102 tests. Final post-purge-scrubbing run is the 102-test result above; no failure remains. A separate package-version probe initially failed from PowerShell quoting and was rerun successfully; it is not a test pass.

Final evidence: `build/medical-documents-pg-a0542601fa3d636b/{01-check.log,02-makemigrations.log,03-makemigrations.log,04-test.log,result.json,bootstrap.log,server.log}`. Preservation evidence is `build/medical-documents-preservation.json`; generated snapshots and cluster evidence are ignored build artifacts, not source deliverables or production configuration.

**Not run, not counted as skips/passes:** Android builds/device install/uninstall/instrumentation; live Django upload/deployment; production or existing development DB migrations; full backend/Community Care/voice/AI corpus; new OCR integration/smoke calls (Phase 4 is excluded); supported Python 3.12 clean-environment tests; dependency installs/security audit; sustained load/quota/malware/OS sandbox tests; production ACL/encryption/backup/restore/retention enforcement. Existing compatibility tests use their existing controlled fixtures/mocks; passing them does not claim a new live AI run.

## 8. Exact source and documentation files changed

Modified existing files, preserving their prior edits:

1. `backend/.env.example` — append disabled feature/private-root placeholders; no credentials.
2. `backend/vedaahar_backend/settings.py` — register app; append disabled/private/purge-gated settings.
3. `backend/vedaahar_backend/urls.py` — add only the document route include.

Added files:

```text
backend/apps/medical_documents/__init__.py
backend/apps/medical_documents/apps.py
backend/apps/medical_documents/content_validation.py
backend/apps/medical_documents/errors.py
backend/apps/medical_documents/models.py
backend/apps/medical_documents/parsers.py
backend/apps/medical_documents/permissions.py
backend/apps/medical_documents/serializers.py
backend/apps/medical_documents/services.py
backend/apps/medical_documents/storage.py
backend/apps/medical_documents/urls.py
backend/apps/medical_documents/validators.py
backend/apps/medical_documents/views.py
backend/apps/medical_documents/management/__init__.py
backend/apps/medical_documents/management/commands/__init__.py
backend/apps/medical_documents/management/commands/purge_medical_documents.py
backend/apps/medical_documents/migrations/__init__.py
backend/apps/medical_documents/migrations/0001_initial.py
backend/apps/medical_documents/tests/__init__.py
backend/apps/medical_documents/tests/debug_urls.py
backend/apps/medical_documents/tests/run_isolated.py
backend/apps/medical_documents/tests/test_api.py
backend/vedaahar_backend/medical_document_test_settings.py
docs/VEDOCR_PHASE_3_DJANGO_STORAGE.md
```

Total: **3 existing files modified, 24 files added, no source files removed**. Separate newly generated ignored build artifacts are described in sections 6–7. No Android, VedOCR, agent engine, existing app model/migration, local `.env`, dependency manifest, Gradle or gitignore changes were made by this phase.

## 9. Remaining blockers and owner decisions

There is no remaining blocker to the scoped Phase 3 implementation and isolated tests. This is not approval for real-patient activation.

- Owner must approve production private root/backend, service-account ACLs, encryption and backup/restore configuration. Private paths must never be mapped to web/static aliases or committed to source control; add an ignore rule only after an actual in-repository location is approved, or choose storage outside the checkout.
- Owner must set retention/erasure policy for originals, rejected/temp files, OCR/reviews, attempts, logs, backups, account deletion and idempotency tombstones. No legal duration was invented. Purge remains disabled. Minimal tombstones retain owner linkage, UUID/key, lifecycle and technical MIME/size/page metadata; they are not anonymous. Account deletion remains PROTECT pending policy.
- Backend declared support and installed runtime/dependency versions differ. A compatible reproducible environment, approved dependency provisioning and retest are deployment gates.
- Production body/read timeouts, upload/storage quotas, concurrency limits, malware quarantine/scanning and OS CPU/memory isolation need validation. File-system and DB loss/restore recovery need an operational runbook. Offset pagination is bounded but not snapshot/cursor pagination during concurrent history changes.
- No production secret or service topology was provisioned. No OCR claims, retry transitions, stale-result fencing or result validation has been implemented. These remain Phase 4 work.

## 10. Phase 4 prerequisites

Phase 3 supplies tested persistence/API/ownership foundations for reviewing Phase 4. **Explicit owner approval is required to begin it.** Development must continue using approved isolated test resources; production activation remains gated by section 9.

Before Phase 4 execution, reread the current Phase 2 private OCR contract, preserve its authenticated loopback-only deployment, select approved secret injection and fixed origin, resolve the backend environment/retest plan, and define supervised worker operation. Phase 4 must implement bounded private client/response validation, claim/lease/token/revision fencing, retry/backoff/recovery and late-result/deletion race tests against disposable PostgreSQL. It must keep results unverified and must not connect them automatically to AI/diet/profile workflows. No such client/worker was added or started here.

## 11. Rollback instructions

For an enabled future deployment, first disable `MEDICAL_DOCUMENTS_ENABLED` and retain the private originals and database rows. Permanent purge stays disabled. Stop any separately approved future worker through its supervisor; no worker exists in this phase. Do not restore public media storage as a fallback.

This session needs no live database rollback: no existing DB received the migration. All disposable test DBs were destroyed and test clusters stopped. Their generated evidence remains in ignored build directories.

If source rollback is needed, review only the app/include/settings/example changes in section 8, preserve every pre-existing dirty edit, and remove only explicitly approved new Phase 3 files. Do not `git reset`, `git clean`, delete storage roots or reverse migrations on an existing DB as a generic rollback. If a future real DB has received the initial migration, disabling intake and retaining the additive schema is the safe first step; reversing to zero drops document tables/tombstones and requires separate authorization and verified backup/retention handling.

## 12. Completion checklist

- [x] Actual backend/worktree, JWT identity/profile patterns, database/storage and migrations inspected.
- [x] Owner approval for isolated resources, patient eligibility and purge/activation gates recorded.
- [x] Four focused UUID models and an initial migration created without changing existing app migrations.
- [x] Seven JWT/owner-scoped operations implemented; forged ownership rejected.
- [x] Exact originals privately stored with streamed size/content validation and cleanup.
- [x] Idempotent replay/conflict, concurrent upload, revision and revoked-deletion behavior tested on PostgreSQL.
- [x] Purge/reconciliation implemented, default dry-run and permanent purge still disabled.
- [x] Initial failures corrected; final 102 passed, zero failed/errored/skipped; not-run work distinguished.
- [x] No existing DB/service migration, dependency install, credential overwrite, Android/VedOCR/AI/Community Care source change or user-work reset.
- [x] Source preservation, test database destruction and owned cluster shutdown verified.
- [x] Functionality remains off by default; production policy/environment gates documented.
- [x] Stop after Phase 3. Await explicit approval before Phase 4.
