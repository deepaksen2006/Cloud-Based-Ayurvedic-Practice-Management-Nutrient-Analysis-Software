package com.example.vedaahar.network

import com.google.gson.annotations.SerializedName
import okhttp3.RequestBody
import okhttp3.ResponseBody
import retrofit2.Response
import retrofit2.http.*

interface VoiceGatewayApi {
    @GET("api/voice/manifest/")
    suspend fun manifest(@Header("X-Request-ID") requestId: String): Response<VoiceManifestDto>
    @GET("api/voice/capabilities/")
    suspend fun capabilities(@Header("X-Request-ID") requestId: String): Response<VoiceCapabilitiesDto>
    @GET("api/voice/translations/hi/")
    suspend fun hindiTranslations(@Header("X-Request-ID") requestId: String): Response<VoiceHindiCatalogDto>
    @POST("api/voice/contexts/")
    suspend fun context(@Body value: VoiceContextRequest, @Header("X-Request-ID") requestId: String): Response<VoiceContextDto>
    @POST("api/voice/transcribe/")
    suspend fun transcribe(@Header("X-Voice-Context") context: String, @Body wav: RequestBody,
                          @Header("X-Request-ID") requestId: String): Response<VoiceTranscriptDto>
    @POST("api/voice/interpret-answer/")
    suspend fun interpret(@Body value: VoiceInterpretRequest, @Header("X-Request-ID") requestId: String): Response<VoiceInterpretDto>
    @Streaming @POST("api/voice/synthesize/")
    suspend fun synthesize(@Body value: VoiceSynthesisRequest, @Header("X-Request-ID") requestId: String): Response<ResponseBody>
}

data class VoiceOptionDto(val id: String, val label: String)
data class VoiceQuestionDto(val id: String, val prompt: String, val options: List<VoiceOptionDto>, val component: String? = null)
data class VoiceComponentDto(val id: String, val questions: List<VoiceQuestionDto>)
data class VoiceManifestDto(@SerializedName("schema_version") val schemaVersion: Int,
    @SerializedName("bank_version") val bankVersion: String, @SerializedName("presentation_locale") val presentationLocale: String,
    val components: List<VoiceComponentDto>)
data class VoiceCapabilitiesDto(@SerializedName("bank_version") val bankVersion: String,
    val protocol: String, @SerializedName("question_locales") val questionLocales: List<String>)
data class VoiceQuestionRef(val component: String, val id: String)
data class VoiceContextRequest(@SerializedName("client_assessment_id") val assessmentId: String,
    @SerializedName("bank_version") val bankVersion: String, val component: String,
    @SerializedName("question_id") val questionId: String, val locale: String,
    @SerializedName("question_locale") val questionLocale: String = "en",
    @SerializedName("translation_version") val translationVersion: String? = null)
data class VoiceContextDto(val context: String, @SerializedName("context_id") val contextId: String,
    @SerializedName("client_assessment_id") val assessmentId: String, @SerializedName("bank_version") val bankVersion: String,
    val locale: String, val revision: Int, @SerializedName("expires_in_seconds") val expiresIn: Int,
    @SerializedName("question_locale") val questionLocale: String, val question: VoiceQuestionDto,
    @SerializedName("translation_version") val translationVersion: String? = null,
    @SerializedName("translation_preview") val translationPreview: Boolean = false)
data class VoiceHindiCatalogDto(@SerializedName("schema_version") val schemaVersion: Int, val locale: String,
    @SerializedName("canonical_bank_version") val bankVersion: String,
    @SerializedName("translation_version") val version: String,
    @SerializedName("review_status") val reviewStatus: String, val approved: Boolean, val preview: Boolean,
    val enabled: Boolean, val components: List<VoiceComponentDto>)
data class VoiceTranscriptDto(@SerializedName("request_id") val requestId: String,
    @SerializedName("context_id") val contextId: String, @SerializedName("client_assessment_id") val assessmentId: String,
    @SerializedName("bank_version") val bankVersion: String, val locale: String, val revision: Int,
    val question: VoiceQuestionRef, val status: String, val transcript: String, val profile: String,
    @SerializedName("duration_seconds") val duration: Double)
data class VoiceInterpretRequest(val context: String, val transcript: String)
data class VoiceInterpretDto(@SerializedName("request_id") val requestId: String,
    @SerializedName("context_id") val contextId: String, @SerializedName("client_assessment_id") val assessmentId: String,
    @SerializedName("bank_version") val bankVersion: String, val locale: String, val revision: Int,
    val question: VoiceQuestionRef, val status: String, @SerializedName("candidate_option_ids") val candidateIds: List<String>,
    @SerializedName("option_id") val optionId: String?, @SerializedName("requires_confirmation") val requiresConfirmation: Boolean,
    val source: String, val reason: String, val command: String?)
data class VoiceSynthesisRequest(val context: String, val purpose: String = "question")
