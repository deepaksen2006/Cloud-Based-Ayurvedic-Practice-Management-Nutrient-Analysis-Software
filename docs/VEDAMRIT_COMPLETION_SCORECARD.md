# VedAmrit development completion scorecard

Audit: **6 November 2026 (Asia/Calcutta)**. Source HEAD `442d073b3ca23951bfc1bf592698029c03965aab` plus the existing local working tree.

Related reports: [development audit](VEDAMRIT_DEVELOPMENT_AUDIT.md), [pending tasks](VEDAMRIT_PENDING_TASKS.md), [roadmap](VEDAMRIT_DEVELOPMENT_ROADMAP.md), and [full technology inventory](VEDAMRIT_TECH_STACK.md).

## What these percentages mean

**There is not enough current functional/coverage evidence to claim one exact completion percentage.** The requested model is implemented below as an auditable **evidence interval**, not a guessed point estimate. The lower endpoint is credit supported by the scored static criteria; the upper endpoint allows full credit only for unknown criteria. Known missing work never receives upper-bound credit. The upper endpoint is not a forecast, statistical confidence interval, release certification, or claim that untested features work.

The overall **static implementation checklist** is **82.3–83.8%**. This measures defined implementation artifacts only. It is deliberately separate from overall completion **49.9–85.7%**, whose uncertainty includes current testing and functional verification. Readiness estimates have **Low confidence**; confidence in most source connections is Medium, with lower confidence in the absent OCR implementation.

All 21 requested components have implementation work. **0/21 are certified fully functional today, 21/21 are partially evidenced, and 0/21 are entirely not started.** Five have all four implementation criteria present (database/models, patient authentication, profiles, text assessment, scoring); that does not make them production complete. These counts refer to the fixed 21-component inventory, not screens, test cases or backlog tickets.

## Exact scoring method

Use the user's dimension weights:

```text
C = 0.30 I + 0.25 G + 0.20 T + 0.15 F + 0.10 R

I = implementation completeness
G = frontend/backend or producer/consumer integration
T = automated coverage and trustworthy results
F = current functional verification
R = reliability/security readiness
```

For I, G and R, four equally weighted criteria are scored from source evidence. Each contributes 25 dimension points:

- `1`: the criterion has concrete implementation/call-path evidence; contribution 25.
- `p`: meaningful implementation exists but is incomplete; contribution 12.5.
- `0`: the specified implementation is missing or has an identified blocking gap; contribution 0.
- `u`: evidence is unavailable; contribution **[0,25]**, not an assumed failure or completion.

Thus `111p` = 87.5 and `11u0` = [50,75]. The checklists and judgments are engineering estimates grounded in the referenced files; their precision comes from arithmetic, not measured runtime completion.

**I1–I4** are the four component-specific implementation criteria listed later, in order.

**G1–G4** ask whether (1) a real entry point calls the component, (2) the real service/data response reaches its consumer rather than fixtures, (3) the persistence/version/session handoff is connected, and (4) the intended final consumer/round-trip lifecycle is complete. For native scoring, assess controller→scorer→result-store→canonical sync. For service/storage infrastructure, assess actual callers and downstream consumers rather than requiring a separate screen. The component notes explain partial or absent links.

**R1–R4** ask whether (1) inputs are validated/bounded, (2) authorization/ownership/private-data boundaries are implemented, (3) failure/race/stale-state recovery is implemented consistently, and (4) production resource/configuration/provenance/lifecycle controls exist for the component's role. R is **control implementation evidence**, not an assertion that runtime security/reliability tests passed.

**T and F are Unverified [0,100] for each component in this audit.** Relevant tests and historical executions exist, but no current source-bound coverage/results or complete live component acceptance run was established. The restricted readiness probes below do not validate full component functionality. Unknown T/F weights remain in the denominator; they are never dropped or normalized away. Zero at an interval endpoint does **not** mean tests failed or that the feature does not work.

For intervals:

```text
C_lower = .30 I_lower + .25 G_lower + .20 T_lower + .15 F_lower + .10 R_lower
C_upper = .30 I_upper + .25 G_upper + .20 T_upper + .15 F_upper + .10 R_upper
Profile = sum(raw_component_weight * component_score) / sum(raw_component_weight)
```

Example C15: I=62.5, G=37.5, R=50, T/F=Unverified.
`lower=.30*62.5+.25*37.5+.10*50=33.125`; `upper=33.125+20+15=68.125`, displayed **33.1–68.1%**. OCR has additional uncertainty in I/G because the external service checkout is missing.

Overlapping dependencies are explicit: backend, models, authentication and AI are prerequisites, so the components are not independent statistical observations. The weights express product priorities, not probabilities.

## Component scores and visual progress

Bars have 20 cells, approximately 5 percentage points each: `#` = scored evidence credit; `?` = uncertainty; `-` = known uncredited scope. Bars are rounded; numeric endpoints are authoritative. They are not live progress meters.

| ID | Component | I | G | T | F | R | Completion interval | Approximate evidence bar | Confidence |
|---|---|---:|---:|---|---|---:|---:|---|---|
| C01 | Android frontend and UI/UX | 87.5 | 75.0 | U | U | 50.0 | 50.0–85.0% | `[##########???????---]` | Medium source / Low readiness |
| C02 | Django backend and REST APIs | 87.5 | 87.5 | U | U | 62.5 | 54.4–89.4% | `[###########???????--]` | Medium source / Low readiness |
| C03 | PostgreSQL database and models | 100.0 | 87.5 | U | U | 62.5 | 58.1–93.1% | `[############???????-]` | Medium source / Low readiness |
| C04 | Authentication and session management | 100.0 | 100.0 | U | U | 62.5 | 61.3–96.3% | `[############???????-]` | Medium source / Low readiness |
| C05 | Patient profile management | 100.0 | 100.0 | U | U | 87.5 | 63.8–98.8% | `[#############???????]` | Medium source / Low readiness |
| C06 | Text-based Dosha assessment | 100.0 | 100.0 | U | U | 87.5 | 63.8–98.8% | `[#############???????]` | Medium source / Low readiness |
| C07 | Voice-based Dosha assessment | 87.5 | 87.5 | U | U | 87.5 | 56.9–91.9% | `[###########???????--]` | Medium source / Low readiness |
| C08 | Prakriti, Vikriti, and Agni scoring | 100.0 | 100.0 | U | U | 87.5 | 63.8–98.8% | `[#############???????]` | Medium source / Low readiness |
| C09 | LangGraph and LangChain workflow | 87.5 | 87.5 | U | U | 62.5 | 54.4–89.4% | `[###########???????--]` | Medium source / Low readiness |
| C10 | RAG and ChromaDB integration | 87.5 | 87.5 | U | U | 50.0 | 53.1–88.1% | `[###########???????--]` | Medium source / Low readiness |
| C11 | Personalized diet generation | 87.5 | 87.5 | U | U | 62.5 | 54.4–89.4% | `[###########???????--]` | Medium source / Low readiness |
| C12 | Personalized lifestyle recommendations | 75.0 | 87.5 | U | U | 50.0 | 49.4–84.4% | `[##########???????---]` | Medium source / Low readiness |
| C13 | Medical document upload and OCR | 50.0–75.0 | 50.0–75.0 | U | U | 87.5 | 36.3–85.0% | `[#######??????????---]` | Low |
| C14 | Doctor registration and verification | 87.5 | 37.5 | U | U | 62.5 | 41.9–76.9% | `[########???????-----]` | Medium source / Low readiness |
| C15 | Doctor review and approval | 62.5 | 37.5 | U | U | 50.0 | 33.1–68.1% | `[#######???????------]` | Medium source / Low readiness |
| C16 | Community Care and hospital directory | 87.5 | 87.5 | U | U | 87.5 | 56.9–91.9% | `[###########???????--]` | Medium source / Low readiness |
| C17 | Ayurvedic Store/product integration | 37.5 | 12.5 | U | U | 12.5 | 15.6–50.6% | `[###???????----------]` | Medium source / Low readiness |
| C18 | PDF generation and downloading | 87.5 | 75.0 | U | U | 87.5 | 53.8–88.8% | `[###########???????--]` | Medium source / Low readiness |
| C19 | Security and patient data protection | 62.5 | 62.5 | U | U | 37.5 | 38.1–73.1% | `[########???????-----]` | Medium source / Low readiness |
| C20 | Automated and end-to-end testing | 87.5 | 62.5 | U | U | 50.0 | 46.9–81.9% | `[#########???????----]` | Medium source / Low readiness |
| C21 | Deployment and production readiness | 37.5 | 12.5 | U | U | 12.5 | 15.6–50.6% | `[###???????----------]` | Medium source / Low readiness |

## Component weights and product scopes

Raw importance points below are a documented planning choice. Overall/MVP/demo sum to 100; production sums to 116 and is normalized by 116. To obtain a percentage weight, divide a column entry by its total. A zero excludes that component from that profile; it does not erase its backlog.

- **Overall:** all 21 requested modules. High weights go to patient flow, safety, diet, backend and review because of product importance/dependency; RAG/voice/OCR complexity also receives weight. The store receives only one point because commerce is not required to prove the care journey.
- **MVP:** authenticated patient profile → text assessment/scoring → rule/RAG draft → real verified doctor review → final PDF, with basic safety, tests and an operable environment. Voice, OCR, community features and commerce are optional. No advanced LLM, online payment, or autonomous diagnosis is required.
- **Hackathon demo:** synthetic patient registration/profile/assessment → clearly labeled development draft/PDF, optional bilingual voice and directory. Excludes OCR, doctor approval, commerce and any claim of approved treatment. This smaller scope still requires a fresh rehearsal; current live readiness is blocked/unverified.
- **Production:** all relevant public-release concerns, with heavier weights for deployment, security, tests, approval, PDFs, database and identity. Store excluded until real commerce is in release scope. An aggregate index cannot override failed release gates.

The same full component scores are reused across profiles, conservatively; these are priority-weighted indices, not separate exhaustive acceptance percentages for each possible product scope.

| Component | Overall | MVP | Demo | Production |
|---|---:|---:|---:|---:|
| C01 Android frontend and UI/UX | 6 | 8 | 12 | 3 |
| C02 Django backend and REST APIs | 6 | 8 | 8 | 6 |
| C03 PostgreSQL database and models | 5 | 6 | 5 | 6 |
| C04 Authentication and session management | 6 | 8 | 8 | 6 |
| C05 Patient profile management | 4 | 6 | 7 | 2 |
| C06 Text-based Dosha assessment | 4 | 6 | 7 | 2 |
| C07 Voice-based Dosha assessment | 4 | 0 | 4 | 3 |
| C08 Prakriti, Vikriti, and Agni scoring | 5 | 8 | 8 | 3 |
| C09 LangGraph and LangChain workflow | 5 | 6 | 6 | 2 |
| C10 RAG and ChromaDB integration | 5 | 4 | 6 | 2 |
| C11 Personalized diet generation | 7 | 8 | 9 | 3 |
| C12 Personalized lifestyle recommendations | 4 | 4 | 5 | 2 |
| C13 Medical document upload and OCR | 6 | 0 | 0 | 5 |
| C14 Doctor registration and verification | 3 | 4 | 0 | 5 |
| C15 Doctor review and approval | 6 | 7 | 0 | 10 |
| C16 Community Care and hospital directory | 4 | 0 | 4 | 1 |
| C17 Ayurvedic Store/product integration | 1 | 0 | 0 | 0 |
| C18 PDF generation and downloading | 5 | 6 | 5 | 8 |
| C19 Security and patient data protection | 6 | 6 | 3 | 15 |
| C20 Automated and end-to-end testing | 4 | 4 | 2 | 12 |
| C21 Deployment and production readiness | 4 | 1 | 1 | 20 |
| **Total raw points** | **100** | **100** | **100** | **116** |

## Calculated dashboard

| Metric | Evidence interval | Scored-evidence floor | Confidence | Operational conclusion |
|---|---:|---:|---|---|
| Overall development | 49.9–85.7% | 49.9% | Low | Substantial source implementation; full care journey incomplete |
| MVP completion | 52.7–87.7% | 52.7% | Low | Blocked by doctor review/mobile/final PDF and fresh verification |
| Hackathon demo readiness | 55.5–90.5% | 55.5% | Low | Not presently demonstrated; local readiness probes unsuccessful |
| Production readiness index | 42.6–78.2% | 42.6% | Low | Public release BLOCKED; no fully certified production gate |

Do **not** quote a midpoint as “project completion.” Unknown test/functional evidence accounts for 35 percentage points per component; OCR adds more. A 10-point change in a common I/G/R dimension changes a component by 3/2.5/1 points respectively. New test execution should narrow uncertainty rather than mechanically award 100 for a passing unit suite.

## Evidence behind each score

Paths: **A/** = `app/src/main/java/com/example/vedaahar/`; **B/** = `backend/`; **V/** = separate `D:/vedamrit-voice-assistant/` checkout. Code strings are in I/G/R order; T/F remain U. The four I criteria are semicolon-separated in order. No production or clinical performance claim follows from a source score.

### C01 — Android frontend and UI/UX

- **I/G/R codes:** `111p` / `11pp` / `1pp0`.
- **I1–I4:** Navigation/screens; ViewModel state; patient UI actions; accessibility/stub completion.
- **Integration rationale:** Patient API screens are connected; doctor/store/reminder actions are partial.
- **Reliability/security rationale:** Validation exists; backup/privacy and recovery vary; no qualified release UX.
- **Evidence:** `A/AppNavigation.kt`; `A/PatientDashboardScreen.kt`; `A/HealthReminderScreen.kt`; `A/ShoppingScreen.kt`.

### C02 — Django backend and REST APIs

- **I/G/R codes:** `111p` / `111p` / `11p0`.
- **I1–I4:** Modular app routes; serializer/service logic; persistence/query endpoints; complete workflow transitions.
- **Integration rationale:** Patient API/ORM calls exist; approval/final-artifact lifecycle is incomplete.
- **Reliability/security rationale:** Validators and ownership exist; review races/freshness and deployment controls are incomplete.
- **Evidence:** `B/vedaahar_backend/urls.py`; `B/apps/agentic_reports/views.py`; `B/apps/agentic_reports/services.py`.

### C03 — PostgreSQL database and models

- **I/G/R codes:** `1111` / `111p` / `11p0`.
- **I1–I4:** Relational models; foreign keys; constraints/indexes; migration source.
- **Integration rationale:** ORM reads/writes and worker queue exist; revision provenance is partial.
- **Reliability/security rationale:** Constraints/ownership exist; deployment migration/backup qualification is missing.
- **Evidence:** `B/apps/agentic_reports/models.py`; `B/apps/medical_documents/models.py`; `B/apps/consultations/models.py`; `B/vedaahar_backend/settings.py`.

### C04 — Authentication and session management

- **I/G/R codes:** `1111` / `1111` / `11p0`.
- **I1–I4:** Patient registration; patient login; JWT refresh; restore/logout state handling.
- **Integration rationale:** Real UI→API→token store→restore paths exist.
- **Reliability/security rationale:** Validation/ownership exist; outage handling is present but revocation/rate/backup policy is incomplete.
- **Evidence:** `A/auth/AuthRepository.kt:34`; `A/auth/AuthViewModel.kt:34`; `A/network/TokenRefreshAuthenticator.kt`; `B/apps/authentication/`.

### C05 — Patient profile management

- **I/G/R codes:** `1111` / `1111` / `111p`.
- **I1–I4:** Profile editor; server CRUD; explicit safety/unknown fields; versioned local cache.
- **Integration rationale:** Authenticated profile save/read and generation snapshot consumption are connected.
- **Reliability/security rationale:** Validation, ownership and stale-input guards exist; backup/operational policy remains partial.
- **Evidence:** `A/PatientProfileViewModel.kt`; `A/profile/PatientProfileRepository.kt`; `B/apps/agentic_reports/serializers.py`; `B/apps/agentic_reports/generation.py`.

### C06 — Text-based Dosha assessment

- **I/G/R codes:** `1111` / `1111` / `111p`.
- **I1–I4:** Question presentation; option capture; result presentation; draft retention.
- **Integration rationale:** Text answers call native scorers, result stores and assessment sync.
- **Reliability/security rationale:** Input/session/version guards exist; server scoring provenance remains a documented limit.
- **Evidence:** `A/dosha/DoshaAssessmentScreen.kt`; `A/assessment/AssessmentDraftStore.kt`; `A/assessment/AssessmentSyncCoordinator.kt`.

### C07 — Voice-based Dosha assessment

- **I/G/R codes:** `111p` / `111p` / `111p`.
- **I1–I4:** WAV recording; speech adapters; synthesis/confirmation; qualified bilingual/fallback operation.
- **Integration rationale:** Gateway and native scoring are connected; model/deployment/fallback qualification is partial.
- **Reliability/security rationale:** Audio limits, signed contexts, confirmation and watchdogs exist; model revisions/runtime portability remain partial.
- **Evidence:** `A/voice/AndroidVoiceAudio.kt`; `A/voice/VoiceAssessmentViewModel.kt`; `B/apps/voice_gateway/`; `V/voice_service/`.

### C08 — Prakriti, Vikriti, and Agni scoring

- **I/G/R codes:** `1111` / `1111` / `111p`.
- **I1–I4:** Prakriti calculation; Vikriti calculation; Agni calculation; canonical result representation.
- **Integration rationale:** Both input methods call shared scorers and stores; canonical API sync exists.
- **Reliability/security rationale:** Scoring validation/session isolation exists; independent clinical/scorer assurance is partial.
- **Evidence:** `A/prakriti/PrakritiAssessmentEngine.kt`; `A/vikriti/VikritiAssessmentEngine.kt`; `A/agni/AgniAssessmentEngine.kt`; `A/voice/AndroidVoiceProgress.kt`.

### C09 — LangGraph and LangChain workflow

- **I/G/R codes:** `111p` / `111p` / `11p0`.
- **I1–I4:** Registered graph; deterministic planning nodes; saved run/state; durable execution/resume.
- **Integration rationale:** REST invokes graph and persists plans; doctor transition is separate/incomplete.
- **Reliability/security rationale:** Input/ownership guards exist; crashes/timeouts and production resource controls need work.
- **Evidence:** `B/agent_engine/graph.py`; `B/agent_engine/integration_service.py`; `B/apps/agentic_reports/generation.py`.

### C10 — RAG and ChromaDB integration

- **I/G/R codes:** `111p` / `111p` / `1pp0`.
- **I1–I4:** PDF ingestion; MiniLM embeddings; Chroma retrieval; recommendation grounding/evaluation.
- **Integration rationale:** Active lifestyle retriever/index exist; richer grounding protocol is disconnected.
- **Reliability/security rationale:** Some bounded/reference metadata and fallback exist; corpus/model provisioning and verified support are missing.
- **Evidence:** `B/agent_engine/rag/ingestion.py`; `B/agent_engine/rag/retriever.py`; `B/agent_engine/agents/lifestyle.py`.

### C11 — Personalized diet generation

- **I/G/R codes:** `111p` / `111p` / `11p0`.
- **I1–I4:** Patient context; dietary filtering; portions/timetable/validation; comprehensive supported-condition rules.
- **Integration rationale:** Native inputs→saved generation→patient draft is connected; approved care delivery remains partial.
- **Reliability/security rationale:** Restriction checks and ownership exist; clinical scope/robustness and release gates are incomplete.
- **Evidence:** `B/agent_engine/agents/diet_planning.py`; `B/agent_engine/agents/food_filter.py`; `B/agent_engine/services/food_restrictions.py`; `A/diet/PersonalizedDietData.kt`.

### C12 — Personalized lifestyle recommendations

- **I/G/R codes:** `11pp` / `111p` / `1pp0`.
- **I1–I4:** Patient-specific templates; routine categories; traceable source support; comprehensive reviewed guidance.
- **Integration rationale:** Active RAG/template output is stored/displayed; support/approval lifecycle is partial.
- **Reliability/security rationale:** Safety flags/fallback exist; source entailment and operational qualification are incomplete.
- **Evidence:** `B/agent_engine/agents/lifestyle.py`; `B/agent_engine/services/lifestyle_input.py`; `B/agent_engine/services/report_validation.py`.

### C13 — Medical document upload and OCR

- **I/G/R codes:** `11u0` / `11u0` / `111p`.
- **I1–I4:** Validated upload/private storage; queue/result persistence; actual upstream extraction implementation; clinical review/merge action.
- **Integration rationale:** Android/API and worker HTTP client exist; upstream service is unavailable for inspection; no verified-data merge.
- **Reliability/security rationale:** Upload, ownership and fenced commits are substantial; retention/operational lifecycle remains partial.
- **Evidence:** `A/document/upload/`; `B/apps/medical_documents/`; `scripts/local_vedamrit.py:322`.

### C14 — Doctor registration and verification

- **I/G/R codes:** `111p` / `10p0` / `11p0`.
- **I1–I4:** Registration API; credential fields/uploads; audited verifier transitions; mobile registration/identity UX.
- **Integration rationale:** Backend route exists; Android auth is mocked; admin/public-directory path is only part of the mobile journey.
- **Reliability/security rationale:** Revision/independent-verifier controls exist; password/privacy/release qualification is incomplete.
- **Evidence:** `B/apps/doctors/serializers.py`; `B/apps/community_care/services.py:127`; `A/doctor/data/DoctorRepository.kt`; `A/doctor/viewmodel/DoctorViewModel.kt`.

### C15 — Doctor review and approval

- **I/G/R codes:** `11p0` / `1p00` / `1100`.
- **I1–I4:** Review records; assigned-doctor actions; connected version revisions; unified approval invariants.
- **Integration rationale:** HTTP decisions exist; mobile consumption is partial/mocked; revision and final-artifact handoffs are absent.
- **Reliability/security rationale:** Input/auth checks exist; REST freshness/atomic state-machine and release controls are absent.
- **Evidence:** `B/apps/agentic_reports/services.py:205`; `B/apps/agentic_reports/services.py:242`; `B/apps/agentic_reports/views.py:166`; `B/agent_engine/services/report_workflow.py:154`.

### C16 — Community Care and hospital directory

- **I/G/R codes:** `111p` / `111p` / `111p`.
- **I1–I4:** Verified directory; maps/geocoding; external discovery; enabled booking/full provider journey.
- **Integration rationale:** Real clients/APIs/persistence exist; booking/provider/live rollout is gated/partial.
- **Reliability/security rationale:** Validation/access and provider budget/fallback controls exist; live rollout qualification is partial.
- **Evidence:** `A/care/`; `A/booking/`; `B/apps/community_care/`; `B/apps/consultations/booking_views.py`.

### C17 — Ayurvedic Store/product integration

- **I/G/R codes:** `1p00` / `p000` / `p000`.
- **I1–I4:** Static catalog/search; in-memory cart; checkout/payment; server orders/inventory.
- **Integration rationale:** Local UI actions only; no real product API, persistent cart, checkout or fulfillment.
- **Reliability/security rationale:** Only basic local UI bounds; authenticated commerce, recovery and production controls absent.
- **Evidence:** `A/ShoppingScreen.kt:93`; `A/ShoppingScreen.kt:112`; `A/ShoppingScreen.kt:140`.

### C18 — PDF generation and downloading

- **I/G/R codes:** `111p` / `1110` / `111p`.
- **I1–I4:** Assessment PDF renderer; standalone final renderer; real draft PDF/export; approved REST delivery.
- **Integration rationale:** Draft API, private/public save and sharing are real; approved final-PDF handoff is missing.
- **Reliability/security rationale:** MIME/size, owner/stale checks and atomic exports exist; final-release artifact policy is partial.
- **Evidence:** `B/apps/agentic_reports/draft_pdf.py`; `B/apps/agentic_reports/views.py:345`; `A/agentic/PatientDraftPdfActions.kt`; `A/agentic/PublicPdfDownloads.kt`.

### C19 — Security and patient data protection

- **I/G/R codes:** `11p0` / `11p0` / `ppp0`.
- **I1–I4:** JWT/access controls; patient/file isolation; consent/data lifecycle; production protection package.
- **Integration rationale:** Auth/private storage are connected; durable consent is partial; revocation/purge lifecycle is incomplete.
- **Reliability/security rationale:** Validation/privacy/recovery controls vary by subsystem; production qualification is absent.
- **Evidence:** `A/network/AuthTokenStore.kt`; `A/ConsentPrivacyScreen.kt:77`; `A/onboarding/PatientOnboardingStore.kt`; `B/vedaahar_backend/settings.py`.

### C20 — Automated and end-to-end testing

- **I/G/R codes:** `111p` / `11p0` / `1pp0`.
- **I1–I4:** Unit tests; negative/API tests; device/integration harnesses; CI/coverage/source-bound reporting.
- **Integration rationale:** Mock/isolated fixtures exist; full approved journey is incomplete; automatic CI gating absent.
- **Reliability/security rationale:** Isolation is implemented; reproducible provenance/failure-recovery coverage partial; release gates absent.
- **Evidence:** `app/src/test/`; `app/src/androidTest/`; `B/agent_engine/tests/`; `B/apps/medical_documents/tests/`; `scripts/test_local_vedamrit.py`.

### C21 — Deployment and production readiness

- **I/G/R codes:** `1p00` / `p000` / `p000`.
- **I1–I4:** Local launchers; release configuration; production hosting; backup/monitoring/recovery automation.
- **Integration rationale:** Local process integration partial; no qualified production URL/server, deployed release or pipeline.
- **Reliability/security rationale:** Some local ownership/config guards; production hardening and recovery qualification absent.
- **Evidence:** `scripts/local_vedamrit.py`; `app/build.gradle.kts:158`; `B/vedaahar_backend/settings.py`; `B/vedaahar_backend/wsgi.py`.

## Tests, freshness and current probes

Existing XML in `app/build/test-results/testDebugUnitTest/TEST-*.xml` records **47 suites, 348 tests, 0 failures, 0 errors, 0 skipped**, timestamped **1 November 2026, approximately 12:54:48–12:55:00 IST**. These are counts in stored artifacts, not tests run by this audit. They do not include source/commit fingerprints sufficient to bind all execution inputs to today's dirty working tree. No JaCoCo/Kover numerical code-coverage evidence was established. A count of tests is not a coverage percentage.

Other inspected historical artifacts include `build/session-restore-fix-8807fd86fd21/unit-summary.json`, `build/runtime-investigation/live-validation.json`, `build/medical-documents-pg-e6a70b95973818de/result.json`, `output/voice-only-phase9/phase-9-final-result.json`, and `output/voice-only-phase9/final-regression-results.json`. They describe past synthetic/live/model-free checks, but do not establish a current complete release run. Do not add their counts together: runs overlap and some results are mocks. No patient extraction/login artifact contents or credentials are reproduced.

On **6 November 2026 at 16:42:57 IST**, bounded, proxy-disabled, loopback-only **GET** probes could not obtain a valid response from:
- Django `/api/medical-documents/` (an unauthenticated response was expected).
- Configured private voice `/api/v1/capabilities`.
- Configured private OCR `/ready`.

No servers, workers or models were started. No inference, upload, patient-data query, build, test suite, migration or package installation was performed. The outcome is reachability/response failure **from this audit environment**, not proof of an engine-code bug, database corruption, expired user credentials, or failure on every machine. It blocks a current live-demo assertion and leaves full F evidence Unverified.

## Recalculation rules

Keep component IDs and criteria stable while resolving tasks. For each changed cell, record the source/artifact, exact source/environment/model identity, test scope/date, and justification. A matching successful unit run can establish only its tested behaviors, not all F criteria. Production still requires all release gates in the development audit. Effort estimates in the roadmap are planning ranges, not inputs to these percentages.

This audit adds only four requested Markdown reports. Application source and existing reports are protected by before/after checksum comparison.
