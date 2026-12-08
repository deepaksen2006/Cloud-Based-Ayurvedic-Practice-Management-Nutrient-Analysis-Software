package com.example.vedaahar.network

import android.content.pm.ApplicationInfo
import android.security.NetworkSecurityPolicy
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.agentic.AgenticApiResult
import com.example.vedaahar.auth.AuthRepository
import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient
import okhttp3.Request
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import java.io.IOException
import java.util.UUID

/** Only the ephemeral signed, non-debuggable release test package may run this. */
@RunWith(AndroidJUnit4::class)
class ReleaseModeSecurityDeviceTest {
    private val app=InstrumentationRegistry.getInstrumentation().targetContext
    @Before fun guard() {
        Assume.assumeTrue(InstrumentationRegistry.getArguments().getString("phase6Release")=="1")
        check(app.packageName=="com.vedamrit.releasesecuritytest.phase6")
        check(!BuildConfig.DEBUG)
    }
    @Test fun releaseArtifactHasSecureNetworkPolicyAndNoDevelopmentConfiguration() {
        assertEquals(0,app.applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE)
        assertEquals("https://release.vedamrit.test/",BuildConfig.AGENTIC_API_BASE_URL)
        assertTrue(BuildConfig.DEBUG_API_CONNECT_HOST.isEmpty());assertTrue(BuildConfig.BOOKING_ISOLATION_MARKER.isEmpty())
        assertFalse(BuildConfig.AGENTIC_DRAFT_PREVIEW);assertFalse(BuildConfig.LOCAL_HOSPITAL_PHOTO_PREVIEW)
        assertFalse(NetworkSecurityPolicy.getInstance().isCleartextTrafficPermitted("127.0.0.1"))
        assertFalse(NetworkSecurityPolicy.getInstance().isCleartextTrafficPermitted("release.vedamrit.test"))
    }
    @Test fun platformRejectsCleartextEvenOutsideTheRetrofitFactory() {
        try {OkHttpClient().newCall(Request.Builder().url("http://127.0.0.1:18444/").build()).execute().use{}
            fail("Platform cleartext policy must deny HTTP")
        } catch(error:IOException) {assertTrue(error.message.orEmpty().contains("CLEARTEXT",ignoreCase=true))}
    }
    @Test fun releaseApiFactoryRejectsHttpBeforeSendingCredentials() {
        try {ApiClient.createAuthApi("http://127.0.0.1:18444/");fail("Release API HTTP must be rejected")}
        catch(_:IllegalArgumentException){}
    }
    @Test fun untrustedTlsFailsSafelyWithoutLosingExistingKeystoreCredentials()=runBlocking {
        val name="phase6-release-tls-${UUID.randomUUID()}"
        val store=AuthTokenStore.forNamespace(app,name)
        try {
            store.saveTokens("synthetic-existing-access","synthetic-existing-refresh")
            val repository=AuthRepository(ApiClient.createAuthApi("https://127.0.0.1:18443/"),store)
            val result=repository.login("phase6-device@example.invalid","Synthetic-device-fixture!")
            assertTrue(result is AgenticApiResult.Error)
            assertTrue((result as AgenticApiResult.Error).message.contains("secure connection"))
            assertTrue(store.hasTokens())
        } finally {app.deleteSharedPreferences(name);AndroidCredentialKeys("${app.packageName}.auth.v1.$name").reset()}
    }
}
