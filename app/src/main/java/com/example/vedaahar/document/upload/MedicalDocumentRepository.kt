package com.example.vedaahar.document.upload

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.MediaType.Companion.toMediaType
import retrofit2.Response
import java.io.IOException
import java.net.SocketTimeoutException
import java.util.UUID

class MedicalDocumentRepository(private val api: MedicalDocumentApi, val session: String?,
    private val currentSession: () -> String?, private val files: DocumentFileStager,
    private val journal: UploadJournal, private val preview: (java.io.File, String) -> DocumentPreview,
    private val io: CoroutineDispatcher = Dispatchers.IO) {
    fun valid() = session != null && currentSession() == session
    fun guard() { if (!valid()) throw DocumentUploadException(DocumentErrorType.Session, "Your patient session changed. Return and sign in again.") }
    fun restore(): UploadOperation? { guard(); return journal.load() }
    suspend fun prepare(source: DocumentSelection): Pair<UploadOperation, DocumentPreview> = withContext(io) {
        guard()
        clear()
        val context = currentCoroutineContext()
        val operation = files.stage(source.name, source.mime, source.declaredSize, { context.ensureActive() }) { source.open() }
        try {
            context.ensureActive(); guard()
            val rendered = preview(files.file(operation), operation.mime)
            context.ensureActive(); guard()
            journal.save(operation)
            operation to rendered
        } catch (error: Throwable) { files.remove(operation); throw error }
    }
    fun clear() { val old = journal.load(); files.remove(old); journal.clear() }
    suspend fun restoredPreview(operation: UploadOperation) = withContext(io) {
        guard(); preview(files.file(operation), operation.mime).also { guard() }
    }

    suspend fun upload(operation: UploadOperation, progress: (Long, Long) -> Unit): ServerMedicalDocument {
        guard()
        val durable = withContext(io) { journal.load() } ?: operation
        if (durable.key != operation.key) throw DocumentUploadException(DocumentErrorType.File, "The document selection changed.")
        if (durable.documentId != null) return detail(durable.documentId)
        if (durable.posts >= 3) throw DocumentUploadException(DocumentErrorType.Limit, "Upload attempt limit reached. Check server status before selecting another document.")
        val started = durable.copy(started = true, posts = durable.posts + 1)
        val file = withContext(io) {
            journal.save(started) // durable before any possible request transmission
            files.file(started)
        }
        val body = DocumentProgressBody(file, started.mime, {
            if (!valid()) throw IOException("Patient session changed.")
        }, { sent, total -> if (valid()) progress(sent, total) })
        val result = network { api.upload(started.key, MultipartBody.Part.createFormData("file", started.name, body),
            "auto".toRequestBody("text/plain".toMediaType())) }
        withContext(io) { acknowledge(result, started) }
        return result
    }

    suspend fun recover(operation: UploadOperation, retryIfMissing: Boolean,
                        progress: (Long, Long) -> Unit): ServerMedicalDocument? {
        guard()
        if (operation.documentId != null) return detail(operation.documentId)
        try {
            val document = network { api.resolve(operation.key) }
            withContext(io) { acknowledge(document, operation) }
            return document
        } catch (error: DocumentUploadException) {
            if (error.type != DocumentErrorType.NotFound) throw error
            if (!retryIfMissing) return null
            return upload(restore() ?: operation, progress)
        }
    }
    suspend fun detail(id: String) = network { api.detail(id) }

    suspend fun history(offset: Int = 0): MedicalDocumentPage {
        guard()
        try {
            val response = api.list(offset, 30)
            guard()
            if (!response.isSuccessful) {
                response.errorBody()?.close()
                throw DocumentUploadException(if (response.code() in setOf(401,403)) DocumentErrorType.Authentication else DocumentErrorType.Server,
                    if (response.code() in setOf(401,403)) "Sign in with an eligible patient account." else "Document history is unavailable. Please refresh.")
            }
            val page = requireNotNull(response.body())
            require(page.results.size <= 30 && (page.nextOffset == null || page.nextOffset > offset))
            page.results.forEach { validateDocument(it) }
            guard()
            return page
        } catch (cancelled: CancellationException) { throw cancelled }
          catch (error: DocumentUploadException) { throw error }
          catch (_: Exception) { guard(); throw DocumentUploadException(DocumentErrorType.Network, "Document history could not be loaded. Check your connection.") }
    }

    suspend fun originalPreview(id: String): DocumentPreview = withContext(io) {
        guard()
        val document = detail(id)
        val response = api.content(id)
        try {
            guard()
            if (!response.isSuccessful) throw DocumentUploadException(DocumentErrorType.NotFound, "The original is unavailable for this patient.")
            require(response.headers()["Content-Type"]?.substringBefore(';') == document.file.mime)
            val source = requireNotNull(response.body())
            source.use { body ->
                val context = currentCoroutineContext()
                val staged = files.stage(document.file.name, document.file.mime, document.file.size, { context.ensureActive() }) { body.byteStream() }
                try {
                    require(staged.size == document.file.size)
                    val decoded = preview(files.file(staged), staged.mime)
                    context.ensureActive(); guard()
                    decoded
                } finally { files.remove(staged) }
            }
        } finally { response.body()?.close(); response.errorBody()?.close() }
    }

    private fun validateDocument(document: ServerMedicalDocument) {
        require(UUID.fromString(document.id).toString() == document.id && document.revision > 0)
        require(!document.title.isNullOrBlank() && document.title.length <= 180)
        require(document.file.size in 1..MAX_DOCUMENT_BYTES && document.file.pages in 1..20)
        require(document.file.mime in setOf("application/pdf", "image/jpeg", "image/png") && !document.verified && document.reviewRequired)
        processingStage(document.status)
    }

    private fun acknowledge(document: ServerMedicalDocument, operation: UploadOperation) {
        guard()
        journal.save(operation.copy(path = null, documentId = document.id))
        files.remove(operation)
    }

    private suspend fun network(request: suspend () -> Response<ServerMedicalDocument>): ServerMedicalDocument {
        guard()
        try {
            val response = request()
            guard()
            if (!response.isSuccessful) {
                response.errorBody()?.close() // never display/log server-controlled PHI text
                throw when (response.code()) {
                    400, 413, 415 -> DocumentUploadException(DocumentErrorType.File, "The server rejected this document. Check its format and 10 MiB size limit.")
                    401, 403 -> DocumentUploadException(DocumentErrorType.Authentication, "Sign in with an eligible patient account.")
                    404 -> DocumentUploadException(DocumentErrorType.NotFound, "The document has not been found for this patient.")
                    409 -> DocumentUploadException(DocumentErrorType.Conflict, "The upload key conflicts with an earlier request. Check the existing upload.")
                    410 -> DocumentUploadException(DocumentErrorType.Deleted, "This upload was deleted and cannot be retried.")
                    503 -> DocumentUploadException(DocumentErrorType.Disabled, "Document upload or processing is unavailable on this server.")
                    else -> DocumentUploadException(DocumentErrorType.Server, "The document service is temporarily unavailable.")
                }
            }
            val document = response.body() ?: throw IllegalArgumentException()
            validateDocument(document)
            guard()
            return document
        } catch (error: CancellationException) { throw error }
          catch (error: DocumentUploadException) { throw error }
          catch (_: SocketTimeoutException) { guard(); throw DocumentUploadException(DocumentErrorType.Timeout, "The request timed out. Check whether the server received this upload.") }
          catch (_: IOException) { guard(); throw DocumentUploadException(DocumentErrorType.Network, "Connection interrupted. Check the existing upload before retrying.") }
          catch (_: Exception) { guard(); throw DocumentUploadException(DocumentErrorType.Contract, "The server response could not be verified. Check the upload status.") }
    }
}
