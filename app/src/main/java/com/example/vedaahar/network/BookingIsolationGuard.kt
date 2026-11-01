package com.example.vedaahar.network

import com.example.vedaahar.BuildConfig
import okhttp3.Interceptor
import okhttp3.ConnectionPool
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.TimeUnit

/** Debug-only integration attestation. Normal builds leave every client unchanged. */
class BookingIsolationGuard(
    private val marker: String,
    private val base: String
) : Interceptor {
    private val probe = OkHttpClient.Builder().followRedirects(false).followSslRedirects(false)
        // Re-attest the current USB destination, never an old keep-alive tunnel.
        .connectionPool(ConnectionPool(0, 1, TimeUnit.SECONDS))
        .connectTimeout(3, TimeUnit.SECONDS).readTimeout(3, TimeUnit.SECONDS).build()

    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        if (!request.url.toString().startsWith(base)) throw IOException("Isolated backend address mismatch.")
        val check = Request.Builder().url(base + "api/test-isolation/")
            .header("X-VedAmrit-Isolation-Marker", marker).build()
        val valid = probe.newCall(check).execute().use { response ->
            val body = runCatching { JSONObject(response.body?.string().orEmpty()) }.getOrNull()
            response.code == 200 && body?.optString("marker") == marker &&
                body.optString("database") == "booking_e2e_$marker" &&
                body.has("live_database") && !body.optBoolean("live_database", true)
        }
        if (!valid) throw IOException("Isolated PostgreSQL attestation failed.")
        return chain.proceed(request.newBuilder().header("X-VedAmrit-Isolation-Marker", marker).build())
    }
}

fun OkHttpClient.Builder.withBookingIsolation(): OkHttpClient.Builder = apply {
    if (BuildConfig.DEBUG && BuildConfig.BOOKING_ISOLATION_MARKER.isNotEmpty()) {
        followRedirects(false)
        followSslRedirects(false)
        addInterceptor(BookingIsolationGuard(BuildConfig.BOOKING_ISOLATION_MARKER, BuildConfig.AGENTIC_API_BASE_URL))
    }
}
