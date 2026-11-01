package com.example.vedaahar.network

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.Assert.*
import org.junit.Test
import java.io.IOException

class BookingIsolationGuardTest {
    @Test fun wrongMarkerDatabaseAndLiveFlagRejectPrivateRequests() {
        val marker = "c".repeat(32)
        for (body in listOf(
            """{"marker":"wrong","database":"booking_e2e_$marker","live_database":false}""",
            """{"marker":"$marker","database":"vedamrit_dev","live_database":false}""",
            """{"marker":"$marker","database":"booking_e2e_$marker","live_database":true}"""
        )) MockWebServer().use { server ->
            server.start(); server.enqueue(MockResponse().setBody(body))
            val client = OkHttpClient.Builder().addInterceptor(BookingIsolationGuard(marker, server.url("/").toString())).build()
            try {
                client.newCall(Request.Builder().url(server.url("api/booking/appointments/")).post("private".toRequestBody()).build()).execute()
                fail("Must reject an incorrect isolation claim")
            } catch (_: IOException) { }
            assertEquals(1, server.requestCount)
        }
    }

    @Test fun missingAttestationPreventsLoginPost() {
        MockWebServer().use { server ->
            server.start(); server.enqueue(MockResponse().setResponseCode(404))
            val client = OkHttpClient.Builder().addInterceptor(BookingIsolationGuard("a".repeat(32), server.url("/").toString())).build()
            try {
                client.newCall(Request.Builder().url(server.url("api/auth/login/")).post("private".toRequestBody()).build()).execute()
                fail("Must reject unattested backend")
            } catch (_: IOException) { }
            assertEquals(1, server.requestCount)
            assertEquals("GET", server.takeRequest().method)
        }
    }

    @Test fun matchingDatabaseMarkerPermitsRequestWithMarkerHeader() {
        MockWebServer().use { server ->
            server.start(); val marker = "b".repeat(32)
            server.enqueue(MockResponse().setBody("""{"marker":"$marker","database":"booking_e2e_$marker","live_database":false}"""))
            server.enqueue(MockResponse().setBody("{}"))
            val client = OkHttpClient.Builder().addInterceptor(BookingIsolationGuard(marker, server.url("/").toString())).build()
            client.newCall(Request.Builder().url(server.url("api/booking/availability/")).build()).execute().close()
            server.takeRequest()
            assertEquals(marker, server.takeRequest().getHeader("X-VedAmrit-Isolation-Marker"))
        }
    }
}
