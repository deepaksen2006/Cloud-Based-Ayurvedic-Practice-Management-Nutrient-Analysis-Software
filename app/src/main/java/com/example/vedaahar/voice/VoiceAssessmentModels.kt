package com.example.vedaahar.voice

import com.example.vedaahar.prakriti.prakritiQuestions
import com.example.vedaahar.vikriti.vikritiQuestions
import com.example.vedaahar.vikriti.vikritiAnswerOptions
import com.example.vedaahar.agni.agniQuestions

data class VoiceOption(val id: String, val label: String)
data class VoiceQuestion(val component: String, val id: String, val prompt: String, val options: List<VoiceOption>) {
    val key get() = "$component:$id"
}

object NativeVoiceQuestions {
    // Presentation adapters over the existing objects, with no second bank or weights.
    val all: List<VoiceQuestion> =
        prakritiQuestions.map { q -> VoiceQuestion("prakriti", q.id.toString(), q.text, q.options.map { VoiceOption(it.id, it.text) }) } +
        vikritiQuestions.map { q -> VoiceQuestion("vikriti", q.id, q.text, vikritiAnswerOptions.map { VoiceOption(it.id, it.label) }) } +
        agniQuestions.map { q -> VoiceQuestion("agni", q.id.toString(), q.text, q.options.map { VoiceOption(it.id, it.text) }) }
}

data class VoiceProgress(val answers: Map<String, String> = emptyMap(), val completed: Set<String> = emptySet()) {
    val answered get() = NativeVoiceQuestions.all.count { it.component in completed || answers[it.key] in it.options.map(VoiceOption::id) }
    val next get() = NativeVoiceQuestions.all.firstOrNull { it.component !in completed && answers[it.key] !in it.options.map(VoiceOption::id) }
}

interface VoiceProgressStore {
    fun read(): VoiceProgress
    fun accept(question: VoiceQuestion, optionId: String): VoiceProgress
}
data class VoiceTurn(val transcript: String, val candidate: String?, val message: String? = null)
interface VoiceGateway {
    fun sessionValid(): Boolean
    suspend fun recognize(wav: ByteArray, question: VoiceQuestion, locale: String, assessmentId: String): VoiceTurn
    suspend fun questionAudio(question: VoiceQuestion, locale: String, assessmentId: String): ByteArray
    suspend fun hindiPresentation(): VoicePresentation? = null
}
data class VoicePresentation(val bankVersion: String, val version: String, val preview: Boolean,
    val questions: Map<String, VoiceQuestion>)
interface VoiceRecorder {
    suspend fun record(): ByteArray
    fun stop()
    fun cancel()
}
interface VoicePlayer {
    suspend fun play(wav: ByteArray)
    fun stop()
}
class VoiceFailure(val publicMessage: String) : Exception(publicMessage)
enum class VoiceStage { IDLE, PERMISSION, RECORDING, PROCESSING, REVIEW, TYPING, PLAYING, LOADING_LANGUAGE }
data class VoiceAssessmentState(
    val progress: VoiceProgress = VoiceProgress(), val locale: String = "en", val stage: VoiceStage = VoiceStage.IDLE,
    val transcript: String = "", val candidate: String? = null, val candidateQuestion: String? = null,
    val message: String? = null, val permissionBlocked: Boolean = false, val sessionReady: Boolean = true,
    val hindiPresentation: VoicePresentation? = null
) {
    val question get() = progress.next
    val displayedQuestion get() = question?.let { if (locale == "hi") hindiPresentation?.questions?.get(it.key) ?: it else it }
    val playbackAvailable get() = locale == "en" || hindiPresentation != null
    val busy get() = stage in setOf(VoiceStage.RECORDING, VoiceStage.PROCESSING, VoiceStage.PLAYING, VoiceStage.PERMISSION, VoiceStage.LOADING_LANGUAGE)
}
