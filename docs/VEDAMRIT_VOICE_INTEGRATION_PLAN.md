# VedAmrit + Existing Python Voice Assistant — Integration Plan

**Revision 2 — updated 29 October 2026 (Asia/Calcutta)**  
**Planning only:** No application source, environment, models or database changed.  
**Main repository:** `D:\VedAmrit`  
**Separate voice repository:** `D:\vedamrit-voice-assistant`  
**Protected backup:** `D:\VedAmrit - Copy` — not accessed.

## 1. Executive summary and revised decision

Build a **separate Python voice inference service in the existing Voice Assistant repository**, accessible only through VedAmrit's authenticated Django gateway. Retain **IndicConformer for Hindi ASR, faster-whisper for English ASR and a bounded Hindi fallback, Ollama for constrained interpretation and assessment conversation, and the existing Hindi/English TTS technologies through audio-returning adapters**. Android records and uploads audio, plays returned speech, displays transcripts/candidates and obtains confirmation. Its current question banks, validators, scoring engines, result stores and synchronization remain authoritative.

This revision supersedes the previous Android-native recognition/TTS recommendation. **Android SpeechRecognizer, Android-only inference and a new generic voice stack are not the selected integration.** Type Instead is the availability fallback; it is not an automatic substitution of speech technology. Both projects remain separate repositories, with independent environments/releases and a versioned HTTP contract. Django owns authentication and durable patient records; the voice service receives only the minimum pseudonymous context needed for inference.

Inspected source supports the model calls and dialogue mechanisms, but not a deployable service today. Key adaptations are removing PC microphone/speaker I/O, separating model loading from imports, exposing synthesized WAV bytes, isolating conversation state, adding async jobs/authentication and replacing index-only assessment mapping with the existing VedAmrit option IDs. No reuse claim below implies that desktop modules can be imported unchanged or that unexecuted models are production ready.

The revised roadmap has **12 phases**, splitting model extraction/deployment, the Django gateway and cross-service security into explicit deliverables. Suggested start: Phase 1, architecture/contracts/content review, followed by model adapters and a service smoke-test before connecting the Android microphone. The existing text assessment stays operational throughout.

Critical facts retained from the audit:

- The Home route opens `SequentialDoshaTestScreen`: 21 Prakriti + 21 Vikriti + 11 Agni questions. The older `dosha/` flow is not the target scoring path.
- Python's bilingual JSON has 54 items including diet duration, different Vikriti meanings, and an invalid six-option Hindi Prakriti question 21. Reuse speech/dialogue technology, **not this alternate questionnaire as authority**.
- The active Android sequential screen reads drafts but does not save its answer callbacks through `AssessmentDraftStore.save`; durable mode switching/resume needs a narrow shared-session correction.
- `voice_assistant_phase44.py` uses module-global context/profile/clarifier and creates shared SQLite memory at import; `offline_tts.py` loads weights at import. Neither is an unchanged web-worker import.
- English TTS currently requires Windows System.Speech. Preserve it in the initial Windows inference deployment with WAV-output adaptation; Linux parity is a separate unresolved deployment requirement, not a reason to silently substitute Android TTS.
- Current environment metadata disagrees with declared runtimes. Existing caches/model names must be inventoried and qualified, not presumed installed/working or downloaded during planning.

## 2. Scope, evidence and path notation

The revision re-inspected actual implementations of phase44 Hindi capture/ASR/Ollama dialogue, complete bilingual assessment, the earlier Whisper implementation, TTS, context manager, persistent memory, Hindi cleanup, clarification and RAG retrieval. All 43 voice backend Python files were AST-parsed without importing the application. Android routing, active assessment handlers, engines, patient namespace, HTTP client, canonical repository and Django assessment validation/idempotency were inspected again. The detailed findings in sections 3–4 are retained and the reuse decisions in section 5 qualify them.

No model or application module was loaded, no recorded patient audio/database content was opened, and no Gradle/Django/hardware execution, installs or downloads were performed. Existing tests describe intended coverage; current pass status, physical-device audio quality, compatible model runtime, available cached weights and deployed latency remain unverified. Existing unrelated local edits must be preserved. Only this requested Markdown document is revised.

| Prefix | Absolute root |
|---|---|
| `M/` | `D:/VedAmrit/` |
| `A/` | `D:/VedAmrit/app/src/main/java/com/example/vedaahar/` |
| `B/` | `D:/VedAmrit/backend/` |
| `V/` | `D:/vedamrit-voice-assistant/` |
| `UT/` | `D:/VedAmrit/app/src/test/java/com/example/vedaahar/` |
| `IT/` | `D:/VedAmrit/app/src/androidTest/java/com/example/vedaahar/` |

“Existing” means inspected source exists, not live validation. “Adapt” means retain the inspected algorithm/model call while changing its lifecycle, state or I/O. All service files, endpoints, deployment settings and phase actions are **proposed**. Exact UI reference matching remains TBD because no reference image was supplied. No implementation approval is inferred from requesting this revision.

## 3. Current VedAmrit architecture

### 3.1 Android entry points, navigation and assessment UI

| Finding | Actual source and symbol | Status / implication |
|---|---|---|
| One Android application module | `M/settings.gradle.kts`; `M/app/build.gradle.kts:android` | Kotlin/Compose application; namespace `com.example.vedaahar`, installed ID `com.vedamrit` |
| Launcher | `M/app/src/main/AndroidManifest.xml:.MainActivity`; `A/MainActivity.kt:MainActivity.onCreate` | Mounts `VedAaharTheme` and `VedaAhaarNavHost` |
| Navigation | `A/AppNavigation.kt:VedaAhaarRoute`, `VedaAhaarNavHost` | Private route constants, Navigation Compose, auth/onboarding route guard; start route `loading` |
| Home Dosha entry | `A/PatientDashboardScreen.kt:PatientDashboardScreen`, `VedamritHomeContent`, `DoshaTestCard` via `onRetakeDoshaClick`; `A/AppNavigation.kt:PatientDashboard` destination | Dashboard Dosha card invokes callback, navigating to `dosha_assessment` |
| Active text questionnaire | `A/AppNavigation.kt:DoshaAssessment` destination → `A/DietAssessmentScreen.kt:SequentialDoshaTestScreen` | 21 + 21 + 11 sequential questions, auto-advance after 250 ms, final combined result |
| Alternative assessment hub | `A/DietAssessmentScreen.kt:DoshaTestHubScreen`, `DoshaTestHubContent` | Component selection, per-component drafts; not the destination currently mounted for `dosha_assessment` |
| Question/result composables | `A/DietAssessmentScreen.kt:PrakritiQuestionnaireContent`, `VikritiQuestionnaireContent`, `AgniQuestionnaireContent`, `PrakritiResultContent`, `VikritiResultContent`, `AgniResultContent`, `CombinedAssessmentResultContent` | Existing presentation should be reused, with minimal visibility/hosting changes if needed |
| Older profile flow | `A/dosha/DoshaAssessmentScreen.kt:DoshaAssessmentRoute`, `RetakeDoshaAssessmentRoute`; `A/dosha/DoshaAssessmentViewModel.kt:DoshaAssessmentViewModel` | Separate 15-question-era model. Legacy retake route remains registered; do not redirect new voice answers here |
| Other entry paths | `A/AppNavigation.kt:DietAssessment` destination callbacks `onEditPrakriti`, `onTakeDoshaTest` | Also navigate to `dosha_assessment`; route changes must account for these, onboarding guards and back stack |

### 3.2 Question IDs and existing scoring authority

| Component | Actual bank and functions | Answer contract | Current algorithm |
|---|---|---|---|
| Prakriti | `A/prakriti/PrakritiAssessmentEngine.kt:prakritiQuestions`, `validatePrakritiAnswers`, `calculatePrakritiScore`, `calculatePrakritiPercentages`, `classifyPrakriti`, `generatePrakritiResult` | Exactly integer IDs 1–21; option IDs `A`, `B`, `C` | One point per answer to Vata/Pitta/Kapha. Percentages to one decimal. All three within 3 points → Tridoshic; top two within 3 → dual; otherwise single, with a 4-point borderline marker |
| Vikriti | `A/vikriti/VikritiAssessmentEngine.kt:vikritiQuestions`, `vikritiAnswerOptions`, `validateVikritiAnswers`, `calculateVikritiScores`, `calculateVikritiPercentages`, `classifyVikritiSeverity`, `generateVikritiResult` | `V1`–`V7`, `P1`–`P7`, `K1`–`K7`; `not_at_all`, `somewhat`, `very_often` | Points 1/3/5; seven answers per dosha, score 7–35; independent normalized burden `(score-7)/28*100`, not shares summing to 100. Severity ranges 7–13/14–20/21–27/28–35 |
| Agni | `A/agni/AgniAssessmentEngine.kt:agniQuestions`, `validateAgniAnswers`, `calculateAgniScores`, `generateAgniResult` | Integer IDs 1–11; `mandagni`, `vishamagni`, `samagni`, usually `tikshnagni` | Counts by Agni type; ties yield Mixed Agni. Question 8 has **three** options, excluding `tikshnagni` |
| Legacy Dosha | `A/dosha/DoshaQuestionBank.kt:DoshaQuestionBank.questions`; `A/dosha/DoshaScoringEngine.kt:generateResult`, `resultForProfile` | IDs 1–15; lowercase `a/b/c` | Different profile model and thresholds. `resultForProfile` supplies preset profiles; not a replacement for the active engines |

`DoshaAssessmentViewModel.loadState` initializes a profile result, including a default Vata-Pitta profile, and does not restore its persisted answer map/current index. Its `selectConstitution` saves a preset. These are additional reasons not to mistake it for the active questionnaire's state manager.

**Invariant:** voice interpretation may produce an existing option ID, an explicit clarification, or an error. It must never produce dosha scores or a new question meaning. Preserve existing classifications and tie behavior, including any pre-existing edge cases, unless separately authorized.

### 3.3 State, local persistence and synchronization

| Responsibility | Actual source and symbol | Evidence and limitation |
|---|---|---|
| Active assessment state | `A/DietAssessmentScreen.kt:SequentialDoshaTestScreen` | Compose `remember` owns maps, component indexes, step and auto-advance lock; no dedicated active assessment ViewModel |
| Draft storage | `A/assessment/AssessmentDraftStore.kt:answers`, `intAnswers`, `save`, `clear`, `clearAll` | Owner-scoped JSON answer maps in SharedPreferences; synchronous commit in `save`; no bank version or explicit current index |
| Resume gap | `A/DietAssessmentScreen.kt:SequentialDoshaTestScreen.onAnswerSelected` blocks | All three blocks mark editing and update memory, without saving drafts; alternative hub callbacks call `save`. Reopening uses answer-count-based index, which is unreliable for sparse/back-edited maps |
| Individual results | `A/prakriti/PrakritiResultStore.kt:save/current`; corresponding `vikriti/VikritiResultStore.kt` and `agni/AgniResultStore.kt` | Patient stores, editing guards, component completion and automatic `stageIfComplete`. Prakriti result stores aggregates, not its raw answers; Vikriti/Agni include answer maps |
| Canonical snapshot | `A/assessment/AssessmentProfileStore.kt:save`, `stageIfComplete`; `CanonicalAssessment.kt:content`, `same`, `raw` | Three results mandatory. Serialization is reused; optional symptoms are outside the three-result scoring contract |
| Outbox and edit protection | `A/assessment/AssessmentSyncStore.kt:saveLocal`, `markEditing`, `componentCompleted`, `replace` | Retains previous raw snapshot while edits block readiness; clears component drafts on completion; compare-and-replace prevents late overwrites |
| Sync coordinator | `A/assessment/AssessmentSyncCoordinator.kt:sync`, `restoreLatest`, `retry` | PENDING/SYNCING/SYNCED/FAILED, UUID submission/revision, global mutex, owner checks before/after requests, returned-content verification |
| UI sync wiring | `A/assessment/AssessmentSyncSection.kt:rememberAssessmentSync`, `AssessmentSyncSection` | Bounded opening/completion attempts and explicit retry; no WorkManager/background upload scheduler found |
| HTTP mapping | `A/assessment/AssessmentRepository.kt:persistCanonicalAssessment`, `latestAssessment`; `A/network/AgenticApi.kt`; `A/network/dto/AgenticDtos.kt:CanonicalAssessmentRequest`, `AssessmentResultResponse` | Serializes three blocks under `assessment_profile`; maps auth, conflict, network and parse errors without discarding local results |

Starting a retake currently clears result stores in `restartCompleteAssessment` and touches symptoms state. Selection/mode switching must **not** call that routine. Retake handling and draft invalidation need explicit tests to avoid clearing unrelated patient information.

### 3.4 Django, JWT and patient isolation

| Area | Actual source and symbol | Current behavior |
|---|---|---|
| Server boot/routing | `B/manage.py`; `B/vedaahar_backend/settings.py`; `B/vedaahar_backend/urls.py` | Django/DRF; PostgreSQL by default, environment-controlled SQLite alternative; `/api/agentic/` includes assessment/report APIs |
| Patient auth | `B/apps/authentication/urls.py`; `views.py:PatientRegisterView`, `PatientLoginView`; `serializers.py:PatientLoginSerializer`, `PatientRegisterSerializer` | `/api/auth/register/`, `/login/`, `/token/refresh/`; JWTAuthentication and default IsAuthenticated in settings |
| Android auth | `A/auth/AuthRepository.kt`, `AuthViewModel.kt`; `A/network/AuthApi.kt`, `AuthTokenStore.kt:AuthTokenStore` | Access/refresh tokens held in private SharedPreferences, not encrypted by this implementation despite crypto dependency being available |
| Account namespace | `A/network/PatientSession.kt:keyFor`, `currentKey`, `preferences` | Backend URL + decoded JWT `user_id`, hashed into preference filename; decoding partitions local data, not authentication |
| Bound HTTP clients | `A/network/ApiClient.kt:createAuthenticatedApi`; `AuthInterceptor.kt:intercept`; `TokenRefreshAuthenticator.kt:authenticate` | Captured-owner rejection, Bearer header, serialized one-refresh retry, logout/account-switch protection; transient outages preserve tokens |
| Assessment model | `B/apps/agentic_reports/models.py:AssessmentResult` | FK to user with PROTECT; three JSON fields plus canonical JSON and timestamps; no voice/audio model |
| Validation | `B/apps/agentic_reports/serializers.py:CanonicalAssessmentRequestSerializer`, `_validate_canonical_assessments`, `AssessmentResultSerializer` | Requires result labels and score objects; strips submitted `user_id`. Does **not** independently recompute native scores or fully validate all answer IDs |
| Assessment endpoints | `B/apps/agentic_reports/views.py:AssessmentResultListCreateView`, `LatestAssessmentResultView`; `urls.py` | Authenticated create/list/latest filtered by `request.user`; missing latest is 404 |
| Idempotency/version | `B/apps/agentic_reports/assessment_sync.py:persist_assessment`, `content_version`, `assessment_version`, `select_assessment` | Atomic user-row lock, patient-local submission UUID, retry 200/new 201/conflict 409; SHA-256 content version |
| Agentic pipeline | `B/apps/agentic_reports/services.py:_persisted_engine_payload`, `create_wellness_plan`; `B/agent_engine/assessment_adapter.py:build_canonical_state`, `canonical_assessment_state_agent`; `graph.py:graph` | Consumes canonical Android results, normalizes them, performs existing planning/report/review workflow. Plans require exact assessment ID/version in current Android API path |

No new schema or authentication mechanism is necessary for the recommended architecture. Server structural validation is a pre-existing trust boundary; voice does not justify adding a second Python scoring engine. Any future server-authoritative rescoring is a separate product/security decision.

### 3.5 Existing Android voice and build dependencies

`A/voice/VoiceAssistant.kt:VoiceAssistantController` wraps Android TextToSpeech with enabled/read-question preferences, `speak`, `speakAssessmentQuestion`, `stopSpeaking` and shutdown. `configureLanguage` currently selects US English then English. `VoiceAssistantProvider` creates the engine; `GlobalVoiceAssistantButton` and `AssessmentQuestionVoiceEffect` are available. Source search found no call mounting the provider/global button in `MainActivity` or navigation. The symptoms module invokes the effect, but the composition local defaults to null without a provider. Consequently this is **partial TTS infrastructure**, not a working bilingual voice assessment.

The helper sets `isSpeaking` on enqueue success, with no completion listener to clear it. It lacks Hindi locale selection, reliable utterance completion/error handling, pause/resume semantics and STT coordination. `QUEUE_FLUSH` and `stop` are useful patterns to retain. This native helper is not the selected assessment STT/TTS architecture. Use Android only for recording and playing returned audio; avoid enabling global narration on unrelated screens.

`M/app/src/main/AndroidManifest.xml` declares Internet, location, camera and legacy storage permission, but no microphone permission or speech/TTS service visibility queries. No `SpeechRecognizer` implementation was found. `M/app/src/main/res/xml/network_security_config.xml` disallows cleartext; debug manifest/config permits development traffic. Keep release HTTPS validation in `M/app/build.gradle.kts`.

`M/app/build.gradle.kts`, `M/gradle/libs.versions.toml` and `M/gradle/wrapper/gradle-wrapper.properties` specify min SDK 24, compile/target 36, AGP 8.13.2, Kotlin 2.3.0, Gradle 8.13 and JVM bytecode 11. Existing Compose, lifecycle ViewModel, coroutines, Retrofit, Gson, OkHttp, JUnit, MockWebServer and Compose instrumentation support are sufficient for the proposed feature. No speech SDK or large model dependency is required initially.

## 4. Current Voice Assistant architecture

### 4.1 Entrypoints and executable capabilities

There is no single packaged application entrypoint. `V/frontend`, `V/tests`, `V/models` and `V/knowledge_base` contain no files in the inspected inventory. There is no requirements/lock/pyproject manifest or README outside virtual environments. Backend scripts are the application. File names containing “complete”, “quality” or phase numbers are not evidence of validated completion.

| Capability | Actual source and symbols | Verified source status |
|---|---|---|
| Basic text chat | `V/backend/assistant.py:ask_assistant`, main block | Calls Ollama `qwen3:1.7b`; multilingual prompt, no implemented language negotiation |
| Earlier Hindi voice loop | `V/backend/voice_assistant.py:main`, `load_whisper`, `record_voice`, `recognize_voice`, `ask_vedamrit` | Whisper medium CPU/int8, fixed 8-second 16 kHz recording, forced Hindi, Ollama `qwen3:1.7b`, offline Hindi TTS |
| Assessment entrypoint | `V/backend/vedamrit_dosha_voice_assessment_complete.py:run_assessment`, `SpeechIO`, main block | Interactive hi/en and voice/text mode; sequential playback, mic answers, confirmation, repeat/stop, atomic JSON saves; **no scoring/backend sync** |
| Callback assessment controller | `V/backend/vedamrit_dosha_voice_engine.py:VoiceDoshaAssessment.run`, `interpret_answer`, `speak_assessment` | Resumable callbacks and text demo. English `speak_assessment` only prints “not configured”; imports Hindi TTS at module load |
| Preferred Hindi capture used by complete script | `V/backend/voice_assistant_phase44.py:record_voice`, `load_asr`, `recognize_voice` | RMS threshold VAD; mono float32 NumPy, 16 kHz, 30 ms frames, 5 s start timeout, 0.9 s trailing silence, 0.25 s minimum voiced duration, total elapsed cap 15 s |
| Hindi ASR | Same file `load_asr`, `recognize_voice` | `ai4bharat/indic-conformer-600m-multilingual`, `AutoModel.from_pretrained(... trust_remote_code=True)`, `model(waveform, "hi", "rnnt")`; returns text, not calibrated confidence |
| English assessment ASR | Complete script `SpeechIO.__init__`, `listen` | `faster_whisper.WhisperModel("base.en", device="cpu", compute_type="int8")`; forced en, beam 3, no VAD filter, option/yes/no prompt; first use can download weights |
| Hindi TTS | `V/backend/offline_tts.py:speak` and module globals | `facebook/mms-tts-hin`, Transformers VitsModel/AutoTokenizer loaded at import; NumPy waveform played with sounddevice at model sample rate; synchronous wait |
| English assessment TTS | Complete script `SpeechIO.speak` | Windows-only PowerShell System.Speech subprocess per utterance; Base64 encoding, rate 2, 120 s timeout; no Android portability |
| Independent WAV experiment | `V/backend/speech_to_text.py` module body | Whisper small CPU/int8 on `recorded_audio.wav`, forced hi, rejects non-16 kHz, averages stereo; top-level execution/model load |
| Basic audio experiments | `V/backend/microphone_test.py`, `test_microphone.py` module bodies | Local desktop microphone; first script saves WAV. Existing WAV filenames indicate artifacts, not current accuracy |

The complete English assessment still imports `voice_assistant_phase44` to get `record_voice`, which imports Hindi TTS, Ollama, Torch, retrieval and persistent memory. English capture therefore has unnecessary Hindi/conversation startup dependencies. Typed mode avoids `SpeechIO`'s voice imports in the complete script; the callback controller's purported text-only demonstration still imports `offline_tts` at module load.

### 4.2 Interaction, NLP, storage and errors

| Component | Source and symbol | Assessment relevance |
|---|---|---|
| Answer interpretation | Complete script `norm`, `choice_from_speech`; callback engine `normalize`, `interpret_answer` | Numbers/ordinals 1–4 plus exact full option equality. Returns zero-based index or None; not general NLP or confidence scoring |
| Confirmation/fallback | Complete script `run_assessment` | Yes/no confirmation; three unclear responses trigger keyboard fallback; unclear confirmation offers keyboard confirmation. Unrecognized text does not automatically save |
| Persistence | Complete script `save_answers`, `load_answers`; callback engine `save`, constructor | Plain JSON `dosha_voice_answers_hi/en.json`, keyed `section:id`, with index/number/text; atomic rename but no patient, backend, session or question-version scope |
| Conversational Hindi | `V/backend/voice_assistant_phase44.py:ask_vedamrit`, `llm_answer`, `process_question`, `get_verified_ayurveda_context` | Rules, conversation context, clarification and Ollama `gemma3:4b`. This path is not called to score or interpret assessment options |
| Session memory | `V/backend/context_manager.py:VedAmritContextManager` | Topic-filtered short-term exchanges, max five in phase44; module-global owner in voice script, unsuitable for shared patient requests |
| Durable facts | `V/backend/persistent_memory.py:PersistentMemory.__init__`, `get/set`, `extract_preference` | SQLite `storage/vedamrit_memory.sqlite3`, one shared facts table; initialized at import by phase44; no patient partition |
| Clarification | `V/backend/speech_clarification.py:SpeechClarifier.check`, `no_speech` | Hindi filler/incomplete-text heuristics, not ASR-confidence processing. Some regexes use literal escaped `\\s` patterns; behavior needs correction/tests before reuse |
| Natural Hindi cleanup | `V/backend/natural_hindi.py:conversational_reply`, `tidy_llm_response` | Inspected pure conversation helpers; suitable for question-help dialogue after locale routing and output validation |
| Retrieval | `V/backend/search_rag.py:search_books`, `text_hash` | SQLite FTS5 plus approved/hash-matched OCR corrections. `phase44.get_verified_ayurveda_context` calls it with verified-only filtering and catches retrieval errors |
| OCR tooling | `V/backend/ocr_books.py:main/process_book`; `full_book_ocr.py:process_book`; `build_rag_index.py:make_chunks`; `verify_rag.py:review_chunk`; `review_ai_corrections.py:review` | Book ingestion/approval tools, not required by the assessment. Keep separate from main Django RAG and scoring |
| Competing LLM configuration | `V/Modelfile.vedamrit` → `qwen3:4b`; phase44 → `gemma3:4b`; assistant/older scripts → `qwen3:1.7b` | No common serving/configuration contract; existing installed/loaded Ollama model not established |
| Errors | Complete script `SpeechIO.listen`, `speak`, main block; phase44 `main`, `llm_answer` | Capture/ASR exceptions often become empty text; TTS errors may raise; console retry/exit. Startup import failures can occur before main error handling. No HTTP error schema, cancellation contract or per-user throttling |

Other variants inspected through AST inventory include `voice_assistant_indicconformer.py`, `voice_assistant_vad.py`, `voice_assistant_quality.py`, `voice_assistant_quality_fixed.py`, `voice_assistant_context.py`, `voice_assistant_context_backup.py`, `voice_assistant_phase4.py`, `voice_assistant_phase42.py`, `voice_assistant_phase43.py` and `voice_assistant_phase44_pre_rag.py`. They are alternative CLI revisions using Whisper or IndicConformer and differing chat/context features; they are not additional deployed services. Phase44's docstring still mentions phase43 and its system prompt says RAG is not connected even though retrieval code is now called. Prefer executable source evidence over those stale comments.

**No API endpoints, Django/FastAPI/Flask app, HTTP server, JWT validation or authenticated Android adapter were found in the voice project.** It can run alongside Django only as a separate desktop process today; running as a network service requires new request/audio/auth lifecycle code.

### 4.3 Question compatibility defects and mapping

| Voice reference | Active Android authority | Required treatment |
|---|---|---|
| 21 Prakriti questions, IDs string `1`–`21`, index-based options | 21 Prakriti, integer 1–21, `A/B/C` | Reuse Android English; review Hindi semantic equivalence against each current question/option |
| Hindi Prakriti 21 has six options | Exactly three options | Do not import this record unchanged. Reconstruct reviewed translation for the three existing options |
| Vikriti IDs match, but many meanings differ | Current Kotlin bank | Matching ID does not establish semantic identity. For example Python V3 asks forgetfulness/impulsivity; Android V3 asks dryness. Translate Android's current content for **all 21** |
| Agni IDs `A1`–`A11` | Integer 1–11 | Use component-qualified key and explicit mapping; do not pass `A8` directly to an integer-keyed engine |
| Agni A8 has three choices | Question 8 has three choices | Derive valid choices from the current question, never assume four |
| Additional `diet_duration:D1` | No such assessment question | Exclude from Dosha flow. Existing plan duration is a separate planner setting |
| Saved `option_index/number/text` | Stable native option IDs | Resolve ordinal against the current displayed option list; persist native ID, not localized text |

In-memory probes of both existing Python interpreters returned option index 1 for “not option two”, and index 2 for “I eat three meals a day”; “one or two” returned None. These are reproducible function-level findings, not end-to-end tests. Explicit confirmation limits damage, but the parser is not safe to port unchanged. Negation, incidental numbers, ranges and corrections require constrained grammar and question-aware handling.

### 4.4 Existing tests and execution requirements

`V/tests` is empty. `V/backend/test_context_manager.py` prints example context rather than asserting outcomes. `test_hindi_asr.py` compares small/medium Whisper on a WAV; `test_indicconformer.py:main` loads a model and transcribes a fixture; `test_qwen4b.py`, `test_qwen_debug.py`, `test_vedamrit_hindi.py` call Ollama. `test_microphone.py` uses live input. These are manual/integration experiments and may require downloads, audio devices or a running Ollama server; do not run indiscriminate pytest discovery against them.

Future manual invocation of the existing assessment, only in an approved prepared environment, is `python backend/vedamrit_dosha_voice_assessment_complete.py`, followed by its interactive language/mode prompts. This is not a recommended production deployment or a command executed during planning. No supported flags or REST API should be assumed.

## 5. Inspected module reuse and adaptation decisions

The distinction is between reusing **model/algorithm behavior** and importing an entire desktop program. The following decisions are based on function bodies read in this revision.

| Existing source and inspected symbol | What actually works in source | Reuse decision and exact required adaptation |
|---|---|---|
| `V/backend/voice_assistant_phase44.py:load_asr`, `recognize_voice` | Loads `ai4bharat/indic-conformer-600m-multilingual`, eval mode; converts mono float32 to a batched Torch tensor; calls `(waveform, "hi", "rnnt")` under inference mode; flattens textual output | **Retain IndicConformer and this inference call. Extract** into `voice_service/asr/indicconformer.py`. Load once per model worker, inject pinned local artifact/config, validate audio before conversion, bound concurrency/time, remove console/global state. No calibrated confidence currently returned |
| Same file `record_voice` | `sounddevice.InputStream`, 16 kHz float32 mono; RMS start/end thresholds, 30 ms frames, pre-roll, 5 s start timeout, 15 s elapsed cap | **Retain endpointing parameters as a measured starting point**, not server microphone access. Android AudioRecord captures the phone; a pure audio-quality/endpointing helper receives samples. PC hardware loop remains a CLI feature. Noise thresholds require OnePlus tests |
| `V/backend/vedamrit_dosha_voice_assessment_complete.py:SpeechIO.__init__`, `listen` | English `WhisperModel("base.en", cpu, int8)`; `transcribe(...language="en", beam_size=3, vad_filter=False, condition_on_previous_text=False, initial_prompt=...)` | **Retain English Whisper model and options initially. Extract** into `asr/whisper.py`, remove `SpeechIO`'s import of phase44/TTS/memory, return transcript/provenance instead of swallowing every exception into empty text |
| `V/backend/voice_assistant.py:load_whisper`, `recognize_voice` | Multilingual Whisper `medium`, CPU/int8, Hindi forced; beam 5, configurable VAD, no previous-text conditioning, no-speech threshold 0.6 | **Retain as a deployable Hindi fallback profile**, after isolated audio evaluation. Do not use English-only `base.en` for Hindi. Remove desktop imports and eight-second recorder dependency; fallback only for eligible voiced audio within the job deadline |
| `V/backend/offline_tts.py:speak` and globals | MMS Hindi tokenizer + VitsModel, eval/no-grad, waveform generation, then `sd.play/sd.wait` using model sample rate | **Retain model/tokenization/synthesis. Split** `synthesize(text)->(waveform,sample_rate)` from playback; load in worker lifecycle, serialize valid WAV, remove speaker and import-time download. The current `speak` returns no usable audio to a phone |
| Complete script `SpeechIO.speak` | Encodes text into Base64, starts PowerShell System.Speech, fixed English rate 2; synchronous `Speak`, 120 s subprocess timeout; Windows-only | **Retain Windows System.Speech for initial deployment. Adapt** output to a controlled memory WAV stream or managed temporary WAV, return bytes/sample rate, not PC playback. Preserve injection-safe argument handling, cap text/output/time and run under a service account with qualified installed voice. Linux execution is not implemented |
| `V/backend/voice_assistant_phase44.py:llm_answer` | Builds Hindi system/profile/context/RAG/user messages; Ollama `gemma3:4b`, `think=False`, context 3072, prediction 110, repetition controls; up to two generation attempts, cleanup and fallback sentence | **Retain Ollama and message-order/retry/cleanup concepts. Extract** a dependency-injected client with explicit timeout/deadline, session context, locale and output mode. Existing free-text response is not an option-ID API; add a separate schema-constrained interpretation prompt. Do not reuse conversational temperature/output validation as scoring |
| Same file `ask_vedamrit`, `process_question`, `detect_intent`, `is_yes`, `is_no`, `extract_name`, `remember_exchange` | Hindi social/identity rules, clarifier, optional preference memory, keyboard name correction/confirmation, then LLM; remembers completed exchanges | **Reuse compatible intent/confirmation rules and ordered dispatch**, replacing `input/print/speak` with typed results. Scope profile/context to session; no name mutation or automatic preference storage during assessment. Spoken yes/no is valid only for an outstanding candidate. English intent/prompt rules need adaptation/tests |
| `V/backend/context_manager.py:VedAmritContextManager` | Imports only `re`; instance-owned list; topic/preference/follow-up matching; `get_context` selects preference exchanges, same-topic followups or most recent exchange; `remember` caps to max exchanges; `reset` clears | **Direct reuse of class in an isolated request/session instance is technically compatible for Hindi**, after tests. Instantiate/reconstruct from gateway-owned bounded snapshot, never one module-global instance. Add English topic/followup vocabulary through an adapted wrapper/subclass. Never mix answer interpretation with unrelated chat history |
| `V/backend/natural_hindi.py:conversational_reply`, `tidy_llm_response` | Stdlib-only deterministic replies and formatting cleanup; no model/database/hardware imports | **Direct reuse for Hindi question-help dialogue**, with unit tests and length/output validation. Do not call formatting cleanup on structured JSON before parsing, or use social replies as assessment answers |
| `V/backend/speech_clarification.py:SpeechClarifier` | Instance-owned awaiting-retry flag, Unicode normalization, empty/filler/correction checks; some regexes contain literal escaped `\\s` | **Adapt before reuse**: correct/test whitespace patterns, isolate per session, add English messages, bypass general conversational “incomplete sentence” rejection for valid short option/yes/no commands. It is not an ASR confidence estimator |
| `V/backend/vedamrit_dosha_voice_engine.py:interpret_answer`; complete script `choice_from_speech`, WORDS/YES/NO/STOP/REPEAT | Explicit numbers/ordinals/exact option text, None on multiple matches; current token search accepts incidental/negated numbers | **Retain vocabularies and confirmation/retry design; adapt parser** into `assessment/interpreter.py` with negation/command grammar and canonical IDs. Do not import the controller module unchanged: it imports MMS-TTS. No independent Python score calculation |
| `VoiceDoshaAssessment.run`; complete script `run_assessment`, `save_answers/load_answers` | Blocking sequential loop and keyboard fallback; language-specific JSON files with no patient/session scope | **Reuse workflow behavior as an event-driven controller**, not blocking CLI or shared files. Android/Django own active question, confirmed choice and records. Existing desktop answers cannot be attributed to authenticated patients and are not imported |
| `V/backend/persistent_memory.py:PersistentMemory` | Stdlib SQLite, facts keyed only by `key`; constructor creates directory/table; `set/get/delete/all`; Hindi affirmative preference extraction | **Not safe for shared service reuse unchanged.** Keep optional memory feature but disable durable personal memory in assessment mode. Any later durable assistant memory needs Django-controlled identity/consent/storage and separate design; never share this facts database or reuse it as patient identity |
| `V/backend/search_rag.py:search_books`, `text_hash`; phase44 `get_verified_ayurveda_context` | SQLite FTS retrieval, verified correction/review/hash checks and citations; read path relative to voice repo; retrieval errors caught | **Compatible for a separate educational assistant retrieval adapter after read-only snapshot/connection configuration**, but not required for choosing canonical options. Assessment mode supplies only current approved question/help context, with book RAG disabled by default. Do not merge this database into Django RAG or claim all retrieved knowledge is validated |
| `V/backend/assistant.py:ask_assistant`; `V/Modelfile.vedamrit` | Earlier `qwen3:1.7b` chat wrapper; Modelfile from `qwen3:4b`, Hindi instructions, prediction cap 120 | **Retain as explicit alternative server profiles**, not concurrent defaults. Active phase44 references `gemma3:4b`; determine installed/qualified model and pin one profile per deployment. Do not claim the custom Modelfile model is already created/loaded |
| `V/backend/speech_to_text.py`; microphone/test/model experiments | Top-level WAV/model execution or live microphone/Ollama calls | Reference/evaluation only. Extract fixtures/options deliberately; do not use these files as web route modules or indiscriminately collect them in CI |

No existing entrypoint exposes HTTP, job ownership or streamed recognition. New framework code, job orchestration and secure transport are **new work**, not claimed reusable components.

## 6. Selected architecture and ownership boundaries

### 6.1 Service placement and alternatives

| Approach | Decision and evidence |
|---|---|
| Separate Python inference API alongside Django | **Selected.** Keeps existing models, Ollama, Python dialogue and platform-specific TTS in their own repo/runtime; avoids loading models into Django web workers |
| Integrate all Python inference into Django | Not selected: module import side effects, independent ML environments, blocking hardware/LLM loops and worker memory replication. Django contains gateway/auth/contracts only |
| Android SpeechRecognizer/native TTS as primary | Not selected per user direction. AudioRecord and media playback are transport/device I/O; inference remains the existing Python stack |

Proposed service framework: FastAPI with a private HTTPS edge and separate bounded model workers. This is not currently installed/implemented. Use a lifecycle/model registry rather than route-time initialization; FastAPI documents loading shared resources through [lifespan](https://fastapi.tiangolo.com/advanced/events/). Do not run heavy inference inside the ASGI event loop or rely on in-process background tasks for durable job coordination.

```mermaid
flowchart LR
    subgraph MainRepo[Separate repository D VedAmrit]
      UI[Compose voice screen] --> Capture[AudioRecord and WAV encoder]
      Capture --> Gateway[Django JWT voice gateway]
      Gateway --> Sessions[Ephemeral owner-bound sessions and job mapping]
      Gateway --> Player[Authenticated audio response]
      Player --> UI
      UI --> Confirm[Explicit candidate confirmation]
      Confirm --> Native[Existing Kotlin banks validators and scorers]
      Native --> Stores[Existing patient stores and outbox]
      Stores --> API[Existing assessment API]
      API --> PG[PostgreSQL patient records]
      PG --> Agent[Unchanged agentic pipeline]
    end
    subgraph VoiceRepo[Separate repository D vedamrit-voice-assistant]
      PrivateAPI[Private Python job API] --> ASR[IndicConformer Hindi and Whisper English]
      ASR --> Interpreter[Deterministic grammar plus constrained Ollama]
      PrivateAPI --> Conversation[Adapted context and conversation helpers]
      Conversation --> Ollama[Existing local Ollama]
      PrivateAPI --> TTS[MMS Hindi and Windows System Speech English]
    end
    Gateway <-->|mTLS and scoped service grant| PrivateAPI
```

Android speaks only to Django's configured origin. It cannot select a model, worker URL or arbitrary upstream path. Django does not forward the patient's access/refresh tokens or direct database access to the voice service. The inference service has no permission to score Dosha, choose a patient, confirm an answer, update medical records, or invoke the main agentic pipeline.

The following authorities stay unchanged:

| Concern | Authority |
|---|---|
| Question wording, IDs, allowed choices and score mapping | Existing Kotlin banks; reviewed translations of those questions |
| Scoring/classification | Existing `generatePrakritiResult`, `generateVikritiResult`, `generateAgniResult` |
| Confirmed local progress/results | Patient-bound Android session, existing draft/result stores |
| Authentication/ownership and durable records | Django JWT/request.user and current assessment models/APIs |
| Transcription/synthesis/dialogue generation | Separate Python inference service using inspected models/helpers |
| Current conversation snapshot/candidate/ticket | Django-owned ephemeral session with revision/TTL, not shared desktop memory |

### 6.2 Canonical question manifest across repositories

Propose a generated, versioned **presentation manifest**, exported from the actual Kotlin banks and reviewed Hindi translations in `M/contracts/assessment-voice/`. Include schema version, component/question/native option IDs, ordered English/Hindi labels and SHA-256 `bank_version` of canonical manifest content. Do not include score weights or create another editable question bank.

Django loads the approved export as a packaged read-only resource and selects current prompt/options; Android verifies the same version. The voice service receives only the current question/allowed options from authenticated Django, with manifest version for traceability. Both reject unknown versions/keys. This derivative artifact is a deployment contract, not independent scoring authority. Generate/review it when banks change; never hand-edit copies in both repositories. Do not transfer the Python bilingual JSON unchanged.

### 6.3 Ephemeral sessions and conversation management

Use a dedicated Redis instance or equivalent approved shared ephemeral store, **proposed new infrastructure**, to support Django/API workers, job lookup, idempotency and compare-and-set revisions without adding patient tables. Set TLS/ACLs, memory/entry caps, no persistence/backups for audio/transcripts, and TTL cleanup. Use separate namespaces and credentials for Django session ownership versus voice job blobs. A database migration is not required for the baseline; durable assistant-memory additions would need separate justification.

Django session fields: random `session_id`, owner (`request.user` plus backend origin/tenant), client assessment UUID, bank version, locale, current question, integer `session_revision`, active turn/candidate, bounded conversation snapshot and expiry. Patient ID stays at Django; the service sees a pseudonymous scoped subject. Proposed idle session expiry 30 minutes, absolute expiry 2 hours. Existing Android drafts remain durable across this expiry; recreate a remote session from the current question/version without uploading historical answers.

Reconstruct `VedAmritContextManager` for each job from a gateway-validated snapshot of at most five exchanges. Preserve `get_context`/topic/follow-up selection for Hindi help; adapt explicit English vocabulary. Commit returned context once through Django CAS after result validation. Reset question-help context when question/locale changes; do not interpret an old question's “yes” as a new answer. Answer mapping sees current question/options, transcript and strictly needed clarification state, not unrelated chat/RAG history.

Reuse existing social/clarification dispatch only in `question_help` mode. Assessment answer and confirmation modes bypass generic chat reply/preference persistence. No `input()`, name-memory writes, global context, `show_memory` debug output or shared `PersistentMemory()` is permitted in request handling. Profile name, allergy/history and other clinical details are not needed for assessment inference. English dialogue is new adaptation, not verified merely because a multilingual model/prompt exists.

### 6.4 Processing and confirmation flow

```mermaid
sequenceDiagram
    participant A as Android
    participant D as Django gateway
    participant V as Python voice service
    participant O as Ollama
    A->>D: JWT create session and bind canonical question
    A->>D: Request question playback
    D->>V: Scoped synthesis job with approved text
    V-->>D: WAV output via private audio ID
    D-->>A: Authenticated WAV playback
    A->>A: Record bounded PCM audio
    A->>D: JWT multipart turn and request UUID
    D->>V: Signed metadata plus WAV; enqueue
    D-->>A: 202 turn ID
    V->>V: IndicConformer hi or Whisper en
    opt Natural answer requires constrained interpretation
      V->>O: Current question and allowed IDs with schema
      O-->>V: Candidate or ambiguity; no scores
    end
    A->>D: Poll owned turn
    V-->>D: Final transcript and interpretation
    D-->>A: Validated candidate and confirmation ticket
    A->>A: Show transcript and full choice
    A->>D: Explicit confirmation bound to candidate and revision
    D-->>A: Idempotent confirmation receipt; no clinical record write
    A->>A: Validate ID, save draft, advance once
    A->>A: Existing scorer on complete component
    A->>D: Existing complete canonical assessment sync
```

Confirmation may be touch or a separate recorded yes/no turn tied to the specific candidate. Model completion never equals user confirmation. Candidate text shown in Android is resolved from its own canonical bank/translation, with Django returning the same ID; service-generated option wording cannot redefine it. Low certainty, multiple candidates, no match and model failure stay uncommitted.

## 7. Recording, TTS, language and inference behavior

### 7.1 Android audio transport

Use `AudioRecord` and a tested WAV encoder, not SpeechRecognizer. Request `RECORD_AUDIO` only after a microphone action; deny/revoke/unavailable states retain Type Instead. Configure PCM16 little-endian, mono, 16,000 Hz; check initialization, real format, buffer sizing and read errors. If the device cannot provide this rate, use a separately tested resampler from a verified capture rate or report unsupported capture; do not label 48 kHz bytes as 16 kHz. See [Android AudioRecord](https://developer.android.com/reference/android/media/AudioRecord).

Baseline: push-to-talk bounded utterances, explicit stop, local meter and conservative silence endpointing. Start with inspected Python timing/RMS concepts, calibrated against PCM float normalization (`int16/32768.0`). Maximum recording 15 seconds, start-speech timeout 5 seconds, trailing-silence proposal 0.9 seconds. The user can stop manually; timeout does not select an answer. No hotword, background mic or always-on service is proposed.

Transport WAV: 16-byte PCM fmt chunk, one data chunk, 1–15 s accepted after quality checks; 0-length or insufficient voiced content produces `no_speech`, not a fabricated transcript. Maximum file 512 KiB, total multipart request 576 KiB, metadata 16 KiB. Fifteen seconds PCM data is 480,000 bytes before header. Server validates sample count/duration/channels/width/rate/header consistency and rejects extra/unexpected chunks; no filename/MIME trust. Validate arrays for finite values and reasonable amplitude. Raw float NumPy buffers are not the wire format.

Retain capture bytes in bounded app memory only while dispatch/retry is pending; drop after confirmed job acceptance or cancellation and in all cases after 60 seconds. A process death discards unfinished audio; reopen the same question with confirmed drafts retained. If later disk spooling is necessary, require app-private protected temporary storage and cleanup evidence, not external media or persistent assessment attachments.

One audio owner coordinates Idle → Playing → Ready → Recording → Uploading/Processing → Candidate/Clarification → Confirming → Committing. Cancel playback before recording and recording before replay. On question/mode/language/account/navigation/background change stop capture/player, invalidate operation ID and ignore stale results. No server-side desktop speaker or microphone calls occur.

### 7.2 Model routing and safe fallback

| Locale/task | Primary retained technology | Bounded fallback |
|---|---|---|
| Hindi transcription | IndicConformer 600M, `hi`, RNNT, inspected tensor/inference contract | Qualified multilingual Whisper `medium` CPU/int8 from existing script for model/service error on valid voiced audio, within deadline. Return provenance; if disagreement is evaluated, ask user instead of guessing |
| English transcription | faster-whisper `base.en` CPU/int8, inspected English parameters | Retry service once for transient failure, or typed input; do not route English to the Hindi-only invocation |
| Exact number/ordinal/label answer | Adapted deterministic Python grammar and canonical option ID mapping | Clarify or use constrained Ollama for eligible natural descriptions; numeric content/negation must not trigger an ordinal by substring |
| Natural answer interpretation | Existing Ollama technology through a **new constrained schema/prompt** using approved current choices | Invalid/out-of-list/ambiguous output → clarification or explicit option/typing; no LLM score computation or silent default |
| Question-help dialogue | Adapted phase44 routing/context/Hindi cleanup + Ollama selected profile | Bounded localized static help/replay on timeout; never change recorded answers |
| Hindi question/feedback TTS | Existing MMS Hindi model through synthesis adapter | Replay existing cached canonical prompt, or readable text if synthesis fails |
| English question/feedback TTS | Existing Windows System.Speech through WAV-output adapter | Readable text if voice/service unavailable. Do not substitute Android TTS implicitly |

Do not run ASR on known silence merely to force a result; Whisper fallback is not a cure for empty, clipped or malformed input. IndicConformer currently exposes no calibrated recognition confidence; Whisper language/no-speech statistics are not option certainty. Do not manufacture a shared 0–1 confidence. Return explicit `evidence`, ambiguity and model provenance; user confirmation remains necessary even for exact matches.

For schema-constrained Ollama, allow `matched/ambiguous/no_match`, enumerated native IDs, and optional concise clarification. Validate parsed JSON and membership again in Django and Android. Negation, ranges, contradictory statements and prompt injection remain clarification cases. The documented [Ollama structured-output API](https://docs.ollama.com/capabilities/structured-outputs) is a proposed adaptation; qualification must verify the deployed Ollama server/client/model combination, not assume current `llm_answer` already emits JSON. Keep free-text chat parameters separate from constrained extraction settings.

Default server model profile starts with inspected `gemma3:4b`; inventory actual installed artifact/tag/digest first. Existing Qwen variants remain available as explicitly qualified profiles, not automatic untracked replacements. Model names/options/URLs come from server configuration allowlists, never Android input. Ollama failure does not require discarding usable ASR or a deterministic match.

### 7.3 Hindi/English selection and server synthesis

Persist explicit `hi-IN` or `en-IN` in local session metadata and Django session. Use that choice for ASR route, text, interpretation/clarification prompts and TTS. Change locale through a revision-checked session update; cancel outstanding audio/candidates while retaining confirmed native IDs. No automatic language guess changes a session. Hinglish support is evaluated separately with reviewed aliases; no blanket multilingual support claim follows from model-card language counts.

Read English from existing Kotlin bank; translate those same 53 questions/options into reviewed Hindi. Preserve usual-versus-recent meaning and the three-choice Agni Q8. Exclude diet duration and the invalid Python Hindi Q21 extras. No live LLM paraphrase replaces the displayed assessment question. Provide a separate Help action for bounded explanations, clearly distinguished from the actual option wording.

Hindi MMS adapter returns WAV PCM16 mono using `model.config.sampling_rate`; it must not hardcode STT's 16 kHz as TTS output rate. English System.Speech adapter selects a qualified installed English voice, maintains rate 2 initially, synthesizes to a memory WAV stream, then returns metadata with the real rate/duration. [System.Speech WAV-stream output](https://learn.microsoft.com/en-us/dotnet/api/system.speech.synthesis.speechsynthesizer.setoutputtowavestream?view=netframework-4.8) is an available platform API, but the existing script does not use it yet. Preserve encoded text handling; never construct executable PowerShell from raw transcript text.

Android plays returned bytes through a tested media/PCM playback adapter. Enforce 8 MiB/120-second synthesized-output caps and validate WAV headers. Replay uses cached question audio; Pause can stop/restart current prompt in the first release, with true seek/pause optional if the player reliably supports it. Do not start mic on mere enqueue acknowledgement; use playback completion/failure. Pre-generate/cache only canonical non-patient questions/options, keyed by bank version, locale, voice/model digest/rate and text hash. Feedback/help audio containing user context is private and short-lived.

### 7.4 Upload first; optional bounded streaming later

The existing models consume complete waveforms; no inspected incremental decoding implementation exists. **Baseline is multipart utterance upload plus async jobs/polling.** This is simpler to replay/idempotently retry and test. Streaming input may reduce transfer delay, but must not be described as streaming IndicConformer/Whisper inference without new measured support.

Optional future contract after baseline acceptance: JWT-authenticated `POST /api/voice/sessions/{sid}/stream-tickets/` returns a single-use, session/question/revision-bound 30-second ticket. Open `wss://<django-host>/api/voice/streams/`, send the ticket in the first message, not URL query; Django ASGI/Channels or a dedicated authenticated gateway is additional infrastructure absent from current WSGI setup. Reject connections without timely authentication.

Protocol: `start` JSON contains request UUID, revision, question, purpose, codec `pcm_s16le`, rate 16000, mono; then sequenced 100 ms binary frames (3,200 bytes), max 150 frames/15 seconds; server sends bounded `ack(seq)` and enforces backpressure; `end` declares samples/hash; `cancel` discards buffers. Gateway assembles/validates the same utterance and dispatches the same private job. Results use the REST turn contract. No speculative partial text commits, background recording or unbounded resume buffer; disconnect discards unsubmitted bytes and user may retry with a new recording. Lost end/ack reuses the request ID only when identical content can be proven. No direct Android WebSocket to Ollama or private inference worker.

## 8. Concrete API contracts

All routes below except the existing assessment/auth APIs are **proposed**. JSON examples use symbolic hash/version values for readability; production validators require actual lowercase SHA-256 hex digests. Unknown fields rejected for voice schemas; UUIDs, enums, sizes and revisions validated. Public URLs are relative to the single configured Django origin. No endpoint accepts arbitrary model names, URLs, paths, patient IDs or score values.

### 8.1 Android → Django public API

Headers: existing patient `Authorization: Bearer <access>`, `Idempotency-Key: <UUID>` on mutating requests, trace/request UUID. JSON mutation keys also appear as `request_id`; both must agree. Multipart bodies use a JSON `metadata` part plus binary `audio`. Owner always comes from authenticated `request.user` and server tenant/origin; never from the body.

| Endpoint | Body / result | Required semantics |
|---|---|---|
| `POST /api/voice/sessions/` | JSON `request_id`, `client_assessment_id` UUID, `bank_version`, `locale`; 201 `{session_id, session_revision:0, locale, bank_version, expires_at, capabilities}` | Idempotent creation; owner-bound; no patient name/history. Capabilities identify enabled hi/en ASR/TTS and help, not unverified promises |
| `PATCH /api/voice/sessions/{sid}/` | `request_id`, `expected_revision`, optional `locale`, `question:{component,id}`; 200 updated revision/canonical question | Resolve question from approved manifest; navigation/language changes invalidate pending candidate/jobs/context. Reject stale revision 409 |
| `POST /api/voice/sessions/{sid}/playbacks/` | `request_id`, `expected_revision`, `purpose:question|candidate|explanation`, optional `turn_id/candidate_id`; 202 `{playback_id,status}` | Django selects approved question, candidate wording or validated help text. No arbitrary text/SSML from phone |
| `GET /api/voice/sessions/{sid}/playbacks/{pid}/` | 200 state; when done, `{status:"completed",audio_id,content_type:"audio/wav",sample_rate_hz,channels,duration_ms,sha256}` | Owner/revision checked, same-origin authenticated audio ID; no public/private-service URL or filesystem path |
| `GET /api/voice/sessions/{sid}/audio/{audio_id}/` | 200 binary `audio/wav`, Content-Length, `X-Audio-SHA256`, `Cache-Control: private, no-store` | Validate owner/session/source and output bounds before delivery. Static canonical question cache can exist behind this route; PHI audio must not enter public cache |
| `POST /api/voice/sessions/{sid}/turns/` | Multipart metadata + WAV; 202 `{turn_id,request_id,status:"queued",poll_after_ms:1000}` | Bind current question/locale/revision/purpose; verify hash; one active inference turn per session; return promptly without holding HTTP for inference |
| `GET /api/voice/sessions/{sid}/turns/{tid}/` | Queued/running/completed/failed/cancelled state; completed payload below | Fetch via server mapping, not caller-supplied internal job ID; no context snapshot exposure to phone |
| `DELETE /api/voice/sessions/{sid}/turns/{tid}/` | 204 cancel | Idempotent best effort; mark result unusable immediately and schedule private cancellation; running kernel may finish but cannot commit |
| `POST /api/voice/sessions/{sid}/confirmations/` | Candidate-bound confirmation body below; 200 receipt | Never writes score/result records; locks/checks revision and consumes one candidate atomically; replay same request returns same receipt |
| `DELETE /api/voice/sessions/{sid}/` | 204 | Close, invalidate tickets, cancel jobs, purge transient context/audio; existing assessment drafts/results unaffected |

Turn metadata example:

```json
{
  "request_id": "d4d676b0-e302-4bbd-8bab-5bc6f57423bc",
  "expected_revision": 4,
  "bank_version": "<64-lowercase-hex-manifest-sha256>",
  "question": {"component": "vikriti", "id": "V1"},
  "locale": "hi-IN",
  "purpose": "answer",
  "audio_sha256": "<64-lowercase-hex-wav-sha256>"
}
```

`purpose` is `answer`, `confirmation` or `question_help`. A confirmation turn additionally requires the outstanding `candidate_id`; it recognizes only yes/no/unknown for that candidate. A help turn cannot supply/confirm an answer. Silence returns a completed `no_speech` outcome with no candidate; malformed audio is a request error.

Completed answer example:

```json
{
  "turn_id": "f26c23b7-8fb1-4b23-872f-65b6bb6d7ee5",
  "request_id": "d4d676b0-e302-4bbd-8bab-5bc6f57423bc",
  "status": "completed",
  "session_revision": 4,
  "bank_version": "<64-lowercase-hex-manifest-sha256>",
  "question": {"component": "vikriti", "id": "V1"},
  "locale": "hi-IN",
  "transcript": "विकल्प दो",
  "outcome": "matched",
  "candidate_id": "493ed353-a037-47ed-aa76-df2bcf0c799f",
  "candidate_option_ids": ["somewhat"],
  "requires_confirmation": true,
  "evidence": "explicit_option_command",
  "provenance": {"asr_profile": "indicconformer_hi_rnnt", "fallback_used": false, "interpreter": "deterministic"}
}
```

Other outcomes: `ambiguous`, `no_match`, `no_speech`, `help`, `confirmation`. Only matched answer creates a candidate; ambiguous may carry allowed candidate IDs but not a selectable default. `help` carries bounded `help_text`, not a proposed answer. `confirmation` carries `confirmation_intent:yes|no|unknown` and the original candidate ID. Provider statistics, if retained internally, are explicitly named with their meaning and are not presented as clinical certainty. Client sees profile identifiers, not machine paths, raw stack traces or internal credentials.

Touch-confirmation example:

```json
{
  "request_id": "4c8811ef-fc59-4428-b8cb-f28f0c19672e",
  "expected_revision": 4,
  "turn_id": "f26c23b7-8fb1-4b23-872f-65b6bb6d7ee5",
  "candidate_id": "493ed353-a037-47ed-aa76-df2bcf0c799f",
  "option_id": "somewhat",
  "accepted": true,
  "mode": "touch"
}
```

For `mode:"spoken"`, also require `confirmation_turn_id` whose completed purpose is confirmation, with `yes` for this same candidate/revision. `no/unknown` never commits. Django returns `{receipt_id,request_id,question,option_id,bank_version,session_revision:5}`. A different candidate/body under the same idempotency key is 409. Android validates owner/current question/option and expected revision transition, then commits once locally; ignore duplicate receipts. If commit is interrupted, the same confirmation request can retrieve the receipt while its session lives. The receipt is transient workflow evidence, not a medical record or a replacement for canonical sync.

Candidate expiry proposal: 5 minutes or earlier question/locale/session change. Expired candidate requires a fresh answer/confirmation, not automatic acceptance. Type Instead switches to the existing native answer path and is explicitly a text action; it need not invent a service receipt if the service is unavailable.

### 8.2 Django → private Python service

Private prefix `/v1/`; accessible only from the authenticated gateway/workers. Protect with mTLS and a short-lived asymmetric signed service grant issued by Django using a separate service keypair, not the patient JWT secret. Claims: issuer, audience `vedamrit-voice`, `iat/exp` (proposal 60 s), `jti`, pseudonymous subject/session, permitted operation, request ID, bank/revision, audio hash and canonical metadata hash. TLS client identity must match the issuer's permitted deployment. Verify digest of parsed canonical metadata/audio, not unstable raw multipart boundaries. Verify on submission/status/audio/cancel, with newly issued grants for later requests. Rotate keys using allowlisted `kid`; fail closed. No static credential in Android or source.

| Private endpoint | Contract |
|---|---|
| `POST /v1/inference-jobs` | Multipart audio + metadata described below; 202 `{job_id,request_id,status}`. Idempotent for signed subject/request/payload digest |
| `GET /v1/inference-jobs/{job_id}` | Same task-state enum; final transcript/interpretation/provenance plus proposed context delta; scoped to original subject and operation |
| `DELETE /v1/inference-jobs/{job_id}` | 204; mark cancelled, release queued resources, discard late output |
| `POST /v1/synthesis-jobs` | JSON `{request_id,subject_session,revision,locale,purpose,text,text_sha256,voice_profile,deadline_ms}`; 202 job ID. Text comes only from Django-validated canonical/help content; profile allowlist |
| `GET /v1/synthesis-jobs/{job_id}` | State + bounded audio metadata on completion |
| `GET /v1/audio/{audio_id}` | Scoped authenticated binary WAV, metadata/hash; no shared URL/file path |
| `GET /health/live` | Process health only, no PHI |
| `GET /health/ready` | Internal readiness/capabilities/model digest status, protected/allowlisted; return unavailable when required configured model is not warmed |

Internal inference metadata extends the public validated fields with `subject_session` pseudonym, `request_id`, `revision`, `deadline_ms`, and:

```json
{
  "question_snapshot": {
    "component": "vikriti",
    "id": "V1",
    "prompt": "<approved current localized question>",
    "options": [
      {"id": "not_at_all", "label": "बिल्कुल नहीं"},
      {"id": "somewhat", "label": "कभी-कभी / कुछ हद तक"},
      {"id": "very_often", "label": "बहुत बार"}
    ]
  },
  "context": {"version": 4, "exchanges": []},
  "policy": {"mode": "assessment", "durable_memory": false, "book_rag": false}
}
```

Question/options are provided by Django from its packaged authoritative export; service validates field/option limits and bound signature. Do not let external callers supply competing instructions. At most five bounded exchanges, combined context limit 8 KiB and individual transcript limit 500 Unicode code points. `context` is for compatible conversation/help; answer parser cannot consult arbitrary remembered preferences. Results propose a context delta, which Django commits once only if current revision/task purpose matches. No service callback or database write is needed; gateway polling avoids public webhook attack surface.

HTTP retry must not duplicate generation, context append or inference cost: store `(service subject,request UUID,payload digest)->job ID` at atomic enqueue, including a recoverable dispatch state. A replayed grant for identical request returns the same job; same ID/different digest returns 409. `jti` cannot be reused for a different operation/body. Django reserves its own turn mapping before dispatch, then reconciles retry after lost acknowledgement using the same private request ID. Different users with identical UUIDs remain separate. Never hold a PostgreSQL user-row transaction open during model inference.

### 8.3 Errors, time budgets and retries

Stable error envelope:

```json
{
  "error": {"code": "voice_unavailable", "message": "Voice processing is unavailable. Retry or type your answer.", "retryable": true},
  "request_id": "d4d676b0-e302-4bbd-8bab-5bc6f57423bc"
}
```

| HTTP / outcome | Code and client behavior |
|---|---|
| 400/415 | `invalid_audio`, `invalid_request`, `unsupported_format`; fix/re-record, no unchanged automatic retry |
| 401/403 | Existing patient refresh-once for 401; re-authenticate if rejected. Service-auth failures reported as sanitized gateway unavailable, not a request to expose patient tokens |
| 404 | Unknown/not-owned session/job/audio deliberately indistinguishable; no enumeration |
| 409 | `stale_revision`, `bank_mismatch`, `idempotency_conflict`, `candidate_expired`; reload current state or re-answer, preserve native drafts |
| 410 | `session_expired`/`audio_expired` for known owned resource; re-create session/replay as appropriate |
| 413 | `payload_too_large`; stop oversize capture/request |
| 429 | `rate_limited`/`queue_full`, Retry-After; no retry loop or dropped confirmed answers |
| 502/503/504 | `upstream_invalid`, `model_unavailable`, `voice_timeout`; one bounded retry of same request/job where safe, then explicit retry/Type Instead |
| Completed `no_speech/no_match/ambiguous` | Domain outcome, not transport 500; localized clarification, new recording gets new request UUID |

Initial proposed limits, to qualify rather than promise: gateway enqueue acknowledgement ≤5 s; internal acceptance ≤3 s; total inference deadline 60 s including queue; queue wait ≤5 s; each ASR/Ollama stage bounded by remaining deadline, initial per-stage cap 20 s; dispatch fallback only if budget remains. Poll after 1 s, backing off to 2 s with jitter and a hard deadline; no automatic endless polling. Remote compute may finish after cancellation; cancellation tombstones and revision checks prevent delivery/commit. Limit one queued/running turn per session, per-patient initial 12 audio submissions/minute with burst 3, and finite per-worker queue; tune from observed workload. Confirmations, media and polling need their own bounded quotas so 53 questions can complete without accidental denial.

For transient dispatch loss/401/network error, retry **identical repeatable bytes and request UUID**; existing TokenRefreshAuthenticator must be tested with multipart request bodies. New spoken attempt/new content gets a new UUID. Poll resumes an accepted turn instead of reuploading; app process death deliberately discards unfinished raw audio and reopens the question. No background raw-audio outbox is proposed.

### 8.4 Existing final assessment contract stays unchanged

`POST /api/agentic/assessments/` continues to receive `submission_id` UUID and `assessment_profile` containing native serialized `prakriti_result`, `vikriti_result`, `agni_result`. First save 201, identical retry 200, conflicting content under same patient/submission ID 409. `GET /api/agentic/assessments/latest/` remains user-scoped; dirty local changes block restore. Plans still pin the exact synced assessment ID/version.

Native fields remain those in `AssessmentProfileStore`/result stores: Prakriti aggregate scores/percentages/classification/count; Vikriti answer map/scores/severities/percentages/prakritiType/timestamp; Agni answer map/scores/dominance/mixed flags/timestamp. No transcript, raw audio, locale or model metadata enters these existing hashed result blocks. Separate voice requests do not invoke or alter the main agentic pipeline. Django's existing serializer structurally validates results but does not independently re-score them; adding a server scoring implementation is outside this integration.

## 9. Deployment, dependencies, latency and privacy

### 9.1 Repository layout and service lifecycle

Keep `D:\VedAmrit` and `D:\vedamrit-voice-assistant` as distinct Git repositories; no submodule requirement, project copy or shared virtualenv. Add the following proposed service package to the **voice** repository:

```text
voice_service/
  app.py, schemas.py, settings.py, auth.py, jobs.py, worker.py
  audio/validation.py, wav.py, endpointing.py
  asr/indicconformer.py, whisper.py
  tts/mms_hindi.py, windows_english.py
  dialogue/context.py, conversation.py, ollama_client.py
  assessment/interpreter.py
tests/service/  # pure/unit/contract/security tests, separate from desktop experiments
pyproject.toml, requirements-service.lock, deployment/  # proposed
```

Extract compatible functions into these import-safe modules or shared internal modules **inside V**, and have existing CLI scripts call the extracted functions later. Do not copy large script bodies into the main repo. Preserve CLI behavior through regression tests when changing their imports. Django gets a lightweight `B/apps/voice_gateway/` package (client/serializers/views/session store/contracts), independent of Torch/Whisper/Ollama Python package installation. Share an OpenAPI/schema contract artifact and generated question manifest with versioned release checks, not runtime imports across folders.

Pilot deployment: Windows host/private network to retain existing English System.Speech, dedicated non-interactive service account and approved English voice; local Ollama bound to loopback/private worker network; ASR/TTS worker with pre-staged models. FastAPI private edge and model worker are separate processes; Redis/queue behind private ACLs. Do not require a logged-in desktop/audio device: synthesized bytes must work headlessly. If System.Speech cannot run under the deployment account, English voice readiness fails and remains text-only until an explicit compatible hosting decision; it does not silently switch engines. Linux production would need an approved Windows TTS side-worker or separately approved English backend, and its deployment contract must be revised accordingly.

Load each heavyweight model once per qualified worker; HTTP worker count must not multiply model copies accidentally. Begin one in-flight operation per model instance, explicit bounded queue, separate ASR/LLM/TTS resource budgets and shared caching only for non-patient prompts. Use a worker supervisor with startup/readiness, graceful drain and bounded termination. Kernel/subprocess hangs require process-level timeout/restart; an async task cancel alone may not stop native inference. Inspect process/thread/binary compatibility and GPU contention before increasing parallelism.

Pre-stage approved existing model artifacts; record model ID, local path, revision/digest, dtype, decoder and runtime lock. Review remote custom code, pin revision and validate caches; never call unpinned internet loaders inside public requests. Deployment warmup uses synthetic audio/text, then readiness reflects actual successfully loaded profiles. Missing weights/credentials/runtime report unavailable; do not download at request time. No dependency installation/download occurs in this planning revision.

### 9.2 Runtime and model compatibility matrix

| Component | Actual inspected declaration/metadata | Required qualification |
|---|---|---|
| Main backend | `.python-version`/requirements declare Python 3.12; observed `.venv` metadata 3.13.14 | Preserve running environment during planning; qualify Django gateway in an isolated supported environment |
| Main dependencies | Requirements Django 5.2.18/DRF 3.18.3/SimpleJWT 5.5.1; installed metadata Django 5.1.4/DRF 3.15.2/SimpleJWT 5.3.1 | Lock/test actual target; no incidental upgrade in voice integration |
| Voice envs | `.venv` Python 3.11.9, Ollama 0.6.3 metadata; `.venv-1` Python 3.14.3 | Neither is assumed a qualified complete runtime; create a separate locked service environment only after approval |
| Voice ML metadata | `.venv-1`: Torch 2.14.1, torchaudio 2.11.0, Transformers 5.20.1, faster-whisper 1.2.1, CTranslate2 4.8.3, ONNX Runtime 1.31.0 | These are directory observations, not successful imports. Torch/torchaudio versions differ; binary/runtime/model remote-code smoke tests mandatory. Choose compatible pins from proven execution, not name matching |
| Audio/client metadata | NumPy 2.5.4, sounddevice 0.5.6, soundfile 0.14.0, Ollama 0.6.3 in voice alternate env | Service needs waveform/WAV support and Ollama client; server routes must not require a microphone/speaker. Retain sounddevice only for CLI |
| IndicConformer Hindi | 600M model, hi RNNT, custom `AutoModel` code | Publisher labels MIT and 22 Indic languages; 600M FP32 parameters alone imply about 2.4 GB before overhead. Model access conditions/cache and exact RAM/latency remain unverified |
| English Whisper | `base.en`, CPU/int8 in complete script | Preserve first; consume generator fully during timing/error handling, cache weights, validate accents/short commands |
| Hindi Whisper fallback | `medium` CPU/int8 in earlier script; `small/medium` in experiments | Deploy one explicitly qualified multilingual fallback profile; memory and timeout measured; no fallback download |
| Ollama | phase44 `gemma3:4b`; earlier Qwen 1.7b and Modelfile Qwen 4b | Independent server/version/model digest, prewarm and availability; quantization/context determines memory. Structured extraction and English conversation are adaptations to test |
| Hindi TTS | `facebook/mms-tts-hin`, VITS | Publisher labels 36.3M parameters and CC-BY-NC 4.0. Preserve integration design but verify intended release use against model terms before distribution/deployment; not an assumed commercial permission |
| English TTS | Windows PowerShell + System.Speech, rate 2 | Headless account/installed voice/WAV output/subprocess isolation; Windows-bound, no Linux portability claim |
| New orchestration | FastAPI/Uvicorn, schema validation, multipart handling, HTTP client, service auth and shared ephemeral queue/session store | Proposed new dependencies only; separate locks in each repo; compatible versions selected and tested during implementation |
| Android | min24, compile/target36, Kotlin/Compose, Retrofit/OkHttp/coroutines | AudioRecord/encoder/playback plus existing network/auth stack; no STT model, SpeechRecognizer or TTS SDK added |

Primary technical references: publisher [IndicConformer card](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual), publisher [MMS Hindi card](https://huggingface.co/facebook/mms-tts-hin), [faster-whisper implementation/docs](https://github.com/SYSTRAN/faster-whisper). These support model/API details, not local execution claims. Existing model caches, Ollama inventory, GPU/driver and installed voice licensing/availability were not inspected or modified.

### 9.3 Latency and availability plan

Measure capture, upload, Django auth/validation, queue wait, ASR, optional fallback, deterministic/LLM interpretation, TTS, download/playback separately. Report cold/warm p50/p95, sample count, errors/cancellations and realistic concurrent users. No source inspection establishes a real-time guarantee.

Initial hypotheses for qualification: warm ASR+interpretation median ≤5 s/p95 ≤10 s for short answers, playback from canonical cache ≤2 s on a controlled network, total hard inference deadline 60 s. CPU medium Whisper fallback and cold models may exceed interactive targets; record that rather than hide them. Warmup, model reuse, canonical TTS caching and avoiding unnecessary LLM calls are first optimizations. GPU deployment is optional and must be justified by measured target/cost/resource isolation; do not assert a specific VRAM minimum without measurement. Test CPU/GPU profile parity before changing inference dtype/decoder.

Offline phone behavior: no remote ASR/Ollama/TTS inference. Show service/network unavailable, retain confirmed local progress, offer Type Instead and existing local scoring; retry when connected. Previously cached public question audio may replay only if present/version-matched. Do not promise complete offline voice merely because Python models can run offline on their host. No automatic Android speech replacement.

### 9.4 Data handling and failure isolation

| Data | Proposed scope/lifetime | Required controls |
|---|---|---|
| Raw capture | Android bounded memory until accepted/cancelled, max60 s; gateway validates then passes on | No external files/logs/backups; repeatable bytes only for bounded retry |
| Raw inference audio | Private worker memory or isolated ephemeral RAM-backed blob, TTL120 s, delete after ASR/cancel/failure | Dedicated no-persistence store, byte/queue caps, cleanup on crash/restart; grace reaper, not just success cleanup |
| Transcript/candidate/help | Ephemeral per-owner session/job, no patient records; idle30 min/absolute2 h | Encrypted transport/store controls, sanitized logs, delete on session close/expiry; no durable desktop memory |
| Job result/audio | Result ID mapping TTL10 min; contextual feedback audio ≤5 min; session may expire sooner | Owner-scoped retrieval, no public URL/cache, expiry enforced at both hops |
| Static question audio | Versioned non-patient cache | Text/model/locale hashes, bounded cache; invalidation on manifest/voice update |
| Confirmed answers/results | Existing patient-scoped drafts/stores and final Django assessment JSON | Preserve auth, edit markers, UUID/version outbox, no new audio fields |
| Tokens | Existing Android/Django JWT handling; separate private service keypair/cert | Never forward refresh/access tokens to inference/Ollama; no credentials in APK/log/body |

Multipart frameworks can spool files to disk; configure/verify Django upload handlers, proxies and FastAPI parsing rather than claim “memory only” because code uses `UploadFile`. See [FastAPI file upload handling](https://fastapi.tiangolo.com/tutorial/request-files/). Use strict size limits before body buffering; protect decoder against decompression/malformed headers; temp paths never chosen by caller. If disk is unavoidable, specify private encrypted/temp storage and enforce deletion/reaper tests before release.

Existing Android tokens/results are private SharedPreferences, not encrypted by their implementation; `allowBackup=true` and template backup rules require scoped review. New voice state must not worsen this by persisting audio/transcripts. Do not silently migrate/reset existing token stores. Log anonymous request timing/profile/error codes only, with content redaction and no DEBUG_LLM transcript dumps. No shell command, file path, model loader option or Ollama tool call comes from patient text. Treat generation as untrusted proposals with bounded schemas.

## 10. Revised phase-by-phase roadmap

All steps are future implementation, pending approval. Prefixes resolve through section 2. New files/task/test names are proposed; no application file listed here was created by this revision. Each phase retains the original request's 17 planning fields. Commands refer to the future command catalog in section 12.

### Phase 1 — Architecture, canonical contract and content gate

1. **Objective:** Approve the separate-service boundary, versioned contracts and canonical content mapping before coding inference integration.
2. **Existing status:** Detailed source audit exists; no service, HTTP contract or reviewed current-bank Hindi export exists.
3. **Prerequisites:** Implementation approval, working-tree baseline, target Windows service host/OnePlus identification; no model downloads required for this review.
4. **Inspect:** All section 5 source functions; `A/AppNavigation.kt`, three `*AssessmentEngine.kt`, `B/apps/agentic_reports/assessment_sync.py`, existing environment manifests/metadata.
5. **Create:** `M/docs/voice-architecture-decision.md`, `M/contracts/assessment-voice/` schemas/review specification, `V/docs/service-architecture.md`.
6. **Modify:** This plan as evidence resolves decisions; no scoring edits.
7. **Android changes:** Define recorder/player, session and confirmation events; preserve active text route.
8. **Python/backend changes:** Specify import-safe extraction, Windows TTS deployment, private API and gateway responsibilities.
9. **API changes:** Ratify section 8 schemas/errors/version rules; no live routes yet.
10. **Data flow:** Existing question → reviewed manifest → signed current-question inference context → existing option IDs.
11. **Execution order:** Baseline; canonical ID/translation review; model inventory plan; contract examples/schema; ownership/privacy review; architecture acceptance.
12. **Risks:** Alternate Python Vikriti meanings, malformed Hindi Q21, runtime mismatch, assuming headless English TTS or installed Ollama model.
13. **Tests/commands:** T-CONTRACT design validation and manifest-count cases; inspect without application imports. No heavy model tests in this step.
14. **Acceptance:** One architecture with retained IndicConformer/Whisper/Ollama/TTS, no new scoring authority, exact question mapping and explicit unresolved deployment items.
15. **Deliverables:** Architecture decision, canonical mapping review, API schemas and dependency qualification checklist.
16. **Rollback:** Revise documents; existing text/CLI applications unchanged.
17. **Previous-phase dependencies:** None; suggested implementation starting phase.

### Phase 2 — Extract reusable Python adapters without breaking CLI

1. **Objective:** Turn inspected model/dialogue behavior into import-safe service building blocks in the voice repo.
2. **Existing status:** Model inference exists, but hardware/global state/import-time loading and interactive loops are coupled.
3. **Prerequisites:** Phase 1, isolated qualified service environment and available approved caches; download/install only in separately authorized setup.
4. **Inspect:** `V/backend/voice_assistant_phase44.py`, `voice_assistant.py`, complete assessment script, `offline_tts.py`, `context_manager.py`, `natural_hindi.py`, `speech_clarification.py`.
5. **Create:** Proposed `V/voice_service/asr/`, `tts/`, `audio/`, `dialogue/`, `assessment/` adapters; `V/tests/service/unit/`, `V/pyproject.toml`, lock manifest.
6. **Modify:** Relevant existing CLI imports/wrappers only as needed to call extracted logic; retain PC recorder/player entrypoints and behavior.
7. **Android changes:** None.
8. **Python/backend changes:** Extract model constructors/inference; inject state/client; split synthesis from playback; correct/test clarifier regex; adapt parser; no shared patient SQLite use.
9. **API changes:** Internal typed adapter interfaces first; public job schemas remain Phase 1 contract.
10. **Data flow:** Validated PCM → retained ASR → typed result; text → retained synthesis → WAV; bounded context → existing compatible dialogue logic.
11. **Execution order:** Pure function tests; context isolation; ASR extraction; TTS output split; Ollama wrapper; CLI regression; import-side-effect checks.
12. **Risks:** “Safe” import still loads MMS or creates SQLite; subprocess text injection; incompatible binaries; careless parser port preserves negation bug.
13. **Tests/commands:** T-VOICE-PURE; optional T-MODEL after prepared environment; CLI mock-I/O regressions; assert imports create no DB/audio/model downloads.
14. **Acceptance:** Adapters use existing technologies, import safely, return bytes/data without PC I/O; CLI remains functional in its qualified environment.
15. **Deliverables:** Reviewed extraction diff, locked runtime candidate, source-to-adapter traceability and unit evidence.
16. **Rollback:** Revert bounded adapter/CLI commits in V only; keep original CLI artifacts and main repo untouched.
17. **Previous-phase dependencies:** Phase 1.

### Phase 3 — Deployable private inference service and model workers

1. **Objective:** Implement bounded jobs, model lifecycle, service auth, health and server audio responses.
2. **Existing status:** No HTTP service, job queue or deployment package in V.
3. **Prerequisites:** Phase 2 adapters, certificate/key configuration, private network, ephemeral store and qualified Windows headless account/voices.
4. **Inspect:** Extracted adapters and section 8/9 contracts; actual model revision/cache inventory; `V/Modelfile.vedamrit` versus active phase44 model config.
5. **Create:** `V/voice_service/{app,schemas,settings,auth,jobs,worker}.py`, `V/deployment/`, `V/tests/service/{contract,security,model}/`.
6. **Modify:** Service dependency lock/config examples with no secrets; extracted adapter lifecycle if qualification reveals issues.
7. **Android changes:** None.
8. **Python/backend changes:** Private FastAPI edge, worker/model registry, queue/byte/concurrency/deadline caps, warmed readiness, typed errors, controlled WAV synthesis/output retrieval.
9. **API changes:** Implement private `/v1/inference-jobs`, synthesis jobs/audio/status/cancel and health routes only.
10. **Data flow:** Signed request → atomic enqueue → retained model adapter → bounded private result/audio; no clinical DB connection.
11. **Execution order:** Schema/auth; fake jobs; worker supervisor; model preload; Hindi/English synthetic inference; TTS wave delivery; cleanup/failure/restart tests.
12. **Risks:** Worker replication exhausts RAM/VRAM; queue hangs; Windows voice missing; native cancel ineffective; accidental model downloads.
13. **Tests/commands:** T-VOICE-PURE, T-CONTRACT, prepared T-MODEL and T-SERVICE-START; forged grant/replay/body tamper, full queue, watchdog kill, audio expiry.
14. **Acceptance:** Retained technologies actually load and perform smoke tests in service account; no PC audio hardware required; authenticated bounded jobs and readiness work.
15. **Deliverables:** Private service, deployment/runbook, profile/digest inventory, smoke/resource/cleanup report.
16. **Rollback:** Stop private routing/service, preserve CLI and staged model caches; no main DB changes.
17. **Previous-phase dependencies:** Phases 1–2.

### Phase 4 — Django voice gateway and canonical manifest

1. **Objective:** Add patient-authenticated public boundary and owner/revision/idempotency enforcement while keeping inference outside Django.
2. **Existing status:** Existing JWT/assessment APIs available; voice gateway/session store/export absent.
3. **Prerequisites:** Phases 1/3 schemas, private service test endpoint, dedicated Redis/credentials, reviewed current-question Hindi translations.
4. **Inspect:** `B/vedaahar_backend/{urls,settings}.py`; auth handlers; `A/network/PatientSession.kt`; `B/apps/agentic_reports/{views,serializers,assessment_sync}.py`; canonical Kotlin banks.
5. **Create:** `B/apps/voice_gateway/{apps,urls,views,serializers,client,sessions,contracts}.py`, packaged generated manifest, `test_voice_gateway.py`; manifest export task/test and `M/contracts/assessment-voice/manifest.json`.
6. **Modify:** Main URL/app/settings registration and backend dependency/config examples only as justified; exporter/build wiring. No assessment model/migration or JWT behavior change.
7. **Android changes:** Generate/export from current model objects; no alternate questions/score weights in service.
8. **Python/backend changes:** Django sessions/CAS, auth filters, signed private requests, result membership checks, audio proxy, sanitized errors; isolated API tests.
9. **API changes:** Public session/question/turn/playback/confirmation lifecycle in section 8; existing assessment endpoints unchanged.
10. **Data flow:** request.user → private owner mapping → canonical snapshot → private job → validated candidate/receipt; no voice patient records.
11. **Execution order:** Manifest/version; fake private client; session ownership; idempotent dispatch; polling/audio; candidate/confirmation; failure/race checks.
12. **Risks:** Patient-supplied question text/ID trusted; lost enqueue acknowledgement; stale revision writes; different bank versions; spooled audio retention.
13. **Tests/commands:** T-DJANGO, T-CONTRACT; unknown keys/version, wrong user, signed-body mismatch, lost ack, duplicate context append, stale receipt, audio enumeration.
14. **Acceptance:** Django is sole public/auth boundary; no model imports; identical retries recover same turn; wrong-owner/stale data never returned or committed.
15. **Deliverables:** Lightweight gateway, generated manifest workflow, OpenAPI schemas and ownership/idempotency test results.
16. **Rollback:** Disable/remove voice URL registration; existing auth/assessment/agentic functionality stays active; expire ephemeral sessions only.
17. **Previous-phase dependencies:** Phases 1–3; fake-client gateway work can begin after schemas are fixed.

### Phase 5 — Method selection and voice screen scaffold

1. **Objective:** Add Text/Voice choices and a clear audio/transcript/confirmation UI without changing text questionnaire behavior.
2. **Existing status:** Home goes directly to sequential text; voice helper is partial and not mounted.
3. **Prerequisites:** Phase 1 design; gateway schemas; existing theme; no supplied exact visual reference.
4. **Inspect:** `A/AppNavigation.kt`, `PatientDashboardScreen.kt`, `DietAssessmentScreen.kt`, `ui/theme/*`, current auth route guard/chrome exclusions.
5. **Create:** `A/assessment/AssessmentMethodSelectionScreen.kt`; `A/voice/{VoiceAssessmentScreen,VoiceAssessmentViewModel,VoiceAssessmentState}.kt`; fake recorder/player/client interfaces; UI tests.
6. **Modify:** Navigation launch callbacks/guard, minimally; preserve existing `dosha_assessment` text destination and legacy retake behavior.
7. **Android changes:** Section/question/progress, full options, mic state, transcript/candidate, Confirm/Choose Again, Replay/Pause/Retry/Previous/Type Instead and sync state. Placeholder/gate until integration qualifies.
8. **Python/backend changes:** None beyond fake contract fixtures.
9. **API changes:** Kotlin DTO/interface scaffold matches public contract; no direct private-service client.
10. **Data flow:** Home → selection → existing text or gated voice → fakes; visiting selection never clears drafts/results.
11. **Execution order:** Baseline screenshots; stateless UI; route/guard; fake states; accessibility/back/mode transitions.
12. **Risks:** Navigation guard rejects new route, accidental retake, fake listening animation presented as real capture, duplicate tap.
13. **Tests/commands:** T-ANDROID-BUILD, T-ANDROID-VOICE, T-UI; selection/back/auth/diet entry, option count, font scaling, no commit on partial/scaffold state.
14. **Acceptance:** Text unaffected, voice UI honest and accessible, no result writes from scaffold.
15. **Deliverables:** Selection/scaffold, previews, navigation/UI evidence.
16. **Rollback:** Restore direct text entry/placeholder only; retain all patient data.
17. **Previous-phase dependencies:** Phase 1; live route additionally needs Phase 4.

### Phase 6 — Android recording, authenticated upload and turn jobs

1. **Objective:** Capture phone audio and deliver it securely to retained server ASR through Django.
2. **Existing status:** No AudioRecord flow, mic permission, WAV encoder or voice HTTP DTOs.
3. **Prerequisites:** Phases 3–5 live/fake boundaries; isolated device/test account; recorder format validated.
4. **Inspect:** Manifest; `A/network/{ApiClient,AuthInterceptor,TokenRefreshAuthenticator}.kt`; voice UI state; Python audio validation/ASR adapters.
5. **Create:** `A/voice/{AssessmentAudioRecorder,WavEncoder,VoiceRepository,VoiceTurnCoordinator}.kt`; `A/network/VoiceApi.kt`, `dto/VoiceDtos.kt`; recorder/network tests.
6. **Modify:** Manifest `RECORD_AUDIO`/optional mic feature; captured-owner API factory; voice ViewModel wiring. No recognition-service query/dependency needed.
7. **Android changes:** Permission/rationale/denial, bounded push-to-talk meter, PCM validation, repeatable byte upload, job poll/cancel, revision/callback guard and Type Instead.
8. **Python/backend changes:** Verify strict upload decoder/quality limits at both hops, not desktop microphone code.
9. **API changes:** Implement multipart turn use/status/cancel DTOs; optional streaming design stays disabled unless separately qualified with ASGI gateway.
10. **Data flow:** AudioRecord → PCM16 WAV → Django JWT → private IndicConformer/Whisper → owned final transcript.
11. **Execution order:** Fake capture tests; hardware format; permission; WAV; auth upload; 202/poll; cancellation/timeout; live hi/en transcription.
12. **Risks:** Wrong byte order/sample rate, raw body replay after refresh, buffer overflow, disk/temp leaks, stale async result, offline upload loop.
13. **Tests/commands:** T-ANDROID-VOICE/T-AUTH, T-UI, T-DJANGO, T-DEVICE; malformed/oversize/stereo/truncated WAV, silence, permission denial, 401 refresh, lost ack and cancel.
14. **Acceptance:** Correct bounded phone audio reaches intended Python model; no Android SpeechRecognizer; no premature answer write or unexpected recording retention.
15. **Deliverables:** Recorder/encoder/transport, model provenance display/debug evidence, permission/network/privacy tests.
16. **Rollback:** Disable mic action, show Type Instead/voice unavailable; keep confirmed drafts and text route.
17. **Previous-phase dependencies:** Phases 3–5; pure recorder code can use fakes earlier.

### Phase 7 — Server TTS and Android audio playback

1. **Objective:** Read canonical questions/options and clarification using retained Python/Windows TTS with returned audio.
2. **Existing status:** MMS/English System.Speech speak on PC; native helper is not selected assessment synthesis.
3. **Prerequisites:** Phase 2 TTS adaptation; Phase 3 headless synthesis; Phase 4 authenticated playback proxy; reviewed Hindi content.
4. **Inspect:** `V/backend/offline_tts.py:speak`, complete `SpeechIO.speak`, new TTS adapters, gateway playback routes, Android player lifecycle.
5. **Create:** `A/voice/{AssessmentAudioPlayer,AssessmentAudioCoordinator}.kt`; canonical audio cache tooling in V; playback/synthesis tests.
6. **Modify:** Voice ViewModel/player wiring and service TTS profiles; no activation of competing global Android narration.
7. **Android changes:** Play returned WAV, real completion/errors, replay/pause-stop/restart, cancel on mic/navigation/background; no simultaneous mic/player.
8. **Python/backend changes:** Pre-generate approved prompts, return actual TTS rate, validate output caps, private feedback audio expiry, voice readiness.
9. **API changes:** Playback/synthesis job/audio endpoints from section 8; no arbitrary text or file URL accepted from phone.
10. **Data flow:** Django approved text → MMS hi/System.Speech en → WAV/private ID → authenticated proxy → Android playback.
11. **Execution order:** Golden WAV tests; headless hi/en voice; proxy/auth; Android decode; state coordination; cache invalidation; cancellation cleanup.
12. **Risks:** Missing Windows voice, wrong output rate, question cache stale, service speaker accidentally used, PHI feedback cached publicly.
13. **Tests/commands:** T-MODEL/T-CONTRACT/T-ANDROID-VOICE/T-DEVICE; synthesis without audio hardware, missing voice, malformed WAV, cut playback, overlapping actions and expiry.
14. **Acceptance:** Existing server TTS technology provides playable hi/en output or honestly unavailable status; readable/typed fallback; no native TTS substitution.
15. **Deliverables:** Server synthesis/Android player integration, cache/readiness report, audio ownership tests.
16. **Rollback:** Disable playback; retain questions, confirmed answers and Type Instead; expire private audio only.
17. **Previous-phase dependencies:** Phases 2–5; Phase 6 for combined capture/playback tests.

### Phase 8 — Ollama interpretation and isolated assessment dialogue

1. **Objective:** Reuse existing Ollama/context/dialogue logic for safe candidate mapping and Help, with explicit confirmation.
2. **Existing status:** Hindi chat and numeric parser exist, but no constrained option schema/English conversation/session isolation.
3. **Prerequisites:** Canonical current-question manifest, Phase 2 extracted helpers, qualified Ollama profile, final transcripts and candidate APIs.
4. **Inspect:** `llm_answer`, `ask_vedamrit`, `process_question`, `is_yes/no`, `VedAmritContextManager`, `natural_hindi`, `SpeechClarifier`, existing numeric parser implementations.
5. **Create:** V constrained interpretation/schema/prompt tests, locale-aware dialogue wrapper and synthetic transcript corpus; Android candidate/confirmation tests.
6. **Modify:** V interpreter/context wrappers, gateway result validation/receipt wiring, voice UI; do not change score models or add general durable memory.
7. **Android changes:** Show heard text/full canonical candidate, explicit touch/spoken confirmation, clarify/choose again, bounded retries/Help, no auto-commit.
8. **Python/backend changes:** Exact commands first; bounded Ollama natural-answer enum extraction; isolated question-help messages/context; adapt English; no shared SQLite/profile globals.
9. **API changes:** Implement answer/confirmation/help outcomes and confirmation receipts as specified; no score fields.
10. **Data flow:** Current question+transcript → deterministic or Ollama candidate → Django membership/revision check → user confirmation → validated receipt.
11. **Execution order:** Grammar adversarial tests; structured JSON; stale/context isolation; hi/en help; yes/no binding; confirmation replay/expiry; integrated UI.
12. **Risks:** Prompt injection, ordinal inferred from meal counts, wrong JSON/out-of-list IDs, Hindi-only context assumed bilingual, social “yes” misread as confirmation.
13. **Tests/commands:** T-VOICE-PURE/T-CONTRACT/T-MODEL/T-ANDROID-VOICE; negation/multiple/ranges/code-switching, model timeout, repetition, wrong question, concurrent sessions and duplicate context append.
14. **Acceptance:** Existing technologies used, unresolved speech uncommitted, Help cannot alter answers, every proposal within current native option set, no global memory leak.
15. **Deliverables:** Adapted parser/dialogue, validated Ollama contract, locale corpus and confirmation evidence.
16. **Rollback:** Limit to explicit command grammar or typed choices; disable Ollama help/mapping while retaining existing models/service for later repair.
17. **Previous-phase dependencies:** Phases 2–7 for live flow; fake transcript/LLM work may start earlier.

### Phase 9 — Shared native assessment state, scoring and persistence

1. **Objective:** Feed confirmed choices from either input method into the existing engines/stores with durable progress.
2. **Existing status:** Working native scorers and sync; active sequential callback draft-save gap and local Compose state.
3. **Prerequisites:** Baseline text fixtures; stable candidate/receipt identity; preserve all working scoring code.
4. **Inspect:** `A/DietAssessmentScreen.kt:SequentialDoshaTestScreen`; three engines/result stores; `AssessmentDraftStore`, `AssessmentProfileStore`, `AssessmentSyncStore/Coordinator`; `PatientSession`.
5. **Create:** `A/assessment/{AssessmentSessionViewModel,AssessmentSessionState,AssessmentSessionStore,AssessmentQuestionAdapter}.kt`; parity/resume tests.
6. **Modify:** Narrow text/voice session delegation and per-confirmed-answer save; supplemental cursor/locale/version metadata, not canonical result schema.
7. **Android changes:** Shared validated commit, patient/operation checks, exactly-once advancement, mode switch/retake/process-death resume; use existing results UI.
8. **Python/backend changes:** None to scorer or durable records; gateway receipt is not score data.
9. **API changes:** No existing final assessment API changes; new voice workflow remains separate.
10. **Data flow:** Confirmed ID → draft → existing validator/generator → result store completion hooks → existing complete canonical outbox.
11. **Execution order:** Baseline parity; save/cursor fix; minimal state extraction; both UIs; full component validation; result hooks; retake/dependent-result policy tests.
12. **Risks:** Refactor text regression, mixing old/new components, sparse/corrupt drafts, save/receipt interruption; different live timestamps mistaken for scoring mismatch.
13. **Tests/commands:** T-SCORE/T-ASSESSMENT/T-UI; all classifications/ties, invalid IDs, Agni Q8, mode switch every section, process restart, receipt duplicate and sparse drafts.
14. **Acceptance:** Same maps yield same score/meaning; no new scoring system; confirmed answers survive, unconfirmed candidates do not persist; text behavior preserved with justified resume correction.
15. **Deliverables:** Shared session, durable save fix, parity/resume evidence and unchanged engine diff.
16. **Rollback:** Disable voice; revert bounded state wiring only; preserve old preference formats, patient results and outbox.
17. **Previous-phase dependencies:** Phases 5–8; state work can start with contract fakes earlier.

### Phase 10 — Cross-service auth, retries, privacy and sync hardening

1. **Objective:** Verify owner isolation, retry reconciliation and final result synchronization across both repositories.
2. **Existing status:** Existing JWT/version/idempotent assessment sync; new voice edge/private grants/storage need dedicated tests.
3. **Prerequisites:** Phases 3–9 integrated behind feature flag; isolated accounts/Redis/DB/TLS; stable backend origin.
4. **Inspect:** Auth client/refresh/namespace, gateway sessions/client, service auth/jobs/audio, existing canonical sync, network and backup rules.
5. **Create:** Cross-service isolation/retry tests in both repos; `M/docs/voice-privacy-and-sync.md`; `V/docs/service-security-and-retention.md`.
6. **Modify:** Focused gateway/adapter/cleanup fixes and narrow config/backup rules only as justified; no JWT overhaul/DB schema/agent rewrite.
7. **Android changes:** Visible retry/pending states; same-body refresh retries; cancel on owner change; no raw-audio background outbox.
8. **Python/backend changes:** TLS/grant replay/body binding, atomic enqueue/CAS, expiry/reaper, sanitized logs, exact owner lookup and existing final assessment POST.
9. **API changes:** Harden existing proposed contract; no incompatible score sync changes.
10. **Data flow:** Owner-bound voice session → confirmed native result → existing patient UUID/version sync and latest restore.
11. **Execution order:** Auth/forgery; duplicate/lost ack; stale revision/cancel; outage/restart; temp/log audit; final sync/restore; exact downstream reference.
12. **Risks:** Redis expiry loses transient job not drafts, leaking private audio via IDs, user JWT forwarded internally, late job after logout, partial acknowledgements.
13. **Tests/commands:** T-AUTH/T-DJANGO/T-CONTRACT, isolated PostgreSQL concurrency and T-DEVICE staging TLS. Check 401/409/429/503/deadline, key rotation, restart and cleanup failure.
14. **Acceptance:** No cross-owner audio/context/answer; idempotent inference and score sync; no retained patient audio/log content; exact verified assessment references preserved.
15. **Deliverables:** Security/privacy/retry evidence and operational failure runbook.
16. **Rollback:** Disable public voice entry/routes, drain private workers, expire transient state; existing text/assessment records untouched.
17. **Previous-phase dependencies:** Phases 3–9; security tests also accompany earlier phases.

### Phase 11 — Model, API, device and regression qualification

1. **Objective:** Establish correctness, language/audio quality and sustainable latency under realistic failures/load.
2. **Existing status:** Some native/API tests and manual Python experiments; no proven integrated service/OnePlus voice test.
3. **Prerequisites:** Prepared locked environments, synthetic/consented corpus, target OnePlus, isolated installed UID/test users, staging TLS and disposable DB.
4. **Inspect:** Existing scorer/auth/sync/adapter tests, V manual test scripts without running indiscriminate collection, all new service/gateway/audio tests.
5. **Create:** `M/docs/voice-test-matrix.md`, `voice-performance-results.md`; `V/tests/service/model/` fixtures/manifest; Android full-flow tests and isolated voice test build option.
6. **Modify:** Observed adapter/gateway/session defects only; debug-only `.voicetest` suffix/build wiring; no unrelated cleanup/upgrades.
7. **Android changes:** Test mic/player/permission/lifecycle/format on actual device; verify UI during long jobs and offline typed fallback.
8. **Python/backend changes:** Benchmark warm/cold ASR/fallback/Ollama/TTS, concurrent resources, process restart and queue saturation; pure/API tests remain model-free.
9. **API changes:** Only compatible corrections proven necessary by tests; freeze contract before final acceptance.
10. **Data flow:** Golden fixtures/fakes for deterministic CI; real model and hardware path separately tagged and measured.
11. **Execution order:** Pure tests; API/schema; real model smoke; hi/en corpus; gateway+service integration; device; load/noise/offline/security; final text regression.
12. **Risks:** Download on test collection, one-speaker accuracy claims, emulator mistaken for OnePlus, incomplete Whisper generator timing, owner app overwritten by instrumentation.
13. **Tests/commands:** All section 12 commands as applicable; full scenario matrix, sample counts/provenance and p50/p95/failures reported.
14. **Acceptance:** Deterministic gates green; zero silent invalid/unconfirmed writes/leaks; both languages qualified or explicitly gated; measured latency/resource/quality limitations documented.
15. **Deliverables:** Test/model/device/environment reports, fixed failures, release readiness recommendation.
16. **Rollback:** Disable failing profile/locale or voice feature; preserve text and confirmed records; roll back only measured optimizations causing regressions.
17. **Previous-phase dependencies:** Phases 1–10; do not defer necessary unit tests until this phase.

### Phase 12 — End-to-end acceptance and operational rollback rehearsal

1. **Objective:** Demonstrate complete text and service-backed voice paths and produce a reviewable go/no-go decision.
2. **Existing status:** Not implemented/tested by this planning task.
3. **Prerequisites:** Phase 11 evidence, approved translations/UI/privacy copy, staged deployments/contracts/model digests and tested rollback switch.
4. **Inspect:** Final diffs in both repos, contracts/deployments, engine hashes, existing sync/agent adapter, all acceptance evidence.
5. **Create:** `M/docs/voice-end-to-end-acceptance.md`, `voice-release-and-rollback.md`; V release manifest/runbook references.
6. **Modify:** Docs and narrowly scoped acceptance fixes; rerun affected gates after source changes.
7. **Android changes:** Home→selection→text/voice; recording/transcription/help/playback/confirm; Type Instead/resume; existing scores/results/sync.
8. **Python/backend changes:** Confirm actual retained model use, private auth/service failover behavior, exact synced reference consumed by unchanged agentic path.
9. **API changes:** None at this gate; incompatibility returns to contract/testing phases.
10. **Data flow:** Real phone → Django → IndicConformer/Whisper/Ollama/TTS → confirmation → native engine → existing patient records.
11. **Execution order:** Record versions; text run; equivalent voice run; score/payload comparison; restart/offline/account-switch; exact DB references; disable/drain rehearsal; document go/no-go.
12. **Risks:** TTS sounds complete while answer unsynced, wrong model/profile, unmatched bank releases, live timestamps create false hash expectations, missing deployment evidence.
13. **Tests/commands:** T-SCORE/T-ANDROID-VOICE/T-AUTH/T-DJANGO/T-CONTRACT/T-MODEL/T-DEVICE plus selected UI E2E; no live patient DB reset.
14. **Acceptance:** Checklist section 14 passes with evidence; failures remain blockers, not completion claims; deployment/publishing requires its own authorization.
15. **Deliverables:** Reviewable code/contract diffs in separate repos, acceptance/release notes, limitations and rollback evidence.
16. **Rollback:** Gate voice off, retain text; remove gateway routing first, drain service; keep canonical records/drafts/outbox; do not touch protected backup.
17. **Previous-phase dependencies:** All prior phases. Planning stops after this document, awaiting approval before any phase implementation.

## 11. File-level integration map and repository independence

| Repository / files | Planned treatment | Phase |
|---|---|---|
| `A/AppNavigation.kt`; `A/PatientDashboardScreen.kt` | Method/voice routes and intended launch callbacks; auth guard/back-stack/chrome maintained. Dashboard layout need not change if callback suffices | 5 |
| `A/DietAssessmentScreen.kt` | Preserve sequential text and result UI; narrow shared state/commit/draft changes | 9 |
| `A/prakriti/PrakritiAssessmentEngine.kt`, `A/vikriti/VikritiAssessmentEngine.kt`, `A/agni/AgniAssessmentEngine.kt` | Reuse unchanged; source of generated manifest and scoring authority | 1, 4, 9–12 |
| `A/dosha/*` legacy 15-question-era model/UI/scorer | Leave intact; not the voice scorer | All |
| Three existing `*ResultStore.kt`; `A/assessment/{AssessmentDraftStore,AssessmentProfileStore,CanonicalAssessment,AssessmentSyncStore,AssessmentSyncCoordinator,AssessmentRepository,AssessmentSyncSection}.kt` | Reuse existing patient persistence/canonical serialization/edit/readiness/restore/acknowledgement logic | 9–12 |
| `A/network/{ApiClient,AuthInterceptor,TokenRefreshAuthenticator,PatientSession,AuthTokenStore}.kt` | Reuse owner-bound JWT handling; add lightweight voice factory/timeout configuration only as justified | 6, 10 |
| Proposed `A/voice/*` UI, recorder/encoder/player/coordinator/repository; `A/network/VoiceApi.kt`, `dto/VoiceDtos.kt` | New Android I/O and API/UI, no model inference/second bank | 5–9 |
| `A/voice/VoiceAssistant.kt` | Existing native guide remains unchanged/dormant unless separately needed; do not use it to replace server TTS or activate competing narration | 5–7 |
| `M/app/src/main/AndroidManifest.xml` | Mic permission/optional feature; retain network security. No SpeechRecognizer service integration | 6 |
| `M/app/build.gradle.kts`, `gradle/libs.versions.toml`, backup XMLs | Minimal required dependency/feature-isolation/export wiring; explicit backup review, not broad upgrade/reset | 4, 5, 10–11 |
| Proposed `B/apps/voice_gateway/` | New Django contracts, auth-scoped sessions/client/job/audio proxy/confirmations; no Torch imports | 4, 10 |
| `B/vedaahar_backend/{settings,urls}.py`; `B/requirements.txt`, safe env examples | Register/configure gateway, private service trust and ephemeral store; qualify a separate lock; no real credentials committed | 4, 10 |
| Existing `B/apps/agentic_reports/{models,serializers,views,assessment_sync}.py` and `B/agent_engine/*` | Preserve records, scoring-input trust boundary and agent pipeline; add integration assertions rather than rewrite | 9–12 |
| `V/backend/voice_assistant_phase44.py`, `voice_assistant.py`, `offline_tts.py`, complete assessment script | Targeted adapter extraction while preserving CLI entrypoints; no wholesale movement into M | 2–3 |
| `V/backend/{context_manager,natural_hindi,speech_clarification,persistent_memory,search_rag}.py` | Reuse/adapt only as qualified in section 5. Persistent memory/RAG not activated for assessment answers | 2, 8 |
| Proposed `V/voice_service/`, `V/tests/service/`, deployment/lock files | Service-owned model inference, dialogue/synthesis, auth/jobs and tests in V repository | 2–3, 7–8, 10–12 |
| `V/backend/vedamrit_dosha_questions_bilingual.json`, saved answer JSON, storage databases and book tools | Reference only; never import alternate questions or unattributable saved answers into patient records | All |
| `D:\VedAmrit - Copy` | Never read/write/copy over as part of integration or rollback | All |

Contracts are versioned artifacts with compatibility tests in both repositories. Releases record the main app/backend commit, voice service commit, schema/manifest version, model profile/digest and environment locks. Deploy compatible gateway/service versions before enabling Android voice; default-off feature gate supports staged rollout. One repo can roll back a compatible service/client release without rewriting the other. Do not share `.env`, `.venv`, storage folders, private signing keys or patient databases.

## 12. Revised testing strategy and future commands

### 12.1 Coverage retained and new gates

Existing source tests to retain: `UT/PrakritiAssessmentEngineTest.kt`, `VikritiAssessmentEngineTest.kt`, `AgniAssessmentEngineTest.kt`; `UT/assessment/AssessmentRepositoryTest.kt`, `AssessmentHttpTest.kt`, `AssessmentSyncCoordinatorTest.kt`; `UT/network/PatientJwtHttpTest.kt`, `PatientSessionTest.kt`; `IT/assessment/AssessmentPatientStoreTest.kt`; `B/apps/authentication/tests.py:PatientAuthenticationApiTests`; `B/apps/agentic_reports/test_assessment_sync.py:AssessmentSynchronizationTests`; `B/agent_engine/tests/test_assessment_adapter.py`. These were not executed during planning. Store tests alone do not prove the active sequential screen saves drafts.

The voice repo's `test_context_manager.py` is a print-based example; ASR/microphone/Ollama scripts can load models, access hardware or call a running server. **Do not run pytest over `V/backend` indiscriminately.** Create a distinct service suite whose default collection/import path is model-free. Keep slow model/hardware tests explicitly tagged and opt-in; no test collection/download side effects.

| Gate | Required cases / evidence |
|---|---|
| Source/import reuse | Model constructors not executed at import; no SQLite/files/audio hardware side effects; CLI wrapper mock-I/O regression; exact retained model call/options traced to original functions |
| Canonical content | 21/21/11 counts; option IDs/case; current Vikriti wording; Hindi key/semantic review; no extra Q21 choices/diet duration; three-option Agni Q8; manifest hash disagreement rejected |
| Model ASR | Hindi IndicConformer and qualified multilingual Whisper fallback; English base.en; short commands/natural descriptions; accents/noise/silence/clipping; sample format/resampling; no fake confidence |
| Ollama/dialogue | Structured JSON/enum validity, prompt injection, malformed/out-of-list output, timeout/repetition; hi/en prompt behavior; current-question context, no cross-session leak, no duplicate remember on retry |
| TTS | MMS sample-rate/WAV correctness; headless Windows System.Speech English rate/voice; no PC playback; long-text/output cap; canonical cache invalidation; private help-audio expiry |
| Public/private contracts | Request/response schemas, 202/poll/cancel/media semantics, mTLS/grants/digest/audience/expiry, replay/body conflict, key rotation, internal errors sanitized |
| Session/isolation | Owner lookup, pseudonymous private subject, stale question/locale/revision, candidate yes/no binding, expiry/cleanup, simultaneous users, account change during upload/poll/playback/confirmation |
| Retry/restarts | Patient refresh replays identical repeatable WAV once; lost dispatch/acceptance/result/confirmation ack, atomic dedupe, worker/gateway/Redis restart, full queue/timeouts, no duplicated context/answer/inference |
| Android audio/UI | Permission denial/permanent denial/revocation/privacy toggle, true capture format, mic/player overlap, rapid taps, navigation/rotation/background/process death, same-question Type Instead/mode switching |
| Existing score parity | Same complete confirmed ID maps yield identical score/classification/percentages; fix timestamps for exact payload equality; no alternate scorer or LLM-generated score |
| Existing sync | Partial components blocked, complete snapshot, patient JWT/refresh, first201/retry200/conflict409/latest404, dirty restore wins, exact reference into unchanged agent pipeline |
| Privacy/retention | Logs/crash reports/proxies/Redis persistence/backups/tmp/header validation; raw audio deleted on failure/cancel/crash; no public feedback audio or transcript analytics |
| Physical/load | OnePlus model/API/OxygenOS and headset/speaker/noise; slow/lost/mobile network, offline typing; warm/cold p50/p95 stage timings, CPU/RAM/VRAM/queue metrics and concurrency |

No universal speech accuracy is inferred from a single sample/speaker. Use a versioned synthetic or consented non-identifying corpus with expected transcripts/acceptable candidate sets and explicit no-commit cases. Separate ASR word/character error, option proposal accuracy, clarification rate and false-confirmed-write rate. Report sample counts/failures, not just successful latency. For preliminary timing, at least 30 utterances per locale/condition is a starting measurement plan, not sufficient broad accuracy evidence. Zero silent invalid/unconfirmed writes and cross-patient leaks are hard gates; quality/latency thresholds require reviewed device/corpus results.

### 12.2 Command catalog — future execution only

**None of these commands were run during this planning revision.** New modules, pytest flags, Gradle tasks/classes/build flags below are proposed and must be implemented first. All commands assume already prepared compatible dependencies, credentials/TLS/test infrastructure and cached approved models. Missing prerequisites are reported, never permission for automatic installation/download.

From `D:\VedAmrit`:

```powershell
# T-ANDROID-BUILD
.\gradlew.bat --offline assembleDebug assembleDebugAndroidTest

# T-SCORE — retain existing engines
.\gradlew.bat --offline testDebugUnitTest --tests "com.example.vedaahar.PrakritiAssessmentEngineTest" --tests "com.example.vedaahar.VikritiAssessmentEngineTest" --tests "com.example.vedaahar.AgniAssessmentEngineTest"

# T-ANDROID-VOICE — proposed recorder/player/state/DTO tests
.\gradlew.bat --offline testDebugUnitTest --tests "com.example.vedaahar.voice.*"

# T-ASSESSMENT — shared session/parity/resume plus existing sync tests
.\gradlew.bat --offline testDebugUnitTest --tests "com.example.vedaahar.assessment.*"

# T-AUTH — existing auth and session-network contracts
.\gradlew.bat --offline testDebugUnitTest --tests "com.example.vedaahar.auth.*" --tests "com.example.vedaahar.network.PatientJwtHttpTest" --tests "com.example.vedaahar.network.PatientSessionTest"

# T-CONTRACT — proposed task, implemented through actual Kotlin bank models
.\gradlew.bat --offline verifyAssessmentVoiceManifest
```

T-CONTRACT also runs schema/fixture compatibility tests in both Python test suites. The manifest verifier/exporter task is proposed; it must use the authoritative model objects, not a brittle regex that silently misses changed questions. Do not hand-maintain independent question definitions to make tests pass.

T-UI uses a disposable emulator before Phase 11, or the proposed debug-only isolated application ID `com.vedamrit.voicetest` on the OnePlus. Implement `-PvoiceIsolationBuild=true` with a dedicated test backend requirement before using that flag; it does not currently exist. Reject combining it with existing booking isolation and do not install over the owner's normal package/session. Future example after isolation exists:

```powershell
adb devices
# Select the intended isolated emulator/device and dedicated backend origin first.
.\gradlew.bat --offline connectedDebugAndroidTest "-PvoiceIsolationBuild=true" "-PagenticApiBaseUrl=https://<ISOLATED_TEST_API_HOST>/" "-Pandroid.testInstrumentationRunnerArguments.class=com.example.vedaahar.voice.VoiceAssessmentFlowTest"
```

T-DJANGO from `D:\VedAmrit\backend`, in a fresh terminal with synthetic test configuration. Replace the interpreter path; do not assume observed mismatched `.venv` is qualified:

```powershell
$voiceGatewayTestPython = 'C:\path\to\qualified-django-test-env\Scripts\python.exe'
$env:VEDAMRIT_SKIP_ENV_FILE = '1'
$env:DJANGO_DATABASE_ENGINE = 'sqlite'
$env:SQLITE_DB_PATH = ':memory:'
$env:DJANGO_SECRET_KEY = 'synthetic-tests-only-voice-gateway-key'
$env:DJANGO_DEBUG = 'False'
$env:DJANGO_ALLOWED_HOSTS = 'testserver,localhost,127.0.0.1'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
# Proposed gateway unit tests must inject a fake service client and fake store.
$env:VOICE_GATEWAY_TEST_MODE = '1'
& $voiceGatewayTestPython -B manage.py test apps.authentication apps.agentic_reports.test_assessment_sync apps.voice_gateway.test_voice_gateway --noinput
& $voiceGatewayTestPython -B -m pytest agent_engine/tests/test_assessment_adapter.py -q -p no:cacheprovider
```

`VOICE_GATEWAY_TEST_MODE` is a proposed guard, not an existing setting. Integration tests use a dedicated ephemeral store/private service and disposable PostgreSQL database, never development/live patient stores. SQLite cannot prove PostgreSQL row-lock concurrency: separately test simultaneous identical final submissions yield one row and changed content conflicts. Route any generated media/reports to temporary test directories; mock the main agentic pipeline in gateway/API tests.

From `D:\vedamrit-voice-assistant`, using a separately qualified service interpreter:

```powershell
$voiceServiceTestPython = 'C:\path\to\qualified-voice-service-env\Scripts\python.exe'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:VOICE_SERVICE_TEST_MODE = '1'

# T-VOICE-PURE / T-CONTRACT: proposed suite, no model/network/hardware access
& $voiceServiceTestPython -B -m pytest tests/service/unit tests/service/contract tests/service/security -q -p no:cacheprovider

# T-MODEL: proposed opt-in flag; approved cached artifacts and local Ollama only
& $voiceServiceTestPython -B -m pytest tests/service/model --run-model-tests -q -p no:cacheprovider
```

Model tests must refuse to run if required cache/profile digests are missing, not download them. Use synthetic/consented fixture audio, not the personal existing microphone WAV by default. Timing must include consuming faster-whisper's returned segment generator, not just its construction. Separate tests for a missing model/service verify honest unavailable/readiness errors without trying the internet.

T-SERVICE-START, future **loopback development** example only, after service package/configuration exists and test mode is removed in the chosen terminal:

```powershell
& $voiceServiceTestPython -B -m uvicorn voice_service.app:app --host 127.0.0.1 --port 9100 --workers 1
```

Run the proposed `python -B -m voice_service.worker` in another prepared terminal/supervised process with dedicated test queue/model config. Production uses a qualified supervisor/private mTLS edge; do not expose loopback-development HTTP or Ollama port11434 publicly. Do not leave permissive test-mode auth/store settings in a deployed service. Pin startup/model digests and verify readiness before gateway enablement.

T-DEVICE is the section 12.1 physical protocol, not a single command or a historical care/booking phone report. Record actual OnePlus model, OS/API/OxygenOS, build, network, recorder format, server profiles/model digests, TTS voice, inference/gateway versions and all observed limits. A successful emulator/fake test does not constitute this evidence.

## 13. Risk mitigation, rollout, rollback and unresolved decisions

| Priority / risk | Evidence or cause | Mitigation and release gate |
|---|---|---|
| Critical: replace requested stack unintentionally | Earlier recommendation preferred Android speech | This revision selects separate Python service; provenance/model smoke tests prove retained IndicConformer/Whisper/Ollama/TTS, no native speech substitution |
| Critical: wrong bank/score | Python Vikriti meanings differ, Hindi Q21 invalid; legacy Android scorer exists | Current Kotlin manifest/IDs/engines authoritative; reviewed translations and semantic parity; no service score fields |
| Critical: cross-patient context/audio | phase44 globals/shared SQLite and new async endpoints | No desktop memory in service; gateway owner mapping, private pseudonyms, snapshot/CAS, ticket/receipt binding and leak tests |
| Critical: unconfirmed fabricated choice | Numeric parser accepts negation/incidental counts; model can hallucinate IDs | Adapt grammar, constrained schema/membership validation, explicit candidate confirmation and no-commit corpus |
| High: import/deployment failure | MMS import-time weights; mixed Python/Torch metadata; Windows voice dependency | Import-safe extraction, isolated locked runtime, staged artifacts, headless hi/en smoke tests, readiness gates |
| High: long/duplicate inference | Cold/large models, duplicate upload/dispatch, unbounded queue | Prewarm/model registry, bounded queue/deadline, atomic request/digest dedupe, poll accepted jobs, measured hardware capacity |
| High: false completion/stale result | Late job after question/logout/edit; draft-save gap | Owner/question/revision/operation checks, consumed candidate receipts, save-before-advance, real resume/UI tests |
| High: audio/transcript retention | Upload spooling, debug messages, feedback caches, Redis persistence | Byte/TTL limits, protected temp handler/reaper, no-content logs, no persistent audio store/backups, proxy/crash/expiry audit |
| High: text regression | Shared-state extraction/navigation changes | Baseline text fixtures/screenshots and engine diffs; narrow commit boundary; full text regression |
| Medium: server/API/manifest release skew | Separate repositories/environments | Explicit compatible schema/manifest profiles, deploy server/gateway before feature gate, reject mismatch safely |
| Medium: offline expectations | Models hosted remotely for Android | Honest unavailable state, Type Instead/local scoring; no raw offline audio queue or silent Android ASR switch |
| Medium: model usage terms | MMS publisher labels CC-BY-NC 4.0; access/model packaging assumptions | Verify intended release use and artifact access before deployment; issue remains a release gate, no legal/compliance claim |

Idempotency details: authorize ownership first, then check existing request-key/digest before applying revision preconditions, so a successful retry can recover its prior result/receipt after revision advancement. Keep bounded no-content dedupe tombstones for at least the maximum 2-hour session lifetime; expired result/audio under the same key returns expiry, not a new inference. Do not retain raw transcript/audio just to extend idempotency. Session-store loss safely forces remote session recreation from confirmed local progress, not guessed prior acceptance. An interrupted local commit can require explicit re-answer if its transient receipt expired; this is preferable to silently inventing a choice.

Rollout: use small reviewable commits in each repo, preserve pre-existing local changes, gate voice off by default. Deploy private service with qualified profiles, then compatible Django gateway/manifest, then Android UI. Gradually enable test/staging users and monitor sanitized queue/timing/error metrics. No production release is performed by this task.

Rollback: gate voice off and retain Text Based Assessment; disable gateway voice routing, cancel/drain private workers and expire transient audio/context. Keep existing native confirmed maps, complete canonical outbox, submission IDs, assessment records and exact planner references. Revert only bounded feature hunks/compatible releases, not the dirty working tree or patient database. No destructive migration, preference wipe, unowned JSON import, whole-project copy or protected backup access.

Unresolved until implementation evidence:

- Exact compatible service Python/package/model revisions and available approved caches; no claim that `V/models` contains deployed weights.
- Actual Ollama installed model/digest and structured-output behavior for the chosen profile; active source and Modelfile differ.
- Headless Windows System.Speech installed English voice/service-account readiness; Linux deployment requires an explicit compatible decision.
- Reviewed Hindi translations and English conversation adaptation; Hinglish/noise/speaker cohort and acceptance thresholds.
- CPU/GPU/RAM/storage capacity and warm/cold/concurrency latency. Size cache from actual artifact sum plus update headroom and bounded temp/queue allocation; resident memory must include all concurrent loaded profiles and activations, not parameter count alone.
- Production certificate/signing-key lifecycle, dedicated ephemeral store configuration, upload-handler temp policy and cleanup observability.
- Narrow shared-session extraction/retake policy for dependent results, explicit cursor/bank-version handling and downgrade compatibility.
- Exact supplied UI reference and OnePlus model/OS. These remain TBD rather than assumed fulfilled.
- Whether later streamed capture is justified by measurements; ASGI gateway and true incremental decoding are not current features.

## 14. Final integration acceptance checklist

All items remain unchecked because this is planning only.

- [ ] Implement only after approval, preserving both repositories and the untouched backup.
- [ ] Main project remains `D:\VedAmrit`; voice service remains in `D:\vedamrit-voice-assistant`.
- [ ] Source-to-adapter reuse reviewed; no unsafe desktop module import in Django/service handlers.
- [ ] Hindi IndicConformer, English Whisper, qualified Hindi Whisper fallback, Ollama and both TTS paths proven in service environment.
- [ ] Separate private inference API, model workers, lifecycle, queue/deadlines and readiness qualified.
- [ ] Django owns all public auth/session/records; no patient JWT or DB credentials forwarded to inference/Ollama.
- [ ] mTLS/scoped grants/digest binding/replay/key-rotation tests pass.
- [ ] Canonical manifest matches existing 21/21/11 Kotlin questions/options and reviewed translations.
- [ ] No alternate Python questionnaire, extra Hindi choices/diet duration or legacy scorer enters voice results.
- [ ] Home selection, unchanged text route and voice UI/back/auth flows pass regression.
- [ ] Phone recording has correct bounded PCM/WAV format and explicit permission/lifecycle behavior.
- [ ] Multipart upload, async poll/cancel/playback, repeatable-body JWT refresh and lost-ack retry pass.
- [ ] Returned server TTS audio plays on phone; no PC playback, overlapping mic/player or native speech replacement.
- [ ] Hindi/English routing and locale-change revision guards proven; limitations/availability shown honestly.
- [ ] Ollama output constrained/validated; context isolated; Help cannot confirm or score an answer.
- [ ] Every speech answer receives explicit candidate-specific confirmation before native commit.
- [ ] Stale/unconfirmed/ambiguous/no-speech results never mutate answer maps.
- [ ] Type Instead/mode switch/process death retain confirmed progress; active text draft-save gap corrected with evidence.
- [ ] Existing scoring engines unchanged and semantic score parity proven.
- [ ] Existing results UI, patient storage, outbox and backend assessment contract preserved.
- [ ] Existing final submission/restore/idempotency/conflict behavior and exact agentic reference verified.
- [ ] No cross-patient audio/context/candidate/result leakage during logout/switch/concurrency.
- [ ] Raw audio/transcript/temp/log/cache/backup retention matches declared boundaries, including failures and restarts.
- [ ] Real model, isolated API/PostgreSQL, deterministic Android and physical OnePlus language/noise/network tests recorded.
- [ ] Warm/cold latency/resource/quality reports support chosen deployment; unresolved failures block release.
- [ ] Optional streaming remains disabled unless its additional gateway/protocol tests qualify it.
- [ ] Feature-disable/drain/rollback preserves text, patient records and pending canonical sync.
- [ ] Final reviewable diffs/contracts/runbooks and go/no-go evidence completed before a separately authorized release.

## 15. Planning revision verification

The inspected `V/models`, `V/knowledge_base`, `V/frontend` and `V/tests` directories currently contain no files, including a recursive file inventory. Model references reside in backend loaders; actual pretrained weights may be in external library caches/Ollama storage, whose inventory and functioning were not inferred from empty project directories. `V/books` and `V/storage` contain book/RAG/memory artifacts; their existence does not establish patient ownership or deployment qualification. Stored answer JSON and audio were not read as patient fixtures.

This document replaces the prior Android-inference recommendation throughout the selected architecture, twelve phases, contracts, dependencies, deployment and test strategy. Old Android voice helpers are described only as existing context, not recommended replacement technologies. Every phase has all 17 requested planning fields. New code paths/routes/tests/dependencies are explicitly proposed, not represented as implemented.

Only `M/docs/VEDAMRIT_VOICE_INTEGRATION_PLAN.md` is updated by this task. No application source, model, environment or database changes; no dependency installation/download; no server/model/hardware execution. Before/after aggregate SHA-256 snapshots matched across 398 main-project and 48 voice-project audited source/configuration files, excluding environments, caches/builds and databases. All 12 phases contain all 17 fields; 56 existing source file references resolve; five JSON examples parse; fenced blocks are balanced and two Mermaid diagrams are included. These document/static checks are not runtime acceptance tests. Stop after updating/reporting this plan; implementation remains unstarted.
