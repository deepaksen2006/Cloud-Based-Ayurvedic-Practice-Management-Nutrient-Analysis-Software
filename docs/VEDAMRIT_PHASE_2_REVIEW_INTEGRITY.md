# VedAmrit Phase 2 — doctor review and revision integrity

**Date:** 6 November 2026 (Asia/Calcutta). **Project:** `D:/VedAmrit`. **Status: Phase 2 complete against the scoped automated acceptance criteria.** Final suites: **979 passed, zero failed/errors, five OCR skips**. Phase 3 has not begun. Remaining limitations below are explicit; this is not public-release certification.

This implements the user's Phase 2 scope, corresponding to P0-02 in the earlier roadmap. The [Phase 1 baseline](VEDAMRIT_PHASE_1_BASELINE.md), [development audit](VEDAMRIT_DEVELOPMENT_AUDIT.md), [pending tasks](VEDAMRIT_PENDING_TASKS.md), and [roadmap](VEDAMRIT_DEVELOPMENT_ROADMAP.md) were reviewed first. Existing local source changes were preserved. No deployment, production-data access/writes, or migrations against the configured application database were performed.

## Root causes and repair

| Defect | Exact original cause | Implemented behavior |
|---|---|---|
| D01: approval bypassed integrity checks | `record_doctor_review()` accepted every enum value, inserted a review, and overwrote `doctor_status`. It did not reauthorize the doctor, check active assignment, inspect current assessment/profile/generation, bind content/version, enforce a transition, or lock the decision target. `finalize_report()` and public labels trusted the status alone. | One persisted review contract rechecks identity/access under locks, requires the reviewed version/fingerprint, blocks technical failures and stale inputs, records immutable review evidence, and checks approval freshness at read/finalization boundaries. |
| D02: revisions lost assignment/provenance | `create_plan_revision()` omitted assignment and defaulted `agent_run` to `None`; `AgentRun` had a one-to-one plan relationship. It silently selected the latest parent even when an older parent was supplied. Request-changes committed the decision and revision in separate transactions. | A revision preserves assignment, assessment, shared original generation run, lineage and exact parent, and references its originating review. Stale parents conflict. Decision plus child creation commit or roll back together. |
| Copied output appeared to be a correction | Feedback-only revision creation copied the content/validation without expressing that edits were still outstanding. | Copied revisions explicitly require an update and cannot be approved. Supplied diet/lifestyle edits create a new version and receive fresh technical validation. They never inherit a copied PASS. |
| Approval presentation could become stale | Detail/list/status serializers, draft labels and final-report reads treated raw `APPROVED` as sufficient even after input/content changes. | A current approval must match the persisted content, latest lineage version, latest assessment/profile, active assignment and current verified reviewer. Invalidated approval is exposed as `CHANGES_REQUESTED`, with `approval_current=false`; historical decisions remain intact. |

The existing standalone agent-engine workflow already bound approval to content, but did not authorize the persisted REST workflow. Its report/draft technical validators are now reused by Django. The offline engine console remains an offline tool: its dictionary-based approval does not grant a Django approval or final-report entitlement.

## Security and transaction controls

- Both the doctor account and `DoctorProfile` must be active; `is_verified` and `verification_status=VERIFIED` must agree. A doctor cannot review their own patient report. Identity comes from the authenticated request, never a submitted doctor ID.
- The assignment must be active, have no end timestamp, belong to the report's patient, and name the reviewing doctor. Doctor reads and queues enforce the same patient/assignment relationship. Unauthorized object access returns 404; missing doctor qualification returns 403.
- Every decision requires the exact positive `version` and 64-character lowercase SHA-256 `content_fingerprint` obtained from the report. Missing/malformed preconditions return 400; stale values and closed transitions return 409. An older version cannot silently target its newer revision.
- Approval requires a completed, owned generation run; authentic saved profile/assessment snapshots; the latest canonical assessment and matching profile version; an unchanged report fingerprint; and the latest version in its lineage.
- Technical validation reuses `draft_failures()` and `validate_report_state()`, checks stored failures, structured lifestyle entries and existing daily calorie-target tolerance. Failures cannot be overridden by acknowledging warnings. Review warnings require explicit `acknowledge_warnings=true`; doctor detail exposes the recalculated checks/warnings.
- Locks are acquired for patient/reviewer account rows in ascending primary-key order, then the plan, doctor profile and assignment. This serializes review with authenticated profile edits, canonical assessment submissions, doctor verification/account deactivation, and other decisions. Nullable joins are not locked implicitly during administrator assignment.
- Approval, rejection and revision services use `transaction.atomic()`. Request-changes includes both its review event and child version in that transaction. The lineage/version uniqueness constraint remains; a new partial constraint preserves one generation root per agent run.
- Final-report metadata creation is idempotent and rechecks current authorization, approval, fingerprint and review ID under locks, including when a metadata record already exists. Old metadata remains historical and is not returned as current approval.
- Ordinary writes to a reviewed version's content are rejected; use a new revision. Model save checks use locks so a stale in-memory object cannot overwrite reviewed content after a competing approval. Review records reject ordinary model/queryset updates and deletion.

The locking behavior follows Django's [transaction documentation](https://docs.djangoproject.com/en/5.1/topics/db/transactions/) and [row-locking API](https://docs.djangoproject.com/en/5.1/ref/models/querysets/#select-for-update). Actual concurrency evidence below comes from PostgreSQL transactions, not SQLite behavior.

## Review state transitions

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Approved: current inputs + exact version/content + verified assignment + valid review
    Pending --> Rejected: authorized explicit rejection
    Pending --> ChangesRequested: request changes and create child atomically
    Approved --> ChangesRequested: explicit correction and new child
    Approved --> StaleApproval: inputs/content/access/reviewer changed or newer revision exists
    ChangesRequested --> NewPendingVersion: child preserves assignment and provenance
    NewPendingVersion --> Approved: actual edits validated and explicitly reviewed
    NewPendingVersion --> ChangesRequested: further edits create another version
    Rejected --> [*]
    StaleApproval --> [*]
```

`ChangesRequested` closes the old version; it does not reopen it for approval. Rejection is terminal for that version. Duplicate approval and approval-to-rejection attempts conflict. Corrections after approval use request-changes and a new version. `StaleApproval` is a read-time invalidation: the stored historical decision remains auditable, while public `doctor_status` is `CHANGES_REQUESTED` and final-report access is blocked. Changed patient inputs require a fresh canonical generation; this implementation does not silently rebase an old report.

## Revision lineage and audit evidence

```mermaid
flowchart LR
    A[Canonical assessment] --> G[Original completed AgentRun]
    G --> V1[Original plan v1]
    V1 --> R1[Review event: changes requested]
    R1 --> V2[Child plan v2]
    V2 --> R2[Review event: further edits]
    R2 --> V3[Child plan v3]
    V3 --> R3[Review event: approved exact v3 fingerprint]
    V1 -. same generation provenance .-> G
    V2 -. same generation provenance .-> G
    V3 -. same generation provenance .-> G
    D[DoctorAssignment history row] -. preserved reference .-> V1
    D -. preserved reference .-> V2
    D -. preserved reference .-> V3
```

Each version retains `lineage_id`, sequential `version`, exact `parent_plan_id`, and exposes `original_plan_id`. The child records `origin_review_id`; the referenced event retains reviewer, decision, timestamps, feedback/comments, reviewed version/content fingerprint, assessment/profile fingerprints, generation and assignment IDs, doctor revision, prior status, warning acknowledgment and the technical-validation fingerprint. Assignment/reviewer IDs at decision time remain recorded even if an administrator later changes an assignment record.

Versions share the original immutable generation reference rather than cloning `AgentRun` and its patient snapshot. Revision content is versioned, while audit provenance adds identifiers/hashes rather than another patient medical-information blob. Existing `PROTECT` relationships retain referenced versions/reviews. Detail responses provide version-specific review history and parent/origin links; there is no new cross-patient history endpoint.

## Files changed and migration

The exact task delta, separated from pre-existing uncommitted work, is retained in [phase2-changes.patch](../build/phase2-review-20261106/phase2-changes.patch); [source hashes](../build/phase2-review-20261106/phase2-source-manifest.json) identify the 12 changed/new code files.

| File | Change |
|---|---|
| [review_integrity.py](../backend/apps/agentic_reports/review_integrity.py) | Central identity, content binding, freshness, validation, locking and effective approval rules |
| [services.py](../backend/apps/agentic_reports/services.py) | Transactional decisions/revisions and idempotent bound finalization |
| [models.py](../backend/apps/agentic_reports/models.py) | Shared generation provenance, fingerprints, revision origin, immutable reviewed content/audit guards and root uniqueness |
| [views.py](../backend/apps/agentic_reports/views.py) | Pass review preconditions, atomic changes request, assignment controls, protected current final metadata |
| [serializers.py](../backend/apps/agentic_reports/serializers.py) | Preconditions, checks/history/lineage metadata and freshness-aware status/labels |
| [generation.py](../backend/apps/agentic_reports/generation.py) | Strengthened ownership and saved canonical assessment-content matching |
| [draft_pdf.py](../backend/apps/agentic_reports/draft_pdf.py) | Block superseded draft versions |
| [tests.py](../backend/apps/agentic_reports/tests.py) | Adapt old approval fixtures to authentic persisted inputs, assignments and explicit review preconditions; preserve assertions |
| [test_review_integrity.py](../backend/apps/agentic_reports/test_review_integrity.py) | 47 authorization, integrity, lineage, rollback, validation and real graph acceptance tests |
| [test_review_concurrency.py](../backend/apps/agentic_reports/test_review_concurrency.py) | Six PostgreSQL races/lock tests |
| [test_review_migrations.py](../backend/apps/agentic_reports/test_review_migrations.py) | Forward/reverse/forward legacy-root migration rehearsal |
| [0004 migration](../backend/apps/agentic_reports/migrations/0004_doctorreview_content_fingerprint_and_more.py) | Five additive fields, shared run FK and one-root constraint |

Migration `0004_doctorreview_content_fingerprint_and_more` adds plan content/origin fields and review version/content/provenance fields, changes `WellnessPlan.agent_run` from one-to-one to a foreign key, and adds `unique_root_plan_agent_run`. `AgentRun.wellness_plan` remains a compatibility property returning the generation root for retry/status callers; the version collection is `wellness_plan_versions`.

It is a **schema-only migration**. Existing approvals are not retroactively certified or assigned invented hashes. Legacy blank-bound plans and version-zero review evidence remain historical; regenerate a current bound report before reviewing. Missing historical assignment/generation provenance is not guessed or backfilled. The migration ran only in Django-created disposable test databases; it has not been applied to the configured application database.

## API compatibility

Patient routes retain their existing URLs and response structure with additive integrity/history fields. Existing enum strings remain supported; stale approval is deliberately downgraded in public responses. The Phase 1 text/native-scoring/draft generation and PDF paths remain in scope for regression.

Doctor write endpoints deliberately tighten their contract. Fetch detail, review the exact content and technical warnings, then send:

```json
{
  "version": 3,
  "content_fingerprint": "<64-character fingerprint from that report>",
  "acknowledge_warnings": true,
  "feedback": "Synthetic reviewed decision"
}
```

The fingerprint placeholder must be replaced with the actual value; it is not a valid request itself. `request-changes` additionally requires nonblank feedback and optionally accepts `diet_plan` / `lifestyle_plan` edits. No edits means an explicitly unfinished copied revision. Assessment changes and replacement generation-run IDs are not accepted as review edits. Existing doctor callers that omit preconditions must be updated; silently accepting those writes would retain the defect. Real Android doctor integration remains a subsequent task.

## Verification evidence and results

All database writes used a **new task-owned PostgreSQL 18.6 cluster**, loopback port **64493**, application database `phase1_review_1507d687b758`, and Django-created `test_booking_phase1_review_1507d687b758` databases. The name is retained from the reusable isolation harness; it does not indicate use of Phase 1 data. The original `.env` was bypassed, credentials were generated in memory, models were cache-only/offline, and Chroma used a copied reference index. Voice/OCR services were not started.

| Final suite/check | Passed | Failed | Errors | Skipped | Evidence |
|---|---:|---:|---:|---:|---|
| Final full Django + agent-engine suite | **631** | **0** | **0** | **5** | [JSON](../build/phase2-review-20261106/backend-final.json), [log](../build/phase2-review-20261106/backend-final.log) |
| Android debug JVM, forced fresh execution | **348** | **0** | **0** | **0** | [Summary](../build/phase2-review-20261106/android-unit.json), [47 XML suites](../build/phase2-review-20261106/android-unit-xml/), [build log](../build/phase2-review-20261106/android-jvm.log) |
| Targeted review/legacy persistence/API/concurrency/migration run (overlaps full suite) | **91** | **0** | **0** | **0** | [JSON](../build/phase2-review-20261106/review-final-targeted.json), [log](../build/phase2-review-20261106/review-final-targeted.log) |
| Migration drift check | **PASS: no changes detected; exit 0** | — | — | — | [Log](../build/phase2-review-20261106/migration-check.log) |

The final full backend suite executed **636 tests in 212.224 seconds**. Together with 348 Android JVM tests, the final nonoverlapping total is **984 executions: 979 passed, 0 failed, 0 errors, 5 skipped**. All 54 new review/concurrency/migration cases passed, including the opt-in real graph review/revision case. The targeted 91-case run took **69.034 seconds** and overlaps the full run; it is not counted again. The five final skips are exclusively the unavailable live OCR methods. The [machine-readable final summary](../build/phase2-review-20261106/final-summary.json) records totals, source identity and cleanup.

The 54 new tests comprise 47 review cases, six PostgreSQL concurrency cases and one migration case. The targeted run enabled the real graph test. It generated a real RAG-backed report through the authenticated Django test API, approved it, created/validated/reapproved an edited child version, denied the superseded parent's final metadata, then denied the child's metadata after a patient input change. The final metadata response is JSON; this does not claim approved PDF byte delivery.

Phase 1 regressions include registration/login/JWT tests; native scoring and patient-account isolation JVM tests; persisted canonical assessment/profile/version behavior; opt-in real graph/RAG cases; and actual draft PDF creation/parsing/download/ownership/stale-input cases. The Android suite ran with `--rerun-tasks`; XML timestamps are **2026-11-06 12:19:53–12:20:05 UTC** (17:49:53–17:50:05 IST). **No Phase 2 device instrumentation or physical-device journey was performed.** The Phase 1 phone result remains historical evidence for Phase 1 only.

### Acceptance matrix

| Required behavior | Automated evidence |
|---|---|
| Verified, active, assigned, non-self doctor only | Anonymous/patient/unverified/inactive/account-disabled/wrong-doctor/self-review/inactive-ended-cross-patient assignment cases |
| Exact version and current content | Missing/malformed identifier/precondition cases, wrong version/hash, in-place content mutation and new assessment/profile cases |
| Relevant changes invalidate approval | Public detail/list/status lose approval; stale content is not labeled Doctor Reviewed; existing final metadata is blocked after input/content/access changes |
| Revision lineage and review provenance preserved | v1→v2→v3 chain, original/parent IDs, shared run, assignment, originating event, version/fingerprint/actor/time assertions |
| No copied correction or validation bypass | Feedback-only child blocked; malformed/empty/calorie-invalid content blocked; valid corrections revalidated; warnings require explicit acknowledgment |
| Audit history survives | Append-only model/queryset guards, protected references, preserved original validation and chronological decisions |
| Invalid/rejected/outdated transitions fail | Terminal rejection, duplicate approval, approved-to-reject conflict, superseded parent conflicts |
| Atomicity | Injected revision-save failure leaves no review/child and preserves the parent's pending state |
| Concurrent requests remain consistent | Duplicate approval: 200+409; duplicate revision: 201+409; approval/rejection: 200+409; approval/revision history follows a valid serial order; profile race never leaves current approval |
| Locks actually apply | A held PostgreSQL patient-row lock prevents the competing review from completing until released |
| Migration behavior | Forward/reverse/forward retains a synthetic legacy root without inventing current approval |

### Earlier attempts, kept separate

- The initial regression fixture lacked a persisted canonical assessment and triggered the existing stale-profile guard: five setup errors, not evidence of the five target defects. After fixing the fixture, **five tests failed against the original implementation** and then **all five passed after repair**. [Corrected red result](../build/phase2-review-20261106/red-review-corrected-fixture.json), [first green result](../build/phase2-review-20261106/green-review-initial.json).
- An expanded intermediate run passed **75/75**; the initial review/concurrency run passed **44/44**. These overlap subsequent suites and are not added to final totals.
- The first full run executed **633: 627 passed, 1 failed, 0 errors, 5 skipped**. Its failure was a mocked voice-client constructor expecting port 8765 while this phase's disabled-service harness used port 1. The test environment's URL was restored to the Phase 1 mock setting; no voice application fix or service startup was performed. [Raw result](../build/phase2-review-20261106/backend-full.json). Two administrator-assignment regressions and the real review/revision case were added before the final full run.
- OCR live methods remain explicitly unavailable because the external checkout/interpreter is absent. Mock document tests are not evidence of real OCR extraction. No skips were used to conceal a review-integrity failure.

## Remaining limitations and risks

- This establishes application authorization, version/content freshness, revision lineage and audit controls. It does not certify clinical correctness, model accuracy, or the authenticity of real-world doctor credentials beyond the existing independent verification workflow.
- Reviewer profile revision changes conservatively invalidate existing approval, including some nonclinical profile edits. A new bound version/generation and review is required; automatic resurrection of an old approval is not implemented.
- Audit guards protect normal application paths. Privileged direct SQL, database-owner actions, alternate ORM base managers or bespoke bulk writes can bypass model guards. There is no database tamper-evident ledger or cryptographic signature infrastructure. Such access must remain controlled operationally; this task did not change database roles or production infrastructure.
- Historical raw `doctor_status` is retained for audit; consumers must use the protected serializers/current-approval checks. New code must not infer approval from a raw enum or bypass the review services.
- Legacy incomplete approvals/revisions require an explicit regeneration/adoption policy before deployment. This migration does not invent missing medical/review evidence or repair production records.
- The approved report endpoint still returns bound JSON metadata, not approved PDF bytes. Real doctor Android identity/queue/review actions and release-approved PDF delivery remain unimplemented integration work. The standalone PDF engine is not that REST/mobile delivery path.
- Five real OCR checks remain blocked by the absent external repository. Hindi voice reliability and package/Python drift from Phase 1 are unchanged. The installed backend remains Python 3.13.14 / Django 5.1.4 rather than the declared Python 3.12 / Django 5.2.18 environment; packages were not upgraded.
- No Phase 2 device verification, production/staging deployment, load/availability benchmark, backup/restore qualification, release signing or public-release certification was performed.

## Rollback and safe reproduction

Preserve the [task delta](../build/phase2-review-20261106/phase2-changes.patch), source manifest, logs/results and original `before/` copies before cleaning ignored build artifacts. Revert only Phase 2 changes; the workspace contained substantial pre-existing edits and must not be reset wholesale.

Schema downgrade to `0003` reintroduces one-to-one generation provenance. It is **not safe to reverse blindly once several versions share a run**: restoring that unique constraint will fail. The migration test covers only a legacy root with no shared revisions. A real rollback requires a reviewed database snapshot/forward recovery plan that preserves history; do not delete revisions/audit rows merely to make downgrade succeed. Code and schema must be rolled back together. No rollback was executed against the configured application database.

The retained [runtime harness](../build/phase2-review-20261106/runtime.py) refuses to reuse a cluster directory, binds PostgreSQL to loopback on a non-5432 port, bypasses `.env`, and creates disposable test databases. To replay, use a fresh `build/phase2-review-<nonce>` directory with the retained settings/runner/runtime and unchanged source/cache identities. Do not restart it against its retained `pgdata`. Its `request.json` contains a task tag and `manage.py` argument array; [full-suite-request.json](../build/phase2-review-20261106/full-suite-request.json) records the explicit module labels that avoid the repository's namespace-discovery issue. Replays opt into real graph cases with `RUN_AGENTIC_REAL_SMOKE=1`; missing OCR is recorded separately.

The Android regression command, from the project root, was:

```powershell
.\gradlew.bat --offline --no-daemon '-Pandroid.builder.sdkDownload=false' :app:testDebugUnitTest --rerun-tasks
```

**Cleanup:** the owned PostgreSQL cluster stopped with exit **0** after all test databases were destroyed. No listener remains on its port 64493; the existing port-5432 instance was left running. No Django HTTP, voice or OCR service was started by this phase; no ADB mapping or device installation was changed. The synthetic PDF generated under `backend/build` was moved into the ignored evidence directory. The Phase 1 reference report and all source outside the documented task delta were preserved. [Runtime lifecycle](../build/phase2-review-20261106/runtime.json).

**Recommended next task, after review:** implement authorized **approved-version PDF byte delivery** from the exact current reviewed content/fingerprint, with stale/foreign/rejected/version-conflict tests and immutable artifact identity, then connect the real doctor Android workflow to these review preconditions. This is a recommendation only. **Phase 3 has not started.**
