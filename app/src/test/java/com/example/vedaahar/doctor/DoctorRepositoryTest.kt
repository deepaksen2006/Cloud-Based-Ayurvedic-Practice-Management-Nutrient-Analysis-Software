package com.example.vedaahar.doctor

import com.example.vedaahar.doctor.data.*
import com.example.vedaahar.network.*
import com.example.vedaahar.network.dto.WellnessPlanResponse
import com.google.gson.Gson
import kotlinx.coroutines.async
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.*
import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

internal fun doctorProfile(status:String="VERIFIED")=Gson().fromJson("""{"id":8,"revision":3,"full_name":"Synthetic Doctor","phone":"9000000021","email":"doctor@example.invalid","bams_registration_number":"TEST-21","registration_council":"Synthetic council","registration_jurisdiction":"IN synthetic","qualifications":["Synthetic BAMS"],"specialization":"Ayurveda","experience":4,"clinic_name":"Synthetic clinic","consultation_fee":"0.00","verification_status":"$status","is_active":true,"is_verified":${status=="VERIFIED"},"review_access":${status=="VERIFIED"},"credential_available":false,"verification_history":[],"affiliations":[]}""",DoctorProfile::class.java)
internal fun doctorPlan()=Gson().fromJson("""{"id":42,"version":2,"content_fingerprint":"${"a".repeat(64)}","doctor_status":"PENDING","inputs_current":true,"diet_plan":{"days":[],"preserved":"original"},"review_capabilities":{"can_approve":true,"can_reject":true,"can_request_revision":true,"latest_version":true}}""",WellnessPlanResponse::class.java)
private class DoctorTestTokens:TokenStorage {
    var access:String?="access-one";var refresh:String?="refresh-one";var epoch=0
    override fun getAccessToken()=access
    override fun getRefreshToken()=refresh
    override fun hasTokens()=access!=null&&refresh!=null
    override fun saveTokens(accessToken:String,refreshToken:String?) {access=accessToken;refreshToken?.let {refresh=it}}
    override fun clear() {access=null;refresh=null;epoch++}
}

class DoctorRepositoryTest {
    private fun repo(server:MockWebServer,tokens:DoctorTestTokens)=DoctorRepository(
        ApiClient.createAuthApiService(server.url("/").toString(),DoctorAuthApi::class.java),tokens,{tokens.epoch.toString()},
        {if(it==null) null else "synthetic-owner"},{_,guard->ApiClient.createAuthenticatedApi(server.url("/").toString(),tokens,DoctorApi::class.java,requestGuard=guard)})
    private fun json(value:Any)=MockResponse().setHeader("Content-Type","application/json").setBody(Gson().toJson(value))

    @Test fun doctorLoginUsesDedicatedEndpointAndRetrievesActualProfile()=runTest {
        val server=MockWebServer();val tokens=DoctorTestTokens()
        try {
            server.enqueue(json(DoctorAuthResponse("access-new","refresh-new")));server.enqueue(json(doctorProfile("PENDING")))
            val result=repo(server,tokens).login("doctor@example.invalid","synthetic-password") as DoctorResult.Success
            assertFalse(result.value.canReview);assertEquals("PENDING",result.value.verificationStatus)
            val login=server.takeRequest();assertEquals("/doctor/login",login.path);assertNull(login.getHeader("Authorization"))
            assertEquals("/doctor/profile",server.takeRequest().path);assertEquals("refresh-new",tokens.refresh)
        } finally {server.shutdown()}
    }

    @Test fun exactReviewedVersionFingerprintAndCommentsArePosted()=runTest {
        val server=MockWebServer();val tokens=DoctorTestTokens()
        try {
            server.enqueue(json(mapOf("review" to mapOf("id" to 10))))
            assertTrue(repo(server,tokens).decide(doctorPlan(),ReviewAction.APPROVE,"","Synthetic comment",true,"") is DoctorResult.Success)
            val request=server.takeRequest();assertEquals("/api/agentic/doctor/plans/42/approve/",request.path)
            val body=Gson().fromJson(request.body.readUtf8(),Map::class.java)
            assertEquals(2.0,body["version"]);assertEquals("a".repeat(64),body["content_fingerprint"])
            assertEquals("Synthetic comment",body["comments"]);assertEquals(true,body["acknowledge_warnings"])
            assertFalse(body.containsKey("diet_plan"));assertEquals("Bearer access-one",request.getHeader("Authorization"))
        } finally {server.shutdown()}
    }

    @Test fun revisionCopiesSnapshotAndChangesOnlyExplicitInstructions()=runTest {
        val server=MockWebServer();val tokens=DoctorTestTokens();val plan=doctorPlan()
        try {
            server.enqueue(json(mapOf("revision" to plan)))
            repo(server,tokens).decide(plan,ReviewAction.REVISE,"Synthetic correction","Comment",false,"Instruction one\nInstruction two")
            val body=Gson().fromJson(server.takeRequest().body.readUtf8(),Map::class.java)
            val diet=body["diet_plan"] as Map<*,*>
            assertEquals("original",diet["preserved"]);assertEquals(listOf("Instruction one","Instruction two"),diet["doctor_instructions"])
            assertFalse(plan.dietPlan!!.containsKey("doctor_instructions"))
        } finally {server.shutdown()}
    }

    @Test fun missingFingerprintAndRevisionReasonNeverSendDecision()=runTest {
        val server=MockWebServer();val repository=repo(server,DoctorTestTokens())
        try {
            assertEquals(DoctorError.CONFLICT,(repository.decide(doctorPlan().copy(contentFingerprint=null),ReviewAction.APPROVE,"","",true,"") as DoctorResult.Failure).kind)
            for(action in listOf(ReviewAction.REJECT,ReviewAction.REVISE))
                assertEquals(DoctorError.INPUT,(repository.decide(doctorPlan(),action,"","",false,"") as DoctorResult.Failure).kind)
            assertEquals(DoctorError.INPUT,(repository.decide(doctorPlan(),ReviewAction.APPROVE,"","",true,"Unsaved new instruction") as DoctorResult.Failure).kind)
            assertEquals(0,server.requestCount)
        } finally {server.shutdown()}
    }

    @Test fun conflictIsReturnedWithoutReplayingDecision()=runTest {
        val server=MockWebServer()
        try {
            server.enqueue(MockResponse().setResponseCode(409).setBody("{\"detail\":\"Version changed\"}"))
            assertEquals(DoctorError.CONFLICT,(repo(server,DoctorTestTokens()).decide(doctorPlan(),ReviewAction.APPROVE,"","",true,"") as DoctorResult.Failure).kind)
            assertEquals(1,server.requestCount)
        } finally {server.shutdown()}
    }

    @Test fun expiredJwtRefreshReplaysTheIdenticalBoundDecisionOnce()=runTest {
        val server=MockWebServer();val tokens=DoctorTestTokens()
        try {
            server.enqueue(MockResponse().setResponseCode(401));server.enqueue(json(mapOf("access" to "access-refreshed")))
            server.enqueue(json(mapOf("review" to mapOf("id" to 10))))
            assertTrue(repo(server,tokens).decide(doctorPlan(),ReviewAction.APPROVE,"","",true,"") is DoctorResult.Success)
            val initial=server.takeRequest();assertEquals("/api/auth/token/refresh/",server.takeRequest().path)
            val retry=server.takeRequest();assertEquals(initial.path,retry.path);assertEquals(initial.body.readUtf8(),retry.body.readUtf8())
            assertEquals("Bearer access-refreshed",retry.getHeader("Authorization"));assertEquals(3,server.requestCount)
        } finally {server.shutdown()}
    }

    @Test fun repeated401ClearsOnlyDoctorSessionAndStops()=runTest {
        val server=MockWebServer();val tokens=DoctorTestTokens()
        try {
            server.enqueue(MockResponse().setResponseCode(401));server.enqueue(json(mapOf("access" to "refreshed")));server.enqueue(MockResponse().setResponseCode(401))
            assertTrue(repo(server,tokens).profile() is DoctorResult.Failure)
            assertNull(tokens.access);assertEquals(3,server.requestCount)
        } finally {server.shutdown()}
    }

    @Test fun refreshOutagePreservesDoctorSessionForExplicitRetry()=runTest {
        val server=MockWebServer();val tokens=DoctorTestTokens()
        try {
            server.enqueue(MockResponse().setResponseCode(401));server.enqueue(MockResponse().setResponseCode(503))
            assertEquals(DoctorError.NETWORK,(repo(server,tokens).profile() as DoctorResult.Failure).kind)
            assertEquals("refresh-one",tokens.refresh);assertEquals(2,server.requestCount)
        } finally {server.shutdown()}
    }

    @Test fun redirectsNeverCarryDoctorPasswordOrBearerToAnotherEndpoint()=runTest {
        val server=MockWebServer();val target=MockWebServer();val tokens=DoctorTestTokens()
        try {
            target.start();server.enqueue(MockResponse().setResponseCode(307).addHeader("Location",target.url("/steal")))
            assertTrue(repo(server,tokens).login("doctor@example.invalid","synthetic-secret") is DoctorResult.Failure)
            assertEquals(0,target.requestCount)
            tokens.access="access-one";tokens.refresh="refresh-one"
            server.enqueue(MockResponse().setResponseCode(307).addHeader("Location",target.url("/steal")))
            assertTrue(repo(server,tokens).profile() is DoctorResult.Failure);assertEquals(0,target.requestCount)
        } finally {server.shutdown();target.shutdown()}
    }

    @Test fun delayedDoctorResponseCannotSurviveLogoutOrSameAccountRelogin()=runTest {
        val server=MockWebServer();val tokens=DoctorTestTokens();val started=CountDownLatch(1);val release=CountDownLatch(1)
        server.dispatcher=object:Dispatcher(){override fun dispatch(request:RecordedRequest):MockResponse {
            started.countDown();check(release.await(5,TimeUnit.SECONDS));return json(doctorProfile())
        }}
        try {
            val repository=repo(server,tokens)
            val job=async { repository.profile() }
            testScheduler.runCurrent();assertTrue(started.await(5,TimeUnit.SECONDS))
            repository.logout();tokens.saveTokens("new-same-user","new-refresh");release.countDown()
            assertEquals(DoctorError.SESSION_CHANGED,(job.await() as DoctorResult.Failure).kind)
        } finally {release.countDown();server.shutdown()}
    }

    @Test fun credentialUploadIsBoundedPrivateMultipartWithRevision()=runTest {
        val server=MockWebServer();val tokens=DoctorTestTokens();val repository=repo(server,tokens)
        try {
            assertEquals(DoctorError.INPUT,(repository.upload(3,ByteArray(DoctorRepository.MAX_CREDENTIAL_BYTES+1),"application/pdf") as DoctorResult.Failure).kind)
            assertEquals(DoctorError.INPUT,(repository.upload(3,byteArrayOf(1),"image/svg+xml") as DoctorResult.Failure).kind)
            server.enqueue(json(doctorProfile("PENDING")));repository.upload(3,"synthetic-only".toByteArray(),"application/pdf")
            val request=server.takeRequest();assertEquals("PATCH",request.method);assertEquals("/doctor/profile/update",request.path)
            val body=request.body.readUtf8();assertTrue(body.contains("expected_revision"));assertTrue(body.contains("degree_certificate"));assertTrue(body.contains("credential.pdf"))
            assertEquals(1,server.requestCount)
        } finally {server.shutdown()}
    }

    @Test fun deniedReadAndMalformedResponseDoNotReturnDoctorData()=runTest {
        val server=MockWebServer();val repository=repo(server,DoctorTestTokens())
        try {
            for(code in listOf(403,404)) {server.enqueue(MockResponse().setResponseCode(code).setBody("hidden patient"))
                val result=repository.detail(42) as DoctorResult.Failure;assertEquals(DoctorError.DENIED,result.kind);assertFalse(result.message.contains("hidden patient"))}
            server.enqueue(MockResponse().setHeader("Content-Type","application/json").setBody("{broken"))
            assertTrue(repository.profile() is DoctorResult.Failure)
        } finally {server.shutdown()}
    }
}
