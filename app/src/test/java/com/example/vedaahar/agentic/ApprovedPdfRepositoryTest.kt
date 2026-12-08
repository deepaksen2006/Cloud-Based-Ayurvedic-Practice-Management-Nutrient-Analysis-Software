package com.example.vedaahar.agentic

import com.example.vedaahar.network.*
import com.example.vedaahar.network.dto.WellnessPlanResponse
import com.google.gson.Gson
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.RecordedRequest
import okio.Buffer
import org.junit.Assert.*
import org.junit.Test

private class PdfTokens : TokenStorage {
    var access: String? = "fixture-access"
    var refresh: String? = "fixture-refresh"
    override fun getAccessToken() = access
    override fun getRefreshToken() = refresh
    override fun hasTokens() = access != null
    override fun saveTokens(accessToken: String, refreshToken: String?) { access = accessToken; refreshToken?.let { refresh = it } }
    override fun clear() { access = null; refresh = null }
}

class ApprovedPdfRepositoryTest {
    private val data = "%PDF-1.4\nSynthetic approved PDF fixture\n%%EOF\n".toByteArray()
    private fun plan() = Gson().fromJson("""{"id":42,"version":3,"assessment_id":7,"assessment_version":"${"a".repeat(64)}","profile_version":"${"b".repeat(64)}","content_fingerprint":"${"c".repeat(64)}","doctor_status":"APPROVED","inputs_current":true,"approval_current":true,"approved_pdf_available":true}""", WellnessPlanResponse::class.java)
    private fun response() = MockResponse().setHeader("Content-Type", "application/pdf")
        .setHeader("X-Report-Version", "3").setHeader("X-Report-Content-SHA256", "c".repeat(64))
        .setHeader("X-Report-PDF-SHA256", pdfSha256(data)).setBody(Buffer().write(data))
    private fun repository(server: MockWebServer, tokens: PdfTokens = PdfTokens(), current: () -> Boolean = { true }) =
        ApprovedPdfRepository(ApiClient.createAuthenticatedApi(server.url("/").toString(), tokens, ApprovedPdfApi::class.java),
            { tokens.access }, current)

    @Test fun authenticatesAndBindsVersionFingerprintAndBytes() = runTest {
        val server = MockWebServer()
        try {
            server.enqueue(response())
            val result = repository(server).download(plan()) as AgenticApiResult.Success
            assertArrayEquals(data, result.value)
            val request = server.takeRequest()
            assertEquals("/api/agentic/plans/42/report/?version=3&content_fingerprint=${"c".repeat(64)}", request.path)
            assertEquals("application/pdf", request.getHeader("Accept"))
            assertEquals("Bearer fixture-access", request.getHeader("Authorization"))
        } finally { server.shutdown() }
    }

    @Test fun pendingRejectedStaleAndMissingBindingNeverRequestPdf() = runTest {
        val server = MockWebServer()
        try {
            val repo = repository(server)
            for (value in listOf(plan().copy(doctorStatus="PENDING"), plan().copy(doctorStatus="REJECTED"),
                plan().copy(approvalCurrent=false), plan().copy(inputsCurrent=false),
                plan().copy(contentFingerprint=null), plan().copy(approvedPdfAvailable=false))) {
                assertEquals(AgenticApiErrorType.ReportNotReady, (repo.download(value) as AgenticApiResult.Error).type)
            }
            assertEquals(0, server.requestCount)
        } finally { server.shutdown() }
    }

    @Test fun invalidMimeMissingHeadersWrongVersionWrongHashAndTruncationAreRejected() = runTest {
        val server = MockWebServer()
        try {
            val replies = listOf(response().setHeader("Content-Type", "application/json"),
                response().removeHeader("X-Report-PDF-SHA256"), response().setHeader("X-Report-Version","4"),
                response().setHeader("X-Report-Content-SHA256","d".repeat(64)),
                response().setHeader("X-Report-PDF-SHA256","0".repeat(64)),
                response().setBody("%PDF-1.4\ntruncated").setHeader("X-Report-PDF-SHA256",pdfSha256("%PDF-1.4\ntruncated".toByteArray())),
                response().setBody("<html>not a PDF</html>"))
            for (reply in replies) {
                server.enqueue(reply)
                assertEquals(AgenticApiErrorType.Parse, (repository(server).download(plan()) as AgenticApiResult.Error).type)
            }
        } finally { server.shutdown() }
    }

    @Test fun expiredAccessRefreshesOnceAndRetriesTheIdenticalBoundDownload() = runTest {
        val server = MockWebServer(); val tokens = PdfTokens()
        try {
            server.enqueue(MockResponse().setResponseCode(401))
            server.enqueue(MockResponse().setHeader("Content-Type","application/json").setBody("""{"access":"renewed-access"}"""))
            server.enqueue(response())
            assertTrue(repository(server, tokens).download(plan()) is AgenticApiResult.Success)
            val first = server.takeRequest(); val refresh = server.takeRequest(); val retry = server.takeRequest()
            assertEquals(first.path, retry.path)
            assertEquals("/api/auth/token/refresh/", refresh.path)
            assertEquals("POST", refresh.method)
            assertEquals("Bearer renewed-access", retry.getHeader("Authorization"))
            assertEquals("renewed-access",tokens.access); assertEquals("fixture-refresh",tokens.refresh)
            assertEquals(3,server.requestCount)
        } finally { server.shutdown() }
    }

    @Test fun repeatedUnauthorizedCannotLoopOrKeepInvalidTokens() = runTest {
        val server = MockWebServer();val tokens = PdfTokens()
        try {
            server.enqueue(MockResponse().setResponseCode(401))
            server.enqueue(MockResponse().setHeader("Content-Type","application/json").setBody("""{"access":"renewed-access"}"""))
            server.enqueue(MockResponse().setResponseCode(401))
            assertEquals(AgenticApiErrorType.AuthenticationExpired,(repository(server,tokens).download(plan()) as AgenticApiResult.Error).type)
            assertEquals(3,server.requestCount);assertNull(tokens.access)
        } finally { server.shutdown() }
    }

    @Test fun refreshOutagePreservesTheSessionForExplicitRetry() = runTest {
        val server = MockWebServer();val tokens=PdfTokens()
        try {
            server.enqueue(MockResponse().setResponseCode(401));server.enqueue(MockResponse().setResponseCode(503))
            assertEquals(AgenticApiErrorType.Network,(repository(server,tokens).download(plan()) as AgenticApiResult.Error).type)
            assertEquals("fixture-refresh",tokens.refresh)
        } finally { server.shutdown() }
    }

    @Test fun redirectsNeverForwardReportCredentials() = runTest {
        val server=MockWebServer();val destination=MockWebServer()
        try {
            destination.start()
            server.enqueue(MockResponse().setResponseCode(302).setHeader("Location",destination.url("/foreign")))
            assertTrue(repository(server).download(plan()) is AgenticApiResult.Error)
            assertEquals(1,server.requestCount);assertEquals(0,destination.requestCount)
        } finally { server.shutdown();destination.shutdown() }
    }

    @Test fun aLateResponseCannotBecomeAnotherPatientsDocument() = runTest {
        val server=MockWebServer();var current=true
        try {
            server.dispatcher=object: Dispatcher() { override fun dispatch(request: RecordedRequest): MockResponse { current=false;return response() } }
            assertEquals(AgenticApiErrorType.AuthorizationDenied,
                (repository(server,current={current}).download(plan()) as AgenticApiResult.Error).type)
        } finally { server.shutdown() }
    }

    @Test fun revalidatesApprovalAndSavedHashBeforeOpenOrShare() = runTest {
        val server=MockWebServer()
        try {
            fun metadata(hash:String)=MockResponse().setHeader("Content-Type","application/json").setBody(
                """{"wellness_plan_id":42,"pdf_sha256":"$hash","report_metadata":{"version":3,"content_fingerprint":"${"c".repeat(64)}"}}""")
            server.enqueue(metadata(pdfSha256(data)))
            val repo=repository(server)
            assertTrue(repo.verifyCurrent(plan(),pdfSha256(data)) is AgenticApiResult.Success)
            assertEquals("application/json",server.takeRequest().getHeader("Accept"))
            server.enqueue(metadata("0".repeat(64)))
            assertEquals(AgenticApiErrorType.Parse,(repo.verifyCurrent(plan(),pdfSha256(data)) as AgenticApiResult.Error).type)
            server.enqueue(MockResponse().setResponseCode(409))
            assertEquals(AgenticApiErrorType.ReportNotReady,(repo.verifyCurrent(plan(),pdfSha256(data)) as AgenticApiResult.Error).type)
        } finally { server.shutdown() }
    }

    @Test fun approvalStatusIsNeverInferredFromTheWordApprovedAlone() {
        assertFalse(approvedPdfEligible(plan().copy(approvalCurrent=false)))
        assertTrue(approvedPdfEligible(plan()))
        assertTrue(pdfAvailabilityMessage(plan().copy(doctorStatus="PENDING")).contains("not doctor-approved"))
        assertTrue(pdfAvailabilityMessage(plan().copy(doctorStatus="REJECTED")).contains("rejected"))
        assertTrue(pdfAvailabilityMessage(plan().copy(doctorStatus="CHANGES_REQUESTED")).contains("Revision"))
    }

    @Test fun savedFilesRemainSeparatedByPlanVersionFingerprintAndApprovalKind() {
        val record=DownloadedDraft(42,3,7,"a".repeat(64),"b".repeat(64),null,true,"c".repeat(64),pdfSha256(data))
        assertTrue(savedPdfMatches(record,plan(),true))
        assertFalse(savedPdfMatches(record.copy(approved=false),plan(),true))
        assertFalse(savedPdfMatches(record,plan().copy(version=4),true))
        assertFalse(savedPdfMatches(record,plan().copy(contentFingerprint="d".repeat(64)),true))
        assertTrue(newPdfExportName(record).startsWith("VedAmrit_Approved_Diet_Plan_42_v3_"))
        assertFalse(newPdfExportName(record.copy(approved=false)).contains("Approved"))
    }
}
