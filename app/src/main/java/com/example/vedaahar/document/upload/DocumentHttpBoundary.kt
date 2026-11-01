package com.example.vedaahar.document.upload

import okhttp3.Interceptor
import okhttp3.Response
import okhttp3.ResponseBody
import okio.Buffer
import okio.BufferedSource
import okio.ForwardingSource
import okio.buffer
import java.io.IOException

/** Runs again on authenticator follow-ups; bounds JSON and rejects stale sessions. */
class DocumentHttpBoundary(private val valid: () -> Boolean) : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        if (!runCatching { valid() }.getOrDefault(false)) throw IOException("Patient session changed.")
        val response = chain.proceed(chain.request())
        val body = response.body ?: return response
        val maximum = if (chain.request().url.encodedPath.endsWith("/content/")) MAX_DOCUMENT_BYTES else 5L * 1024 * 1024
        if (body.contentLength() > maximum) { response.close(); throw IOException("Document response exceeds its limit.") }
        val source = object : ForwardingSource(body.source()) {
            var count = 0L
            override fun read(sink: Buffer, byteCount: Long): Long {
                if (!runCatching { valid() }.getOrDefault(false)) throw IOException("Patient session changed.")
                val read = super.read(sink, minOf(byteCount, maximum + 1 - count))
                if (read > 0) count += read
                if (count > maximum) throw IOException("Document response exceeds its limit.")
                return read
            }
        }.buffer()
        return response.newBuilder().body(object : ResponseBody() {
            override fun contentType() = body.contentType()
            override fun contentLength() = body.contentLength()
            override fun source(): BufferedSource = source
        }).build()
    }
}
