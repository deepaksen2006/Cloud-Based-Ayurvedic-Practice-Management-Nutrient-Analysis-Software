# Phase 8.1: gender normalization and legacy-plan compatibility

Implemented and tested 30 October 2026 (Asia/Calcutta). Scope: the Phase 8 capitalization issue only. Read the Phase 8 and Phase 7 reports and inspected Android profile input/storage/mapping, Django profile serializers/versioning, immutable assessment synchronization, plan generation/retrieval and PDF lineage checks.

## Root cause and reproduction

The issue was **case-sensitive snapshot hashing/profile versioning**, not a change to Dosha scores or a different gender interpretation by the agent engine.

1. Django's profile serializer accepted `Male` and stored that exact text in `PatientProfile.gender`, a character field without canonical case enforcement.
2. Android displayed supported values as `Male`/`Female`/`Other`, but its profile DTO mapper submitted lowercase values. A later onboarding/profile save changed the stored spelling to `male`.
3. `profile_payload()` copied the database spelling unchanged. `profile_version()` hashed that complete payload through `content_version()`, which normalizes JSON ordering/numbers but intentionally does not lowercase strings.
4. An existing `AgentRun.request_payload` retained the earlier profile snapshot and its original `runtime.profile_version`. `inputs_current()` compared that stored hash with the current profile hash. Different capitalization produced a different hash, making the old plan appear stale.
5. Plan serialization and generation-status responses exposed the old hash. Android's strict assessment/profile-version matching consequently excluded the plan; PDF lineage checks also blocked it.

The agent engine already accepted supported capitalization variants and normalized them for calculations. Its normalization occurred **after** the original profile snapshot/version had been created, so it did not prevent the mismatch. Canonical Prakriti/Vikriti/Agni assessment records contain the existing Kotlin results; this gender formatting change did not change their assessment IDs/content versions or scoring.

A new synthetic JWT/ORM regression was run before implementation. It created a legacy-capitalized plan snapshot, PATCHed only gender from `Male` to `male`, and asserted stable profile version/current plan status. It failed with two different hashes. Evidence: `output/voice-phase8-1/before-fix.txt`. After implementation, the regression passes as part of the final suite.

## Before and after

| Operation | Before | After |
| --- | --- | --- |
| Save `Male`, `male`, `MALE` | Database/hash could differ by caller | Supported values save as `male`; one profile version |
| Save `Female`, `female`, `FEMALE` | Same capitalization mismatch possible | Save as `female`; one profile version |
| Read an existing capitalized profile | Original spelling exposed/versioned literally | Canonical supported spelling/version returned; GET does not rewrite the row |
| Retrieve authentic legacy plan after case-only save | Stale; content/PDF withheld | Compatible canonical version returned; content/PDF available if all existing eligibility checks pass |
| Retry a legacy generation ID | Case-only fingerprint difference could conflict | Same authentic inputs reuse the original run/plan; no engine call or regeneration |
| Change male → female, weight, age or allergies | Invalidates old plan | Still invalidates old plan |
| Unknown/unsupported gender | Previously could be stored and later rejected by engine | New unsupported writes return 400; legacy unknown text stays visible and is never mapped to `other` |
| Missing/blank input | Unfinished profile | Remains unfinished; generation fails validation, with no implicit gender |

## Implementation and compatibility strategy

### Normalize only supported values

The new lightweight backend helper recognizes **male, female and other**, case-insensitively with surrounding whitespace trimmed. It returns every unsupported value unchanged; validation, rather than a guessed replacement, decides whether that value can be submitted.

- Django validates/canonicalizes an explicitly supplied gender before saving. GET serializes supported legacy spellings canonically without a database update. Missing PATCH fields retain their existing value. Blank is allowed for an unfinished profile; null/unsupported writes are rejected. An existing unknown value can still be read or retained during an unrelated partial update, but cannot be used to generate a plan until corrected explicitly.
- `profile_payload()` uses that same helper before profile hashing and new generation snapshots. Only the gender field receives this compatibility normalization. Other profile fields retain existing version semantics.
- The main backend's agent-engine contract reuses the same helper and retains its missing/unsupported-input errors. This is code in the **main Django repository's agent engine**, not a change to the separate Python voice assistant.
- Android now shares one supported-value helper across profile DTO submission/display and agentic request mapping. Known values use lowercase on the wire and the existing title-case dropdown labels. Unknown text is preserved for validation; it is never silently changed to Other. Android does not calculate or lowercase server hash strings.

### Preserve old snapshots and prove equivalence on read

`compatible_profile_version(run)` first checks that the saved profile snapshot still hashes to its **original declared version**. A missing or mismatched snapshot is not promoted to compatibility. Only after that integrity check does it compute a canonical gender-normalized version from a copy of the snapshot.

`inputs_current()` compares that compatible version with the current canonical profile version while retaining latest-assessment ID/version checks and verifying that the run belongs to the same patient/assessment. A supported case-only difference passes; a real gender or other profile change fails. Ownership checks on the endpoints remain in force.

Plan detail/list serialization and generation-status responses return the compatible version, so a client with the current profile response can compare matching canonical hashes. The existing plan-status-only endpoint keeps its existing fields; no new status schema is assumed.

**No stored plan, run snapshot, declared source hash, PDF, review status or assessment was rewritten.** The draft PDF's existing raw-snapshot integrity check remains unchanged; its provenance section continues to show the original source profile hash. This may differ from the canonical compatibility version returned by plan APIs for a legacy run. The values have different purposes: original archived provenance versus current semantic matching.

Generation retries likewise verify the original stored generation fingerprint against the actual saved payload, then compare normalized fingerprints. New fingerprints continue to describe the actual saved payload. Equivalent case-only retries reuse the existing record; genuine changes or corrupt fingerprints still return conflict. No background regeneration is introduced.

No migration, bulk normalization, database reset or change to doctor approval/draft eligibility was needed. Pending-plan PDFs still require the existing development preview, safety/validation and lineage gates. Final reports remain blocked without doctor approval.

## Files changed

All paths below are relative to `D:/VedAmrit`.

| File | Change |
| --- | --- |
| `backend/agent_engine/gender.py` (new) | Shared supported-only canonicalization; unknown values preserved. |
| `backend/agent_engine/contracts.py` | Use the shared helper; continue rejecting missing/unsupported engine input. |
| `backend/apps/agentic_reports/generation.py` | Canonical profile payload/version; verified read-only legacy compatibility; compatible generation status and idempotent fingerprint comparison. |
| `backend/apps/agentic_reports/serializers.py` | Canonical profile validation/representation and compatible plan detail/list profile versions. |
| `app/src/main/java/com/example/vedaahar/profile/PatientGender.kt` (new) | Shared Kotlin wire/display normalization for supported values. |
| `app/src/main/java/com/example/vedaahar/profile/PatientProfileRepository.kt` | Use shared gender normalization for DTO round trips. |
| `app/src/main/java/com/example/vedaahar/agentic/AgenticPlanRequestMapper.kt` | Reuse supported-only gender normalization; retain validation/version requirements. |
| `backend/apps/agentic_reports/test_gender_compatibility.py` (new) | Sixteen synthetic JWT/ORM/API regressions, including real in-memory PDF rendering from mocked-generation fixtures. |
| `backend/agent_engine/tests/test_gender_normalization.py` (new) | Three pure contract/normalization regressions. |
| `app/src/test/java/com/example/vedaahar/profile/PatientGenderTest.kt` (new) | Five Kotlin DTO/display/unknown-value/version-preservation regressions. |
| `docs/PHASE_8_1_GENDER_NORMALIZATION.md` (new) | This report. |

The existing 53-question bank, Kotlin scoring engines, assessment synchronization implementation, database models/migrations, PDF/approval rules and separate voice project were not modified. Unrelated working-tree changes were preserved.

## Validation results

| Check | Actual result |
| --- | --- |
| Pre-fix synthetic reproduction | 1 regression intentionally failed before implementation; case-only PATCH changed the profile hash |
| Final Android debug build | `:app:assembleDebug` succeeded with existing dependencies, offline Gradle |
| Android JVM suite | **275 passed**, 0 failures/errors/skips; includes 5 new gender tests and existing scoring/assessment/profile/plan/PDF tests |
| Django suite | **138 run: 135 passed, 3 skipped**, 0 failures; includes 16 new compatibility tests plus existing agentic, sync, draft PDF, gateway and authentication tests |
| Agent-engine unittest suite | **54 passed**, including 3 new normalization/contract tests |
| Canonical bank freshness | Exporter `--check` passed: 21 Prakriti, 21 Vikriti, 11 Agni; unchanged version `9585f34d5dd8313123e203a19d1e6d8215f8b31e8f0f2a3fd6b7af669909124b` |
| Physical device/instrumentation | **Not performed in Phase 8.1.** No APK installed and no phone assessment/session changed |

The three skipped Django cases are the existing opt-in real agentic graph/PDF smokes; they are not counted as passes. Generation in the new Django tests is mocked. JWT authentication, serializers, database persistence, case/version comparison, endpoint permissions and PDF rendering/text checks execute normally against the isolated in-memory test database. No live patient database, model download or external voice service is used by these regressions.

New Django coverage includes:

- Male/male/MALE and Female/female/FEMALE equivalence; explicit Other; canonical database writes and read-only legacy GET behavior.
- Authentic Male/FEMALE legacy plans through detail, list, status, generation recovery and PDF export. Original plan row and run snapshot remain unchanged.
- Legacy generation retry without another engine call/plan, repeatable raw-capitalized generation fingerprints and rejection of corrupt fingerprints.
- Genuine gender, weight, age and allergy changes still invalidating plans and blocking draft PDF export.
- Missing/blank, null, unknown and unsupported values; no default-to-Other behavior.
- Profile update followed by retry of the same canonical assessment submission: same assessment ID/version and one row; compatible plan remains current.
- Case-only profile update while generation is running; existing regressions continue covering genuine concurrent profile changes.
- Cross-patient detail/PDF/generation 404 responses, empty foreign plan lists and unauthenticated 401 responses. Final-report approval gate remains 409 for pending fixtures.

Evidence: `output/voice-phase8-1/before-fix.txt`, `django-tests.txt`, `agent-engine-tests.txt`, `android-tests.txt`, `android-summary.json` and `preservation.json`.

### Commands used

```powershell
# Main repository; no dependency resolution/downloads:
.\gradlew.bat :app:testDebugUnitTest :app:assembleDebug -PagenticApiBaseUrl=http://127.0.0.1:8000/ --offline
& .\backend\.venv\Scripts\python.exe -B .\scripts\export_voice_manifest.py --check
```

The Django run used `VEDAMRIT_SKIP_ENV_FILE=1`, `DJANGO_SETTINGS_MODULE=voice_gateway_test_settings` and `PYTHONPATH` containing the main `scripts` and `backend` directories. From `backend`, its existing `.venv/Scripts/python.exe -B manage.py test` ran these explicit modules:

```text
apps.agentic_reports.test_gender_compatibility
apps.agentic_reports.tests
apps.agentic_reports.test_assessment_sync
apps.agentic_reports.test_draft_generation
apps.agentic_reports.test_draft_pdf
apps.voice_gateway.tests
apps.authentication.tests
```

From `backend`, the same existing interpreter ran `-B -m unittest discover -s agent_engine/tests` with `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1`.

## Remaining risks and rollout notes

- Restart any Django process using `--noreload` to load the changed source. The debug APK was built but not installed; this phase makes no live backend or physical-device acceptance claim. Phase 8's earlier phone results do not validate this new code automatically.
- A client caching a pre-normalization profile hash may need the existing health-profile reload/save flow once after backend upgrade. Keep strict version matching; do not replace cached hashes by guessing, reset assessments or regenerate an existing plan. Profile, plan and generation responses then agree on the canonical version. Old exported PDFs remain dated snapshots with original provenance; they are not silently replaced.
- Unsupported legacy text is preserved for review and is not inferred to mean a supported gender. New unsupported writes are now rejected earlier at the profile API; clients needing additional supported categories require an explicit product/contract decision.
- Compatibility does not excuse an altered snapshot, genuine profile change, different/latest assessment, missing authorization, failed safety checks or absent doctor approval. Previously stale plans caused by such changes remain stale.
- The full canonical profile still participates in versioning; this phase normalizes only supported gender spellings. Other formatting/versioning policies and the Phase 8 safety-schema warning are outside this fix.

No packages were installed, no existing records or assessment progress were reset, and no plan was overwritten, deleted or automatically regenerated. The protected backup was never accessed. Stop after Phase 8.1; no subsequent phase was started.
