# VedAmrit + VedOCR — Phase 5 Android Upload

**PHASE 5 COMPLETE — implementation, isolated Android/Django validation and debug builds.**

Date: **1 November 2026, Asia/Calcutta**. Phase 6 has not started. Existing production storage/retention/runtime gates remain unresolved; backend feature defaults remain off. No Django/VedOCR/AI source or existing database was changed. No dependency was installed. The owner's installed VedAmrit application was not replaced, reset, uninstalled or used for tests.

## 1. Implementation summary and verified baseline

Reviewed the integration plan and Phase 1–4 findings, then verified actual Android navigation, upload/history/scanner code, JWT refresh/session storage, repository/ViewModel patterns and Django serializers/views/routes. Captured before-edit hashes for **656 VedAmrit and 47 VedOCR files**, preserving the existing dirty working trees.

The existing Home → `upload_medical_document` entry is retained. The upload screen previously advanced hardcoded percentages using delays, called `MedicalDocumentStore.addDocument`, read URI bytes without a bound and automatically navigated into local history. It now stages and validates actual content, previews it, transfers genuine multipart bytes to Django, waits for a validated server receipt, and displays actual queue/processing/terminal status. New networking/file logic lives in a dedicated repository/ViewModel/platform layer.

Inspection also confirmed that `MyMedicalDocumentsScreen` still uses the global local store and `ClinicalDocumentSheet`, and that the separate scanner exports only the first captured page with a sample fallback. Neither is connected to this new flow. No new server record is copied into that legacy store, assigned fabricated clinical data, sent to its viewer or automatically redirected into history. History replacement remains Phase 7; full results/review remains Phase 6. Native single-photo `TakePicture` capture remains available; no multi-page scanning claim is made.

Final validation: **103 Android unit/regression tests and 11 physical-device tests passed**, with no failures/errors/skips in those final completed runs. Real OnePlus → Django → private VedOCR → PostgreSQL processing succeeded for synthetic PNG and two-page PDF documents. Exact original bytes, real JWT refresh, account switching, same-user logout/re-login, PDF/image previews, JPEG orientation and corrupt/encrypted rejection were verified.

## 2. Exact Android and supporting files changed

Modified existing files:

| File | Change |
|---|---|
| `app/src/main/java/com/example/vedaahar/document/ui/UploadMedicalDocumentScreen.kt` | Replace simulated/local upload with lifecycle-bound server states and real previews; retain theme/source cards/native capture; remove local success/history redirect and unbounded URI helpers. |
| `app/src/main/java/com/example/vedaahar/network/ApiClient.kt` | Reuse existing JWT/refresh clients with optional session guard and document-only HTTP boundaries/deadline. Existing services retain their prior timeout behavior. |
| `app/src/main/java/com/example/vedaahar/network/AuthTokenStore.kt` | Add a persistent logout epoch for stale-callback rejection, retaining access/refresh semantics and existing observer API. |
| `app/build.gradle.kts` | Add opt-in debug-only `medicalUploadUiTest` identity, mutually exclusive with other isolation builds; preserve production application ID/release checks. |

Added files:

```text
app/src/main/java/com/example/vedaahar/document/upload/MedicalDocumentApi.kt
app/src/main/java/com/example/vedaahar/document/upload/MedicalDocumentRepository.kt
app/src/main/java/com/example/vedaahar/document/upload/MedicalDocumentViewModel.kt
app/src/main/java/com/example/vedaahar/document/upload/DocumentUploadFiles.kt
app/src/main/java/com/example/vedaahar/document/upload/DocumentUploadPlatform.kt
app/src/main/java/com/example/vedaahar/document/upload/DocumentHttpBoundary.kt
app/src/test/java/com/example/vedaahar/document/upload/DocumentUploadTestFixtures.kt
app/src/test/java/com/example/vedaahar/document/upload/DocumentUploadFilesTest.kt
app/src/test/java/com/example/vedaahar/document/upload/MedicalDocumentRepositoryTest.kt
app/src/test/java/com/example/vedaahar/document/upload/DocumentSessionTest.kt
app/src/test/java/com/example/vedaahar/document/upload/DocumentJwtHttpTest.kt
app/src/androidTest/java/com/example/vedaahar/document/MedicalDocumentUploadTest.kt
app/src/androidTest/assets/medical_upload/encrypted.pdf
scripts/run_medical_document_android_sandbox.py
docs/VEDOCR_PHASE_5_ANDROID_UPLOAD.md
```

**4 existing files modified, 15 files added, no source files removed.** The PDF asset is a newly generated encrypted blank synthetic fixture, packaged in instrumentation assets only. Generated APKs, reports, screenshots, cluster/storage and logs are ignored build artifacts, separate from this 19-path manifest.

`PatientDashboardScreen`, `AppNavigation`, `MedicalDocumentStore`, `MyMedicalDocumentsScreen`, `MedicalDocumentScanner`, FileProvider paths/doctor PDF guards, all backend models/migrations/APIs, VedOCR and AI/assessment source remain unchanged from the Phase 5 starting tree. No `.env`, `local.properties`, credentials or existing dependency versions were overwritten.

## 3. New API and DTO classes; actual Django contracts

`MedicalDocumentApi` uses the existing authenticated Retrofit infrastructure and relative Django paths only. No OCR origin, `/api/v1/ocr`, internal bearer token or direct FastAPI call is present in the Android feature.

| Operation | Actual request/response contract verified |
|---|---|
| Upload | POST `/api/medical-documents/`; multipart single `file` with actual MIME/display filename; form `document_type=auto`; required `Idempotency-Key` UUID; patient bearer JWT. 202 for new/active receipt, 200 for terminal identical replay. UUID `id`, status, revision and file metadata come from Django. |
| Detail/status | GET `/api/medical-documents/{uuid}/`; owner-only detail including actual state, warnings, flags, optional safe failure and retry eligibility. Used for polling. |
| Resolve uncertain upload | GET `/api/medical-documents/uploads/{key}/`; 200 owner-bound receipt, 404 unknown/foreign, 410 revoked own key. |
| Original | GET `/api/medical-documents/{uuid}/content/`; authenticated original response. Streaming API declared and used by device verification; no anonymous URL or new sharing/viewer grant is introduced. |
| Processing retry | POST `/api/medical-documents/{uuid}/retry/`; required idempotency header and JSON `expected_revision`. Typed interface declared against the existing contract; a full processing-retry/results UI is not exposed in this phase. |

Existing SimpleJWT validates the patient and Django's existing eligibility/ownership permissions remain authoritative. Android does not submit an owner/patient ID or infer ownership from extracted names. Backend contracts were inspected, not changed.

DTOs cover server document/file metadata, status/revision, unverified/review flags, warnings, safe failure and retry eligibility. Clinical extraction fields are intentionally not modeled/rendered for a full result page in this phase. Detail UUID, revision, file MIME/size/page count and unverified flags are validated before a receipt is accepted.

The actual backend error envelope is `{error: {code, message}, request_id}`. Android converts HTTP outcomes into `DocumentErrorType` values (file, authentication, session, not-found/deleted/conflict, disabled, network/timeout, server and contract). It deliberately closes raw error bodies and uses fixed safe messages rather than displaying/logging arbitrary server contents. There is no simulated success fallback when Django is disabled/unavailable.

## 4. Repository and ViewModel architecture

`MedicalDocumentRepository` handles bounded preparation, preview validation, durable operation journal, multipart calls, response verification, receipt resolution and status retrieval. It checks the captured session before and after requests and before journal publication. Cancellation is propagated instead of converted into a success/error response from a different account.

`MedicalDocumentViewModel` owns a `StateFlow<DocumentUploadState>`, coroutine job, selection generation, transfer counters, current server record and native-camera target. Composables collect state and dispatch events; they do not perform HTTP, copy URI bytes or decode full documents. File preparation/preview run on IO. The ViewModel survives normal configuration recreation through the navigation ViewModel store; the private journal supports restoring an operation when the screen/model is recreated.

`DocumentSessionMonitor` holds one application-context preference observer, surviving navigation without retaining an Activity. It publishes session changes and cleans only this feature's managed staging namespace. API factories use its captured session to reject stale requests/follow-ups. The original `PatientSession` owner/backend partition and token-refresh authenticator are reused.

## 5. Upload state machine and lifecycle

```text
Selecting -> Preparing -> PreviewReady -> Uploading
Uploading -> validated server receipt -> Queued / Processing / terminal status
Uploading -> ambiguous failure/cancellation -> UploadOutcomeUnknown
UploadOutcomeUnknown -> resolve same key -> server receipt
UploadOutcomeUnknown -> confirmed not found + explicit bounded retry -> same upload
Any sensitive operation -> changed session -> SessionExpired, cleared UI
```

Actual terminal mappings are `Completed`, `CompletedWithWarnings`, `NoReadableText`, and `Failed`, matching Django statuses. A queued/processing record is already uploaded; OCR completion is a separate event. Unsupported states or an invalid receipt are not shown as successful extraction.

An actual lifecycle observer activates on START and cancels work on STOP/disposal. A transfer interrupted before receipt is retained as unknown, not falsely failed/successful; return to the screen resolves the same operation. Polling stops on inactivity, terminal status or session change. It uses two-second intervals, bounded error backoff, at most three consecutive status errors and 180 checks per activation. A paused status can be refreshed explicitly. There is no delay-driven OCR percentage.

Selection/preparation cancellation is checked during bounded copying and before preview/journal publication. A late selection generation cannot replace a newer selection. Native decoding/provider IO can finish after cancellation if blocked in an OS call; session/generation checks still prevent stale UI publication.

## 6. File validation, preview and private staging

The product limit is **10 MiB = 10,485,760 bytes**, supporting PDF, JPEG and PNG. Known oversize metadata rejects before opening; unknown/null/negative provider sizes are handled by counting actual reads, and misleading small metadata cannot bypass the streamed bound. Empty files are rejected. No unbounded URI `readBytes()` is used in production upload code.

Files copy in bounded chunks into `noBackupFilesDir/medical_uploads/<SHA-256 session partition>/`, using opaque operation UUID filenames. Extension/MIME/signature must agree; missing metadata can use actual detected content. Preview decoders then reject unreadable/corrupt/password-protected content before HTTP. The server performs its independent existing validation as well.

Image bounds are read before allocation: positive dimensions, correct decoder MIME, at most 25 MP source, power-of-two sampling to a preview with longest side <=1280 pixels. JPEG EXIF transforms, including orientation 6, are applied to the preview. The original bytes/EXIF are not rewritten. PDF uses `PdfRenderer` and closed descriptors/pages, 1–20 pages, bounded page dimensions and a longest-side-1280 bitmap. The UI honestly labels **page 1 of N**; it is a first-page preview, not an implemented full PDF browser. The complete selected PDF is uploaded, including every original page.

The operation metadata/key is saved using a bounded-read private `AtomicFile` journal. Only a current pending original is retained for replay. Acknowledgment saves the server ID then removes the staged payload; replacement/failure removes newly managed files. Logout/account changes erase this feature's previous partition. Process startup removes unreferenced managed staging files while retaining a journal-referenced pending upload; arbitrary files and legacy document directories are not swept or adopted.

The existing native full-resolution `TakePicture`/permission workflow remains. Its temporary URI uses the existing camera-only FileProvider mapping, an owner/session-derived opaque name, and a friendly upload display filename. The owned capture is removed after staging/cancellation and grants are revoked. No new broad provider path or sharing grant was added. The separate multi-page scanner is not invoked or certified by this phase.

## 7. Multipart progress and HTTP bounds

`DocumentProgressBody` reopens the staged file for each transmission, writes 32 KiB chunks and reports real source-body bytes written/total. It checks session validity during writes, verifies source length and closes its input. A JWT-authenticator replay uses the same repeatable body and idempotency UUID; per-transmission progress can restart when that replay starts. Counters describe transfer, not TCP acknowledgment or durable storage. **100% sent is not a server receipt.**

Only a validated successful Django response/resolution with a server UUID acknowledges the upload. UI queued/processing messages say the original is received and distinguish extraction from transfer. The old hardcoded percentages, sleeps, local `addDocument`, fabricated date defaults and timed success/history navigation are removed from this route.

The document client disables redirects and implicit connection retries, adds a 75-second call deadline, and retains the existing connect/read/write budgets (20/60/60 seconds). Global timeouts for unrelated APIs were not extended. Response streams are session-guarded and capped at 5 MiB JSON or 10 MiB original content, including missing Content-Length. No service credential or patient JWT is put in a content URL or UI state.

## 8. JWT, logout and account isolation

The existing access-token interceptor and refresh authenticator supply patient JWTs. The new document partition incorporates backend origin/user identity, persistent logout epoch and a hash of the refresh token. Raw credentials are not exposed in UI/cache paths. Decoding a JWT for partitioning is not authentication; Django validates it.

`AuthTokenStore.clear()` creates a new epoch even if the same user immediately logs back in with identical token values. Normal access refresh preserves the epoch and refresh identity. A different account/new login or logout invalidates the captured partition. Optional application-call guard, per-network-exchange guard (including authenticator follow-ups), streamed reads/writes, repository post-response checks, observer-driven cancellation and cleared StateFlow prevent late cross-session publication.

Physical tests proved that switching accounts clears a prepared preview, and that clearing then restoring the **identical old access/refresh pair** still invalidates the old upload via the epoch. Another physical test corrupted only an access-token signature, received real Django 401, refreshed through the actual existing refresh endpoint and completed the same upload without changing its session epoch. No second patient model/account system was added.

New temporary payloads/journals are account/session-scoped and excluded from backup via the no-backup directory; camera temporaries use app-private cache. No global legacy document records are imported or relabeled as the current patient. Existing authentication/session restoration and assessment/draft-PDF account partitioning remain intact.

## 9. Idempotency, outcome recovery and retry limits

Every selection gets one UUID, kept with the exact staged bytes. The journal is marked started and its explicit POST count saved **before** transmission. A lost response therefore cannot manufacture a new key on navigation or app/model recreation.

An ambiguous upload automatically attempts one owner-scoped resolution GET, without automatically posting again. On return/recovery, a known key restores the server document; if not found, only an explicit user retry can resend the same staged file/key. Three explicit POST attempts per operation is the durable cap, read from the journal rather than stale UI state. Existing JWT refresh may replay one HTTP request under the same operation/key. Deleted keys cannot be resurrected, and conflicts are surfaced safely.

An acknowledgment retains the last operation's key/server ID for same-session resumption but removes payload bytes. This is not a document-history replacement. Explicit logout invalidates local staged/recovery state; committed server records remain owned by the original patient for future server history. OS storage loss/corruption is not a promise of recoverable local metadata; server history/reconciliation remains the later recovery surface.

## 10. UI changes and preserved features

The existing Home upload entry, cream/sage background, forest-green typography, serif heading, rounded source/preview cards and native single-photo capture are retained. The files card uses explicit badge line height to show the supported formats/10 MiB label. The header is measured outside the scrolling content so previews cannot scroll over its back control. Actual sampled/oriented image and first-page PDF previews replace raw full-resolution decode/metadata-only PDF selection.

Status cards show genuine received/queued/processing/completed-with-warnings/no-text/failure outcomes. Unknown outcome offers status checking and same-operation recovery, not a new synthetic record. Completed extraction remains unverified. “Done” returns through the existing back callback; there is no automatic jump into the old local clinical viewer/history, no fake clinical table, no new sharing/export/review workflow and no automatic AI/diet/profile update.

Text/voice Dosha, Prakriti/Vikriti/Agni scoring, agentic diet/lifestyle, doctor approval, draft/final PDF behavior, Community Care, directory, dashboard and navigation source are preserved. Focused existing scoring/authentication/draft-PDF/directory regression tests passed. The full backend/AI/voice/device corpus was not rerun or claimed as passed.

## 11. Unit/regression commands and results

Build/test tooling used existing Java 17, Gradle 8.13 wrapper, SDK 36 and cached Android dependencies. All Gradle commands used `--offline`; no package/SDK/library was installed.

Executed from `D:\VedAmrit` (the API value is the fresh sandbox URL, not a live patient service):

```powershell
$phase5Api = (Get-Content build/medical-documents-phase5-8549a9f6cfa2/sandbox.json | ConvertFrom-Json).api_base_url
.\gradlew.bat --offline :app:testDebugUnitTest `
  --tests 'com.example.vedaahar.document.upload.*' `
  --tests 'com.example.vedaahar.MedicalDocumentTest' `
  --tests 'com.example.vedaahar.network.PatientJwtHttpTest' `
  --tests 'com.example.vedaahar.network.PatientSessionTest' `
  --tests 'com.example.vedaahar.auth.*' `
  --tests 'com.example.vedaahar.PrakritiAssessmentEngineTest' `
  --tests 'com.example.vedaahar.VikritiAssessmentEngineTest' `
  --tests 'com.example.vedaahar.AgniAssessmentEngineTest' `
  --tests 'com.example.vedaahar.voice.Phase8ScoringParityTest' `
  --tests 'com.example.vedaahar.agentic.DraftPdfRepositoryTest' `
  --tests 'com.example.vedaahar.care.DoctorDirectoryViewModelTest' `
  :app:assembleDebug :app:assembleDebugAndroidTest `
  '-PmedicalUploadUiTest=true' "-PagenticApiBaseUrl=$phase5Api" '-PagenticApiConnectHost=127.0.0.1'
```

PowerShell property arguments containing dotted host values must be quoted. `--tests` options belong immediately after the test task, before assembly tasks. The command above is the successful final form; full output is `final-build-unit.log`.

| Final unit test group | Passed |
|---|---:|
| New staging/signature/size/cleanup/progress tests | 11 |
| New repository/receipt/recovery/error/status tests | 8 |
| New session/lifecycle/polling/late-response tests | 6 |
| New real MockWebServer multipart/JWT/redirect/response-bound tests | 4 |
| Existing medical-document model/format compatibility | 6 |
| Existing patient JWT HTTP/session partition tests | 11 |
| Existing auth repository/ViewModel tests | 20 |
| Existing Prakriti/Vikriti/Agni scoring tests | 24 |
| Existing voice scoring parity | 2 |
| Existing draft PDF repository gates | 4 |
| Existing doctor directory ViewModel | 7 |
| **Total** | **103 passed, 0 failures, 0 errors, 0 skipped** |

Unit coverage includes unknown/lying sizes, empty/oversize/mislabeled/unsupported files, bounded copying, repeatable source bytes/progress, cleanup, stale UI attempt-count protection, one-shot outcome resolution, same-key manual replay, typed errors, every processing state, status/poll cancellation, terminal stop, account change, same-user epoch change, cancellation and uncooperative late response. Platform preview validation is also exercised by the actual device tests, not misrepresented as a native renderer running inside JVM stubs.

XML and summaries are preserved in `build/medical-documents-phase5-8549a9f6cfa2/unit-results/` and `unit-summary.json`. First selection passed 102 tests; adding restart cleanup coverage produced the final 103. There was no failing unit assertion.

Development/build failures were corrected: an unquoted dotted PowerShell property was split into a Gradle task argument; the first PDF instrumentation fixture incorrectly used `PdfDocument.use` although that class is not Closeable (changed to try/finally close); one combined build attached `--tests` to an assembly task instead of the test task. These attempts did not pass and are not counted as successful builds/tests. Final compilation/assembly and unit results above passed. Existing deprecation/line-ending warnings are not hidden failures.

## 12. APK build results

Both the isolated target/instrumentation builds and a separate **normal debug build** succeeded offline. The normal build command was:

```powershell
.\gradlew.bat --offline :app:assembleDebug '-PmedicalUploadUiTest=false'
```

It completed successfully in 7 seconds and produces application ID **`com.vedamrit`**, preserving the existing configured development URL. It was **built only, never installed over the owner's app**.

Preserved artifacts, relative to `D:\VedAmrit`:

| File | Identity / result |
|---|---|
| `build/medical-documents-phase5-8549a9f6cfa2/vedamrit-phase5-debug.apk` | Normal `com.vedamrit`; 88,240,914 bytes; build successful; not installed. |
| `build/medical-documents-phase5-8549a9f6cfa2/vedamrit-medical-upload-isolated-debug.apk` | `com.vedamrit.medicaluploadtest`; 88,240,958 bytes; final device-tested APK. |
| `build/medical-documents-phase5-8549a9f6cfa2/vedamrit-medical-upload-isolated-tests.apk` | Matching `com.vedamrit.medicaluploadtest.test`; 1,320,450 bytes. |

SHA-256:

```text
normal debug: 59f8a3b0e58127129cd8a947144c0aba26afd0f1fea0f9eea69052d77637b9ba
isolated app: c01495a879cc1e022fae3f1cd50be81fe311afaf1e53c2c94455ec7e2649e2d6
isolated tests: 270e8b521ae53198816c39edaa1003479b626854d7d0bca1aeb61d50a35eadb9
```

The isolated APK points at a **temporary test server now stopped**; rebuild against an approved sandbox URL for another run. Default assembly output now contains the normal app APK, so use the explicitly preserved matched isolated APKs for device testing. Do not install a normal debug build over the owner's app without separate approval. No release/signed-production build or activation was performed.

## 13. Physical OnePlus and real Django evidence

Device: USB serial **`6dea27cd`**, OnePlus **CPH2619**, Android **15 / API 35**. Before first installation neither isolated app nor its runner existed. APK metadata was checked against the exact isolated IDs before installation. Only those newly task-owned packages were installed/updated. The owner confirmed the phone was unlocked when an initial sleep blocked interaction. Tests then used a **test Activity window's KEEP_SCREEN_ON flag**, not changed lock settings or a keyguard bypass.

The final invocation was:

```text
adb -s 6dea27cd reverse tcp:49694 tcp:49694
adb -s 6dea27cd shell am instrument -w -r -e class com.example.vedaahar.document.MedicalDocumentUploadTest,com.example.vedaahar.network.AuthTokenStoreTest com.vedamrit.medicaluploadtest.test/androidx.test.runner.AndroidJUnitRunner
```

Only the sandbox's Django port was forwarded; no OCR port was forwarded to Android. Output ended **`OK (11 tests)`**, elapsed **28.723 s**, comprising **7 new document tests + 4 existing isolated token-store tests**, zero failures/skips in the final completed run. Instrumentation's normal terminal `INSTRUMENTATION_CODE: -1` is not used alone as a pass signal; the completed test result was checked.

Verified physical cases:

1. Existing Home upload component opens the same screen; an unknown-size selection wrapper reads a real content URI, actual PNG preview renders, multipart goes to Django, status reaches `completed_with_warnings`, key resolution finds the same UUID, and downloaded original bytes match exactly. Legacy history preferences remain unchanged.
2. A real two-page native PDF renders page 1 of 2, uploads as a complete original, completes processing with page count 2, and downloads byte-for-byte identical. This is PDF upload support, not a claim that the old multi-page scanner exports correctly.
3. Account switching clears the preview/operation and invalidates the old repository.
4. Same-user clear/re-login with identical tokens clears the preview through a new epoch.
5. A deliberately invalid access signature causes real Django 401 → refresh 200 → same-key upload 202 → terminal result, with epoch unchanged.
6. The existing native-photo target/callback preserves JPEG orientation 6 and removes its owned capture after staging. This uses a generated image in the real capture URI, not a claimed physical camera-shutter/scene test.
7. Corrupt PNG and encrypted PDF are rejected by actual Android preview validation before an upload.

The new `scripts/run_medical_document_android_sandbox.py` created a fresh PostgreSQL cluster with test-only credentials, guarded existing test settings and no live `.env`. Sandbox topology was **Django 127.0.0.1:49694 → private VedOCR :49695**, PostgreSQL **:49693**, database **`test_medical_documents_5a1ed1baacb602a4`**, under `build/medical-documents-pg-d431a850d48e55a7`. It applied only existing migrations to that newly created DB, started separate unchanged Django/worker/OCR processes, and used only synthetic accounts/documents. Internal credentials stayed in process environments, not Android/source/command arguments/configuration files. English Tesseract and existing embedded-PDF extraction actually ran; no OCR mocks were used for these physical successes.

Sandbox startup used the existing backend venv:

```powershell
.\backend\.venv\Scripts\python.exe -B scripts/run_medical_document_android_sandbox.py --artifact-root D:\VedAmrit\build\medical-documents-phase5-8549a9f6cfa2
```

The artifact-root guard requires a task-owned Phase 5 baseline. A later run creates new ports/resources and therefore requires rebuilding the isolated APK with its reported URL. It does not reuse the stopped DB or owner's service. The script's generated `stop.flag` control stopped its owned processes and dropped only its fresh DB.

Earlier device attempts are separate evidence: one was interrupted while the phone slept after two checks passed; a lost USB rule caused six setup failures in a ten-case attempt (four token-store checks passed); a restored-forwarding run passed all ten then-current tests; the later expanded run was interrupted by an ADB transport reset after two cases. These incomplete/failed runs are retained, not counted as the final 11 passes. Restoring the **single owned** forwarding rule and rerunning the final build produced the clean 11-case completion. No authentication/ownership check was bypassed to make tests pass.

Evidence under `build/medical-documents-phase5-8549a9f6cfa2/`: `device-tests.log`, earlier interrupted/forwarding logs, `device-evidence/{selected-png.png,selected-pdf.png,completed-png.png}`, build/unit logs, `sandbox.json`, `sandbox-final.json`, owner package metadata and preservation manifests. Screenshots were visually inspected; they show genuine source preview and unverified status, not a clinical results page.

Cleanup verified: the fresh test DB was dropped, owned PostgreSQL stop exit **0**, all Django/worker/OCR children stopped, generated password/PID files absent, **zero listeners on 49693/49694/49695**, and the task-owned reverse rule removed. The isolated test app is stopped and retained for review. Generated ignored cluster/log/synthetic-storage evidence is retained; no existing patient files were purged. The earlier sandbox also dropped its separate test DB and stopped successfully; its original metadata is preserved as sandbox-first.json and sandbox-first-final.json.

Owner `com.vedamrit` package metadata matches before/after: version **1.0**, `lastUpdateTime=2026-10-31 11:26:35`, `firstInstallTime=2026-10-30 21:08:05`. No command installed over, cleared or uninstalled it, and its private patient data was not inspected/copied as test input. Separate application UIDs provide the test-data boundary.

## 14. Remaining limitations and not-run work

No blocker remains to the scoped Phase 5 implementation and isolated tests. Production activation still requires the existing owner-approved storage/ACL/encryption/retention/account-erasure/backup policy and supported reproducible backend environment. Installed backend Python 3.13/Django 5.1 drift from the declared Python 3.12/newer requirements was not repaired or concealed; nothing was installed. Backend feature and purge defaults were not changed.

- Full extraction/result review, correction provenance/verification and original-results navigation are Phase 6; server history replacement/quarantine is Phase 7. Legacy global local history remains unchanged and must not be treated as the server's authoritative records. New uploads are not inserted there.
- Native camera hardware shutter/permission-dialog/vendor lifecycle coverage, physical rotation/process-kill recovery, diverse cloud/document providers, rare metadata combinations, slow networks and large-device matrices were not exhaustively exercised. The capture URI/callback and JPEG EXIF path were tested; PDF preview is page 1 only. Unavailable provider metadata/IO can still produce a visible safe file error.
- Journals/repeatable files cover normal navigation/model recreation and uncertain receipts; corrupt/lost OS storage and a camera result after process death may require reselecting. Blocking native/provider work may outlive cancellation before its guarded result is discarded. No OS hard decoder sandbox or malware certification is claimed.
- Poll/error/POST budgets are finite and can require explicit user recovery. Transfer percentage means bytes written to a request body, not server durability or OCR completion. A previous server upload remains owned even after local logout state is erased.
- The fresh backend services are stopped; test APK connectivity must be reprovisioned deliberately. No release deployment, real patient corpus, full backend suite, new live AI/RAG run, optional Paddle provisioning, production retention/malware/quota/load/backup/restore validation or automatic sharing/AI consumption was run.

Rollback is to disable server intake/processing as appropriate and keep originals/rows safe, or review only the 19 source/report paths in section 2. Preserve all earlier dirty edits; do not reset/clean the worktree, restore simulated upload success, reverse a live database schema or reinstall/reset the owner's application as a shortcut.

## 15. Phase 6 prerequisites

The tested upload/status/session foundation is ready for **Phase 6 review and explicitly approved isolated development**. Obtain approval before implementing it. Define typed source-grounded result DTOs/UI, original-versus-extraction comparison, missing/partial/no-text states and versioned patient correction/review contracts. Acknowledgment must remain distinct from clinical verification; do not automatically update profile/diet/AI data.

Reprovision an approved disposable API/worker/private storage setup for further device tests, keep the separate test identity and physical-device readiness checks, and retain all auth/scoring/doctor-PDF/community/session regression gates. Resolve production policy/runtime gates before real-patient activation. History, legacy ownership quarantine and sharing remain their later/separately approved scopes.

## 16. Completion checklist and preservation

- [x] Inspect actual Android/backend contracts and preserve the existing Home entry/design.
- [x] Replace simulation/local success with genuine authenticated multipart and server acknowledgment.
- [x] Implement bounded unknown-size validation, repeatable private staging, actual preview and cleanup.
- [x] Report real transfer bytes; distinguish received/queued/processing/terminal states.
- [x] Add durable same-key outcome resolution and finite explicit retry behavior.
- [x] Stop polling/work on lifecycle/session changes and reject stale same-user/account callbacks.
- [x] Preserve native single-photo capture; do not certify the defective multi-page scanner.
- [x] Pass **103 unit/regression + 11 final device tests**, zero failures/errors/skips in final runs.
- [x] Build both isolated and normal debug APKs; install only the newly isolated test identity.
- [x] Verify real OnePlus → Django → VedOCR extraction, exact originals and JWT refresh with synthetics.
- [x] Stop/drop owned test services/database, remove only the owned USB rule, retain safe evidence.
- [x] Preserve owner app and all unrelated source/config/user work; no backend/model/migration/OCR/AI edits.
- [x] Document limitations/production gates and stop before Phase 6.

Final SHA-256 comparison uses the Phase 5 starting tree, not clean Git HEAD: among **656 existing protected VedAmrit files**, only the **four exact files in section 2** changed, with none removed. The **15 added paths** are that section's complete manifest. All **47 VedOCR hashes match**, with no added/removed files. Earlier integration reports, Android navigation/dashboard/history/scanner, Django backend/migrations and AI source retain their starting hashes. This report does not overwrite or attribute prior user work to this phase.
