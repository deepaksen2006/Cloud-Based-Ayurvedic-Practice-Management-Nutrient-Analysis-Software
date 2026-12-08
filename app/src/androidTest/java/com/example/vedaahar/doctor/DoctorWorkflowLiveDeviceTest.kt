package com.example.vedaahar.doctor

import android.content.ContentValues
import android.graphics.Color
import android.graphics.Paint
import android.graphics.pdf.PdfDocument
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import android.provider.MediaStore
import android.view.accessibility.AccessibilityNodeInfo
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.doctor.data.*
import com.example.vedaahar.doctor.ui.DoctorModuleRoute
import com.example.vedaahar.network.*
import com.example.vedaahar.network.dto.*
import com.example.vedaahar.agentic.*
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
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.UUID

interface PhaseFourAcceptanceApi {
    @PUT("api/profile/") suspend fun profile(@Body body:JsonObject):Response<JsonObject>
    @POST("api/agentic/doctor/assignments/") suspend fun assign(@Body body:JsonObject):Response<JsonObject>
    @POST("api/care/admin/doctors/{id}/verify/") suspend fun verify(@Path("id") id:Long,@Body body:JsonObject):Response<JsonObject>
    @POST("api/care/admin/doctors/{id}/suspend/") suspend fun suspendDoctor(@Path("id") id:Long,@Body body:JsonObject):Response<JsonObject>
}
private class PhaseFourTokens:TokenStorage {
    private var access:String?=null;private var refresh:String?=null
    override fun getAccessToken()=access
    override fun getRefreshToken()=refresh
    override fun hasTokens()=access!=null
    override fun saveTokens(accessToken:String,refreshToken:String?) {access=accessToken;refresh=refreshToken}
    override fun clear(){access=null;refresh=null}
}

/** Real doctor Compose module + real owned Django. Fresh isolated package only. */
@RunWith(AndroidJUnit4::class)
class DoctorWorkflowLiveDeviceTest {
    @get:Rule val rule=createComposeRule()
    private fun click(tag:String) {
        waitTag(tag)
        val node=rule.onNodeWithTag(tag)
        if(tag=="doctor-confirm-decision") node.performClick() else node.performScrollTo().performClick()
    }
    private fun fill(tag:String,value:String) {waitTag(tag);rule.onNodeWithTag(tag).performScrollTo().performTextReplacement(value)}
    private fun waitTag(tag:String,timeout:Long=30000) {rule.waitUntil(timeout){runCatching{rule.onAllNodesWithTag(tag).fetchSemanticsNodes().isNotEmpty()}.getOrDefault(false)}}
    private fun waitText(text:String) {rule.waitUntil(30000){runCatching{rule.onAllNodesWithText(text).fetchSemanticsNodes().isNotEmpty()}.getOrDefault(false)}}

    @Test fun registerSubmitVerifyReviewReviseRejectApproveDownloadAndSuspend()=runBlocking {
        val instrumentation=InstrumentationRegistry.getInstrumentation();val args=InstrumentationRegistry.getArguments()
        Assume.assumeTrue(args.getString("phase4Live")=="1")
        val app=instrumentation.targetContext
        val expectedPackage=if(args.getString("phase5Live")=="1") "com.vedamrit.stabilizationtest.phase5session" else "com.vedamrit.stabilizationtest.phase4doctor"
        check(app.packageName==expectedPackage)
        check(BuildConfig.AGENTIC_API_BASE_URL=="http://127.0.0.1:8000/"&&!BuildConfig.AGENTIC_DRAFT_PREVIEW)
        instrumentation.runOnMainSync {
            androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry.getInstance()
                .getActivitiesInStage(androidx.test.runner.lifecycle.Stage.RESUMED)
                .filter{it.packageName==app.packageName}.forEach{it.window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)}
        }
        val automation=instrumentation.uiAutomation
        automation.serviceInfo=automation.serviceInfo.apply {flags=flags or android.accessibilityservice.AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS}
        val record=JSONObject().put("synthetic_only",true).put("draft_preview",false).put("run_nonce",args.getString("run_nonce"))
        val stateFile=File(app.cacheDir,"phase4-device-stage.json")
        fun stage(value:String){record.put("stage",value);stateFile.writeText(record.toString(2))}
        val patientTokens=AuthTokenStore(app);val doctorTokens=DoctorRepository.tokens(app)
        patientTokens.clear();doctorTokens.clear()
        var credentialUri:android.net.Uri?=null
        val expiredFile=File(app.cacheDir,"phase4-expired.jwt")
        try {
            stage("doctor_registration_ui")
            val nonce=UUID.randomUUID().toString().replace("-","").take(12)
            val doctorEmail="phase4-doctor-$nonce@example.invalid";val doctorPassword="Synthetic-${UUID.randomUUID()}!"
            rule.setContent {VedAaharTheme {DoctorModuleRoute(onBack={})}}
            click("doctor-show-register")
            for((tag,value) in listOf("doctor-name" to "Phase Four Synthetic Doctor","doctor-phone" to ("91"+System.currentTimeMillis().toString().takeLast(8)),
                "doctor-email" to doctorEmail,"doctor-register-password" to doctorPassword,"doctor-registration" to "SYNTHETIC-P4-$nonce",
                "doctor-council" to "Synthetic issuing council","doctor-jurisdiction" to "IN synthetic jurisdiction",
                "doctor-qualifications" to "Synthetic BAMS credential","doctor-specialization" to "Ayurveda","doctor-experience" to "4",
                "doctor-clinic" to "Synthetic verification clinic","doctor-fee" to "0","doctor-bio" to "Synthetic device test only.")) fill(tag,value)
            click("doctor-register");waitTag("doctor-login")
            fill("doctor-identifier",doctorEmail);fill("doctor-password",doctorPassword);click("doctor-login")
            waitTag("doctor-verification-DRAFT")
            val repository=DoctorRepository.create(app)
            var doctor=(repository.profile() as DoctorResult.Success).value
            assertFalse(doctor.canReview)
            record.put("doctor_id",doctor.id).put("doctor_user_id",PatientSession.keyFor(doctorTokens.getAccessToken(),BuildConfig.AGENTIC_API_BASE_URL)!!.substringAfterLast('|').toLong())
            stage("credential_upload_picker")
            val buffer=ByteArrayOutputStream()
            val credentialDocument=PdfDocument()
            try {val pdf=credentialDocument;val page=pdf.startPage(PdfDocument.PageInfo.Builder(500,700,1).create())
                page.canvas.drawText("SYNTHETIC CREDENTIAL - NOT A REAL QUALIFICATION",20f,100f,Paint().apply{color=Color.BLACK;textSize=12f})
                pdf.finishPage(page);pdf.writeTo(buffer)} finally {credentialDocument.close()}
            val filename="Phase4_Synthetic_Credential_$nonce.pdf"
            val values=ContentValues().apply {put(MediaStore.Downloads.DISPLAY_NAME,filename);put(MediaStore.Downloads.MIME_TYPE,"application/pdf")
                put(MediaStore.Downloads.RELATIVE_PATH,"Download/VedAmrit");put(MediaStore.Downloads.IS_PENDING,1)}
            credentialUri=app.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI,values)!!
            app.contentResolver.openOutputStream(credentialUri!!)!!.use{it.write(buffer.toByteArray())}
            app.contentResolver.update(credentialUri!!,ContentValues().apply{put(MediaStore.Downloads.IS_PENDING,0)},null,null)
            rule.onNodeWithText("Show Profile and credentials").performScrollTo().performClick();click("doctor-upload-credential")
            var picked=false
            for(attempt in 0 until 30) {
                val roots=automation.windows.mapNotNull{it.root}+listOfNotNull(automation.rootInActiveWindow)
                val node=roots.flatMap{it.findAccessibilityNodeInfosByText(filename)}.firstOrNull()
                if(node!=null) {
                    var target:AccessibilityNodeInfo=node;var depth=0
                    while(!target.isClickable&&depth++<5) target=target.parent?:break
                    picked=target.performAction(AccessibilityNodeInfo.ACTION_CLICK)
                    if(picked) break
                }
                Thread.sleep(300)
            }
            assertTrue("Synthetic credential was not selectable in the document picker",picked)
            // Some document providers require a separate Open/Select confirmation.
            var confirmed=false
            for(attempt in 0 until 15) {
                val roots=listOfNotNull(automation.rootInActiveWindow)+automation.windows.mapNotNull{it.root}
                val provider=roots.firstOrNull{
                    it.packageName?.toString() in setOf("com.android.documentsui","com.google.android.documentsui","com.coloros.filemanager","com.oplus.filemanager","com.google.android.apps.nbu.files")}
                if(provider==null) {Thread.sleep(300);continue}
                val button=listOf("Open","Select","Use this file","Done").flatMap{provider.findAccessibilityNodeInfosByText(it)}
                    .firstOrNull{it.text?.toString()?.lowercase() in setOf("open","select","use this file","done")}
                if(button!=null) {
                    var target:AccessibilityNodeInfo=button;var depth=0
                    while(!target.isClickable&&depth++<4) target=target.parent?:break
                    confirmed=target.performAction(AccessibilityNodeInfo.ACTION_CLICK);if(confirmed) break
                }
                Thread.sleep(300)
            }
            record.put("picker_confirmation_invoked",confirmed)
                .put("picker_foreground_package",automation.rootInActiveWindow?.packageName?.toString())
            stateFile.writeText(record.toString(2))
            waitText("Credential uploaded privately. Uploading evidence does not grant verification.")
            doctor=(repository.profile() as DoctorResult.Success).value
            assertEquals(pdfSha256(buffer.toByteArray()),doctor.credentialSha256)
            click("doctor-submit-credentials");waitTag("doctor-verification-PENDING")
            assertTrue(repository.reports("ALL",1) is DoctorResult.Failure)
            record.put("credential_picker_uploaded",true).put("unverified_queue_denied",true)
            stage("authorized_verification")
            val auth=ApiClient.authApi()
            val verifierLogin=auth.login(AuthRequest(args.getString("verifier_username")!!,args.getString("verifier_password")!!))
            assertEquals(200,verifierLogin.code());val verifierTokens=PhaseFourTokens()
            verifierTokens.saveTokens(verifierLogin.body()!!.access,verifierLogin.body()!!.refresh)
            val verifier=ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL,verifierTokens,PhaseFourAcceptanceApi::class.java)
            doctor=(repository.profile() as DoctorResult.Success).value
            val verification=JsonParser.parseString("""{"reason":"Independent synthetic credential review only","credential_review":{"evidence_references":["https://council.example.invalid/phase4-device-fixture"],"registration_checked":true,"qualifications_checked":true,"profile_claims_checked":true,"affiliations_checked":true}}""").asJsonObject
            verification.addProperty("expected_revision",doctor.revision)
            assertEquals(200,verifier.verify(doctor.id,verification).code())
            val deadline=System.currentTimeMillis()+30000
            while(!expiredFile.isFile&&System.currentTimeMillis()<deadline) Thread.sleep(100)
            check(expiredFile.isFile){"Signed expired doctor token fixture missing"}
            val expired=expiredFile.readText().trim();doctorTokens.saveTokens(expired,doctorTokens.getRefreshToken())
            click("doctor-refresh");waitTag("doctor-verification-VERIFIED")
            assertTrue("Doctor access token was not refreshed",expired!=doctorTokens.getAccessToken());record.put("doctor_expired_jwt_refreshed",true)

            stage("synthetic_patient_and_real_generation")
            val patientCredentials=AuthRequest("phase4-patient-$nonce@example.invalid","Synthetic-${UUID.randomUUID()}!")
            assertEquals(202,auth.register(patientCredentials).code());val patientLogin=auth.login(patientCredentials)
            assertEquals(200,patientLogin.code());patientTokens.saveTokens(patientLogin.body()!!.access,patientLogin.body()!!.refresh)
            val patientOwner=PatientSession.currentKey(app)!!;val patientSession=patientTokens.snapshot()
            val patientWorkflow=ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL,patientTokens,PhaseFourAcceptanceApi::class.java,patientOwner)
            val profile=JsonParser.parseString("""{"name":"Phase Four Device Synthetic","age":34,"gender":"female","height_cm":"164","weight_kg":"58","dietary_preference":"vegetarian","goal":"general wellness","activity_level":"moderate","allergies":[],"food_intolerances":[],"foods_to_avoid":[],"health_conditions":[],"current_medicines":[],"medicine_allergies":[],"medication_restrictions":[],"doctor_restrictions":[],"pregnancy_information":"not_pregnant"}""").asJsonObject
            val saved=patientWorkflow.profile(profile);assertEquals(200,saved.code())
            val answers=NativeVoiceQuestions.all.groupBy{it.component}.mapValues{(_,q)->q.associate{it.id to it.options.first().id}}
            val prakriti=generatePrakritiResult(answers.getValue("prakriti").mapKeys{it.key.toInt()})
            val vikriti=generateVikritiResult(answers.getValue("vikriti"),prakriti.prakritiType)
            val agni=generateAgniResult(answers.getValue("agni").mapKeys{it.key.toInt()})
            val gson=Gson();val canonical=gson.fromJson(gson.toJson(mapOf("prakriti" to prakriti,"vikriti" to vikriti,"agni" to agni)),CanonicalAssessmentDto::class.java)
            val patientApi=ApiClient.agenticApi(app)
            val assessment=patientApi.persistAssessment(CanonicalAssessmentRequest(mapOf("prakriti_result" to canonical.prakriti,"vikriti_result" to canonical.vikriti,"agni_result" to canonical.agni),UUID.randomUUID().toString()))
            assertEquals(201,assessment.code());val assessed=assessment.body()!!
            val plans=(1..3).map {
                val response=patientApi.generatePlan(AgenticPlanRequest(emptyMap(),canonical,7,assessed.id,assessed.assessmentVersion,saved.body()!!.get("profile_version").asString,UUID.randomUUID().toString()))
                assertEquals(201,response.code());response.body()!!.also{assertEquals("retrieved",it.ragStatus?.get("status"))}
            }
            assertEquals(3,plans.map{it.id}.distinct().size)
            assertEquals(201,verifier.assign(JsonObject().apply{addProperty("patient_profile",saved.body()!!.get("id").asLong);addProperty("doctor",doctor.id)}).code())
            click("doctor-refresh");waitTag("doctor-report-${plans[0].id}")
            stage("doctor_approve_ui")
            click("doctor-report-${plans[0].id}");waitTag("doctor-approve")
            rule.onNodeWithText("Show Diet plan and patient safety information").performScrollTo().performClick()
            rule.onNodeWithText("Hide Diet plan and patient safety information").performScrollTo().performClick()
            rule.onNodeWithTag("doctor-selected-version").performScrollTo()
            val reviewImage=rule.onAllNodes(isRoot()).onFirst().captureToImage().asAndroidBitmap()
            File(app.cacheDir,"phase4-review-ui.png").outputStream().use {
                reviewImage.compress(android.graphics.Bitmap.CompressFormat.PNG,100,it)}
            fill("doctor-review-comments","Synthetic report reviewed on Android.")
            click("doctor-acknowledge-warnings");click("doctor-approve");click("doctor-confirm-decision")
            waitText("Review status: APPROVED")
            assertEquals(1,(repository.reports("APPROVED",1) as DoctorResult.Success).value.count)
            val approved=patientApi.plan(plans[0].id).body()!!;assertTrue(approvedPdfEligible(approved))
            val pdfApi=ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL,patientTokens,ApprovedPdfApi::class.java,patientOwner)
            val downloaded=ApprovedPdfRepository(pdfApi,patientTokens::getAccessToken,{PatientSession.currentKey(app)==patientOwner}).download(approved)
            assertTrue(downloaded is AgenticApiResult.Success)
            val bytes=(downloaded as AgenticApiResult.Success).value;val pdfFile=File(app.cacheDir,"phase4-patient-approved.pdf");pdfFile.writeBytes(bytes)
            PdfRenderer(ParcelFileDescriptor.open(pdfFile,ParcelFileDescriptor.MODE_READ_ONLY)).use{assertTrue(it.pageCount>0);record.put("approved_pdf_pages",it.pageCount)}
            record.put("approved_pdf_sha256",pdfSha256(bytes)).put("approved_pdf_bytes",bytes.size)

            stage("doctor_reject_ui")
            click("doctor-refresh");waitTag("doctor-report-${plans[1].id}");click("doctor-report-${plans[1].id}");waitTag("doctor-reject")
            fill("doctor-review-feedback","Synthetic rejection requiring a new assessment.");click("doctor-reject");click("doctor-confirm-decision")
            waitText("Review status: REJECTED");assertEquals("REJECTED",patientApi.plan(plans[1].id).body()!!.doctorStatus)
            assertEquals(1,(repository.reports("REJECTED",1) as DoctorResult.Success).value.count)

            stage("doctor_revision_ui")
            click("doctor-refresh");waitTag("doctor-report-${plans[2].id}");click("doctor-report-${plans[2].id}");waitTag("doctor-request-revision")
            fill("doctor-review-feedback","Synthetic instruction correction.")
            fill("doctor-revised-instructions","Synthetic follow-up instruction for this test report.")
            click("doctor-request-revision");click("doctor-confirm-decision")
            rule.waitUntil(30000){rule.onAllNodesWithText("Report #${plans[2].id} · version 1").fetchSemanticsNodes().isEmpty()&&rule.onAllNodesWithTag("doctor-approve").fetchSemanticsNodes().isNotEmpty()}
            val history=(repository.history(plans[2].id,1) as DoctorResult.Success).value.results
            assertEquals(listOf(2,1),history.map{it.version});val child=history.first()
            assertEquals("CHANGES_REQUESTED",patientApi.plan(plans[2].id).body()!!.doctorStatus)
            assertEquals("CHANGES_REQUESTED",history.last().reviewHistory!!.first().decision)
            assertEquals(1,(repository.reports("CHANGES_REQUESTED",1) as DoctorResult.Success).value.count)
            click("doctor-acknowledge-warnings");click("doctor-approve");click("doctor-confirm-decision");waitText("Review status: APPROVED")
            assertTrue(patientApi.plan(child.id).body()!!.approvalCurrent)
            record.put("approval_rejection_revision_ui",true).put("revision_versions",2).put("native_questions",NativeVoiceQuestions.all.size)

            stage("suspension_and_role_isolation")
            doctor=(repository.profile() as DoctorResult.Success).value
            assertEquals(200,verifier.suspendDoctor(doctor.id,JsonObject().apply{addProperty("expected_revision",doctor.revision);addProperty("reason","Synthetic suspension after acceptance.")}).code())
            click("doctor-refresh");waitTag("doctor-verification-SUSPENDED")
            rule.onNodeWithTag("doctor-approve").assertDoesNotExist()
            assertTrue(repository.reports("ALL",1) is DoctorResult.Failure)
            assertFalse(patientApi.plan(child.id).body()!!.approvalCurrent)
            val revoked=pdfApi.download(approved.id,approved.version,approved.contentFingerprint!!)
            assertEquals(409,revoked.code());revoked.errorBody()?.close()
            record.put("revoked_pdf_denied",true)
            click("doctor-logout");waitTag("doctor-login")
            assertFalse(doctorTokens.hasTokens());assertTrue("Patient session changed during doctor logout",
                patientSession.epoch==patientTokens.snapshot().epoch&&patientSession.refresh==patientTokens.getRefreshToken())
            assertEquals(patientOwner,PatientSession.currentKey(app))
            record.put("suspension_revoked_access",true).put("patient_doctor_session_isolation",true).put("passed",true)
            stage("complete")
        } catch(error:Throwable) {
            record.put("failure_foreground_package",automation.rootInActiveWindow?.packageName?.toString())
            if(record.optString("stage")!="doctor_registration_ui") runCatching {
                val errors=rule.onAllNodesWithTag("doctor-error").fetchSemanticsNodes().flatMap{
                    it.config.getOrElse(androidx.compose.ui.semantics.SemanticsProperties.Text){emptyList()}}
                record.put("visible_ui_errors",errors.joinToString(" "){it.text})
                val screenshot=rule.onAllNodes(isRoot()).onFirst().captureToImage().asAndroidBitmap()
                File(app.cacheDir,"phase4-failure-ui.png").outputStream().use {
                    screenshot.compress(android.graphics.Bitmap.CompressFormat.PNG,100,it)}
            }
            record.put("passed",false).put("failure_type",error.javaClass.simpleName);stateFile.writeText(record.toString(2));throw error
        } finally {
            credentialUri?.let {app.contentResolver.delete(it,null,null)}
            expiredFile.delete();doctorTokens.clear();patientTokens.clear()
        }
    }
}
