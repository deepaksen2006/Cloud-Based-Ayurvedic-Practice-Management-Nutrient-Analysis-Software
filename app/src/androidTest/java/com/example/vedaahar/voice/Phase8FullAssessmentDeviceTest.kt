package com.example.vedaahar.voice

import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.MainActivity
import com.example.vedaahar.assessment.AssessmentSyncStore
import com.example.vedaahar.network.PatientSession
import com.example.vedaahar.prakriti.*
import com.example.vedaahar.vikriti.*
import com.example.vedaahar.agni.*
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.json.JSONObject
import java.io.File

/** Explicit opt-in against a NEW synthetic account. No tokens/preferences are injected. */
@RunWith(AndroidJUnit4::class)
class Phase8FullAssessmentDeviceTest {
    @get:Rule val rule = createAndroidComposeRule<MainActivity>()

    @Test fun completeDedicatedSyntheticAssessmentThroughVisibleConfirmControls() {
        val context = rule.activity.applicationContext
        val expectedOwner = InstrumentationRegistry.getArguments().getString("phase8Owner")
        require(expectedOwner?.matches(Regex("http://127\\.0\\.0\\.1:8000\\|[1-9][0-9]*")) == true)
        require(rule.activity.packageName == "com.vedamrit")
        require(PatientSession.currentKey(context) == expectedOwner) { "Not the authorized synthetic account" }
        val owner = expectedOwner!!
        val store = AndroidVoiceProgress(context, owner)
        // This test may resume an interrupted partial fixture, never retake/overwrite a result.
        require(store.read().completed.isEmpty() && store.read().answered < 21)
        val doshaCard = hasText("Dosha Test") or hasText("Dosha\nTest")
        rule.waitUntil(20000) { rule.onAllNodes(doshaCard).fetchSemanticsNodes().isNotEmpty() }
        rule.onNode(doshaCard).performScrollTo().performClick()
        rule.onNodeWithText("Voice Based Assessment").performScrollTo().performClick()
        val initial = store.read().answered
        val answers = NativeVoiceQuestions.all.associate { q -> q.key to when (q.component) {
            "prakriti" -> q.options[1].id
            "vikriti" -> q.options.first().id
            else -> q.options.single { it.id == "samagni" }.id
        } }
        NativeVoiceQuestions.all.drop(initial).forEachIndexed { offset, q ->
            val before = initial + offset
            rule.onNodeWithTag("voice-progress").assertTextEquals("$before of 53 answers confirmed")
            rule.onNodeWithText("Type Instead").performScrollTo().performClick()
            rule.onNodeWithTag("voice-option-${answers.getValue(q.key)}").performScrollTo().performClick()
            assertEquals(before, store.read().answered)
            rule.onNodeWithTag("voice-confirm").performScrollTo().performClick()
            rule.waitUntil(5000) { store.read().answered == before + 1 }
        }
        rule.onNodeWithText("Assessment complete").assertExists()
        val textPrakriti = generatePrakritiResult(prakritiQuestions.associate { it.id to "B" })
        val textVikriti = generateVikritiResult(vikritiQuestions.associate { it.id to vikritiAnswerOptions.first().id }, textPrakriti.prakritiType)
        val textAgni = generateAgniResult(agniQuestions.associate { it.id to "samagni" })
        val p = requireNotNull(PrakritiResultStore.current(context, owner))
        val v = requireNotNull(VikritiResultStore.current(context, owner))
        val a = requireNotNull(AgniResultStore.current(context, owner))
        assertEquals(textPrakriti, p)
        assertEquals(textVikriti.copy(completedAtMillis = v.completedAtMillis), v)
        assertEquals(textAgni.copy(completedAtMillis = a.completedAtMillis), a)
        val sync = requireNotNull(AssessmentSyncStore(context, owner).read())
        assertTrue(sync.ready)
        val evidence = JSONObject().put("questions", 53).put("initial_confirmed", initial)
            .put("typed_fallback_confirmations_in_this_test", 53 - initial)
            .put("recognition_for_remaining_questions", "not exercised: Type Instead")
            .put("native_scoring_parity", true).put("canonical", JSONObject(sync.raw!!))
            .put("submission_id", sync.submissionId)
        File(context.filesDir, "phase8-evidence").apply { mkdirs() }.resolve("assessment.json").writeText(evidence.toString(2))
    }
}
