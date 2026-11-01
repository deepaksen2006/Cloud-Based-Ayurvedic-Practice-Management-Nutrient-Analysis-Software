# Phase 9: full voice-only assessment validation

Prepared 30 October 2026 (Asia/Calcutta).

**Status: COMPLETE. Verified voice-only confirmations in the fresh run: 53/53 (English 49, Hindi 4; Type Instead 0).** Resumed 31 October 2026. The user explicitly requested a fresh synthetic account while preserving the earlier account's five saved answers. Those five are excluded from this run. The original preparation and earlier resume findings below remain historical; see the latest fresh-run entries at the end. No earlier mixed-input assessment is counted toward this run.

<!-- phase9-final-outcome:start -->
## Final outcome - 31 October 2026

**COMPLETE for the defined end-to-end completion rules.** OnePlus CPH2619 / Android 15 (API 35), dedicated synthetic patient, main `com.vedamrit` app. All 53 actual spoken answers were reviewed and explicitly confirmed. No Type Instead answers count toward this run. Phase 9 stopped after the checks below; no Phase 10 work was started.

| Stage | Actual result | Evidence in `output/voice-only-phase9/` |
| --- | --- | --- |
| English/Hindi physical speech | 49 English + 4 Hindi accepted spoken answers, 53 total; all complete question/options audio user-attested | `live-ledger.json`, per-question proposal/confirmation artifacts |
| Canonical choices and persistence | 21 Prakriti + 21 Vikriti + 11 Agni choices retained exactly once in 3 patient-scoped receipts | `checkpoint-53-native.json`, `final-preservation-and-workflow.json` |
| Prakriti native parity | Pitta-Vata; scores Vata 7 / Pitta 9 / Kapha 5; percentages 33.3 / 42.9 / 23.8 | `checkpoint-53-scoring-parity.json` |
| Vikriti native parity | Native dominant Kapha; scores 11 / 13 / 13; all Low; percentages 14.3 / 21.4 / 21.4; tie behavior unchanged | Same native comparison |
| Agni native parity | Mandagni; Mandagni 5 / Vishamagni 4 / Samagni 2 / Tikshnagni 0; no mixed pattern | Same native comparison |
| Actual restart/session restoration | Force-stop/reopen preserved all 53 choices/results, same JWT patient, completed onboarding skipped | `checkpoint-53-restart-and-preservation.json` |
| Android to Django synchronization | SYNCED to new assessment **#5**; exact native content and version match; fresh patient had 0 assessments and now has 1 | `android-django-sync.json`, `before-full-assessment-sync.json` |
| Personalized agentic generation | One Android Generate tap produced plan **#5**, bound to assessment #5/current profile; 7 days, 28 meals, 45 food portion entries, 3 personalized lifestyle recommendations | `phone-plan-generation-result.json`, `plan-personalization-and-security.json` |
| Existing local retrieval/model runtime | Real existing embedding model loaded with downloads disabled; 1,532 local embeddings, 5 retrieved passages; no mocked generation | `agentic-offline-model-validation.json`, plan RAG metadata |
| Personalized PDF export | Actual phone file in **Downloads/VedAmrit**, 56,217 bytes, 9 pages; correct patient/plan/assessment, 7 day sections and 28 meal headings | `phone-pdf-download.json`, `phone-pdf-content-verification.json` |
| PDF visual inspection/opening | All 9 pages rendered/reviewed; user explicitly confirmed correct opening, name, plan and draft label on OnePlus | `pdf-render-validation.json`, `phone-pdf-human-verification.json` |
| Patient isolation | Other synthetic JWT cannot list current assessment or use its signed voice context (404); plan/detail/draft PDF remain inaccessible (404 with required development-preview header) | `patient-isolation-live.json`, plan security evidence |
| Existing records preserved | All 13 original clinical preference hashes unchanged after completion and export; no pre-existing assessment/plan overwritten, no app-data/database reset | `final-preservation-and-workflow.json` |
| Approval restrictions | Doctor **PENDING**, validation **REVIEW_REQUIRED**; AI draft warning on every PDF page; unapproved final-report request **409** | Plan/PDF/security evidence |

### Automated tests and their scope

| Suite/check | Result | Scope |
| --- | --- | --- |
| Latest Django gateway/auth/sync/plan/PDF/gender regressions | **144 run: 141 passed, 3 skipped** | Isolated in-memory test database, mocked generation/inference; optional real smokes remain skipped |
| Latest agent-engine unit tests | **54 passed** | Existing deterministic fixtures/mocks, not 54 live plans |
| Latest Python voice-service regressions | **79 passed** | Model-free/mocked adapters, endpoints, workers/import isolation and CLI regression |
| Route watcher regressions after guard correction | **6 passed** | Model/device-free routing/ownership guard tests |
| Earlier Phase 9 Android JVM run | **290 passed** | Existing retention/onboarding/voice/scoring regression run; not claimed rerun in the final continuation |
| Earlier isolated OnePlus instrumentation run | **7 passed** | Native fixtures/Compose/storage/scoring checks, separate test app; not physical speech |
| Native scoring parity checkpoints | **21, 42 and 53 passed** | Separate offline compilation/execution of unchanged Kotlin engines with actual retained choices |
| Final canonical bank exporter check | **PASS: 21/21/11** | Offline, original bank/source hashes unchanged |

The latest four automated suites total **283 tests run, 280 passed, 3 skipped**. Earlier Android runs, repeated executions, per-question observations and native parity invocations are not added to that total. Actual physical voice/plan/PDF checks are separate evidence.

### Recognition, recovery and practical limits

- All 53 final choices mapped to canonical IDs and were saved only after explicit approval. At least **63 captures/recording uploads and 10 repeat/control attempts** are documented. Some per-row retry totals are unknown; no exact overall ASR accuracy/error rate is claimed.
- Question 31 needed one real retry after a strict no-match. Questions 35 and 41 each had a user-attested retry after a no-candidate observation. Their unsuccessful attempts were never saved. Original unexpected text/audio was not retained, so unsupported root-cause claims are avoided.
- The physical ambiguity control remained inconclusive; deterministic ambiguity/negation/incidental-number regression tests passed. Silence produced a false transcript ("Thank you") but no canonical candidate and no accepted answer. This was a guarded rejection, not successful no-speech classification.
- Question 9's speech/audio/confirmation was user-attested and supported by gateway/native persistence evidence, but its proposal was not directly inspected before the user confirmed. No synthetic recording was counted as human speech.
- Actual USB/network failures recovered without answer loss. The first final PDF-control query timed out before any Download tap; no export was falsely counted. The Windows venv launcher PID initially differed from the actual Django listener. The watcher correctly refused that stale guard; authenticated validation of listening PID **23712** allowed safe ADB reverse restoration, with no additional Django restart. Download was then triggered once and verified.
- The plan retains the existing **significant dietary restrictions is unknown** warning. It is an AI-generated draft, not clinical clearance or a doctor-approved report. Three of 45 valid food entries omit optional per-food ranking reasons; the entries still contain actual food IDs, quantities and nutrition. No warning was suppressed, profile changed, or plan automatically regenerated.
- Question TTS request latencies were not captured for every live question. The 13.482-second generation observation includes client scheduling/polling and is not a server-only latency measurement. Earlier model/timing probes remain separately scoped.

### Runtime and changes

The existing Windows System.Speech/MMS, Whisper/IndicConformer and Django JWT gateway were retained. Private inference stayed at `127.0.0.1:8765`; Android used Django port 8000 only. No internal credential reached Android or this report. One justified local Django restart enforced `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` and disabled model telemetry before real RAG generation. The existing cached embedding model and store worked offline. The local `.env` file's hash was unchanged during this restart; release security and dependencies were not changed. Voice inference PID **17764** was reused. The actual Django listener is **23712** (the launcher was 23560).

Validation additions in this continuation: `scripts/NativeVoiceScoreParity.kt`, `scripts/validate_voice_score_parity.py`, this report and per-step evidence in `output/voice-only-phase9/`. The helper invokes existing Kotlin functions and adds no scoring formula/questionnaire. Earlier authorized Hindi catalog/review and confirmed-choice retention changes are documented below and in `PHASE_9_HINDI_QUESTION_PLAYBACK.md`. Unrelated working-tree changes were preserved. Protected backup `D:/VedAmrit - Copy` was never accessed. No packages or weights were installed/downloaded.

Temporary route watchers were stopped after completion. Healthy Django/private inference services were left running; no app data or existing report was deleted. If USB reconnects later, use the existing local startup instructions and reapply ADB reverse to Django:

```powershell
& 'C:/Users/Care/AppData/Local/Android/Sdk/platform-tools/adb.exe' -s 6dea27cd reverse tcp:8000 tcp:8000
```

Do not reverse/expose port 8765. If Django must be started later, set the offline flags above only in that local process and use the existing `backend/.venv`/documented configuration. Do not print credentials. Do not start duplicate healthy model workers.

PDF: `Downloads/VedAmrit/VedAmrit_Diet_Plan_5_v1_1793446709123_5ea8765c.pdf`.
SHA-256: `c1ce130ddfd0ac5c6e5a99601a43a7388b60416a836586fa528bd3d2d7a950df`.
Actual user confirmation: **"PDF opens correctly; patient, plan and draft label match."**

All eight completion rules are recorded as passed in `phase-9-final-result.json`. Coverage limitations above remain explicit. There is no outstanding blocker for the defined end-to-end workflow. Subsequent sections preserve the chronological evidence and earlier partial statuses; they do not override this final result.
<!-- phase9-final-outcome:end -->

## Scope and starting evidence

Read the Phase 9 restoration, Phase 8 end-to-end, Phase 8.1 gender normalization, Phase 7 stabilization and integration-plan reports. Inspected the actual native voice progress store, patient partitioning, gateway routes, debug connection override and local service configuration. The current user-requested validation scope governs this report; the older roadmap's Phase 9 implementation label is not treated as completed work.

The earlier Phase 8 run used two physical microphone answers and 51 Type Instead answers. It is useful regression evidence, but does not satisfy this voice-only run. Restoration-report English/Hindi recognition and English playback results are also prior evidence, not new Phase 9 physical tests.

## Services and authentication

Existing healthy processes were reused. No process, worker, database or service credential was replaced or restarted for this preparation.

| Check | Actual preparation result |
| --- | --- |
| Normal Django | Existing PID 10644, `0.0.0.0:8000`; active app's normal development database |
| Private inference API | Existing PID 14636, `127.0.0.1:8765`; remains private |
| Private `/api/v1/health` | HTTP 200 |
| Private `/api/v1/capabilities` with configured internal credential | HTTP 200 |
| Private capabilities without credential | HTTP 401 |
| Django `/api/voice/capabilities/` with new test patient's JWT | HTTP 200; synchronous-v1 protocol |
| Django capabilities without JWT | HTTP 401 |
| Hindi IndicConformer | Ready |
| English faster-whisper `base.en` | Ready |
| Hindi MMS TTS | Ready |
| English Windows System.Speech | Ready |
| Whisper Hindi fallback / Ollama profile | Disabled, unchanged; no substitute enabled |

Health and capability probes do not constitute fresh ASR/TTS inference or microphone tests. No synthetic microphone recording was generated in this preparation. Internal credentials and JWTs were kept out of report artifacts and command output.

The separate earlier isolated Django instance remains on `127.0.0.1:8000` (PID 30244). It is not this run's backend. The app's canonical origin remains `http://172.16.106.25:8000/`, with the existing debug-only socket override to computer LAN address `10.61.21.174`. Patient storage identity is unchanged. ADB reverse was checked and is empty: blindly reversing phone localhost to computer localhost would target the wrong Django/database. The current app uses its working LAN route. No inference port was reversed.

Inspected `ApiClient` and Gradle configuration: the connection override requires `BuildConfig.DEBUG` and the matching canonical origin; the release override is empty. No release security configuration was changed.

## Dedicated patient and OnePlus resume point

- Connected OnePlus **CPH2619**, Android API **35**, ADB serial `6dea27cd`.
- Created a new synthetic test account through normal registration/login and prepared an explicitly fictional profile through its authenticated profile API. Its display name is **Voice Only Synthetic Patient**.
- Signed out normally from the previous account, then signed into the new account through the real app UI. Completed consent/profile onboarding normally. No app data was cleared or APK installed.
- Force-stopped and reopened the app. Its new test-patient session restored to Home without repeated onboarding, then navigated Home → Dosha Test → Voice Based Assessment.
- Verified the initial prompt matches the authenticated manifest: **“What is your skin usually like?”** Screen progress is **0 of 53 answers confirmed**, with no transcript or candidate. No playback, recording or confirmation was started.
- The new patient's authenticated assessment and plan lists are both empty. Its Android draft has zero answers.
- Compared hashes of **11 pre-existing clinical preference files** before/after account preparation: all unchanged. Authentication/session state intentionally changed through normal login. This is a local-file preservation check, not a claim of a full database-wide audit.
- No assessment or plan creation/update request was sent during preparation. Existing assessments were not selected for editing, overwritten, deleted or regenerated.

Synthetic login details are kept only in an access-restricted local build directory referenced by `build/voice-only-current/path.txt`. They are not included here or in public evidence. Preserve this fixture and the existing phone session when resuming; do not register another account or reset progress automatically.

## Canonical bank and pending question ledger

Authenticated manifest version:

```text
9585f34d5dd8313123e203a19d1e6d8215f8b31e8f0f2a3fd6b7af669909124b
```

The manifest is a read-only export of the authoritative Kotlin bank, not a replacement questionnaire. No bank or scoring code was changed.

| Global questions | Component | Pending physical confirmations |
| --- | --- | --- |
| 1–21 | Prakriti | 21 |
| 22–42 | Vikriti | 21 |
| 43–53 | Agni | 11 |

`output/voice-only-phase9/live-ledger.json` contains 53 individually numbered pending rows, each with component/question ID, language, playback verification, recognition result, canonical option, retry count, explicit confirmation and next-question status. All speech counts are zero; unexercised retry/advancement fields are null. Checkpoints at questions 21, 42 and 53 are pending.

During the live run, record a row only from observed physical speech, reviewed canonical proposal, explicit user confirmation and advancement. Do not infer voice provenance from final answer maps. Native component completion clears that component's editable draft after saving its result; retain each confirmed question's evidence in the ledger before crossing the component boundary. Do not export raw audio or unnecessary transcript content.

## Tests executed during this preparation

| Suite | Actual result | Mode |
| --- | --- | --- |
| Android debug JVM | **278 passed**, 0 failed/errors/skipped | Re-executed `:app:testDebugUnitTest --rerun`; dependencies up to date; existing unit tests, not physical speech |
| Django gateway and Phase 3 contract | **38 passed**, 0 failed | Isolated in-memory test database; mocked inference/socket contract fixture |
| Python service | **79 passed**, 0 failed | Model-free/mocked adapters, endpoints, isolation and worker regressions |
| Local voice launcher | **5 passed**, 0 failed | Model-free launcher regressions |
| OnePlus preparation | Connected, normal account switch/onboarding, force-stop session restoration and zero-answer voice screen verified | Actual physical device operated through ADB; no microphone test |

Commands from `D:/VedAmrit`, using existing environments:

```powershell
& .\gradlew.bat :app:testDebugUnitTest --rerun --offline --console=plain

$env:VEDAMRIT_SKIP_ENV_FILE='1'
$env:PYTHONPATH='D:\VedAmrit\scripts'
Push-Location backend
& .\.venv\Scripts\python.exe -B manage.py test apps.voice_gateway.tests apps.voice_gateway.test_phase3_contract --settings=voice_gateway_test_settings --noinput
Pop-Location

Push-Location D:\vedamrit-voice-assistant
& .\.venv\Scripts\python.exe -B -m unittest discover -s tests/service -v
Pop-Location
& .\backend\.venv\Scripts\python.exe -B -m unittest discover -s scripts -p test_local_voice_launcher.py -v
```

Test environment overrides above belong only to the test shell; do not use them to start the normal Django server. No new Android instrumentation suite, full scoring comparison or live model-inference sweep was run in this preparation.

## Live validation still required

| Required stage | Status for this new run |
| --- | --- |
| Physically spoken, explicitly confirmed answers | **0/53** |
| Type Instead answers | **0**; must remain zero |
| English/Hindi coverage and successful recognitions | Not attempted |
| Recognition failures/retries | Not exercised; no accuracy/retry-rate claim |
| Ambiguity, silence, Retry | Pending on physical microphone |
| Network/service errors and recovery | Pending for this run; automated regressions passed |
| Background/reopen during an answered assessment | Pending; only zero-answer session restoration checked |
| All 53 persisted exactly once | Pending |
| Live-answer parity with native Prakriti/Vikriti/Agni scorers | Pending |
| Django assessment synchronization and cross-patient isolation | Pending end-to-end; authenticated empty state and existing-file preservation checked |
| Seven-day/28-meal personalized plan and lifestyle recommendations | Not generated |
| Current-assessment lineage, draft label and final doctor-approval restriction | Pending live workflow |
| PDF saved to Downloads/VedAmrit and opened on OnePlus | Not attempted |

## Resume instructions

1. Recheck device connectivity, LAN address, authenticated gateway capabilities and the private service. Reuse healthy services. If unavailable, follow `PHASE_9_VOICE_RESTORATION.md`; do not launch the disposable Phase 6 database harness or bypass authentication.
2. Confirm the phone is still signed into **Voice Only Synthetic Patient** and inspect this account's existing progress before any action. Resume its first unanswered question; never clear data or reset answers. The current verified point is question 1, 0/53.
3. When the user is ready, use short supervised batches. For question 1, select English input, tap **Play English question** and listen to the complete prompt/options. Tap **Record answer**, physically speak the intended choice for the fictional patient, then **Stop recording**. Leave the transcript and proposal visible for verification. The user must review the proposed option and explicitly confirm it; never force an incorrect option. Check exactly one-question advancement and update the ledger.
4. For a Hindi answer, play the English question first, then select Hindi input and record the real spoken choice. Hindi clinical question playback remains disabled until reviewed translations exist. Do not invent translations. Language switching clears an unconfirmed candidate.
5. Exercise negative/recovery cases without confirming an ambiguous or invalid response. Retry the same unanswered question. Never use Type Instead to complete this voice-only run.
6. Checkpoint at 21, 42 and 53, preserving confirmed choices and evidence. After all 53, compare complete results using the actual existing Kotlin engines, verify authenticated synchronization and isolation, then generate and inspect the personalized plan/PDF through the existing workflow. Preserve draft labels and doctor approval restrictions.

No attempt should be marked successful from synthetic audio, historical evidence, an HTTP 200 alone or a filled answer map without physical-speech provenance. If interrupted, save observed progress and document the precise blocker instead of marking complete.

## Files and stop point

Created this report and local evidence under `output/voice-only-phase9/`: service health, authenticated manifest, final gateway checks, device preparation/restoration checks, existing-clinical-file hashes, test logs/JVM summary and pending 53-row ledger. A restricted build-only fixture holds the synthetic account login. No application source, scoring, questionnaire, Python voice-service implementation, dependency, production security or protected backup was changed.

The original preparation stopped when the user deferred live participation. The user has now requested resumption; current findings follow. Phase 9 remains incomplete.

## Resume: 31 October 2026

The phone was initially disconnected and both application services were stopped. PostgreSQL was running. After the user connected/unlocked the OnePlus, started the documented private voice launcher and normal Django server using the existing environments, local credentials and normal database. No packages or weights were installed/downloaded. The four configured model profiles completed cold initialization and authenticated private capabilities returned **200 / ready**. Django authenticated capabilities returned **200**, unauthenticated capabilities **401**, and the manifest matched the preserved bank version. No existing healthy process was restarted.

The computer's Wi-Fi address changed from `10.61.21.174` to `10.223.237.174`; the installed debug app still targeted the old socket address. Built the debug APK with the command-line override **`-PagenticApiConnectHost=127.0.0.1`**, preserving canonical origin `http://172.16.106.25:8000/` and its patient partitions. Only the normal Django instance now listens on port 8000; the older isolated instance is not running. Configured ADB reverse **tcp:8000 → tcp:8000**, targeting that normal backend. No inference port was reversed. Release configuration and application source were unchanged.

Compared the installed and new APK signing certificates, then used `adb install -r` under the user's existing main-app update authorization. No uninstall or data clear. All **11 original clinical preference-file hashes remained unchanged** before/after installation. The app restored its session and reached the actual voice screen through Home → Dosha Test → Voice Based Assessment.

The active account was checked against the existing dedicated fixture by inspecting only its JWT identity in memory; no token was printed or exported. It is the same dedicated patient, but now has **five saved answers**, rather than the original zero. The native draft contains valid canonical choices `prakriti:1=B, 2=C, 3=A, 4=C, 5=B`; the screen shows **5 of 53**. No confirmation was performed by the agent during resumption. These choices alone do not prove microphone input, language, playback or explicit review. Asked the user whether all five were physically spoken/reviewed/confirmed without Type Instead and which language/playback coverage they represent. Until clarified, the ledger's verified voice count remains **0** and none of these answers is reset or silently counted.

Fresh automated checks: **278 Android JVM tests passed**, debug APK build succeeded; **38 Django gateway/contract tests passed** on the isolated test database; **79 model-free Python service tests passed**. These are additional executions on 31 October, not fresh physical speech or completed-assessment evidence. No source fix was needed. Cold startup and changing local network configuration are operational issues.

Evidence: `resume-network.json`, `resume-health.json`, `resume-existing-draft.json`, `resume-jvm-summary.json`, `resume-android-build.txt`, `resume-django-tests.txt`, `resume-python-tests.txt` under `output/voice-only-phase9/`. Model/Django startup logs remain in the restricted build fixture directory. The original zero-answer preparation files are retained with their original meaning.

At that point, services were ready and the five saved answers were preserved pending the user's decision. The user subsequently selected a fresh account, as recorded below.

### Fresh-run decision, 31 October

The user explicitly selected **“Start a fresh test account; preserve these five.”** Created a separate synthetic account, **Voice Only Fresh Test Patient**, using normal registration and authenticated profile APIs. Its assessment and plan lists were empty, authenticated voice capabilities returned 200, and the canonical bank version matched. No prior assessment/profile/plan was edited or deleted.

Archived the earlier ledger as `preserved-unverified-five-645998ef.json`, retained its restricted login fixture, and created a separate restricted fixture for the new account. `build/voice-only-current/path.txt` now points to the new fixture; its `prior-fixture-path.txt` retains the old location. `live-ledger.json` now contains 53 pending rows for the fresh account, with zero confirmed speech or typed answers. The prior five canonical choices remain in the archived evidence and prior account, never counted as new speech. See `fresh-account.json` for the non-secret setup results.

Signed into the fresh account through the normal app login and completed its consent/profile flow. Checked the active JWT identity against this new fixture in memory without exporting the token. The OnePlus now displays **0 of 53 answers confirmed**, question 1, with the canonical skin prompt. All **13 existing clinical preference files** from immediately before account switching remained unchanged, including the previous account's five-answer draft. No recording, playback or confirmation was initiated by the setup script. A transient empty UI-automation dump interrupted setup; rereading the UI and continuing the visible consent flow recovered it without an app change or another account creation. Evidence: `fresh-clinical-before.json`, `fresh-phone-ready.json`.

Requested the first physical English answer: user plays/listens to the complete English question/options, records a chosen numbered option for the fictional patient, stops recording and leaves its transcript/proposal **unconfirmed** for inspection. Awaiting that interaction. The fresh run still has **0/53 confirmed spoken answers**, no typed answers and no claimed recognition/playback result yet.

#### Question 1, first physical attempt

The user reported a visible proposal after the requested physical speech step. Actual OnePlus inspection verified the fresh account identity, a displayed transcript (21 characters; raw text not exported), **no canonical candidate**, a disabled Confirm button and **zero saved draft answers**. The screen subsequently showed “No answer selected. Replay the question, retry or use Type Instead.” This is an unaccepted recognition/interpretation attempt, not a confirmed answer or service-unavailability failure. The full-playback attestation and intended option were not yet supplied, so no exact-transcription or playback-success claim is made.

Recorded one physical attempt with zero confirmations in the ledger. Asked the user to tap Retry, hear the complete English question, say a clear intended numbered option, then leave the result unconfirmed and report the intended number, audio coverage and proposal/error. No incorrect option was forced, no Type Instead control was used by the agent, and no answer was saved. Evidence: `question-01-proposal.json`; retry remains pending. No application change was made from this single observation.

#### Question 1 retry proposal

The user identified intended option **1**. Actual phone inspection found a new transcript matching an expected numbered-choice control phrase after punctuation/case normalization, canonical proposal **A**, and an enabled Confirm button. The candidate's displayed native label is “Dry or rough skin that absorbs oil quickly.” The dedicated patient's draft still contained **zero saved answers**. No error message was visible. Raw transcript text was not exported. Evidence: `question-01-retry-check.json`.

Updated the ledger with two physical attempts, one retry and a valid candidate matching user intent; this is still **0/53 confirmed**, not a saved answer. Asked the user to review and tap Confirm exactly once, stop on question 2, and separately attest whether the full question/options audio was heard. Explicit confirmation, advancement and playback attestation remain pending.

#### Question 1 confirmation and advancement

The user explicitly approved the reviewed answer and reported “Confirmed once; question 2 opened,” also attesting complete English question/options playback. Device inspection initially differed: the same dedicated account still had zero stored answers and showed question 1. No confirmation was counted from the chat report alone. Full-screen inspection found the original canonical A proposal still pending, transcript visible and Confirm enabled, with no save-error message. After explaining the action, applied the user's explicit A confirmation using **one guarded Confirm tap**, only after checking the draft was empty and the candidate still A. The native draft then contained exactly **`prakriti:1=A`**, and the UI advanced to the canonical hair question with **1 of 53 confirmed**. No additional question was answered.

This resolved the confirmation discrepancy; it does not establish a persistence defect or prove why the earlier tap was not observed. The controlled confirmation succeeded with existing code. An initial diagnostic read returned non-XML and was reread successfully; no token content was logged. No crash, authentication bypass, data reset or application fix was required.

Question 1 evidence: real user speech, valid canonical A after **one retry / two observed attempts**, user-reviewed explicit confirmation, full audio attested, native persistence and exactly one advancement checked. See `question-01-confirmation-investigation.json`, `question-01-confirmation-check.json`, `question-01-confirmed.json` and the ledger. The fresh run now has **1/53 verified spoken confirmations**, English 1 / Hindi 0, Type Instead 0. No historical or synthetic answers were added.

Requested question 2 as a physical Hindi input check: play the native English question/options fully first, then select Hindi and record a numbered choice. Hindi clinical question playback remains disabled. The user must review the proposed option and explicitly approve it before a guarded confirmation; a mere option number is not permission to save. Question 2 is pending and unanswered.

No plan, PDF or subsequent phase has been started. Continue only this fresh account; preserve all earlier accounts and progress.

## Hindi playback task steering

The user paused the question 2 Hindi input step and explicitly requested complete Hindi question/option presentation and playback support, with translations prepared for human review. Implemented a separately versioned 53-question/169-option Hindi presentation catalog and an explicitly labelled local draft preview; production rejects the unreviewed catalog. See [Hindi playback implementation and validation](PHASE_9_HINDI_QUESTION_PLAYBACK.md) and [the complete bilingual review sheet](PHASE_9_HINDI_TRANSLATION_REVIEW.md).

The fresh voice-only run remains **1/53 confirmed**, with the earlier five-answer account preserved and excluded. No new answer was confirmed during this work. Native English bank/scorers and existing clinical-file hashes remained unchanged. Full assessment validation will resume only after the requested human translation/audio verification; automated rendering, simulated interpretation and generated WAVs are not added to its physical spoken-answer count. Phase 9 is not complete.

The user subsequently confirmed hearing the complete Hindi hair question and all three options on the OnePlus. Gateway synthesis returned 200; native progress remains **1/53**, question 2 unconfirmed, all 15 clinical-file hashes unchanged. This sample playback is recorded separately from full-catalog human translation approval. An unconfirmed Hindi microphone regression was requested; no additional assessment confirmation is authorized by that check.

The requested physical Hindi recording then matched “विकल्प दो” after normalization and proposed canonical **B** for question 2, with the matching Hindi label and confirmation available. Transcription and interpretation returned 200. The proposal was **not confirmed**: native storage is still only question 1=A, and all 15 clinical-file hashes remain unchanged. This regression is logged in the question 2 row with physical attempt 1 and retry 0; confirmed speech count remains **1/53**. Awaiting actual human review of the complete Hindi translation draft before treating it as approved or resuming the remaining confirmations.

### Exact-catalog user approval and resume point

The user explicitly answered **“I reviewed every item and approve this exact version”** to the all-53-question/169-option review request for hash `6d802888bc579650aafef5b2088c898b0012157fde76e149be9506e167076bc1`. Recorded that real approval, its scope and timestamp in `hi.review.json`; translated wording and canonical bank bytes are unchanged. This is user translation approval, not an assessment-answer confirmation or doctor/report approval.

Reviewed-path checks passed: **53 Django tests**, **287 Android JVM tests**, live catalog/capabilities approved with preview false, unauthenticated catalog 401, and reviewed Hindi MMS synthesis 200. Earlier 79 Python service and six OnePlus instrumentation tests were not redundantly rerun for metadata-only approval changes. After normal phone restart, reviewed Hindi loads without the draft banner. Native question 1=A and all 15 clinical-file hashes remain unchanged; confirmed count is **1/53**.

The old unconfirmed question 2 B proposal cleared during the explicitly explained metadata refresh. It was not saved or counted. Its successful microphone evidence remains in the diagnostic artifact and row history. Requested a fresh real spoken question 2 answer and separate explicit confirmation before any save. The original 53-question voice-only task is still incomplete; no further phase, plan/PDF generation or automatic answer confirmation was started.

### Question 2 confirmed; question 3 pending

The user replied **“confirm”** to the fresh question 2 recording/review step. Before any save, inspected the actual fresh-account proposal: a new nine-character Devanagari transcript, canonical **B**, matching Hindi label and enabled Confirm, with native storage still exactly question 1=A. Applied the explicit confirmation with one guarded tap. Native storage then contained exactly **`prakriti:1=A, prakriti:2=B`**, and the UI opened the canonical Hindi movement question with **2 of 53 confirmed**. No Type Instead selection or additional confirmation was used.

The question 2 row records two physical attempts: the successful earlier unconfirmed Hindi diagnostic, then the fresh recording after review-metadata refresh. Its one repeat was needed because the old proposal cleared during that refresh; it is **not an extra recognition failure**. Complete Hindi audio for the same unchanged translation hash was already explicitly attested by the user. Evidence: `question-02-current-proposal.json`, `question-02-confirmed.json`, `live-ledger.json`.

Current resume point: **question 3, 2/53 saved**, English 1/Hindi 1, Type Instead 0. Requested complete Hindi playback, physical speech, reviewed proposal and distinct confirmation for question 3. All later scoring/sync/plan/PDF checks and checkpoints remain pending.

<!-- phase9-live-progress:start -->
## Completed live progress

All entries below belong to the fresh synthetic patient. Earlier preparation/resume counts elsewhere in this report are historical.

| Question | Component | Speech | Canonical option | Documented captures/uploads | Documented repeats | Confirmed / persisted | Complete audio | Next opened |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | prakriti | en | A | 2 | 1 | yes | user attested | yes |
| 2 | prakriti | hi | B | 2 | 1 | yes | user attested | yes |
| 3 | prakriti | hi | B | 1 | 0 | yes | user attested | yes |
| 4 | prakriti | hi | A | 1 | 0 | yes | user attested | yes |
| 5 | prakriti | hi | C | 1 | 0 | yes | user attested | yes |
| 6 | prakriti | en | A | 4 | 3 | yes | user attested | yes |
| 7 | prakriti | en | A | 3 | 2 | yes | user attested | yes |
| 8 | prakriti | en | C | 1 | 0 | yes | user attested | yes |
| 9 | prakriti | en | B | 1 | 0 | yes | user attested | yes |
| 10 | prakriti | en | A | 1 | 0 | yes | user attested | yes |
| 11 | prakriti | en | B | 1 | 0 | yes | user attested | yes |
| 12 | prakriti | en | B | 1 | 0 | yes | user attested | yes |
| 13 | prakriti | en | B | 1 | 0 | yes | user attested | yes |
| 14 | prakriti | en | B | 1 | 0 | yes | user attested | yes |
| 15 | prakriti | en | B | 1 | 0 | yes | user attested | yes |
| 16 | prakriti | en | B | 1 | 0 | yes | user attested | yes |
| 17 | prakriti | en | A | 1 | 0 | yes | user attested | yes |
| 18 | prakriti | en | C | 1 | 0 | yes | user attested | yes |
| 19 | prakriti | en | C | 1 | 0 | yes | user attested | yes |
| 20 | prakriti | en | C | 1 | 0 | yes | user attested | yes |
| 21 | prakriti | en | A | 1 | 0 | yes | user attested | yes |
| 22 | vikriti | en | not_at_all | 1 | 0 | yes | user attested | yes |
| 23 | vikriti | en | not_at_all | 1 | not independently logged | yes | user attested | yes |
| 24 | vikriti | en | not_at_all | 1 | not independently logged | yes | user attested | yes |
| 25 | vikriti | en | not_at_all | 1 | not independently logged | yes | user attested | yes |
| 26 | vikriti | en | not_at_all | 1 | not independently logged | yes | user attested | yes |
| 27 | vikriti | en | very_often | 1 | not independently logged | yes | user attested | yes |
| 28 | vikriti | en | not_at_all | 1 | not independently logged | yes | user attested | yes |
| 29 | vikriti | en | not_at_all | 1 | not independently logged | yes | user attested | yes |
| 30 | vikriti | en | somewhat | 1 | not independently logged | yes | user attested | yes |
| 31 | vikriti | en | not_at_all | 2 | 1 | yes | user attested | yes |
| 32 | vikriti | en | not_at_all | 1 | not independently logged | yes | user attested | yes |
| 33 | vikriti | en | not_at_all | 1 | not independently logged | yes | user attested | yes |
| 34 | vikriti | en | somewhat | 1 | not independently logged | yes | user attested | yes |
| 35 | vikriti | en | somewhat | 2 | 1 | yes | user attested | yes |
| 36 | vikriti | en | somewhat | 1 | not independently logged | yes | user attested | yes |
| 37 | vikriti | en | not_at_all | 1 | not independently logged | yes | user attested | yes |
| 38 | vikriti | en | not_at_all | 1 | not independently logged | yes | user attested | yes |
| 39 | vikriti | en | not_at_all | 1 | not independently logged | yes | user attested | yes |
| 40 | vikriti | en | not_at_all | 1 | not independently logged | yes | user attested | yes |
| 41 | vikriti | en | not_at_all | 2 | 1 | yes | user attested | yes |
| 42 | vikriti | en | very_often | 1 | 0 | yes | user attested | yes |
| 43 | agni | en | vishamagni | 1 | not independently logged | yes | user attested | yes |
| 44 | agni | en | mandagni | 1 | not independently logged | yes | user attested | yes |
| 45 | agni | en | vishamagni | 1 | not independently logged | yes | user attested | yes |
| 46 | agni | en | mandagni | 1 | not independently logged | yes | user attested | yes |
| 47 | agni | en | vishamagni | 1 | not independently logged | yes | user attested | yes |
| 48 | agni | en | samagni | 1 | not independently logged | yes | user attested | yes |
| 49 | agni | en | mandagni | 1 | not independently logged | yes | user attested | yes |
| 50 | agni | en | samagni | 1 | not independently logged | yes | user attested | yes |
| 51 | agni | en | mandagni | 1 | not independently logged | yes | user attested | yes |
| 52 | agni | en | vishamagni | 1 | not independently logged | yes | user attested | yes |
| 53 | agni | en | mandagni | 1 | 0 | yes | user attested | completion screen |

**53/53 actual spoken answers confirmed and persisted; English 49, Hindi 4, Type Instead 0.** Three completed receipts retain exact 21/21/11 choices once; full audio user-attested for each. All native scores match separate execution of the existing Kotlin engines, and actual app restart restored the completed assessment. Django assessment #5 matches all native results. Android generated current plan #5 with seven days, 28 meals and three lifestyle recommendations; its actual nine-page draft PDF was saved to Downloads/VedAmrit and explicitly confirmed opened by the user. Earlier data preservation checks passed.

The ledger documents at least **63 microphone captures/recording uploads and 10 repeat/control attempts**. Some per-row retry totals are not independently logged, so these are documented lower bounds rather than a measured ASR failure rate. Question 9 was user-confirmed before direct proposal inspection and remains qualified. Physical ambiguity coverage and silence-transcription limitations below are not relabeled as passed recognition tests.

Final evidence: `phase-9-final-result.json`, `final-preservation-and-workflow.json`, `phone-pdf-human-verification.json`, `plan-personalization-and-security.json`, `checkpoint-53-scoring-parity.json` and `live-ledger.json` under `output/voice-only-phase9/`.

<!-- phase9-live-progress:end -->

## Verified retention defect before the first component checkpoint

After question 5, inspected completion storage before proceeding toward question 21. `AssessmentSyncStore.componentCompleted()` clears the completed component's editable draft. Vikriti/Agni result JSON retains answer maps, but `PrakritiResultStore` saves scores/classification/count only, so its 21 individual choices would no longer be available from app storage after completion. This would prevent the required exact-choice persistence audit. No live question-21 completion was claimed; the issue was reproduced in a separate synthetic instrumentation fixture.

Added an explicit retention assertion to the existing isolated native 53-answer/scorer test. Before the fix, it **failed once as expected** at “All 53 canonical choices must survive component draft clearing,” after the existing scoring assertions passed. Evidence: `retention-before-fix.txt`. These generated test choices are not microphone evidence and never count toward the live run.

Small fix: new `VoiceAnswerReceiptStore` validates complete component maps against `NativeVoiceQuestions`, saves canonical IDs/choices in app-private, patient-partitioned preferences, and deduplicates identical maps without replacing previous receipts. It is called by `AndroidVoiceProgress.accept()` before the last editable answer advances and before result stores clear that component's draft. A failed receipt commit prevents advancement and leaves the partial draft intact. No question wording, scoring formula, result serialization, Django model/API, translation catalog or inference implementation changed.

Receipts contain no recordings, transcripts or question-bank copy. They record confirmation in the voice-assessment screen, **not proof of microphone input**: Type Instead uses that screen too. Physical speech provenance remains separately established by this live ledger and observations. Older results are not backfilled by inferring answers from scores. New receipts are local Android retention only; the existing Django contract continues to synchronize the authoritative native results, not a new raw-answer payload. No server-side raw-answer archive is claimed.

Validation after the fix:

- **290 Android JVM tests passed**, including complete-map validation, stable receipt identity, deduplication keys and invalid/missing canonical answers.
- **7 isolated OnePlus instrumentation tests passed**, 41.708 s. The native fixture retained all **53 synthetic choices across three receipts**, preserved existing scorer results, rejected cross-patient/logged-out writes and avoided duplicates. A forced commit-failure fixture retained its prior 20 answers and did not advance or generate a result. Other existing Hindi/UI/confirmation tests passed.
- Canonical exporter `--check` passed with the original digest and 21/21/11 counts. The user-approved Hindi catalog bytes/hash are unchanged.
- Rebuilt normal debug APK, checked signing identity, installed with `-r` under existing authorization, no data clear. Existing synthetic JWT session restored at **5/53**, unanswered Hindi appetite question 6. **All 15 clinical-file hashes from immediately before this upgrade remained unchanged**, including the current five-answer draft. Actual live receipt creation is still pending completion of each component and will be checked at the live checkpoints; synthetic retention success is not a claim that 53 real answers already exist.

Changed for this fix: `voice/VoiceAnswerReceiptStore.kt` (new), `voice/AndroidVoiceProgress.kt`, `src/test/.../voice/VoiceAnswerReceiptTest.kt` (new), and the existing `VoiceAssessmentDeviceTest.kt`. Evidence: `retention-regressions.txt`, `retention-jvm-summary.json`, `retention-device-regressions.txt`, `retention-main-build.txt`, `retention-main-upgrade.json`. Backend/Python code was unchanged, so their prior **53 Django / 79 Python** regressions were not redundantly rerun or counted as new executions.

## Recovery checks at five confirmed answers

The main APK upgrade/reopen restored the same authenticated test patient, exact five choices and unanswered question 6. This is actual partial-assessment restart recovery, not only the earlier zero-answer startup check.

Attempted a controlled network fault by removing only the phone's development `tcp:8000` reverse mapping, with unconditional restoration in `finally`. The first warm-connection attempt did not expose a visible error; an existing connection may have remained usable. It was **not counted as a failure-handling pass**. Repeated after closing only the Android app's connection: Home did not appear within the five offline UI snapshots, so the voice request could not be reached in that attempt. Restored reverse mapping, normally reopened the app, and reloaded Hindi question 6 over the restored route with **all five answers preserved**. No healthy Django/model process was restarted, no data was cleared and no answer was changed. A voice-specific error was not observed; that physical fault coverage remains incomplete rather than being called a pass. Evidence: `network-recovery-at-five.json`. Existing mocked service/network-error regression results are separate.

Asked for a real physical ambiguity control on unanswered question 6: full Hindi playback, then “विकल्प एक या विकल्प दो”, leave the result visible and **never confirm it**. This is a deliberate negative control, not an intended final choice. Confirmed count remains **5/53**; ambiguity/silence checks and the final question 6 answer remain pending. The user was told not to confirm any proposed option during this control.

### Question 6 Hindi ambiguity-control result

The user reported completing the recording and hearing the complete question audio. The device displayed a nine-character single-choice Hindi transcript matching **“विकल्प एक”**, with no “या”/second choice, and canonical **A** with Confirm enabled. The requested ambiguous phrase was **not** delivered in the ASR output, so this did **not** exercise the deterministic ambiguity branch. It is a speech/utterance mismatch, not evidence that the interpreter accepts a transcript containing both choices. Without retaining the raw recording, model error versus incomplete/clipped utterance cannot be resolved from this evidence alone. No model was substituted/downloaded and no parser/scoring change was made.

As explicitly required for this negative control, the agent did **not** confirm A. The exact prior five choices remained unchanged. The review/confirmation barrier prevented an unintended final answer, but genuine physical ambiguity handling still needs verification. Evidence: `question-06-ambiguity.json` and the question 6 row. This is one planned control attempt, not a sixth confirmed answer.

The complete Hindi playback and successful transcript/proposal observed after network restoration also demonstrate subsequent live gateway recovery; the earlier lack of a displayed voice-error remains documented separately. Requested a deliberate English repeat using the existing Whisper path: Retry → English input/full audio → “Option one OR option two” → stop, **never confirm**. English selection is an explicit test-language change, not a silent Hindi-engine fallback. Silence and the final intended question 6 answer remain pending.

### English ambiguity repeat: clarification required

The user reported complete English audio and the recording. Device inspection again found a single-choice transcript: 20 characters, containing one but neither two nor “or”, canonical **A**, enabled Confirm and no ambiguity message. The same five native choices remain unchanged and **no confirmation was performed**. Thus neither physical attempt has yet delivered the requested two-choice utterance to the interpreter; neither is called a successful ambiguity rejection. Evidence: `question-06-ambiguity-english.json`.

Asked the user whether both choices were actually spoken in the same recording or only one choice. Inspected actual ASR/recording code while awaiting clarification: English faster-whisper joins **all returned segments**, and the Android recorder captures until explicit stop or its existing 15-second bound. No first-segment truncation or transcript-to-single-option rewrite was found in that path. This source inspection alone cannot determine what the physical microphone captured, so no model/configuration change or download is justified from it. The observed mismatch remains unresolved pending clarification. Confirmed count is still **5/53**; silence and the final question 6 answer remain pending.

The user clarified **“I’m not sure”** whether both alternatives were spoken in the English recording. Therefore the earlier control outcomes are **inconclusive**, not established ASR failures or successful ambiguity tests. Requested one simple continuous utterance, exactly **“one or two”**, after the recording indicator appears, with a one-second pause before stopping. No confirmation is authorized. Current native state remains five saved answers and question 6 unanswered.

The next user response was **“i choose option one”**, a single-choice statement. The actual English phone transcript matches that single-choice phrase, and the native question 6 proposal is **A: “Your hunger changes from one meal to another.”** Confirm is enabled, but nothing was saved because the preceding control explicitly forbade confirmation. Asked separately whether this is the user's intended final answer, with explicit Confirm versus Retry choices. This ends the repeated ambiguity-control loop for now; physical ambiguity coverage remains inconclusive, while the prior automated ambiguity tests remain separate evidence.

Audited status-only gateway logs: **four successful transcription requests** occurred after question 5, including a new request after the earlier English-control inspection. The live row records four recording uploads/three repeats with that measurement basis; these are control/review attempts, not four confirmations or proven ASR failures. No raw audio or transcript was exported. Evidence: `question-06-single-choice-review.json`, `question-06-attempt-audit.json`. Saved native state is still exactly the first five choices; final confirmation of question 6 is pending.

### Question 6 final answer saved

The user explicitly selected **"Confirm question 6, option 1"**. Rechecked the current English transcript/proposal A, the correct patient and the unchanged first five answers before one guarded Confirm tap. Native storage then held exactly six canonical choices (`1=A, 2=B, 3=B, 4=A, 5=C, 6=A`), and question 7 opened. Both English and Hindi complete question 6 audio had already been explicitly attested. This acceptance is a final single-choice answer, not a claim that ambiguity rejection passed. Evidence: `question-06-confirmed.json`. No Type Instead answer was used.

## Question 7 silence attempt: actual transport failure and repair

During the requested two-second silent recording, the user reported **"Voice processing is unavailable."** The phone displayed that exact public error. Checked both layers before changing anything: private health/authenticated capabilities **200**, all four configured profiles **ready**, synthetic JWT login **200**, Django gateway capabilities **200**. The OnePlus was connected on a newer ADB transport, but **tcp:8000 reverse was missing**, and the latest attempt had no new gateway transcription event. Thus this attempt failed in transport before ASR; it is not a failed silence-recognition/model test.

Restored only the normal Django reverse mapping, verified the current test-patient identity and exact six choices, then tapped Retry. The error cleared and question 7 remained unanswered. No model/backend restart, credential rotation, app data clear, Type Instead selection or answer confirmation occurred. Evidence: `question-07-unavailable-services.json`, `question-07-transport-repair.json`. This is now an actually observed physical-device voice-unavailable network case, unlike the earlier controlled attempts that did not surface a voice-specific error. Subsequent inference recovery still requires the requested user retry.

Added a development-only connection helper, `scripts/watch_voice_reverse.py`, with `scripts/test_voice_reverse_watcher.py`: **6 model/device-free tests passed**, including import isolation, unauthorized devices, conflicting mappings, guarded backend changes and failed restores. The helper restores only a missing `tcp:8000` to `tcp:8000` mapping for serial `6dea27cd`, after checking the known normal Django PID/command and `0.0.0.0:8000` listener. It does not overwrite a conflicting mapping, forward 8765, read credentials/patient data, operate the UI or restart a service. It runs hidden with a **six-hour maximum** and a build-directory stop marker. If Django is replaced, recheck it and start a watcher for the new PID rather than weakening the guard.

The actual helper restored a deliberately removed mapping in **3.08 s**, with no app controls or recordings involved. Evidence: `usb-route-watcher-tests.txt`, `usb-route-watcher-live-test.json`, `usb-route-watcher.json`; process metadata/journal are in the restricted current fixture directory. To stop it after validation, create the `usb-route-watcher.stop` file in that directory (the exact path is in `usb-route-watcher-launch.json`), or let its bounded lifetime expire. Do not leave it running beyond this task intentionally.

Only helper scripts changed for this repair, so their six tests and real route restoration were run; prior Android/Django/Python suites were not redundantly rerun or presented as new executions. Current progress is **6/53**. Requested another physical two-second silence recording with forwarding restored; no confirmation is authorized for that negative control.

### Silence retry: answer guard passed, no-speech classification missed

The user reported completing the silent recording and seeing “thank you” with no answer selected. Actual phone inspection confirmed a ten-character transcript matching that reported phrase, **no canonical candidate**, visible **disabled Confirm**, and “No answer selected. Replay the question, retry or use Type Instead.” The exact prior six choices were unchanged and the correct reverse mapping was present. No answer was confirmed and no raw audio/transcript was exported. Evidence: `question-07-silence.json`.

The unintended-answer guard therefore passed for this physical silence control. **ASR no-speech classification did not pass:** it produced a false transcript instead of an empty/no-speech result. Without retaining a diagnostic recording, background sound versus model hallucination cannot be distinguished. No automatic model substitution, unsupported inference tweak or download was applied. This limitation remains recorded rather than being hidden as a clean no-speech success.

The successful post-repair ASR/result display also verifies live inference recovery after the missing USB route. Tapped Retry to clear the unconfirmed negative result, returned to the canonical English meal-quantity question and requested the real spoken question 7 answer plus explicit confirmation/full-audio attestation. Progress remains **6/53**, question 7 unanswered. Silence/control/network repeats are tracked separately from confirmed answers.

<!-- phase9-current-account-guard -->

Latest resume check: the main app was on Home with a JWT belonging to neither the dedicated 15-answer run nor its prior preserved test account. The ownership guard stopped before reading assessment answers or tapping Confirm. No account switch or data reset was performed. Question 16 remains unconfirmed by the agent. The 15 saved answers are the last verified run state; resuming requires returning to the dedicated account and rechecking its partition. Evidence: `output/voice-only-phase9/current-account-guard.json`.

<!-- phase9-account-restored -->

Account restoration after the ownership-guard stop: at the user's explicit request, used normal UI logout and dedicated fixture login. The dedicated JWT identity was verified, all 15 Prakriti choices exactly matched the live ledger, and question 16 opened at 15/53. No app-data clear, assessment reset or new answer confirmation occurred. Dedicated login, authenticated Django capabilities and private voice-service health all returned HTTP 200. Healthy services were reused; ADB reverse on port 8000 remained configured. A fresh spoken answer was requested because no question-16 proposal from the other account can count toward this run. Evidence: `output/voice-only-phase9/account-resume-preflight.json` and `output/voice-only-phase9/account-restored.json`.

<!-- phase9-question-17-awaiting-proposal -->

Question 17 confirmation guard: dedicated patient still held exactly the 16 verified choices. No transcript or canonical proposal was visible after the user's chat approval, so no Confirm tap was made. A new physical recording was requested, including waiting for the recording indicator and using Stop recording. This observation alone is neither a confirmed recording attempt nor an ASR failure. Evidence: `output/voice-only-phase9/question-17-proposal.json`.

<!-- phase9-question-17-assisted-recording-pending -->

Further question-17 checks still found exactly 16 saved answers with no transcript, candidate or new confirmation. Source inspection confirms pending proposals are cleared by `leave()` on backgrounding, but backgrounding has not been established as the cause of this observation. Requested completion on the phone before replying to chat; the subsequent check again showed no saved answer. Asked for explicit human readiness and intended option before assisting with the microphone button. No recording was injected, no missing proposal was forced, and repeated inspections are not counted as ASR failures. Evidence: `output/voice-only-phase9/question-17-recording-diagnostic.json` and `output/voice-only-phase9/question-17-after-phone-confirm-request.json`.

<!-- phase9-question-17-proposal-observed -->

Question 17 assisted physical capture: user explicitly selected readiness to speak option 1. The first microphone tap occurred while Hindi question playback was active and did not start recording. Waited for readiness by switching to English, replaying the canonical question, and checking the microphone button's enabled ancestors before tapping it. Recording indicator was then directly observed. Subsequent inspection showed an English transcript (11 characters) and canonical A proposal, while the native draft still held 16 answers. No agent confirmation was performed; requested post-recording user review and complete-audio attestation. Exactly one actual recording is established here; disabled taps and UI checks are excluded from recording/retry counts. This establishes the cause of the first assisted tap failure, not the cause of all earlier absent proposals. No app code change, synthetic recording or saved raw audio/transcript. Evidence: `question-17-assisted-microphone-start.json`, `question-17-assisted-microphone-observation.json`, `question-17-assisted-microphone-retry.json`, `question-17-assisted-observer.json` under `output/voice-only-phase9/`.

<!-- phase9-question-18-review-pending -->

Question 18: user supplied intended option number 3. A transcript (22 characters) and canonical C proposal were directly observed; scrolling revealed the enabled Confirm button. The initial off-screen button was not treated as a validation error. All 17 earlier choices remained unchanged; no Confirm tap was made. Explicit post-recording approval and complete-audio/physical-speech attestation remain pending. Evidence: `output/voice-only-phase9/question-18-proposal.json`.

<!-- phase9-checkpoint-21-details -->

## Question 21 checkpoint: Prakriti

- **Real speech:** 21 confirmed answers, English 17 / Hindi 4, Type Instead 0; all 21 complete audios user-attested. Question 21 was A after an observed physical recording, observed transcript/proposal and explicit post-recording approval. Earlier empty UI inspections are not counted as recordings or ASR failures.
- **Retention:** one completed Prakriti receipt contains exactly the 21 canonical choices from the ledger. Editable draft clearing did not lose the choices. Saved result and receipt were unchanged after an actual OnePlus force-stop/reopen; the same JWT patient restored to question 22 at 21/53. No data clear or reinstall.
- **Native scoring parity:** separate offline compilation and execution of the unchanged three Kotlin engine source files, invoking `generatePrakritiResult` with the actual retained choices, matched every saved Prakriti result field. Vata **7 / 33.3%**, Pitta **9 / 42.9%**, Kapha **5 / 23.8%**; primary Pitta, secondary Vata, **Pitta-Vata**, borderline false, 21 answered. This compares the voice result with the existing text flow's deterministic function using identical choices; it is not a second human text assessment.
- **Validation controls:** altered one canonical choice only in an in-memory offline copy and detected a changed native result; an invalid option was rejected by the native engine. These two negative controls and the checkpoint parity invocation are separate from existing Android JVM/instrumentation test counts. No patient answer was changed by these controls.
- **Existing data:** all **13** clinical preference files in the original pre-run hash baseline remained unchanged. This is Android file preservation evidence; it does not by itself claim a completed Django assessment sync or a database-wide audit.
- **Runtime:** existing Java, cached Kotlin **2.3.0** and Gson **2.11.0**; no downloads/installations or model/service restarts. The validation helper calls native engines and adds no questionnaire or score formula. Optional engine completion-time metadata is supplied from stored results for later Vikriti/Agni comparisons; the helper is not an independent clock check.
- **Added validation files:** `scripts/NativeVoiceScoreParity.kt` and `scripts/validate_voice_score_parity.py`. No application source, canonical questions or scoring formulas changed for this checkpoint.

Reproduce the checkpoint comparison offline:

```powershell
& backend/.venv/Scripts/python.exe -B scripts/validate_voice_score_parity.py output/voice-only-phase9/checkpoint-21-native.json --output output/voice-only-phase9/checkpoint-21-scoring-parity.json --self-check
```

Phase 9 remains **PARTIALLY COMPLETE**. Questions 22-53, Vikriti/Agni scoring parity, full Django synchronization, current-assessment diet/lifestyle generation and PDF download/open remain pending. The unrelated ambiguity/silence limitations above remain qualified.

<!-- phase9-question-31-no-match -->

## Question 31: no-match and physical retry recovery

The physical attempt returned a transcript (16 characters), but no canonical proposal and no enabled Confirm. The user intended option 1, so the missing proposal was not forced or manually substituted. Thirty earlier answers remained stored. The current wording failed the existing strict whole-utterance grammar: both a RAM-only call to the inspected Python interpreter and an authenticated Django interpretation request returned `no_match`, reason `not_an_explicit_choice`. A separate public text-only probe of ?Option one? returned canonical `not_at_all` for Vikriti P3. These probes are not additional microphone attempts or live speech tests. No service restart, package/model download, code fix or relaxation of negation/incidental-number safeguards was applied. Raw audio and the unexpected transcript were not exported. Requested readiness for a real microphone retry.

Evidence: `output/voice-only-phase9/question-31-proposal.json`, `question-31-diagnostic.json`, and `question-31-interpretation-diagnostic.json`. The cause of the difference between intended speech and recognized wording is not established without retained audio; no unsupported ASR diagnosis is asserted.

<!-- phase9-question-31-retry-proposal -->

Question 31 retry: after explicit user readiness, cleared the unsuccessful attempt using Retry and tapped an enabled microphone button. The recording indicator was directly observed. The fresh physical capture then returned a transcript (11 characters) and canonical `not_at_all` proposal. Native progress remained 30 and P3 was still absent. This establishes **two actual microphone attempts, one retry**; the earlier interpretation-only diagnostic requests are excluded. No agent confirmation was made; requested user review of this fresh proposal. Existing complete-audio attestation for question 31 remains recorded. No app/service code or model change was needed for this successful recognition. Evidence: `question-31-assisted-microphone-retry.json`, `question-31-retry-observer.json`, `question-31-first-no-match-proposal.json` under `output/voice-only-phase9/`.

<!-- phase9-question-31-recovery-complete -->

Question 31 recovery completed: after the user explicitly approved the new physical retry proposal, reverified the current transcript, canonical `not_at_all` and enabled Confirm button, then tapped Confirm once. Vikriti P3 persisted and question 32/P4 opened at 31/53. All prior 30 answers and the Prakriti result remained unchanged. Two actual microphone attempts and one retry are recorded; the rejected first attempt was never saved. Complete question/options audio and the actual retry speech were explicitly user-attested. No application or voice-service source change was required. Evidence: `output/voice-only-phase9/question-31-confirmed.json` and its earlier retry/diagnostic artifacts.

<!-- phase9-question-35-observation-change -->

## Question 35: no-candidate observation and physical retry recovery

The initial inspection found a 23-character transcript with no canonical proposal or enabled Confirm, so no answer was saved. A later check found a different 11-character transcript and a visible canonical `somewhat` proposal. The existing Python interpreter matched the current text in RAM; this was not a new microphone capture or model inference. The original unexpected text was not retained, so its exact rejection reason is not established. Requested user approval of the current proposal and clarification of whether/how often a physical retry occurred before assigning a retry count. Progress remains 34/53; no forced answer or application/service code change. Evidence: `question-35-initial-observation.json`, `question-35-diagnostic.json`, `question-35-latest-observation.json` under `output/voice-only-phase9/`.

<!-- phase9-question-35-recovery-complete -->

Question 35 recovery completed: the user explicitly reported one physical retry and approved the current option 2. Reverified the live transcript (11 characters), canonical `somewhat` and enabled Confirm, then applied one guarded tap. P7 persisted and question 36/K1 opened at 35/53; all prior 34 answers and the Prakriti result remained unchanged. Two actual microphone attempts and one retry are recorded based on the two observations plus explicit user attestation. The first no-candidate attempt was never saved; its exact rejection reason remains unestablished because its text was not retained. No application, parser, model or service change was necessary. Evidence: `question-35-confirmed.json`, `question-35-retry-attestation.json`, and the earlier question-35 diagnostic/observation artifacts under `output/voice-only-phase9/`.

<!-- phase9-question-41-observation-change -->

## Question 41: no-candidate observation and physical retry recovery

The first inspection found a 23-character transcript and no canonical proposal, so no confirmation was made. A later check found an 11-character transcript and a visible `not_at_all` proposal; the existing interpreter matched this current text in RAM. The initial text was not retained, so its exact rejection reason is not asserted. Asked the user to approve the current proposal and report any physical retry count before assigning repeats. Progress remains 40/53. No application/model/service change or raw audio/transcript export. Evidence: `question-41-initial-observation.json` and `question-41-diagnostic.json` under `output/voice-only-phase9/`.

<!-- phase9-checkpoint-42-details -->

## Question 42 checkpoint: Prakriti and Vikriti

- **Real speech:** 42 confirmed choices, English **38** / Hindi **4**, Type Instead **0**; complete audio user-attested for each. Two durable patient-scoped receipts retain exactly 21 Prakriti and 21 Vikriti choices. Completed editable drafts are cleared as designed; no Agni choice is saved.
- **Native parity:** independent offline execution of the existing Kotlin engines matched every saved Prakriti and Vikriti result field, including all Vikriti answers, scores, severity, percentages and associated Prakriti type. Vikriti scores **Vata 11 / Pitta 13 / Kapha 13**; severities all **Low**, percentages **14.3 / 21.4 / 21.4**, native dominant **Kapha**, Prakriti type **Pitta-Vata**. The existing tie behavior is reported as produced and not overridden. Completion-time metadata was passed unchanged to the native optional parameter; this is not an independent clock check. Two offline negative controls again detected an altered choice and rejected an invalid option. No Python scoring formula.
- **Navigation observation:** the first post-confirm header assertion failed while the header was off-screen. Retention/result checks had already passed. An additional scroll revealed the correct Agni 1 header and 42/53 counter. Recovered evidence by reading persisted receipts/results, without tapping Confirm again. No verified application navigation defect or application source change. An unconfirmed transcript was visible while scrolled; it was not saved or counted as an Agni answer.
- **Preservation:** all **13** original clinical preference file hashes remain unchanged. Question 21 already verified actual force-stop/reopen recovery; no additional app restart is claimed at question 42. Existing running services were reused.
- **Question 41 retry resolved:** user reported one physical retry and explicitly approved the new option 1 proposal. The reviewed retry was saved once as `not_at_all`; two actual captures / one retry recorded. The initial no-candidate attempt was not saved. Its exact rejection reason is not established because the unexpected text was not retained.
- **Pre-sync baseline:** authenticated read-only requests for this dedicated patient returned **0 existing assessments and 0 existing plans** before full completion. No server assessment or plan was created by the diagnostic. This does not substitute for actual Android synchronization after question 53.

Evidence under `output/voice-only-phase9/`: `checkpoint-42-completed.json`, `checkpoint-42-native.json`, `checkpoint-42-scoring-parity.json`, `checkpoint-42-preservation.json`, `checkpoint-42-navigation-diagnostic.json`, `checkpoint-42-header-observation.json`, `question-42-confirmed.json`, `question-41-retry-attestation.json`, and `before-full-assessment-sync.json`.

Reproduce scoring comparison offline:

```powershell
& backend/.venv/Scripts/python.exe -B scripts/validate_voice_score_parity.py output/voice-only-phase9/checkpoint-42-native.json --output output/voice-only-phase9/checkpoint-42-scoring-parity.json --self-check
```

Phase 9 remains **PARTIALLY COMPLETE**: 11 Agni questions, final native parity, actual Django synchronization, current-assessment personalized plan generation and PDF download/open remain pending.

<!-- phase9-agni-resume-43 -->

Agni resume: the question-43 confirmation process completed successfully and retained Agni 1 as `vishamagni` at 43/53. On the later continue request, the dedicated JWT, exact Agni draft and both completed receipts/results were rechecked unchanged. The phone was showing the OnePlus assistant screen, not the assessment. Reopened VedAmrit without force-stop, confirmed Agni 2/44 at 43/53, and requested the next physical recording. The hidden assessment header during the resume is not a lost-answer or scoring failure. ADB reverse remained configured and the existing processes were reused. Questions 44/45 subsequently persisted with matching speech proposals and explicit physical-speech/full-audio confirmation. No app reinstall, data clearing, synthetic recording, application-code fix or additional answer confirmation occurred during resume checks. Evidence: `question-44-resume-check.json`, `question-44-screen-state.json`, `question-44-app-restored.json`, and question 43-45 confirmation files under `output/voice-only-phase9/`.

<!-- phase9-checkpoint-53-details -->

## Question 53 checkpoint and authenticated synchronization

All 53 actual microphone answers have explicit user confirmation and full-audio attestation: **English 49 / Hindi 4**, Type Instead **0**. Three private receipts contain exactly 21/21/11 canonical choices once. The receipt source label alone does not prove microphone use; the interaction ledger, actual captures/transcripts and user attestations supply that evidence. Question 9 was confirmed on the phone before direct proposal inspection and remains explicitly qualified.

Independent offline invocation of the existing Kotlin engines matched **all fields** of all three saved results, with unchanged engine source hashes. Prakriti **Pitta-Vata**, scores 7/9/5 and percentages 33.3/42.9/23.8. Vikriti **Kapha**, scores 11/13/13, all severities Low, percentages 14.3/21.4/21.4, native tie behavior unchanged. Agni **Mandagni**, scores Mandagni 5 / Vishamagni 4 / Samagni 2 / Tikshnagni 0, no mixed pattern. Native completion timestamps were supplied as metadata to optional scorer parameters rather than independently regenerated. Changed-choice and invalid-option negative controls passed offline; no patient answers were changed.

An actual OnePlus force-stop/reopen restored the same JWT patient, skipped completed onboarding, returned 53/53 with the completion screen, and preserved all receipts/results and staged canonical profile. All **13** original clinical preference file hashes remained unchanged. Android had already acknowledged **SYNCED**, server assessment **#5**. Authenticated own-patient API reads verified exactly one record, exact native Prakriti/Vikriti/Agni content and current assessment version. The pre-sync baseline held zero records; the validation script did not POST an assessment or overwrite one. A second dedicated synthetic JWT cannot list #5 and receives **404** for the current patient's signed voice context.

Latest automated regression run: **144 Django tests run: 141 passed, 3 skipped** (optional real-generation/PDF smokes, not claimed passed); **54 agent-engine tests passed**; **79 Python voice-service tests passed**. These suites used isolated settings/in-memory test DB and fixtures/mocks; they are not physical-device or real-model tests. Existing earlier Android results remain separately dated/source-qualified above; no fresh Android build/test run is implied here. Logs and exact counts: `final-regression-results.json`, `final-django-regressions.txt`, `final-agent-engine-regressions.txt`, `final-python-voice-regressions.txt`.

USB dropped after the successful completed-state restart check. No data was cleared; requested reconnection before Android plan generation/download steps. Phase 9 stays **PARTIALLY COMPLETE** until a personalized plan is generated from assessment #5 and its draft PDF is downloaded and opened on the OnePlus.
