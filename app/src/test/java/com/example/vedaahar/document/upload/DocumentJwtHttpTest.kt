package com.example.vedaahar.document.upload

import com.example.vedaahar.network.ApiClient
import com.example.vedaahar.network.TokenStorage
import com.google.gson.Gson
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.*
import org.junit.*
import org.junit.Assert.*
import org.junit.rules.TemporaryFolder
import java.util.concurrent.TimeUnit

class DocumentJwtHttpTest {
    @get:Rule val temp = TemporaryFolder()
    private val server = MockWebServer()
    private val tokens = object : TokenStorage {
        var access: String? = "old-access"
        var refresh: String? = "test-refresh"
        override fun getAccessToken() = access
        override fun getRefreshToken() = refresh
        override fun hasTokens() = access != null && refresh != null
        override fun saveTokens(accessToken: String, refreshToken: String?) { access = accessToken; if (refreshToken != null) refresh = refreshToken }
        override fun clear() { access = null; refresh = null }
    }
    @Before fun start() { server.start() }
    @After fun stop() { server.shutdown() }
    private fun json(value: String, code: Int = 200) = MockResponse().setResponseCode(code).setHeader("Content-Type", "application/json").setBody(value)
    private fun request() = requireNotNull(server.takeRequest(5, TimeUnit.SECONDS))
    private fun repository(valid: () -> Boolean = { true }): MedicalDocumentRepository {
        val api = ApiClient.createAuthenticatedApi(server.url("/").toString(), tokens, MedicalDocumentApi::class.java,
            requestGuard = valid)
        return MedicalDocumentRepository(api, "a|epoch", { if (valid()) "a|epoch" else null },
            DocumentFileStager(temp.root) {}, MemoryJournal(), { _, _ -> DocumentPreview(null, 1, "fixture") })
    }
    @Test fun multipartJwtRefreshReplaysIdenticalOperationBytesAndKey() = runTest {
        server.enqueue(json("{}", 401))
        server.enqueue(json("""{"access":"new-access"}"""))
        server.enqueue(json(Gson().toJson(document()), 202))
        val repo = repository(); val selected = repo.prepare(source()).first
        val progress = mutableListOf<Long>()
        repo.upload(selected) { sent, _ -> progress.add(sent) }
        val first = request(); val refresh = request(); val replay = request()
        assertEquals("/api/medical-documents/", first.path)
        assertEquals("Bearer old-access", first.getHeader("Authorization"))
        assertEquals("/api/auth/token/refresh/", refresh.path)
        assertNull(refresh.getHeader("Authorization"))
        assertEquals("Bearer new-access", replay.getHeader("Authorization"))
        assertEquals(selected.key, first.getHeader("Idempotency-Key"))
        assertEquals(first.getHeader("Idempotency-Key"), replay.getHeader("Idempotency-Key"))
        assertArrayEquals(first.body.readByteArray(), replay.body.readByteArray())
        assertEquals(2, progress.count { it == selected.size })
    }
    @Test fun generationGuardStopsSameOwnerReloginAuthenticatorFollowup() = runTest {
        var valid = true
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse = if (request.path!!.contains("token/refresh")) {
                valid = false; json("""{"access":"new-access"}""")
            } else json("{}", 401)
        }
        val repo = repository { valid }; val selected = repo.prepare(source()).first
        try { repo.upload(selected) { _, _ -> }; fail() }
        catch (error: DocumentUploadException) { assertEquals(DocumentErrorType.Session, error.type) }
        assertEquals(2, server.requestCount)
    }
    @Test fun redirectDoesNotForwardJwtOrDocumentToAnotherEndpoint() = runTest {
        server.enqueue(MockResponse().setResponseCode(307).setHeader("Location", server.url("/unexpected")))
        val repo = repository(); val selected = repo.prepare(source()).first
        try { repo.upload(selected) { _, _ -> }; fail() } catch (_: DocumentUploadException) { }
        assertEquals(1, server.requestCount)
        assertEquals("/api/medical-documents/", request().path)
    }
    @Test fun excessiveResponseIsBoundedAndReportedWithoutBodyText() = runTest {
        server.enqueue(MockResponse().setResponseCode(200).setHeader("Content-Length", 6 * 1024 * 1024))
        val repo = repository()
        try { repo.detail(document().id); fail() }
        catch (error: DocumentUploadException) { assertEquals(DocumentErrorType.Network, error.type) }
    }
}
