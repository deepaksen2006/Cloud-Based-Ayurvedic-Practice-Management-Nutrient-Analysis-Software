package com.example.vedaahar.agentic

import com.example.vedaahar.network.ApprovedPdfApi
import com.example.vedaahar.network.dto.WellnessPlanResponse
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.InputStream
import java.security.MessageDigest

fun pdfSha256(data: ByteArray): String = MessageDigest.getInstance("SHA-256")
    .digest(data).joinToString("") { "%02x".format(it) }

fun readBoundedPdf(input: InputStream): ByteArray {
    val output = ByteArrayOutputStream()
    val buffer = ByteArray(8192)
    while (true) {
        val count = input.read(buffer)
        if (count < 0) return output.toByteArray()
        if (output.size() + count > DraftPdfRepository.MAX_BYTES) throw IOException("PDF exceeds the supported size.")
        output.write(buffer, 0, count)
    }
}

fun approvedPdfEligible(plan: WellnessPlanResponse?) = plan != null && plan.id > 0 && plan.version > 0 &&
    plan.doctorStatus == "APPROVED" && plan.approvalCurrent && plan.approvedPdfAvailable && plan.inputsCurrent &&
    plan.contentFingerprint?.matches(Regex("[0-9a-f]{64}")) == true

class ApprovedPdfRepository(private val api: ApprovedPdfApi, private val token: () -> String?,
                            private val sessionCurrent: () -> Boolean = { true }) {
    private fun allowed(plan: WellnessPlanResponse): AgenticApiResult.Error? = when {
        token().isNullOrBlank() -> AgenticApiResult.Error(AgenticApiErrorType.AuthenticationRequired, "Sign in to download your approved report.")
        !sessionCurrent() -> AgenticApiResult.Error(AgenticApiErrorType.AuthorizationDenied, "Patient changed. Open the report from the intended account.")
        !approvedPdfEligible(plan) -> AgenticApiResult.Error(AgenticApiErrorType.ReportNotReady, "Current doctor approval is required. Refresh the report.")
        else -> null
    }

    private fun error(code: Int) = AgenticApiResult.Error(when (code) {
        401 -> AgenticApiErrorType.AuthenticationExpired
        403, 404 -> AgenticApiErrorType.AuthorizationDenied
        409 -> AgenticApiErrorType.ReportNotReady
        else -> AgenticApiErrorType.BackendFailure
    }, when (code) {
        401 -> "Your session expired. Sign in again."
        403, 404 -> "This approved report is not available to this account."
        409 -> "Approval or report version changed. Refresh the plan before downloading or sharing."
        else -> "Approved PDF request failed (HTTP $code). Retry after refreshing the plan."
    })

    suspend fun download(plan: WellnessPlanResponse): AgenticApiResult<ByteArray> = withContext(Dispatchers.IO) {
        allowed(plan)?.let { return@withContext it }
        try {
            val response = api.download(plan.id, plan.version, requireNotNull(plan.contentFingerprint))
            if (!response.isSuccessful) { response.errorBody()?.close(); return@withContext error(response.code()) }
            val body = response.body() ?: return@withContext invalid()
            body.use {
                val expectedSha = response.headers()["X-Report-PDF-SHA256"].orEmpty()
                if (body.contentType()?.let { it.type == "application" && it.subtype == "pdf" } != true ||
                    response.headers()["X-Report-Version"] != plan.version.toString() ||
                    response.headers()["X-Report-Content-SHA256"] != plan.contentFingerprint ||
                    !expectedSha.matches(Regex("[0-9a-f]{64}")) || body.contentLength() > DraftPdfRepository.MAX_BYTES)
                    return@withContext invalid()
                val output = ByteArrayOutputStream()
                body.byteStream().use { input ->
                    val buffer = ByteArray(8192)
                    while (true) {
                        val count = input.read(buffer)
                        if (count < 0) break
                        if (output.size() + count > DraftPdfRepository.MAX_BYTES) return@withContext invalid()
                        output.write(buffer, 0, count)
                    }
                }
                val bytes = output.toByteArray()
                if (!DraftPdfRepository.isPdf(bytes) || !bytes.takeLast(1024).toByteArray().toString(Charsets.ISO_8859_1).contains("%%EOF") ||
                    pdfSha256(bytes) != expectedSha) return@withContext invalid()
                allowed(plan)?.let { return@withContext it }
                AgenticApiResult.Success(bytes)
            }
        } catch (_: java.net.SocketTimeoutException) {
            AgenticApiResult.Error(AgenticApiErrorType.Timeout, "Approved PDF download timed out. Retry; no new AI plan is generated.")
        } catch (_: IOException) {
            AgenticApiResult.Error(AgenticApiErrorType.Network, "Approved PDF could not be downloaded. Check connectivity and retry.")
        }
    }

    suspend fun verifyCurrent(plan: WellnessPlanResponse, expectedSha: String?): AgenticApiResult<Unit> = withContext(Dispatchers.IO) {
        allowed(plan)?.let { return@withContext it }
        try {
            val response = api.metadata(plan.id, plan.version, requireNotNull(plan.contentFingerprint))
            if (!response.isSuccessful) { response.errorBody()?.close(); return@withContext error(response.code()) }
            val record = response.body() ?: return@withContext invalid()
            val metadata = record.reportMetadata
            if (record.wellnessPlanId != plan.id || metadata?.get("content_fingerprint") != plan.contentFingerprint ||
                (metadata?.get("version") as? Number)?.toInt() != plan.version ||
                expectedSha.isNullOrBlank() || record.pdfSha256 != expectedSha) return@withContext invalid()
            allowed(plan)?.let { return@withContext it }
            AgenticApiResult.Success(Unit)
        } catch (_: IOException) {
            AgenticApiResult.Error(AgenticApiErrorType.Network, "Connect to verify current approval before opening or sharing this saved PDF.")
        }
    }

    private fun invalid() = AgenticApiResult.Error(AgenticApiErrorType.Parse,
        "The server response is not the expected approved PDF/version. Nothing was exported; refresh and retry.")
}
