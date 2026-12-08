# Patient diet report completeness audit

Date: 1 November 2026, Asia/Calcutta.

The confirmed data-transfer, presentation and safety-validation gaps are repaired. The two requested synthetic patients were tested through the actual deterministic LangGraph pipeline, authenticated API, persistence and PDF download in an isolated test database. Android account/cache isolation was also tested on the OnePlus. This does not certify clinical safety, arbitrary medical restrictions or every production report workflow.

## Confirmed findings

1. **The structured diet output omitted patient context.** `backend/agent_engine/agents/diet_planning.py` produced `duration_days`, `daily_target` and `days`, but no dedicated allergy/restriction summary or foods-to-avoid section. Those omissions propagated into `WellnessPlan.diet_plan`. A read-only audit found **five existing plans, none with `patient_context`, `foods_to_avoid` or `dietary_restrictions` keys**. The profile could reach the filtering agent without appearing in its final report output.

2. **The profile form erased the distinction between unanswered and none.** `PatientProfileViewModel.toUiState` displayed nullable safety lists as empty lists. `PatientProfileStore.toStoredProfile` then saved those empty lists without knowing whether the patient had answered. A second form issue left typed tag text outside the persisted values until Add was tapped. Consequently, a visible but unadded allergy could be discarded on Save. The form now tracks explicit answers separately, labels unknown values, offers Confirm none recorded, and includes pending typed entries on Save.

3. **There are genuine differences in saved input.** Of seven existing profiles at inspection, two had unknown allergies, two had an empty allergy list, and three had recorded allergies. Intolerance, foods-to-avoid and condition fields likewise included unknown, empty and populated values. No patient names or medical values were exported in this aggregate audit. These differences must not be treated as equivalent or filled by AI guesses. Historical empty lists cannot reveal whether a patient explicitly answered none or an older form silently supplied it.

4. **Report presentation was incomplete.** The Android diet presentation primarily mapped meal schedules and attempted to recover avoidance from `validation.profile` or a matching local profile. The dedicated immutable patient summary was absent. The draft PDF listed safety values but omitted most demographics/preferences/goals and clear missing-information sections. The preliminary assessment PDF and approved standalone report projection also omitted or silently skipped several safety fields. They now show explicit patient context and missing-information messages.

5. **Restriction matching was incomplete and inconsistent.** The alias helper had only a dairy group, used substring matches, and did not normalize underscore-separated ingredients. It could miss `groundnut` for peanuts or `whey`/`caseinate` for milk, and could mistake `eggplant` for egg. The later safety agent checked exact food names rather than consistently rechecking ingredients. It could also overwrite a failed patient-constraint check with REVIEW_REQUIRED merely because an allergy was recorded. These paths now use shared deterministic matching, preserve FAIL, and reject uncertain composition when constraints apply.

6. **A validator asked for an unavailable field.** `report_validation.py` expected `significant_dietary_restrictions`, although the persisted profile supplies dietary preference, food intolerances, foods to avoid, medication restrictions and doctor restrictions instead. The missing-field check now uses the actual schema. Old authentic snapshots retain their original warnings; they are not rewritten.

7. **Backend ownership was already scoped correctly.** Profile access resolves `request.user`; assessments, generation IDs and plan lists are owner-filtered, and plan/PDF detail checks return 404 for other patients. The canonical assessment and profile versions prevent stale generation. No backend cross-patient disclosure was reproduced. The Android profile repository nevertheless lacked a final session check after an HTTP response or before cached fallback. That race is now guarded using the captured patient identity and login epoch, without invalidating access-token refreshes.

8. **Additional confirmed gaps:** registration normalized email case while login did not; a mixed-case synthetic email registered but failed login. Login now normalizes email identifiers consistently. The graph's internal patient identifier was not supplied by the persisted-data adapter; it is now derived from the authenticated ORM owner. Date of birth was stored/returned by Django but absent from the engine snapshot; it is now included with backward compatibility for authentic older snapshots whose value was unknown.

## End-to-end field trace

Registration collects credentials, not a complete medical profile. Each patient must separately save their own health profile and complete/sync all three assessments.

| Information | Collection and storage | API and generation input | Structured output, storage and presentation after repair |
| --- | --- | --- | --- |
| Food allergies | Profile safety tags; nullable `PatientProfile.allergies` | `/api/profile/`; immutable `AgentRun.request_payload.patient_profile`; contract rejects unanswered allergy information before personalized generation | Explicit recorded/none/unknown status; deterministic ingredient exclusions; reasoned avoidance entries; persisted context; Android and PDF sections |
| Dietary preference | Profile choice; `dietary_preference` | Authenticated saved profile, not a submitted replacement profile | Vegetarian/vegan hard constraint plus recorded preference in the report. Patient B uses non-vegetarian preference with no additional dietary restriction recorded; this does not mean allergy-free |
| Food intolerances | Profile tags; model field `intolerances` | API accepts `food_intolerances` alias, returns `intolerances`; Android handles both; engine receives `food_intolerances` | Filtering, explicit summary and avoidance basis |
| Foods to avoid | Profile tags; nullable JSON list | Saved profile snapshot | Shared filtering and reasoned avoidance section; no invented additional restrictions |
| Conditions | Patient-entered profile list | Saved self-reported conditions reach condition/ranking/lifestyle nodes and relevant RAG context | Displayed as patient-reported, not clinically verified; no generated diagnosis; clinical reconciliation gates remain |
| Medicines, medicine allergies, doctor/medication restrictions, pregnancy | Profile fields and nullable lists | Saved snapshot and appropriate lifestyle projection | Explicit safety/health sections. Free-text clinical instructions remain verbatim; for example, “low salt” is not converted into an invented list of forbidden foods |
| Demographics, measurements, goal, activity | Profile screen and Django model; DOB is additionally available through the API/model | `generation.profile_payload`; date of birth now included | Patient profile section and saved structured context; missing values are stated |
| Prakriti, Vikriti, Agni | Kotlin canonical assessment stores; owner-scoped sync API and `AssessmentResult` | Selected by authenticated owner, assessment ID and version | Canonical scores/results pass through without Python rescoring; dosha/digestion section and immutable assessment binding |
| OCR text/lab extraction | Private medical-document models, separate worker and OCR service | **Not connected to diet generation** | No OCR-derived diagnosis or restriction is introduced. Existing extraction records remain unverified/review-required |
| Sleep, stress, appetite and other legacy-agent fields | Some legacy agent interfaces support them; current persisted profile does not collect all of them | Only genuinely supplied supported fields can reach those interfaces | Unavailable information is not fabricated. Adding new clinical collection fields requires a separate schema/product change |

The active graph is `canonical_assessment_state → assessment_report → nutrition → conditions → food_retrieval → diet_planning → diet_presentation → safety → lifestyle/final response → doctor-review-pending`. Meal selection is deterministic from the configured food catalog. It is not a free-form LLM meal-generation prompt. The legacy prompt files are not the cause of these active-path omissions. RAG provides lifestyle evidence; it is not a source of patient diagnoses or recorded allergies.

Important implementation boundaries:

- `apps/agentic_reports/services.py` selects the saved authenticated profile/assessment and ignores a submitted replacement medical profile for this path. It builds/version-binds the snapshot, attaches deterministic context, validates the structured result again, and persists both AgentRun and WellnessPlan.
- `agent_engine/services/patient_context.py` constructs `patient_context`, documented avoidance reasons and dietary preferences from the saved input. Generated claims about allergies/diagnoses cannot replace that context.
- The plan serializer and PDF renderer use the plan's saved input snapshot. They do not substitute whichever patient's profile happens to be current at download time. Older authentic plans can gain the display projection without a database rewrite.
- `PatientSession`, the assessment stores, `AgenticPlanStore`, PDF storage and generation IDs partition data by API origin/patient. The existing canonical Android API identity was retained during the app update.

## Deterministic safety behavior

The shared matching helper now handles token boundaries, underscores, plurals and explicit alias groups. Examples tested include peanuts/groundnuts/arachis, milk/whey/casein/caseinate/paneer, egg/egg yolk, soy/tofu, sesame and wheat aliases. Ingredient/allergen metadata is checked before ranking and again during meal validation, safety validation, report validation, persistence/display eligibility and PDF eligibility through the shared validators.

Absent recipes, explicit unknown/incomplete ingredients and ambiguous mixtures are rejected where recorded constraints apply. Generic oil is not accepted as a known ingredient source for a patient with a peanut allergy. A catalog's vegetarian/vegan label does not override contradictory ingredient metadata. Unknown allergies are not rewritten to “none”: the profile can store unknown, but the personalized generation contract requires explicit safety answers.

Milk protein aliases such as whey and casein are supported by the [FDA's allergen-label guidance](https://www.fda.gov/consumers/consumer-updates/have-food-allergies-read-label). The implementation is a conservative software filter over recorded recipes, not a complete allergen database or proof of cross-contact safety. Labels, preparation and clinical suitability still require review.

The allergy metadata limitation remains visible as REVIEW_REQUIRED. An otherwise valid development draft may now be exported with that identified limitation, after deterministic exclusions pass, with **AI-GENERATED DRAFT - NOT DOCTOR REVIEWED** status on every page. This does not unlock the final report endpoint or waive doctor approval. Unknown safety data, unexplained warnings, unsafe ingredients, invalid nutrition and stale inputs remain gated. Subsequent PDF-download repair permits identified clinical/medicine reconciliation warnings only in an explicitly marked **FOR DOCTOR REVIEW ONLY - NOT APPROVED FOR USE** copy; clinical approval remains pending. See [PDF download repair](PDF_DOWNLOAD_REPAIR.md) for exact gates, current phone evidence and the unfinished-assessment UI limitation.

The combined vegan + peanut allergy + milk intolerance + brinjal-avoidance fixture now correctly withholds a usable draft: after removing unknown-source oil, the demo food catalog cannot meet every meal's configured calorie target. The regression verifies that this scenario remains blocked rather than weakening ingredient certainty or nutrition limits. The requested Patient A/B scenarios do generate valid independent drafts.

## Changes made

| Area | Files |
| --- | --- |
| Shared deterministic report context | New `backend/agent_engine/services/patient_context.py`; `agents/diet_planning.py`; `apps/agentic_reports/services.py`, `serializers.py` |
| Ingredient matching and validation | `agent_engine/services/food_restrictions.py`, `services/report_validation.py`; `agents/food_filter.py`, `agents/diet_validation.py`, `agents/safety.py` |
| Snapshot completeness and graph identity | `apps/agentic_reports/generation.py`, `services.py`; `agent_engine/integration_service.py` |
| Draft, assessment and approved report presentation | `apps/agentic_reports/draft_pdf.py`; `agent_engine/services/two_report_pdf.py`, `final_report_content.py`, `final_report.py` |
| Android explicit answers, pending text and session guards | `PatientProfileScreen.kt`, `PatientProfileViewModel.kt`; `profile/PatientProfileStore.kt`, `PatientProfileRepository.kt` |
| Android saved-report context | `diet/PersonalizedDietData.kt`, `PersonalizedDietContent.kt` |
| Email normalization | `backend/apps/authentication/serializers.py` |
| New regression coverage | `apps/agentic_reports/test_patient_diet_completeness.py`; Android `profile/PatientProfileCompletenessTest.kt`, `agentic/PatientDietIsolationTest.kt`; `diet/PersonalizedDietDataTest.kt` |
| Existing test fixtures/coverage | `apps/agentic_reports/tests.py`, `test_draft_generation.py`, `test_draft_pdf.py` |
| Reload reliability | `scripts/local_vedamrit.py`, `scripts/test_local_vedamrit.py` |
| Generated artifact exclusion | `.gitignore` additionally ignores root `reports/` and `tmp_agent_engine_reports/` |

The reload exposed a supervisor bug: a brief readiness failure after long uptime used the original process-start time as its recovery deadline. That could expire immediately during a normal reload. The deadline now starts with the outage, with a regression test. Existing unrelated changes from the earlier runtime repair were preserved.

No database model/migration changes, schema migration, database reset, record deletion, document purge, credential rotation or assessment rescoring was performed.

## Executed verification

Evidence is under `build/patient-diet-audit/` (ignored). Tests use synthetic values and isolated databases unless explicitly labeled read-only live checks.

| Check | Result and limits |
| --- | --- |
| Django/API/ORM/authentication, including opt-in real graph/RAG/PDF tests | **110 passed**, no skips in that run; `backend-final.log`. Uses isolated SQLite, existing offline local semantic model/cache and real LangGraph. No live PostgreSQL records were used for synthetic generation |
| Final PDF/completeness rerun after the last template/context adjustment | **19 run: 18 passed, 1 opt-in real-graph PDF test skipped**; its real-graph path passed in the 110-test run |
| Targeted engine/report/security/lifestyle regressions | **38 passed, 3 subtests passed**; `engine-targeted.log` |
| Broad engine unittest run | **54 passed** at its executed revision; includes existing demo-module output. The focused rerun above covers the changed report/security paths |
| Android JVM, latest app source | **348 passed**, zero failures/errors/skips; `android-test-counts.json`, `owner-final-build.log` |
| OnePlus account/cache and assessment preservation | **OK (9 tests), 0.901 s**; `oneplus-isolation.log`. New two-patient profile/plan-pointer test plus existing assessment-store tests under separate test UID and redirected synthetic preferences |
| Supervisor/reconnect regressions after reload fix | **36 passed**; `launcher-regression.log`, including real disposable child restart/shutdown and long-uptime readiness recovery |
| PDF layout | Both synthetic patient PDFs contain **11 pages**. All pages were rasterized with the existing PyMuPDF renderer; contact sheets and profile/safety pages were visually inspected. Sections, meals, warnings and page footers remain legible, with draft headers confirmed on every page. Poppler was unavailable; no renderer dependency was installed |
| Real A/B pipeline | A: recorded Peanuts + vegetarian; B: recorded Milk + non-vegetarian preference with no additional restriction. Independent assessments, generation IDs, snapshots, plans and PDFs; every selected meal checked against its own constraints |
| API account switching | Registration/login, mixed-case email, JWT refresh, anonymous logout behavior, owner list/detail/PDF retrieval, foreign 404 responses, repeated-generation recovery and identical repeated downloads passed. These endpoint tests are separate from physical preference-isolation tests |
| Untrusted/unknown input | Submitted replacement allergy/condition values could not override saved profiles; unknown allergies rejected generation before graph invocation; unsafe structured output was persisted as FAIL and hidden; final download stayed blocked pending doctor approval |
| Live API reload | Updated Django started and responded; read-only authenticated access to an existing synthetic profile returned HTTP 200 and the new profile-version calculation. OCR/worker/voice remained available |
| Live data preservation | Seven profiles, five assessments and five plans retained. A read-only SHA-256 digest over those rows matched across reload/verification; `data-preservation.json`, `live-readonly-verification.json` |
| Owner Android update | Latest normal debug package `com.vedamrit` installed with `adb install -r`, preserving canonical API identity. **All 41 hashed preference/staged-upload files matched byte-for-byte**; zero missing/changed. No uninstall or data clear; `owner-install.json`, `owner-upgrade-preservation.json` |
| Repository whitespace | `git diff --check` passed |

The first native test-APK install was interrupted by a USB disconnect and was not counted as a pass. The subsequent captured run returned `OK (9 tests)`. The first broad backend run also exposed the stricter vegan fixture's inadequate catalog; its regression now explicitly verifies the intended fail-closed result. Early synthetic mixed-case login failed until the normalization fix. Early mocked meal fixtures lacked ingredient metadata; they now declare their actual synthetic recipe instead of bypassing uncertainty checks.

### Reproduction

Use a separate PowerShell for isolated test settings:

```powershell
Set-Location D:\VedAmrit
$env:VEDAMRIT_SKIP_ENV_FILE='1'
$env:DJANGO_SETTINGS_MODULE='voice_gateway_test_settings'
$env:PYTHONPATH='D:\VedAmrit\scripts;D:\VedAmrit\backend'
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
$env:RUN_AGENTIC_REAL_SMOKE='1'
.\backend\.venv\Scripts\python.exe -B backend\manage.py test apps.agentic_reports.tests apps.agentic_reports.test_draft_generation apps.agentic_reports.test_draft_pdf apps.agentic_reports.test_gender_compatibility apps.agentic_reports.test_assessment_sync apps.agentic_reports.test_patient_diet_completeness apps.authentication.tests --noinput
```

Android JVM and isolated-device APKs:

```powershell
.\gradlew.bat --offline :app:testDebugUnitTest :app:assembleDebug :app:assembleDebugAndroidTest '-PstabilizationUiTest=true'
```

Before installing device-test APKs, verify their metadata identifies `com.vedamrit.stabilizationtest` and `com.vedamrit.stabilizationtest.test`. Then run:

```powershell
$adb='C:\Users\Care\AppData\Local\Android\Sdk\platform-tools\adb.exe'
& $adb -s 6dea27cd shell am instrument -w -r -e class 'com.example.vedaahar.agentic.PatientDietIsolationTest,com.example.vedaahar.assessment.AssessmentPatientStoreTest' com.vedamrit.stabilizationtest.test/androidx.test.runner.AndroidJUnitRunner
```

The final normal app build was separately produced without the isolation property, identity-checked, and upgraded in place. Do not confuse the two package identities.

## Remaining limitations and using the fix

- Review each account's own saved health profile. Explicitly confirm none only where true, record actual allergies/restrictions, sync all assessments, and generate a **new** report. Missing input cannot be reconstructed from another account or guessed from OCR. Historical empty lists remain unchanged and should be reconfirmed by the patient.
- Recorded conditions/medicines/instructions are patient-reported unless separately verified. The current project has no completed OCR-to-clinical-verification integration; unverified OCR was deliberately not added to diet inputs. Free-text instructions and complex medical diets require clinician reconciliation, not automatic interpretation.
- Alias matching is conservative and not exhaustive. Food metadata and generic ingredient sources can be insufficient; cross-contact and preparation conditions are not verified by software. Restricted profiles may correctly receive a blocked report until the catalog/recipe evidence is adequate.
- Draft PDF export remains development-preview-only. The Django final-report endpoint retains its existing doctor-approval/metadata workflow; this repair does not create a new production approved-PDF delivery service. Standalone approved-report templates remain subject to their content-bound approval checks.
- The physical tests exercise local storage/account transitions and assessment preservation. They do not claim that the owner's entire login/navigation/report-generation flow was manually driven on the phone. Real authenticated generation/download was validated in the isolated backend integration tests, including actual local RAG separately from the controlled A/B retrieval fixture.
- English PDF font coverage is unchanged; unsupported-script fields still produce an explicit error rather than silently dropping characters. No linguistic/clinical approval was performed.

To check the current local runtime from a fresh normal PowerShell:

```powershell
Set-Location D:\VedAmrit
.\scripts\Status-VedAmrit.ps1
```

The owner app and local backend contain the fixes. Existing patient inputs, assessment progress, uploaded originals and generated-plan records were preserved.
