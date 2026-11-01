package com.example.vedaahar.document.upload

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.test.*
import okhttp3.ResponseBody.Companion.toResponseBody
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.Headers
import org.junit.*
import org.junit.Assert.*
import org.junit.rules.TemporaryFolder
import retrofit2.Response

@OptIn(kotlinx.coroutines.ExperimentalCoroutinesApi::class)
class DocumentResultsHistoryTest {
    @get:Rule val temp = TemporaryFolder()
    private val dispatcher = StandardTestDispatcher()
    private val changes = MutableStateFlow<String?>("patient-a")
    private val api = FakeDocumentApi()
    private fun repo() = MedicalDocumentRepository(api, "patient-a", { changes.value },
        DocumentFileStager(temp.root) {}, MemoryJournal(), { _, _ -> DocumentPreview(null, 1, "Synthetic preview") }, dispatcher)
    @Before fun setup() { Dispatchers.setMain(dispatcher) }
    @After fun cleanup() { Dispatchers.resetMain() }

    @Test fun resultsLoadRealContractThenClearImmediatelyOnAccountChange() = runTest(dispatcher) {
        val doc = document(); api.onDetail = { Response.success(doc) }
        val model = MedicalDocumentResultsViewModel(repo(), changes, doc.id)
        model.activate(true); runCurrent()
        assertEquals(doc, model.state.value.document)
        changes.value = "patient-b"; runCurrent()
        assertNull(model.state.value.document); assertNull(model.state.value.original)
        assertTrue(model.state.value.sessionChanged)
        model.activate(false)
    }
    @Test fun resultsPollOnlyWhileVisibleAndStopAtTerminalStatus() = runTest(dispatcher) {
        val doc = document("processing"); api.onDetail = { Response.success(doc) }
        val model = MedicalDocumentResultsViewModel(repo(), changes, doc.id)
        model.activate(true); runCurrent(); assertEquals(1, api.details)
        model.activate(false); advanceTimeBy(10000); runCurrent(); assertEquals(1, api.details)
        api.onDetail = { Response.success(doc.copy(status = "completed_with_warnings")) }
        model.activate(true); runCurrent(); advanceTimeBy(10000); runCurrent()
        assertEquals(2, api.details); model.activate(false)
    }
    @Test fun forbiddenDetailClearsPreviousTextInsteadOfKeepingItVisible() = runTest(dispatcher) {
        val doc = document(); api.onDetail = { Response.success(doc) }
        val model = MedicalDocumentResultsViewModel(repo(), changes, doc.id)
        model.activate(true); runCurrent()
        api.onDetail = { Response.error(404, "private server text".toResponseBody()) }
        model.refresh(); runCurrent()
        assertNull(model.state.value.document)
        assertFalse(model.state.value.error!!.contains("private server text")); model.activate(false)
    }
    @Test fun historyLoadsOnlyServerRowsAndClearsOnLogout() = runTest(dispatcher) {
        val doc = document(); api.onList = { Response.success(MedicalDocumentPage(listOf(doc), null)) }
        val model = MedicalDocumentHistoryViewModel(repo(), changes)
        model.activate(true); runCurrent(); assertEquals(listOf(doc), model.state.value.documents)
        model.more(); runCurrent(); assertFalse(model.state.value.loading)
        changes.value = null; runCurrent()
        assertTrue(model.state.value.documents.isEmpty()); assertTrue(model.state.value.sessionChanged)
        model.activate(false)
    }
    @Test fun lateHistoryResponseAfterAccountSwitchIsDiscarded() = runTest(dispatcher) {
        api.onList = { changes.value = "patient-b"; Response.success(MedicalDocumentPage(listOf(document()), null)) }
        val model = MedicalDocumentHistoryViewModel(repo(), changes)
        model.activate(true); runCurrent()
        assertTrue(model.state.value.documents.isEmpty()); assertTrue(model.state.value.sessionChanged)
        model.activate(false)
    }
    @Test fun historyRejectsUnverifiedContractViolationsAndPrivateErrorBodies() = runTest(dispatcher) {
        api.onList = { Response.success(MedicalDocumentPage(listOf(document().copy(verified = true)), null)) }
        try { repo().history(); fail() } catch (_: DocumentUploadException) { }
        api.onList = { Response.error(403, "private patient info".toResponseBody()) }
        try { repo().history(); fail() } catch (e: DocumentUploadException) {
            assertEquals(DocumentErrorType.Authentication, e.type); assertFalse(e.message!!.contains("private patient"))
        }
    }
    @Test fun authenticatedOriginalIsBoundedDecodedAndTemporaryCopyIsRemoved() = runTest(dispatcher) {
        val doc = document(); api.onDetail = { Response.success(doc) }
        api.onContent = { Response.success(testPng.toResponseBody("image/png".toMediaType()), Headers.headersOf("Content-Type", "image/png")) }
        assertEquals("Synthetic preview", repo().originalPreview(doc.id).label)
        assertEquals(0, temp.root.listFiles()!!.size)
    }
    @Test fun originalSizeMismatchIsRejectedAndTemporaryCopyIsRemoved() = runTest(dispatcher) {
        val doc = document(); api.onDetail = { Response.success(doc.copy(file = doc.file.copy(size = testPng.size + 1L))) }
        api.onContent = { Response.success(testPng.toResponseBody("image/png".toMediaType()), Headers.headersOf("Content-Type", "image/png")) }
        try { repo().originalPreview(doc.id); fail() } catch (_: IllegalArgumentException) { }
        assertEquals(0, temp.root.listFiles()!!.size)
    }
}
