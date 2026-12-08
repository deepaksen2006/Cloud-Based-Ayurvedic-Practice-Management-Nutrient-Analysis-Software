package com.example.vedaahar.auth

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.agentic.AgenticApiResult
import com.example.vedaahar.network.*
import com.example.vedaahar.network.dto.*
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import java.io.File
import java.util.UUID

/** Harness invokes each method in a separate process, with force-stop between. */
@RunWith(AndroidJUnit4::class)
class SessionRestartDeviceTest {
    private val args=InstrumentationRegistry.getArguments()
    private val app=InstrumentationRegistry.getInstrumentation().targetContext
    private val nonce get()=requireNotNull(args.getString("run_nonce")).also{require(it.matches(Regex("[0-9a-f]{24}")))}
    private val name get()="phase5-process-restore-$nonce"
    private val file get()=File(app.cacheDir,"phase5-process-restore.json")
    @Before fun guard() {
        Assume.assumeTrue(args.getString("phase5Live")=="1")
        check(app.packageName=="com.vedamrit.stabilizationtest.phase5session")
        check(BuildConfig.AGENTIC_API_BASE_URL=="http://127.0.0.1:8000/")
    }
    @Test fun prepareEncryptedSessionForRestart()=runBlocking {
        val request=AuthRequest("phase5-restart-${UUID.randomUUID()}@example.invalid","Synthetic-${UUID.randomUUID()}!")
        val auth=ApiClient.authApi();val registration=auth.register(request);assertEquals(202,registration.code())
        val store=AuthTokenStore.forNamespace(app,name)
        assertTrue(AuthRepository(auth,store).login(request.identifier,request.password) is AgenticApiResult.Success)
        file.writeText(JSONObject().put("run_nonce",nonce).put("first_pid",android.os.Process.myPid()).put("prepared",true).toString(2))
    }
    @Test fun restoreEncryptedSessionAfterProcessRestart()=runBlocking {
        val record=JSONObject(file.readText());assertEquals(nonce,record.getString("run_nonce"))
        assertTrue(record.getInt("first_pid")!=android.os.Process.myPid())
        val store=AuthTokenStore.forNamespace(app,name)
        try {
            assertTrue(store.hasTokens());assertTrue(AuthRepository(ApiClient.authApi(),store).refreshSession() is AgenticApiResult.Success)
            val profile=ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL,store,ProfileApi::class.java)
            assertEquals(200,profile.profile().code())
            val logout=ApiClient.createAuthApiService(BuildConfig.AGENTIC_API_BASE_URL,SessionLogoutApi::class.java)
            assertEquals(204,logout.logout(TokenRefreshRequest(store.getRefreshToken()!!)).code())
            record.put("second_pid",android.os.Process.myPid()).put("restored",true).put("server_revoked",true)
            file.writeText(record.toString(2))
        } finally {
            app.deleteSharedPreferences(name);AndroidCredentialKeys("${app.packageName}.auth.v1.$name").reset()
        }
    }
}
