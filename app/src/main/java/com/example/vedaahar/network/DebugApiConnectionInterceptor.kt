package com.example.vedaahar.network

import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.Interceptor
import okhttp3.Response

/** Local debug routing only: do not change the canonical API/patient identity. */
class DebugApiConnectionInterceptor(baseUrl: String, private val connectHost: String) : Interceptor {
    private val origin = baseUrl.toHttpUrl()
    init {
        require(origin.scheme == "http" && privateHost(origin.host) && privateHost(connectHost)) {
            "Debug API routing requires private HTTP IPv4 addresses."
        }
    }
    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        val url = request.url
        if (url.scheme != origin.scheme || url.host != origin.host || url.port != origin.port) {
            return chain.proceed(request)
        }
        // Keep the original Host accepted by Django's existing ALLOWED_HOSTS.
        // Token storage and PatientSession continue to use the original base URL.
        val routed = request.newBuilder().url(url.newBuilder().host(connectHost).build())
            .header("Host", "${origin.host}:${origin.port}").build()
        return chain.proceed(routed)
    }
    companion object {
        private fun privateHost(host: String): Boolean {
            if (host == "localhost") return true
            val parts = host.split('.')
            if (parts.size != 4 || parts.any { it.isEmpty() || it.length > 3 || it.any { c -> c !in '0'..'9' } }) return false
            val n = parts.map { it.toInt() }
            if (n.any { it !in 0..255 }) return false
            return n[0] == 10 || n[0] == 127 || (n[0] == 172 && n[1] in 16..31) || (n[0] == 192 && n[1] == 168)
        }
    }
}
