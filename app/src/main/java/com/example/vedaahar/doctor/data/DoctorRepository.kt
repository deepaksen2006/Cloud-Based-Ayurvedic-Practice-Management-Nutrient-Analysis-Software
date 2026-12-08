package com.example.vedaahar.doctor.data

import android.content.Context
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.*
import com.example.vedaahar.network.dto.WellnessPlanResponse
import com.google.gson.JsonParser
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.RequestBody.Companion.toRequestBody
import retrofit2.Response
import java.io.IOException
import java.util.concurrent.atomic.AtomicLong

enum class DoctorError { AUTH, DENIED, CONFLICT, INPUT, NETWORK, SERVER, SESSION_CHANGED }
sealed interface DoctorResult<out T> {
    data class Success<T>(val value: T) : DoctorResult<T>
    data class Failure(val kind: DoctorError, val message: String) : DoctorResult<Nothing>
}

interface DoctorGateway {
    fun sessionId(): String?
    fun logout()
    suspend fun login(identifier: String, password: String): DoctorResult<DoctorProfile>
    suspend fun register(request: DoctorRegistration): DoctorResult<DoctorRegistrationResponse>
    suspend fun profile(): DoctorResult<DoctorProfile>
    suspend fun update(values: Map<String, Any?>): DoctorResult<DoctorProfile>
    suspend fun upload(revision: Int, bytes: ByteArray, mime: String): DoctorResult<DoctorProfile>
    suspend fun submit(revision: Int): DoctorResult<DoctorProfile>
    suspend fun reports(status: String, page: Int): DoctorResult<DoctorPage<DoctorReportSummary>>
    suspend fun detail(id: Long): DoctorResult<WellnessPlanResponse>
    suspend fun history(id: Long, page: Int): DoctorResult<DoctorPage<WellnessPlanResponse>>
    suspend fun decide(plan: WellnessPlanResponse, action: ReviewAction, feedback: String, comments: String,
                       acknowledged: Boolean, revisedInstructions: String): DoctorResult<DoctorDecisionResponse>
}

/** Separate credential store; Retrofit/JWT refresh remains the existing ApiClient. */
class DoctorRepository(
    private val auth: DoctorAuthApi,
    private val tokens: TokenStorage,
    private val epoch: () -> String,
    private val ownerFor: (String?) -> String?,
    private val apiFactory: (String, () -> Boolean) -> DoctorApi
) : DoctorGateway {
    private val authAttempt = AtomicLong()
    override fun sessionId(): String? = ownerFor(tokens.getAccessToken())?.let { "$it@${epoch()}" }
    override fun logout() { authAttempt.incrementAndGet(); tokens.clear() }

    override suspend fun login(identifier: String, password: String): DoctorResult<DoctorProfile> {
        if (tokens is AuthTokenStore && !tokens.canStartSession())
            return DoctorResult.Failure(DoctorError.NETWORK,"Reconnect and finish pending server sign-outs before signing in again.")
        logout()
        val attempt = authAttempt.get(); val startedEpoch = epoch()
        val captured = tokens.snapshot()
        val result = request { auth.login(DoctorLoginRequest(identifier.trim(), password)) }
        if (authAttempt.get() != attempt || epoch() != startedEpoch) return changed()
        if (result is DoctorResult.Failure) return result
        val response = (result as DoctorResult.Success).value
        if (response.access.isNullOrBlank() || response.refresh.isNullOrBlank() || ownerFor(response.access) == null)
            return DoctorResult.Failure(DoctorError.AUTH, "The doctor session response was invalid. Sign in again.")
        if (!tokens.replace(captured, response.access, response.refresh, newSession = true)) return changed()
        return profile()
    }

    override suspend fun register(request: DoctorRegistration) = request { auth.register(request) }
    override suspend fun profile() = protected { it.profile() }
    override suspend fun update(values: Map<String, Any?>) = protected { it.update(values) }
    override suspend fun submit(revision: Int) = protected { it.submit(DoctorSubmission(revision, "Doctor submitted credentials for independent review.")) }
    override suspend fun upload(revision: Int, bytes: ByteArray, mime: String): DoctorResult<DoctorProfile> {
        val extension = mapOf("application/pdf" to "pdf", "image/png" to "png", "image/jpeg" to "jpg")[mime]
        if (extension == null || bytes.isEmpty() || bytes.size > MAX_CREDENTIAL_BYTES)
            return DoctorResult.Failure(DoctorError.INPUT, "Choose a PDF, PNG or JPEG credential of at most 5 MiB.")
        return protected { it.uploadCredential(revision.toString().toRequestBody("text/plain".toMediaType()),
            MultipartBody.Part.createFormData("degree_certificate", "credential.$extension", bytes.toRequestBody(mime.toMediaType()))) }
    }
    override suspend fun reports(status: String, page: Int) = protected { it.reports(status, page) }
    override suspend fun detail(id: Long) = protected { it.detail(id) }
    override suspend fun history(id: Long, page: Int) = protected { it.history(id, page) }
    override suspend fun decide(plan: WellnessPlanResponse, action: ReviewAction, feedback: String, comments: String,
                                acknowledged: Boolean, revisedInstructions: String): DoctorResult<DoctorDecisionResponse> {
        val fingerprint = plan.contentFingerprint
        if (plan.id <= 0 || plan.version <= 0 || fingerprint?.matches(Regex("[0-9a-f]{64}")) != true)
            return DoctorResult.Failure(DoctorError.CONFLICT, "Refresh this report before reviewing it.")
        if (action != ReviewAction.APPROVE && feedback.isBlank())
            return DoctorResult.Failure(DoctorError.INPUT, "Explain the rejection or requested revision.")
        if (action == ReviewAction.APPROVE && revisedInstructions.isNotBlank())
            return DoctorResult.Failure(DoctorError.INPUT, "Save the new instructions with Request revision, then review and approve that version.")
        val edited = if (action == ReviewAction.REVISE && revisedInstructions.isNotBlank())
            plan.dietPlan?.toMutableMap()?.apply { put("doctor_instructions", revisedInstructions.lines().filter(String::isNotBlank)) } else null
        val decision = DoctorDecision(plan.version, fingerprint, feedback.trim(), comments.trim(), acknowledged, edited)
        return protected { api -> when (action) {
            ReviewAction.APPROVE -> api.approve(plan.id, decision)
            ReviewAction.REJECT -> api.reject(plan.id, decision)
            ReviewAction.REVISE -> api.revise(plan.id, decision)
        } }
    }

    private suspend fun <T> protected(call: suspend (DoctorApi) -> Response<T>): DoctorResult<T> {
        val session = sessionId() ?: return DoctorResult.Failure(DoctorError.AUTH, "Sign in with your doctor account.")
        val owner = ownerFor(tokens.getAccessToken()) ?: return changed()
        val api = apiFactory(owner) { sessionId() == session }
        val result = request { call(api) }
        if (sessionId() != session) return changed()
        if (result is DoctorResult.Failure && result.kind == DoctorError.AUTH) logout()
        return result
    }

    private suspend fun <T> request(call: suspend () -> Response<T>): DoctorResult<T> = withContext(Dispatchers.IO) {
        try {
            val response = call()
            if (response.isSuccessful) response.body()?.let { DoctorResult.Success(it) }
                ?: DoctorResult.Failure(DoctorError.SERVER, "The server returned an incomplete response. Refresh to retry.")
            else {
                val code = response.code()
                val detail = if (code in setOf(400, 409)) response.errorBody()?.use { body ->
                    val bytes = body.byteStream().readBytesBounded(8192)
                    runCatching { JsonParser.parseString(bytes.toString(Charsets.UTF_8)).toString().take(700) }.getOrNull()
                } else { response.errorBody()?.close(); null }
                DoctorResult.Failure(when (code) {
                    401 -> DoctorError.AUTH; 403, 404 -> DoctorError.DENIED; 409 -> DoctorError.CONFLICT
                    400 -> DoctorError.INPUT; else -> DoctorError.SERVER
                }, when (code) {
                    401 -> "Doctor session expired. Sign in again."
                    403, 404 -> "This account no longer has access. Refresh your verification status."
                    409 -> "The report or profile changed. Refresh and review the current version. ${detail.orEmpty()}"
                    400 -> detail ?: "Check the submitted fields."
                    429 -> "Too many requests. Wait ${response.headers()["Retry-After"]?.toIntOrNull()?.coerceIn(1,86400) ?: 60} seconds before retrying."
                    else -> "Doctor service unavailable (HTTP $code). Retry after checking connectivity."
                })
            }
        } catch (_: javax.net.ssl.SSLException) {
            DoctorResult.Failure(DoctorError.NETWORK,"The secure connection could not be verified. Check the device date and network, then retry.")
        } catch (_: IOException) {
            DoctorResult.Failure(DoctorError.NETWORK, "Unable to reach the doctor service. Your session is retained; retry when connected.")
        } catch (_: com.google.gson.JsonParseException) {
            DoctorResult.Failure(DoctorError.SERVER, "The doctor service returned an unreadable response. Refresh to retry.")
        }
    }

    private fun changed() = DoctorResult.Failure(DoctorError.SESSION_CHANGED, "Doctor session changed. Sign in again.")

    companion object {
        const val MAX_CREDENTIAL_BYTES = 5 * 1024 * 1024
        fun tokens(context: Context) = AuthTokenStore.forDoctor(context)
        fun create(context: Context): DoctorRepository {
            val store = tokens(context); val base = BuildConfig.AGENTIC_API_BASE_URL
            return DoctorRepository(ApiClient.createAuthApiService(base, DoctorAuthApi::class.java), store,
                store::sessionEpoch, { PatientSession.keyFor(it, base) }, { owner, guard ->
                    ApiClient.createAuthenticatedApi(base, store, DoctorApi::class.java, owner, guard)
                })
        }
    }
}

fun java.io.InputStream.readBytesBounded(limit: Int): ByteArray {
    val output = java.io.ByteArrayOutputStream(); val buffer = ByteArray(8192)
    while (true) {
        val size = read(buffer); if (size < 0) return output.toByteArray()
        if (output.size() + size > limit) throw IOException("Input exceeds the allowed size.")
        output.write(buffer, 0, size)
    }
}
