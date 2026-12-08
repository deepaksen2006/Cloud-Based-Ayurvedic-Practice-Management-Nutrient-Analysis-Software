package com.example.vedaahar.doctor.data

import com.example.vedaahar.network.dto.WellnessPlanResponse
import com.google.gson.annotations.SerializedName
import okhttp3.MultipartBody
import okhttp3.RequestBody
import retrofit2.Response
import retrofit2.http.*

interface DoctorAuthApi {
    @POST("doctor/register") suspend fun register(@Body request: DoctorRegistration): Response<DoctorRegistrationResponse>
    @POST("doctor/login") suspend fun login(@Body request: DoctorLoginRequest): Response<DoctorAuthResponse>
}

interface DoctorApi {
    @GET("doctor/profile") suspend fun profile(): Response<DoctorProfile>
    @PATCH("doctor/profile/update") suspend fun update(@Body request: Map<String, @JvmSuppressWildcards Any?>): Response<DoctorProfile>
    @Multipart @PATCH("doctor/profile/update") suspend fun uploadCredential(
        @Part("expected_revision") revision: RequestBody, @Part credential: MultipartBody.Part): Response<DoctorProfile>
    @POST("doctor/credentials/submit") suspend fun submit(@Body request: DoctorSubmission): Response<DoctorProfile>
    @GET("api/agentic/doctor/reports/") suspend fun reports(@Query("status") status: String, @Query("page") page: Int): Response<DoctorPage<DoctorReportSummary>>
    @GET("api/agentic/doctor/plans/{id}/") suspend fun detail(@Path("id") id: Long): Response<WellnessPlanResponse>
    @GET("api/agentic/doctor/plans/{id}/history/") suspend fun history(@Path("id") id: Long, @Query("page") page: Int): Response<DoctorPage<WellnessPlanResponse>>
    @POST("api/agentic/doctor/plans/{id}/approve/") suspend fun approve(@Path("id") id: Long, @Body decision: DoctorDecision): Response<DoctorDecisionResponse>
    @POST("api/agentic/doctor/plans/{id}/reject/") suspend fun reject(@Path("id") id: Long, @Body decision: DoctorDecision): Response<DoctorDecisionResponse>
    @POST("api/agentic/doctor/plans/{id}/request-changes/") suspend fun revise(@Path("id") id: Long, @Body decision: DoctorDecision): Response<DoctorDecisionResponse>
}

data class DoctorRegistration(
    @SerializedName("full_name") val fullName: String,
    val phone: String, val email: String, val password: String,
    @SerializedName("bams_registration_number") val registrationNumber: String,
    @SerializedName("registration_council") val council: String,
    @SerializedName("registration_jurisdiction") val jurisdiction: String,
    val qualifications: List<String>, val specialization: String, val experience: Int,
    @SerializedName("clinic_name") val clinicName: String,
    @SerializedName("consultation_fee") val consultationFee: String, val bio: String = ""
)
data class DoctorRegistrationResponse(val message: String?, val doctor: DoctorProfile?)
data class DoctorLoginRequest(val identifier: String, val password: String)
{ override fun toString()="DoctorLoginRequest(redacted)" }
data class DoctorAuthResponse(val access: String?, val refresh: String?)
{ override fun toString()="DoctorAuthResponse(redacted)" }
data class DoctorSubmission(@SerializedName("expected_revision") val expectedRevision: Int, val reason: String)
data class DoctorPage<T>(val count: Int, val next: String?, val previous: String?, val results: List<T>)
data class DoctorProfile(
    val id: Long, val revision: Int,
    @SerializedName("full_name") val fullName: String,
    val phone: String, val email: String,
    @SerializedName("bams_registration_number") val registrationNumber: String,
    @SerializedName("registration_council") val council: String,
    @SerializedName("registration_jurisdiction") val jurisdiction: String,
    val qualifications: List<String>, val specialization: String, val experience: Int,
    @SerializedName("clinic_name") val clinicName: String,
    @SerializedName("consultation_fee") val consultationFee: String,
    val bio: String?,
    @SerializedName("verification_status") val verificationStatus: String,
    @SerializedName("is_verified") val isVerified: Boolean,
    @SerializedName("is_active") val isActive: Boolean,
    @SerializedName("review_access") val reviewAccess: Boolean,
    @SerializedName("credential_available") val credentialAvailable: Boolean,
    @SerializedName("credential_sha256") val credentialSha256: String?,
    @SerializedName("verification_history") val verificationHistory: List<DoctorVerificationEvent>?,
    val affiliations: List<DoctorAffiliation>?
) {
    val canReview: Boolean get() = id > 0 && isActive && isVerified && verificationStatus == "VERIFIED" && reviewAccess
}
data class DoctorVerificationEvent(val id: Long, val action: String, @SerializedName("new_status") val status: String,
    val reason: String?, val timestamp: String?, @SerializedName("actor_id") val actorId: Long?)
data class DoctorAffiliation(val id: Long, @SerializedName("hospital_name") val hospitalName: String, val active: Boolean, val verified: Boolean)
data class DoctorReportSummary(val id: Long, val version: Int,
    @SerializedName("patient_label") val patientLabel: String?, @SerializedName("doctor_status") val status: String?,
    @SerializedName("created_at") val createdAt: String?, @SerializedName("inputs_current") val inputsCurrent: Boolean,
    @SerializedName("latest_version") val latestVersion: Boolean)
data class DoctorReviewEvent(val id: Long, @SerializedName("doctor_name") val doctorName: String?,
    val decision: String?, val feedback: String?, val comments: String?, @SerializedName("reviewed_at") val reviewedAt: String?,
    @SerializedName("plan_version") val planVersion: Int?, @SerializedName("content_fingerprint") val contentFingerprint: String?)
data class DoctorReviewCapabilities(@SerializedName("latest_version") val latestVersion: Boolean,
    @SerializedName("can_approve") val canApprove: Boolean, @SerializedName("can_reject") val canReject: Boolean,
    @SerializedName("can_request_revision") val canRequestRevision: Boolean,
    @SerializedName("requires_warning_acknowledgement") val requiresWarningAcknowledgement: Boolean)
data class DoctorReviewChecks(@SerializedName("failed_checks") val failures: List<String>?, val warnings: List<String>?)
data class DoctorDecision(val version: Int, @SerializedName("content_fingerprint") val contentFingerprint: String,
    val feedback: String, val comments: String, @SerializedName("acknowledge_warnings") val acknowledgeWarnings: Boolean,
    @SerializedName("diet_plan") val dietPlan: Map<String, Any?>? = null)
data class DoctorDecisionResponse(val review: DoctorReviewEvent?, val revision: WellnessPlanResponse?)
enum class ReviewAction { APPROVE, REJECT, REVISE }
