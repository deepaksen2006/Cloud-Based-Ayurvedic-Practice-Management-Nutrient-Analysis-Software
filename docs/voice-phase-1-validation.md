# Voice integration — Phase 1 UI validation

Implemented 29 October 2026, Asia/Calcutta. This is the user's **Phase 1 UI-only scope**, regardless of the later phase numbering in the architecture roadmap. No inference/service work was started.

## Result

The supplied selection-screen image was accessible and used as the visual reference. The new scrollable Compose screen includes the requested heading/subtitle, botanical meditation artwork, Vata/Pitta/Kapha indicators, blue text card and green voice card. It follows the existing theme typography and green palette, adding local blue/orange accents to match the reference without changing global theme aliases or dashboard styling. The generated illustration and responsive font/layout adjustments mean this is not a pixel-identical reproduction.

Navigation:

- Home's existing Dosha Test callback now opens `dosha_test_selection`. The same dashboard callback also serves its profile Dosha action.
- Text Based Assessment opens the existing `dosha_assessment` destination, which still hosts `SequentialDoshaTestScreen` unchanged.
- Voice Based Assessment opens `voice_assessment_placeholder`, clearly marked Coming soon. Both its back icon and back button return to selection.
- The placeholder also offers the existing text assessment. This removes the placeholder from that path, so back from text returns directly to selection.
- The new destinations use the existing authenticated-route guard and local-back/chrome rules. Existing diet edit/test entry callbacks and the legacy retake destination retain their existing targets.

## Task-specific files

| File | Change |
|---|---|
| [AppNavigation.kt](../app/src/main/java/com/example/vedaahar/AppNavigation.kt) | Imports/registers method destinations, route guard/chrome entries, Home Dosha callback target. Pre-existing care/auth navigation edits were preserved |
| [AssessmentMethodNavigation.kt](../app/src/main/java/com/example/vedaahar/assessment/AssessmentMethodNavigation.kt) | New shared selection/placeholder route wiring; delegates text to the app's original destination |
| [AssessmentMethodSelectionScreen.kt](../app/src/main/java/com/example/vedaahar/assessment/AssessmentMethodSelectionScreen.kt) | New responsive, scrolling selection UI; stateless callbacks, no patient storage/network operations |
| [AssessmentMethodIllustrations.kt](../app/src/main/java/com/example/vedaahar/assessment/AssessmentMethodIllustrations.kt) | New Compose Canvas dosha symbols, method glyphs and chevrons |
| [VoiceAssessmentPlaceholderScreen.kt](../app/src/main/java/com/example/vedaahar/voice/VoiceAssessmentPlaceholderScreen.kt) | New back-enabled, readable Coming soon placeholder with text fallback |
| [dosha_selection_meditation.png](../app/src/main/res/drawable-nodpi/dosha_selection_meditation.png) | New transparent botanical meditation hero asset |
| [AssessmentMethodSelectionTest.kt](../app/src/androidTest/java/com/example/vedaahar/assessment/AssessmentMethodSelectionTest.kt) | Four isolated device UI/navigation/accessibility-layout tests and screenshot capture |
| This document | Actual validation record and asset provenance |

No changes to the assessment questions, validators, scorers, result flow/stores, active text screen, dashboard source, manifest, build dependencies, Django or Python Voice Assistant. A before/after aggregate SHA-256 snapshot matched for 230 existing protected assessment/backend/configuration files, including the active text screen, dashboard, manifest and app Gradle file. Existing repository changes outside this task were not reverted. The protected backup directory was not accessed.

## Actual checks

| Check | Result |
|---|---|
| Baseline `:app:assembleDebug --offline` before UI edits | Passed |
| Final `:app:assembleDebug :app:assembleDebugAndroidTest --offline` | Passed; final combined build completed in 40 seconds |
| Existing Prakriti engine unit tests | 14 passed, 0 failures/errors |
| Existing Vikriti engine unit tests | 5 passed, 0 failures/errors |
| Existing Agni engine unit tests | 5 passed, 0 failures/errors |
| Device UI tests | 4 passed, 0 failures, 10.648 seconds; AndroidJUnitRunner reported `OK (4 tests)` |
| Install/run | Updated debug APK installed successfully; `MainActivity` cold launch returned `Status: ok`, 1.126-second activity launch on the final run |
| Physical device | OnePlus CPH2619, Android 15/API 35, physical size 1080×2400, density 480 dpi |
| Source preservation | Protected-file digest matched; no new microphone permission or dependency |
| Visual QA | Reviewed selection, placeholder, existing first-question entry and enlarged-text screenshots from the physical device; tightened card sizing to keep normal-size titles on one line |

UI coverage:

1. Both method cards and selection back action dispatch distinct callbacks.
2. Placeholder displays Coming soon and both back controls/text fallback work.
3. Production method route builder opens the **actual existing sequential questionnaire**, verifies its first Prakriti question, and returns by Android back. Placeholder → text → back correctly skips the placeholder. This test uses an isolated navigation harness and uniquely prefixed empty preferences, never the patient's real tokens/preferences; it selects no clinical answers and makes no backend calls.
4. Both methods remain reachable and clickable in a 320×480 dp viewport at 160% text scaling.

Normal `MainActivity` was launched successfully and displayed the existing signed-out welcome flow. A real authenticated patient dashboard/login/backend round trip was **not** performed. The Home callback's target is wired in the app graph; subsequent method/text/back routing was exercised with the shared production route builder in the isolated device test. A full 53-question clinical submission/synchronization was not needed or claimed for this UI-only phase.

Commands used from `D:\VedAmrit`:

```powershell
.\gradlew.bat --offline :app:assembleDebug
.\gradlew.bat --offline :app:assembleDebug :app:testDebugUnitTest --tests "com.example.vedaahar.PrakritiAssessmentEngineTest" --tests "com.example.vedaahar.VikritiAssessmentEngineTest" --tests "com.example.vedaahar.AgniAssessmentEngineTest"
.\gradlew.bat --offline :app:assembleDebug :app:assembleDebugAndroidTest
# adb below is the installed Android SDK platform-tools executable
adb -s 6dea27cd install -r app/build/outputs/apk/debug/app-debug.apk
adb -s 6dea27cd install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb -s 6dea27cd shell am instrument -w -r -e class com.example.vedaahar.assessment.AssessmentMethodSelectionTest com.vedamrit.test/androidx.test.runner.AndroidJUnitRunner
adb -s 6dea27cd shell am start -W -n com.vedamrit/com.example.vedaahar.MainActivity
```

Device evidence (local generated output, not patient records):

- [Selection screenshot](../output/voice-phase1/dosha-selection.png)
- [Voice placeholder screenshot](../output/voice-phase1/voice-placeholder.png)
- [Existing text entry screenshot](../output/voice-phase1/existing-text-entry.png)
- [Large-text/small-viewport screenshot](../output/voice-phase1/dosha-selection-large-text.png)
- [Instrumentation output](../output/voice-phase1/instrumentation.txt)

## Illustration provenance

Created with the built-in imagegen tool using the imagegen skill. Final project asset: `app/src/main/res/drawable-nodpi/dosha_selection_meditation.png`. The original generated output remains in the tool's generated-image directory; the app consumes the copied project asset. Transparency was preserved; no CLI/API-key workflow or new runtime dependency was used.

Final generation prompt:

> Create one production mobile UI hero illustration asset, not a full screen. Wide landscape composition, approximately 2:1. A centered serene person meditating in lotus posture, simplified elegant deep emerald and teal silhouette with small hair bun, hands resting on knees. Flanked on both sides by graceful Ayurvedic botanical branches and translucent sage, fresh green and yellow-green leaves. Behind the person a soft circular watercolor halo fading mint green at the top into pale warm golden yellow below. Inspired by a clean Ayurvedic wellness mobile app. Soft hand-painted watercolor wash and delicate paper-like pigment, luminous, calm, modern. Figure and leaves occupy the center and lower area, complete silhouette and foliage visible, no cropped body or leaves. Transparent outside the softly fading watercolor halo and botanical scene. No text, no labels, no wind/flame/dosha icons, no borders, no UI cards, no phone, no watermark. This asset will sit above separate Vata/Pitta/Kapha indicators on a very pale ivory screen.

Phase 1 stops here. Microphone permissions, speech recording/inference, Django/Python changes and Phase 2 work remain unstarted.
