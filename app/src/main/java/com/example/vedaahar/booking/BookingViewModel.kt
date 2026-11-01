package com.example.vedaahar.booking

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.vedaahar.care.publicProfile
import com.example.vedaahar.network.dto.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import java.util.UUID

enum class BookingPage { CLOSED, HOME, SLOTS, REVIEW, RESULT, MINE, DETAIL, RECOVER }
data class BookingDoctor(val id: Long, val name: String, val hospitals: Map<Long, String>, val version: String?)
data class BookingState(
    val page: BookingPage = BookingPage.CLOSED,
    val doctor: BookingDoctor? = null, val hospitalId: Long? = null, val date: String? = null,
    val slots: List<BookingSlotDto> = emptyList(), val slotsLoading: Boolean = false,
    val slotsError: BookingError? = null, val slotPage: Int = 0, val moreSlots: Boolean = false,
    val selectedSlot: BookingSlotDto? = null,
    val appointments: List<AppointmentDto> = emptyList(), val listPage: Int = 0, val moreAppointments: Boolean = false,
    val detail: AppointmentDto? = null, val privateLoading: Boolean = false, val submitting: Boolean = false,
    val error: BookingError? = null, val notice: String? = null,
    val sessionReady: Boolean = false, val pending: Boolean = false
)

class BookingViewModel(
    private val repository: BookingRepository,
    private val pendingStore: BookingPendingStore = MemoryBookingPendingStore(),
    private val now: () -> Long = System::currentTimeMillis,
    private val uuid: () -> String = { UUID.randomUUID().toString() }
) : ViewModel() {
    private fun pending() = pendingStore.read()?.takeIf { it.ownerHash == repository.ownerHash }
    private val _state = MutableStateFlow(BookingState(sessionReady = repository.currentSession(),
        pending = repository.currentSession() && pending() != null,
        page = if (repository.currentSession() && pending() != null) BookingPage.RECOVER else BookingPage.CLOSED))
    val state = _state.asStateFlow()
    private var availabilityJob: Job? = null
    private var privateJob: Job? = null
    private var availabilityVersion = 0
    private var privateVersion = 0
    private var unsubscribe: (() -> Unit)? = null
    fun observeSession(removeListener: () -> Unit) { unsubscribe?.invoke(); unsubscribe = removeListener }
    fun sessionChanged() {
        if (!repository.currentSession()) {
            privateVersion++; privateJob?.cancel()
            _state.value = state.value.copy(appointments = emptyList(), detail = null, selectedSlot = null,
                privateLoading = false, submitting = false, sessionReady = false, pending = false, error = BookingError.AUTH,
                page = if (state.value.page in setOf(BookingPage.REVIEW, BookingPage.RESULT, BookingPage.DETAIL, BookingPage.RECOVER)) BookingPage.MINE else state.value.page)
        } else _state.value = state.value.copy(sessionReady = true, pending = pending() != null)
    }

    fun openHome() {
        if (state.value.submitting) return
        _state.value = state.value.copy(page = BookingPage.HOME, doctor = null, hospitalId = null, date = null, error = null, notice = null)
        loadSlots()
    }
    fun prepareDoctor(value: CareDoctorDto) {
        val doctor = value.publicProfile() ?: return
        val context = BookingDoctor(doctor.id, doctor.fullName, doctor.affiliations.associate { it.hospitalId to it.hospitalName }, doctor.updatedAt)
        if (context == state.value.doctor) { loadSlots(); return }
        _state.value = state.value.copy(doctor = context, hospitalId = null, date = null, selectedSlot = null, slots = emptyList(), notice = null)
        loadSlots()
    }
    fun openSlots() {
        if (state.value.submitting || state.value.doctor == null) return
        if (pending() != null) { _state.value = state.value.copy(page = BookingPage.RECOVER, pending = true); return }
        _state.value = state.value.copy(page = BookingPage.SLOTS, selectedSlot = null, error = null, notice = null)
        loadSlots()
    }
    fun hospital(id: Long?) {
        if (id != null && id !in state.value.doctor?.hospitals.orEmpty()) return
        _state.value = state.value.copy(hospitalId = id, date = null, selectedSlot = null)
        loadSlots()
    }
    fun date(value: String?) { _state.value = state.value.copy(date = value, selectedSlot = null) }
    fun selectSlot(id: Long) {
        val selected = state.value.slots.firstOrNull { it.id == id && it.validFuture(now()) } ?: return
        _state.value = state.value.copy(selectedSlot = selected)
    }
    fun review() {
        if (!repository.currentSession()) { sessionChanged(); return }
        if (pending() != null) { _state.value = state.value.copy(page = BookingPage.RECOVER, pending = true); return }
        if (state.value.selectedSlot?.validFuture(now()) != true) {
            _state.value = state.value.copy(notice = "That time has expired. Choose another slot.")
            loadSlots(); return
        }
        _state.value = state.value.copy(page = BookingPage.REVIEW, error = null, notice = null)
    }
    fun loadMoreSlots() { if (!state.value.slotsLoading && state.value.moreSlots) loadSlots(true) }
    fun loadSlots(append: Boolean = false) {
        availabilityJob?.cancel()
        val version = ++availabilityVersion
        val previous = state.value
        val doctor = previous.doctor
        val hospital = previous.hospitalId
        val page = if (append) previous.slotPage + 1 else 1
        _state.value = previous.copy(slotsLoading = true, slotsError = null,
            slots = if (append) previous.slots else emptyList(), selectedSlot = null,
            slotPage = if (append) previous.slotPage else 0, moreSlots = append && previous.moreSlots,
            date = if (append) previous.date else null)
        availabilityJob = viewModelScope.launch {
            try {
                val response = repository.slots(doctor?.id, hospital, page)
                val rows = response.results.filter { it.validFuture(now()) && (doctor == null ||
                    (it.doctorId == doctor.id && it.hospitalId in doctor.hospitals)) && (hospital == null || it.hospitalId == hospital) }
                if (version != availabilityVersion) return@launch
                _state.value = state.value.copy(slots = ((if (append) previous.slots else emptyList()) + rows).distinctBy { it.id },
                    slotsLoading = false, slotPage = page, moreSlots = response.next != null)
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (error: Exception) {
                if (version == availabilityVersion) _state.value = state.value.copy(slots = emptyList(), selectedSlot = null,
                    moreSlots = false, slotPage = 0, slotsLoading = false, slotsError = kind(error))
            }
        }
    }

    fun confirm() {
        if (state.value.submitting) return
        val existing = pending()
        if (existing == null && state.value.page != BookingPage.REVIEW) return
        if (existing == null && state.value.selectedSlot?.validFuture(now()) != true) {
            _state.value = state.value.copy(page = BookingPage.SLOTS, notice = "That time has expired. Choose another slot.")
            loadSlots(); return
        }
        if (!repository.currentSession()) { sessionChanged(); return }
        val intent = existing ?: PendingBooking(repository.ownerHash ?: return, state.value.selectedSlot!!.id, uuid())
        try { pendingStore.save(intent) } catch (_: Exception) { _state.value = state.value.copy(error = BookingError.PARSE); return }
        privateJob?.cancel()
        val version = ++privateVersion
        _state.value = state.value.copy(submitting = true, error = null, pending = true, notice = null)
        privateJob = viewModelScope.launch {
            try {
                val result = repository.request(intent.slotId, intent.key)
                if (!result.valid() || result.slotId != intent.slotId) throw BookingFailure(BookingError.PARSE)
                if (!publishPrivate(version)) return@launch
                pendingStore.clear()
                _state.value = state.value.copy(page = BookingPage.RESULT, detail = result, selectedSlot = null,
                    submitting = false, pending = false, error = null)
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (error: Exception) {
                if (version != privateVersion) return@launch
                val type = kind(error)
                if (type in setOf(BookingError.CONFLICT, BookingError.INVALID, BookingError.NOT_FOUND)) {
                    pendingStore.clear()
                    _state.value = state.value.copy(page = if (state.value.doctor == null) BookingPage.HOME else BookingPage.SLOTS,
                        submitting = false, pending = false, selectedSlot = null, notice = "That time is no longer available. Refresh and choose another slot.")
                    loadSlots()
                } else {
                    privateFailure(type)
                    if (type !in setOf(BookingError.AUTH, BookingError.FORBIDDEN)) _state.value = state.value.copy(page = BookingPage.RECOVER)
                }
            }
        }
    }

    fun openMine(append: Boolean = false) {
        if (state.value.submitting || (append && (!state.value.moreAppointments || state.value.privateLoading))) return
        privateJob?.cancel()
        val version = ++privateVersion
        val previous = state.value
        val page = if (append) previous.listPage + 1 else 1
        _state.value = previous.copy(page = BookingPage.MINE, detail = null, selectedSlot = null, error = null, notice = null,
            appointments = if (append) previous.appointments else emptyList(), privateLoading = true,
            listPage = if (append) previous.listPage else 0, moreAppointments = append && previous.moreAppointments)
        privateJob = viewModelScope.launch {
            try {
                val result = repository.appointments(page)
                if (result.results.any { !it.valid() }) throw BookingFailure(BookingError.PARSE)
                if (!publishPrivate(version)) return@launch
                _state.value = state.value.copy(privateLoading = false,
                    appointments = ((if (append) previous.appointments else emptyList()) + result.results).distinctBy { it.id },
                    listPage = page, moreAppointments = result.next != null)
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (error: Exception) { if (version == privateVersion) privateFailure(kind(error)) }
        }
    }
    fun openDetail(id: Long, notice: String? = null) {
        if (state.value.submitting) return
        retryDetailId = id
        privateJob?.cancel()
        val version = ++privateVersion
        _state.value = state.value.copy(page = BookingPage.DETAIL, detail = null, privateLoading = true, error = null, notice = notice)
        privateJob = viewModelScope.launch {
            try {
                val detail = repository.detail(id)
                if (detail.id != id || !detail.valid()) throw BookingFailure(BookingError.PARSE)
                if (publishPrivate(version)) _state.value = state.value.copy(detail = detail, privateLoading = false)
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (error: Exception) { if (version == privateVersion) privateFailure(kind(error)) }
        }
    }
    fun cancel() {
        val detail = state.value.detail ?: return
        if (!detail.canCancel(now())) {
            _state.value = state.value.copy(notice = "Cancellation is unavailable after the scheduled start or for a closed appointment.")
            return
        }
        if (state.value.submitting) return
        privateJob?.cancel()
        val version = ++privateVersion
        _state.value = state.value.copy(submitting = true, error = null, notice = null)
        privateJob = viewModelScope.launch {
            try {
                val updated = repository.cancel(detail.id, detail.revision)
                if (!updated.valid() || updated.id != detail.id || updated.status != "CANCELLED" || updated.revision != detail.revision + 1) throw BookingFailure(BookingError.PARSE)
                if (!publishPrivate(version)) return@launch
                _state.value = state.value.copy(detail = updated, submitting = false, notice = "Appointment cancelled.")
            } catch (cancelled: CancellationException) { throw cancelled }
            catch (error: Exception) {
                if (version != privateVersion) return@launch
                val type = kind(error)
                _state.value = state.value.copy(submitting = false, detail = null)
                if (type == BookingError.CONFLICT) openDetail(detail.id, "The appointment changed. Review its latest status before cancelling.")
                else { privateFailure(type); retryDetailId = detail.id }
            }
        }
    }
    private var retryDetailId: Long? = null
    fun retry() { when (state.value.page) {
        BookingPage.HOME, BookingPage.SLOTS -> loadSlots()
        BookingPage.MINE -> openMine(state.value.listPage > 0 && state.value.moreAppointments)
        BookingPage.DETAIL -> retryDetailId?.let { openDetail(it) } ?: openMine()
        BookingPage.RECOVER, BookingPage.REVIEW -> confirm()
        else -> Unit
    } }
    fun back() {
        if (state.value.submitting) return
        privateJob?.cancel(); privateVersion++
        _state.value = state.value.copy(page = when (state.value.page) {
            BookingPage.REVIEW -> BookingPage.SLOTS
            BookingPage.DETAIL, BookingPage.RESULT -> BookingPage.MINE
            else -> BookingPage.CLOSED
        }, error = null, detail = null, privateLoading = false, notice = null)
        if (state.value.page == BookingPage.MINE) openMine()
    }
    fun recover() { _state.value = state.value.copy(page = BookingPage.RECOVER, error = null) }
    fun resume() {
        sessionChanged()
        when (state.value.page) {
            BookingPage.MINE -> openMine()
            BookingPage.DETAIL -> state.value.detail?.id?.let { openDetail(it) }
            BookingPage.RESULT -> state.value.detail?.id?.let { openDetail(it) }
            BookingPage.REVIEW -> {
                _state.value = state.value.copy(page = BookingPage.SLOTS, notice = "Review refreshed availability before submitting.")
                loadSlots()
            }
            BookingPage.HOME, BookingPage.SLOTS -> loadSlots()
            else -> Unit
        }
    }
    private fun publishPrivate(version: Int): Boolean {
        if (!repository.currentSession()) { sessionChanged(); return false }
        return version == privateVersion
    }
    private fun privateFailure(type: BookingError) {
        _state.value = state.value.copy(submitting = false, privateLoading = false, error = type,
            detail = null, appointments = if (type in setOf(BookingError.AUTH, BookingError.FORBIDDEN)) emptyList() else state.value.appointments,
            sessionReady = repository.currentSession() && type !in setOf(BookingError.AUTH, BookingError.FORBIDDEN),
            pending = repository.currentSession() && pending() != null)
    }
    private fun kind(error: Exception) = (error as? BookingFailure)?.kind ?: BookingError.PARSE
    override fun onCleared() { unsubscribe?.invoke(); super.onCleared() }
}

fun bookingErrorMessage(error: BookingError): String = when (error) {
    BookingError.AUTH -> "Your session expired. Sign in again to view or request appointments."
    BookingError.FORBIDDEN -> "You do not have permission to access these appointments."
    BookingError.CONFLICT -> "This appointment or slot changed. Refresh and review the latest details."
    BookingError.UNAVAILABLE -> "Appointments are unavailable while booking is not enabled. Please try again later."
    BookingError.NOT_FOUND -> "This appointment is no longer available to your account."
    BookingError.INVALID -> "The request was rejected. Refresh the available times and try again."
    BookingError.OFFLINE -> "You appear to be offline. Check your connection and retry."
    BookingError.SERVER -> "The appointment service is unavailable. Please retry."
    BookingError.PARSE -> "The appointment response could not be read. Please retry."
}
