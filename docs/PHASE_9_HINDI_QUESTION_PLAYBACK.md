# Phase 9: Hindi question and options playback

31 October 2026 (Asia/Calcutta). **The user reviewed all 53 questions/169 options and approved the exact catalog version below.** The Hindi implementation/approval hand-off preserved 1/53 confirmed answers; subsequent spoken-run progress is tracked in [the Phase 9 validation report](PHASE_9_VOICE_ONLY_VALIDATION.md). Translation approval itself does not confirm any answer or approve an assessment/report. Phase 9 remains incomplete.

## Root cause

This was the previously intentional translation gate, not a broken MMS engine:

- `VoiceAssessmentContent` always rendered the native English prompt/options and labelled playback English. Hindi playback was disabled.
- `VoiceAssessmentViewModel.playQuestion()` and `VoiceGatewayRepository.questionAudio()` accepted English only.
- Django `SynthesizeView` returned `422 translation_unavailable` for Hindi clinical questions/options. Hindi ASR and non-clinical Hindi instruction TTS were already supported.
- There was no complete, version-bound Hindi presentation catalog with a review state. Treating an input-language chip as approval to invent clinical translations would have bypassed that gate.

## Translation mapping and review

Single presentation source: `backend/apps/voice_gateway/data/hi.json`. It contains **53 Hindi prompts and 169 Hindi option labels**, keyed by the existing component/question/option IDs. It contains no scores, weights, patient records, inferred diagnoses or alternative questionnaire. Android fetches this same catalog through authenticated Django, rather than maintaining another Hindi copy.

| Component | Canonical questions | Options and order |
| --- | --- | --- |
| Prakriti | `1`–`21` | `A`, `B`, `C`, unchanged |
| Vikriti | `V1`–`V7`, `P1`–`P7`, `K1`–`K7` | `not_at_all`, `somewhat`, `very_often`, unchanged |
| Agni | `1`–`11` | Existing native order; question 8 has only `mandagni`, `vishamagni`, `samagni` |

Canonical English bank remains:

```text
9585f34d5dd8313123e203a19d1e6d8215f8b31e8f0f2a3fd6b7af669909124b
```

User-approved Hindi version (SHA-256 of exact UTF-8 `hi.json` bytes, unchanged from the reviewed draft):

```text
6d802888bc579650aafef5b2088c898b0012157fde76e149be9506e167076bc1
```

These translations were AI-prepared, then explicitly reviewed and approved by the user. The approval was **“I reviewed every item and approve this exact version”**, in response to the full 53-question/169-option meaning, terminology and mapping review. Receipt recorded **31 October 2026, 10:29:43 IST**. The reviewer is identified as the user via that explicit chat confirmation; no clinician identity or qualifications are claimed. Structural tests themselves verify only coverage, IDs, order, Devanagari and limits, not linguistic/clinical correctness.

Read [the complete bilingual review sheet](PHASE_9_HINDI_TRANSLATION_REVIEW.md): every English/Hindi question and option is shown beside its canonical ID. Review meaning, severity/frequency, negation, time ranges, option order and terminology. Particular source ambiguities needing care are Prakriti 5, 20 and 21; Vikriti P7 and K7; and Agni 9. Their English wording was preserved, not silently corrected to another assessment's wording.

`hi.review.json` now has **`status=human_reviewed`**, the exact catalog/bank hashes, reviewer description, approval-record timestamp, the user's actual approval statement and its scope. `hi.json` was not edited during approval. Any wording or byte change changes the hash and invalidates this receipt; a new review must apply to the changed version. This receipt records the explicit all-items review, separately from the earlier single audio sample. Doctor/report approval rules are unchanged.

## Safe activation and API contracts

Unreviewed draft preview is **off by default**. Django permits it only when **both** local `DEBUG=True` and process environment `VOICE_HINDI_TRANSLATION_PREVIEW=true`. `DEBUG=False` refuses unreviewed drafts even if the flag is true. Android also refuses drafts in release builds. The now-reviewed exact catalog passes the existing reviewed gate without the draft flag. No production deployment, authentication, HTTPS, doctor approval or release setting was changed.

Before approval, the local preview displayed the red banner **“हिन्दी अनुवाद का परीक्षण — मानव समीक्षा बाकी है। Hindi translation preview — not human-reviewed.”** The reviewed catalog has `approved=true`, `preview=false`, so reloading it removes that draft banner. Hindi input shows the catalog's Hindi prompt/options and **“हिन्दी प्रश्न सुनें · Play Hindi question”**. English input restores the exact native English text/playback. On catalog failure, English reference text is labelled as such, Hindi playback is disabled and Hindi input/manual fallback remain available. English audio is never substituted behind a Hindi playback label.

All endpoints retain patient JWT authentication, ownership checks, bounded requests, no-store headers and private internal credentials:

- **GET `/api/voice/translations/hi/`** returns `schema_version`, `locale`, `canonical_bank_version`, `translation_version`, `review_status`, `approved`, `preview`, `enabled`, and ordered `components/questions/options`. Returns 422 if no approved catalog or explicitly enabled local draft preview exists; unauthenticated access returns 401.
- **GET `/api/voice/capabilities/`** adds `translations.hi` metadata. `question_locales` includes `hi` only when this presentation is enabled. Existing input locales remain English/Hindi.
- **POST `/api/voice/contexts/`** accepts optional `question_locale` (default `en`) and `translation_version` (required for Hindi presentation). Example additional fields: `"locale":"hi", "question_locale":"hi", "translation_version":"6d802888bc579650aafef5b2088c898b0012157fde76e149be9506e167076bc1"`. Existing assessment UUID, canonical bank/component/question IDs and ownership contracts are unchanged. The response's `question` remains the canonical English object for identity validation; `question_locale`, `translation_version` and `translation_preview` describe presentation. The signed context binds that version and is revalidated after inference I/O.
- **POST `/api/voice/synthesize/`** retains `{"context":"<signed context>","purpose":"question"}`. Django constructs Hindi prompt plus ordered **विकल्प एक/दो/तीन/चार** and all labels; arbitrary client speech text is still rejected. Option confirmation synthesis validates the same canonical option ID and uses Hindi wording. Response remains bounded mono PCM WAV with existing hash/rate/bank/context headers, plus `X-Voice-Question-Locale` and, for Hindi, `X-Voice-Translation-Version`.
- **POST `/api/voice/interpret-answer/`** retains its existing contract. A Hindi-presentation context supplies the exact localized labels with canonical IDs to the existing deterministic Python interpreter, retaining canonical English labels as aliases. Numbers resolve against current option order. No Ollama answer selection or scoring was added. Legacy Hindi input with English presentation still works.

Unavailable/disabled translations return `translation_unavailable`; mismatched versions return `translation_mismatch`. Cross-patient contexts remain 404. Hindi TTS errors keep Hindi options visible and offer retry; the gateway never retries synthesis in English. Android verifies audio hash/rate/context/bank/translation version before playback. Language changes cancel current audio/requests, clear only unconfirmed candidates, and preserve confirmed native assessment progress.

## Files changed

Application/backend:

```text
app/src/main/java/com/example/vedaahar/network/VoiceGatewayApi.kt
app/src/main/java/com/example/vedaahar/voice/VoiceAssessmentModels.kt
app/src/main/java/com/example/vedaahar/voice/VoiceAssessmentViewModel.kt
app/src/main/java/com/example/vedaahar/voice/VoiceAssessmentScreen.kt
app/src/main/java/com/example/vedaahar/voice/VoiceGatewayRepository.kt
backend/vedaahar_backend/settings.py
backend/apps/voice_gateway/serializers.py
backend/apps/voice_gateway/contexts.py
backend/apps/voice_gateway/views.py
backend/apps/voice_gateway/urls.py
backend/apps/voice_gateway/translations.py (new)
backend/apps/voice_gateway/data/hi.json (new)
backend/apps/voice_gateway/data/hi.review.json (new)
```

Tests, validation and documentation:

```text
app/src/test/java/com/example/vedaahar/voice/VoiceGatewayHttpTest.kt
app/src/test/java/com/example/vedaahar/voice/VoiceAssessmentTest.kt
app/src/androidTest/java/com/example/vedaahar/voice/VoiceAssessmentDeviceTest.kt
backend/apps/voice_gateway/test_hindi_translations.py (new)
backend/apps/voice_gateway/tests.py
scripts/validate_hindi_voice_preview.py (new)
docs/PHASE_9_HINDI_TRANSLATION_REVIEW.md (new)
docs/PHASE_9_HINDI_QUESTION_PLAYBACK.md (this file)
docs/PHASE_9_VOICE_ONLY_VALIDATION.md (status link)
```

Preserved unrelated working-tree changes. No canonical engine/question/scoring file, Python voice-service source, patient assessment record, diet-generation/report rule or protected backup was modified. No dependencies or weights were installed/downloaded. No app data or database was reset.

## Validation and current stop point

Evidence is under `output/voice-only-phase9/`, with restricted local login/startup artifacts under the current fixture directory. Automated tests use synthetic fixtures and mocked inference unless explicitly stated otherwise. Live synthesis returns audio in memory and saves only numeric/status metadata, not raw recordings/transcripts.

- Django gateway/contract/translation suite: **50 passed**. Includes production/draft gates, full 53-question ordered synthesis payloads with mocked MMS responses, bad mappings/receipts, JWT/isolation and unavailable-TTS behaviour.
- Existing actual Python deterministic interpreter: **497 model-free assertions** within one of those tests (169 exact Hindi labels, 169 numbered mappings and 159 ambiguity/negation/incidental-number checks). These are not 497 physical speech tests or extra Django test cases.
- Python voice-service regressions: **79 passed**, unchanged implementation, model-free/mocked tests.
- Canonical Kotlin bank exporter `--check`: passed, original digest and 21/21/11 counts unchanged.
- Android debug APK: **build succeeded**; final JVM run **286 passed, 0 failed/errors/skipped**, including unchanged native scoring regressions. New tests cover catalog mapping/release rejection, context/audio version mismatches, display/playback locale, late language loading, progress preservation and Hindi audio retry without English fallback. Two early mock-fixture failures were corrected (the mock consumed a request body that a test later needed, and a request queue was drained twice); the final suite passed.
- OnePlus instrumentation: **6 passed, 40.175 s**, in separate `com.vedamrit.voicetest` UID. The new Compose test rendered **all 53 actual draft Hindi prompts and all 169 options**, checked native IDs/order, switched each back to its English reference and retained progress. Other tests checked review/Retry, Type Instead, invalid candidates/disabled unavailable playback, small viewport/large font and existing native draft/scoring stores. Recognition/playback callbacks in these rendering tests were mocked; they are not physical microphone/audio-listening tests. Screenshot `hindi-compose-question-2.png` was visually inspected: Devanagari glyphs, wrapping, the warning and all three hair options are legible.
- Real MMS synthesis through authenticated Django/private service: **53/53 Hindi question-with-options WAVs passed**, mono 16 kHz/16-bit, verified audio hash and translation version. Sequential request times **1.8531–13.9323 s**, median **3.6097 s**; audio lengths **9.520–27.264 s**. These warm local observations are not load/accuracy benchmarks. Existing English System.Speech question synthesis also returned a valid **22,050 Hz**, **17.918 s** WAV. No audio was saved; `hindi-real-synthesis.json` contains metadata only. A valid WAV does not prove pronunciation or clinical meaning.
- Real gateway → private deterministic HTTP interpretation: supplied **three synthetic exact Hindi label strings**, one per component, resolving to canonical `B`, `not_at_all` and `samagni` with confirmation required. No ASR, microphone or automatic answer saving was involved. Evidence: `hindi-live-interpretation.json`.
- Updated the installed main debug APK using the existing update authorization, same verified signing identity, `adb install -r`, no data clear. Kept canonical API origin/patient partitions and USB reverse to normal Django. Real main-app Hindi prompt/options and play label matched the catalog; warning was visible; English switching restored the exact native hair prompt. **1/53 persisted through switching and force-stop/reopen**; **all 15 existing clinical-file hashes were unchanged**. An initial verification assertion used a Hindi literal damaged by PowerShell-to-Python stdin encoding; checking UTF-8 catalog wording and the English control suffix corrected the diagnostic, without an application fix. Evidence: `hindi-main-device.json`.

**Actual OnePlus Hindi question playback passed for the hair-question sample.** The user explicitly reported “Complete Hindi question and all three options heard.” The normal Django log recorded a subsequent successful `/api/voice/synthesize/` response at **31 October 10:21:44**, HTTP **200**, **812,588 WAV bytes**. Device inspection confirmed the same dedicated test account, **1/53** still displayed, and native draft exactly `prakriti:1=A`; question 2 remains unanswered. All **15** clinical-file hashes still match the pre-update baseline. No audio or transcript was exported. Evidence: `hindi-oneplus-audio-reviewed.json`.

This confirms one real phone playback/listening sample, not a pronunciation review of every word. At this stage full-catalog human approval was still pending; it was subsequently provided explicitly and recorded above.

**Fresh physical Hindi ASR regression passed on the new presentation.** The user recorded “विकल्प दो” on the actual OnePlus microphone, then left the result unconfirmed. Inspection verified a nine-character Devanagari transcript matching the requested phrase after punctuation/case normalization, canonical candidate **B** for `prakriti:2`, the matching draft Hindi label, and an enabled Confirm button. The gateway logged real transcription and interpretation responses **200 / 200 at 10:24:54**. No error was visible. This used the existing Hindi speech path, not generated microphone audio or a model substitution.

Native storage remained exactly **`prakriti:1=A`**, **1/53 confirmed**; question 2 was left **unconfirmed**. All **15** clinical-file hashes were unchanged. No raw audio/transcript was exported. Evidence: `hindi-oneplus-asr-reviewed.json`. This is one successful physical Hindi sample, not a 53-question recognition-accuracy claim. Nothing was added to the voice-only confirmed-answer count. After approval, a normal phone refresh clears the old unconfirmed B proposal and reloads reviewed metadata; it does not save B.

### Approval-path validation

Added explicit reviewed-catalog regressions while keeping unreviewed/draft tests on temporary synthetic pending receipts, independent of the real approval. **53 Django tests passed**, including reviewed activation/synthesis with `DEBUG=False` and preview flag false, and rejection after catalog bytes change. **287 Android JVM tests passed**, including acceptance of a reviewed catalog with draft preview disallowed. Existing 79 Python service and six OnePlus instrumentation results above are prior executions of unchanged code; they were not rerun solely for the receipt update.

Live authenticated catalog/capabilities now return **approved=true, preview=false, human_reviewed**; unauthenticated catalog access stays **401**. A newly issued reviewed Hindi context reports `translation_preview=false` and synthesized the same hair question through existing MMS with **HTTP 200**, valid **16 kHz WAV**, **25.056 s** audio, request **4.4529 s**. Services were reused, no APK reinstall or new model download. Evidence: `hindi-user-approval.json`, `hindi-approved-runtime.json`, `hindi-approved-django-tests.txt`, `hindi-approved-android-tests.txt`, `hindi-approved-jvm-summary.json`.

The actual OnePlus was then normally force-stopped/reopened to reload cached review metadata. It loaded the same Hindi hair prompt **without the draft banner**, retained **1/53**, and kept native storage exactly `prakriti:1=A`. All **15** clinical-file hashes were unchanged. The prior unconfirmed B proposal cleared on restart and was **not saved**. Evidence: `hindi-approved-device.json`. Requested a fresh physical question 2 proposal for the original voice-only run, with distinct explicit answer confirmation still required. Approval of translations was not interpreted as confirmation of B.

Only the normal Django development process was restarted to load the implementation and process-only preview flag; its database/JWT configuration was retained. The existing private inference process/workers were reused. Local startup for review:

```powershell
# Existing local-only DEBUG configuration and private credentials are required.
# Do not launch a duplicate healthy service/server.
& .\backend\.venv\Scripts\python.exe -B scripts/run_local_voice_service.py
Set-Location D:\VedAmrit\backend
$env:VOICE_HINDI_TRANSLATION_PREVIEW='true'
& .\.venv\Scripts\python.exe -B manage.py runserver --noreload 0.0.0.0:8000
```

To disable draft preview, remove that process override and restart only the normal development Django process. An exact reviewed catalog does not need the override; unreviewed drafts remain blocked outside explicitly enabled local preview. No preview flag was written to the committed environment example or release configuration.

For resuming the original assessment: use the same fresh synthetic account with **one** confirmed English answer; do not create/reset another assessment. Reload voice assessment to obtain reviewed metadata. Question 2 remains unanswered; record/review a fresh spoken proposal and require separate explicit answer confirmation. The translation approval is not answer confirmation. Phase 9 must remain incomplete until its original 53-question voice-only, scoring, sync, plan and PDF requirements are actually verified.
