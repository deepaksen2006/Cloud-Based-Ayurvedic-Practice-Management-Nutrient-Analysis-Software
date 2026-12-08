package com.example.vedaahar.auth

import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.agentic.AgenticApiResult
import com.example.vedaahar.network.*
import com.example.vedaahar.network.dto.*
import com.example.vedaahar.ui.theme.VedAaharTheme
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import retrofit2.Response
import retrofit2.http.*
import java.io.File
import java.util.UUID

interface SessionReplayProbe {
    @GET("api/profile/") suspend fun profile(@Header("Authorization") bearer:String):Response<com.google.gson.JsonObject>
}

@RunWith(AndroidJUnit4::class)
class SessionSecurityLiveDeviceTest {
    @get:Rule val rule=createComposeRule()
    @Test fun encryptedRestoreLogoutReplayPasswordChangeAndLogoutAll()=runBlocking {
        val args=InstrumentationRegistry.getArguments()
        Assume.assumeTrue(args.getString("phase5Live")=="1")
        val app=InstrumentationRegistry.getInstrumentation().targetContext
        check(app.packageName=="com.vedamrit.stabilizationtest.phase5session")
        check(BuildConfig.AGENTIC_API_BASE_URL=="http://127.0.0.1:8000/")
        val store=AuthTokenStore(app);val auth=ApiClient.authApi()
        val repository=AuthRepository(auth,store)
        val logout=ApiClient.createAuthApiService(BuildConfig.AGENTIC_API_BASE_URL,SessionLogoutApi::class.java)
        val probe=ApiClient.createAuthApiService(BuildConfig.AGENTIC_API_BASE_URL,SessionReplayProbe::class.java)
        val record=JSONObject().put("synthetic_only",true).put("run_nonce",args.getString("run_nonce"))
        val evidence=File(app.cacheDir,"phase5-session-device.json")
        fun stage(value:String){record.put("stage",value);evidence.writeText(record.toString(2))}
        val identifier="phase5-session-${UUID.randomUUID()}@example.invalid"
        val password="Synthetic-${UUID.randomUUID()}!";val changed="Changed-${UUID.randomUUID()}!"
        try {
            stage("registration_and_encrypted_login")
            store.clear();SessionRevocations.flush(app)
            val registered=auth.register(AuthRequest(identifier,password));assertEquals(202,registered.code())
            assertTrue(repository.login(identifier,password) is AgenticApiResult.Success)
            val initial=store.snapshot()
            assertEquals(200,ApiClient.profileApi(app).profile().code())
            val xml=File(app.applicationInfo.dataDir,"shared_prefs/${AuthTokenStore.PATIENT}.xml").readText()
            assertFalse(xml.contains(initial.access!!));assertFalse(xml.contains(initial.refresh!!))
            stage("restoration_and_explicit_refresh")
            val recreated=AuthTokenStore(app)
            assertTrue(recreated.hasTokens());assertTrue(AuthRepository(auth,recreated).refreshSession() is AgenticApiResult.Success)
            assertEquals(200,ApiClient.profileApi(app).profile().code())
            record.put("encrypted_store_and_restore",true)

            stage("logout_and_replay")
            val beforeLogout=store.snapshot()
            val second=auth.login(AuthRequest(identifier,password)).body()!!
            repository.logout();assertFalse(store.hasTokens());assertTrue(SessionRevocations.flush(app))
            val replay=probe.profile("Bearer ${beforeLogout.access}");assertEquals(401,replay.code());replay.errorBody()?.close()
            val refresh=auth.refresh(TokenRefreshRequest(beforeLogout.refresh!!));assertEquals(401,refresh.code());refresh.errorBody()?.close()
            assertEquals(200,probe.profile("Bearer ${second.access}").code())
            record.put("logout_revokes_replay_other_session_survives",true)

            stage("password_change_compose_controls")
            assertTrue(repository.login(identifier,password) is AgenticApiResult.Success)
            val beforePassword=store.snapshot()
            var callbacks=0
            rule.setContent {VedAaharTheme {SessionSecurityControls(onSignedOut={callbacks++})}}
            rule.onNodeWithTag("session-security").performClick()
            rule.onNodeWithTag("current-password").performTextReplacement(password)
            rule.onNodeWithTag("new-password").performTextReplacement(changed)
            rule.onNodeWithTag("change-password").performClick()
            rule.waitUntil(30000){callbacks==1}
            assertFalse(store.hasTokens())
            assertEquals(401,probe.profile("Bearer ${beforePassword.access}").also{it.errorBody()?.close()}.code())
            assertEquals(401,probe.profile("Bearer ${second.access}").also{it.errorBody()?.close()}.code())
            assertEquals(401,auth.refresh(TokenRefreshRequest(second.refresh)).also{it.errorBody()?.close()}.code())
            assertTrue(repository.login(identifier,changed) is AgenticApiResult.Success)
            record.put("password_change_ui_revokes_all_sessions",true)

            stage("logout_all_compose_controls")
            val third=auth.login(AuthRequest(identifier,changed)).body()!!
            rule.onNodeWithTag("logout-all").performClick();rule.waitUntil(30000){callbacks==2}
            assertFalse(store.hasTokens())
            assertEquals(401,probe.profile("Bearer ${third.access}").also{it.errorBody()?.close()}.code())
            assertEquals(401,auth.refresh(TokenRefreshRequest(third.refresh)).also{it.errorBody()?.close()}.code())
            assertTrue(SessionRevocations.flush(app));assertEquals(0,SessionRevocations.pending(app))
            record.put("logout_all_ui_revokes_other_session",true).put("passed",true);stage("complete")
        } catch(error:Throwable) {
            record.put("passed",false).put("failure_type",error.javaClass.simpleName);evidence.writeText(record.toString(2));throw error
        } finally {store.clear();SessionRevocations.flush(app)}
    }
}
