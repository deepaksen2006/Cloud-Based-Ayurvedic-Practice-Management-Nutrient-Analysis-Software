# VedAmrit Phase 3 - secure approved PDF delivery

**Date:** 7 November 2026 (Asia/Calcutta). **Status:** Phase 3 delivery/integrity acceptance passed, with the external-viewer display limitation below. **Phase 4 has not started.**

The [Phase 1 baseline](VEDAMRIT_PHASE_1_BASELINE.md), [Phase 2 integrity report](VEDAMRIT_PHASE_2_REVIEW_INTEGRITY.md), [roadmap](VEDAMRIT_DEVELOPMENT_ROADMAP.md), and [pending tasks](VEDAMRIT_PENDING_TASKS.md) were reviewed before implementation. This phase implements approved PDF delivery and patient Android actions. It preserves the existing doctor-review service and draft export rather than replacing their authorization or planning rules. Existing uncommitted work was preserved. No production/configured database migration, deployment, production-data write, or real patient data was involved.

## Root causes and implementation

The approved `/report/` endpoint returned JSON with a logical `agentic://` reference. There was no approved binary artifact, while Android's working private/public PDF path only supported pending debug drafts. Its store/provider required draft preview, and its public-export filename guard recognized only draft-era filenames.

The endpoint now delivers real PDF bytes by default. Explicit JSON negotiation retains the metadata API. A two-stage authorization check surrounds rendering; the resulting approved bytes and SHA-256 are stored privately in the existing `FinalReport` row. The existing renderer supplies a shared layout with separate approved/draft labels. Android reuses the tested storage/export transaction with separate approved references, version checks, download/open/share actions, and release-independent approval eligibility.

Phase 2 already provides immutable reviewed plan versions, a content fingerprint, review provenance and shared generation lineage. No second copy of the full medical snapshot or separate approval system was needed. Rendering copies the reviewed plan, saved generation inputs, canonical assessment and review identity under locks; it does not fetch today's patient profile to rewrite an approved report or run inference again.

## API contract and compatibility

| Request | Result |
|---|---|
| `GET /api/agentic/plans/{id}/report/` | PDF by default, subject to current authorization/approval |
| Same route with `Accept: application/pdf` or `?format=pdf` | Approved PDF bytes |
| Same route with `Accept: application/json` or `?format=json` | Compatible final-report metadata; never a PDF disguised as JSON |
| Optional `version` and `content_fingerprint` query parameters | Must be supplied together; malformed values return 400 and mismatches return 409 |
| Existing `/api/agentic/plans/{id}/draft-pdf/` | Existing pending, development-preview draft behavior retained |

The Android approved client always sends the selected version and fingerprint. A legacy caller can omit that pair, but the addressed plan ID must still be the current approved version; there is no implicit substitution of a newer revision. JSON responses retain `id`, `wellness_plan_id`, `report_reference`, `report_metadata`, dates and the previous metadata keys (`plan_id`, `version`, `lineage_id`, `workflow_status`), with `pdf_sha256` added. `report_reference` points to the authenticated binary-capable route. Android's existing metadata API now explicitly requests JSON.

Example contract; placeholders are not credentials or valid test values:

```http
GET /api/agentic/plans/{id}/report/?version={version}&content_fingerprint={64-character-hash}
Authorization: Bearer <access-token>
Accept: application/pdf
```

Successful binary responses include:

```text
Content-Type: application/pdf
Content-Disposition: attachment; filename="VedAmrit-Approved-Plan-{id}-v{version}.pdf"
Cache-Control: private, no-store, max-age=0
Pragma: no-cache
X-Content-Type-Options: nosniff
X-Report-Version: {version}
X-Report-Content-SHA256: {reviewed-content-fingerprint}
X-Report-PDF-SHA256: {actual-byte-checksum}
X-Report-Review-ID: {review-id}
```

Authentication, authorization, version and rendering errors remain JSON even when PDF was requested. No error body is labeled or saved as a PDF. The media negotiation follows the existing [DRF renderer mechanism](https://www.django-rest-framework.org/api-guide/renderers/); private artifacts are never served through `MEDIA_URL` or an unauthenticated filesystem path.

## Authorization matrix

| Actor/state | Binary and metadata policy |
|---|---|
| Anonymous or expired/invalid JWT | 401; no document or patient content |
| Owning active patient, current bound approval | Allowed |
| Different patient | 404, including cached artifacts |
| Assigned active verified doctor, active matching patient assignment and current approval | Allowed |
| Other verified doctor, unverified/inactive doctor, unrelated staff/admin | Denied; no staff bypass for report download |
| Owner with ended/revoked assignment or no longer current approval | 409 |
| Pending, rejected, changes-requested, stale or superseded version | 409 |
| Missing/nonexistent/malformed report ID | 404; malformed version/hash preconditions return 400 |

Doctor account/profile verification and assignment checks are repeated inside the shared locked boundary. Authorization comes from the authenticated user and saved assignment, not caller-supplied doctor/patient IDs. Patient self-approval and other invalid transitions remain blocked by Phase 2.

## Version and artifact integrity

1. Under the Phase 2 account/plan/doctor/assignment locks, require current approval, current input lineage, exact report content fingerprint, latest lineage version, matching review version, and any caller preconditions.
2. If cached bytes exist, verify their record's owner/version/fingerprint/review ID and byte checksum before returning them. Corruption conflicts; it does not silently regenerate a changed artifact under the same approved version.
3. Otherwise copy every renderer input while locked, then release locks and render that detached snapshot. PDF generation never runs the AI graph or rereads mutable patient state.
4. Reacquire the same authorization locks, repeat freshness and precondition checks, and require the same version/fingerprint/review ID. A committed revision/profile edit during rendering discards the output with 409.
5. Persist one immutable byte artifact and checksum on `FinalReport`. Concurrent first downloads reuse the winning artifact; ordinary attempts to edit an existing approved artifact are rejected. The response is constructed only after its final locked check.

```mermaid
sequenceDiagram
    participant A as Authorized client
    participant S as Approved PDF service
    participant D as PostgreSQL
    participant R as Detached renderer
    A->>S: GET exact version and fingerprint
    S->>D: Lock and verify approval/access
    D-->>S: Reviewed snapshot or verified cached bytes
    S->>R: Render copied snapshot when needed
    R-->>S: PDF bytes
    S->>D: Lock again; reauthorize and compare binding
    D-->>S: Publish immutable artifact or conflict
    S-->>A: PDF with version/hash headers, or JSON error
```

A successful download is linearized at its locked eligibility check. A revision committed between capture and publication is rejected; a cached download that completed its check before a competing revision can legitimately succeed with the old version's exact bytes. It never mixes versions. Already delivered/exported bytes cannot be revoked from another app; a dated artifact is not a continuing claim of current approval.

Every page identifies **DOCTOR-APPROVED** and the report version, with plan/version footer and page number. The first page records reviewer, registration identifier, review timestamp and approved content fingerprint. Diet/lifestyle data and relevant saved instructions are taken from the reviewed snapshot. Draft pages retain their explicit AI-generated/not-doctor-reviewed labels; the two outputs are never relabeled interchangeably. Acknowledged automated warnings remain visible and are not promoted into independent clinical validation.

## Android behavior

- Current approval requires server `doctor_status=APPROVED`, `approval_current`, `approved_pdf_available`, current inputs and a valid fingerprint. An enum string alone cannot expose the approved download action.
- The existing patient PDF component now presents **Download Approved PDF**, pending review, rejected and revision-required states. Pending debug drafts remain clearly labeled **AI draft**. Approved delivery is independent of `AGENTIC_DRAFT_PREVIEW`; the physical build tested it with that flag false.
- Busy state, progress indicator and visible errors cover download/export. The approved repository rejects wrong MIME, absent/mismatched version/fingerprint/checksum headers, oversized/truncated responses and invalid PDF signatures/trailers. Native Android `PdfRenderer` validates readability before approved private persistence/public export; a PDF-looking string cannot become an approved document.
- Existing JWT authentication performs one bounded refresh/retry of the identical bound request. Redirect following is disabled for PDF clients. Refresh outages retain the session for explicit retry; late responses/account changes cannot become another patient's saved report.
- Approved and draft private files, preferences, cache paths, URI validation and public references are separate. Private files use no-backup storage, owner partitions, local input-version checks and byte hashes. FileProvider access is read-only and rechecks the current owner.
- Before approved **Open PDF** or **Share PDF**, revalidate server approval/version/hash as well as local ownership and file integrity. Refresh/revision/account changes block stale in-app actions. New plans do not inherit old versions' open/share references.
- API 29+ exports use pending MediaStore entries in **Downloads/VedAmrit** and publish only after guarded completion. API 24-28 retains the system Save As picker. Names distinguish approved reports without embedding patient names. Failed/canceled writes clean only their newly created destination.
- Open/share use content URIs and temporary read permission, consistent with Android's [file-sharing](https://developer.android.com/training/secure-file-sharing/share-file) and [document picker](https://developer.android.com/training/data-storage/shared/documents-files) APIs. The UI retains the warning that public exports are accessible outside app account isolation.

## Migration requirements and rollback

[0005_finalreport_pdf_content_finalreport_pdf_sha256](../backend/apps/agentic_reports/migrations/0005_finalreport_pdf_content_finalreport_pdf_sha256.py) depends directly on Phase 2 migration `0004_doctorreview_content_fingerprint_and_more`. It adds `pdf_content` (private binary bytes, initially empty) and `pdf_sha256` to `FinalReport`. Legacy metadata is retained; the migration neither invents approved PDF bytes nor certifies old unbound approvals. Existing Phase 2-valid metadata can acquire an artifact only after current approval checks pass.

The executed environment bypassed `.env` and used only a newly initialized task-owned PostgreSQL cluster at **127.0.0.1:49671**, database **`phase1_pdf_48491d9d73e2`**, plus disposable Django `test_booking_*` databases. The historical naming prefix is an isolation-harness compatibility detail. The configured port-5432 database was not migrated, read for patient data, or used for test writes.

These exact management commands ran through the guarded disposable runtime, not the configured database:

```text
python -B manage.py makemigrations agentic_reports --noinput
python -B manage.py migrate --noinput
python -B manage.py makemigrations --check --dry-run --noinput
```

The final drift check returned **No changes detected**, exit 0. Migration tests exercised forward/reverse/forward legacy metadata without inventing an artifact, as well as the Phase 2 legacy-root rehearsal. The older rehearsal now restores the latest migration leaves afterward so it cannot leave the suite on the old schema. [Migration log](../build/phase3-approved-pdf-20261107/migrate-owned-primary.log), [drift check](../build/phase3-approved-pdf-20261107/migration-check.log).

**No configured-database migration was applied.** A reviewed rollout must include both 0004 and 0005 where pending before enabling the updated server/client. Reversing 0005 drops stored byte artifacts/checksums; restore a reviewed backup rather than discarding report evidence. Reversing 0004 after revisions share an agent run also cannot blindly restore the old one-to-one constraint. Roll code/schema back together; preserve prior work and history. No production rollback was attempted.

## Automated results and device evidence

| Final nonoverlapping suite | Executed | Passed | Failed/errors | Skipped | Evidence |
|---|---:|---:|---:|---:|---|
| Full Django + agent-engine, real graph enabled | **665** | **660** | **0** | **5** | [JSON](../build/phase3-approved-pdf-20261107/backend-verified.json), [log](../build/phase3-approved-pdf-20261107/backend-verified.log) |
| Android JVM, forced fresh execution | **360** | **360** | **0** | **0** | [JSON](../build/phase3-approved-pdf-20261107/android-unit.json), [48 XML suites](../build/phase3-approved-pdf-20261107/android-unit-xml/), [log](../build/phase3-approved-pdf-20261107/android-unit-verified.log) |
| Physical Android instrumentation | **7** | **7** | **0** | **0** | [JSON](../build/phase3-approved-pdf-20261107/android-instrumentation.json), [log](../build/phase3-approved-pdf-20261107/device-instrumentation.log) |
| **Final total** | **1,032** | **1,027** | **0** | **5** | Overlapping diagnostic runs excluded |

The [final evidence consistency check](../build/phase3-approved-pdf-20261107/final-summary.json) verifies suite totals, current-run nonce, source hashes, PDF checksum/page labels, report links and owned-service cleanup. `git diff --check` passed for the touched tracked files; Git reported only the existing Windows LF/CRLF conversion notices.

The backend suite took **122.284 seconds**. All 29 new backend cases passed: 25 binary/security cases, three PostgreSQL races, and one migration rehearsal. The five skips are solely the unavailable external live OCR service. Existing registration/login, canonical scoring/sync, real AI/RAG, draft PDF creation/download, account isolation, review/revision, and agent-engine tests remain in the suite. The final Android JVM run includes the approved-filename publication regression.

Device: **CPH2619, API 35**, authorized ADB connection. Only the fresh isolated **`com.vedamrit.stabilizationtest.phase3pdf`** UID/test APK was installed. The normal application and previous isolated package/data were not replaced. The build disabled draft preview and used the owned loopback API through a task-owned ADB reverse.

Six storage/provider/export tests ran on the phone, including unreadable-PDF rejection, owner switching, stale inputs, private/public byte tampering and URI/write restrictions. These storage tests use synthetic owner callbacks. One live test used production API/authentication/native scoring/PDF storage/export code and the actual approved-action composable:

```text
Fresh synthetic registration -> login -> saved profile -> 53 native assessment answers
-> canonical sync -> real local AI/RAG generation -> administrator assignment
-> independent synthetic verified-doctor API review/approval
-> genuinely expired signed access JWT -> refresh/retry -> approved PDF download
-> Android private storage and Downloads/VedAmrit export
-> Open PDF / share chooser -> revision request -> old approval/download blocked
```

Synthetic admin/doctor fixtures were created only in the owned database; the patient registered through the real HTTP API on Android. Credential-verification UI and real-world professional credentials were not tested. Doctor actions in this flow use authenticated APIs, not the still-incomplete production doctor Android screens. Native assessment engines were exercised; this does not claim tapping all 53 assessment screens or microphone testing.

**Viewer observation:** the final phone run passed all seven cases in **16.332 seconds**. Open PDF launched **WPS Office (`cn.wps.moffice_eng`)** through the system chooser; the captured external screen shows WPS determining the document type. This verifies the handoff, not completed third-party page display. Native Android parsing/rendering of every page is separately verified. The share chooser (`com.android.intentresolver`) was opened and canceled; no document was transmitted to a recipient. [Live device evidence](../build/phase3-approved-pdf-20261107/android-device.json), [approved-action UI](../build/phase3-approved-pdf-20261107/phase3-approved-actions.png), [external launch screenshot](../build/phase3-approved-pdf-20261107/phase3-open.png).

**PDF observation:** the final synthetic approved report is **56,660 bytes, 10 pages, version 1**, SHA-256 `2fa365910fefbf5aa5fa30d6b40aa29d68c96bddc9b4f0b6f0c8a1f1e02eb908`. Native Android rendered all pages. The recovered PDF checksum matched the downloaded/public bytes; the contact sheet, first page and lifestyle page were visually reviewed for approval/version labels, readable tables, pagination, clipping and overlap. No clipping or overlap was observed. [Page contact sheet](../build/phase3-approved-pdf-20261107/approved-pdf-contact-sheet.png).

Earlier results are retained, not hidden or added to the final total. The initial backend 23-case run had one failure: a reused local `label` variable replaced the approval page header; the renderer was corrected. The 112-case expanded run passed. The first physical run had **4 passed / 3 failed**, all stemming from the old export filename guard rejecting approved names, including the live export timeout. The guard was repaired and a JVM publication regression added. A subsequent seven-case phone run passed but the open screenshot showed only the resolver. Two stronger viewer-harness runs each had **6 passed / 1 failed** because returning from the external handoff lost the instrumentation Compose host. The final harness checks sharing before that handoff, then verifies revision rejection through the real API and eligibility policy without requiring the old test activity. The earlier passing run also checked that revision removed the UI action. These harness failures do not establish a production navigation regression; full production navigation remains outside this component-level device test. ADB artifact transfer briefly failed after test completion, then recovered without rerunning application tests. Additional viewer-harness compile/process-probe failures executed no application tests. [Initial physical attempt](../build/phase3-approved-pdf-20261107/device-attempt-1/device-instrumentation.log), [resolver-only passing attempt](../build/phase3-approved-pdf-20261107/device-attempt-2/device-instrumentation.log), [viewer attempt 3](../build/phase3-approved-pdf-20261107/device-attempt-3/device-instrumentation.log), [viewer attempt 4](../build/phase3-approved-pdf-20261107/device-attempt-4/device-instrumentation.log).

## Files changed and evidence retention

The [27-file source manifest](../build/phase3-approved-pdf-20261107/phase3-source-manifest.json) and [task-only patch](../build/phase3-approved-pdf-20261107/phase3-changes.patch) separate this phase from the owner's earlier uncommitted work.

| Area | Changed/new files |
|---|---|
| Backend delivery/storage/layout | [approved_pdf.py](../backend/apps/agentic_reports/approved_pdf.py), [models.py](../backend/apps/agentic_reports/models.py), [draft_pdf.py](../backend/apps/agentic_reports/draft_pdf.py), [views.py](../backend/apps/agentic_reports/views.py), [serializers.py](../backend/apps/agentic_reports/serializers.py) |
| Schema | [0005 migration](../backend/apps/agentic_reports/migrations/0005_finalreport_pdf_content_finalreport_pdf_sha256.py) |
| Backend tests/compatibility | [test_approved_pdf.py](../backend/apps/agentic_reports/test_approved_pdf.py), [race tests](../backend/apps/agentic_reports/test_approved_pdf_concurrency.py), [migration tests](../backend/apps/agentic_reports/test_approved_pdf_migrations.py), `tests.py`, `test_review_integrity.py`, `test_review_migrations.py` |
| Android network and DTOs | `network/ApprovedPdfApi.kt`, `ApiClient.kt`, `AgenticApi.kt`, `network/dto/AgenticDtos.kt` |
| Android actions/policy/storage | `agentic/ApprovedPdfRepository.kt`, `PdfReportPolicy.kt`, `PatientDraftPdfActions.kt`, `PatientPdfStore.kt`, `PublicPdfDownloads.kt`, `PdfExportTransaction.kt`, `res/xml/file_paths.xml` |
| Android tests | `ApprovedPdfRepositoryTest.kt`, `PdfExportTransactionTest.kt`, `ApprovedPdfStorageDeviceTest.kt`, `ApprovedPdfLiveDeviceTest.kt` |

The retained [runtime](../build/phase3-approved-pdf-20261107/runtime.py), isolated settings, [explicit full-suite request](../build/phase3-approved-pdf-20261107/full-suite-request.json), [device build init script](../build/phase3-approved-pdf-20261107/device.init.gradle), APK hashes, logs and source snapshots support replay. Use a fresh `build/phase3-approved-pdf-<nonce>` directory and new cluster; the runtime refuses to reuse `pgdata`. Do not rerun the retained live harness against an unrelated localhost service. It requires the owned HTTP proof and isolated package; live tests are opt-in via instrumentation arguments. Ephemeral role credentials/expired tokens are removed after use and are not report artifacts.

Android commands executed from the project root:

```powershell
.\gradlew.bat --offline --no-daemon '-Pandroid.builder.sdkDownload=false' :app:testDebugUnitTest --rerun-tasks
.\gradlew.bat --offline --no-daemon '-Pandroid.builder.sdkDownload=false' '-PstabilizationUiTest=true' '-PagenticApiBaseUrl=http://127.0.0.1:8000/' --init-script build/phase3-approved-pdf-20261107/device.init.gradle :app:assembleDebug :app:assembleDebugAndroidTest
```

## Remaining limitations and security risks

- Public files and files already opened/shared outside the app cannot be recalled by a later rejection, logout or revision. The app warns about that boundary and reauthorizes new in-app actions; it does not claim control over other apps' retained copies.
- Byte/content hashes and model guards are not digital signatures or protection against database-owner/direct-SQL tampering. Database access, encryption at rest, retention, backup/restore and resource/rate-limit policies still require deployment qualification. Binary storage is deliberately private and bounded to 20 MiB, but adds database/backup volume.
- Reviewer profile revision changes conservatively invalidate approval, including some nonclinical edits, as in Phase 2. Legacy unbound approvals are not adopted automatically. No new clinical validation, real doctor-credential certification or independent RAG support evaluation was introduced.
- Physical coverage is API 35 in an isolated debug build with draft preview disabled. External WPS launch was observed; completed viewer page display and sharing to a recipient were not verified. The live test removes only its own public export during cleanup, so it does not establish long-term external-viewer access after that cleanup. API 24-28 Save As behavior and a signed release/production HTTPS deployment were not physically qualified. Unsupported installed PDF-font characters fail closed; Hindi/extended-font rendering is not certified.
- The missing OCR repository, previous Hindi voice limitation, installed/declaration dependency drift, production doctor Android integration and original release/operational gates remain separate work. No production-readiness percentage or clinical certification follows from passing this scope.

**Cleanup:** the task-owned Django process tree and disposable PostgreSQL cluster stopped successfully. Owned ports 8000 and 49671 are closed; the original PostgreSQL 5432 listener remains. Only the task-owned ADB reverse was removed and the isolated test application was force-stopped; its package and synthetic evidence remain available. Temporary role credentials, the signed expired-token fixture and test-created public exports were removed. The configured database and normal app were untouched. [Runtime lifecycle](../build/phase3-approved-pdf-20261107/runtime.json), [cleanup checks](../build/phase3-approved-pdf-20261107/cleanup.json).

**Acceptance:** authenticated, version-bound PDF delivery; invalid-state/access rejection; immutable artifact checks; PostgreSQL revision/download races; draft and patient-journey regressions; disposable migration rehearsal; Android download/export, JWT refresh, native PDF rendering and system handoffs all passed. Third-party page display, older-device/release qualification and production doctor screens retain the limits stated above.

**Phase 4 recommendation:** connect real Android doctor identity/verification state, assigned review queue/detail, and explicit version/fingerprint-bound approve/request-changes/reject actions to the existing backend. Demonstrate that complete clinician UI journey with the approved PDF contract before staged release qualification. **Phase 4 has not begun.**
