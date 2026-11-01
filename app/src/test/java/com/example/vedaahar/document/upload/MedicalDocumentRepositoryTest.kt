package com.example.vedaahar.document.upload

import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import retrofit2.Response
import okhttp3.ResponseBody
import java.io.IOException

class MedicalDocumentRepositoryTest {
    @get:Rule val temp = TemporaryFolder()
    private var session: String? = "patient-a|epoch-1"
    private val api = FakeDocumentApi()
    private val journal = MemoryJournal()
    private fun repository() = MedicalDocumentRepository(api, "patient-a|epoch-1", { session },
        DocumentFileStager(temp.root) { check(session == "patient-a|epoch-1") }, journal, { _, _ -> DocumentPreview(null, 1, "Test decoder") })

    @Test fun uploadPersistsReceiptAndRemovesStagedOriginalOnlyAfterAcknowledgment() = runTest {
        val repo = repository()
        val operation = repo.prepare(source()).first
        val result = repo.upload(operation) { _, _ -> }
        assertNotNull(result.id)
        assertEquals(operation.key, api.keys.single())
        assertArrayEquals(testPng, api.payloads.single())
        assertEquals(result.id, journal.operation!!.documentId)
        assertNull(journal.operation!!.path)
        assertFalse(java.io.File(operation.path!!).exists())
    }
    @Test fun outcomeUnknownResolvesWithoutRepeatingUpload() = runTest {
        val repo = repository(); val operation = repo.prepare(source()).first
        val accepted = document()
        api.onUpload = { throw IOException("response lost") }
        try { repo.upload(operation) { _, _ -> }; fail() } catch (_: DocumentUploadException) { }
        assertTrue(journal.operation!!.started)
        assertTrue(java.io.File(operation.path!!).exists())
        api.onResolve = { Response.success(accepted) }
        assertEquals(accepted.id, repo.recover(journal.operation!!, false) { _, _ -> }!!.id)
        assertEquals(1, api.keys.size)
    }
    @Test fun missingReceiptDoesNotAutomaticallyPostAndManualReplayUsesSameBytesAndKey() = runTest {
        val repo = repository(); val operation = repo.prepare(source()).first
        api.onUpload = { throw IOException("offline") }
        try { repo.upload(operation) { _, _ -> } } catch (_: DocumentUploadException) { }
        assertNull(repo.recover(journal.operation!!, false) { _, _ -> })
        assertEquals(1, api.keys.size)
        api.onUpload = { Response.success(202, document()) }
        repo.recover(journal.operation!!, true) { _, _ -> }
        assertEquals(listOf(operation.key, operation.key), api.keys)
        assertArrayEquals(api.payloads[0], api.payloads[1])
    }
    @Test fun postAttemptLimitCannotBeResetByStaleUiOperation() = runTest {
        val repo = repository(); val old = repo.prepare(source()).first
        api.onUpload = { throw IOException("offline") }
        repeat(3) { try { repo.upload(old) { _, _ -> } } catch (_: DocumentUploadException) { } }
        try { repo.upload(old) { _, _ -> }; fail() }
        catch (error: DocumentUploadException) { assertEquals(DocumentErrorType.Limit, error.type) }
        assertEquals(3, api.keys.size)
    }
    @Test fun switchAndSameUserReloginRejectLateSuccessfulResponses() = runTest {
        for (newSession in listOf("patient-b|epoch-1", "patient-a|epoch-2")) {
            session = "patient-a|epoch-1"
            val repo = repository(); val old = repo.prepare(source()).first
            api.onUpload = { session = newSession; Response.success(202, document()) }
            try { repo.upload(old) { _, _ -> }; fail() }
            catch (error: DocumentUploadException) { assertEquals(DocumentErrorType.Session, error.type) }
            assertNull(journal.operation!!.documentId)
        }
    }
    @Test fun disabledDeletedUnauthorizedAndInvalidContractsAreTyped() = runTest {
        val repo = repository()
        for ((status, expected) in listOf(503 to DocumentErrorType.Disabled, 410 to DocumentErrorType.Deleted,
                401 to DocumentErrorType.Authentication, 409 to DocumentErrorType.Conflict, 404 to DocumentErrorType.NotFound)) {
            api.onDetail = { Response.error(status, ResponseBody.create(null, "private body must not appear")) }
            try { repo.detail(document().id); fail() }
            catch (error: DocumentUploadException) { assertEquals(expected, error.type); assertFalse(error.message!!.contains("private body")) }
        }
        api.onDetail = { Response.success(document().copy(verified = true)) }
        try { repo.detail(document().id); fail() } catch (error: DocumentUploadException) { assertEquals(DocumentErrorType.Contract, error.type) }
    }
    @Test fun failedPreviewRejectsCorruptDocumentAndCleansStaging() = runTest {
        val repo = MedicalDocumentRepository(api, session, { session }, DocumentFileStager(temp.root) {}, journal,
            { _, _ -> throw DocumentUploadException(DocumentErrorType.File, "Corrupt document") })
        try { repo.prepare(source()); fail() } catch (_: DocumentUploadException) { }
        assertNull(journal.operation)
        assertEquals(0, temp.root.listFiles()!!.size)
    }
    @Test fun statusMappingCoversAllStatesAndRejectsUnknown() {
        assertEquals(listOf(UploadStage.Queued, UploadStage.Processing, UploadStage.Completed, UploadStage.CompletedWithWarnings,
            UploadStage.NoReadableText, UploadStage.Failed, UploadStage.Failed), listOf("queued", "processing", "completed",
            "completed_with_warnings", "no_readable_text", "failed", "deletion_requested").map(::processingStage))
        try { processingStage("fabricated"); fail() } catch (_: DocumentUploadException) { }
    }
}
