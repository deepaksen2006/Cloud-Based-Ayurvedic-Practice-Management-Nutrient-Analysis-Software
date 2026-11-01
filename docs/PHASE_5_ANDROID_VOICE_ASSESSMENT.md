# Phase 5 — Android voice assessment UI and Django gateway client

Implemented on 2026-10-29. Read the integration plan, Phase 4 gateway report, Phase 3 validation report and actual Kotlin/Django implementations before editing. Changes are confined to Android UI/client/state adapters, their tests and this report. No scoring formula, question bank, Django code/model, Python service, doctor approval rule or protected backup was changed. No dependencies or model weights were installed.

Final SHA-256 comparison against the initial scoped source inventory found 459 of 468 existing main-project files unchanged; the nine differences are the eight modified files and removed placeholder listed below. All 97 inventoried Python voice-project files were unchanged, with no additions. Existing unrelated working-tree changes were preserved. The protected backup was never accessed.

## Actual contracts and scope

The older roadmap describes a scaffold followed by separate recording/network phases and asynchronous voice sessions/jobs. The latest Phase 5 request explicitly includes recording, gateway calls, confirmation, playback and native result integration; this implementation follows that request. It uses the **existing synchronous Phase 4 endpoints and immutable signed question contexts**. It does not invent job polling, streaming, server-side confirmation receipts, distributed sessions or a Phase 6 API.

The current gateway is disabled until configured by its operator. Android contains only the existing configured Django origin and patient JWT mechanism. It has no Python inference-service URL, model-worker connection, Ollama client or internal service authentication secret.

## Changed files

Created under `app/src/main/java/com/example/vedaahar/`:

```text
network/VoiceGatewayApi.kt
voice/VoiceAssessmentModels.kt
voice/VoiceAssessmentViewModel.kt
voice/VoiceAssessmentScreen.kt
voice/VoiceGatewayRepository.kt
voice/VoiceWav.kt
voice/AndroidVoiceAudio.kt
voice/AndroidVoiceProgress.kt
```

Modified:

```text
app/build.gradle.kts
app/src/main/AndroidManifest.xml
app/src/main/java/com/example/vedaahar/AppNavigation.kt
app/src/main/java/com/example/vedaahar/DietAssessmentScreen.kt
app/src/main/java/com/example/vedaahar/assessment/AssessmentMethodNavigation.kt
app/src/main/java/com/example/vedaahar/assessment/AssessmentDraftStore.kt
app/src/main/java/com/example/vedaahar/network/ApiClient.kt
app/src/androidTest/java/com/example/vedaahar/assessment/AssessmentMethodSelectionTest.kt
```

Removed: `app/src/main/java/com/example/vedaahar/voice/VoiceAssessmentPlaceholderScreen.kt`, replaced by the functional screen.

Created tests:

```text
app/src/test/java/com/example/vedaahar/voice/VoiceAssessmentTest.kt
app/src/test/java/com/example/vedaahar/voice/VoiceGatewayHttpTest.kt
app/src/test/java/com/example/vedaahar/voice/VoiceWavTest.kt
app/src/androidTest/java/com/example/vedaahar/voice/VoiceAssessmentDeviceTest.kt
```

Created this document and validation artifacts under `output/voice-phase5/`. The Gradle change adds the optional **debug** `-PvoiceUiTest=true` package suffix `.voicetest` and display name “VedAmrit Voice Test”; it is mutually exclusive with the existing booking-isolation flag. No new library was added. Normal debug/release identities and existing dashboard features remain unchanged.

## Navigation and screen behavior

* Home → existing Dosha Test selection → Voice Based Assessment now opens the functional screen. The existing route string `voice_assessment_placeholder` is retained for compatibility; it no longer renders “Coming soon.”
* The screen shows the current native question, full ordered options, confirmed progress out of 53, English/Hindi input chips, a microphone button, recognized transcript, full candidate label, Confirm, Retry, Type Instead, loading/errors and back controls. It scrolls and supports large text/small viewports.
* Retry discards the unconfirmed candidate/transcript and cancels pending audio/network work. It does not automatically start another recording. Type Instead allows manual selection of the same native options and explicit confirmation, without microphone permission or backend availability.
* Back returns to selection. “Continue in text assessment” cancels the attempt, removes the voice destination and opens the existing sequential text flow. The text destination now exposes “Switch to voice assessment,” which removes the old text entry before opening voice so it cannot resume a stale Compose-only answer map.
* Confirmed partial answers share the existing patient-scoped `AssessmentDraftStore`. The sequential text screen now saves its accepted manual choices there too. Both modes resume using the first unanswered native ID rather than assuming answer count equals current position. Selection/mode switching does not invoke retake/reset.
* After a component is fully confirmed, `AndroidVoiceProgress` calls the existing `generatePrakritiResult`, `generateVikritiResult` or `generateAgniResult` and existing result stores. Their original validation, score formulas, classifications, draft clearing and outbox staging remain authoritative. The voice layer supplies IDs only.
* When all components are complete, “View assessment results” opens the existing text destination's combined result/report flow. It does not create a parallel result model or automatically generate a diet plan. Entering voice with existing complete results shows completion rather than clearing records.

The presentation adapter reads `prakritiQuestions` (21), `vikritiQuestions` (21) and `agniQuestions` (11) directly. It does not read the older 15-question bank or the Python bilingual JSON. Agni question 8 retains exactly its three native options.

## API integration and answer confirmation

`ApiClient.voiceApi` reuses the configured `BuildConfig.AGENTIC_API_BASE_URL`, `AuthTokenStore`, `AuthInterceptor`, `PatientSession` partition and `TokenRefreshAuthenticator`. Patient refresh remains the existing refresh-once mechanism. The voice client disables HTTP redirects and connection-failure retries and adds a 40-second call timeout. It does not log request bodies or display raw server error messages.

| Gateway call | Android behavior |
| --- | --- |
| `GET /api/voice/manifest/` | Fetch lazily and cache in the current repository instance. Compare schema, English locale, component/order/count, every question ID/prompt and every ordered option ID/label with actual Kotlin objects before sending audio. A mismatch blocks voice and leaves text fallback available. |
| `GET /api/voice/capabilities/` | Retrofit contract is provided for diagnostics; the current turn pipeline does not depend on a separate capabilities round trip. |
| `POST /api/voice/contexts/` | Send `{client_assessment_id,bank_version,component,question_id,locale}`. A fresh context is obtained for each turn/playback. Validate the returned UUID, bank, locale, revision, TTL and complete current native question. No client question wording/options or patient ID is submitted. |
| `POST /api/voice/transcribe/` | Raw canonical WAV request body, `Content-Type: audio/wav`, `X-Voice-Context` and a UUID `X-Request-ID`. Existing interceptor supplies the patient JWT. Validate returned request/context/assessment/question/bank/locale/profile and measured duration. |
| `POST /api/voice/interpret-answer/` | Send only `{context,transcript}`. Validate binding, `source:"deterministic"`, distinct canonical candidate IDs, status/selection/confirmation consistency and allowed commands. No scores, free-form LLM mode or unrelated conversation history is requested. |
| `POST /api/voice/synthesize/` | English question playback sends `{context,purpose:"question"}`. Stream/bound the WAV response in RAM; verify SHA-256, sample rate, WAV structure, context/bank and request headers before playback. |

The client assessment UUID is generated per voice ViewModel instance. It is an ephemeral gateway correlation namespace, not the existing final assessment submission ID. Contexts/transcripts are not persisted to preferences. A context's `revision:0` is its immutable binding, not a server-owned progress revision or confirmation receipt.

Turn flow:

1. User requests microphone access and explicitly records/stops a bounded utterance.
2. Resolve/verify the manifest and current signed gateway context.
3. Upload WAV to Django; silence produces an unselected retry state without calling interpretation.
4. Send the recognized transcript to Django interpretation for the same context.
5. Show the transcript and resolve the candidate's full label from **Kotlin's own current question**.
6. Only a separate Confirm tap saves the canonical ID and advances. Missing/ambiguous/unknown IDs, invalid response bindings, repeated taps and stale responses cannot commit an answer.

No native scoring function is called by transcription or receipt of a candidate. Manual Type Instead also waits for explicit confirmation. The existing scoring functions run only when the component's native answer set is complete.

## Microphone permission, recording and playback

* Added `RECORD_AUDIO` and an optional microphone hardware feature. The app requests permission through the existing Activity Result permission pattern only after a Record action. Denial leaves manual fallback; permanent denial exposes an explicit app-settings link. Returning from settings does not secretly start recording.
* Uses [AudioRecord](https://developer.android.com/reference/android/media/AudioRecord), not SpeechRecognizer: microphone source, mono, 16,000 Hz, PCM16, nonblocking reads on `Dispatchers.IO`. Initialization/rate/channels/encoding/start state are checked. Permission revocation/read errors fail visibly.
* Push-to-talk capture ends on Stop or after at most 15 seconds of active capture; sample count is capped at 240,000. Clips below 16,000 samples are rejected rather than padded. `VoiceWav` emits the canonical 44-byte little-endian PCM header required by Django. No implicit resampling is performed.
* Samples, encoded WAV and downloaded audio are bounded memory buffers, not files or MediaStore entries. Sample buffers are zeroed on cleanup; the encoded request is zeroed after the attempt or cancellation. Recognition has a 45-second overall network-stage deadline; per-call timeouts also remain bounded. Raw audio is not saved in a draft, Bundle, database, cache or background upload queue.
* English gateway audio plays via `MediaPlayer` with an in-memory [MediaDataSource](https://developer.android.com/reference/android/media/MediaDataSource), retaining the returned native sample rate. Output is bounded to valid mono PCM16 WAV at most 8 MiB / 120 seconds. Download and playback have separate deadlines. This route never invokes Android TTS. The existing unrelated app voice-guide helper is stopped before recording/playback to prevent overlap.
* One recorder capture and one playback owner are controlled by the ViewModel. Starting a new operation cancels the previous one. Recording is not a foreground/background service, hotword listener or always-on microphone.

English and Hindi **speech input** are available. Question/option wording stays English. In this implementation “Play English question” is enabled with English input selected; Hindi input selection disables question playback and explains the reviewed-translation limitation. Switching language clears pending unconfirmed data while preserving confirmed answers. No Hindi clinical translations were invented.

## Lifecycle and patient isolation

The route captures its expected patient key (backend origin + user ID) and uses the same key for the authenticated client and all draft/result stores. Repository pre/post checks reject changed sessions, while the existing interceptor/refresh request tag prevents replay under another login. A normal access-token refresh for the same patient retains the partition.

Back, text-mode navigation, composable disposal, lifecycle `ON_STOP`, logout and patient changes stop/release audio, cancel the current coroutine and invalidate its generation. A result must still match the active generation, patient and native question before presentation or confirmation. The token store is observed; invalidation clears transcript/candidate/private progress from UI state. Permission callbacks arriving after departure do not start capture.

Confirmed drafts/results survive these transitions in the original owner-scoped stores. Unconfirmed audio, transcription and candidates do not. No patient data is reassigned to a new login. The client does not claim to cancel native inference already executing on the Python host; cancelled/late responses cannot change Android progress.

## Actual build and test results

All Gradle validation used existing cached dependencies with `--offline`.

| Check | Result | Scope |
| --- | --- | --- |
| `:app:assembleDebug` | Passed | Normal `com.vedamrit` debug APK, build never installed over the owner's app. |
| `:app:assembleDebug :app:assembleDebugAndroidTest -PvoiceUiTest=true` | Passed | Separate `com.vedamrit.voicetest` and `.voicetest.test` APKs. |
| Full `:app:testDebugUnitTest` | **258 passed, 0 failed/errors/skipped**, 35 suites | All JVM tests; includes the 32 new voice tests below and existing auth/assessment/booking regressions. |
| Existing scoring tests | **24 passed** (14 Prakriti, 5 Vikriti, 5 Agni) | Subset of the 258, not additional tests. Scoring source files remain byte-identical. |
| New voice unit tests | **32 passed** (18 ViewModel, 10 HTTP, 4 WAV) | Faked recorder/player/gateway and local MockWebServer; no real AI inference or device microphone. |
| OnePlus device instrumentation | **10 passed, 0 failed/skipped**, final run 27.372 s | Six new device tests and four updated method-selection/navigation tests, in the separate test UID. |
| Generated bank freshness | Passed | Existing Kotlin exporter `--check`, 21/21/11 questions, same Phase 4 digest. |
| Git/new-file whitespace checks | Passed | No introduced whitespace errors. |

Device: OnePlus CPH2619, Android API 35. Tests cover scrolling/large fonts, current native options (including Agni 8), disabled invalid confirmation, typed fallback, transcript review/retry, production method routes and native progress/result storage. The storage test uses synthetic credentials and uniquely prefixed preferences, confirms all 53 native IDs, compares saved scores with the original native engines and verifies existing outbox staging. It makes no backend call.

The hardware test used the **real microphone**: wait for actual AudioRecord capture startup, obtain valid 16 kHz mono WAV, cancel capture and reacquire the microphone for another valid clip. Bytes remained in memory and were wiped, not uploaded or saved. OnePlus rejected `adb pm grant`; the test used the isolated app's normal permission dialog instead. Fake permission/late-callback denial paths are covered separately in unit/UI tests.

Initial instrumentation attempts exposed a missing ActivityResult owner in the isolated navigation harness, transient post-capture Compose-root timing and a hardware test that timed from coroutine launch rather than capture startup. The harness now supplies its owners, keeps test windows visible/waits for UI readiness and waits for real capture before measuring its clip. Final results above passed. Earlier attempts are not added to the final test count.

**Real versus mocked boundary:** UI/device/hardware and native storage/scoring checks ran on the OnePlus. HTTP protocol/JWT-refresh checks used MockWebServer and synthetic JWTs; recognized “option two” UI screenshots are synthetic fixtures. No live Django account, Django+Python ASR/TTS round trip, human Hindi/English recognition accuracy or real gateway audio playback on the phone was claimed/tested in this phase. Phase 3's PC model validation remains separate. No backend was started or modified.

Evidence:

* `output/voice-phase5/unit-results.json` — final JVM suite counts.
* `output/voice-phase5/device-tests.txt` — final instrumentation output (`OK (10 tests)`).
* `output/voice-phase5/voice-review.png`, `voice-typed.png`, `voice-large-text.png` — synthetic UI screenshots, visually inspected.
* `output/voice-phase5/vedamrit-debug.apk` — normal debug build, not installed by this task.
* `output/voice-phase5/vedamrit-voice-debug.apk` and `vedamrit-voice-debug-androidTest.apk` — isolated device test artifacts.

The existing `com.vedamrit` install's `lastUpdateTime` remained `2026-10-29 09:36:53` before/after testing. Its patient preferences were not read or cleared by instrumentation.

## Reproducing tests and trying the OnePlus

JVM build/tests from `D:\VedAmrit`:

```powershell
.\gradlew.bat :app:assembleDebug :app:testDebugUnitTest --offline --console=plain
```

For device UI/hardware tests, build a separate application identity:

```powershell
.\gradlew.bat :app:assembleDebug :app:assembleDebugAndroidTest -PvoiceUiTest=true --offline --console=plain
adb -s <ONEPLUS_SERIAL> install -r app/build/outputs/apk/debug/app-debug.apk
adb -s <ONEPLUS_SERIAL> install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -s <ONEPLUS_SERIAL> shell am instrument -w -r -e class com.example.vedaahar.voice.VoiceAssessmentDeviceTest,com.example.vedaahar.assessment.AssessmentMethodSelectionTest com.vedamrit.voicetest.test/androidx.test.runner.AndroidJUnitRunner
```

Before installation verify `app/build/outputs/apk/debug/output-metadata.json` says `com.vedamrit.voicetest`, and the test metadata says `.voicetest.test`. Normal and isolated builds share Gradle output paths, so do not install a later normal APK over the owner's app when intending a test build. The task verified package identities before each install. If the phone presents a microphone prompt for **VedAmrit Voice Test**, allow it for the hardware test. No shell-grant capability is assumed.

For a **manual live backend test**, first start/configure the existing Phase 3 service and Phase 4 Django gateway on the PC using their reports. Django must have `VOICE_GATEWAY_ENABLED=true`, its private server-only credentials, current manifest and existing JWT setup. None of those secrets belongs in Android.

Use USB reverse for **Django only** and rebuild the isolated app with its origin:

```powershell
adb -s <ONEPLUS_SERIAL> reverse tcp:8000 tcp:8000
.\gradlew.bat :app:assembleDebug -PvoiceUiTest=true -PagenticApiBaseUrl=http://127.0.0.1:8000/ --offline --console=plain
adb -s <ONEPLUS_SERIAL> install -r app/build/outputs/apk/debug/app-debug.apk
```

Use a synthetic account in the configured test backend, enter Home → Dosha Test → Voice, grant microphone permission on Record, speak clearly for at least a second after capture starts, then Stop. Inspect the transcript/full candidate before Confirm. Check ambiguous/negated answers, Retry and offline Type Instead. Confirm one or more answers, switch to text and back, and verify progress. Background the app/leave while recording or loading and verify there is no late answer acceptance. Switch between separate test patients and verify their drafts/results remain separate. Use English input for question audio; use Hindi input for Hindi transcription without Hindi question playback.

The default emulator origin (`10.0.2.2`) does not address the PC from a physical OnePlus; the explicit debug origin above is needed. Existing debug cleartext policy supports local USB testing; release configuration still requires HTTPS. Do not reverse/expose the Python service port or add its credential to an APK.

## Known limits and next steps

* Live phone → Django → existing models accuracy/latency has not been qualified. Missing/disabled services produce a visible error; Type Instead remains available for the signed-in local patient. No automatic Android speech or TTS substitution occurs.
* Hindi question translations remain gated; input language and authoritative presentation language are distinct. English playback currently requires English input selected.
* Confirmed partial choices share the existing drafts. Completed Prakriti results do not retain a full editable raw-answer history in the original architecture, so use the existing text retake/edit workflow for completed components. Visiting voice never silently starts a retake.
* Unconfirmed attempts deliberately disappear on rotation/background/navigation/logout. This phase adds no durable audio retry queue, offline inference, streaming, server-owned progress/CAS, spoken confirmation receipt or background microphone service.
* Gateway/manifest version differences block voice rather than changing native wording/options. Existing backend quotas apply; rapid retries can return a wait message.
* Existing unrelated compiler deprecation/safe-call warnings remain. No unrelated upgrades or cleanup were included. No Phase 6 work was begun.
