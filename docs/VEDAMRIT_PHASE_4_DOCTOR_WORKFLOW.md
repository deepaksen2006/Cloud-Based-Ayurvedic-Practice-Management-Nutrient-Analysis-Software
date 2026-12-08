# VedAmrit Phase 4 - Android doctor verification and review workflow

**Date:** 7 November 2026 (Asia/Calcutta). **Status:** Phase 4 complete within the verified scope below; automated regression and physical doctor-workflow acceptance passed. **Phase 5 has not started.**

The Phase 1 baseline, Phase 2 review-integrity report, Phase 3 approved-PDF report, development roadmap and pending-task ledger were read before implementation. This report uses the user's phase numbering. Existing uncommitted source was snapshotted before editing and retained. Work uses synthetic accounts, a fresh disposable PostgreSQL cluster, and an isolated Android package. No configured-database migration, production-data change or deployment was performed.

## Root causes and implementation

The Android doctor Retrofit interface was commented out. Its repository returned sample patients/plans, login and registration toggled local booleans, availability changed locally, and there was no authenticated report/review/history integration. Those reachable mock paths have been replaced by the existing Retrofit/JWT client, a real repository, ViewModel/StateFlow state, and the production doctor Compose module already linked from the welcome screen.

The backend already had transactional, version/fingerprint-bound review services and an independent directory verifier with evidence requirements. This phase reuses those services. Missing pieces were self-service submission, registration council/jurisdiction collection, consistent password validation, a complete assigned-report/history workspace, and protected certificate storage. A controlled PostgreSQL race also reproduced a deadlock: profile editing held DoctorProfile while its deferred audit foreign key waited for User, and report review held User while waiting for DoctorProfile. Identity edits/status/submission and authorized management/verification now acquire the relevant account locks before the doctor row, matching review order. The reproduced race passes after the repair.

Previously `degree_certificate` used public media storage and its serializer could expose a URL. New credentials use opaque private keys, bounded validated content, SHA-256, and an authenticated owner/verifier download route. Legacy public certificate serving is blocked by Django's development media route; production web servers require the corresponding explicit deny rule before rollout.

The new doctor UI provides registration/login, profile editing, credential upload through the system document picker, submission and verification history, pending/verified/rejected/suspended status, assigned reports, pending/approved/rejected/revision filters, full saved clinical content, comments, explicit decision confirmation, warning acknowledgement, version history, pagination and loading/empty/error/retry states. It does not create local verification or approval success. After a decision it retrieves server state; a 409 clears actionable stale content and requires refresh and a new review. Unsaved revision instructions disable approval and are also rejected by the repository, preventing approval of an older version while new instructions remain only in the form.

## Verification policy and trusted evidence

- Registration-number validation checks syntax and case-insensitive uniqueness only. New self-registered accounts start **DRAFT**, with no clinical report access. Council, registration jurisdiction, qualifications, professional claims and a Django-validated password are collected.
- A doctor can submit complete DRAFT or REJECTED credentials to **PENDING**, including a reason and the reviewed profile revision. A supporting PDF/PNG/JPEG may be uploaded; an upload alone never verifies anyone. Trusted council/institutional evidence can also be reviewed externally by the verification team.
- Only an active account with `community_care.verify_directory` permission or a superuser can VERIFY/REJECT/SUSPEND/REOPEN through the existing audited verifier service. `is_staff` alone is insufficient. Self-verification and conflicted hospital-administrator verification remain forbidden.
- VERIFY requires the current profile revision, a meaningful reason, evidence references, and affirmative independent checks of registration, qualifications, professional claims and affiliations. The audit records actor, time, decision, jurisdiction, credential hash and reviewed revision. A real verifier must actually check trusted issuing-council/current-standing evidence; this implementation does not query a council registry or certify real professional credentials.
- Critical professional/profile/credential edits invalidate existing verification and, through Phase 2 provenance checks, stale report approval. Rejected credentials may be corrected and resubmitted. Editing a suspended profile cannot reopen or verify it; only an authorized verifier may reopen it.
- Assigned report review retains the existing independent-clinician policy: active verified doctor plus valid patient assignment. A hospital affiliation is not mandatory for an independent clinic report reviewer. Where affiliation is required by the existing public directory/booking policy, only active affiliations to verified active hospitals qualify. The doctor profile distinguishes verified affiliation from an unverified claim; no doctor can grant their own affiliation.

```mermaid
stateDiagram-v2
    [*] --> DRAFT: self-registration
    DRAFT --> PENDING: doctor submits complete credentials
    PENDING --> VERIFIED: independent authorized evidence review
    PENDING --> REJECTED: authorized rejection with reason
    REJECTED --> PENDING: correction and resubmission
    VERIFIED --> PENDING: critical identity or credential edit
    VERIFIED --> SUSPENDED: authorized suspension
    SUSPENDED --> PENDING: authorized reopen
```

Existing legacy verification flags are preserved by the prior migration policy; this phase does not invent missing historical evidence or automatically adopt old public certificate files. Database-owner/ORM scripts remain a privileged trust boundary, as in Phases 2 and 3.

## Backend/API contract

| Route | Contract |
|---|---|
| `POST /doctor/register` | JSON or legacy multipart; complete identity/council/jurisdiction/qualifications/password; returns 201 with DRAFT profile, no JWT/automatic verification |
| `POST /doctor/login` | `identifier` (email case-insensitive or phone), `password`; returns existing JWT access/refresh contract and verification status |
| `GET /doctor/profile` | Own profile, server verification/review-access status, private credential availability/hash, affiliation status and own verification history |
| `PATCH /doctor/profile/update` | JSON profile edit or multipart `degree_certificate`; Android supplies `expected_revision`; account email and verification/active/online/hash fields are not self-editable |
| `POST /doctor/credentials/submit` | `expected_revision`, meaningful `reason`; own DRAFT/REJECTED profile to PENDING |
| `GET /api/doctors/{id}/credential/` | Owning active user or authorized verifier only; JWT or authenticated admin session; verified bytes as attachment, no-store/nosniff |
| Existing `/api/care/admin/doctors/{id}/{verify,reject,suspend,reopen}/` | Authorized independent verifier, current revision/reason, required credential evidence for VERIFY |
| `GET /api/agentic/doctor/reports/?status=...&page=...` | Assigned workspace, 20 results/page; ALL, PENDING, APPROVED, REJECTED, CHANGES_REQUESTED; stale approvals never appear in APPROVED |
| `GET /api/agentic/doctor/plans/{id}/` | Existing protected detail plus patient label and server-calculated action capabilities |
| `GET /api/agentic/doctor/plans/{id}/history/?page=...` | Versions and append-only review events in the selected lineage; each version remains assignment-scoped |
| Existing `POST .../{approve,reject,request-changes}/` | Exact displayed `version` and `content_fingerprint`, comments/feedback, explicit warning acknowledgement for approval; unchanged Phase 2 transactional validation |
| Existing patient detail and `/report/` | Current effective status/approval/PDF availability and exact approved binary delivery remain Phase 2/3 controlled |

Legacy pending-review queue URLs remain available. Android uses the new paginated workspace for all categories and explicitly uses the existing decision endpoints. Login/profile/credential/workspace responses use private/no-store handling. Invalid inputs are 400, missing authentication 401, unverified/forbidden roles 403, inaccessible objects 404, stale revisions/content or invalid transitions 409, and unconfigured private credential storage 503. Service failures do not create a local success state.

## Authorization and integrity

| Actor/state | Own identity/credential workflow | Assigned clinical reports/decisions | Other doctor's credential |
|---|---|---|---|
| Anonymous | Registration/login only | 401 | 401 |
| Patient without doctor profile | Denied | Denied | 404 |
| Draft/pending/rejected/suspended doctor | Own profile and permitted submission/edit; suspension cannot self-reopen | Denied | 404 |
| Active verified doctor | Own profile/credentials | Only valid active assignments; self-approval remains forbidden | 404 |
| Verified unassigned doctor | Own profile | Inaccessible object/history; empty assigned queue | 404 |
| Staff without explicit verification permission | No verification privilege | No assignment bypass | 404 |
| Independent authorized verifier | Audited credential decisions | No report-assignment bypass | Allowed for credential review |

The exact report binding, current assessment/profile, technical validation, doctor/assignment locks, latest lineage version, immutable artifact and append-only review provenance remain enforced by the existing Phase 2/3 services. Approval cannot be inferred from a raw status string. An explicit instruction edit in a revision creates a new version and runs technical validation; approval is a separate decision. A revision request without changed content remains marked as requiring content correction and cannot be approved as a completed correction.

Android uses a separate `vedamrit_doctor_jwt` token store with the existing ApiClient/authenticator, not a duplicate refresh implementation. That new store is excluded from cloud backup and device transfer. Origin/user/session-epoch checks reject late responses after logout or account changes, including a new login for the same account. Patient credentials and local patient data remain in their existing stores. Patient details are cleared when the doctor workspace backgrounds; resume refreshes verification before loading reports. A pending picker result retains the initiating doctor session/profile revision and cannot upload to another doctor. Refresh does not cancel a mutation already in progress. Decisions are single-flight and never automatically replayed after a conflict.

## Private credential handling

`DOCTOR_CREDENTIAL_PRIVATE_ROOT` must be an absolute directory outside public media/static trees. Missing/overlapping configuration fails closed with a sanitized 503. Uploaded content is limited to 5 MiB; supported PDF/image types are sniffed and parsed, and unreadable/encrypted/active PDFs, unsupported images and excessive page/pixel/object limits are rejected. Filenames are server-generated opaque keys with portable separators, never original names. The authorized download checks the stored byte hash and uses an attachment filename without personal names. No credential URL/path is included in profile/public doctor output.

These are file validation/access controls, not a malware scanner or parser sandbox. Private filesystem ACLs, encryption, backup/retention, resource isolation and historical-file lifecycle still require operational qualification. Replaced private files are not automatically purged. Old `doctor_certificates/...` references are retained without being exposed as new private evidence; a reviewed migration/resubmission policy is required. No configured legacy files were read, moved or deleted.

## Migration safety and deployment instructions

New migration: [doctors/0003_doctorprofile_credential_sha256_and_more.py](../backend/apps/doctors/migrations/0003_doctorprofile_credential_sha256_and_more.py), depending on `doctors.0002`. It adds `registration_jurisdiction` and `credential_sha256`, and changes the credential storage declaration. It performs no file migration, credential verification or patient-data rewrite.

Phase 2 `agentic_reports.0004` and Phase 3 `agentic_reports.0005` remain required. The new doctor migration has its own graph branch; run the complete migration graph rather than assuming that applying only one app is sufficient. Forward/reverse/forward legacy doctor rehearsal and the earlier migration regressions ran only inside disposable test databases. The task-owned primary database was also migrated for HTTP/device testing.

Executed isolation: new PostgreSQL cluster **127.0.0.1:64735**, database **`phase1_pdf_39040d576aa3`**, plus disposable Django test databases. The historical database prefix is an isolation-harness detail. `.env` was bypassed; credentials were generated privately; the reference vector index was copied. The configured 5432 database was not migrated or used for patient/test writes.

Commands executed through that guarded runtime:

```text
python -B manage.py check
python -B manage.py makemigrations doctors --noinput
python -B manage.py migrate --noinput
python -B manage.py makemigrations --check --dry-run --noinput
```

Before a separately authorized rollout: review pending 0004/0005/doctor-0003 migrations and backups; provision private credential storage/ACLs outside all public aliases; deny legacy `doctor_certificates/` media at the actual web server; resolve existing jurisdiction/evidence gaps through authorized review; then deploy compatible code/schema/client together. No rollout or configured migration was performed here. Downgrading doctor-0003 drops new jurisdiction/hash columns and removes these storage declarations; preserve evidence/backups and a reviewed forward-recovery plan. Do not restore public certificate serving during rollback. Earlier shared revision lineage also makes a blind Phase 2 downgrade unsafe.

## Verification results

| Nonoverlapping final suite | Tests | Passed | Failed/errors | Skipped | Evidence |
|---|---:|---:|---:|---:|---|
| Django + agent-engine, full run plus one nonoverlapping API journey | 694 | 689 | 0 | 5 | [Combined JSON](../build/phase4-doctor-20261107/backend-total.json), [full log](../build/phase4-doctor-20261107/backend-verified.log), [API journey](../build/phase4-doctor-20261107/registered-doctor-api-journey.log) |
| Android JVM | 385 | 385 | 0 | 0 | [JSON](../build/phase4-doctor-20261107/android-unit.json), [50 XML suites](../build/phase4-doctor-20261107/android-unit-xml/), [log](../build/phase4-doctor-20261107/android-unit-verified.log) |
| Physical doctor module acceptance | 1 | 1 | 0 | 0 | [JSON](../build/phase4-doctor-20261107/android-device.json), [JUnit log](../build/phase4-doctor-20261107/device-instrumentation.log) |
| **Final total** | **1,080** | **1,075** | **0** | **5** | Nonoverlapping final cases; earlier diagnostic attempts excluded |

The [final consistency check](../build/phase4-doctor-20261107/final-summary.json) verifies counts, current device-run nonce, APK/source/PDF hashes, approval labels, unchanged prior source snapshots, report links and cleanup.

The final 693-case full backend run took **378.613 seconds**. A later-added, disjoint one-case registered-doctor API journey passed in **4.712 seconds**, giving 694 backend cases and all 29 new doctor cases. The five skips are only the absent external OCR checkout/interpreter. Existing patient registration/login, native canonical scoring/sync, real local structured AI/RAG, draft PDF, approved PDF, account isolation, review races and lineage tests remain in the regression suite. The added registered-doctor API journey uses a fixed synthetic engine response to isolate identity/assignment/review integration; the full suite separately exercises the real local graph/RAG. This is execution evidence, not an external LLM integration, clinical efficacy or load benchmark. The final Android run includes 25 new doctor repository/state-machine cases.

The initial 128-case backend run had **123 passed / 4 failed / 1 error**. Positive uploads exposed a Windows path-separator defect in the new storage adapter; it was fixed with a portable opaque-key implementation and regression. A refresh test also used the wrong URL and was corrected to the existing `/api/auth/token/refresh/` contract. The subsequent 26-case targeted run and initial 692-case full run passed. The later controlled profile/review race reproduced one PostgreSQL deadlock error; account-first locking repaired it, followed by **84/84** related checks and the final full rerun. Android test-harness compile errors were corrected before execution. The first full Android run passed **383/383** before the two picker/resume regressions were added. Diagnostic/overlapping runs are retained and excluded from final totals.

**Physical-device verification:** **CPH2619, API 35**, authorized ADB; fresh isolated **`com.vedamrit.stabilizationtest.phase4doctor`** application/test UID, with draft preview disabled. The normal application and previous isolated packages were not replaced. The final scenario passed in **67.98 seconds**, using the production `DoctorModuleRoute`, actual Retrofit/JWT clients and the owned Django HTTP server:

```text
Doctor registration UI -> doctor login -> DRAFT status
-> system document picker -> bounded private credential upload (matching byte hash)
-> submission UI -> PENDING status / clinical queue denied
-> independent authorized verifier API -> VERIFIED
-> expired signed doctor JWT -> real refresh -> verified dashboard
-> synthetic patient registration/login/profile -> 53 native assessment answers/scorers
-> canonical sync -> three real local AI/RAG plans -> authorized assignment
-> doctor detail UI -> explicit approve confirmation -> patient status and PDF
-> doctor reject UI -> patient rejection status
-> doctor request-revision UI with edited instructions -> two-version history
-> separately review/approve revision -> patient approval
-> authorized suspension -> doctor queue denied / approved PDF denied
-> doctor logout -> patient session remains isolated
```

Verifier credentials were synthetic fixtures with explicit `verify_directory` permission; verification/assignment/suspension used the real protected APIs. No real-world credential review or self-verification was simulated as trusted evidence. The doctor registered and reviewed through actual Compose forms, not a direct test ViewModel substitute. Patient setup/status/PDF operations used the real Android APIs/repository and native scoring; this scenario did not tap all patient assessment screens or test the verifier's Django admin UI.

The downloaded approved artifact is **56,658 bytes, 10 pages**, SHA-256 `5b6fb9ff732e86159c1f0ecbf9ea1355ad675e93e4cf38fdba44e56569e24bbf`. Android `PdfRenderer` opened it and confirmed page count. Independent PDF extraction verified the synthetic patient/reviewer and approval/version label on every page, matching the saved byte hash. This dated artifact was downloaded before suspension; the later authenticated request returned 409 after suspension, as required. [PDF checks](../build/phase4-doctor-20261107/pdf-inspection.json), [doctor review UI](../build/phase4-doctor-20261107/phase4-review-ui.png). The captured review screen was visually checked for readable status/version labels and controls; no overlap was observed in that viewport.

Five prior attempts of the same physical scenario each failed and are retained separately: [attempt 1](../build/phase4-doctor-20261107/device-attempt-1/device-instrumentation.log) stopped at a locked/asleep phone before registration; [attempt 2](../build/phase4-doctor-20261107/device-attempt-2/device-instrumentation.log) accessed Compose too early during the picker transition; [attempt 3](../build/phase4-doctor-20261107/device-attempt-3/device-instrumentation.log) timed out waiting for the picker return; [attempt 4](../build/phase4-doctor-20261107/device-attempt-4/device-instrumentation.log) completed credentials/verification/generation but its helper incorrectly tried to scroll a non-scrollable confirmation dialog; [attempt 5](../build/phase4-doctor-20261107/device-attempt-5/device-instrumentation.log) again timed out at the provider transition. The final harness waits through external-window transitions, handles provider confirmation/settling and clicks dialog actions without scrolling. Final credential selection required no separate confirmation button. These failed attempts are not added as passing cases or hidden in the final aggregate; no unresolved application failure was observed in the final full scenario. The first run's unused expired-token helper was stopped after that run ended, and later helpers abort on an ended run.

## Files modified and reproducibility

The [31-file manifest](../build/phase4-doctor-20261107/phase4-source-manifest.json) and [task-only patch](../build/phase4-doctor-20261107/phase4-changes.patch) cover 30 implementation/test files plus this report, relative to the pre-task snapshot. The historical Phase 1/2/3 reports were not rewritten. `git diff --check` passed on touched tracked files; Git printed only Windows LF/CRLF conversion notices.

- Backend doctor module: models, permissions, serializers, views, URLs; new `credentials.py`, `reports.py`, doctor-0003 migration and identity/workspace/migration/concurrency tests.
- Existing integration: community-care verification service/serializer/admin and shared synthetic fixture; agentic doctor detail/URLs; settings and development legacy-media deny route.
- Android doctor module: real Retrofit contract/DTOs, repository, ViewModel/StateFlow, Compose registration/profile/credential/report/history/actions; existing ApiClient and plan DTO extended.
- Android verification: repository and ViewModel regressions, opt-in real doctor device test, and new doctor token backup exclusions.

The evidence directory retains before-source hashes/copies, exact suite requests, isolated runtime/settings/runner, build commands, logs, test XML/JSON and APK identities. Reproduction requires a fresh evidence directory/cluster and a fresh isolated device UID; do not point the live acceptance harness at an unrelated localhost service. Device tests opt in explicitly and use only generated example.invalid identities. Ephemeral verifier credentials and signed expired-token fixtures are removed after use. The device's normal application/data are not replaced.

Android commands executed from the project root:

```powershell
.\gradlew.bat --offline --no-daemon '-Pandroid.builder.sdkDownload=false' :app:testDebugUnitTest
.\gradlew.bat --offline --no-daemon '-Pandroid.builder.sdkDownload=false' '-PstabilizationUiTest=true' '-PagenticApiBaseUrl=http://127.0.0.1:8000/' --init-script build/phase4-doctor-20261107/device.init.gradle :app:assembleDebug :app:assembleDebugAndroidTest
```

The [full backend request](../build/phase4-doctor-20261107/backend-verified-request.json), [API journey log](../build/phase4-doctor-20261107/registered-doctor-api-journey.log), [device driver](../build/phase4-doctor-20261107/device_runner.py), [build init script](../build/phase4-doctor-20261107/device.init.gradle) and [APK hashes](../build/phase4-doctor-20261107/android-apks.json) retain the exact exercised scope. The driver requires owned-server proof, passed backend gates and an unlocked phone, and only permits replacement of its previously recorded task-owned UID with `--retry-owned`. A new UID requires matching package guards; do not disable those guards to reuse a normal app installation.

## Remaining limitations and next work

- Real medical-registration/current-standing and qualification verification is an independent human operational process. Synthetic evidence exercises authorization/provenance; it does not certify any real doctor or connect a government council registry. The existing authorized Django admin/API supplies the verifier role; no verifier privilege exists in the doctor app.
- Physical coverage is API 35 in an isolated debug build with draft preview disabled, launched at the production doctor module. Full outer-app/patient navigation, every dashboard filter/history interaction, API 24-28/provider variants, rotation/process-death recovery, verifier admin UI, actual professional credentials, microphone/OCR and signed HTTPS release behavior were not physically qualified. Approved PDF parsing/download was verified here; the Phase 3 external-viewer display limitation was not requalified by this phase.
- Verification/report updates refresh on entry/resume, explicit refresh and after decisions; no push-based remote UI revocation is implemented. Server authorization/freshness is checked again for every protected request/action. Already delivered or displayed snapshots cannot be remotely erased immediately.
- Current all-status filtering calculates effective approval state in application code before paginating some categories. Large queues/history, query cost and rate/resource limits require measured qualification. No throughput or availability claim is made.
- Private credential parsing is bounded validation, not malware scanning/sandboxing. Historical public files require explicit server deny/migration review; operational ACL/retention/backup policy is not certified.
- Existing refresh revocation/rotation, patient-token backup/at-rest policy, endpoint quotas, consent lifecycle, missing OCR service, Hindi voice qualification, environment/package drift, clinical-content/RAG evaluation and signed HTTPS release gates remain separate work.
- Already exported Phase 3 PDFs cannot be recalled after a later revision or suspension; new authenticated access is revalidated. No deployment, real patient data, real credential review or production readiness certification was performed.

**Cleanup:** the task-owned Django process tree and PostgreSQL cluster stopped successfully; ports 8000 and 64735 are closed and the original 5432 listener remains. Only the owned ADB reverse was removed and the isolated doctor application was force-stopped. Its package and synthetic evidence remain for review. The temporary phone stay-awake setting was restored to its exact previous value. Test-created public credential files, transient role-credential JSON, the expired-token fixture and both isolated patient/doctor token values were removed. No configured database or normal Android app data was altered. [Cleanup checks](../build/phase4-doctor-20261107/cleanup.json), [runtime lifecycle](../build/phase4-doctor-20261107/runtime.json).

**Highest-priority Phase 5 recommendation:** harden the shared patient/doctor session and privacy lifecycle before staged release: server-side refresh revocation/logout policy, appropriate token-at-rest/backup protection for both roles, authentication/upload/decision rate limits, and source-bound CI acceptance. Follow with private credential retention/backup recovery and remaining clinical/RAG/release qualification. **Phase 5 has not started.**
