package com.example.vedaahar.document.upload

import android.app.Application
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.ApiClient
import com.example.vedaahar.network.AuthTokenStore
import com.example.vedaahar.network.PatientSession
import com.google.gson.JsonElement
import com.google.gson.JsonObject
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import java.util.UUID

data class OCRDisplay(val fields: List<Pair<String, String>>, val labs: List<List<Pair<String, String>>>,
    val sections: List<Pair<String, String>>, val rawText: String, val warnings: List<String>)

/** Display source strings only. No ranges/units/dates/profile defaults are inferred. */
fun medicalText(value: JsonElement?): String? = value?.takeIf { it.isJsonPrimitive && it.asJsonPrimitive.isString }
    ?.asString?.takeIf { it.isNotBlank() }
fun ocrDisplay(document: ServerMedicalDocument): OCRDisplay {
    val data = document.extraction?.takeIf { it.isJsonObject }?.asJsonObject
    fun objectAt(key: String) = data?.get(key)?.takeIf { it.isJsonObject }?.asJsonObject
    val fieldLabels = linkedMapOf("patient_name" to "Patient name in document", "hospital_name" to "Hospital / laboratory",
        "doctor_name" to "Doctor", "report_date" to "Report date", "document_date" to "Document date",
        "sample_collection_date" to "Sample collection date", "order_date" to "Order date",
        "admission_date" to "Admission date", "discharge_date" to "Discharge date",
        "report_id" to "Report ID", "lab_id" to "Lab ID")
    val fields = fieldLabels.mapNotNull { (key, label) -> medicalText(objectAt("fields")?.get(key))?.let { label to it } }
    val labLabels = linkedMapOf("test_name" to "Test", "result" to "Reported result", "unit" to "Unit",
        "reference_range" to "Reported reference range", "reported_flag" to "Reported flag", "status" to "Source status")
    val labs = data?.get("lab_results")?.takeIf { it.isJsonArray }?.asJsonArray?.take(100)?.mapNotNull { row ->
        if (!row.isJsonObject) null else labLabels.mapNotNull { (key, label) -> medicalText(row.asJsonObject.get(key))?.let { label to it } }
    }.orEmpty()
    val sections = listOf("medications" to "Medications quoted from source", "clinical_information" to "Clinical information quoted from source",
        "vitals" to "Vitals quoted from source", "diagnostic_reports" to "Diagnostic reports quoted from source").mapNotNull { (key, label) ->
        data?.get(key)?.takeIf { !it.isJsonNull && (it.isJsonObject && it.asJsonObject.size() > 0 || it.isJsonArray && it.asJsonArray.size() > 0) }
            ?.let { label to it.toString().take(12000) }
    }
    return OCRDisplay(fields, labs, sections, medicalText(data?.get("raw_text")).orEmpty(),
        document.warnings.orEmpty().filter { it.isNotBlank() }.take(200))
}

data class DocumentResultsState(val document: ServerMedicalDocument? = null, val loading: Boolean = true,
                                val error: String? = null, val sessionChanged: Boolean = false,
                                val original: DocumentPreview? = null, val originalLoading: Boolean = false)

class MedicalDocumentResultsViewModel(private val repository: MedicalDocumentRepository,
    changes: StateFlow<String?>, private val id: String) : ViewModel() {
    private val mutable = MutableStateFlow(DocumentResultsState())
    val state: StateFlow<DocumentResultsState> = mutable
    private var job: Job? = null
    private var originalJob: Job? = null
    private var active = false
    init {
        viewModelScope.launch { changes.collect {
            if (!repository.valid()) {
                job?.cancel()
                originalJob?.cancel()
                mutable.value = DocumentResultsState(loading = false, error = "Your patient session changed. Return and sign in again.", sessionChanged = true)
            }
        } }
    }
    fun activate(value: Boolean) {
        active = value
        if (!value) {
            job?.cancel(); originalJob?.cancel()
            mutable.value = mutable.value.copy(originalLoading = false)
        } else refresh()
    }
    fun refresh() {
        if (!active || job?.isActive == true || state.value.sessionChanged) return
        job = viewModelScope.launch {
            try {
                require(UUID.fromString(id).toString() == id)
                repeat(180) {
                    repository.guard()
                    val document = repository.detail(id)
                    repository.guard()
                    mutable.value = mutable.value.copy(document = document, loading = false, error = null)
                    if (!active || document.status !in setOf("queued", "processing")) return@launch
                    delay(2000)
                }
                mutable.value = mutable.value.copy(error = "Automatic checks paused. Tap Refresh status.")
            } catch (cancelled: CancellationException) { throw cancelled }
              catch (error: Exception) {
                if (!repository.valid()) mutable.value = DocumentResultsState(loading = false, sessionChanged = true,
                    error = "Your patient session changed. Return and sign in again.")
                else if ((error as? DocumentUploadException)?.type in setOf(DocumentErrorType.NotFound, DocumentErrorType.Deleted, DocumentErrorType.Authentication)) {
                    mutable.value = DocumentResultsState(loading = false, error = "This document is unavailable for this patient.")
                } else mutable.value = mutable.value.copy(loading = false,
                    error = (error as? DocumentUploadException)?.message ?: "This document is unavailable for this patient.")
            }
        }
    }
    fun openOriginal() {
        if (!active || originalJob?.isActive == true || state.value.sessionChanged) return
        originalJob = viewModelScope.launch {
            mutable.value = mutable.value.copy(originalLoading = true, error = null)
            try {
                val preview = repository.originalPreview(id)
                repository.guard()
                mutable.value = mutable.value.copy(original = preview, originalLoading = false)
            } catch (cancelled: CancellationException) { throw cancelled }
              catch (_: Exception) {
                if (!repository.valid()) mutable.value = DocumentResultsState(loading = false, sessionChanged = true, error = "Patient session changed.")
                else mutable.value = mutable.value.copy(originalLoading = false, error = "The original could not be opened. Try again.")
            }
        }
    }
    companion object {
        fun factory(app: Application, id: String) = object : ViewModelProvider.Factory {
            override fun <T : ViewModel> create(modelClass: Class<T>): T {
                val monitor = DocumentSessionMonitor.get(app)
                @Suppress("UNCHECKED_CAST")
                return MedicalDocumentResultsViewModel(documentRepository(app), monitor.changes, id) as T
            }
        }
    }
}

fun documentRepository(app: Application): MedicalDocumentRepository {
    val monitor = DocumentSessionMonitor.get(app)
    val captured = monitor.stamp()
    val guard = { if (captured == null || monitor.stamp() != captured) throw DocumentUploadException(DocumentErrorType.Session, "Patient session changed.") }
    val folder = monitor.folder(captured ?: "signed-out")
    val api = ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL, AuthTokenStore(app),
        MedicalDocumentApi::class.java, PatientSession.currentKey(app), { captured != null && monitor.stamp() == captured })
    return MedicalDocumentRepository(api, captured, monitor::stamp, DocumentFileStager(folder, guard),
        PrivateUploadJournal(folder, guard), DocumentPreviewDecoder::decode)
}
