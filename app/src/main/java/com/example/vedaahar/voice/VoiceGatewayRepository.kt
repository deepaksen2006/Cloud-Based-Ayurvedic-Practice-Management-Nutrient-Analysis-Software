package com.example.vedaahar.voice

import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import retrofit2.Response
import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.security.MessageDigest
import java.util.UUID

class VoiceGatewayRepository(private val api: VoiceGatewayApi, private val owner: String?,
                             private val allowTranslationPreview: Boolean = BuildConfig.DEBUG,
                             private val currentOwner: () -> String?) : VoiceGateway {
    private var manifest: VoiceManifestDto? = null
    private var hindi: VoicePresentation? = null
    override fun sessionValid() = owner != null && owner == currentOwner()
    private fun session() { if (!sessionValid()) throw VoiceFailure("Your patient session changed. Go back and sign in.") }
    private fun valid(value: Boolean) { if (!value) throw VoiceFailure("The voice response could not be verified. Retry or use Type Instead.") }
    private suspend fun <T> network(block: suspend () -> T): T {
        session()
        try { return block().also { session() } }
        catch (error: CancellationException) { throw error }
        catch (error: VoiceFailure) { throw error }
        catch (error: Exception) {
            session()
            throw VoiceFailure("Voice processing is unavailable. Retry or use Type Instead.")
        }
    }
    private fun <T> body(response: Response<T>): T {
        if (!response.isSuccessful) {
            val code = response.errorBody()?.use { error ->
                runCatching { JSONObject(readBounded(error.byteStream(), 16384).toString(Charsets.UTF_8)).optJSONObject("error")?.optString("code") }.getOrNull()
            }
            throw VoiceFailure(when {
                response.code() == 401 -> "Please sign in again before using voice assessment."
                code in setOf("bank_mismatch", "manifest_unavailable") -> "The question versions differ. Use text assessment until they match."
                code == "translation_unavailable" -> "Hindi question audio is unavailable until translations are reviewed."
                code == "translation_mismatch" -> "Hindi translations changed. Leave and reopen voice assessment to reload them."
                code == "context_expired" -> "This voice attempt expired. Please retry."
                response.code() == 429 -> "Too many voice attempts. Please wait a minute or use Type Instead."
                else -> "Voice processing is unavailable. Retry or use Type Instead."
            })
        }
        return response.body() ?: throw VoiceFailure("The voice response was empty. Please retry.")
    }
    private fun same(question: VoiceQuestionDto, native: VoiceQuestion): Boolean =
        question.id == native.id && question.prompt == native.prompt &&
            question.options.map { VoiceOption(it.id, it.label) } == native.options

    private suspend fun bank(): VoiceManifestDto = manifest ?: body(api.manifest(UUID.randomUUID().toString())).also { value ->
            valid(value.schemaVersion == 1 && value.presentationLocale == "en" && value.bankVersion.matches(Regex("[a-f0-9]{64}")))
            valid(value.components.map { it.id } == listOf("prakriti", "vikriti", "agni"))
            for (component in value.components) {
                val native = NativeVoiceQuestions.all.filter { it.component == component.id }
                valid(component.questions.size == native.size && component.questions.zip(native).all { same(it.first, it.second) })
            }
            manifest = value
        }
    override suspend fun hindiPresentation(): VoicePresentation = network {
        val bank = bank()
        val value = body(api.hindiTranslations(UUID.randomUUID().toString()))
        valid(value.schemaVersion == 1 && value.locale == "hi" && value.bankVersion == bank.bankVersion && value.enabled)
        valid(value.version.matches(Regex("[a-f0-9]{64}")))
        valid((value.approved && !value.preview && value.reviewStatus == "human_reviewed") ||
            (BuildConfig.DEBUG && allowTranslationPreview && !value.approved && value.preview && value.reviewStatus == "pending_human_review"))
        valid(value.components.map { it.id } == listOf("prakriti", "vikriti", "agni"))
        val translated = mutableMapOf<String, VoiceQuestion>()
        for (component in value.components) {
            val native = NativeVoiceQuestions.all.filter { it.component == component.id }
            valid(component.questions.map { it.id } == native.map { it.id })
            for ((q, original) in component.questions.zip(native)) {
                valid(q.options.map { it.id } == original.options.map { it.id })
                valid((listOf(q.prompt) + q.options.map { it.label }).all { text ->
                    text.isNotBlank() && text.length <= 1000 && text.any { it in '\u0900'..'\u097f' }
                })
                translated[original.key] = VoiceQuestion(component.id, q.id, q.prompt, q.options.map { VoiceOption(it.id, it.label) })
            }
        }
        VoicePresentation(bank.bankVersion, value.version, value.preview, translated).also { hindi = it }
    }
    private suspend fun prepare(question: VoiceQuestion, locale: String, assessmentId: String,
                                presentation: VoicePresentation? = null): VoiceContextDto {
        valid(locale in setOf("hi", "en") && NativeVoiceQuestions.all.contains(question))
        val bank = bank()
        val questionLocale = if (locale == "hi" && presentation != null) "hi" else "en"
        val response = body(api.context(VoiceContextRequest(assessmentId, bank.bankVersion, question.component, question.id, locale,
            questionLocale, presentation?.version), UUID.randomUUID().toString()))
        valid(response.context.isNotBlank() && response.context.length <= 4096 && runCatching { UUID.fromString(response.contextId) }.isSuccess)
        valid(response.assessmentId == assessmentId && response.bankVersion == bank.bankVersion && response.locale == locale && response.revision == 0 && response.expiresIn in 1..1800)
        valid(response.questionLocale == questionLocale && response.question.component == question.component && same(response.question, question))
        if (presentation != null) valid(response.translationVersion == presentation.version && response.translationPreview == presentation.preview)
        session()
        return response
    }

    override suspend fun recognize(wav: ByteArray, question: VoiceQuestion, locale: String, assessmentId: String): VoiceTurn = network {
        val metadata = VoiceWav.metadata(wav)
        valid(metadata.rate == 16000 && metadata.duration in 1.0..15.0 && wav.size <= 524288)
        val context = prepare(question, locale, assessmentId, if (locale == "hi") hindi else null)
        val requestId = UUID.randomUUID().toString()
        val text = body(api.transcribe(context.context, wav.toRequestBody("audio/wav".toMediaType()), requestId))
        valid(text.requestId == requestId && text.contextId == context.contextId && text.assessmentId == assessmentId && text.bankVersion == context.bankVersion)
        valid(text.locale == locale && text.revision == context.revision && text.question == VoiceQuestionRef(question.component, question.id))
        valid(text.profile == if (locale == "hi") "indicconformer_hi" else "whisper_en")
        valid(text.transcript.length <= 500 && text.duration.isFinite() && kotlin.math.abs(text.duration - metadata.duration) < .0001)
        valid(text.status in setOf("transcribed", "no_speech") && (text.status == "transcribed") == text.transcript.isNotBlank())
        if (text.status == "no_speech") return@network VoiceTurn("", null, "No speech was recognized. Retry or use Type Instead.")
        session()
        val interpretId = UUID.randomUUID().toString()
        val result = body(api.interpret(VoiceInterpretRequest(context.context, text.transcript), interpretId))
        valid(result.requestId == interpretId && result.contextId == context.contextId && result.assessmentId == assessmentId && result.bankVersion == context.bankVersion)
        valid(result.locale == locale && result.revision == context.revision && result.question == VoiceQuestionRef(question.component, question.id) && result.source == "deterministic")
        val allowed = question.options.map { it.id }
        valid(result.candidateIds.distinct() == result.candidateIds && result.candidateIds.all { it in allowed })
        when (result.status) {
            "matched" -> {
                valid(result.candidateIds.size == 1 && result.optionId == result.candidateIds.single() && result.requiresConfirmation && result.command == null)
                VoiceTurn(text.transcript, result.optionId)
            }
            "ambiguous" -> {
                valid(result.candidateIds.size >= 2 && result.optionId == null && !result.requiresConfirmation && result.command == null)
                VoiceTurn(text.transcript, null, "More than one answer matched. Retry or choose an option with Type Instead.")
            }
            "no_match", "error", "command" -> {
                valid(result.candidateIds.isEmpty() && result.optionId == null && !result.requiresConfirmation)
                valid(if (result.status == "command") result.command in setOf("repeat", "stop", "pause", "back") else result.command == null)
                VoiceTurn(text.transcript, null, "No answer selected. Replay the question, retry or use Type Instead.")
            }
            else -> throw VoiceFailure("The voice response could not be verified. Use Type Instead.")
        }
    }

    override suspend fun questionAudio(question: VoiceQuestion, locale: String, assessmentId: String): ByteArray = try { network {
        valid(locale in setOf("en", "hi"))
        val presentation = if (locale == "hi") hindi ?: hindiPresentation() else null
        val context = prepare(question, locale, assessmentId, presentation)
        val id = UUID.randomUUID().toString()
        val response = api.synthesize(VoiceSynthesisRequest(context.context), id)
        val raw = body(response).use { content ->
            valid(content.contentType()?.toString()?.substringBefore(';') == "audio/wav")
            withContext(Dispatchers.IO) { readBounded(content.byteStream(), VoiceWav.MAX_OUTPUT) }
        }
        try {
            val metadata = VoiceWav.metadata(raw)
            val hash = MessageDigest.getInstance("SHA-256").digest(raw).joinToString("") { "%02x".format(it) }
            valid(response.headers()["X-Request-ID"] == id && response.headers()["X-Voice-Context-ID"] == context.contextId && response.headers()["X-Voice-Bank-Version"] == context.bankVersion)
            valid(response.headers()["X-Audio-SHA256"] == hash && response.headers()["X-Audio-Sample-Rate"] == metadata.rate.toString())
            if (locale == "hi") valid(response.headers()["X-Voice-Question-Locale"] == "hi" &&
                response.headers()["X-Voice-Translation-Version"] == presentation?.version && metadata.rate == 16000)
            session()
            raw
        } catch (error: Exception) { raw.fill(0); throw error }
    } } catch (error: VoiceFailure) {
        if (locale == "hi" && error.publicMessage.startsWith("Voice processing is unavailable"))
            throw VoiceFailure("Hindi question audio is unavailable. Retry playback or read the Hindi options.")
        throw error
    }

    companion object {
        internal fun readBounded(input: InputStream, limit: Int): ByteArray {
            val output = ByteArrayOutputStream()
            val buffer = ByteArray(8192)
            while (true) {
                val size = input.read(buffer, 0, minOf(buffer.size, limit + 1 - output.size()))
                if (size < 0) break
                if (output.size() + size > limit) throw VoiceFailure("The voice response was too large. Please retry.")
                output.write(buffer, 0, size)
            }
            return output.toByteArray()
        }
    }
}
