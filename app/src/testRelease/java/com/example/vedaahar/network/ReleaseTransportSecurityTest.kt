package com.example.vedaahar.network

import com.example.vedaahar.BuildConfig
import com.example.vedaahar.auth.AuthRepository
import com.example.vedaahar.agentic.AgenticApiResult
import com.example.vedaahar.network.dto.*
import com.google.gson.JsonParser
import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.MockResponse
import org.junit.*
import org.junit.Assert.*
import retrofit2.Response
import retrofit2.http.GET
import retrofit2.http.Url
import java.io.File
import java.io.IOException
import java.security.KeyStore
import javax.net.ssl.*

internal class ReleaseFixtureTokens:TokenStorage {
    private var access:String?=null;private var refresh:String?=null
    override fun getAccessToken()=access
    override fun getRefreshToken()=refresh
    override fun hasTokens()=access!=null&&refresh!=null
    override fun saveTokens(accessToken:String,refreshToken:String?) {access=accessToken;if(refreshToken!=null)refresh=refreshToken}
    override fun clear(){access=null;refresh=null}
}

internal object ReleaseTestCertificates {
    val directory get()=File(requireNotNull(System.getProperty("vedamrit.tls.dir")))
    private val password get()=JsonParser.parseString(File(directory,"fixture.private.json").readText()).asJsonObject.get("password").asString.toCharArray()
    fun server(name:String):MockWebServer {
        val keys=KeyStore.getInstance("PKCS12").apply {File(directory,"$name.p12").inputStream().use {load(it,password)}}
        val manager=KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm()).apply {init(keys,password)}
        val context=SSLContext.getInstance("TLS").apply {init(manager.keyManagers,null,null)}
        return MockWebServer().apply {useHttps(context.socketFactory,false);start(java.net.InetAddress.getByName("127.0.0.1"),0)}
    }
    fun trustFixtureRoot() {
        System.setProperty("javax.net.ssl.trustStore",File(directory,"trust.p12").absolutePath)
        System.setProperty("javax.net.ssl.trustStoreType","PKCS12")
        System.setProperty("javax.net.ssl.trustStorePassword",String(password))
    }
}

internal fun MockWebServer.tlsUrl(path:String="/")=url(path).newBuilder().host("127.0.0.1").build()

interface ReleaseTransportProbe {
    @GET suspend fun fetch(@Url url:String):Response<com.google.gson.JsonObject>
}

class ReleaseTransportSecurityTest {
    private var properties=emptyMap<String,String?>()
    @Before fun setup() {
        assertFalse(BuildConfig.DEBUG)
        properties=listOf("javax.net.ssl.trustStore","javax.net.ssl.trustStoreType","javax.net.ssl.trustStorePassword").associateWith(System::getProperty)
        ReleaseTestCertificates.trustFixtureRoot()
    }
    @After fun restore() {properties.forEach{(key,value)->if(value==null)System.clearProperty(key) else System.setProperty(key,value)}}
    private fun credentials()=AuthRequest("synthetic-tls@example.invalid","Synthetic-fixture-password!")
    private fun json(code:Int=200,body:String="""{"access":"synthetic-access","refresh":"synthetic-refresh"}""")=
        MockResponse().setResponseCode(code).setHeader("Content-Type","application/json").setBody(body)

    @Test fun releaseConfigurationHasNoDebugRoutingOrDraftFlags() {
        assertTrue(BuildConfig.AGENTIC_API_BASE_URL.startsWith("https://"))
        assertEquals(BuildConfig.AGENTIC_API_BASE_URL,BuildConfig.HOSPITAL_DISCOVERY_API_BASE_URL)
        assertTrue(BuildConfig.DEBUG_API_CONNECT_HOST.isEmpty());assertTrue(BuildConfig.BOOKING_ISOLATION_MARKER.isEmpty())
        assertFalse(BuildConfig.AGENTIC_DRAFT_PREVIEW);assertFalse(BuildConfig.LOCAL_HOSPITAL_PHOTO_PREVIEW)
    }
    @Test fun releaseNetworkResourceTrustsOnlySystemAuthoritiesAndDeniesCleartext() {
        val text=File("src/main/res/xml/network_security_config.xml").readText()
        assertTrue(text.contains("cleartextTrafficPermitted=\"false\""));assertTrue(text.contains("src=\"system\""))
        assertFalse(text.contains("debug-overrides"));assertFalse(text.contains("src=\"user\""))
        assertTrue(File("src/main/AndroidManifest.xml").readText().contains("android:usesCleartextTraffic=\"false\""))
    }
    @Test fun productionApiClientRejectsHttpBeforeSendingCredentials() {
        val server=MockWebServer();server.start()
        try {try {ApiClient.createAuthApi(server.tlsUrl("/").toString());fail("Release HTTP must fail")}catch(_:IllegalArgumentException){}
            assertEquals(0,server.requestCount)
        } finally {server.shutdown()}
    }
    @Test fun releaseRejectsCredentialsQueriesFragmentsAndUserInfoInBaseUrls() {
        for(url in listOf("https://user:secret@example.invalid/","https://example.invalid/?token=secret","https://example.invalid/#secret"))
            try {ApiClient.createAuthApi(url);fail("Invalid release origin must fail")}catch(_:IllegalArgumentException){}
    }
    @Test fun validChainAndHostnameSucceedUsingDefaultClientVerification()=runBlocking {
        val server=ReleaseTestCertificates.server("valid")
        try {server.enqueue(json());assertEquals(200,ApiClient.createAuthApi(server.tlsUrl("/").toString()).login(credentials()).code())
            assertEquals(1,server.requestCount)
        } finally {server.shutdown()}
    }
    private fun rejectCertificate(name:String)=runBlocking {
        val server=ReleaseTestCertificates.server(name)
        try {server.enqueue(json())
            try {ApiClient.createAuthApi(server.tlsUrl("/").toString()).login(credentials());fail("Certificate must be rejected")}
            catch(_:SSLException){}
            assertEquals("Credentials must not reach the HTTP handler",0,server.requestCount)
        } finally {server.shutdown()}
    }
    @Test fun untrustedCertificateCannotReceiveAuthenticationCredentials(){rejectCertificate("untrusted")}
    @Test fun expiredTrustedLeafCannotReceiveAuthenticationCredentials(){rejectCertificate("expired")}
    @Test fun trustedCertificateWithWrongHostnameIsRejected(){rejectCertificate("mismatch")}
    @Test fun authenticationTlsFailureReturnsSafeMessageAndRetainsExistingSession()=runBlocking {
        val server=ReleaseTestCertificates.server("untrusted");val tokens=ReleaseFixtureTokens();tokens.saveTokens("a","r")
        try {server.enqueue(json());val result=AuthRepository(ApiClient.createAuthApi(server.tlsUrl("/").toString()),tokens).login(credentials().identifier,credentials().password)
            assertTrue(result is AgenticApiResult.Error);assertTrue((result as AgenticApiResult.Error).message.contains("secure connection"));assertTrue(tokens.hasTokens())
            assertEquals(0,server.requestCount)
        } finally {server.shutdown()}
    }
    @Test fun authenticationDoesNotFollowHttpsRedirects()=runBlocking {
        val server=ReleaseTestCertificates.server("valid");val other=ReleaseTestCertificates.server("valid")
        try {server.enqueue(MockResponse().setResponseCode(307).setHeader("Location",other.tlsUrl("/stolen")));other.enqueue(json())
            assertEquals(307,ApiClient.createAuthApi(server.tlsUrl("/").toString()).login(credentials()).code());assertEquals(0,other.requestCount)
        } finally {server.shutdown();other.shutdown()}
    }
    @Test fun protectedClientDoesNotFollowRedirectsOrSendCredentialQueryParameters()=runBlocking {
        val server=ReleaseTestCertificates.server("valid");val tokens=ReleaseFixtureTokens();tokens.saveTokens("a","r")
        try {val api=ApiClient.createAuthenticatedApi(server.tlsUrl("/").toString(),tokens,ReleaseTransportProbe::class.java)
            server.enqueue(MockResponse().setResponseCode(307).setHeader("Location",server.tlsUrl("/unexpected")))
            assertEquals(307,api.fetch(server.tlsUrl("/api/profile/").toString()).code())
            try {api.fetch(server.tlsUrl("/api/profile/?refresh=synthetic-secret").toString());fail("Credential query must fail")}catch(_:IOException){}
            assertEquals(1,server.requestCount)
        } finally {server.shutdown()}
    }
    @Test fun crossOriginAbsoluteRetrofitUrlIsRejected()=runBlocking {
        val server=ReleaseTestCertificates.server("valid");val other=ReleaseTestCertificates.server("valid")
        try {val api=ApiClient.createAuthApiService(server.tlsUrl("/").toString(),ReleaseTransportProbe::class.java)
            try {api.fetch(other.tlsUrl("/").toString());fail("Foreign origin must fail")}catch(_:IOException){}
            assertEquals(0,server.requestCount);assertEquals(0,other.requestCount)
        } finally {server.shutdown();other.shutdown()}
    }
    @Test fun throttledLoginIsNotRetriedAndDoesNotEraseSession()=runBlocking {
        val server=ReleaseTestCertificates.server("valid");val tokens=ReleaseFixtureTokens();tokens.saveTokens("a","r")
        try {server.enqueue(json(429,"{}").setHeader("Retry-After","45"))
            val result=AuthRepository(ApiClient.createAuthApi(server.tlsUrl("/").toString()),tokens).login(credentials().identifier,credentials().password)
            assertTrue(result is AgenticApiResult.Error);assertTrue((result as AgenticApiResult.Error).message.contains("45 seconds"));assertTrue(tokens.hasTokens());assertEquals(1,server.requestCount)
        } finally {server.shutdown()}
    }
    @Test fun genericRegistrationAcknowledgementStartsNoSession()=runBlocking {
        val server=ReleaseTestCertificates.server("valid");val tokens=ReleaseFixtureTokens()
        try {server.enqueue(json(202,"""{"message":"Continue to sign in."}"""))
            assertTrue(AuthRepository(ApiClient.createAuthApi(server.tlsUrl("/").toString()),tokens).register(credentials().identifier,credentials().password) is AgenticApiResult.Success)
            assertFalse(tokens.hasTokens())
        } finally {server.shutdown()}
    }
}
