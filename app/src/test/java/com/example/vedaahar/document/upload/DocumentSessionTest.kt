package com.example.vedaahar.document.upload

import androidx.lifecycle.ViewModelStore
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.test.*
import org.junit.*
import org.junit.Assert.*
import org.junit.rules.TemporaryFolder
import retrofit2.Response

@OptIn(ExperimentalCoroutinesApi::class)
class DocumentSessionTest {
    @get:Rule val temp = TemporaryFolder()
    private val dispatcher = StandardTestDispatcher()
    private val sessions = MutableStateFlow<String?>("patient-a|epoch-1")
    private val api = FakeDocumentApi()
    private val journal = MemoryJournal()
    private val store = ViewModelStore()
    @Before fun setup() { Dispatchers.setMain(dispatcher) }
    @After fun cleanup() { store.clear(); Dispatchers.resetMain() }
    private fun model(): MedicalDocumentViewModel {
        val repo = MedicalDocumentRepository(api, sessions.value, { sessions.value }, DocumentFileStager(temp.root) {},
            journal, { _, _ -> DocumentPreview(null, 1, "Synthetic preview") }, dispatcher)
        return MedicalDocumentViewModel(repo, sessions, 2000, dispatcher).also { store.put("document", it) }
    }
    @Test fun pollingStopsInactiveAndResumesByPersistedIdWithoutDuplicateUpload() = runTest(dispatcher) {
        val model = model(); val queued = document("queued")
        api.onUpload = { Response.success(202, queued) }
        api.onDetail = { Response.success(queued) }
        model.setActive(true); runCurrent(); model.select { source() }; runCurrent(); model.upload(); runCurrent()
        assertEquals(UploadStage.Queued, model.state.value.stage)
        advanceTimeBy(2001); runCurrent(); assertEquals(1, api.details)
        model.setActive(false); advanceTimeBy(10000); runCurrent(); assertEquals(1, api.details)
        model.setActive(true); runCurrent(); assertEquals(2, api.details)
        assertEquals(1, api.keys.size)
        model.setActive(false)
    }
    @Test fun terminalStateStopsPolling() = runTest(dispatcher) {
        val model = model(); model.setActive(true); runCurrent(); model.select { source() }; runCurrent()
        model.upload(); runCurrent()
        assertEquals(UploadStage.CompletedWithWarnings, model.state.value.stage)
        advanceTimeBy(100000); runCurrent(); assertEquals(0, api.details)
    }
    @Test fun sessionSwitchClearsPreviewAndRejectsOldCallback() = runTest(dispatcher) {
        val model = model(); val gate = CompletableDeferred<Response<ServerMedicalDocument>>()
        api.onUpload = { withContext(NonCancellable) { gate.await() } }
        model.setActive(true); runCurrent(); model.select { source() }; runCurrent(); model.upload(); runCurrent()
        sessions.value = "patient-b|epoch-1"; runCurrent()
        assertEquals(UploadStage.SessionExpired, model.state.value.stage)
        assertNull(model.state.value.preview); assertNull(model.state.value.operation)
        gate.complete(Response.success(202, document())); runCurrent()
        assertEquals(UploadStage.SessionExpired, model.state.value.stage)
        assertNull(model.state.value.document)
    }
    @Test fun samePatientLogoutReloginEpochInvalidatesOldUpload() = runTest(dispatcher) {
        val model = model(); model.setActive(true); runCurrent(); model.select { source() }; runCurrent()
        sessions.value = null; runCurrent(); sessions.value = "patient-a|epoch-2"; runCurrent()
        model.upload(); runCurrent()
        assertEquals(UploadStage.SessionExpired, model.state.value.stage)
        assertEquals(0, api.keys.size)
    }
    @Test fun failedAcknowledgmentAutomaticallyResolvesOnceWithoutRepeatingPost() = runTest(dispatcher) {
        val model = model(); val acknowledged = document()
        api.onUpload = { throw java.io.IOException("lost response") }
        api.onResolve = { Response.success(acknowledged) }
        model.setActive(true); runCurrent(); model.select { source() }; runCurrent(); model.upload(); runCurrent()
        assertEquals(UploadStage.CompletedWithWarnings, model.state.value.stage)
        assertEquals(1, api.keys.size); assertEquals(1, api.resolves)
    }
    @Test fun navigatingDuringUploadRetainsUnknownOutcomeAndRecoveryKey() = runTest(dispatcher) {
        val model = model(); val gate = CompletableDeferred<Response<ServerMedicalDocument>>()
        api.onUpload = { gate.await() }
        model.setActive(true); runCurrent(); model.select { source() }; runCurrent(); model.upload(); runCurrent()
        val key = journal.operation!!.key
        model.setActive(false); runCurrent()
        assertEquals(UploadStage.UploadOutcomeUnknown, model.state.value.stage)
        assertEquals(key, journal.operation!!.key)
        api.onResolve = { Response.success(document()) }
        model.setActive(true); runCurrent()
        assertEquals(UploadStage.CompletedWithWarnings, model.state.value.stage)
        assertEquals(1, api.keys.size)
    }
}
