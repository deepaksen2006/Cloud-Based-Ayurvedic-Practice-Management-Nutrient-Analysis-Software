package com.example.vedaahar.doctor.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.example.vedaahar.doctor.data.*
import com.example.vedaahar.network.dto.WellnessPlanResponse
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch

data class DoctorUiState(
    val session: String? = null, val profile: DoctorProfile? = null,
    val loading: Boolean = false, val busy: Boolean = false,
    val reports: List<DoctorReportSummary> = emptyList(), val filter: String = "PENDING",
    val page: Int = 1, val hasNext: Boolean = false,
    val selected: WellnessPlanResponse? = null, val history: List<WellnessPlanResponse> = emptyList(),
    val historyPage: Int = 1, val historyHasNext: Boolean = false,
    val error: DoctorResult.Failure? = null, val notice: String? = null
)

class DoctorViewModel(private val repository: DoctorGateway) : ViewModel() {
    private val _uiState = MutableStateFlow(DoctorUiState())
    val uiState: StateFlow<DoctorUiState> = _uiState.asStateFlow()
    private var generation = 0L
    private var work: Job? = null

    private fun resetWork(): Long { generation++; work?.cancel(); return generation }
    private fun current(turn: Long, session: String?): Boolean {
        if (generation != turn) return false
        if (repository.sessionId() == session) return true
        generation++
        _uiState.value=DoctorUiState(error=DoctorResult.Failure(DoctorError.SESSION_CHANGED,"Doctor session changed. Sign in again."))
        return false
    }
    fun logout() { resetWork(); repository.logout(); _uiState.value = DoctorUiState() }

    /** Hide patient detail whenever the doctor workspace leaves the foreground. */
    fun background() {
        resetWork()
        _uiState.value = _uiState.value.copy(selected=null, history=emptyList(), reports=emptyList(), loading=false, busy=false)
    }

    fun sessionChanged() {
        if (_uiState.value.session != null && _uiState.value.session != repository.sessionId()) {
            resetWork(); _uiState.value = DoctorUiState()
        }
    }

    fun login(identifier: String, password: String) {
        val turn=resetWork(); _uiState.value=DoctorUiState(loading=true)
        work=viewModelScope.launch {
            val result=repository.login(identifier,password)
            if (turn!=generation) return@launch
            when (result) {
                is DoctorResult.Success -> {
                    _uiState.value=DoctorUiState(session=repository.sessionId(),profile=result.value)
                    refresh()
                }
                is DoctorResult.Failure -> _uiState.value=DoctorUiState(error=result)
            }
        }
    }

    fun register(request: DoctorRegistration) {
        val turn=resetWork(); _uiState.value=DoctorUiState(loading=true)
        work=viewModelScope.launch {
            val result=repository.register(request)
            if (turn!=generation) return@launch
            _uiState.value=when(result) {
                is DoctorResult.Success -> DoctorUiState(notice="Continue to sign in with these details or your existing account. Credentials require independent verification.")
                is DoctorResult.Failure -> DoctorUiState(error=result)
            }
        }
    }

    fun refresh(filter: String = _uiState.value.filter, page: Int = 1) {
        if (_uiState.value.busy) return
        val session=repository.sessionId() ?: run { sessionChanged(); return }
        val turn=resetWork()
        _uiState.value=DoctorUiState(session=session, loading=true, filter=filter, page=page)
        work=viewModelScope.launch {
            val profile=repository.profile()
            if (!current(turn,session)) return@launch
            if (profile is DoctorResult.Failure) { fail(profile); return@launch }
            val doctor=(profile as DoctorResult.Success).value
            _uiState.value=_uiState.value.copy(profile=doctor,loading=doctor.canReview)
            if (!doctor.canReview) return@launch
            val reports=repository.reports(filter,page)
            if (!current(turn,session)) return@launch
            when(reports) {
                is DoctorResult.Success -> _uiState.value=_uiState.value.copy(loading=false,reports=reports.value.results,hasNext=reports.value.next!=null)
                is DoctorResult.Failure -> fail(reports)
            }
        }
    }

    fun openReport(id: Long) {
        val session=repository.sessionId() ?: return
        if (!_uiState.value.profile.let { it?.canReview==true }) return
        val turn=resetWork()
        _uiState.value=_uiState.value.copy(loading=true,selected=null,history=emptyList(),error=null,notice=null)
        work=viewModelScope.launch {
            val result=repository.detail(id)
            if (!current(turn,session)) return@launch
            when(result) {
                is DoctorResult.Success -> {
                    _uiState.value=_uiState.value.copy(loading=false,selected=result.value)
                    loadHistory()
                }
                is DoctorResult.Failure -> fail(result)
            }
        }
    }

    fun loadHistory(page: Int = 1) {
        val selected=_uiState.value.selected ?: return
        val session=repository.sessionId() ?: return
        val turn=generation
        viewModelScope.launch {
            val result=repository.history(selected.id,page)
            if (!current(turn,session) || _uiState.value.selected?.id!=selected.id) return@launch
            when(result) {
                is DoctorResult.Success -> _uiState.value=_uiState.value.copy(history=result.value.results,historyPage=page,historyHasNext=result.value.next!=null)
                is DoctorResult.Failure -> fail(result)
            }
        }
    }

    fun updateProfile(values: Map<String, Any?>) = profileMutation { repository.update(values) }
    fun uploadCredential(bytes: ByteArray, mime: String, expectedSession: String?, expectedRevision: Int? = _uiState.value.profile?.revision) {
        if (expectedSession == null || repository.sessionId() != expectedSession || _uiState.value.session != expectedSession) return
        val revision=expectedRevision ?: return
        // Document picker resume may already be refreshing the profile. The
        // captured revision/session binds this upload; cancel that read, not the upload.
        profileMutation(allowWhileLoading=true) { repository.upload(revision,bytes,mime) }
    }
    fun submitCredentials() {
        val revision=_uiState.value.profile?.revision ?: return
        profileMutation { repository.submit(revision) }
    }
    private fun profileMutation(allowWhileLoading: Boolean = false, call: suspend () -> DoctorResult<DoctorProfile>) {
        if (_uiState.value.busy || (_uiState.value.loading && !allowWhileLoading)) return
        val session=repository.sessionId() ?: return; val turn=resetWork()
        _uiState.value=_uiState.value.copy(busy=true,loading=false,selected=null,reports=emptyList(),history=emptyList(),error=null,notice=null)
        work=viewModelScope.launch {
            val result=call()
            if (!current(turn,session)) return@launch
            when(result) {
                is DoctorResult.Success -> _uiState.value=_uiState.value.copy(profile=result.value,busy=false,notice="Profile saved. Verification and report access reflect the server's current status.")
                is DoctorResult.Failure -> fail(result)
            }
        }
    }

    fun decide(action: ReviewAction, feedback: String, comments: String, acknowledged: Boolean, revisedInstructions: String) {
        if (_uiState.value.busy || _uiState.value.loading) return
        val plan=_uiState.value.selected ?: return
        if (_uiState.value.profile?.canReview!=true) return
        val session=repository.sessionId() ?: return; val turn=resetWork()
        _uiState.value=_uiState.value.copy(busy=true,error=null,notice=null)
        work=viewModelScope.launch {
            val result=repository.decide(plan,action,feedback,comments,acknowledged,revisedInstructions)
            if (!current(turn,session)) return@launch
            when(result) {
                is DoctorResult.Success -> {
                    // Always fetch the server's current version; never optimistically approve locally.
                    val next=result.value.revision?.id ?: plan.id
                    _uiState.value=_uiState.value.copy(busy=false)
                    openReport(next)
                }
                is DoctorResult.Failure -> fail(result)
            }
        }
    }

    fun showInputError(message: String) { _uiState.value=_uiState.value.copy(error=DoctorResult.Failure(DoctorError.INPUT,message)) }
    private fun fail(error: DoctorResult.Failure) {
        val clearsSession=error.kind in setOf(DoctorError.AUTH,DoctorError.SESSION_CHANGED)
        if (clearsSession) { repository.logout(); _uiState.value=DoctorUiState(error=error); return }
        // A forbidden/stale or uncertain response must not leave actionable cached patient content.
        _uiState.value=_uiState.value.copy(loading=false,busy=false,selected=null,history=emptyList(),reports=emptyList(),error=error)
    }

    class Factory(private val repository: DoctorGateway): ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST")
        override fun <T:ViewModel> create(modelClass:Class<T>):T=DoctorViewModel(repository) as T
    }
}
