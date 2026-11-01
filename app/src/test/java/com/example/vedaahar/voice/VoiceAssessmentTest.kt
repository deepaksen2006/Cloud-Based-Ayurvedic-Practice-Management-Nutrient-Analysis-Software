package com.example.vedaahar.voice

import kotlinx.coroutines.*
import kotlinx.coroutines.test.*
import org.junit.*
import org.junit.Assert.*

@OptIn(ExperimentalCoroutinesApi::class)
class VoiceAssessmentTest {
    private val dispatcher = StandardTestDispatcher()
    private lateinit var progress: MemoryProgress
    private lateinit var gateway: FakeGateway
    private lateinit var recorder: FakeRecorder
    private lateinit var player: FakePlayer
    private lateinit var model: VoiceAssessmentViewModel
    @Before fun setup() {
        Dispatchers.setMain(dispatcher)
        progress = MemoryProgress(); gateway = FakeGateway(); recorder = FakeRecorder(); player = FakePlayer()
        model = VoiceAssessmentViewModel(gateway, recorder, player, progress)
    }
    @After fun cleanup() { model.leave(); Dispatchers.resetMain() }

    @Test fun bankComesFromNativeObjectsAndPreservesThreeOptionAgniQuestion() {
        assertEquals(53, NativeVoiceQuestions.all.size)
        assertEquals(53, NativeVoiceQuestions.all.map { it.key }.distinct().size)
        assertEquals(listOf("mandagni", "vishamagni", "samagni"), NativeVoiceQuestions.all.single { it.key == "agni:8" }.options.map { it.id })
    }
    @Test fun permissionIsRequestedOnlyOnTapAndDenialLeavesTypedFallback() = runTest(dispatcher) {
        assertEquals(0, recorder.starts)
        assertTrue(model.microphone(false)); assertEquals(VoiceStage.PERMISSION, model.state.value.stage)
        model.permissionResult(false, true); advanceUntilIdle()
        assertEquals(0, recorder.starts); assertTrue(model.state.value.permissionBlocked)
        model.typeInstead(); model.select("B"); model.confirm()
        assertEquals("B", progress.value.answers["prakriti:1"]); assertEquals(0, gateway.calls)
    }
    @Test fun voiceCandidateIsNeverCommittedBeforeExplicitConfirmation() = runTest(dispatcher) {
        assertFalse(model.microphone(true)); advanceUntilIdle()
        assertEquals("option two", model.state.value.transcript)
        assertEquals("B", model.state.value.candidate); assertEquals(0, progress.commits)
        model.confirm(); model.confirm()
        assertEquals(1, progress.commits); assertEquals("2", model.state.value.question!!.id)
        assertEquals("", model.state.value.transcript)
    }
    @Test fun ambiguousAndInvalidAnswersCannotBeConfirmed() = runTest(dispatcher) {
        gateway.turn = VoiceTurn("one or two", null, "Ambiguous")
        model.microphone(true); advanceUntilIdle(); model.confirm()
        assertEquals(0, progress.commits)
        gateway.turn = VoiceTurn("bad", "not-canonical")
        model.retry(); model.microphone(true); advanceUntilIdle(); model.confirm()
        assertNull(model.state.value.candidate); assertEquals(0, progress.commits)
    }
    @Test fun retryClearsTranscriptAndCandidateWithoutStartingMicrophone() = runTest(dispatcher) {
        model.microphone(true); advanceUntilIdle(); model.retry()
        assertEquals(VoiceStage.IDLE, model.state.value.stage); assertNull(model.state.value.candidate)
        assertEquals("", model.state.value.transcript); assertEquals(1, recorder.starts); assertEquals(0, progress.commits)
    }
    @Test fun manualFallbackRequiresNativeOptionAndExplicitConfirm() {
        model.typeInstead(); model.select("invented"); model.confirm(); assertEquals(0, progress.commits)
        model.select("A"); assertEquals(0, progress.commits); model.confirm()
        assertEquals("A", progress.value.answers["prakriti:1"])
    }
    @Test fun languageSwitchDiscardsUnconfirmedCandidateButKeepsProgress() = runTest(dispatcher) {
        model.typeInstead(); model.select("A"); model.confirm()
        model.microphone(true); advanceUntilIdle(); model.language("hi")
        assertEquals(1, model.state.value.progress.answered); assertNull(model.state.value.candidate)
        assertEquals("", model.state.value.transcript); assertEquals("hi", model.state.value.locale)
    }
    @Test fun permissionCallbackAfterLeavingCannotStartMicrophone() = runTest(dispatcher) {
        model.microphone(false); model.leave(); model.permissionResult(true); advanceUntilIdle()
        assertEquals(0, recorder.starts); assertEquals(0, gateway.calls)
    }
    @Test fun leavingDuringRecordingCancelsCaptureAndClearsState() = runTest(dispatcher) {
        recorder.gate = CompletableDeferred()
        model.microphone(true); runCurrent(); assertEquals(VoiceStage.RECORDING, model.state.value.stage)
        model.leave(); advanceUntilIdle()
        assertTrue(recorder.cancellations > 0); assertEquals(0, gateway.calls); assertEquals("", model.state.value.transcript)
    }
    @Test fun lateNetworkResponseAfterNavigationIsIgnoredEvenIfSourceIgnoresCancellation() = runTest(dispatcher) {
        gateway.gate = CompletableDeferred()
        model.microphone(true); runCurrent(); model.leave()
        gateway.gate!!.complete(VoiceTurn("late", "B")); advanceUntilIdle(); model.confirm()
        assertEquals(0, progress.commits); assertNull(model.state.value.candidate); assertEquals("", model.state.value.transcript)
    }
    @Test fun logoutOrPatientSwitchCancelsAndCannotPublishOrPersist() = runTest(dispatcher) {
        gateway.gate = CompletableDeferred()
        model.microphone(true); runCurrent(); gateway.valid = false; model.sessionChanged()
        gateway.gate!!.complete(VoiceTurn("other patient", "B")); advanceUntilIdle(); model.confirm()
        assertFalse(model.state.value.sessionReady); assertEquals(0, progress.commits)
        assertEquals(0, model.state.value.progress.answered); assertEquals("", model.state.value.transcript)
    }
    @Test fun typeInsteadCancelsLateVoiceChoiceAndKeepsManualChoice() = runTest(dispatcher) {
        gateway.gate = CompletableDeferred()
        model.microphone(true); runCurrent(); model.typeInstead(); model.select("A")
        gateway.gate!!.complete(VoiceTurn("late B", "B")); advanceUntilIdle(); model.confirm()
        assertEquals("A", progress.value.answers["prakriti:1"])
    }
    @Test fun stoppingPushToTalkRequestsStopAndUploadBytesAreWiped() = runTest(dispatcher) {
        recorder.gate = CompletableDeferred()
        model.microphone(true); runCurrent(); model.microphone(true)
        assertEquals(1, recorder.stops)
        recorder.gate!!.complete(recorder.bytes); advanceUntilIdle()
        assertTrue(recorder.bytes.all { it == 0.toByte() })
    }
    @Test fun playbackUsesEnglishOnlyAndIsStoppedBeforeMicrophone() = runTest(dispatcher) {
        model.language("hi"); model.playQuestion(); advanceUntilIdle(); assertEquals(0, gateway.playbacks)
        model.language("en"); model.playQuestion(); advanceUntilIdle(); assertEquals(1, player.plays)
        model.microphone(true); advanceUntilIdle(); assertTrue(player.stops > 0)
    }
    @Test fun resumeFindsFirstUnansweredRatherThanAnswerCount() {
        val store = MemoryProgress(VoiceProgress(mapOf("prakriti:2" to "B")))
        val resumed = VoiceAssessmentViewModel(gateway, recorder, player, store)
        assertEquals("1", resumed.state.value.question!!.id); resumed.leave()
    }
    @Test fun hindiDisplayPlaybackAndSwitchingKeepCanonicalConfirmedProgress() = runTest(dispatcher) {
        model.typeInstead();model.select("A");model.confirm()
        val translated=NativeVoiceQuestions.all.associate { q -> q.key to q.copy(prompt="हिन्दी प्रश्न",options=q.options.map { it.copy(label="हिन्दी विकल्प ${it.id}") }) }
        gateway.presentation=VoicePresentation("a".repeat(64),"b".repeat(64),true,translated)
        model.language("hi");advanceUntilIdle()
        assertEquals("हिन्दी प्रश्न",model.state.value.displayedQuestion!!.prompt)
        assertEquals("2",model.state.value.question!!.id);assertEquals(1,model.state.value.progress.answered)
        model.playQuestion();advanceUntilIdle();assertEquals("hi",gateway.playbackLocale)
        model.language("en");assertEquals(NativeVoiceQuestions.all[1].prompt,model.state.value.displayedQuestion!!.prompt)
        model.language("hi");assertEquals(1,progress.commits)
        model.leave();model.activate();assertEquals(1,model.state.value.progress.answered)
    }
    @Test fun hindiCatalogFailureKeepsSpeechAndTypingButNeverPlaysEnglishAsHindi() = runTest(dispatcher) {
        model.language("hi");advanceUntilIdle()
        assertFalse(model.state.value.playbackAvailable)
        model.playQuestion();advanceUntilIdle();assertEquals(0,gateway.playbacks)
        model.microphone(true);advanceUntilIdle();assertEquals(1,gateway.calls)
        model.typeInstead();model.select("A");model.confirm();assertEquals(1,progress.commits)
    }
    @Test fun lateHindiCatalogCannotReplaceEnglishAfterLanguageSwitch() = runTest(dispatcher) {
        gateway.presentationGate=CompletableDeferred()
        model.language("hi");runCurrent()
        assertEquals(VoiceStage.LOADING_LANGUAGE,model.state.value.stage)
        model.language("en")
        gateway.presentationGate!!.complete(VoicePresentation("a".repeat(64),"b".repeat(64),true,emptyMap()))
        advanceUntilIdle()
        assertEquals("en",model.state.value.locale);assertNull(model.state.value.hindiPresentation)
        assertEquals(0,progress.commits)
    }
    @Test fun hindiAudioFailureRetainsProgressAndRetryDoesNotFallBackToEnglish() = runTest(dispatcher) {
        model.typeInstead();model.select("A");model.confirm()
        gateway.presentation=VoicePresentation("a".repeat(64),"b".repeat(64),true,NativeVoiceQuestions.all.associateBy { it.key })
        model.language("hi");advanceUntilIdle()
        gateway.playbackFailure=VoiceFailure("Hindi question audio is unavailable. Retry playback.")
        model.playQuestion();advanceUntilIdle()
        assertTrue(model.state.value.message!!.contains("Hindi"));assertEquals(1,model.state.value.progress.answered)
        assertEquals("hi",gateway.playbackLocale);assertEquals(0,player.plays)
        model.retry();gateway.playbackFailure=null;model.playQuestion();advanceUntilIdle()
        assertEquals(1,player.plays);assertEquals("hi",gateway.playbackLocale);assertEquals(1,progress.commits)
    }
    @Test fun allFiftyThreeManualConfirmationsUseSameOptionIdsAndFinish() {
        repeat(53) {
            val q = model.state.value.question!!
            model.typeInstead(); model.select(q.options.first().id); model.confirm()
        }
        assertEquals(53, progress.commits); assertNull(model.state.value.question)
        assertEquals(53, model.state.value.progress.answered); assertEquals(0, gateway.calls)
    }
    @Test fun recordingFailureDoesNotSubmitOrChangeAnswers() = runTest(dispatcher) {
        recorder.failure = SecurityException()
        model.microphone(true); advanceUntilIdle()
        assertEquals(0, gateway.calls); assertEquals(0, progress.commits)
        assertTrue(model.state.value.message!!.contains("permission"))
    }
    @Test fun totalVoiceAttemptDeadlineClearsBusyStateAndWipesAudio() = runTest(dispatcher) {
        gateway.waitMillis = 60000
        model.microphone(true); advanceUntilIdle()
        assertEquals(VoiceStage.IDLE, model.state.value.stage)
        assertTrue(model.state.value.message!!.contains("timed out"))
        assertNull(model.state.value.candidate); assertEquals(0, progress.commits)
        assertTrue(recorder.bytes.all { it == 0.toByte() })
    }
}

private class MemoryProgress(var value: VoiceProgress = VoiceProgress()) : VoiceProgressStore {
    var commits = 0
    override fun read() = value
    override fun accept(question: VoiceQuestion, optionId: String): VoiceProgress {
        require(question.options.any { it.id == optionId }); commits++
        value = value.copy(answers = value.answers + (question.key to optionId)); return value
    }
}
private class FakeRecorder : VoiceRecorder {
    var starts = 0; var stops = 0; var cancellations = 0
    var gate: CompletableDeferred<ByteArray>? = null; var failure: Exception? = null
    var bytes = byteArrayOf(1, 2, 3)
    override suspend fun record(): ByteArray { starts++; failure?.let { throw it }; return gate?.await() ?: bytes }
    override fun stop() { stops++ }
    override fun cancel() { cancellations++ }
}
private class FakeGateway : VoiceGateway {
    var valid = true; var calls = 0; var playbacks = 0
    var gate: CompletableDeferred<VoiceTurn>? = null
    var turn = VoiceTurn("option two", "B")
    var waitMillis = 0L
    var presentation: VoicePresentation? = null
    var playbackLocale: String? = null
    var playbackFailure: Exception? = null
    var presentationGate: CompletableDeferred<VoicePresentation>? = null
    override suspend fun hindiPresentation(): VoicePresentation? = presentationGate?.let { withContext(NonCancellable) { it.await() } } ?: presentation
    override fun sessionValid() = valid
    override suspend fun recognize(wav: ByteArray, question: VoiceQuestion, locale: String, assessmentId: String): VoiceTurn {
        calls++; if (waitMillis > 0) delay(waitMillis)
        return gate?.let { withContext(NonCancellable) { it.await() } } ?: turn
    }
    override suspend fun questionAudio(question: VoiceQuestion, locale: String, assessmentId: String): ByteArray { playbacks++; playbackLocale=locale; playbackFailure?.let { throw it }; return byteArrayOf(1) }
}
private class FakePlayer : VoicePlayer {
    var plays = 0; var stops = 0
    override suspend fun play(wav: ByteArray) { plays++ }
    override fun stop() { stops++ }
}
