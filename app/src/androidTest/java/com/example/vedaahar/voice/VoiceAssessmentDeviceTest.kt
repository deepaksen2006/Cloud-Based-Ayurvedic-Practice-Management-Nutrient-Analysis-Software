package com.example.vedaahar.voice

import android.content.Context
import android.content.ContextWrapper
import android.content.pm.PackageManager
import android.graphics.Bitmap
import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.core.app.ActivityCompat
import android.view.accessibility.AccessibilityNodeInfo
import android.view.WindowManager
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.assessment.*
import com.example.vedaahar.network.*
import com.example.vedaahar.prakriti.*
import com.example.vedaahar.vikriti.*
import com.example.vedaahar.agni.*
import com.example.vedaahar.ui.theme.VedAaharTheme
import kotlinx.coroutines.*
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import java.io.File
import java.util.UUID

/** Only run under -PvoiceUiTest=true: a separate UID from the owner's installed app. */
@RunWith(AndroidJUnit4::class)
class VoiceAssessmentDeviceTest {
    @get:Rule val rule = createAndroidComposeRule<ComponentActivity>()
    @Before fun separateApp() {
        assertTrue(rule.activity.packageName.endsWith(".voicetest"))
        rule.runOnUiThread { rule.activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
    }

    @Test fun transcriptRequiresConfirmAndRetryClearsUnconfirmedChoice() {
        var confirmed = 0
        val q = NativeVoiceQuestions.all.first()
        rule.setContent {
            var state by remember { mutableStateOf(VoiceAssessmentState(stage = VoiceStage.REVIEW, transcript = "option two", candidate = "B", candidateQuestion = q.key)) }
            VedAaharTheme { VoiceAssessmentContent(state, {}, {}, {}, { confirmed++ }, { state = state.copy(stage = VoiceStage.IDLE, transcript = "", candidate = null) }, {}, {}, {}, {}) }
        }
        rule.onNodeWithTag("voice-transcript").performScrollTo().assertTextEquals("option two")
        rule.runOnIdle { assertEquals(0, confirmed) }
        rule.onNodeWithTag("voice-confirm").performScrollTo().assertIsEnabled()
        capture("voice-review")
        rule.onNodeWithText("Retry").performScrollTo().performClick()
        rule.onNodeWithTag("voice-transcript").assertDoesNotExist()
        rule.onNodeWithTag("voice-confirm").assertIsNotEnabled()
        rule.runOnIdle { assertEquals(0, confirmed) }
    }
    @Test fun typeInsteadAllowsCanonicalManualChoiceWithoutMicrophoneOrBackend() {
        var selected: String? = null; var confirmed = 0
        val q = NativeVoiceQuestions.all.first()
        rule.setContent {
            var state by remember { mutableStateOf(VoiceAssessmentState(permissionBlocked = true, message = "Microphone permission is needed.")) }
            VedAaharTheme { VoiceAssessmentContent(state, {}, {}, {}, { confirmed++ }, {},
                { state = state.copy(stage = VoiceStage.TYPING) }, { id -> selected = id; state = state.copy(candidate = id, candidateQuestion = q.key) }, {}, {}) }
        }
        rule.onNodeWithText("Type Instead").performScrollTo().performClick()
        rule.onNodeWithTag("voice-option-B").performScrollTo().performClick()
        rule.onNodeWithTag("voice-confirm").performScrollTo().performClick()
        rule.runOnIdle { assertEquals("B", selected); assertEquals(1, confirmed) }
        capture("voice-typed")
    }
    @Test fun invalidCandidatesAndLoadingCannotBeConfirmedAndHindiPlaybackIsDisabled() {
        val q = NativeVoiceQuestions.all.first()
        rule.setContent { VedAaharTheme {
            VoiceAssessmentContent(VoiceAssessmentState(locale = "hi", stage = VoiceStage.PROCESSING, candidate = "invalid", candidateQuestion = q.key),
                {}, {}, {}, {}, {}, {}, {}, {}, {})
        } }
        rule.onNodeWithText("हिन्दी प्रश्न सुनें · Play Hindi question").performScrollTo().assertIsNotEnabled()
        rule.onNodeWithTag("voice-confirm").performScrollTo().assertIsNotEnabled()
        rule.onNodeWithTag("voice-microphone").assertIsNotEnabled()
        rule.onNodeWithText("Type Instead").assertIsEnabled()
    }
    @Test fun smallViewportLargeFontScrollsAndAgniEightHasOnlyThreeOptions() {
        val previous = NativeVoiceQuestions.all.takeWhile { it.key != "agni:8" }.associate { it.key to it.options.first().id }
        var back = 0; var text = 0
        rule.setContent {
            val density = LocalDensity.current
            CompositionLocalProvider(LocalDensity provides Density(density.density, 1.5f)) {
                VedAaharTheme { Box(Modifier.size(320.dp, 480.dp)) {
                    VoiceAssessmentContent(VoiceAssessmentState(progress = VoiceProgress(previous), stage = VoiceStage.TYPING),
                        { back++ }, { text++ }, {}, {}, {}, {}, {}, {}, {})
                } }
            }
        }
        rule.waitForIdle()
        rule.onNodeWithTag("voice-option-tikshnagni").assertDoesNotExist()
        rule.onNodeWithTag("voice-option-samagni").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("Continue in text assessment").performScrollTo().performClick()
        rule.onNodeWithText("Back to assessment selection").performScrollTo().performClick()
        rule.runOnIdle { assertEquals(1, back); assertEquals(1, text) }
        capture("voice-large-text")
    }
    @Test fun hindiReviewPreviewDisplaysAll53PromptsAnd169OptionsWithoutChangingIds() {
        val encoded = InstrumentationRegistry.getArguments().getString("hindiCatalogGzip")
        Assume.assumeTrue("Pass the existing draft catalog fixture explicitly", !encoded.isNullOrBlank())
        val raw = java.util.zip.GZIPInputStream(android.util.Base64.decode(encoded,android.util.Base64.DEFAULT).inputStream())
            .bufferedReader(Charsets.UTF_8).use { it.readText() }
        val catalog = org.json.JSONObject(raw)
        val translated = mutableMapOf<String,VoiceQuestion>()
        val components = catalog.getJSONArray("components")
        for (i in 0 until components.length()) {
            val c = components.getJSONObject(i); val questions = c.getJSONArray("questions")
            for (j in 0 until questions.length()) {
                val q = questions.getJSONObject(j); val options = q.getJSONArray("options")
                val mapped = (0 until options.length()).map { k -> options.getJSONObject(k).let { VoiceOption(it.getString("id"),it.getString("label")) } }
                val question = VoiceQuestion(c.getString("id"),q.getString("id"),q.getString("prompt"),mapped)
                translated[question.key] = question
            }
        }
        assertEquals(53,translated.size)
        val presentation = VoicePresentation(catalog.getString("canonical_bank_version"),"test-draft",true,translated)
        var state by mutableStateOf(VoiceAssessmentState(locale="hi",hindiPresentation=presentation))
        rule.setContent { VedAaharTheme { VoiceAssessmentContent(state,{}, {}, {}, {}, {}, {}, {}, { state=state.copy(locale=it) }, {}) } }
        NativeVoiceQuestions.all.forEachIndexed { index,native ->
            val previous = NativeVoiceQuestions.all.take(index).associate { it.key to it.options.first().id }
            rule.runOnIdle { state=VoiceAssessmentState(progress=VoiceProgress(previous),locale="hi",hindiPresentation=presentation) }
            val q=translated.getValue(native.key)
            assertEquals(native.options.map { it.id },q.options.map { it.id })
            rule.onNodeWithTag("voice-question").performScrollTo().assertTextEquals(q.prompt)
            rule.onNodeWithTag("voice-translation-preview").performScrollTo().assertIsDisplayed()
            q.options.forEachIndexed { i,o -> rule.onNodeWithText("${i+1}. ${o.label}").performScrollTo().assertIsDisplayed() }
            rule.onNodeWithText("English input").performScrollTo().performClick()
            rule.onNodeWithTag("voice-question").performScrollTo().assertTextEquals(native.prompt)
            rule.runOnIdle { assertEquals(index,state.progress.answered) }
            if (index==1) { rule.runOnIdle { state=state.copy(locale="hi") };capture("hindi-review-question-2") }
        }
    }
    @Test fun nativeDraftBridgeAndAllFiftyThreeResultsUseExistingStoresAndScorers() {
        val opened = mutableSetOf<String>(); val prefix = "phase5_${UUID.randomUUID()}_"
        val context = object : ContextWrapper(rule.activity.applicationContext) {
            override fun getApplicationContext(): Context = this
            override fun getSharedPreferences(name: String, mode: Int): android.content.SharedPreferences {
                val isolated = prefix + name; opened += isolated
                return super.getSharedPreferences(isolated, mode)
            }
        }
        try {
            AuthTokenStore(context).saveTokens("header.eyJ1c2VyX2lkIjo5OTF9.synthetic", "synthetic-refresh")
            val owner = PatientSession.currentKey(context)!!
            AssessmentDraftStore.save(context, "prakriti", mapOf("2" to "B"), owner)
            assertEquals(0, AssessmentDraftStore.firstUnanswered(context, "prakriti", prakritiQuestions.map { it.id.toString() }, owner))
            val store = AndroidVoiceProgress(context, owner)
            assertEquals("B", store.read().answers["prakriti:2"])
            AssessmentDraftStore.clear(context, "prakriti", owner)
            NativeVoiceQuestions.all.forEach { q -> store.accept(q, q.options.first().id) }
            assertEquals(53, store.read().answered); assertEquals(setOf("prakriti", "vikriti", "agni"), store.read().completed)
            assertEquals(generatePrakritiResult(prakritiQuestions.associate { it.id to it.options.first().id }).scores, PrakritiResultStore.current(context, owner)!!.scores)
            assertEquals(generateVikritiResult(vikritiQuestions.associate { it.id to vikritiAnswerOptions.first().id }, "Vata").scores, VikritiResultStore.current(context, owner)!!.scores)
            assertEquals(generateAgniResult(agniQuestions.associate { it.id to it.options.first().id }).scores, AgniResultStore.current(context, owner)!!.scores)
            assertTrue(AssessmentSyncStore(context, owner).read()!!.ready)
            val receiptRaw = PatientSession.preferences(context,"vedaahar_voice_answer_receipts",owner)!!.getString("receipts",null)
            assertNotNull("All 53 canonical choices must survive component draft clearing",receiptRaw)
            val receipts = org.json.JSONObject(receiptRaw!!)
            assertEquals(3,receipts.length())
            val retained = mutableMapOf<String,String>()
            receipts.keys().asSequence().forEach { key ->
                val receipt=receipts.getJSONObject(key);val component=receipt.getString("component");val choices=receipt.getJSONObject("answers")
                choices.keys().asSequence().forEach { id -> assertNull(retained.put("$component:$id",choices.getString(id))) }
            }
            assertEquals(NativeVoiceQuestions.all.associate { it.key to it.options.first().id },retained)
            val beforeRepeat = receiptRaw
            VoiceAnswerReceiptStore.record(context,"prakriti",prakritiQuestions.associate { it.id.toString() to it.options.first().id },owner)
            assertEquals(beforeRepeat,PatientSession.preferences(context,"vedaahar_voice_answer_receipts",owner)!!.getString("receipts",null))
            val otherOwner = owner.substringBeforeLast('|')+"|992"
            assertTrue(runCatching { VoiceAnswerReceiptStore.record(context,"prakriti",prakritiQuestions.associate { it.id.toString() to it.options.first().id },otherOwner) }.isFailure)
            AuthTokenStore(context).clear(); assertEquals(0, store.read().answered)
            assertTrue(runCatching { VoiceAnswerReceiptStore.record(context,"prakriti",prakritiQuestions.associate { it.id.toString() to it.options.first().id },owner) }.isFailure)
        } finally { opened.forEach { rule.activity.getSharedPreferences(it, Context.MODE_PRIVATE).edit().clear().commit() } }
    }
    @Test fun failedReceiptCommitDoesNotAdvanceOrEraseThePartialComponent() {
        val opened=mutableSetOf<String>();val prefix="receipt_failure_${UUID.randomUUID()}_"
        val context=object:ContextWrapper(rule.activity.applicationContext) {
            override fun getApplicationContext():Context=this
            override fun getSharedPreferences(name:String,mode:Int):android.content.SharedPreferences {
                val isolated=prefix+name;opened+=isolated
                val real=super.getSharedPreferences(isolated,mode)
                if (!name.startsWith("vedaahar_voice_answer_receipts")) return real
                return object:android.content.SharedPreferences by real {
                    override fun edit():android.content.SharedPreferences.Editor {
                        val pending=real.edit()
                        return object:android.content.SharedPreferences.Editor by pending {
                            override fun putString(key:String?,value:String?):android.content.SharedPreferences.Editor {
                                pending.putString(key,value);return this
                            }
                            override fun commit():Boolean=false
                        }
                    }
                }
            }
        }
        try {
            AuthTokenStore(context).saveTokens("header.eyJ1c2VyX2lkIjo5OTN9.synthetic","synthetic-refresh")
            val owner=PatientSession.currentKey(context)!!;val store=AndroidVoiceProgress(context,owner)
            val questions=NativeVoiceQuestions.all.filter { it.component=="prakriti" }
            questions.dropLast(1).forEach { store.accept(it,it.options.first().id) }
            assertEquals(20,store.read().answered)
            assertTrue(runCatching { store.accept(questions.last(),questions.last().options.first().id) }.isFailure)
            assertEquals(20,store.read().answered)
            assertEquals(20,AssessmentDraftStore.answers(context,"prakriti",owner).size)
            assertNull(PrakritiResultStore.current(context,owner))
        } finally { opened.forEach { rule.activity.getSharedPreferences(it,Context.MODE_PRIVATE).edit().clear().commit() } }
    }
    @Test fun realMicrophoneProducesMonoSixteenKhzWavAndCancellationReleasesIt() = runBlocking {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        if (ContextCompat.checkSelfPermission(context, android.Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            // OnePlus blocks `adb pm grant`; exercise the normal app permission
            // dialog instead, and only click a dialog naming this isolated app.
            rule.runOnUiThread { ActivityCompat.requestPermissions(rule.activity, arrayOf(android.Manifest.permission.RECORD_AUDIO), 505) }
            val automation = InstrumentationRegistry.getInstrumentation().uiAutomation
            val deadline = System.currentTimeMillis() + 10000
            while (System.currentTimeMillis() < deadline && ContextCompat.checkSelfPermission(context, android.Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                val root = automation.rootInActiveWindow
                if (root != null && root.findAccessibilityNodeInfosByText("VedAmrit Voice Test").isNotEmpty()) {
                    for (pkg in listOf("com.android.permissioncontroller", "com.google.android.permissioncontroller")) {
                        root.findAccessibilityNodeInfosByViewId("$pkg:id/permission_allow_foreground_only_button").firstOrNull()
                            ?.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                    }
                }
                Thread.sleep(100)
            }
        }
        Assume.assumeTrue(ContextCompat.checkSelfPermission(context, android.Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED)
        val recorder = AndroidVoiceRecorder()
        var bytes: ByteArray? = null
        try {
            val first = async(Dispatchers.Default) { recorder.record() }
            withTimeout(5000) { while (!recorder.isCapturing) delay(20) }
            delay(2000); recorder.stop(); bytes = withTimeout(4000) { first.await() }
            val info = VoiceWav.metadata(bytes)
            assertEquals(16000, info.rate); assertTrue(info.duration in 1.0..15.0)
            val cancelled = async(Dispatchers.Default) { recorder.record() }
            withTimeout(5000) { while (!recorder.isCapturing) delay(20) }
            delay(250); recorder.cancel(); cancelled.cancelAndJoin()
            val again = async(Dispatchers.Default) { recorder.record() }
            withTimeout(5000) { while (!recorder.isCapturing) delay(20) }
            delay(2000); recorder.stop()
            val another = withTimeout(4000) { again.await() }
            assertEquals(16000, VoiceWav.metadata(another).rate); another.fill(0)
        } finally { recorder.cancel(); bytes?.fill(0) }
    }
    private fun capture(name: String) {
        val bitmap = rule.onRoot().captureToImage().asAndroidBitmap()
        val dir = File(rule.activity.filesDir, "phase5-evidence").apply { mkdirs() }
        File(dir, "$name.png").outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }
}
