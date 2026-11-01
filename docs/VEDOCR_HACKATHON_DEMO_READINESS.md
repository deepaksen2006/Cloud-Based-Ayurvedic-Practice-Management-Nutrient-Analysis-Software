# VedAmrit hackathon demo readiness

**DEMO READY — isolated synthetic demonstration only.**

Date: **1 November 2026, Asia/Calcutta**. Evidence timestamps are UTC on 31 October. This implements the requested small results/history demo, not the remainder of the integration roadmap or a production deployment.

## Working features

- Normal patient login, consent/profile onboarding and Home navigation remain in use. No alternate authentication or onboarding bypass was added.
- Home → Upload Your Document → Android's native file picker → real multipart upload to Django → separately running PostgreSQL worker → privately authenticated VedOCR.
- **View OCR results** opens the existing authenticated document-detail API. It shows original filename, actual processing status, supported source fields, lab rows, warnings, extracted text and **“OCR Extracted — Not Medically Verified.”** Pending, failed, absent-text and unavailable-document states do not invent results.
- My Medical Documents now uses Django's patient-scoped list, with filename, server upload date, actual status, pagination and tap-to-open results. It does not adopt or display unowned legacy local documents.
- **View original** retrieves the authenticated original, validates its format/size and renders an in-app image or first PDF page. The temporary downloaded copy is removed after decoding. Original export/sharing was not enabled.
- Session changes clear results, originals and history. Late responses from an old session are discarded. Existing JWT refresh, upload journals, same-key recovery, camera capture and bounded polling remain intact.
- Medical-document routes reserve space for the existing bottom navigation, preventing it from intercepting upload/result/history controls. Results select the Profile tab and use their own Back control.

The actual server contracts remain:

| Operation | Request |
|---|---|
| Upload | `POST /api/medical-documents/`, patient bearer JWT, multipart `file` and `document_type=auto`, UUID `Idempotency-Key`; durable receipt HTTP 202 |
| History | `GET /api/medical-documents/?offset=0&limit=30`, patient bearer JWT; `results` and optional `next_offset` |
| Results | `GET /api/medical-documents/{uuid}/`, same owner JWT; existing `file`, `status`, `extraction`, `warnings`, `verified`, `review_required` |
| Original | `GET /api/medical-documents/{uuid}/content/`, same owner JWT; original PDF/JPEG/PNG bytes |

Android receives no VedOCR service secret and contacts Django only. No Django API, migration, extraction engine, agent, diet, voice or scoring implementation was changed.

## OnePlus validation

Device: **OnePlus CPH2619, Android 15/API 35, serial `6dea27cd`**. Only the existing task-owned identities **`com.vedamrit.medicaluploadtest`** and **`com.vedamrit.medicaluploadtest.test`** were updated. APK metadata was checked before installation.

The full-navigation device test passed, including:

1. Fresh synthetic patient registration and genuine login through the normal Login screen.
2. Normal consent and profile completion using a generated synthetic profile, without setting completion flags.
3. Actual Home card → upload screen → native system file picker selecting a newly generated PDF in Downloads.
4. Real upload receipt, queued/processing response decoding and worker/VedOCR completion.
5. Android results with Avery Example's synthetic source fields, **two returned lab rows**, warnings and raw text. Values were extracted from the generated document, not supplied to the results UI.
6. Authenticated original preview and return to server history; selecting history opens the same result.
7. Normal logout → second patient login → empty history, first patient's filename absent, and first patient's detail request returning **404**.
8. Logout → first patient login → original server history restored.

Final presentation preparation repeated this on the independently running fresh demo server: **`OK (1 test)`, 31.336 seconds**, zero failures/skips. It retained a usable synthetic patient session. The isolated application was then launched normally, exercising existing session restoration.

Current synthetic original: **`DemoSynthetic-Avery-3a6c20f8.pdf`** in the device's Downloads. Current server document: `d3645974-d26c-4764-ac74-388bb88e5b57`, status `completed_with_warnings`, `verified=false`, `review_required=true`. Warnings are expected heuristic output, not simulated failure/success.

Owner app `com.vedamrit` remains version 1.0 with unchanged `lastUpdateTime=2026-10-31 11:26:35` and `firstInstallTime=2026-10-30 21:08:05`. It was not installed over, cleared or uninstalled. No owner patient documents were used.

## Current running demo and startup commands

The presenter server is **already running independently of the tool session**, under a hidden Python supervisor, PID **25688**. It launches unchanged Django, worker and VedOCR code and a newly initialized PostgreSQL cluster. All listeners bind **127.0.0.1**; only Django is forwarded over USB.

| Component | Current private resource |
|---|---|
| Django | `http://127.0.0.1:8766/` |
| PostgreSQL | `127.0.0.1:57642`, fresh database `test_medical_documents_4723259338d64952` |
| VedOCR | `127.0.0.1:57643`, independent environment-generated internal bearer credential |
| Runtime namespace | `D:\VedAmrit\build\vedocr-hackathon-runtime-c0e9454a5504000a` |
| Cluster/private synthetic storage | `D:\VedAmrit\build\medical-documents-pg-c5281dfa9b2b225d` |
| Evidence and matched APKs | `D:\VedAmrit\build\vedocr-hackathon-936bd9849561` |

The supervisor has a **four-hour lifetime**, approximately until **07:33 IST on 1 November**. Keep the PC awake and the USB connection available. Do not run a second server on port 8766 while it is active.

To use the current prepared demo, run:

```powershell
Set-Location D:\VedAmrit
$adb = 'C:\Users\Care\AppData\Local\Android\Sdk\platform-tools\adb.exe'
& $adb -s 6dea27cd reverse tcp:8766 tcp:8766
& $adb -s 6dea27cd shell am start -n com.vedamrit.medicaluploadtest/com.example.vedaahar.MainActivity
```

Generated **disposable** Patient A/B login details are in `build\vedocr-hackathon-936bd9849561\demo-login.txt`, which Git ignores. Patient A has the demonstrated history and completed onboarding; Patient B has empty history. No credentials are included in this report. The new-runtime launcher also creates its own separate fresh synthetic account; prefer Patient A from the evidence file for the current presentation.

If the services have stopped, this exact command creates **new** disposable resources and starts PostgreSQL, applies existing migrations only to its new database, then starts VedOCR, Django and the separate worker:

```powershell
Set-Location D:\VedAmrit
.\backend\.venv\Scripts\python.exe -B .\scripts\run_medical_document_android_sandbox.py --new-demo --api-port 8766
```

Keep that console open. Wait for JSON containing `"ready": true`. The printed `artifact_root` contains `sandbox.json`, a generated `demo-login.txt` and `DemoSynthetic-Avery.png`. Register/login and complete normal consent/profile screens once, or use that generated account. Recreate the USB rule and launch the isolated app with the commands above. A fresh database intentionally has no earlier demo accounts/history; do not try to reconnect an old disposable database. The existing synthetic PDF in device Downloads can be uploaded again. The new PNG can also be copied to Downloads under a new unique filename.

To stop the **current** owned demo deliberately after presentation:

```powershell
New-Item -ItemType File -Path 'D:\VedAmrit\build\vedocr-hackathon-runtime-c0e9454a5504000a\stop.flag'
```

The supervisor stops its children, drops only its fresh synthetic database and stops its own PostgreSQL cluster. It retains ignored evidence/synthetic files. For a later launch, use the new runtime's own `stop.flag`, not a shared PostgreSQL service or a broad process-kill command.

## APK build and test commands

The matched APKs are preserved independently of Gradle's changing output directory:

- `build/vedocr-hackathon-936bd9849561/apk/vedamrit-medical-demo-debug.apk` — isolated application, SHA-256 `ad4f0acef1b687ceedd55d9bc3a0943f1e73f5c6ba39a81ed487835154be3b3e`.
- `build/vedocr-hackathon-936bd9849561/apk/vedamrit-medical-demo-tests.apk` — isolated runner, SHA-256 `3e2820cc55befc6a592ecc61917a270441606a175a573bfb57f3ba20ed204da1`.

**Debug application and instrumentation assembly passed.** No release/production build or owner-app installation was performed. To rebuild the isolated pair:

```powershell
.\gradlew.bat --offline :app:assembleDebug :app:assembleDebugAndroidTest '-PmedicalUploadUiTest=true' '-PagenticApiBaseUrl=http://127.0.0.1:8766/' '-PagenticApiConnectHost=127.0.0.1'
```

Executed JVM commands:

```powershell
# Initial results mapper selection: 7 passed before history implementation.
.\gradlew.bat --offline :app:testDebugUnitTest --tests 'com.example.vedaahar.document.upload.OCRDisplayTest' '-PmedicalUploadUiTest=true' '-PagenticApiBaseUrl=http://127.0.0.1:8766/' '-PagenticApiConnectHost=127.0.0.1'

# Document selection after results/history/session/original coverage: 44 passed.
.\gradlew.bat --offline :app:testDebugUnitTest --tests 'com.example.vedaahar.document.upload.*' '-PmedicalUploadUiTest=true' '-PagenticApiBaseUrl=http://127.0.0.1:8766/' '-PagenticApiConnectHost=127.0.0.1'

# Complete final debug JVM suite, including the later null-extraction regression.
.\gradlew.bat --offline :app:testDebugUnitTest '-PmedicalUploadUiTest=true' '-PagenticApiBaseUrl=http://127.0.0.1:8766/' '-PagenticApiConnectHost=127.0.0.1'
```

Executed physical-device selections, using `$adb` defined above and the approved disposable server only:

```powershell
& $adb -s 6dea27cd shell am instrument -w -r -e class com.example.vedaahar.document.MedicalDocumentUploadTest,com.example.vedaahar.network.AuthTokenStoreTest com.vedamrit.medicaluploadtest.test/androidx.test.runner.AndroidJUnitRunner
& $adb -s 6dea27cd shell am instrument -w -r -e class com.example.vedaahar.document.HackathonDocumentDemoTest com.vedamrit.medicaluploadtest.test/androidx.test.runner.AndroidJUnitRunner
```

| Final verification | Result |
|---|---|
| Complete debug JVM suite | **335 passed, 0 failed/errors/skipped**; JUnit XML totals checked |
| Existing Phase 5 physical upload/token selection | **11 passed**, 24.953 s; real PNG, full two-page PDF/original bytes, JWT refresh, capture orientation, corrupted input and session boundaries |
| New full-navigation physical demo | **1 passed**, 34.462 s; repeated on final independent runtime: **1 passed**, 31.336 s |
| Fresh `--new-demo --api-port 8767` startup rehearsal | Passed: generated registration/login, real printed PNG OCR, owner original byte equality, anonymous and wrong-service-secret readiness both **401** |
| Health and authentication probes | Django anonymous document list **401**; VedOCR `/health` **200**, anonymous `/ready` **401**; positive private readiness and real worker OCR succeeded |
| Fresh-resource shutdown rehearsal | Owned children stopped, only fresh database dropped, PostgreSQL stop exit **0** |
| Debug APKs | Both assembled successfully and installed only under isolated identities |
| Current running stack | Fresh PostgreSQL, Django, worker and VedOCR active; OnePlus real HTTP flow passed |

These are **12 distinct final device cases**, not an inflated count including repeated runs. Earlier selection passes are subsets of the final JVM suite.

### Failures found and resolved during this task

- The new `JsonObject?` DTO initially rejected valid JSON `extraction: null` on queued receipts. A focused test reproduced `JsonSyntaxException`; using `JsonElement?` and checking object type before display fixed it. The regression now passes and real queued uploads work.
- The full app's existing bottom bar intercepted an upload tap. Medical-document destinations now reserve its actual 76 dp height. The full-device run verifies the fix.
- Initial device attempts used the older Home component's label; tests now use the actual current Home card. A later logout test tap landed on the existing dashboard's overlaid Consult tab; the test now scrolls the profile to its true end before tapping Logout, as a user can do. No unrelated screen was redesigned.
- One initial test fixture omitted the original response's `Content-Type` header; it was corrected. An instrumentation compilation attempt used `PdfDocument.use`, unsupported by the Android stub; the test now closes it in `finally`.
- The first new-launcher rehearsal sent `email` rather than the existing auth contract's `identifier`, producing HTTP 400. This was fixed; its fresh database/children were cleaned up, and the corrected startup/login/OCR rehearsal passed.

Failed/interrupted attempts remain in the ignored evidence directory and are not represented as passes. **No final executed test remains failing.**

**Not run:** full Django/VedOCR regression suites in this task, release/production activation, real-patient testing, live agent/diet generation, optional PaddleOCR provisioning, physical camera-shutter/scene capture, scanner migration, load/retention/backup certification. Existing backend/OCR tests and prior phase outcomes are historical evidence, not counted as newly executed tests here.

## Runtime and security boundaries

Verified installed runtime: Django venv **Python 3.13.14, Django 5.1.4, DRF 3.15.2, httpx 0.28.1, Pillow 11.0.0, psycopg2-binary 2.9.10**; VedOCR venv **Python 3.11.9**; **Tesseract 5.5.3**, language data **eng/osd**; Java **17.0.20.1**, cached Gradle/Android dependencies. English printed OCR and embedded PDF extraction ran. Paddle remains disabled. No package was installed or upgraded.

Existing JWT/patient eligibility rules are retained. Staff, superuser and doctor-profile accounts remain excluded. Uploads retain PDF/JPEG/PNG, 10 MiB and existing validation limits. Backend intake/OCR are enabled only by the guarded disposable settings used by this launcher; production defaults and local environment files were not changed. Service credentials stay in process environments, never Android, source, command arguments or this report. Generated synthetic patient passwords live only in ignored demo output. Nothing was staged or committed.

No existing database was migrated or modified. The completed first sandbox and startup rehearsals stopped/dropped only their own newly created databases. The final demonstration database is intentionally left running for presentation. No firewall/public binding/deployment was added.

## Deferred features and limitations

- This is the minimum results/history demo. Patient corrections, formal review/acknowledgment, clinical verification and original-versus-extraction editing remain deferred. OCR never updates a health profile, diet, assessment or agent input automatically.
- Extraction is heuristic; absent fields remain absent and warnings remain visible. The pipe-delimited synthetic PDF produced two lab rows; other layouts can yield raw text without structured rows. No OCR engine change was made to improve the demo.
- Raw text display is capped at 24,000 characters with an explicit notice, lab display at 100 returned rows, other quoted JSON sections at 12,000 characters each. Full data remains on the existing authenticated server API. Original PDF preview shows page 1; originals retain all pages.
- History refreshes on entry/manual refresh and supports Load more; it does not continuously poll all rows. Results poll queued/processing records for a finite budget and provide Refresh status. Existing upload recovery remains explicit and bounded.
- Demo resources are disposable, USB-dependent and time-limited. USB reconnection can remove `adb reverse`; rerun the one owned 8766 forwarding command. Reboot/service expiry requires fresh provisioning and fresh synthetic login/upload.
- The existing Profile screen may require scrolling to its actual bottom to expose Logout above its tab bar. Use that ordinary scroll during account-switch demonstrations.
- Legacy local files remain untouched and excluded. Advanced scanners, migrations, sharing, production retention/private-storage approval and production activation remain gated. Existing authorization for patient-only eligibility and disposable testing was retained; no new production decision was assumed.

## Presentation and backup procedure

1. Use the **isolated** application launched by the exact component command, with Patient A from the ignored demo login file. Home has **Upload Your Document**; Profile has **My Medical Documents**.
2. Select the named synthetic PDF from Downloads, upload, then open View OCR results. Show actual status, the unverified badge, extracted details/labs, warnings and source text. View original retrieves from Django. Return to Profile → My Medical Documents to demonstrate persistence.
3. For account isolation, scroll Profile fully down, Logout, log in as Patient B and open history. It is empty. Return to Patient A for the prepared record.
4. If a new upload is slow, show the **already processed real server record** in Patient A's history and explain the pending new job. Do not label queued work complete.
5. If USB forwarding is lost, restore only `tcp:8766` and retry Refresh. Do not forward VedOCR to Android or enable a public listener.
6. If the live stack cannot be recovered promptly, use `build/vedocr-hackathon-936bd9849561/device-evidence/01-home.png` through `09-restored-history.png` and `extraction-synthetic.json` as **recorded evidence of the executed synthetic flow**, clearly identifying it as recorded, not live. The lab/results/history/empty-second-account screenshots were visually inspected. Restart fresh resources later with the command above.

## Exact source/report files changed

Changes are relative to the task's captured dirty working tree, not Git HEAD. Earlier user/integration changes are preserved.

Modified existing files:

1. `app/src/main/java/com/example/vedaahar/AppNavigation.kt`
2. `app/src/main/java/com/example/vedaahar/document/ui/MyMedicalDocumentsScreen.kt` — retain the old implementation under `LegacyMyMedicalDocumentsScreen`; active entry is the new server wrapper.
3. `app/src/main/java/com/example/vedaahar/document/ui/UploadMedicalDocumentScreen.kt`
4. `app/src/main/java/com/example/vedaahar/document/upload/MedicalDocumentApi.kt`
5. `app/src/main/java/com/example/vedaahar/document/upload/MedicalDocumentRepository.kt`
6. `app/src/test/java/com/example/vedaahar/document/upload/DocumentUploadTestFixtures.kt`
7. `scripts/run_medical_document_android_sandbox.py`

Added files:

8. `app/src/main/java/com/example/vedaahar/document/ui/MedicalDocumentResultsScreen.kt`
9. `app/src/main/java/com/example/vedaahar/document/ui/ServerMedicalDocumentsScreen.kt`
10. `app/src/main/java/com/example/vedaahar/document/upload/MedicalDocumentResults.kt`
11. `app/src/main/java/com/example/vedaahar/document/upload/MedicalDocumentHistory.kt`
12. `app/src/test/java/com/example/vedaahar/document/upload/OCRDisplayTest.kt`
13. `app/src/test/java/com/example/vedaahar/document/upload/DocumentResultsHistoryTest.kt`
14. `app/src/androidTest/java/com/example/vedaahar/document/HackathonDocumentDemoTest.kt`
15. `docs/VEDOCR_HACKATHON_DEMO_READINESS.md`

Generated ignored artifacts: task baseline/status/hash manifests, build/test/startup logs, matched APKs, synthetic credentials/documents and app-only screenshots under `build/vedocr-hackathon-936bd9849561`; owned runtime namespaces and fresh PostgreSQL/private synthetic storage under `build/vedocr-hackathon-runtime-*` and `build/medical-documents-pg-*`. The test added only newly named synthetic PDFs to device Downloads. These are not source changes or existing patient documents.

Preservation verification: among **671 pre-existing protected VedAmrit files**, only the seven modified paths above changed, none were removed. **All 47 pre-existing VedOCR files match** their starting SHA-256 hashes. Existing backend source/migrations, prior reports/plan, authentication implementation, scoring, voice, diet/agent systems, doctor workflow/PDF and Community Care source remain at their task-start hashes. No files were reset, cleaned or committed. Work stops at this hackathon scope.
