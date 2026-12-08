package com.example.vedaahar.network

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.Assert.*
import org.junit.Test

class DebugApiConnectionTest {
    @Test fun connectsToNewAddressWhileKeepingHostPathJwtAndPatientIdentity() {
        MockWebServer().use { server ->
            server.start()
            val base = "http://172.16.106.25:${server.port}/"
            val token = "test.eyJ1c2VyX2lkIjoxMjN9.test" // gitleaks:allow unsigned synthetic fixture, no usable JWT signature
            val owner = PatientSession.keyFor(token, base)
            assertNotNull(owner)
            server.enqueue(MockResponse().setBody("ready"))
            val client = OkHttpClient.Builder()
                .addInterceptor(DebugApiConnectionInterceptor(base, "127.0.0.1"))
                .addInterceptor(AuthInterceptor({ token }, { "synthetic-refresh" }, owner) { PatientSession.keyFor(it, base) })
                .build()
            client.newCall(Request.Builder().url(base + "api/profile/?check=1").build()).execute().use {
                assertEquals(200, it.code)
            }
            val received = server.takeRequest()
            assertEquals("/api/profile/?check=1", received.path)
            assertEquals("172.16.106.25:${server.port}", received.getHeader("Host"))
            assertEquals("Bearer $token", received.getHeader("Authorization"))
            assertEquals(owner, PatientSession.keyFor(token, base))
        }
    }

    @Test fun unrelatedOriginIsNotRewritten() {
        MockWebServer().use { server ->
            server.start();server.enqueue(MockResponse().setBody("ok"))
            val client = OkHttpClient.Builder()
                .addInterceptor(DebugApiConnectionInterceptor("http://172.16.106.25:8000/", "10.1.2.3")).build()
            client.newCall(Request.Builder().url(server.url("/unrelated")).build()).execute().close()
            assertFalse(server.takeRequest().getHeader("Host").orEmpty().startsWith("172.16.106.25"))
        }
    }

    @Test fun publicHostsInvalidAddressesAndHttpsCannotBeOverridden() {
        for ((base, host) in listOf(
            "http://172.16.106.25:8000/" to "8.8.8.8",
            "http://172.16.106.25:8000/" to "10.999.1.1",
            "http://172.16.106.25:8000/" to "10.1.1.1;command",
            "http://example.com/" to "127.0.0.1",
            "https://172.16.106.25:8000/" to "127.0.0.1")) {
            try { DebugApiConnectionInterceptor(base, host); fail("Unsafe debug routing allowed") }
            catch (_: IllegalArgumentException) { }
        }
    }
}
