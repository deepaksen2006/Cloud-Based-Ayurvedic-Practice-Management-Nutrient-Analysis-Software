package com.example.vedaahar.document.upload

import android.app.Application
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

data class DocumentHistoryState(val documents: List<ServerMedicalDocument> = emptyList(), val loading: Boolean = true,
    val error: String? = null, val nextOffset: Int? = null, val sessionChanged: Boolean = false)
class MedicalDocumentHistoryViewModel(private val repository: MedicalDocumentRepository, changes: StateFlow<String?>) : ViewModel() {
    private val mutable = MutableStateFlow(DocumentHistoryState())
    val state: StateFlow<DocumentHistoryState> = mutable
    private var job: Job? = null
    private var active = false
    init { viewModelScope.launch { changes.collect {
        if (!repository.valid()) {
            job?.cancel()
            mutable.value = DocumentHistoryState(loading = false, sessionChanged = true, error = "Your patient session changed. Return and sign in again.")
        }
    } } }
    fun activate(value: Boolean) { active = value; if (!value) job?.cancel() else refresh() }
    fun refresh() = load(false)
    fun more() = load(true)
    private fun load(more: Boolean) {
        if (!active || job?.isActive == true || state.value.sessionChanged) return
        if (more && state.value.nextOffset == null) return
        job = viewModelScope.launch {
            mutable.value = mutable.value.copy(loading = true, error = null)
            try {
                val offset = if (more) state.value.nextOffset ?: return@launch else 0
                val page = repository.history(offset)
                repository.guard()
                mutable.value = DocumentHistoryState((if (more) state.value.documents + page.results else page.results).distinctBy { it.id },
                    loading = false, nextOffset = page.nextOffset)
            } catch (cancelled: CancellationException) { throw cancelled }
              catch (error: Exception) {
                if (!repository.valid()) mutable.value = DocumentHistoryState(loading = false, sessionChanged = true, error = "Patient session changed.")
                else mutable.value = DocumentHistoryState(loading = false, error = (error as? DocumentUploadException)?.message ?: "Document history is unavailable.")
            }
        }
    }
    companion object {
        fun factory(app: Application) = object : ViewModelProvider.Factory {
            override fun <T : ViewModel> create(modelClass: Class<T>): T {
                @Suppress("UNCHECKED_CAST")
                return MedicalDocumentHistoryViewModel(documentRepository(app), DocumentSessionMonitor.get(app).changes) as T
            }
        }
    }
}
