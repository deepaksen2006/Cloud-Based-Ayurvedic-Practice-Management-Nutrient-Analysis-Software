package com.example.vedaahar.voice

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.TimeoutCancellationException
import kotlinx.coroutines.withTimeout
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import java.util.UUID

class VoiceAssessmentViewModel(private val gateway: VoiceGateway, private val recorder: VoiceRecorder,
    private val player: VoicePlayer, private val progress: VoiceProgressStore) : ViewModel() {
    private val _state = MutableStateFlow(VoiceAssessmentState(progress = progress.read(), sessionReady = gateway.sessionValid()))
    val state = _state.asStateFlow()
    private var job: Job? = null
    private var generation = 0
    private var active = true
    private val assessmentId = UUID.randomUUID().toString()
    private var unsubscribe: (() -> Unit)? = null
    fun observeSession(remove: () -> Unit) { unsubscribe?.invoke(); unsubscribe = remove }
    private fun valid(version: Int) = active && version == generation && gateway.sessionValid()
    private fun invalidate() { generation++; job?.cancel(); job = null; recorder.cancel(); player.stop() }
    private fun clear(stage: VoiceStage = VoiceStage.IDLE, message: String? = null) {
        _state.value = state.value.copy(stage = stage, transcript = "", candidate = null, candidateQuestion = null, message = message)
    }
    fun activate() { active = true; if (!gateway.sessionValid()) sessionChanged() else _state.value = state.value.copy(progress = progress.read()) }
    fun leave() { active = false; invalidate(); clear() }
    fun sessionChanged() {
        if (!gateway.sessionValid()) {
            leave()
            _state.value = VoiceAssessmentState(sessionReady = false, message = "Your patient session changed. Go back and sign in.")
        }
    }
    fun microphone(permissionGranted: Boolean): Boolean {
        if (!active || !gateway.sessionValid() || state.value.question == null) { sessionChanged(); return false }
        if (state.value.stage == VoiceStage.RECORDING) { recorder.stop(); return false }
        invalidate()
        if (!permissionGranted) { clear(VoiceStage.PERMISSION); return true }
        startRecording(); return false
    }
    fun permissionResult(granted: Boolean, permanentlyDenied: Boolean = false) {
        if (!active || state.value.stage != VoiceStage.PERMISSION || !gateway.sessionValid()) return
        if (granted) startRecording() else {
            clear(message = "Microphone permission is needed to record. You can use Type Instead.")
            _state.value = state.value.copy(permissionBlocked = permanentlyDenied)
        }
    }
    private fun startRecording() {
        val q = state.value.question ?: return
        val language = state.value.locale
        val version = ++generation
        clear(VoiceStage.RECORDING)
        _state.value = state.value.copy(permissionBlocked = false)
        job = viewModelScope.launch {
            var raw: ByteArray? = null
            try {
                raw = recorder.record()
                if (!valid(version)) return@launch
                _state.value = state.value.copy(stage = VoiceStage.PROCESSING)
                val result = withTimeout(45000) { gateway.recognize(raw, q, language, assessmentId) }
                if (!valid(version) || state.value.question?.key != q.key) return@launch
                val candidate = result.candidate
                if (candidate != null && q.options.none { it.id == candidate }) throw VoiceFailure("The recognized option is invalid. Retry or use Type Instead.")
                _state.value = state.value.copy(stage = VoiceStage.REVIEW, transcript = result.transcript.take(500),
                    candidate = candidate, candidateQuestion = q.key, message = result.message)
            } catch (error: TimeoutCancellationException) {
                if (valid(version)) clear(message = "This voice attempt timed out. Retry or use Type Instead.")
            } catch (error: CancellationException) { throw error }
            catch (error: Exception) {
                if (valid(version)) clear(message = when (error) {
                    is VoiceFailure -> error.publicMessage
                    is SecurityException -> "Microphone permission was revoked. Grant permission or use Type Instead."
                    else -> "Recording or voice processing failed. Retry or use Type Instead."
                })
            } finally { raw?.fill(0) }
        }
    }
    fun retry() { invalidate(); clear(message = "Tap Record to try again, or use Type Instead.") }
    fun typeInstead() { invalidate(); clear(VoiceStage.TYPING) }
    fun select(optionId: String) {
        val q = state.value.question ?: return
        if (active && gateway.sessionValid() && state.value.stage == VoiceStage.TYPING && q.options.any { it.id == optionId })
            _state.value = state.value.copy(candidate = optionId, candidateQuestion = q.key)
    }
    fun confirm() {
        val snapshot = state.value
        val q = snapshot.question ?: return
        val candidate = snapshot.candidate ?: return
        if (!active || !gateway.sessionValid()) { sessionChanged(); return }
        if (snapshot.stage !in setOf(VoiceStage.REVIEW, VoiceStage.TYPING) || snapshot.candidateQuestion != q.key || q.options.none { it.id == candidate }) return
        invalidate(); clear()
        try { _state.value = state.value.copy(progress = progress.accept(q, candidate)) }
        catch (_: Exception) { sessionChanged(); if (gateway.sessionValid()) clear(message = "Your answer could not be saved. Please try again.") }
    }
    fun language(locale: String) {
        if (locale !in setOf("hi", "en") || locale == state.value.locale) return
        invalidate(); clear(); _state.value = state.value.copy(locale = locale)
        if (locale == "hi" && state.value.hindiPresentation == null) {
            val version = ++generation
            _state.value = state.value.copy(stage = VoiceStage.LOADING_LANGUAGE)
            job = viewModelScope.launch {
                try {
                    val presentation = gateway.hindiPresentation()
                    if (!valid(version)) return@launch
                    _state.value = state.value.copy(stage = VoiceStage.IDLE, hindiPresentation = presentation,
                        message = if (presentation == null) "Hindi translations are unavailable. English reference shown; Hindi speech input still works." else null)
                } catch (error: CancellationException) { throw error }
                catch (error: Exception) {
                    if (valid(version)) clear(message = (error as? VoiceFailure)?.publicMessage ?: "Hindi translations could not be loaded. Switch to English and back to retry.")
                }
            }
        }
    }
    fun playQuestion() {
        val q = state.value.question ?: return
        if (!active || !gateway.sessionValid() || !state.value.playbackAvailable) return
        val locale = state.value.locale
        invalidate(); val version = ++generation; clear(VoiceStage.PLAYING)
        job = viewModelScope.launch {
            var raw: ByteArray? = null
            try {
                raw = withTimeout(45000) { gateway.questionAudio(q, locale, assessmentId) }
                if (!valid(version)) return@launch
                withTimeout(125000) { player.play(raw) }
                if (valid(version)) clear()
            } catch (error: TimeoutCancellationException) {
                if (valid(version)) clear(message = "Question audio timed out. Please retry or read the options.")
            } catch (error: CancellationException) { throw error }
            catch (error: Exception) { if (valid(version)) clear(message = (error as? VoiceFailure)?.publicMessage ?: "Question audio is unavailable. Read the options or try again.") }
            finally { raw?.fill(0) }
        }
    }
    override fun onCleared() { leave(); unsubscribe?.invoke() }
}
