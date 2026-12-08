package com.example.vedaahar.auth

import android.app.Application
import android.graphics.Bitmap
import android.view.WindowManager
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.lifecycle.ViewModelStore
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import com.example.vedaahar.network.ApiClient
import com.example.vedaahar.network.TokenStorage
import com.example.vedaahar.ui.theme.VedAaharTheme
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import java.io.File
import java.util.concurrent.TimeUnit

/** All credentials are synthetic/in-memory; never reads the owner's token store. */
@RunWith(AndroidJUnit4::class)
class SessionRestoreDeviceTest {
    @get:Rule val rule = createComposeRule()
    private val app get() = InstrumentationRegistry.getInstrumentation().targetContext.applicationContext as Application
    private val models = ViewModelStore()
    @Before fun guard() {
        val expected=if(InstrumentationRegistry.getArguments().getString("phase5Live")=="1")
            "com.vedamrit.stabilizationtest.phase5session" else "com.vedamrit.stabilizationtest"
        check(app.packageName == expected)
        InstrumentationRegistry.getInstrumentation().runOnMainSync {
            ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED)
                .filter { it.packageName == app.packageName }.forEach {
                    it.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                }
        }
    }
    @After fun cleanup() { rule.runOnIdle { models.clear() } }
    private fun capture(name: String) {
        val folder = File(app.cacheDir, "session-startup-evidence").apply { mkdirs() }
        File(folder,name).outputStream().use { rule.onRoot().captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG,100,it) }
    }

    @Test fun offlineStartupPreservesSessionBlocksEntryAndExplicitRetryRecovers() {
        val closed = MockWebServer(); closed.start()
        val base = closed.url("/").toString(); val port = closed.port; closed.shutdown()
        val tokens = MemoryTokens()
        lateinit var model: AuthViewModel
        var protectedEntry = false
        rule.runOnIdle {
            model = AuthViewModel(app,AuthRepository(ApiClient.createAuthApi(base),tokens))
            models.put("synthetic-auth",model)
        }
        rule.setContent {
            val state by model.uiState.collectAsState()
            LaunchedEffect(Unit) { model.restoreSession({ protectedEntry = true }) }
            VedAaharTheme {
                when (val snapshot = state) {
                    is AuthUiState.RestoreUnavailable -> SessionRestoreUnavailableScreen(snapshot.message,
                        { model.restoreSession({ protectedEntry = true }) }, model::dismissRestoreFailure)
                    AuthUiState.Authenticated -> Text("Verified session restored")
                    else -> Text("Verifying saved session")
                }
            }
        }
        rule.waitUntil(20000) { model.uiState.value is AuthUiState.RestoreUnavailable }
        rule.onNodeWithText("Unable to connect").assertIsDisplayed()
        rule.onNodeWithText("Retry connection").assertIsDisplayed()
        assertFalse(protectedEntry)
        assertEquals("synthetic-refresh",tokens.getRefreshToken())
        assertEquals("synthetic-old-access",tokens.getAccessToken())
        capture("offline.png")
        MockWebServer().use { available ->
            available.start(port)
            available.enqueue(MockResponse().setHeader("Content-Type","application/json").setBody("""{"access":"synthetic-new-access"}"""))
            rule.waitForIdle()
            assertEquals("No automatic retry loop",0,available.requestCount)
            rule.onNodeWithText("Retry connection").performClick()
            rule.waitUntil(15000) { model.uiState.value == AuthUiState.Authenticated }
            rule.onNodeWithText("Verified session restored").assertIsDisplayed()
            assertTrue(protectedEntry)
            assertEquals("synthetic-refresh",tokens.getRefreshToken())
            val request = available.takeRequest(5,TimeUnit.SECONDS)!!
            assertEquals("/api/auth/token/refresh/",request.path)
            assertNull(request.getHeader("Authorization"))
            assertEquals(1,available.requestCount)
            capture("restored.png")
        }
    }

    private class MemoryTokens : TokenStorage {
        private var access: String? = "synthetic-old-access"
        private var refresh: String? = "synthetic-refresh"
        override fun getAccessToken() = access
        override fun getRefreshToken() = refresh
        override fun hasTokens() = access != null && refresh != null
        override fun saveTokens(accessToken: String, refreshToken: String?) { access = accessToken; if (refreshToken != null) refresh = refreshToken }
        override fun clear() { access = null; refresh = null }
    }
}
