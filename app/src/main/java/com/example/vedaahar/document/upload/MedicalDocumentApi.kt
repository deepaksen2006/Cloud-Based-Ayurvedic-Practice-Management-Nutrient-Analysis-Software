package com.example.vedaahar.document.upload

import com.google.gson.annotations.SerializedName
import com.google.gson.JsonElement
import okhttp3.MultipartBody
import okhttp3.RequestBody
import okhttp3.ResponseBody
import retrofit2.Response
import retrofit2.http.*

enum class UploadStage {
    Selecting, Preparing, PreviewReady, Uploading, UploadOutcomeUnknown,
    Queued, Processing, Completed, CompletedWithWarnings, NoReadableText, Failed, SessionExpired
}

data class ServerDocumentFile(val name: String, @SerializedName("mime_type") val mime: String,
    @SerializedName("size_bytes") val size: Long, @SerializedName("page_count") val pages: Int)
data class DocumentFailure(val code: String, val message: String, val retryable: Boolean)
data class ServerMedicalDocument(val id: String, val title: String, val status: String, val revision: Int,
    val file: ServerDocumentFile, val verified: Boolean = false,
    @SerializedName("review_required") val reviewRequired: Boolean = true,
    @SerializedName("processing_enabled") val processingEnabled: Boolean = false,
    @SerializedName("can_retry") val canRetry: Boolean = false,
    val warnings: List<String> = emptyList(), val failure: DocumentFailure? = null,
    // Gson's JsonObject hierarchy adapter rejects JSON null. Queued/failed
    // responses legitimately use null, so inspect the tree before rendering.
    val extraction: JsonElement? = null,
    @SerializedName("uploaded_at") val uploadedAt: String? = null)
data class RetryDocumentRequest(@SerializedName("expected_revision") val revision: Int)
data class MedicalDocumentPage(val results: List<ServerMedicalDocument>, @SerializedName("next_offset") val nextOffset: Int?)

interface MedicalDocumentApi {
    @GET("api/medical-documents/")
    suspend fun list(@Query("offset") offset: Int = 0, @Query("limit") limit: Int = 30): Response<MedicalDocumentPage>
    @Multipart @POST("api/medical-documents/")
    suspend fun upload(@Header("Idempotency-Key") key: String, @Part file: MultipartBody.Part,
        @Part("document_type") type: RequestBody): Response<ServerMedicalDocument>
    @GET("api/medical-documents/{id}/")
    suspend fun detail(@Path("id") id: String): Response<ServerMedicalDocument>
    @GET("api/medical-documents/uploads/{key}/")
    suspend fun resolve(@Path("key") key: String): Response<ServerMedicalDocument>
    @Streaming @GET("api/medical-documents/{id}/content/")
    suspend fun content(@Path("id") id: String): Response<ResponseBody>
    @POST("api/medical-documents/{id}/retry/")
    suspend fun retry(@Path("id") id: String, @Header("Idempotency-Key") key: String,
                      @Body request: RetryDocumentRequest): Response<ServerMedicalDocument>
}

enum class DocumentErrorType { File, Network, Timeout, Authentication, Session, Disabled, NotFound, Deleted, Conflict, Limit, Server, Contract }
class DocumentUploadException(val type: DocumentErrorType, message: String) : Exception(message)

fun processingStage(status: String): UploadStage = when (status) {
    "queued" -> UploadStage.Queued
    "processing" -> UploadStage.Processing
    "completed" -> UploadStage.Completed
    "completed_with_warnings" -> UploadStage.CompletedWithWarnings
    "no_readable_text" -> UploadStage.NoReadableText
    "failed", "deletion_requested" -> UploadStage.Failed
    else -> throw DocumentUploadException(DocumentErrorType.Contract, "The server returned an unsupported document status.")
}
