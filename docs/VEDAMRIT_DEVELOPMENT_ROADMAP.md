# VedAmrit development roadmap and phase plan

Planning date: **6 November 2026 (Asia/Calcutta)**. This roadmap follows the [development audit](VEDAMRIT_DEVELOPMENT_AUDIT.md), [evidence scorecard](VEDAMRIT_COMPLETION_SCORECARD.md), and [issue/task ledger](VEDAMRIT_PENDING_TASKS.md). It proposes work; no application implementation or deployment was performed by this audit.

## Target product and sequence

Complete the existing care journey first: authenticated patient → saved safety/profile information → text Prakriti/Vikriti/Agni results → saved validated diet/lifestyle draft → real assigned/verified doctor → reviewed version → authorized final PDF on Android. Keep current native scoring and Django/ORM architecture unless measurements or a concrete requirement justify a change.

Voice and OCR are optional enhancements to this core MVP. The core should remain usable when either service is unavailable; do not label unverified extraction or a development draft as approved medical advice. The store, advanced LLM dialogue, autonomous agents and scale redesign are outside the immediate critical path.

```mermaid
flowchart TD
    P0["Phase 0: reproducible baseline"] --> P1["Phase 1: review invariants and revision repair"]
    P1 --> P2["Phase 2: doctor mobile and approved PDF"]
    P2 --> P4["Phase 4: safety, identity, privacy, grounding"]
    P4 --> P5["Phase 5: execution recovery and automated acceptance"]
    P5 --> P6["Phase 6: staged public-release qualification"]
    P0 --> P3["Phase 3: optional voice/OCR qualification"]
    P3 --> P6
    P6 --> Later["P2 polish and P3 optional integrations"]
```

Phase numbers are work packages, not a requirement to block core work while waiting for optional service assets. CI/targeted tests and production configuration planning start early; their integration/hardening effort is accounted for in phases 5/6. No autonomous delegation is assumed. Teams may split work only after contracts and environment identity are stable.

## Phase 0 — Establish a reproducible, source-bound baseline

**Objective:** make current behavior observable against one known source/runtime/device configuration. **Tasks:** P0-01. **Estimate:** **24–40 developer-hours**.

**Dependencies:** access to an isolated PostgreSQL test database, Android test device/emulator, chosen Python/JDK/SDK, and repository owner knowledge of existing service locations. Preserve all user work and real patient data. Missing OCR service distribution is tracked separately; it must not prevent a text-only baseline.

**Files/modules:** `.python-version`, `backend/requirements.txt`, `security-constraints.txt`, `scripts/local_vedamrit.py`, `local_vedamrit_backend_probe.py`, PowerShell start/status scripts, Android build configuration, `network/ApiClient.kt`, existing isolated test runners.

**Implementation steps:**

1. Record the exact dirty-tree source fingerprint and choose one supported interpreter/dependency set. Produce a repeatable environment specification; reconcile declarations and installed packages in isolation before altering a shared runtime.
2. Inventory configured private paths, model caches, DB engine/migration state and device connection mode without printing secrets. Separate source readiness, service readiness and model readiness.
3. Add/run a synthetic smoke harness for authentication, profile versions, canonical assessment persistence, one generation, plan retrieval and draft PDF bytes. Record sanitized stage-specific failures.
4. Store source/env/model identity, device build, dates, commands/test scope and outputs together. A temporary connection failure must not erase the saved session or count as wrong credentials.

**Testing:** isolated startup/configuration tests; positive/negative JWT and profile API cases; current Kotlin auth/assessment/profile/plan tests; actual synthetic device/API route smoke. Never run a migration/reset against the owner's live DB as an implicit prerequisite.

**Acceptance:** one documented command sequence reaches the selected synthetic core flow or produces an actionable stage-specific failure; source/environment identity is recorded; token values and patient data are absent from artifacts; service/device route failure is distinguishable from auth/model/validation failure. A baseline cannot be declared passed solely from health status.

**Expected readiness improvement:** establish current T/F evidence for the specific exercised patient behaviors and narrow the scorecard's uncertainty. Remove environment ambiguity, not merely increase a percentage. Current GET failures must be resolved or accurately scoped first.

## Phase 1 — Repair review invariants and plan revisions

**Objective:** make approval and changes-requested states trustworthy. **Tasks:** P0-02. **Estimate:** **32–56 hours**.

**Dependencies:** phase 0; synthetic patient, independent verified doctor and assignment fixtures; agreed review/content schema. This is the first application-code repair.

**Files/modules:** `backend/apps/agentic_reports/services.py`, `views.py`, `models.py`, `generation.py`, `serializers.py`; `backend/agent_engine/services/report_workflow.py`, `report_validation.py`; relevant Django tests.

**Implementation steps:**

1. Add failing regression cases for the two confirmed source defects: revisions losing assignment/provenance and approval bypassing current validation/content invariants.
2. Refetch/lock the relevant plan lineage during decisions. Check authenticated active assignment, allowed transition, latest input versions and validation status within a consistent transaction.
3. Define an immutable approved snapshot/version/hash shared by REST and final rendering. Reuse the existing stronger workflow concepts rather than maintaining two conflicting approval definitions.
4. Preserve assignment and explicit input/run provenance on revision. Specify how feedback creates edited or regenerated content, and how prior reviews/final artifacts become stale.

**Testing:** request changes → new revision → same doctor's queue/detail; non-owner/unverified/unassigned access; duplicate/concurrent decisions; failed/stale/rejected plan approval; edits after approval; fresh vs old profile versions; content hash and lineage integrity.

**Acceptance:** the revised plan remains reviewable by the authorized assigned doctor, original history is retained, failed/stale content cannot become approved, and the final renderer consumes the same approved snapshot. No direct API/CLI path silently bypasses those rules.

**Expected readiness improvement:** eliminate D01/D02, connect C15's revision handoff and align the backend/standalone report model. Re-score affected I/G/R criteria only after the code and targeted checks support the change.

## Phase 2 — Complete doctor Android workflow and approved PDF delivery

**Objective:** close the main missing product journey. **Tasks:** P0-03 and P0-04. **Estimate:** **72–120 hours**.

**Dependencies:** phase 1 review contracts. PDF backend and mobile doctor work can be split after API agreement; effort remains additive. Preserve the debug draft route as a separate explicitly labeled feature.

**Files/modules:** Android `doctor/data/DoctorApiContract.kt`, `DoctorRepository.kt`, `doctor/viewmodel/DoctorViewModel.kt`, `doctor/ui/DoctorScreens.kt`, navigation and auth/session stores; backend `apps/doctors`, `apps/agentic_reports`; `agent_engine/services/final_report.py`, `final_report_content.py`; Android `network/AgenticApi.kt`, PDF DTO/repository/store/export modules.

**Implementation steps:**

1. Replace doctor sample data/local login toggles with real registration/login/profile/verification state and session restoration. Clearly distinguish pending credential review from approved access.
2. Connect assigned review queue/detail/actions with actual backend errors, loading states, input-version conflicts and feedback/edit handling.
3. Generate/store a private PDF from the immutable approved snapshot. Return authorized bytes or an appropriate authenticated artifact route; do not return a logical URI or self-referencing metadata as a PDF.
4. Add a release-enabled Android final-report download/open/share path using existing bounded private/public export infrastructure. Keep sample PDFs, draft PDFs and approved PDFs visually and contractually distinct.

**Testing:** doctor registration/pending/verified/revoked states; patient vs doctor roles; revision round-trip; approved PDF MIME/header/contents/hash/version; wrong owner, stale approval, duplicate finalization and filesystem errors; API 24–28 SAF and API 29+ Downloads; logout/account switch while downloading/sharing.

**Acceptance:** a synthetic patient completes assessments, an assigned verified doctor reviews/revises/approves on the real UI, and the patient retrieves the corresponding final PDF on a release-style configuration. Unapproved/stale/wrong-owner requests cannot obtain it. Demonstrate the whole flow, not just separately passing endpoint tests.

**Expected readiness improvement:** remove the mocked doctor and metadata-only final-delivery blockers; complete the decisive C14/C15/C18 integration chain. Full T/F credit still depends on the actual validated acceptance scope.

## Phase 3 — Qualify optional voice and OCR service paths

**Objective:** make selected external services reproducible and safely optional. **Tasks:** P0-05 and P1-05. **Estimate:** **40–80 hours**; omit this package from the defined core-only MVP.

**Dependencies:** phase 0; locatable OCR distribution, Tesseract/binaries, approved model caches, compatible HTTP/inference environments, and Windows speech-host decision. If these inputs are unavailable, keep the feature explicitly disabled and continue core work; do not fabricate readiness.

**Files/modules:** `scripts/local_vedamrit.py`, voice/OCR launchers; `backend/apps/voice_gateway`, `apps/medical_documents`; Android `voice/`, `document/upload/`; external `D:/vedamrit-voice-assistant/voice_service/`; restored versioned OCR service.

**Implementation steps:**

1. Record actual voice/OCR interpreter, package, model/binary and service contract identities. Pin trusted cached artifacts and model revisions; qualify compatibility before upgrades.
2. Qualify bounded readiness/startup, private authentication, queue/worker restart behavior and resource limits. Restore OCR only from a traceable distribution.
3. Exercise Hindi/English recording, synthesis, matching, explicit confirmation, language switching, session cancellation and typed fallback. Keep model output out of answer scoring.
4. Exercise medical upload → PostgreSQL queue/lease → private extraction → strict JSON validation → owned history/results/retry. Preserve unverified/review-required status.
5. If Hindi Whisper fallback is desired, change the profile contract deliberately and verify presentation/interpretation parity; its existing adapter is not automatic fallback.

**Testing:** synthetic WAVs and approved bilingual utterance fixtures; silence/noise/ambiguity, mismatched question bank, auth/expiry, timeout and killed worker; corrupted/encrypted/oversized document fixtures; lease expiry, duplicate upload/retry, stale revision, delete during processing, malformed upstream response.

**Acceptance:** reproducible cold/warm readiness and bounded failure behavior on the selected deployment; known engine/source/model identity; no private service credentials on Android; no unconfirmed answer saved; unverified OCR never silently changes planning inputs. Accuracy/latency claims need their own reviewed dataset/results, not mock tests.

**Expected readiness improvement:** resolve missing upstream evidence for C13 and qualify C07's runtime path; narrow unknown bounds. This does not implement optional OCR-to-profile clinical verification or Ollama dialogue.

## Phase 4 — Complete safety, identity, privacy and source-grounding policy

**Objective:** make the existing patient information flow safe and honest within an explicit wellness scope. **Tasks:** P1-01, P1-02, P1-03, P1-04. **Estimate:** **96–168 hours**.

**Dependencies:** phase 0, phase 1 approved-content design, product/privacy/retention decisions, and appropriate clinical/content reviewer availability. External review/waiting time is not included in developer-hours.

**Files/modules:** backend authentication/doctors serializers/settings; Android token/session/backup XML; consent/onboarding/profile UI/stores; new durable consent endpoints/model if chosen; food filtering/restrictions/nutrition/patient-context services; report projections; active RAG ingestion/retriever/lifestyle modules.

**Implementation steps:**

1. Define revocation/rotation/logout and endpoint limit policies; align doctor password validation with patient policy; preserve existing outage-safe restoration and patient isolation.
2. Implement intentional credential backup/transfer behavior and durable purpose/version/time/identity consent receipts and withdrawal effects. Remove unsupported UI integration/compliance promises; avoid preselected blanket consent.
3. Retain and qualify existing allergen/alias/ingredient/uncertainty filtering. Resolve target-calculation semantics, supported conditions, unknown-vs-none handling and consistent UI/PDF warnings; do not claim comprehensive medication/clinical rules from string matching.
4. Adopt one RAG support policy; preserve corpus/model/chunk provenance, distinguish retrieved-but-unverified citations, and evaluate a small reviewed relevance/support set. Do not add a generative LLM merely to call the workflow “agentic.”

**Testing:** invalid passwords/revoked tokens/limits; offline restore; backup/transfer/logout/account switching; consent persistence/withdrawal/old versions; peanut/groundnut/arachis, milk/whey and ingredient uncertainty, negation/non-allergen false positives, pregnancy/unknown inputs; same-patient/version JSON/UI/PDF; irrelevant/no-source retrieval fallback.

**Acceptance:** patient restrictions and unknown values survive every intended boundary; unsupported safety inputs block or request appropriate review; consent text matches stored behavior; source labels match actual support; authentication/privacy controls have explicit tested policy. This phase is a technical qualification, not a legal or clinical certification.

**Expected readiness improvement:** improve C04/C05/C10/C11/C12/C19 control completeness and reduce known safety/grounding gaps. Any claim of clinical validity remains out of scope until independently established.

## Phase 5 — Bound execution and automate end-to-end acceptance

**Objective:** make repeated runs, outages and regressions diagnosable. **Tasks:** P1-06 and P1-07. **Estimate:** **56–104 hours**.

**Dependencies:** phase 0 source-bound artifacts and phase 2/4 feature contracts. Basic CI design begins earlier; this package completes integration and recovery qualification.

**Files/modules:** generation services/status API/graph invocation, Android plan/request state, artifact storage, isolated PostgreSQL/voice/document runners, unit/API/device tests and new CI workflow/coverage configuration.

**Implementation steps:**

1. Measure cold/warm generation, peak resource use, query counts, retries and client timeout behavior. State service budgets from observed target hardware rather than invented p95 numbers.
2. Make generation retries/cancellation/restart transitions explicit and idempotent. Add a worker/checkpoint path if the measured execution model requires it; keep doctor review as an explicit authenticated human action.
3. Automate unit/negative API/contract/DB-concurrency tests and a full synthetic patient→doctor→final-PDF journey; add optional voice/OCR gates only when those features are enabled.
4. Save source/env/model/device identity and sanitized artifacts with each run. Add meaningful measured coverage for critical modules; distinguish mocks, model-backed checks, API tests and physical-device observations.

**Testing:** duplicate generation IDs, process death between claims/persistence/artifacts, timeouts, stale input edits, revoked session, full revision/approval/download loop, queue lease recovery, concurrent account isolation and error sanitization.

**Acceptance:** a documented clean environment can repeat the acceptance suite; failures identify a stage and preserve safety/ownership; required gates block bad releases; restart/retry does not duplicate or misattribute results/artifacts. A count of passing unit tests alone cannot certify the release.

**Expected readiness improvement:** replace broad Unverified T/F intervals with scope-bound current results and demonstrate recovery behavior. Recompute the scorecard; do not automatically add 35 points because one test command succeeds.

## Phase 6 — Qualify staging and public-release operation

**Objective:** prove the selected release can be deployed, protected, observed and recovered. **Tasks:** P1-08 and P1-09. **Estimate:** **80–136 hours**.

**Dependencies:** stable core acceptance, hosting/topology choice, credential/privacy/retention policy and operational owner. Optional voice/OCR services must either pass phase 3 or be absent from release claims/navigation. Windows System.Speech affects hosting choice; do not discover that dependency after choosing a Linux-only service plan.

**Files/modules:** production Django settings/entry point/server config, dependency/model provisioning, PostgreSQL roles/networking/migration process, private document/report storage, worker supervision, Android release signing/API URL configuration, deployment pipeline, sanitized logging/alerts and recovery runbooks.

**Implementation steps:**

1. Configure a production application server, environment-specific required secrets/DEBUG/hosts/TLS/proxy rules and private inference topology. Android release points to explicit HTTPS and has a protected signing process.
2. Provision least-privilege PostgreSQL and private files/artifacts with consistent backup/retention, controlled migrations and tested restore to an isolated environment. Enable purge only after policy approval and qualified reconciliation.
3. Add readiness/liveness and worker/inference/generation failure measurements, sanitized error correlation, restart/retry policy, alert routing and rollback/recovery instructions.
4. Produce signed release APK/AAB as appropriate, rehearse staged rollout and run the complete acceptance suite against the deployment through the actual Android client.

**Testing:** deployment checks against production settings; TLS/cleartext/host/proxy tests; authorization and credential revocation; private file access after logout/delete; backup restore and model provisioning; service death/restart; signed-build installation/upgrade and API 24–28/29+ PDF behavior.

**Acceptance:** all twelve production gates in the development audit have current evidence and an operational owner. Public release stays blocked if approval/artifact identity, private data, credential verification, restore or required enabled-service gates fail. Django explicitly recommends deployment checks, a production server rather than runserver, production DEBUG/secrets, HTTPS and backup/error-reporting review ([official deployment checklist](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)).

**Expected readiness improvement:** move from local-development capability to a qualified staged release. No readiness percentage can substitute for these gates.

## Effort, milestones and scope options

| Work package | Included tasks | Base hours |
|---|---|---:|
| Phase 0 | P0-01 | 24–40 |
| Phase 1 | P0-02 | 32–56 |
| Phase 2 | P0-03, P0-04 | 72–120 |
| Phase 3, optional to core MVP | P0-05, P1-05 | 40–80 |
| Phase 4 | P1-01 through P1-04 | 96–168 |
| Phase 5 | P1-06, P1-07 | 56–104 |
| Phase 6 | P1-08, P1-09 | 80–136 |
| **Full P0/P1 scope** | **5 critical + 9 high-priority tasks** | **400–704** |
| **Core care MVP without voice/OCR qualification** | **Full scope minus phase 3** | **360–624** |

Use **480–850 hours** for the full P0/P1 package with approximately 20% planning contingency, rounded. Base full-scope effort is approximately 50–88 eight-hour person-days; it is not an elapsed-date promise. Two developers cannot be assumed to halve the duration because environment/review/artifact contracts and external approvals are dependencies. P2/P3 optional work, clinical/legal review, procurement, operational waiting time and hosting cost are excluded. Confidence is Low–Medium until phase 0 resolves environment and service uncertainty.

## Fastest realistic controlled-demo path

For a synthetic-data hackathon presentation, target **48–80 developer-hours** to rehabilitate and rehearse the existing patient/text-assessment/development-draft flow, assuming the needed database/runtime/model assets are accessible. This is a limited subset, not completion of the care MVP:

- P0-01 baseline: 24–40 h.
- Selected core device/HTTP smoke and source-bound evidence from P1-07: 16–24 h.
- Explicit draft/example labels and disabling misleading doctor/store/OCR actions from P2-02: 8–16 h.

These are slices of existing task scopes and must not be added again to the full package. Voice may be demonstrated only after a fresh bilingual readiness/confirmation check; leave OCR out until its service is restored. Use synthetic accounts/data and label output as an educational draft. A successful demo does not complete doctor approval, final release delivery, privacy policy or recovery obligations. If runtime assets remain unavailable, even this estimate cannot guarantee a working demo.

## Milestone acceptance rules

**Demo:** current synthetic patient flow succeeds on the actual device; wrong-user/stale state is rejected; draft PDF bytes open/export; every shown optional service is rehearsed; examples/mocks/drafts are labeled; no false doctor approval claim.

**Core MVP:** real patient and real doctor clients use the same persisted versions; current restrictions/warnings are preserved; request-changes/review/rejection/approval transitions are correct; final approved PDF is downloadable; selected privacy/auth controls, current tests and reliable hosting/recovery are in place. Voice/OCR/store can remain explicitly out of scope.

**Public release:** all twelve production gates pass with current evidence, plus any included optional feature's acceptance. A source score, old screenshot or isolated unit-test summary cannot waive a gate.

## Work to postpone

Postpone commerce/payments, advanced LLM conversation, autonomous tool-calling agents, experimental disease diagnosis/screening exposure, automatic OCR-to-care merging, and a distributed infrastructure rewrite. Finish reachable controls selectively after the approved care journey works. Keep the established native Android/Django/ORM/state-graph design while correcting its missing contracts; no framework migration is justified by the present evidence.

**Immediate next task:** P0-01, a reproducible synthetic patient-flow baseline. **First application-code repair:** P0-02, review invariants and revision lineage. This sequence resolves current uncertainty before new feature work and directly attacks the two confirmed critical source defects.
