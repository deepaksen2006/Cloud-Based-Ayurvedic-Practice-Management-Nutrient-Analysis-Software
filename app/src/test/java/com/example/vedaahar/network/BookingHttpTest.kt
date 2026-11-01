package com.example.vedaahar.network

import com.example.vedaahar.booking.*
import com.example.vedaahar.network.dto.*
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.*
import org.json.JSONObject
import org.junit.*
import org.junit.Assert.*
import java.util.Base64
import java.util.concurrent.TimeUnit

class BookingHttpTest {
    private val server=MockWebServer()
    private val tokens=BookingTokens()
    private lateinit var base: String
    private lateinit var owner: String
    @Before fun start() { server.start();base=server.url("/").toString();tokens.saveTokens(jwt(1,"old"),"fixture-refresh");owner=PatientSession.keyFor(tokens.getAccessToken(),base)!! }
    @After fun stop() { server.shutdown() }
    private fun response(body:String,code:Int=200)=MockResponse().setResponseCode(code).setHeader("Content-Type","application/json").setBody(body)
    private fun next()=server.takeRequest(5,TimeUnit.SECONDS)!!
    private fun repository()=BookingRepository(ApiClient.createAuthApiService(base,BookingAvailabilityApi::class.java),
        ApiClient.createAuthenticatedApi(base,tokens,BookingPatientApi::class.java,owner),owner,{PatientSession.keyFor(tokens.getAccessToken(),base)})
    private val appointment="""{"id":101,"slot_id":7,"doctor_id":41,"doctor_name":"Isolated HTTP doctor", "hospital_id":51,
        "hospital_name":"Isolated HTTP hospital","starts_at":"2030-01-01T10:00:00+05:30","ends_at":"2030-01-01T10:30:00+05:30",
        "time_zone":"Asia/Kolkata","status":"REQUESTED","revision":1,"created_at":null,"updated_at":null}"""

    @Test fun publicAvailabilityUsesExactFiltersWithoutJwtOrProviderKey()= runTest {
        server.enqueue(response("""{"count":0,"next":null,"previous":null,"results":[]}"""))
        repository().slots(41,51,2)
        val request=next()
        assertEquals("/api/booking/availability/",request.requestUrl!!.encodedPath)
        assertEquals("41",request.requestUrl!!.queryParameter("doctor_id"));assertEquals("51",request.requestUrl!!.queryParameter("hospital_id"))
        assertEquals("2",request.requestUrl!!.queryParameter("page"))
        assertNull(request.getHeader("Authorization"));assertNull(request.requestUrl!!.queryParameter("key"))
    }

    @Test fun privateCreationAndCancellationSendOnlyContractFieldsWithJwt()= runTest {
        val repo=repository()
        server.enqueue(response(appointment,201));repo.request(7,"7977bf5e-7a96-4ee4-b451-443fa4eb6391")
        val request=next();val json=JSONObject(request.body.readUtf8())
        assertEquals("POST",request.method);assertEquals("/api/booking/appointments/",request.path)
        assertEquals(7,json.getLong("slot_id"));assertEquals(2,json.length());assertTrue(request.getHeader("Authorization")!!.startsWith("Bearer "))
        server.enqueue(response(appointment.replace("REQUESTED","CANCELLED").replace("\"revision\":1","\"revision\":2")))
        repo.cancel(101,1)
        val cancellation=next();val body=JSONObject(cancellation.body.readUtf8())
        assertEquals("/api/booking/appointments/101/cancel/",cancellation.path)
        assertEquals(1,body.getInt("expected_revision"));assertEquals("PATIENT_REQUEST",body.getString("reason"));assertEquals(2,body.length())
    }

    @Test fun jwtRefreshReplaysPostWithIdenticalIdempotencyKeyAndNeverNewPatient()= runTest {
        server.enqueue(response("{}",401));server.enqueue(response("""{"access":"${jwt(1,"new")}"}"""));server.enqueue(response(appointment,201))
        repository().request(7,"7977bf5e-7a96-4ee4-b451-443fa4eb6391")
        val first=next();val refresh=next();val retry=next()
        assertEquals(first.body.readUtf8(),retry.body.readUtf8())
        assertEquals("/api/auth/token/refresh/",refresh.path);assertNull(refresh.getHeader("Authorization"))
        assertNotEquals(first.getHeader("Authorization"),retry.getHeader("Authorization"))
        assertEquals(3,server.requestCount)
    }

    @Test fun lateSuccessAfterAccountSwitchIsRejectedBeforeAnyPrivatePublication()= runTest {
        server.dispatcher=object:Dispatcher(){override fun dispatch(request:RecordedRequest):MockResponse {
            tokens.saveTokens(jwt(2,"other"),"other-fixture-refresh");return response(appointment)
        }}
        try { repository().detail(101);fail("Cross-account response must be rejected") }
        catch(error:BookingFailure){assertEquals(BookingError.AUTH,error.kind)}
        assertEquals(1,server.requestCount)
    }

    @Test fun preexistingAccountMismatchMakesNoNetworkRequest()= runTest {
        val repo=repository();tokens.saveTokens(jwt(2,"other"),"other-fixture-refresh")
        try { repo.appointments(1);fail("Must reject account mismatch") }
        catch(error:BookingFailure){assertEquals(BookingError.AUTH,error.kind)}
        assertEquals(0,server.requestCount)
    }

    @Test fun privatePaginationStaysOnConfiguredHostAndErrorsNeverExposeResponseBodies()= runTest {
        val repo=repository()
        server.enqueue(response("""{"count":1,"next":"https://untrusted.test/private","previous":null,"results":[$appointment]}"""))
        repo.appointments(1)
        server.enqueue(response("""{"detail":"SECRET_PRIVATE_SERVER_BODY"}""",503))
        try { repo.appointments(2);fail("Must report unavailable") }
        catch(error:BookingFailure){assertEquals(BookingError.UNAVAILABLE,error.kind);assertFalse(error.toString().contains("SECRET"))}
        assertEquals("1",next().requestUrl!!.queryParameter("page"))
        val second=next();assertEquals("/api/booking/appointments/",second.requestUrl!!.encodedPath);assertEquals("2",second.requestUrl!!.queryParameter("page"))
    }

    private fun jwt(user:Int,signature:String)="e30."+Base64.getUrlEncoder().withoutPadding().encodeToString("""{"user_id":$user}""".toByteArray())+".$signature"
}

private class BookingTokens:TokenStorage {
    @Volatile private var access:String?=null
    @Volatile private var refresh:String?=null
    override fun getAccessToken()=access
    override fun getRefreshToken()=refresh
    override fun hasTokens()=access!=null&&refresh!=null
    override fun saveTokens(accessToken:String,refreshToken:String?){access=accessToken;if(refreshToken!=null)refresh=refreshToken}
    override fun clear(){access=null;refresh=null}
}
