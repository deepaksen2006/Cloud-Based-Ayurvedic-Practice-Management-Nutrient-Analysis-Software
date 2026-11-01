# VedAmrit + VedOCR — Phase 1 Readiness Decisions and Controlled Baseline

**Result: PHASE 1 COMPLETE — the requested audit, controlled baseline and readiness report are complete.**

**Date:** 31 October 2026, Asia/Calcutta (UTC+05:30).  
**Scope:** Phase 1 only. Phase 2 has not started.  
**Authority:** The user's Phase 1 execution request authorizes the audit and this report; it supersedes the earlier plan's planning-only output restriction for this task.  
**Reference:** [VEDOCR_INTEGRATION_PLAN.md](VEDOCR_INTEGRATION_PLAN.md), all 25 sections reviewed, with particular attention to sections 1–6, 17, 19, 20, 23 and 24.

Completion means that the current working trees, available tooling, safe executable tests, architecture defaults and unresolved decisions have been recorded. It does **not** mean the integration is implemented, every regression has passed, the backend environment is reproducible, or patient-data operations are authorized. The existing OCR baseline is red: one assertion failure and one error. Policy/resource sign-offs below remain open and must not be represented as approved.

**Phase 2 disposition:** The English-Tesseract OCR environment is sufficient to propose an OCR-only Phase 2 work package without first provisioning a patient database. Phase 2 is **ready for explicit owner approval with a known failing baseline**, not automatically authorized or implementation-ready for all later phases. Dependency installation requires a separate request before execution. Backend Python alignment, patient eligibility, private storage and dedicated PostgreSQL test resources remain gates for subsequent Django work.

## 1. Verified architecture

### Audit method and limits

Both local repositories were inspected directly; no GitHub clone or substitute was used. Source discovery excluded Git internals, virtual-environment package trees, caches and generated build output. Virtual-environment interpreter configuration and installed distribution metadata were examined specifically for environment readiness. Existing historical output files were not counted as new test evidence.

No applicable `AGENTS.md` was found in the searched project trees and checked ancestor directories. No real medical-document contents were used. Live `.env`/`local.properties` values were not printed or overwritten; their contents were fingerprinted for preservation only. All architecture facts below are source verification unless explicitly described as an executed check/test. The original integration plan was not edited.

Path abbreviations used in this report:

- **A/** = `D:\VedAmrit\app\src\main\java\com\example\vedaahar\`.
- **B/** = `D:\VedAmrit\backend\`.
- **O/** = `C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr\`.

### Android: existing Home -> Upload -> History

| Verified source | Current implementation |
|---|---|
| `A/PatientDashboardScreen.kt:335` | Home `UploadDocumentCard` invokes `onUploadDocumentClick`. The same feature is also reachable from profile navigation. |
| `A/AppNavigation.kt:646`, `:666`, `:700`, `:736` | Existing `upload_medical_document` and `my_medical_documents` destinations, including optional local `docId`, remain connected. Upload success currently navigates to history. |
| `A/document/ui/UploadMedicalDocumentScreen.kt:263` | State is held in Compose `remember`; OpenDocument selects PDF/JPEG/PNG; native TakePicture captures a single photo using a FileProvider cache URI. Images are previewed; PDFs have a file/type summary rather than actual PDF-page rendering. |
| Same file, `uploadSelectedDocument` | Delays drive progress, then `MedicalDocumentStore.addDocument` saves locally. There is no multipart network request or OCR call. Page count is hardcoded to 1. File bytes are read into memory; validation uses MIME/extension and a 10 MiB byte limit rather than robust content parsing. |
| `A/document/MedicalDocumentStore.kt` | SharedPreferences `vedamrit_medical_documents/documents_list`; local originals under app-private `filesDir/medical_documents`; generated UUIDs; seeded fictional entries; local rename/delete. The list is not partitioned by authenticated patient. A failed byte write can be swallowed while metadata is saved. |
| `A/document/ui/MyMedicalDocumentsScreen.kt` | Reads that global store; filters/sorts/searches local metadata. `ClinicalDocumentSheet` is a simulated clinical report with fixed demographics, values and verification/accreditation claims, not rendering of the actual saved file. Download is a toast; sharing appends local descriptive text rather than creating access controls. |
| `A/document/ui/MedicalDocumentScanner.kt` | Separate TakePicturePreview-based modal with page thumbnails. Export compresses only the first captured bitmap into JPEG despite reporting the total captured count; a sample bitmap fallback exists. The active upload screen uses native photo capture and does not call this modal. |
| `A/network/ApiClient.kt`, `AuthInterceptor.kt`, `TokenRefreshAuthenticator.kt` | Retrofit/OkHttp bearer authentication, expected-patient partition and refresh-session tags already exist. General authenticated read timeout is 60 s, AgenticApi 180 s, VoiceGatewayApi has a separate 40 s total timeout. Do not globally raise timeouts for OCR. |
| `A/network/PatientSession.kt`, `AuthTokenStore.kt`, `A/auth/AuthRepository.kt` | Existing patient key combines API origin and JWT user ID for local partitioning; it is not server authorization. Token changes can be observed; logout clears tokens. Current global medical documents are outside those patient partitions. |

**Conclusion:** Preserve the existing entry point/picker/native single-photo path. The feature needs a genuine backend, patient-scoped history/cache and real original/results viewing in later phases. No Android behavior was changed in Phase 1.

### Django: authentication, patient identity, storage and database

| Verified source | Current implementation |
|---|---|
| `B/vedaahar_backend/settings.py` | Installed application packages are authentication, doctors, consultations, dietplans, agentic_reports, community_care and voice_gateway, in addition to Django/DRF. There is no medical_documents app or document-processing queue. |
| `B/apps/authentication/{urls,views,serializers}.py` | Patient register/login use existing Django AUTH_USER_MODEL and return access/refresh tokens plus user identity. URLs are `/api/auth/register/`, `/api/auth/login/`, `/api/auth/token/refresh/`. No new patient account system is needed. |
| `B/vedaahar_backend/settings.py:105` | Default authentication is SimpleJWT JWTAuthentication; default permission is IsAuthenticated. Access/refresh lifetimes in source are 8 hours/14 days. Being authenticated does not itself define patient/doctor/staff eligibility for the future document API. |
| `B/apps/agentic_reports/models.py` | PatientProfile has a OneToOne user relationship; assessments, runs and wellness plans use existing user identity. DoctorAssignment/DoctorReview/FinalReport belong to the assessment/report workflow. They are not uploaded patient-document storage. |
| `B/apps/agentic_reports/views.py` | Patient queries filter request.user; doctor access requires verified assigned doctor checks. Final-report access checks APPROVED; draft PDF has separate development/eligibility gates. Preserve those gates. |
| `B/vedaahar_backend/settings.py:62` | PostgreSQL is the source default using POSTGRES_* environment settings; `DJANGO_DATABASE_ENGINE=sqlite` is an alternate path. Actual live database name, users, records and applied migrations were not queried. |
| `B/vedaahar_backend/settings.py:98`, `urls.py` | MEDIA_ROOT points to `backend/media`; DEBUG URL configuration serves media. Future private patient originals must be outside this served tree and accessed through owner authorization. |
| `B/apps/doctors/{models,serializers}.py` | Existing FileField/ImageField uploads are doctor degree certificates/profile images, not patient medical reports. |
| `B/apps/agentic_reports/migrations/` | Existing 0001–0003 migration source covers assessments/plans/reviews, PatientProfile and DoctorAssignment; none establishes a patient document model. Applied state was not checked or changed. |
| `B/apps/voice_gateway/{client,views}.py` | Existing fixed-target private-service client and safety checks are useful patterns. Its raw audio protocol and workflow remain separate from future multipart OCR forwarding. |

No patient medical-document upload/list/content/retry/review/delete API or uploaded-document summarization workflow was found in the searched Django/agent source. Reference-PDF RAG ingestion and assessment summaries are different responsibilities. `B/vedaahar_backend/medical_document_test_settings.py` and `B/apps/medical_documents/` do not yet exist.

### VedOCR: actual local endpoints and processing

| Endpoint verified in `O/main.py` and `O/routers/ocr.py` | Current behavior |
|---|---|
| `GET /` | Running message/docs link. |
| `GET /health` | Constant `{"status":"healthy"}`; no OCR-engine readiness check. |
| `POST /api/v1/ocr` | Single multipart `file`, form `document_type=auto` default; returns structured OCRResponse after processing completes. Recommended later private integration target. |
| `POST /api/v1/ocr/pdf` | Same input, derived extraction PDF; not the original and not a doctor-approved wellness report. |
| `POST /api/v1/ocr/batch` | Repeated files, document_type, sort_by and asc/desc order; sequential extraction and sorted JSON. |
| `POST /api/v1/ocr/batch/pdf-zip` | ZIP with originals, per-file extraction JSON and all_results.json. Despite route name, the active archive does not generate one new extraction PDF per input. |

No service authentication, durable jobs or patient ownership are implemented in these endpoints. The upload suffix allowlist is PDF/JPG/JPEG/PNG. Document types in source include auto, lab_report, medical_report, prescription, discharge_summary, admission_record, radiology_report, medical_bill, medical_certificate and unknown. The current config defaults are 20 MiB and 100 PDF pages, which differ from the approved product starting limit of 10 MiB.

Actual pipeline, rechecked in active local modules:

1. `O/services/document_loader.py` uses PyMuPDF for PDF bytes and PIL for images. Image-free text pages use embedded text; pages containing any images are rendered at 3x even if searchable text exists. Scanned/blank pages are rasterized. Pages are collected in memory before processing.
2. `O/services/image_preprocessor.py` performs EXIF orientation, grayscale/autocontrast/sharpening and a max-side resize after loading.
3. `O/services/printed_ocr.py` imports pytesseract and hardcodes `C:\Program Files\Tesseract-OCR\tesseract.exe`. It tries English Tesseract variants/segmentation modes, optional PaddleOCR fallback for weak text and additional lab-table cell recognition. Individual calls have timeouts, but the document lacks an enforced total deadline.
4. `O/services/ocr_service.py` processes pages sequentially, combines raw text, runs metadata extraction, falls back to field extraction and extracts optional medical sections. The router adds further lab/section fallbacks.
5. `O/services/{metadata_extractor,field_extractor,lab_results_extractor,medical_extractor,name_corrector}.py` provide heuristic metadata/dates, lab rows, clinical sections, medications, vitals and diagnostics. Name normalization and lab-unit derivation are not verification.
6. `O/schemas.py` declares fields, timeline, labs, medications, dictionaries for additional sections, pages, raw_text and warnings. Router filtering removes some schema-declared metadata such as patient_id/pathologist_name. Field-level confidence/bounding boxes are not a supported contract. Original date text is removed by the effective public pipeline.
7. Outputs are `review_required=true`, `verified=false`. Empty text/partial page failures may still return HTTP 200 with warnings. Do not equate HTTP success with accurate/complete extraction.

`O/requirements.txt` remains unpinned and omits unconditional pytesseract/ReportLab imports. Those packages happen to be installed in the current OCR environment; that does not make a fresh install reproducible. PaddleOCR/PaddlePaddle and pytest are absent from that environment. The async routes directly call blocking extraction. Authentication, resource bounds, readiness, reproducible dependencies and fresh API/accuracy/latency validation remain Phase 2 work, not changes made here.

### Differences from the earlier planning audit

The principal architecture findings remain current. Phase 1 adds actual tooling/package information and executed tests: English Tesseract is executable with eng language data; required OCR distribution metadata is present locally despite incomplete requirements; Paddle/pytest are absent; backend Python/package versions differ from declared support; the two previously suspected OCR test mismatches are now reproduced. No claim is made that FastAPI startup, OCR image/PDF processing or end-to-end integration has passed.

## 2. Git/worktree baseline

Both repositories were checked before tests, without reset, checkout, clean, stash, commit, index staging or migration commands.

Exact inspection commands:

```powershell
git -C 'D:\VedAmrit' rev-parse HEAD
git -C 'D:\VedAmrit' branch --show-current
git -C 'D:\VedAmrit' status --porcelain=v1 -uall
git -C 'C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr' rev-parse HEAD
git -C 'C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr' branch --show-current
git -C 'C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr' status --porcelain=v1 -uall
```

| Repository | HEAD | Branch | Starting worktree |
|---|---|---|---|
| VedAmrit | `e3a55d52800a0ad471dcbf03cc4fd57e80ee6773` | `agentic-ai-integration` | 32 tracked files modified, 579 untracked files; no staged changes shown. |
| VedOCR | `33c696c79590d0d2609986fc279d69683496e44c` | `main` | No tracked modifications; one untracked file, `project_structure.txt`. |

VedAmrit starting untracked-file counts: app 63, backend 42, docs 29, output 396, scripts 34, tmp 15. These are user work/evidence, not files created by this phase. Untracked work includes booking, onboarding, voice, hospital finder/directory, tests, scripts, documentation and generated evidence. The original integration plan was already untracked. None was adopted, removed or reset.

All 32 pre-existing tracked modifications, relative to D:\VedAmrit:

```text
.gitignore
app/build.gradle.kts
app/src/androidTest/java/com/example/vedaahar/care/CommunityCareScreenTest.kt
app/src/androidTest/java/com/example/vedaahar/care/DoctorDirectoryScreenTest.kt
app/src/androidTest/java/com/example/vedaahar/care/LiveCareMapTest.kt
app/src/androidTest/java/com/example/vedaahar/care/VerifiedHospitalFixtureMapTest.kt
app/src/main/AndroidManifest.xml
app/src/main/java/com/example/vedaahar/AppNavigation.kt
app/src/main/java/com/example/vedaahar/CommunityCareScreen.kt
app/src/main/java/com/example/vedaahar/DietAssessmentScreen.kt
app/src/main/java/com/example/vedaahar/PatientDashboardScreen.kt
app/src/main/java/com/example/vedaahar/VedamritBottomBar.kt
app/src/main/java/com/example/vedaahar/agentic/AgenticPlanRequestMapper.kt
app/src/main/java/com/example/vedaahar/assessment/AssessmentDraftStore.kt
app/src/main/java/com/example/vedaahar/care/DoctorDirectoryScreen.kt
app/src/main/java/com/example/vedaahar/network/ApiClient.kt
app/src/main/java/com/example/vedaahar/network/AuthTokenStore.kt
app/src/main/java/com/example/vedaahar/network/CareDirectoryApi.kt
app/src/main/java/com/example/vedaahar/profile/PatientProfileRepository.kt
backend/.env.example
backend/agent_engine/contracts.py
backend/apps/agentic_reports/generation.py
backend/apps/agentic_reports/serializers.py
backend/apps/community_care/models.py
backend/apps/community_care/services.py
backend/apps/community_care/urls.py
backend/apps/consultations/models.py
backend/requirements.txt
backend/vedaahar_backend/settings.py
backend/vedaahar_backend/urls.py
gradle/libs.versions.toml
project_structure.txt
```

### Preservation fingerprints

Before test execution, SHA-256 fingerprints were taken of existing tracked and nonignored untracked files, excluding generated `output/`, `tmp/`, top-level data, build/cache/venv paths and this new report. Relative paths and per-file hashes were sorted and combined into one digest per repository. This is preservation evidence for the selected files, not a security attestation of excluded directories.

| Repository | Fingerprinted files | Baseline aggregate SHA-256 |
|---|---:|---|
| VedAmrit | 621 | `7CB192CF460E950C479B5807C63FFF1945F298DB77405C0FBCC508907041DF26` |
| VedOCR | 40 | `2E07ED0746075C6F5682F609544A333E6B9BCF87D1B3CBA8FCF6DBD837BF402B` |

The existing backend `.env` and root `local.properties` were separately fingerprinted without publishing their contents; no root VedOCR `.env` was present in the checked location. Final comparison is recorded in section 10. Existing ignored databases were not opened, migrated, replaced or used by tests.

## 3. Environment readiness

### Tool inventory — executed, read-only checks

| Area | Observed environment | Readiness conclusion |
|---|---|---|
| Registered Python | `py --list-paths`: 3.14 at C:\Python314; 3.13 via WindowsApps; 3.11 under Local\Programs\Python\Python311. Default python is 3.14. | Do not use default python blindly. No Python 3.12 was listed or found in checked common 3.12 locations. This is not a full-machine search for unregistered installations. |
| Backend `.venv` | Python 3.13.14; Django 5.1.4, DRF 3.15.2, SimpleJWT 5.3.1, psycopg2-binary 2.9.10, pytest 9.1.1, ReportLab 5.0.1, httpx 0.28.1. | Selected safe tests ran here; this is not the declared supported/reproducible deployment environment. |
| Backend `.venv313` | Python 3.13.14; same Django/DRF/JWT/psycopg versions; some other packages differ. Its pyvenv.cfg still references the old Desktop project path. | Discovered, not rebuilt/repaired; not used for the baseline. |
| Declared backend | Root `.python-version` and requirements specify Python 3.12; requirements pin Django 5.2.18, DRF 3.18.3, SimpleJWT 5.5.1, psycopg2-binary 2.9.13. | Version drift is a readiness issue before backend integration/deployment. Do not silently declare 3.13 supported from a partial test pass. |
| OCR `.venv` | Python 3.11.9; FastAPI 0.162.0, Uvicorn 0.54.0, Pydantic 2.14.2, python-multipart 0.0.32, python-dotenv 1.2.4, PyMuPDF 2.0, Pillow 13.0.0, OpenCV 5.0.0.93, NumPy 2.4.6, pytesseract 0.3.13, ReportLab 5.1.0. | Distribution metadata present; fresh-install reproducibility and actual full application startup remain untested. |
| Optional OCR/test packages | PaddleOCR and PaddlePaddle absent; pytest absent in OCR venv. | English Tesseract-only starting profile is appropriate; no installation was attempted. Existing plain test functions were executed via unittest instead of changing dependencies. |
| Java | Default JAVA_HOME: Microsoft OpenJDK 17.0.20.1. Android Studio1 JBR: OpenJDK 21.0.8. | JBR 21 selected only within the Gradle command process. Persistent JAVA_HOME was not changed. |
| Gradle/Android | Wrapper 8.13 present/cached; `--offline --version` succeeded with JBR 21. AGP 8.13.2, Kotlin plugin 2.3.0 in version catalog. SDK/platform-tools at standard user path; SDK usable by the offline unit-test build. | Gradle JVM tests runnable without downloads or device installation. ANDROID_HOME/ANDROID_SDK_ROOT unset in the inspected shell; local configuration remained intact. |
| PostgreSQL | `C:\Program Files\PostgreSQL\18\bin\psql.exe --version`: 18.6. Windows service postgresql-x64-18 running; port 5432 listening on IPv4/IPv6. | Server/tool presence only. No database login/query, ownership check, test database creation or record operation was performed. This existing listener is not an approved disposable OCR database. |
| Tesseract | `C:\Program Files\Tesseract-OCR\tesseract.exe --version`: 5.5.3.20260724. `--list-langs`: eng and osd. | Binary and English language data available. No report/image OCR benchmark or quality claim made. |
| Local service ports | No 8000/8001 listener returned at initial check; existing 5432 listener left alone. | Django/OCR local addresses remain proposed. No application server was started for this phase. |
| New integration resources | Proposed backend `.venv-ocr-integration`, OCR `.venv-integration`, document app and medical_document_test_settings module absent. | Nothing provisioned; no database/storage resource approved or silently created. |

Installed package versions were obtained with `importlib.metadata.version`, not by importing Paddle/model pipelines or installing anything. `pip check` succeeded for both the selected backend venv and OCR venv: **No broken requirements found.** This checks installed dependency metadata, not conformity with the project's requirements file, Python support, OCR execution or clinical accuracy.

Exact primary tool/dependency checks executed:

```powershell
py --list-paths
java -version
& 'C:\Program Files\Android\Android Studio1\jbr\bin\java.exe' -version
& 'C:\Program Files\PostgreSQL\18\bin\psql.exe' --version
& 'C:\Program Files\Tesseract-OCR\tesseract.exe' --version
& 'C:\Program Files\Tesseract-OCR\tesseract.exe' --list-langs
Get-Service -Name '*postgres*'
Get-NetTCPConnection -State Listen -LocalPort 5432,8000,8001 -ErrorAction SilentlyContinue
```

From D:\VedAmrit, with command-local JAVA_HOME/PATH set to Android Studio1 JBR:

```powershell
.\gradlew.bat --offline --no-daemon --version
```

From each corresponding project root:

```powershell
# D:\VedAmrit\backend
.\.venv\Scripts\python.exe -B -m pip --disable-pip-version-check check
# C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr
.\.venv\Scripts\python.exe -B -m pip --disable-pip-version-check check
```

All subprocess environment overrides were temporary to those commands. No venv was created/replaced and no pip install/uninstall/upgrade was run.

## 4. Existing test results with exact commands

### Safety criteria applied

- Tests were source-inspected before execution. Python bytecode writes were disabled using `-B`/PYTHONDONTWRITEBYTECODE. No new test source was written.
- Android execution was **local JVM tests only**, offline, with forced task rerun. It used synthetic/mocked dependencies and local MockWebServer fixtures; it did not install/run the Android application or contact the owner's Django account.
- Django execution selected only an existing SimpleTestCase class and the existing `scripts/voice_gateway_test_settings.py`: it asserts `VEDAMRIT_SKIP_ENV_FILE=1`, overrides the database to in-memory SQLite and uses synthetic settings. Runner output explicitly confirms **Skipping setup of unused database(s): default**. No database was created or migrated, including an in-memory test database.
- ORM TestCase/APITestCase suites were deliberately not selected. Booking test settings require a dedicated integration cluster and were not treated as approved OCR resources.
- Agent-engine tests use synthetic state and existing mocked retrieval; report-security rendering uses its own temporary synthetic PDF output. No real retrieval/model downloads, patient records or database are required by these selected tests.
- VedOCR's two tests are plain zero-argument functions with assertions and no pytest fixtures. A standard-library unittest FunctionTestCase wrapper ran the existing functions unchanged under the existing OCR Python 3.11 environment. This is not a pytest run and does not add tests or repair behavior.

### Results summary

| Test execution | Passed | Assertion failures | Errors | Runner-skipped tests | Result |
|---|---:|---:|---:|---:|---|
| Android: 10 selected JVM suites | 73 | 0 | 0 | 0 | PASS, fresh offline execution; Gradle exit 0 |
| Django: ContractAndClientTests | 7 | 0 | 0 | 0 | PASS; default database setup explicitly unused/skipped; exit 0 |
| Agent-engine: selected assessment/report/lifestyle modules | 30 executions | 0 | 0 | 0 | PASS; 26 distinct test IDs, 4 workflow tests run twice because one module imports that TestCase; exit 0 |
| VedOCR: existing field/sorting functions | 0 | 1 | 1 | 0 | FAILED baseline; exit 1 |

Do not aggregate the 30 engine executions as 30 distinct tests. Database setup skipped is **not** a skipped test. Suites in the not-run table below are not passed and are not runner skips.

### A. Android JVM baseline — executed successfully

Working directory: `D:\VedAmrit`. Exact command block:

```powershell
$env:JAVA_HOME='C:\Program Files\Android\Android Studio1\jbr'
$env:PATH=$env:JAVA_HOME+'\bin;'+$env:PATH
$env:PHASE8_EVIDENCE_DIR=$null
$env:DEBUG='false'
.\gradlew.bat --offline --no-daemon --no-configuration-cache testDebugUnitTest --rerun-tasks --tests 'com.example.vedaahar.MedicalDocumentTest' --tests 'com.example.vedaahar.PrakritiAssessmentEngineTest' --tests 'com.example.vedaahar.VikritiAssessmentEngineTest' --tests 'com.example.vedaahar.AgniAssessmentEngineTest' --tests 'com.example.vedaahar.voice.Phase8ScoringParityTest' --tests 'com.example.vedaahar.network.PatientJwtHttpTest' --tests 'com.example.vedaahar.auth.AuthRepositoryTest' --tests 'com.example.vedaahar.auth.AuthViewModelTest' --tests 'com.example.vedaahar.agentic.DraftPdfRepositoryTest' --tests 'com.example.vedaahar.care.DoctorDirectoryViewModelTest'
```

Output: **BUILD SUCCESSFUL in 1m 22s; 27 actionable tasks: 27 executed.** XML results were read after completion, rather than inferring test counts from build success. The `checkKotlinGradlePluginConfigurationErrors` task was skipped, but no selected tests were skipped.

| Suite (package prefix `com.example.vedaahar.`) | Passed |
|---|---:|
| MedicalDocumentTest | 6 |
| PrakritiAssessmentEngineTest | 14 |
| VikritiAssessmentEngineTest | 5 |
| AgniAssessmentEngineTest | 5 |
| voice.Phase8ScoringParityTest | 2 |
| network.PatientJwtHttpTest | 10 |
| auth.AuthRepositoryTest | 14 |
| auth.AuthViewModelTest | 6 |
| agentic.DraftPdfRepositoryTest | 4 |
| care.DoctorDirectoryViewModelTest | 7 |
| **Total** | **73** |

Evidence: `app/build/test-results/testDebugUnitTest/TEST-*.xml` and `app/build/reports/tests/testDebugUnitTest/index.html`, regenerated by this command. JVM XML timestamps are UTC around 2026-10-31T17:48:55Z; date labels in this report follow the supplied client date/timezone. The test output itself supplies the timestamp; no elapsed test time is presented as OCR latency.

Existing compiler warnings included unnecessary null checks/assertions and deprecated map marker APIs. They did not fail the build and were not changed. Passing MedicalDocumentTest proves its existing model/simulation assertions, not real upload, scanner correctness, original viewing or account isolation.

### B. Django private-service/voice contract baseline — executed successfully

Working directory: `D:\VedAmrit\backend`. Exact command block:

```powershell
$env:VEDAMRIT_SKIP_ENV_FILE='1'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONPATH='D:\VedAmrit\scripts;D:\VedAmrit\backend'
.\.venv\Scripts\python.exe -B manage.py test apps.voice_gateway.tests.ContractAndClientTests --settings=voice_gateway_test_settings --verbosity 2
```

Output: Found 7 tests; **Skipping setup of unused database(s): default**; system check no issues; **Ran 7 tests in 2.077s — OK**. Covered native manifest hashes, import safety without ML/database/file writes, fixed private target/credentials, mocked internal HTTP contract and errors, and a local synthetic slow-response deadline. The last case starts/closes a temporary loopback mock server, not a Django/OCR application service. The import-safety case uses a temporary subprocess/directory; no patient database is accessed.

This does not execute database-backed patient authentication, document APIs, voice hardware/models or production service authentication. It is relevant baseline evidence for preserving the existing voice contract and reusing its private-client boundary concepts.

### C. Assessment/agent/report baseline — executed successfully

Working directory: `D:\VedAmrit\backend`. Exact command block:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONPATH='D:\VedAmrit\backend;D:\VedAmrit\backend\agent_engine\tests'
.\.venv\Scripts\python.exe -B -m unittest -v test_assessment_adapter test_report_validation test_two_report_workflow test_report_security test_lifestyle_personalization
```

Output: **Ran 30 tests in 0.253s — OK**. This covers canonical Prakriti/Vikriti/Agni pass-through without Python rescoring, report validation, approval/version/tampering gates, synthetic PDF safety, allergy restrictions and mocked lifestyle personalization. TestSecurity's imported workflow class accounts for four repeated executions. This is not a live LangGraph/RAG/model generation or database-backed PDF endpoint test.

### D. Existing VedOCR tests — executed, failed baseline

Working directory: `C:\Users\Care\OneDrive\Desktop\vedocrfinal\vedocr`. Exact command block:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONIOENCODING='utf-8'
$ocrBaselineCode = @'
import runpy,unittest,sys
suite=unittest.TestSuite()
for path in ('tests/test_field_extractor.py','tests/test_sorting.py'):
    namespace=runpy.run_path(path)
    for name,function in namespace.items():
        if name.startswith('test_') and callable(function):
            suite.addTest(unittest.FunctionTestCase(function,description=path+'::'+name))
result=unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(not result.wasSuccessful())
'@
.\.venv\Scripts\python.exe -B -c $ocrBaselineCode
```

Output: **Ran 2 tests in 0.026s — FAILED (failures=1, errors=1)**, exit code 1.

| Existing test | Observed outcome | Source-backed explanation | Phase 1 action |
|---|---|---|---|
| `tests/test_field_extractor.py::test_extract_labeled_dates` | ERROR: `KeyError: 'document_date'` at line 13 | The test expects document_date from `extract_fields`; its current implementation does not populate that field. Active metadata/date processing also uses metadata_extractor through ocr_service. | Record unchanged; reconcile intended active contract/test in Phase 2. |
| `tests/test_sorting.py::test_dates_ascending_unknown_last` | FAIL: AssertionError at line 10 | Test calls default sort_results with document_date fields and expects ascending order. Current helper defaults to admission_date descending and supports admission/discharge fields; active router has separate sorting code. | Record unchanged; determine helper compatibility versus obsolete test, then add active-route coverage in Phase 2. |

No extraction engine or test was edited to make the baseline green. No document OCR, API request, image/PDF fixture processing or latency benchmark was executed.

### E. Not-run suites and checks

| Scope | Status/reason |
|---|---|
| Django `apps.authentication.tests` and `apps.agentic_reports` ORM/API suites | NOT RUN: TestCase/APITestCase would create database records. No approved disposable PostgreSQL database or new OCR-isolated settings exists, and existing databases must remain untouched. |
| Django Community Care/doctor-directory/database-backed PDF/voice gateway API suites | NOT RUN for the same reason. Source inspected; Android directory/PDF unit tests do not replace these backend tests. |
| PostgreSQL locking/queue/concurrency/migration validation | NOT RUN: proposed queue/schema do not exist; test database provisioning not authorized by this phase. No migrate/makemigrations/database-management SQL executed. |
| Android instrumentation/OnePlus UI/app install/uninstall/ADB reverse | NOT RUN: no device mutation or application installation permitted. Existing instrumented tests were inventoried, not invoked. |
| Full Android JVM suite | NOT RUN: only the 10 named suites were selected; no claim about all repository tests. |
| OCR pytest invocation | NOT RUN: pytest absent in OCR environment; original plain test functions executed with stdlib wrapper instead. No dependency installation requested or performed. |
| OCR full FastAPI startup, endpoints, scanned/searchable/multi-page fixture OCR | NOT RUN: Phase 2 validation work; no application service started. Engine CLI/version checks are not extraction tests. |
| PaddleOCR initialization/model download | NOT RUN: optional packages absent and no install/model provisioning authorized. |
| Live diet/lifestyle RAG/LLM generation, voice recognition/playback, approved backend PDF endpoint and complete Android->Django->OCR journey | NOT RUN: controlled unit baselines only; no patient accounts/documents or external model calls used. |

No selected executed test was runner-skipped. Deliberately not-run suites remain explicitly not run. The earlier plan's generated sample PASS files were not used as results.

## 5. Confirmed integration boundaries and feature protection

Confirmed architecture for future implementation:

```text
Existing Android Home / Upload / History
    -> existing JWT-authenticated Django boundary
    -> private, owner-scoped original + PostgreSQL document/attempt records
    -> separate supervised Django processing worker
    -> private VedOCR single-file multipart extraction
    -> validated unverified JSON saved by Django
    -> owner-authorized result/original retrieval by Android
```

These arrows are approved design direction from the user's Phase 1 defaults, **not implemented connections**. No background thread, processing queue, API route, new migration, private patient folder or service token was introduced. Planned feature flags remain proposed; there is no new integration path to enable accidentally in the existing app.

| Protected feature | Boundary retained | Actual Phase 1 evidence and limit |
|---|---|---|
| Text Dosha Assessment | Existing Android question banks/native engines and routes | Prakriti/Vikriti/Agni unit tests pass; sources unchanged. No physical text UI test. |
| Voice Dosha Assessment | Existing voice gateway, manifest, confirmation/scoring workflow; no OCR coupling | Simulated 53-question voice parity tests and database-free contract tests pass. No microphone/ASR/TTS/device test. |
| Prakriti/Vikriti/Agni scoring | Native scoring remains canonical; OCR cannot alter assessment results | Android engine tests and Python adapter no-rescoring tests pass. |
| Agentic diet/lifestyle | No OCR fields added to agent contracts, graph, profile or generation input | Report/assessment/mocked lifestyle checks pass; no live generation coverage claimed. |
| Doctor approval | Existing assignment, qualified-reviewer, content/version and APPROVED gates | Synthetic workflow/report security tests pass; database workflow not run. |
| Personalized diet PDF export | Existing owner/development/approval/version checks and FileProvider guards | DraftPdfRepository JVM and synthetic PDF security tests pass; server PDF endpoint and device grants not tested. |
| Community Care/doctor directory | Existing app/backend routes and publishing/credential controls | DoctorDirectoryViewModel JVM tests pass; database/UI/maps regressions not run. |
| Authentication/session restoration | Existing accounts, JWT refresh/restore/logout semantics; no new auth backend | AuthRepository/AuthViewModel and PatientJwtHttp mock-server tests pass; server ORM login/token tests not run. |

Source/config fingerprints and Git comparisons verify preservation for the selected source set; they do not prove every runtime scenario. No protected feature was implemented or refactored in this phase.

## 6. Approved assumptions versus unresolved owner decisions

### Defaults confirmed by this execution request

The following are accepted **design defaults** because the user explicitly directed them. They do not authorize later implementation, dependency installation, database creation or private data migration.

| ID | Confirmed design default | Qualification |
|---|---|---|
| A1 | Android talks to Django only. | No FastAPI URL/credential in APK. |
| A2 | Django/worker calls private VedOCR. | Loopback for same-machine development; authenticated restricted internal transport for production, to implement later. |
| A3 | Reuse existing JWT/patient accounts. | Do not create another patient/auth identity system. |
| A4 | Private originals and strict patient ownership. | Storage location/ACL/retention must be approved; never reuse public MEDIA_ROOT. |
| A5 | PostgreSQL-backed queue with separately supervised Django worker initially. | Queue/leases/recovery are not present today; use real PostgreSQL tests before relying on locking semantics. |
| A6 | PDF, JPEG and PNG; proposed 10 MiB accepted upload limit. | 10 MiB = 10,485,760 bytes. Existing OCR 20 MiB default differs; no limit change made now. |
| A7 | English Tesseract first; Paddle optional. | Binary/eng data present; optional packages absent; no need to install Paddle merely to begin. |
| A8 | Extracted information remains unverified until reviewed. | Patient acknowledgment/correction is not clinical verification or diagnosis. Review roles/semantics need final policy. |
| A9 | No automatic OCR-to-diet/AI agent connection. | No profile/assessment/health-condition updates inferred from extracted text. |
| A10 | Quarantine unknown-owner legacy local documents. | No automatic upload/assignment to next login; quarantine behavior is future work, no files moved now. |
| A11 | Preserve native single photo; multi-page scan only when all pages export. | Current scanner export is unsuitable; no scanner implementation changed in Phase 1. |
| A12 | Sharing unavailable until real access controls exist. | Future live document UI must not claim secure sharing from a local text record. No current UI change authorized here. |

The plan's additional 20-page/25-megapixel/one-job/180-second budgets remain **provisional engineering proposals for Phase 2 measurement**, not measured throughput, clinical accuracy or additional owner-approved product guarantees.

### Decisions still requiring owner confirmation

| Decision | Concrete proposed option for review | Approval still needed / timing |
|---|---|---|
| Patient eligibility, including staff/doctor and dual-role identities | Owner-scoped upload for existing patient login accounts; no automatic clinician/staff access to someone else's document. Define whether staff/doctor accounts may upload their own records. | Product/authorization policy before document API permissions in Phase 3. Existing source does not supply a definitive universal patient-role flag. |
| Retention, deletion and account erasure | Explicit schedule for originals, OCR text/JSON, patient corrections, attempts/logs, temporary files and backups; immediate access revocation plus tracked eventual purge; restoration reapplies deletions. | Owner sets durations/jurisdiction/backup expectations before persistence/production rollout. No duration inferred or approved here. |
| Dedicated PostgreSQL test database | A separately provisioned, clearly disposable database/cluster with restricted test role and safety checks, distinct from existing port-5432 patient database. The name `vedamrit_ocr_sandbox` remains only a proposal. | Owner approves exact server/database/role and creation/cleanup permissions before any ORM/locking/migration tests. This phase did not create or connect to it. |
| Private storage | A dedicated absolute directory outside public MEDIA_ROOT, e.g. proposed `D:\VedAmrit\backend\private_medical_documents_sandbox`, with restricted service ACL, quotas and cleanup; production provider/region/encryption chosen separately. | Owner approves location/ACL/retention before creation/use. No directory or ACL created/changed. |
| Backend runtime/version alignment | Locate an approved Python 3.12 installation or explicitly agree a tested alternate support policy; create a new environment rather than overwriting .venv/.venv313. | Required before claiming supported backend baseline or Phase 3 integration. No runtime/dependency installation authorized now. |
| OCR dependency reproducibility | Repair requirements/import closure and pin the tested Tesseract-only profile; choose whether a test framework install is desired. | Phase 2 source work needs explicit phase approval; any installation still requires asking first. Optional Paddle remains deferred. |
| Review labels/correction roles | Keep immutable extracted JSON and patient corrections separately; patient-reviewed label identifies role and must never imply doctor verified. | Confirm before results/review API/UI, Phase 6. |
| OnePlus/testing identity | Dedicated test application ID and synthetic accounts/documents; preserve owner's com.vedamrit installation/session. | Before any device install/action in later phases. No OnePlus selection or installation approval assumed. |

These unresolved decisions are recorded as future gates, not silently approved by completion of the Phase 1 audit. The approved defaults are sufficient to define the next OCR-only work package; the resource/policy decisions are not reasons to use existing patient data for convenience.

## 7. Risks and blockers

| Finding | Evidence/status | Consequence / required next handling |
|---|---|---|
| OCR field test errors and sorting test fails | Reproduced from original functions in OCR Python 3.11.9 | Known red baseline. First Phase 2 steps must reconcile intended active behavior/test expectations and add router-level coverage; no fixes in Phase 1. |
| Backend environment drifts from supported declaration | Python 3.13.14 + Django 5.1.4 etc versus source Python 3.12 + newer pinned packages | Selected passes do not establish supported deployment. Locate/approve supported isolated environment before backend rollout. |
| No approved PostgreSQL test database | Existing service/listener presence only | ORM/locking/ownership/API database baselines remain unrun. Never point tests at existing patient records or silently reuse booking integration resources. |
| OCR requirements incomplete/unpinned | Required imports installed locally but not all declared; no pytest/Paddle | Fresh install may fail or drift. No automatic installs; propose minimal pinned profile during Phase 2. |
| OCR service lacks auth/readiness/resource isolation | Active FastAPI source, constant health, inline synchronous work | Do not expose/forward patient data until future hardening; health is not engine readiness. |
| Local document privacy/truthfulness gaps | Global store, fake viewer claims, simulated sharing/download | Preserve current app now; later integration must replace live medical placeholders and enforce strict identity/real originals. |
| Scanner drops pages | First-page JPEG export plus total count | Keep single-photo minimum; all-page fidelity is a release gate before multi-page enablement. |
| Persistent PHI exposure risks | Public DEBUG media mapping; default backup policies; OCR filename/exception prints | Use private storage, account-aware caches/provider and safe logging in authorized future phases; no patient files touched here. |
| Extensive user work in dirty tree | 32 modified + 579 untracked VedAmrit files | Keep bounded changes; fingerprints/status checks; no reset/clean/rebase or attempt to fix unrelated warnings. |
| Coverage limits | No ORM/device/live OCR/model tests in Phase 1 | Do not claim end-to-end or full existing-feature validation from unit tests alone. |

None prevented producing the requested Phase 1 report. They prevent treating this audit as a green production/integration readiness certificate. An initial fingerprint command had a PowerShell parse error before doing work; it was corrected and the successful pre-test fingerprints above were recorded. That command error is not an application test failure.

## 8. Phase 1 completion checklist

- [x] Read the full integration plan and the current Phase 1 scope/restrictions.
- [x] Reinspect actual Android Home/upload/history/scanner source and current navigation.
- [x] Reinspect Django installed apps, JWT/patient identity/database configuration and protected report gates.
- [x] Reinspect actual local VedOCR endpoints, request/response structure, dependencies and active extraction pipeline.
- [x] Identify existing tests and pre-existing tracked/untracked work without reset/clean.
- [x] Inventory available Python/Java/Gradle/PostgreSQL/Tesseract tooling and version drift.
- [x] Execute only relevant isolated, database-free/unit baselines without installing dependencies or the Android app.
- [x] Record passing/failing/error/skipped/not-run outcomes and exact commands accurately.
- [x] Accept all 12 user-directed architecture defaults as design direction, keeping unverified medical output and AI separate.
- [x] Identify concrete unresolved eligibility/retention/database/storage/runtime decisions without claiming owner approval.
- [x] Record protected feature boundaries and the limits of actual regression evidence.
- [x] Create this report; preserve source, current local configuration and existing databases.
- [x] Stop after Phase 1; no Phase 2 implementation or OCR integration started.

**Open gates, deliberately not checked off as completed:** owner policy/resource sign-offs, supported backend environment, a green active OCR contract baseline, full database/device regression and production readiness. The checklist closes the requested audit/reporting work only.

## 9. Phase 2 prerequisites

Phase 2 is **eligible for a separate approval decision** because the actual local OCR source, Python 3.11 environment, Tesseract binary/eng data and known failing tests are now identified. The two baseline failures are work to resolve there; they are not permission to fix code in Phase 1.

Before Phase 2 starts:

1. Obtain explicit approval for **Phase 2 only**: OCR runtime readiness/private contract validation, with no Django APIs, migrations or Android upload changes.
2. Agree the scope of repairing stale helper tests versus preserving active API behavior. Preserve the reproduced failures as baseline evidence; do not alter extraction blindly to satisfy obsolete expectations.
3. Prepare a concrete minimal dependency/lock change for review. Ask before installing any package/runtime, including pytest; use existing environment or a separately approved new one. Paddle remains optional and no model download is authorized by this report.
4. Use synthetic/de-identified fixtures only, within an explicitly selected temporary working area. Current package metadata and Tesseract CLI checks do not validate PDF/image OCR or FastAPI boot.
5. Design/test internal authentication, request/response limits, engine readiness, job deadlines, bounded concurrency and sensitive-data-safe logs before passing patient documents to the service.
6. Measure cold/warm OCR latency, memory and extraction fidelity to calibrate the proposed limits. No SLA or numeric accuracy target is established by Phase 1.
7. Preserve all current source/user work and phase boundaries. Do not activate agent consumption, recipient sharing or multi-page scanner UI as part of OCR service work.

Before subsequent Phase 3/4 Django work, additionally resolve eligibility/retention/private storage, provision an approved disposable PostgreSQL test resource and isolated settings, align the supported Python/backend dependencies, and obtain explicit approval for that phase. These resources are not required to run pure OCR Phase 2 unit/contract tests, and their absence must never justify using live records.

**No next-phase approval is requested or assumed by a command in this report. Stop here and wait for the owner's explicit instruction.**

## 10. Exact files changed

### Authored repository change

Only this file was created:

```text
D:\VedAmrit\docs\VEDOCR_PHASE_1_READINESS.md
```

No Android, Django, agentic AI, VedOCR, test-source, migration, requirements, credential or environment/local-configuration file was edited. `docs/VEDOCR_INTEGRATION_PLAN.md` remains unchanged. No dependencies installed/uninstalled; no existing database opened for tests, migrated or modified; no Android app installed/uninstalled; no device/ADB network mappings changed; no Django/FastAPI/worker application service started. The temporary loopback mock server and single-use Gradle test process are test tooling, not a running integration.

### Generated test artifacts

The authorized offline Gradle test run regenerated ignored build/cache files under existing `.gradle/` and `app/build/`, including compiled classes/resources/build configuration, the existing generated booking-isolation asset, local test binary output, HTML report and these ten result XML files:

```text
app/build/test-results/testDebugUnitTest/TEST-com.example.vedaahar.MedicalDocumentTest.xml
app/build/test-results/testDebugUnitTest/TEST-com.example.vedaahar.PrakritiAssessmentEngineTest.xml
app/build/test-results/testDebugUnitTest/TEST-com.example.vedaahar.VikritiAssessmentEngineTest.xml
app/build/test-results/testDebugUnitTest/TEST-com.example.vedaahar.AgniAssessmentEngineTest.xml
app/build/test-results/testDebugUnitTest/TEST-com.example.vedaahar.voice.Phase8ScoringParityTest.xml
app/build/test-results/testDebugUnitTest/TEST-com.example.vedaahar.network.PatientJwtHttpTest.xml
app/build/test-results/testDebugUnitTest/TEST-com.example.vedaahar.auth.AuthRepositoryTest.xml
app/build/test-results/testDebugUnitTest/TEST-com.example.vedaahar.auth.AuthViewModelTest.xml
app/build/test-results/testDebugUnitTest/TEST-com.example.vedaahar.agentic.DraftPdfRepositoryTest.xml
app/build/test-results/testDebugUnitTest/TEST-com.example.vedaahar.care.DoctorDirectoryViewModelTest.xml
```

Gradle may also update its ordinary user-home cache/daemon bookkeeping; no download was allowed (`--offline`) and no existing cache was cleaned. Python test output was captured in the tool transcript and summarized here; synthetic temporary test files were managed by existing test cleanup, not left as new authored evidence files. Generated/ignored build outputs are distinct from authored source changes; the exact Gradle task and all selected test result files are identified above.

### Final preservation verification

Final source/config fingerprints and Git status were checked after report creation. **Verified:** both 621/40-file aggregate digests exactly match section 2, backend .env and root local.properties fingerprints match, and the only new nonignored path compared with the initial baseline is `docs/VEDOCR_PHASE_1_READINESS.md`. No original user modification was removed or newly attributed to this phase. VedAmrit ends with the same 32 tracked modifications and 580 untracked files (579 existing plus this report); VedOCR remains unchanged with its one pre-existing untracked file. The report has all 10 required numbered sections and balanced fenced blocks. This report is excluded from the preservation digest so that documenting verification does not invalidate that check.

**Phase 1 complete. Phase 2 not started; explicit approval required.**
