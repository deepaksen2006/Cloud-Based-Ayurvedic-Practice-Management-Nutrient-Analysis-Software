package com.example.vedaahar.network

import okhttp3.Interceptor
import okhttp3.Response
import java.io.IOException

internal class RequestSession(val refreshToken: String?, val epoch: String? = null) {
    override fun toString() = "RequestSession(redacted)"
}

class AuthInterceptor(
    private val tokenProvider: () -> String?,
    private val refreshTokenProvider: () -> String? = { null },
    private val expectedPatientKey: String? = null,
    private val snapshotProvider: (() -> TokenSnapshot)? = null,
    private val patientKeyForToken: (String?) -> String? = { null }
) : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val snapshot = snapshotProvider?.invoke()
        val token = snapshot?.access ?: if (snapshot == null) tokenProvider() else null
        if (expectedPatientKey != null && patientKeyForToken(token) != expectedPatientKey) {
            throw IOException("Patient session changed. Sign in again before syncing.")
        }
        val request = if (token.isNullOrBlank()) {
            chain.request()
        } else {
            chain.request().newBuilder()
                .header("Authorization", "Bearer $token")
                .tag(RequestSession::class.java, RequestSession(snapshot?.refresh ?: refreshTokenProvider(), snapshot?.epoch))
                .build()
        }
        return chain.proceed(request)
    }
}
