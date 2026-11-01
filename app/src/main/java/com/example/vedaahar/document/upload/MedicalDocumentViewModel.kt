package com.example.vedaahar.document.upload

import android.app.Application
import android.content.Intent
import android.net.Uri
import androidx.core.content.FileProvider
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.ApiClient
import com.example.vedaahar.network.AuthTokenStore
import com.example.vedaahar.network.PatientSession
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.util.UUID

data class DocumentUploadState(val stage: UploadStage = UploadStage.Selecting, val operation: UploadOperation? = null,
    val preview: DocumentPreview? = null, val document: ServerMedicalDocument? = null,
    val sent: Long = 0, val total: Long = 0, val notice: String? = null)

class MedicalDocumentViewModel(val repository: MedicalDocumentRepository, sessionChanges: Flow<String?>,
                               private val pollMillis: Long = 2000,
                               private val io: CoroutineDispatcher = Dispatchers.IO) : ViewModel() {
    private val mutable = MutableStateFlow(DocumentUploadState())
    val state: StateFlow<DocumentUploadState> = mutable
    private var job: Job? = null
    private var active = false
    private var selectionGeneration = 0
    private var camera: Pair<Uri, File>? = null
    private var revokeCamera: (() -> Unit)? = null
    init {
        viewModelScope.launch { sessionChanges.collect { if (!repository.valid()) invalidate() } }
    }
    private fun invalidate() {
        selectionGeneration++
        job?.cancel()
        mutable.value = DocumentUploadState(stage = UploadStage.SessionExpired,
            notice = "Your patient session changed. Return and sign in again.")
        revokeCamera?.invoke(); revokeCamera = null
        camera?.second?.delete(); camera = null
    }
    fun setActive(value: Boolean) {
        if (active == value) return
        active = value
        if (!value) {
            job?.cancel()
            if (state.value.stage == UploadStage.Uploading) mutable.update { it.copy(stage = UploadStage.UploadOutcomeUnknown,
                notice = "Upload paused. Check whether the server received it.") }
            if (state.value.stage == UploadStage.Preparing) mutable.value = DocumentUploadState(
                notice = "Selection paused. Please choose your document again.")
        } else if (!repository.valid()) invalidate()
        else if (state.value.stage !in setOf(UploadStage.Preparing, UploadStage.SessionExpired)) resume(false)
    }
    fun select(source: () -> DocumentSelection) {
        if (!repository.valid()) { invalidate(); return }
        job?.cancel()
        val generation = ++selectionGeneration
        mutable.value = DocumentUploadState(stage = UploadStage.Preparing)
        job = viewModelScope.launch {
            try {
                val result = repository.prepare(withContext(io) { source() })
                if (generation == selectionGeneration && repository.valid()) mutable.value = DocumentUploadState(
                    stage = UploadStage.PreviewReady, operation = result.first, preview = result.second)
            } catch (error: CancellationException) { throw error }
              catch (error: Exception) { failure(error, unknown = false) }
        }
    }
    fun remove() {
        job?.cancel(); selectionGeneration++
        if (!repository.valid()) { invalidate(); return }
        mutable.value = DocumentUploadState(stage = UploadStage.Preparing)
        job = viewModelScope.launch {
            withContext(io) { runCatching { repository.clear() } }
            if (repository.valid()) mutable.value = DocumentUploadState()
        }
    }
    fun upload() {
        if (job?.isActive == true) return
        val operation = state.value.operation ?: return
        job = viewModelScope.launch {
            try {
                mutable.update { it.copy(stage = UploadStage.Uploading, notice = null) }
                val document = repository.upload(operation, ::progress)
                accept(document)
                poll(document)
            } catch (error: CancellationException) { throw error }
              catch (error: Exception) {
                failure(error, unknown = true)
                if (active && repository.valid() && state.value.stage == UploadStage.UploadOutcomeUnknown) {
                    try {
                        val pending = withContext(io) { repository.restore() }
                        val found = pending?.let { repository.recover(it, false, ::progress) }
                        if (found != null) { accept(found); poll(found) }
                    } catch (cancelled: CancellationException) { throw cancelled }
                      catch (ignored: Exception) { if (!repository.valid()) invalidate() }
                }
            }
        }
    }
    fun resume(retryIfMissing: Boolean = false) {
        if (!active || job?.isActive == true || !repository.valid()) return
        job = viewModelScope.launch {
            try {
                val operation = withContext(io) { repository.restore() } ?: return@launch
                mutable.update { it.copy(operation = operation) }
                if (!operation.started && operation.documentId == null) {
                    if (state.value.preview == null) selectRestored(operation)
                    return@launch
                }
                val document = repository.recover(operation, retryIfMissing, ::progress)
                if (document != null) { accept(document); poll(document) }
                else mutable.update { it.copy(stage = UploadStage.UploadOutcomeUnknown,
                    notice = "No server receipt was found. Retry the same upload to keep its original upload key.") }
            } catch (error: CancellationException) { throw error }
              catch (error: Exception) { failure(error, unknown = true) }
        }
    }
    private suspend fun selectRestored(operation: UploadOperation) {
        val preview = repository.restoredPreview(operation)
        mutable.update { it.copy(stage = UploadStage.PreviewReady, operation = operation,
            preview = preview,
            notice = "Original selection restored. Upload when ready.") }
    }
    private fun progress(sent: Long, total: Long) {
        if (repository.valid() && active) mutable.update { it.copy(stage = UploadStage.Uploading, sent = sent, total = total) }
    }
    private suspend fun accept(document: ServerMedicalDocument) {
        repository.guard()
        val operation = withContext(io) { repository.restore() }
        mutable.update { it.copy(stage = processingStage(document.status), document = document,
            operation = operation, notice = null) }
    }
    private suspend fun poll(initial: ServerMedicalDocument) {
        var document = initial
        var failures = 0
        repeat(180) {
            if (!active || !repository.valid() || document.status !in setOf("queued", "processing")) return
            delay(pollMillis * (1L shl failures.coerceAtMost(2)))
            try {
                document = repository.detail(document.id)
                failures = 0; accept(document)
            } catch (error: CancellationException) { throw error }
              catch (error: DocumentUploadException) {
                if (error.type == DocumentErrorType.Session) { invalidate(); return }
                failures++
                mutable.update { it.copy(notice = error.message) }
                if (failures >= 3 || error.type in setOf(DocumentErrorType.Authentication, DocumentErrorType.NotFound, DocumentErrorType.Deleted)) return
            }
        }
        mutable.update { it.copy(notice = "Automatic status checks paused. Tap Refresh status to continue.") }
    }
    private fun failure(error: Exception, unknown: Boolean) {
        if (!repository.valid()) { invalidate(); return }
        val typed = error as? DocumentUploadException
        val stage = if (unknown && typed?.type !in setOf(DocumentErrorType.File, DocumentErrorType.Authentication,
            DocumentErrorType.Deleted, DocumentErrorType.Limit)) UploadStage.UploadOutcomeUnknown else UploadStage.Failed
        mutable.update { it.copy(stage = stage, notice = typed?.message ?: "The document could not be prepared. Please choose it again.") }
    }
    fun cameraTarget(application: Application): Uri {
        repository.guard()
        val folder = File(application.cacheDir, "camera_documents").apply { mkdirs() }
        val file = File(folder, "upload-${documentOwnerHash(repository.session.orEmpty()).take(16)}-${UUID.randomUUID()}.jpg")
        val uri = FileProvider.getUriForFile(application, "${application.packageName}.fileprovider", file)
        camera = uri to file
        revokeCamera = { application.revokeUriPermission(uri, Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION) }
        return uri
    }
    fun cameraPermissionDenied() { mutable.update { it.copy(notice = "Camera permission is required to take a photo.") } }
    fun cameraUnavailable() { mutable.update { it.copy(notice = "The camera could not be opened. Choose a document from files instead.") } }
    fun finishCamera(application: Application, captured: Boolean) {
        val pending = camera ?: return
        camera = null
        if (captured && repository.valid()) {
            select {
                val source = UriDocumentSelection(application, pending.first)
                object : DocumentSelection by source { override val name = "Medical document photo.jpg" }
            }
            val selection = job
            viewModelScope.launch { selection?.join(); pending.second.delete() }
        } else pending.second.delete()
        revokeCamera?.invoke(); revokeCamera = null
    }
    override fun onCleared() {
        revokeCamera?.invoke()
        camera?.second?.delete()
        super.onCleared()
    }
    companion object {
        fun factory(application: Application) = object : ViewModelProvider.Factory {
            override fun <T : ViewModel> create(modelClass: Class<T>): T {
                val monitor = DocumentSessionMonitor.get(application)
                val stamp = monitor.stamp()
                val guard = { if (stamp == null || monitor.stamp() != stamp) throw DocumentUploadException(
                    DocumentErrorType.Session, "Your patient session changed. Return and sign in again.") }
                val folder = monitor.folder(stamp ?: "signed-out")
                val repository = MedicalDocumentRepository(ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL,
                    AuthTokenStore(application), MedicalDocumentApi::class.java, PatientSession.currentKey(application),
                    { stamp != null && monitor.stamp() == stamp }), stamp, monitor::stamp,
                    DocumentFileStager(folder, guard), PrivateUploadJournal(folder, guard), DocumentPreviewDecoder::decode)
                @Suppress("UNCHECKED_CAST")
                return MedicalDocumentViewModel(repository, monitor.changes) as T
            }
        }
    }
}
