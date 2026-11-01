package com.example.vedaahar.booking

import com.example.vedaahar.network.*
import com.example.vedaahar.network.dto.*
import kotlinx.coroutines.*
import kotlinx.coroutines.test.*
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.*
import org.junit.Assert.*
import retrofit2.Response
import java.text.SimpleDateFormat
import java.util.*

@OptIn(ExperimentalCoroutinesApi::class)
class BookingViewModelTest {
    private val api = BookingFake()
    private var owner: String? = "fixture-account-one"
    private var clock = 1_800_000_000_000L
    private val store = MemoryBookingPendingStore()
    @Before fun setup() { Dispatchers.setMain(UnconfinedTestDispatcher()) }
    @After fun cleanup() { Dispatchers.resetMain() }
    private fun model(ownerBinding: String? = owner) = BookingViewModel(BookingRepository(api, api, ownerBinding, { owner }), store, { clock })
    private fun slot(id: Long = 7) = BookingSlotDto(id, 41, "Isolated doctor", 51, "Isolated hospital",
        iso(clock + 86400000), iso(clock + 88200000), "Asia/Kolkata", 1)
    private fun appointment(id: Long = 101, status: String = "REQUESTED", revision: Int = 1) = AppointmentDto(id, 7, 41,
        "Isolated doctor", 51, "Isolated hospital", slot().startsAt, slot().endsAt, "Asia/Kolkata", status, revision)
    private fun doctor() = CareDoctorDto(41, "Isolated doctor", listOf("Fixture qualification"), "Fixture specialty", "TEST-41",
        "Fixture council", 2, "", "VERIFIED", "version-one",
        listOf(CareAffiliationDto(1, 51, "Isolated hospital", "Fixture city", "IN_PERSON", "0", "VERIFIED")), "2026-10-28T00:00:00Z")
    private fun prepare(model: BookingViewModel) {
        api.available = { _, _, _ -> Response.success(page(listOf(slot()))) }
        model.prepareDoctor(doctor()); model.openSlots(); model.selectSlot(7); model.review()
    }

    @Test fun onlyCurrentVerifiedDoctorAffiliationAndValidFutureSlotsAreOffered() {
        api.available = { _, _, _ -> Response.success(page(listOf(slot(),slot(8).copy(doctorId=99),slot(9).copy(hospitalId=99),
            slot(10).copy(capacity=2),slot(11).copy(timeZone="Invalid/Zone"),slot(12).copy(startsAt=iso(clock-1))))) }
        val model=model();model.prepareDoctor(doctor())
        assertEquals(listOf(7L),model.state.value.slots.map { it.id })
        val before=api.availabilityCalls.size
        model.prepareDoctor(doctor().copy(verificationStatus="DRAFT"))
        assertEquals(before,api.availabilityCalls.size)
    }

    @Test fun loadingEmptyOfflineUnavailableAndServerErrorsHaveSafeDistinctStates() {
        val gate=CompletableDeferred<Unit>()
        api.available={_,_,_->gate.await();Response.success(page(emptyList()))}
        val model=model();model.openHome();assertTrue(model.state.value.slotsLoading)
        gate.complete(Unit);assertFalse(model.state.value.slotsLoading);assertNull(model.state.value.slotsError)
        for ((code,type) in listOf(503 to BookingError.UNAVAILABLE,500 to BookingError.SERVER,403 to BookingError.FORBIDDEN)) {
            api.available={_,_,_->Response.error(code,"secret".toResponseBody())};model.loadSlots();assertEquals(type,model.state.value.slotsError)
        }
        api.available={_,_,_->throw java.io.IOException("private URL")};model.loadSlots()
        assertEquals(BookingError.OFFLINE,model.state.value.slotsError)
    }

    @Test fun duplicateTapsSendOneRequestAndRequestedDoesNotBecomeConfirmed() {
        val model=model();prepare(model)
        val gate=CompletableDeferred<Unit>()
        api.booking={gate.await();Response.success(appointment())}
        model.confirm();model.confirm()
        assertEquals(1,api.requestBodies.size);assertTrue(model.state.value.submitting)
        gate.complete(Unit)
        assertEquals(BookingPage.RESULT,model.state.value.page)
        assertEquals("REQUESTED",model.state.value.detail!!.status)
        assertNull(store.read())
    }

    @Test fun uncertainNetworkOutcomeSurvivesRecreationAndRetriesExactOriginalKey() {
        val first=model();prepare(first)
        api.booking={throw java.io.IOException("request may have committed")}
        first.confirm()
        val pending=store.read()!!
        assertEquals(BookingPage.RECOVER,first.state.value.page)
        val restored=model()
        assertEquals(BookingPage.RECOVER,restored.state.value.page)
        api.booking={Response.success(appointment())};restored.confirm()
        assertEquals(listOf(pending.key,pending.key),api.requestBodies.map { it.idempotencyKey })
        assertEquals(listOf(7L,7L),api.requestBodies.map { it.slotId })
        assertNull(store.read())
    }

    @Test fun pendingIntentCannotBeReplacedBySelectingAnotherSlot() {
        val model=model();prepare(model);api.booking={throw java.io.IOException()};model.confirm()
        val pending=store.read()
        model.openSlots()
        assertEquals(BookingPage.RECOVER,model.state.value.page)
        assertEquals(pending,store.read())
    }

    @Test fun conflictClearsIntentAndReloadsAvailabilityWithoutResubmission() {
        val model=model();prepare(model)
        api.booking={Response.error(409,"slot lost".toResponseBody())}
        api.available={_,_,_->Response.success(page(emptyList()))}
        model.confirm()
        assertNull(store.read());assertTrue(model.state.value.slots.isEmpty())
        assertEquals(BookingPage.SLOTS,model.state.value.page)
        assertTrue(model.state.value.notice!!.contains("no longer available"))
        assertEquals(1,api.requestBodies.size)
    }

    @Test fun locallyExpiredSelectionDoesNotSubmit() {
        val model=model();prepare(model)
        clock+=172800000
        model.confirm()
        assertTrue(api.requestBodies.isEmpty())
        assertEquals(BookingPage.SLOTS,model.state.value.page)
        assertTrue(model.state.value.notice!!.contains("expired"))
    }

    @Test fun sessionSwitchDropsLatePrivateResponseAndDoesNotFetchForNewAccount() = runTest {
        val model=model()
        val gate=CompletableDeferred<Unit>()
        api.list={withContext(NonCancellable){gate.await()};Response.success(page(listOf(appointment())))}
        model.openMine();owner="fixture-account-two";model.sessionChanged();gate.complete(Unit);runCurrent()
        assertTrue(model.state.value.appointments.isEmpty());assertNull(model.state.value.detail)
        model.openMine();assertEquals(1,api.listCalls)
        assertEquals(BookingError.AUTH,model.state.value.error)
    }

    @Test fun authAndPermissionFailuresClearLoadedPrivateRowsAndNeverUseDemoFallback() {
        val model=model();api.list={Response.success(page(listOf(appointment())))};model.openMine()
        assertEquals(1,model.state.value.appointments.size)
        for ((code,type) in listOf(401 to BookingError.AUTH,403 to BookingError.FORBIDDEN)) {
            api.list={Response.error(code,"private diagnostic".toResponseBody())};model.openMine()
            assertTrue(model.state.value.appointments.isEmpty());assertEquals(type,model.state.value.error)
        }
    }

    @Test fun otherAccountsPendingMetadataIsNotRestored() {
        val first=model();prepare(first);api.booking={throw java.io.IOException()};first.confirm()
        owner="fixture-account-two"
        val second=model()
        assertFalse(second.state.value.pending);assertEquals(BookingPage.CLOSED,second.state.value.page)
        assertNotNull(store.read())
    }

    @Test fun cancellationUsesFreshDetailRevisionAndConflictsRefreshWithoutAutoRetry() {
        val model=model();api.detail={Response.success(appointment(status="CONFIRMED",revision=4))};model.openDetail(101)
        api.cancellation={Response.error(409,"changed".toResponseBody())}
        api.detail={Response.success(appointment(status="CANCELLED",revision=5))}
        model.cancel()
        assertEquals(4,api.cancelBodies.single().expectedRevision)
        assertEquals("PATIENT_REQUEST",api.cancelBodies.single().reason)
        assertEquals("CANCELLED",model.state.value.detail!!.status)
        assertTrue(model.state.value.notice!!.contains("changed"))
        assertEquals(1,api.cancelBodies.size)
    }

    @Test fun cancelTimeoutClearsStaleDetailsAndRetryOnlyReloadsBeforeAnyFurtherMutation() {
        val model=model();api.detail={Response.success(appointment())};model.openDetail(101)
        api.cancellation={throw java.io.IOException()};model.cancel()
        assertNull(model.state.value.detail)
        api.detail={Response.success(appointment(status="CANCELLED",revision=2))};model.retry()
        assertEquals("CANCELLED",model.state.value.detail!!.status)
        assertEquals(1,api.cancelBodies.size)
    }

    @Test fun successfulCancellationAndDeadlineAreDrivenByBackendAndClock() {
        val model=model();api.detail={Response.success(appointment())};model.openDetail(101)
        api.cancellation={Response.success(appointment(status="CANCELLED",revision=2))};model.cancel()
        assertEquals("Appointment cancelled.",model.state.value.notice)
        assertFalse(model.state.value.detail!!.canCancel(clock))
        clock+=172800000;model.cancel();assertEquals(1,api.cancelBodies.size)
    }

    @Test fun paginationRetriesFailedPageAndNeverFollowsExternalNextUrl() {
        val model=model()
        api.list={Response.success(page(listOf(appointment()),"https://untrusted.test/next"))};model.openMine()
        api.list={throw java.io.IOException()};model.openMine(true)
        assertEquals(1,model.state.value.listPage)
        api.list={Response.success(page(listOf(appointment(),appointment(id=102))))};model.retry()
        assertEquals(listOf(1,2,2),api.listPages)
        assertEquals(2,model.state.value.appointments.size)
        assertFalse(model.state.value.moreAppointments)
    }

    @Test fun failedFullRefreshRetriesFirstPageAndMismatchedDetailIsRejected() {
        val model=model();api.list={Response.success(page(listOf(appointment()),"next"))};model.openMine()
        api.list={throw java.io.IOException()};model.openMine()
        api.list={Response.success(page(emptyList()))};model.retry()
        assertEquals(listOf(1,1,1),api.listPages)
        api.detail={Response.success(appointment(id=999))};model.openDetail(101)
        assertNull(model.state.value.detail);assertEquals(BookingError.PARSE,model.state.value.error)
    }

    @Test fun noPrivateRequestIsMadeWithoutAnOwnedSession() {
        owner=null;val model=model();model.openMine()
        assertEquals(0,api.listCalls);assertEquals(BookingError.AUTH,model.state.value.error)
    }

    @Test fun timestampsSupportMicrosecondsOffsetsAndRejectNaiveOrInvalidValues() {
        assertEquals(BookingTime.millis("2026-11-01T05:30:00Z"),BookingTime.millis("2026-11-01T01:30:00-04:00"))
        assertEquals(123L,BookingTime.millis("2026-11-01T05:30:00.123456Z")!!-BookingTime.millis("2026-11-01T05:30:00Z")!!)
        for (value in listOf("2026-11-01T05:30:00","bad","2026-02-30T00:00:00Z")) assertNull(BookingTime.millis(value))
        assertFalse(BookingTime.validZone("Invalid/Zone"))
    }

    @Test fun failedAvailabilityAppendCannotLeaveBookableStaleRows() {
        val model=model()
        api.available={_,_,_->Response.success(page(listOf(slot()),"next"))}
        model.prepareDoctor(doctor());assertEquals(1,model.state.value.slots.size)
        api.available={_,_,_->Response.error(503,"disabled".toResponseBody())}
        model.loadMoreSlots()
        assertTrue(model.state.value.slots.isEmpty());assertNull(model.state.value.selectedSlot)
        assertFalse(model.state.value.moreSlots)
    }

    @Test fun resumingUnsubmittedReviewRequiresFreshAvailabilitySelection() {
        val model=model();prepare(model)
        api.available={_,_,_->Response.success(page(emptyList()))};model.resume()
        assertEquals(BookingPage.SLOTS,model.state.value.page)
        assertTrue(model.state.value.slots.isEmpty());assertNull(model.state.value.selectedSlot)
        model.confirm();assertTrue(api.requestBodies.isEmpty())
    }

    private fun iso(value: Long)=SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX",Locale.US).apply { timeZone=TimeZone.getTimeZone("UTC") }.format(Date(value))
    private fun <T> page(rows: List<T>, next: String?=null)=CarePage(rows.size,next,null,rows)
}

private class BookingFake : BookingAvailabilityApi, BookingPatientApi {
    val availabilityCalls=mutableListOf<Triple<Long?,Long?,Int>>()
    var available: suspend (Long?,Long?,Int) -> Response<CarePage<BookingSlotDto>> = {_,_,_->Response.success(CarePage(0,null,null,emptyList()))}
    var booking: suspend () -> Response<AppointmentDto> = {error("Not configured")}
    var list: suspend () -> Response<CarePage<AppointmentDto>> = {Response.success(CarePage(0,null,null,emptyList()))}
    var detail: suspend () -> Response<AppointmentDto> = {error("Not configured")}
    var cancellation: suspend () -> Response<AppointmentDto> = {error("Not configured")}
    val requestBodies=mutableListOf<AppointmentRequestDto>()
    val cancelBodies=mutableListOf<AppointmentCancelDto>()
    val listPages=mutableListOf<Int>()
    var listCalls=0
    override suspend fun slots(doctorId:Long?,hospitalId:Long?,page:Int,pageSize:Int):Response<CarePage<BookingSlotDto>> {
        availabilityCalls+=Triple(doctorId,hospitalId,page);return available(doctorId,hospitalId,page)
    }
    override suspend fun request(body:AppointmentRequestDto):Response<AppointmentDto> {requestBodies+=body;return booking()}
    override suspend fun appointments(page:Int,pageSize:Int):Response<CarePage<AppointmentDto>> {listCalls++;listPages+=page;return list()}
    override suspend fun appointment(id:Long)=detail()
    override suspend fun cancel(id:Long,body:AppointmentCancelDto):Response<AppointmentDto> {cancelBodies+=body;return cancellation()}
}
