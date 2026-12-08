package com.example.vedaahar.agentic

import android.accessibilityservice.AccessibilityService
import android.graphics.Bitmap
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.*
import com.example.vedaahar.network.dto.*
import com.example.vedaahar.assessment.*
import com.example.vedaahar.profile.*
import com.example.vedaahar.voice.NativeVoiceQuestions
import com.example.vedaahar.prakriti.generatePrakritiResult
import com.example.vedaahar.vikriti.generateVikritiResult
import com.example.vedaahar.agni.generateAgniResult
import com.example.vedaahar.ui.theme.VedAaharTheme
import com.google.gson.*
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import retrofit2.Response
import retrofit2.http.*
import java.io.File
import java.util.UUID

interface PhaseThreeWorkflowApi {
    @PUT("api/profile/") suspend fun profile(@Body body:JsonObject):Response<JsonObject>
    @POST("api/agentic/doctor/assignments/") suspend fun assign(@Body body:JsonObject):Response<JsonObject>
    @POST("api/agentic/doctor/plans/{id}/approve/") suspend fun approve(@Path("id") id:Long,@Body body:JsonObject):Response<JsonObject>
    @POST("api/agentic/doctor/plans/{id}/request-changes/") suspend fun revise(@Path("id") id:Long,@Body body:JsonObject):Response<JsonObject>
}
private class PhaseThreeTokens:TokenStorage {
    private var access:String?=null;private var refresh:String?=null
    override fun getAccessToken()=access;override fun getRefreshToken()=refresh
    override fun hasTokens()=access!=null
    override fun saveTokens(accessToken:String,refreshToken:String?) {access=accessToken;refreshToken?.let {refresh=it}}
    override fun clear() {access=null;refresh=null}
}

/** Opt-in, fresh synthetic accounts only; never install/run against the main app. */
@RunWith(AndroidJUnit4::class)
class ApprovedPdfLiveDeviceTest {
    @get:Rule val rule=createComposeRule()
    @Test fun registrationNativeScoringReviewExpiredJwtDownloadPublicOpenShareAndRevision()=runBlocking {
        val instrumentation=InstrumentationRegistry.getInstrumentation()
        val args=InstrumentationRegistry.getArguments()
        Assume.assumeTrue(args.getString("phase3Live")=="1")
        val app=instrumentation.targetContext
        check(app.packageName=="com.vedamrit.stabilizationtest.phase3pdf")
        check(BuildConfig.AGENTIC_API_BASE_URL=="http://127.0.0.1:8000/")
        check(!BuildConfig.AGENTIC_DRAFT_PREVIEW)
        instrumentation.runOnMainSync {
            androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry.getInstance()
                .getActivitiesInStage(androidx.test.runner.lifecycle.Stage.RESUMED)
                .filter {it.packageName==app.packageName}.forEach {
                    it.window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                }
        }
        val evidence=JSONObject().put("synthetic_only",true).put("draft_preview",false).put("run_nonce",args.getString("run_nonce"))
        val stateFile=File(app.cacheDir,"phase3-device-stage.json")
        fun stage(value:String) {evidence.put("stage",value);stateFile.writeText(evidence.toString(2))}
        val tokens=AuthTokenStore(app);tokens.clear()
        var publicUri:android.net.Uri?=null
        val expiredFile=File(app.cacheDir,"phase3-expired.jwt")
        try {
            val auth=ApiClient.authApi()
            val credentials=AuthRequest("phase3-device-${UUID.randomUUID()}@example.invalid","Synthetic-${UUID.randomUUID()}")
            stage("registration");assertEquals(201,auth.register(credentials).code())
            val login=auth.login(credentials);assertEquals(200,login.code())
            tokens.saveTokens(login.body()!!.access,login.body()!!.refresh)
            val owner=PatientSession.currentKey(app)!!
            evidence.put("user_id",owner.substringAfterLast('|').toLong());stage("login")
            val workflow=ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL,tokens,PhaseThreeWorkflowApi::class.java,owner)
            val profile=JsonParser.parseString("""{"name":"Phase Three Device Synthetic","age":34,"gender":"female","height_cm":"164","weight_kg":"58","dietary_preference":"vegetarian","goal":"general wellness","activity_level":"moderate","allergies":[],"food_intolerances":[],"foods_to_avoid":[],"health_conditions":[],"current_medicines":[],"medicine_allergies":[],"medication_restrictions":[],"doctor_restrictions":[],"pregnancy_information":"not_pregnant"}""").asJsonObject
            val saved=workflow.profile(profile);assertEquals(200,saved.code())
            val profileVersion=saved.body()!!.get("profile_version").asString
            PatientProfileStore.save(app,StoredPatientProfile("Phase Three Device Synthetic","34","female","164","58",
                "vegetarian","general wellness","moderate",emptyList(),emptyList(),emptyList(),emptyList(),
                emptyList(),emptyList(),emptyList(),emptyList(),"not_pregnant",profileVersion),owner)
            val answers=NativeVoiceQuestions.all.groupBy {it.component}.mapValues {(_,q)->q.associate {it.id to it.options.first().id}}
            val prakriti=generatePrakritiResult(answers.getValue("prakriti").mapKeys {it.key.toInt()})
            val vikriti=generateVikritiResult(answers.getValue("vikriti"),prakriti.prakritiType)
            val agni=generateAgniResult(answers.getValue("agni").mapKeys {it.key.toInt()})
            val gson=Gson()
            val canonical=gson.fromJson(gson.toJson(mapOf("prakriti" to prakriti,"vikriti" to vikriti,"agni" to agni)),CanonicalAssessmentDto::class.java)
            val api=ApiClient.agenticApi(app)
            stage("native_scoring_sync")
            val assessment=api.persistAssessment(CanonicalAssessmentRequest(mapOf("prakriti_result" to canonical.prakriti,
                "vikriti_result" to canonical.vikriti,"agni_result" to canonical.agni),UUID.randomUUID().toString()))
            assertEquals(201,assessment.code());val assessed=assessment.body()!!
            assertTrue(AssessmentSyncStore(app,owner).replace(null,AssessmentSyncRecord(raw=gson.toJson(assessed),
                status=AssessmentSyncStatus.SYNCED,ready=true,localChanges=false,serverId=assessed.id,
                serverVersion=assessed.assessmentVersion),restoreComponents=true))
            stage("real_ai_rag_generation")
            val generated=api.generatePlan(AgenticPlanRequest(emptyMap(),canonical,7,assessed.id,assessed.assessmentVersion,
                profileVersion,UUID.randomUUID().toString()))
            assertEquals(201,generated.code());val pending=generated.body()!!
            assertTrue(pending.inputsCurrent);assertEquals("retrieved",pending.ragStatus?.get("status"))
            val displayed=mutableStateOf(pending)
            rule.setContent {VedAaharTheme {Column(Modifier.verticalScroll(rememberScrollState())) {PatientDraftPdfActions(displayed.value)}}}
            rule.onNodeWithText("Download Approved PDF").assertDoesNotExist()
            suspend fun role(role:String):Pair<PhaseThreeWorkflowApi,AgenticApi> {
                val response=auth.login(AuthRequest(args.getString(role+"_username")!!,args.getString(role+"_password")!!))
                assertEquals(200,response.code());val storage=PhaseThreeTokens();storage.saveTokens(response.body()!!.access,response.body()!!.refresh)
                return ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL,storage,PhaseThreeWorkflowApi::class.java) to
                    ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL,storage,AgenticApi::class.java)
            }
            stage("doctor_assignment")
            val administrator=role("admin").first
            assertEquals(201,administrator.assign(JsonObject().apply {addProperty("patient_profile",saved.body()!!.get("id").asLong);addProperty("doctor",args.getString("doctor_id")!!.toLong())}).code())
            val (doctor,doctorApi)=role("doctor")
            val reviewed=doctorApi.plan(pending.id);assertEquals(200,reviewed.code())
            val reviewBody=JsonObject().apply {addProperty("version",reviewed.body()!!.version);addProperty("content_fingerprint",reviewed.body()!!.contentFingerprint);addProperty("acknowledge_warnings",true)}
            stage("doctor_approval");assertEquals(200,doctor.approve(pending.id,reviewBody).code())
            val plan=api.plan(pending.id).body()!!;assertTrue(approvedPdfEligible(plan))
            rule.runOnIdle {displayed.value=plan}
            val deadline=System.currentTimeMillis()+30000
            while (!expiredFile.isFile && System.currentTimeMillis()<deadline) Thread.sleep(100)
            check(expiredFile.isFile) {"Signed expired-token fixture was not supplied"}
            val expired=expiredFile.readText().trim();tokens.saveTokens(expired,tokens.getRefreshToken())
            val approvedApi=ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL,tokens,ApprovedPdfApi::class.java,owner)
            val repository=ApprovedPdfRepository(approvedApi,{tokens.getAccessToken()},{PatientSession.currentKey(app)==owner})
            stage("expired_jwt_refresh_and_download")
            val response=repository.download(plan);assertTrue(response is AgenticApiResult.Success)
            val bytes=(response as AgenticApiResult.Success).value
            assertTrue("Access token was not refreshed",expired!=tokens.getAccessToken());evidence.put("expired_jwt_refreshed",true)
            File(app.cacheDir,"phase3-device-approved.pdf").writeBytes(bytes)
            evidence.put("pdf_sha256",pdfSha256(bytes)).put("pdf_bytes",bytes.size).put("plan_version",plan.version)
            val store=PatientPdfStore(app,owner,approvedReports=true)
            val exports=PublicPdfDownloads(app,owner,approvedReports=true)
            stage("ui_download_public_export")
            rule.onNodeWithText("Download Approved PDF").performScrollTo().performClick()
            rule.waitUntil(60000) {runCatching {exports.latest()!=null && store.latest()!=null}.getOrDefault(false)}
            val record=store.latest()!!;val public=exports.latest()!!;publicUri=android.net.Uri.parse(public.uri)
            assertTrue(record.approved);assertTrue(public.displayName.startsWith("VedAmrit_Approved_"))
            assertArrayEquals(bytes,app.contentResolver.openInputStream(publicUri!!)!!.use {it.readBytes()})
            val descriptor=app.contentResolver.openFileDescriptor(publicUri!!,"r")!!
            PdfRenderer(descriptor).use {renderer ->
                evidence.put("pdf_pages",renderer.pageCount)
                for (index in 0 until renderer.pageCount) renderer.openPage(index).use {page ->
                    val bitmap=Bitmap.createBitmap(page.width*2,page.height*2,Bitmap.Config.ARGB_8888)
                    bitmap.eraseColor(android.graphics.Color.WHITE);page.render(bitmap,null,null,PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                    File(app.cacheDir,"phase3-pdf-page-${index+1}.png").outputStream().use {bitmap.compress(Bitmap.CompressFormat.PNG,100,it)}
                    bitmap.recycle()
                }
            }
            rule.waitForIdle()
            File(app.cacheDir,"phase3-approved-actions.png").outputStream().use {rule.onRoot().captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG,100,it)}
            stage("share_chooser")
            rule.onNodeWithText("Share PDF").performScrollTo().performClick()
            Thread.sleep(1000)
            evidence.put("share_foreground_package",instrumentation.uiAutomation.rootInActiveWindow?.packageName?.toString())
            instrumentation.uiAutomation.performGlobalAction(AccessibilityService.GLOBAL_ACTION_BACK)
            Thread.sleep(700)
            evidence.put("share_chooser_cancelled",true)
            stage("open_pdf")
            rule.onNodeWithText("Open PDF").performScrollTo().performClick()
            Thread.sleep(1200)
            val automation=instrumentation.uiAutomation
            automation.serviceInfo=automation.serviceInfo.apply {
                flags=flags or android.accessibilityservice.AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS
            }
            var selectedViewer=false
            for (attempt in 0 until 15) {
                val roots=automation.windows.mapNotNull {it.root} + listOfNotNull(automation.rootInActiveWindow)
                val choice=roots.flatMap {it.findAccessibilityNodeInfosByText("PDF viewer")}.firstOrNull()
                    ?: roots.flatMap {it.findAccessibilityNodeInfosByText("Browser")}.firstOrNull()
                if (choice!=null) {
                    var target:android.view.accessibility.AccessibilityNodeInfo=choice
                    var depth=0
                    while (!target.isClickable && depth++<5) target=target.parent ?: break
                    selectedViewer=target.performAction(android.view.accessibility.AccessibilityNodeInfo.ACTION_CLICK)
                    if (selectedViewer) break
                }
                Thread.sleep(200)
            }
            evidence.put("open_viewer_selection_invoked",selectedViewer)
            Thread.sleep(1200)
            evidence.put("open_foreground_package",instrumentation.uiAutomation.rootInActiveWindow?.packageName?.toString())
            evidence.put("open_window_packages",org.json.JSONArray(automation.windows.mapNotNull {it.root?.packageName?.toString()}.distinct()))
            instrumentation.uiAutomation.takeScreenshot()?.let {bitmap ->File(app.cacheDir,"phase3-open.png").outputStream().use {bitmap.compress(Bitmap.CompressFormat.PNG,100,it)}}
            // OEM viewer handoff may destroy the instrumentation host. Verify the
            // subsequent server/policy invalidation without relying on that host.
            stage("revision_invalidates_download")
            assertEquals(201,doctor.revise(plan.id,reviewBody.apply {addProperty("feedback","Synthetic revision after export")}).code())
            assertEquals(AgenticApiErrorType.ReportNotReady,(repository.verifyCurrent(plan,record.pdfSha256) as AgenticApiResult.Error).type)
            val changed=api.plan(plan.id).body()!!
            assertFalse(approvedPdfEligible(changed))
            assertEquals("CHANGES_REQUESTED",changed.doctorStatus)
            evidence.put("native_questions",NativeVoiceQuestions.all.size).put("public_export_verified",true)
                .put("open_action_invoked",true).put("share_action_invoked",true).put("passed",true)
            stage("complete")
        } catch (error:Throwable) {
            evidence.put("passed",false).put("failure_type",error.javaClass.simpleName);stateFile.writeText(evidence.toString(2));throw error
        } finally {
            publicUri?.let {app.contentResolver.delete(it,null,null)}
            expiredFile.delete();tokens.clear()
        }
    }
}
