package com.example.vedaahar.network

import com.example.vedaahar.auth.AuthRepository
import com.example.vedaahar.agentic.AgenticApiResult
import com.example.vedaahar.doctor.data.*
import com.example.vedaahar.network.dto.*
import com.example.vedaahar.voice.NativeVoiceQuestions
import com.example.vedaahar.prakriti.generatePrakritiResult
import com.example.vedaahar.vikriti.generateVikritiResult
import com.example.vedaahar.agni.generateAgniResult
import com.google.gson.*
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.async
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import okhttp3.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.mockwebserver.*
import org.junit.*
import org.junit.Assert.*
import retrofit2.Response
import retrofit2.http.*
import java.io.File
import java.util.UUID

interface ReleaseWorkflowApi {
    @PUT("api/profile/") suspend fun saveProfile(@Body profile:JsonObject):Response<JsonObject>
    @GET("api/profile/") suspend fun rawProfile(@Header("Authorization") bearer:String):Response<JsonObject>
    @POST("api/agentic/doctor/assignments/") suspend fun assign(@Body value:JsonObject):Response<JsonObject>
    @POST("api/care/admin/doctors/{id}/verify/") suspend fun verify(@Path("id") id:Long,@Body value:JsonObject):Response<JsonObject>
    @POST("api/care/admin/doctors/{id}/suspend/") suspend fun suspendDoctor(@Path("id") id:Long,@Body value:JsonObject):Response<JsonObject>
}

/** Actual release ApiClient -> verified local TLS -> trusted loopback proxy ->
 * non-debug Django release profile -> disposable PostgreSQL. No public host.
 */
class ReleaseAuthenticationIntegrationTest {
    private lateinit var server:MockWebServer
    private lateinit var base:String
    private lateinit var root:File
    private var properties=emptyMap<String,String?>()
    private val nonce=UUID.randomUUID().toString().replace("-","")
    private fun identity(label:String)="phase6-$label-$nonce@example.invalid"
    private fun password()="Synthetic-${UUID.randomUUID()}!"
    private fun <T> body(response:Response<T>,code:Int=200):T {
        assertEquals("Unexpected API status",code,response.code())
        return requireNotNull(response.body()) {"Required API payload missing"}
    }
    @Before fun start() {
        assertFalse(com.example.vedaahar.BuildConfig.DEBUG)
        root=File(requireNotNull(System.getProperty("vedamrit.phase6.root")))
        val proof=JsonParser.parseString(File(root,"release-server.json").readText()).asJsonObject
        assertFalse(proof.get("debug").asBoolean);assertTrue(proof.get("rate_limits").asBoolean)
        val backendPort=proof.get("port").asInt
        require(backendPort in 1024..65535)
        properties=listOf("javax.net.ssl.trustStore","javax.net.ssl.trustStoreType","javax.net.ssl.trustStorePassword").associateWith(System::getProperty)
        ReleaseTestCertificates.trustFixtureRoot()
        val backend=OkHttpClient.Builder().followRedirects(false).retryOnConnectionFailure(false)
            .readTimeout(240,java.util.concurrent.TimeUnit.SECONDS).build()
        val clientIp="198.51.100.${(nonce.hashCode().toLong().and(0x7fffffff)%200)+20}"
        server=ReleaseTestCertificates.server("valid")
        server.dispatcher=object:okhttp3.mockwebserver.Dispatcher() {
            override fun dispatch(incoming:RecordedRequest):MockResponse {
                val path=requireNotNull(incoming.path)
                val method=requireNotNull(incoming.method)
                val bytes=incoming.body.readByteArray()
                val request=Request.Builder().url("http://127.0.0.1:$backendPort$path")
                    .header("Host","release.vedamrit.test").header("X-Forwarded-Proto","https").header("X-Forwarded-For",clientIp)
                for(name in listOf("Authorization","Content-Type","Accept","Idempotency-Key"))
                    incoming.getHeader(name)?.let {request.header(name,it)}
                request.method(method,if(method in setOf("GET","HEAD")) null else bytes.toRequestBody(incoming.getHeader("Content-Type")?.toMediaType()))
                return backend.newCall(request.build()).execute().use {response ->
                    MockResponse().setResponseCode(response.code).apply {
                        for(name in listOf("Content-Type","Cache-Control","Retry-After","X-Content-Type-Options")) response.header(name)?.let {setHeader(name,it)}
                        setBody(okio.Buffer().write(response.body?.bytes() ?: byteArrayOf()))
                    }
                }
            }
        }
        base=server.tlsUrl().toString()
    }
    @After fun stop() {
        if(::server.isInitialized)server.shutdown()
        properties.forEach{(key,value)->if(value==null)System.clearProperty(key) else System.setProperty(key,value)}
    }
    private suspend fun account(label:String):Pair<AuthRequest,ReleaseFixtureTokens> {
        val request=AuthRequest(identity(label),password());val tokens=ReleaseFixtureTokens();val repository=AuthRepository(ApiClient.createAuthApi(base),tokens)
        assertTrue(repository.register(request.identifier,request.password) is AgenticApiResult.Success);assertFalse(tokens.hasTokens())
        assertTrue(repository.login(request.identifier,request.password) is AgenticApiResult.Success)
        return request to tokens
    }
    private fun <T> api(tokens:TokenStorage,type:Class<T>)=ApiClient.createAuthenticatedApi(base,tokens,type)

    @Test fun releaseSessionRefreshLogoutPasswordChangeAndAllDeviceRevocationOverTls()=runBlocking {
        val (request,tokens)=account("lifecycle")
        val auth=ApiClient.createAuthApi(base)
        val repository=AuthRepository(auth,tokens)
        assertEquals(200,api(tokens,ProfileApi::class.java).profile().code())
        assertTrue(repository.refreshSession() is AgenticApiResult.Success)
        val second=body(auth.login(request));val old=tokens.snapshot()
        val logout=ApiClient.createAuthApiService(base,SessionLogoutApi::class.java)
        assertEquals(204,logout.logout(TokenRefreshRequest(old.refresh!!)).code());repository.logout()
        val raw=ApiClient.createAuthApiService(base,ReleaseWorkflowApi::class.java)
        assertEquals(401,raw.rawProfile("Bearer ${old.access}").also{it.errorBody()?.close()}.code())
        assertEquals(401,auth.refresh(TokenRefreshRequest(old.refresh!!)).also{it.errorBody()?.close()}.code())
        assertEquals(200,raw.rawProfile("Bearer ${second.access}").code())
        assertTrue(repository.login(request.identifier,request.password) is AgenticApiResult.Success)
        val replacement=password()
        assertEquals(204,api(tokens,SessionSecurityApi::class.java).changePassword(PasswordChangeRequest(request.password,replacement)).code())
        assertEquals(401,auth.refresh(TokenRefreshRequest(second.refresh)).also{it.errorBody()?.close()}.code())
        tokens.clear();assertTrue(repository.login(request.identifier,replacement) is AgenticApiResult.Success)
        val third=body(auth.login(AuthRequest(request.identifier,replacement)))
        assertEquals(204,api(tokens,SessionSecurityApi::class.java).logoutAll().code())
        assertEquals(401,raw.rawProfile("Bearer ${third.access}").also{it.errorBody()?.close()}.code())
        assertEquals(401,auth.refresh(TokenRefreshRequest(third.refresh)).also{it.errorBody()?.close()}.code())
    }

    @Test fun releaseDefaultAccountRateLimitReturns429AndRetryAfterOverTls()=runBlocking {
        val auth=ApiClient.createAuthApi(base);val request=AuthRequest(identity("unknown-rate"),password())
        repeat(5) {assertEquals(400,auth.login(request).also{it.errorBody()?.close()}.code())}
        val throttled=auth.login(request);assertEquals(429,throttled.code());throttled.errorBody()?.close()
        assertTrue((throttled.headers()["Retry-After"]?.toIntOrNull() ?: 0)>0)
        assertTrue(throttled.headers()["Cache-Control"]!!.contains("no-store"))
    }

    @Test fun concurrentLoginAndRefreshStayConsistentAndRevocableOverTls()=runBlocking {
        val (credentials,tokens)=account("concurrent")
        val auth=ApiClient.createAuthApi(base)
        val originalRefresh=tokens.getRefreshToken()!!
        val access=mutableListOf(tokens.getAccessToken()!!)
        val refresh=mutableListOf(originalRefresh)
        repeat(3) {
            val gate=CompletableDeferred<Unit>()
            val login=async(Dispatchers.IO) {gate.await();auth.login(credentials)}
            val renewed=async(Dispatchers.IO) {gate.await();auth.refresh(TokenRefreshRequest(originalRefresh))}
            gate.complete(Unit)
            val loggedIn=body(login.await());val refreshed=body(renewed.await())
            access.add(loggedIn.access);access.add(refreshed.access);refresh.add(loggedIn.refresh)
        }
        val latest=ReleaseFixtureTokens().apply {saveTokens(access.last(),originalRefresh)}
        assertEquals(204,api(latest,SessionSecurityApi::class.java).logoutAll().code())
        val raw=ApiClient.createAuthApiService(base,ReleaseWorkflowApi::class.java)
        for(token in access)assertEquals(401,raw.rawProfile("Bearer $token").also{it.errorBody()?.close()}.code())
        for(token in refresh)assertEquals(401,auth.refresh(TokenRefreshRequest(token)).also{it.errorBody()?.close()}.code())
    }

    @Test fun releaseRegisteredDoctorReviewRevisionApprovedPdfAndSuspensionOverTls()=runBlocking {
        val verifierFixture=JsonParser.parseString(File(root,"release-fixtures.private.json").readText()).asJsonObject
        val auth=ApiClient.createAuthApi(base);val verifierTokens=ReleaseFixtureTokens()
        val verifierLogin=body(auth.login(AuthRequest(verifierFixture["verifier_identifier"].asString,verifierFixture["verifier_password"].asString)))
        verifierTokens.saveTokens(verifierLogin.access,verifierLogin.refresh)
        val admin=api(verifierTokens,ReleaseWorkflowApi::class.java)
        val doctorAuth=ApiClient.createAuthApiService(base,DoctorAuthApi::class.java)
        val doctorCredentials=DoctorRegistration("Phase Six Synthetic Reviewer","91"+System.currentTimeMillis().toString().takeLast(8),identity("doctor"),password(),
            "TEST-P6-$nonce","Synthetic council","IN synthetic jurisdiction",listOf("Synthetic BAMS evidence"),"Ayurveda",3,"Synthetic clinic","0")
        assertEquals(202,doctorAuth.register(doctorCredentials).code())
        val doctorLogin=body(doctorAuth.login(DoctorLoginRequest(doctorCredentials.email,doctorCredentials.password)))
        val doctorTokens=ReleaseFixtureTokens();doctorTokens.saveTokens(doctorLogin.access!!,doctorLogin.refresh)
        val doctor=api(doctorTokens,DoctorApi::class.java)
        var profile=body(doctor.profile());assertFalse(profile.canReview)
        assertEquals(403,doctor.reports("ALL",1).also{it.errorBody()?.close()}.code())
        val credential=File(root,"synthetic-release-credential.pdf").readBytes()
        profile=body(doctor.uploadCredential(profile.revision.toString().toRequestBody("text/plain".toMediaType()),
            MultipartBody.Part.createFormData("degree_certificate","synthetic.pdf",credential.toRequestBody("application/pdf".toMediaType()))))
        profile=body(doctor.submit(DoctorSubmission(profile.revision,"Independent synthetic evidence requested.")))
        val evidence=JsonParser.parseString("""{"reason":"Authorized synthetic credential review","credential_review":{"evidence_references":["https://council.example.invalid/phase6-controlled-fixture"],"registration_checked":true,"qualifications_checked":true,"profile_claims_checked":true,"affiliations_checked":true}}""").asJsonObject
        evidence.addProperty("expected_revision",profile.revision);assertEquals(200,admin.verify(profile.id,evidence).code())
        profile=body(doctor.profile());assertTrue(profile.canReview)
        val (_,patientTokens)=account("review-patient")
        val patientWorkflow=api(patientTokens,ReleaseWorkflowApi::class.java)
        val patientProfile=body(patientWorkflow.saveProfile(JsonParser.parseString("""{"name":"Phase Six Synthetic Patient","age":34,"gender":"female","height_cm":"164","weight_kg":"58","dietary_preference":"vegetarian","goal":"general wellness","activity_level":"moderate","allergies":[],"food_intolerances":[],"foods_to_avoid":[],"health_conditions":[],"current_medicines":[],"medicine_allergies":[],"medication_restrictions":[],"doctor_restrictions":[],"pregnancy_information":"not_pregnant"}""").asJsonObject))
        val answers=NativeVoiceQuestions.all.groupBy{it.component}.mapValues{(_,q)->q.associate{it.id to it.options.first().id}}
        val prakriti=generatePrakritiResult(answers.getValue("prakriti").mapKeys{it.key.toInt()})
        val vikriti=generateVikritiResult(answers.getValue("vikriti"),prakriti.prakritiType)
        val agni=generateAgniResult(answers.getValue("agni").mapKeys{it.key.toInt()})
        val gson=Gson();val canonical=gson.fromJson(gson.toJson(mapOf("prakriti" to prakriti,"vikriti" to vikriti,"agni" to agni)),CanonicalAssessmentDto::class.java)
        val patient=api(patientTokens,AgenticApi::class.java)
        val assessment=body(patient.persistAssessment(CanonicalAssessmentRequest(mapOf("prakriti_result" to canonical.prakriti,"vikriti_result" to canonical.vikriti,"agni_result" to canonical.agni),UUID.randomUUID().toString())),201)
        val plan=body(patient.generatePlan(AgenticPlanRequest(emptyMap(),canonical,7,assessment.id,assessment.assessmentVersion,patientProfile["profile_version"].asString,UUID.randomUUID().toString())),201)
        assertEquals("retrieved",plan.ragStatus?.get("status"))
        assertEquals(201,admin.assign(JsonObject().apply {addProperty("patient_profile",patientProfile["id"].asLong);addProperty("doctor",profile.id)}).code())
        val pdf=api(patientTokens,ApprovedPdfApi::class.java)
        assertEquals(409,pdf.download(plan.id,plan.version,plan.contentFingerprint!!).also{it.errorBody()?.close()}.code())
        val reviewed=body(doctor.detail(plan.id))
        val corrected=reviewed.dietPlan!!.toMutableMap().apply {put("doctor_instructions",listOf("Synthetic instruction correction only."))}
        val revision=body(doctor.revise(plan.id,DoctorDecision(reviewed.version,reviewed.contentFingerprint!!,"Synthetic correction requested.","Synthetic review.",true,corrected)),201).revision!!
        val current=body(doctor.detail(revision.id))
        assertEquals(409,doctor.approve(plan.id,DoctorDecision(reviewed.version,reviewed.contentFingerprint!!,"","Stale review rejected.",true)).also{it.errorBody()?.close()}.code())
        assertEquals(200,doctor.approve(current.id,DoctorDecision(current.version,current.contentFingerprint!!,"","Synthetic current report approved.",true)).code())
        val approved=body(patient.plan(current.id));assertTrue(approved.approvalCurrent)
        assertEquals(listOf(2,1),body(doctor.history(current.id,1)).results.map{it.version})
        val downloaded=body(pdf.download(approved.id,approved.version,approved.contentFingerprint!!)).use{it.bytes()}
        assertTrue(downloaded.size>1000&&downloaded.copyOfRange(0,4).toString(Charsets.US_ASCII)=="%PDF")
        File(root,"release-tls-approved.pdf").writeBytes(downloaded)
        val (_,otherTokens)=account("other-patient")
        assertEquals(404,api(otherTokens,AgenticApi::class.java).plan(approved.id).also{it.errorBody()?.close()}.code())
        assertEquals(403,api(otherTokens,DoctorApi::class.java).reports("ALL",1).also{it.errorBody()?.close()}.code())
        profile=body(doctor.profile())
        assertEquals(200,admin.suspendDoctor(profile.id,JsonObject().apply {addProperty("expected_revision",profile.revision);addProperty("reason","Synthetic suspension verification.")}).code())
        assertEquals(403,doctor.reports("ALL",1).also{it.errorBody()?.close()}.code())
        assertFalse(body(patient.plan(approved.id)).approvalCurrent)
        assertEquals(409,pdf.download(approved.id,approved.version,approved.contentFingerprint!!).also{it.errorBody()?.close()}.code())
        File(root,"release-tls-workflow.json").writeText(JsonObject().apply {
            addProperty("synthetic_only",true);addProperty("tls_verified",true);addProperty("real_graph_rag",true);addProperty("native_questions",NativeVoiceQuestions.all.size)
            addProperty("registration_privacy",true);addProperty("independent_verification",true);addProperty("revision_versions",2)
            addProperty("approved_pdf_bytes",downloaded.size);addProperty("suspension_denied",true);addProperty("passed",true)
        }.toString())
    }
}
