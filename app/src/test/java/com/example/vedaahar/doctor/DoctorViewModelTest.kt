package com.example.vedaahar.doctor

import com.example.vedaahar.doctor.data.*
import com.example.vedaahar.doctor.viewmodel.DoctorViewModel
import com.example.vedaahar.network.dto.WellnessPlanResponse
import kotlinx.coroutines.*
import kotlinx.coroutines.test.*
import org.junit.*
import org.junit.Assert.*

@OptIn(ExperimentalCoroutinesApi::class)
class DoctorViewModelTest {
    @Before fun setup() {Dispatchers.setMain(UnconfinedTestDispatcher())}
    @After fun cleanup() {Dispatchers.resetMain()}

    @Test fun pendingRejectedSuspendedAndInactiveProfilesNeverLoadPatientQueue()=runTest {
        for(status in listOf("DRAFT","PENDING","REJECTED","SUSPENDED")) {
            val gateway=DoctorFake();gateway.doctor=doctorProfile(status);val model=DoctorViewModel(gateway)
            model.refresh();assertEquals(status,model.uiState.value.profile?.verificationStatus)
            assertEquals(0,gateway.reportCalls);assertTrue(model.uiState.value.reports.isEmpty())
        }
        val gateway=DoctorFake();gateway.doctor=doctorProfile().copy(isActive=false)
        DoctorViewModel(gateway).refresh();assertEquals(0,gateway.reportCalls)
    }

    @Test fun verifiedProfileLoadsRealQueueAndEmptyState()=runTest {
        val gateway=DoctorFake();val model=DoctorViewModel(gateway)
        model.refresh();assertEquals(1,model.uiState.value.reports.size);assertFalse(model.uiState.value.loading)
        gateway.rows=emptyList();model.refresh("APPROVED")
        assertTrue(model.uiState.value.reports.isEmpty());assertEquals("APPROVED",model.uiState.value.filter)
    }

    @Test fun revokedVerificationClearsPreviouslyVisiblePatientData()=runTest {
        val gateway=DoctorFake();val model=DoctorViewModel(gateway)
        model.refresh();model.openReport(42);assertNotNull(model.uiState.value.selected)
        gateway.doctor=doctorProfile("SUSPENDED");model.refresh()
        assertNull(model.uiState.value.selected);assertTrue(model.uiState.value.reports.isEmpty());assertTrue(model.uiState.value.history.isEmpty())
    }

    @Test fun conflictNeverLeavesAnActionableStaleReportOrAutoRetries()=runTest {
        val gateway=DoctorFake();gateway.decision={DoctorResult.Failure(DoctorError.CONFLICT,"Version changed")}
        val model=DoctorViewModel(gateway);model.refresh();model.openReport(42)
        model.decide(ReviewAction.APPROVE,"","comment",true,"")
        assertEquals(1,gateway.decisionCalls);assertNull(model.uiState.value.selected)
        assertEquals(DoctorError.CONFLICT,model.uiState.value.error?.kind)
    }

    @Test fun repeatedDecisionTapIsSingleFlightAndSuccessRefetchesServerState()=runTest {
        val gate=CompletableDeferred<Unit>();val gateway=DoctorFake()
        gateway.decision={gate.await();gateway.plan=doctorPlan().copy(doctorStatus="APPROVED");DoctorResult.Success(DoctorDecisionResponse(null,null))}
        val model=DoctorViewModel(gateway);model.refresh();model.openReport(42)
        repeat(2){model.decide(ReviewAction.APPROVE,"","",true,"")}
        assertEquals(1,gateway.decisionCalls);assertEquals("PENDING",model.uiState.value.selected?.doctorStatus)
        gate.complete(Unit);assertEquals("APPROVED",model.uiState.value.selected?.doctorStatus)
    }

    @Test fun logoutAndRoleSwitchEraseDetailsAndLateResults()=runTest {
        val gate=CompletableDeferred<Unit>();val gateway=DoctorFake();val model=DoctorViewModel(gateway)
        model.refresh();gateway.detailCall={withContext(NonCancellable){gate.await()};DoctorResult.Success(doctorPlan())}
        model.openReport(42);model.logout();gateway.session="doctor-two@new-login";gate.complete(Unit)
        assertNull(model.uiState.value.session);assertNull(model.uiState.value.selected);assertTrue(model.uiState.value.reports.isEmpty())
    }

    @Test fun backgroundHidesClinicalDataAndRequiresRefresh()=runTest {
        val gateway=DoctorFake();val model=DoctorViewModel(gateway);model.refresh();model.openReport(42)
        model.background();assertNull(model.uiState.value.selected);assertTrue(model.uiState.value.reports.isEmpty())
        assertEquals(gateway.session,model.uiState.value.session)
        model.refresh();assertEquals(1,model.uiState.value.reports.size)
    }

    @Test fun refreshOutageIsVisibleAndDoesNotPretendDoctorHasLoggedOut()=runTest {
        val gateway=DoctorFake();val model=DoctorViewModel(gateway);model.refresh()
        gateway.profileCall={DoctorResult.Failure(DoctorError.NETWORK,"Offline")};model.refresh()
        assertEquals(DoctorError.NETWORK,model.uiState.value.error?.kind);assertNotNull(gateway.session)
        assertTrue(model.uiState.value.reports.isEmpty())
    }

    @Test fun tokenInvalidationCannotLeaveLoadingOrPatientDetailsBehind()=runTest {
        val gateway=DoctorFake();val model=DoctorViewModel(gateway);model.refresh()
        gateway.profileCall={gateway.session=null;DoctorResult.Failure(DoctorError.SESSION_CHANGED,"Expired")}
        model.refresh();assertFalse(model.uiState.value.loading);assertNull(model.uiState.value.session)
        assertTrue(model.uiState.value.reports.isEmpty())
    }

    @Test fun credentialPickerResultCannotAttachToAnotherDoctorSession()=runTest {
        val gateway=DoctorFake();val model=DoctorViewModel(gateway);model.refresh()
        val picked=gateway.session;gateway.session="second-doctor@epoch";model.sessionChanged()
        model.uploadCredential(byteArrayOf(1),"application/pdf",picked)
        assertEquals(0,gateway.uploadCalls)
    }

    @Test fun validNumberAndSuccessfulRegistrationDoNotCreateVerifiedUiState()=runTest {
        val gateway=DoctorFake();gateway.session=null;val model=DoctorViewModel(gateway)
        model.register(DoctorRegistration("Synthetic","9000000000","d@example.invalid","synthetic","TEST-123","Council","IN",listOf("BAMS"),"Ayurveda",2,"Clinic","0"))
        assertNull(model.uiState.value.profile);assertNull(model.uiState.value.session);assertTrue(model.uiState.value.notice!!.contains("independent verification"))
    }

    @Test fun pickerReturnDuringResumeRefreshUploadsCapturedRevisionInsteadOfDroppingIt()=runTest {
        val gateway=DoctorFake();val model=DoctorViewModel(gateway);model.refresh()
        val session=model.uiState.value.session;val revision=model.uiState.value.profile!!.revision
        val gate=CompletableDeferred<Unit>();gateway.profileCall={gate.await();DoctorResult.Success(gateway.doctor)}
        model.background();model.refresh();assertTrue(model.uiState.value.loading)
        model.uploadCredential(byteArrayOf(1),"application/pdf",session,revision)
        assertEquals(1,gateway.uploadCalls);assertFalse(model.uiState.value.busy);assertFalse(model.uiState.value.loading)
        gate.complete(Unit)
    }

    @Test fun resumeRefreshCannotCancelAnUploadAlreadyInFlight()=runTest {
        val gateway=DoctorFake();val gate=CompletableDeferred<Unit>();gateway.uploadCall={gate.await();DoctorResult.Success(gateway.doctor)}
        val model=DoctorViewModel(gateway);model.refresh()
        model.uploadCredential(byteArrayOf(1),"application/pdf",model.uiState.value.session,3)
        assertTrue(model.uiState.value.busy);model.refresh();assertTrue(model.uiState.value.busy)
        gate.complete(Unit);assertFalse(model.uiState.value.busy);assertEquals(1,gateway.uploadCalls)
    }
}

private class DoctorFake:DoctorGateway {
    var session:String?="doctor-one@epoch";var doctor=doctorProfile();var plan=doctorPlan()
    var rows=listOf(DoctorReportSummary(42,2,"Synthetic patient","PENDING",null,true,true))
    var reportCalls=0;var decisionCalls=0;var uploadCalls=0
    var profileCall:suspend ()->DoctorResult<DoctorProfile> = {DoctorResult.Success(doctor)}
    var detailCall:suspend ()->DoctorResult<WellnessPlanResponse> = {DoctorResult.Success(plan)}
    var decision:suspend ()->DoctorResult<DoctorDecisionResponse> = {DoctorResult.Success(DoctorDecisionResponse(null,null))}
    var uploadCall:suspend ()->DoctorResult<DoctorProfile> = {DoctorResult.Success(doctor)}
    override fun sessionId()=session
    override fun logout(){session=null}
    override suspend fun login(identifier:String,password:String):DoctorResult<DoctorProfile>{session="doctor-one@new";return profileCall()}
    override suspend fun register(request:DoctorRegistration)=DoctorResult.Success(DoctorRegistrationResponse("Created",doctorProfile("DRAFT")))
    override suspend fun profile()=profileCall()
    override suspend fun update(values:Map<String,Any?>)=DoctorResult.Success(doctor)
    override suspend fun upload(revision:Int,bytes:ByteArray,mime:String):DoctorResult<DoctorProfile>{uploadCalls++;return uploadCall()}
    override suspend fun submit(revision:Int)=DoctorResult.Success(doctorProfile("PENDING"))
    override suspend fun reports(status:String,page:Int):DoctorResult<DoctorPage<DoctorReportSummary>> {reportCalls++;return DoctorResult.Success(DoctorPage(rows.size,null,null,rows))}
    override suspend fun detail(id:Long)=detailCall()
    override suspend fun history(id:Long,page:Int)=DoctorResult.Success(DoctorPage(1,null,null,listOf(plan)))
    override suspend fun decide(plan:WellnessPlanResponse,action:ReviewAction,feedback:String,comments:String,acknowledged:Boolean,revisedInstructions:String):DoctorResult<DoctorDecisionResponse>{decisionCalls++;return decision()}
}
