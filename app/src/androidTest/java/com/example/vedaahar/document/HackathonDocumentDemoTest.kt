package com.example.vedaahar.document

import android.app.Application
import android.content.ContentValues
import android.graphics.Color
import android.graphics.Paint
import android.graphics.pdf.PdfDocument
import android.os.SystemClock
import android.provider.MediaStore
import android.view.WindowManager
import android.view.accessibility.AccessibilityNodeInfo
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.MainActivity
import com.example.vedaahar.document.upload.MedicalDocumentApi
import com.example.vedaahar.network.*
import com.example.vedaahar.network.dto.AuthRequest
import com.example.vedaahar.network.dto.PatientProfileDto
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.util.UUID

/** Full real navigation/picker/HTTP/worker/OCR run. Only synthetic disposable accounts. */
@RunWith(AndroidJUnit4::class)
class HackathonDocumentDemoTest {
    @get:Rule val rule = createAndroidComposeRule<MainActivity>()
    private val app get() = rule.activity.applicationContext as Application
    private val tokens get() = AuthTokenStore(app)
    private val evidence get() = File(app.cacheDir, "hackathon-evidence").apply { mkdirs() }
    private data class Account(val email: String, val password: String)
    @Before fun guardIsolatedIdentity() {
        check(app.packageName == "com.vedamrit.medicaluploadtest")
        check(BuildConfig.AGENTIC_API_BASE_URL == "http://127.0.0.1:8766/")
        keepAwake()
    }
    private fun keepAwake() = rule.runOnUiThread {
        rule.activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }
    private fun account(): Account {
        val account = Account("demo-${UUID.randomUUID()}@example.invalid", "Demo-test-${UUID.randomUUID()}")
        val registered = runBlocking { ApiClient.authApi().register(AuthRequest(account.email, account.password)) }
        assertEquals(201, registered.code())
        val pair = registered.body()!!
        rule.runOnIdle { tokens.saveTokens(pair.access, pair.refresh) }
        val profile = runBlocking { ApiClient.profileApi(app).putProfile(PatientProfileDto(name = "Avery Example", age = 30,
            gender = "Other", heightCm = "170", weightKg = "65", dietaryPreference = "vegetarian",
            goal = "general wellness", activityLevel = "moderate", pregnancyInformation = "not_applicable")) }
        assertTrue("Synthetic profile setup HTTP ${profile.code()}", profile.isSuccessful)
        rule.runOnIdle { tokens.clear() }
        return account
    }
    private fun waitText(text: String, timeout: Long = 15000, substring: Boolean = false) {
        try {
            rule.waitUntil(timeout) { rule.onAllNodesWithText(text, substring = substring).fetchSemanticsNodes().isNotEmpty() }
        } catch (error: Throwable) {
            File(evidence, "failed-ui.txt").writeText(rule.onRoot().printToString())
            screenshot("failed-ui.png")
            throw error
        }
    }
    private fun login(account: Account) {
        waitText("Join as a Patient")
        rule.onNodeWithText("Join as a Patient").performScrollTo().performClick()
        waitText("Enter your email")
        rule.onNode(hasSetTextAction() and hasText("Enter your email")).performTextInput(account.email)
        rule.onNode(hasSetTextAction() and hasText("Enter your password")).performTextInput(account.password)
        androidx.test.espresso.Espresso.closeSoftKeyboard()
        rule.onNodeWithText("Login").performScrollTo().performClick()
        rule.waitUntil(20000) { tokens.getAccessToken() != null }
        // Genuine consent/profile navigation, without synthetic completion flags.
        rule.waitUntil(15000) {
            rule.onAllNodesWithText("I Agree & Continue", substring = true).fetchSemanticsNodes().isNotEmpty() ||
                rule.onAllNodesWithText("Upload Your\nDocument").fetchSemanticsNodes().isNotEmpty()
        }
        if (rule.onAllNodesWithText("I Agree & Continue", substring = true).fetchSemanticsNodes().isNotEmpty()) {
            rule.onNodeWithText("I Agree & Continue", substring = true).performScrollTo().performClick()
            waitText("Save and Continue")
            rule.onNodeWithText("Save and Continue").performScrollTo().performClick()
        }
        waitText("Upload Your\nDocument", 20000)
    }
    private fun screenshot(name: String) {
        File(evidence, name).outputStream().use {
            rule.onRoot().captureToImage().asAndroidBitmap().compress(android.graphics.Bitmap.CompressFormat.PNG, 100, it)
        }
    }
    private fun syntheticPdf(): String {
        val name = "DemoSynthetic-Avery-${UUID.randomUUID().toString().take(8)}.pdf"
        val values = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, name)
            put(MediaStore.Downloads.MIME_TYPE, "application/pdf")
            put(MediaStore.Downloads.RELATIVE_PATH, "Download/")
            put(MediaStore.Downloads.IS_PENDING, 1)
        }
        val uri = requireNotNull(app.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values))
        val pdf = PdfDocument()
        try {
            val page = pdf.startPage(PdfDocument.PageInfo.Builder(612, 792, 1).create())
            val paint = Paint().apply { color = Color.BLACK; textSize = 17f }
            listOf("SYNTHETIC DEMO - NOT A REAL PATIENT", "Patient Name: Avery Example",
                "Hospital Name: Synthetic Test Laboratory", "Report Date: 12/06/2026",
                "Test Name | Result | Reference Range", "Hemoglobin | 13.5 | 12.0 - 16.0 g/dL",
                "Glucose | 95 | 70 - 100 mg/dL").forEachIndexed { i, text -> page.canvas.drawText(text, 35f, 90f + i * 45, paint) }
            pdf.finishPage(page)
            app.contentResolver.openOutputStream(uri)!!.use { pdf.writeTo(it) }
        } finally { pdf.close() }
        app.contentResolver.update(uri, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null)
        File(evidence, "sample-name.txt").writeText(name)
        return name
    }
    private fun pickNativeFile(name: String) {
        val automation = InstrumentationRegistry.getInstrumentation().uiAutomation
        fun find(node: AccessibilityNodeInfo?): AccessibilityNodeInfo? {
            if (node == null) return null
            if (node.text?.toString() == name) return node
            for (i in 0 until node.childCount) find(node.getChild(i))?.let { return it }
            return null
        }
        val end = SystemClock.elapsedRealtime() + 20000
        while (SystemClock.elapsedRealtime() < end) {
            var node = find(automation.rootInActiveWindow)
            if (node != null) {
                while (node != null && !node.isClickable) node = node.parent
                if (node?.performAction(AccessibilityNodeInfo.ACTION_CLICK) == true) return
            }
            SystemClock.sleep(250)
        }
        fail("Synthetic PDF not visible in the native file picker's recent list")
    }
    private fun profileHistory() {
        rule.onAllNodesWithText("Profile").onLast().performClick()
        waitText("My Medical Documents")
        rule.onNodeWithText("My Medical Documents").performScrollTo().performClick()
        waitText("Private documents for your signed-in patient account.")
    }
    private fun logoutFromProfile() {
        rule.onNodeWithText("Logout").performScrollTo()
        // The existing dashboard overlays its tab bar. Scroll the profile to
        // its true end, as a user would, before tapping the logout control.
        rule.onNode(hasScrollAction() and hasAnyDescendant(hasText("Logout")))
            .performTouchInput { swipeUp(startY = height * 0.65f, endY = height * 0.2f) }
        rule.onNodeWithText("Logout").performClick()
        waitText("Are you sure you want to logout?")
        rule.onAllNodesWithText("Logout").filter(hasClickAction()).onLast().performClick()
        waitText("Join as a Patient")
    }
    @Test fun realPatientLoginHomeNativePdfOcrResultsHistoryAndAccountIsolation() {
        val first = account(); val second = account()
        File(evidence, "demo-login.txt").writeText("DISPOSABLE SYNTHETIC ACCOUNTS ONLY\nDjango: ${BuildConfig.AGENTIC_API_BASE_URL}\nPatient A: ${first.email}\nPassword A: ${first.password}\nPatient B: ${second.email}\nPassword B: ${second.password}\n")
        rule.activityRule.scenario.recreate(); keepAwake()
        login(first)
        screenshot("01-home.png")
        val name = syntheticPdf()
        rule.onNodeWithText("Upload Your\nDocument").performScrollTo().performClick()
        waitText("Upload from Files")
        rule.onNodeWithText("Upload from Files").performScrollTo().performClick()
        pickNativeFile(name)
        waitText("PDF preview", 15000, substring = true)
        screenshot("02-selected-pdf.png")
        rule.onNodeWithText("Upload Document").performScrollTo().performClick()
        waitText("View OCR results", 30000)
        rule.onNodeWithText("View OCR results").performScrollTo().performClick()
        waitText("Medical document results")
        waitText("Patient name in document: Avery Example", 90000)
        rule.onNodeWithText("OCR Extracted \u2014 Not Medically Verified").performScrollTo().assertIsDisplayed()
        screenshot("03-results.png")
        rule.onNodeWithText("Extracted medical text").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("SYNTHETIC DEMO", substring = true).assertExists()
        screenshot("04-raw-text.png")
        val api = ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL, tokens, MedicalDocumentApi::class.java)
        val doc = runBlocking { api.list().body()!!.results.single { it.file.name == name } }
        val detail = runBlocking { api.detail(doc.id).body()!! }
        assertTrue(detail.status in setOf("completed", "completed_with_warnings"))
        assertTrue(detail.extraction!!.asJsonObject.get("raw_text").asString.contains("Avery Example"))
        assertFalse(detail.verified); assertTrue(detail.reviewRequired)
        File(evidence, "extraction-synthetic.json").writeText(com.google.gson.GsonBuilder().setPrettyPrinting().create().toJson(detail))
        assertTrue("The synthetic pipe-delimited table should return lab rows", detail.extraction!!.asJsonObject.getAsJsonArray("lab_results").size() > 0)
        rule.onNodeWithText("Lab results \u2014 source values").performScrollTo().assertIsDisplayed()
        screenshot("05-labs.png")
        rule.onNodeWithText("View original").performScrollTo().performClick()
        rule.waitUntil(20000) { rule.onAllNodesWithContentDescription("Authenticated original preview").fetchSemanticsNodes().isNotEmpty() }
        rule.onNodeWithContentDescription("Authenticated original preview").performScrollTo().assertIsDisplayed()
        screenshot("06-original.png")
        rule.onNodeWithText("Back").performClick()
        rule.onNodeWithContentDescription("Back").performClick()
        profileHistory()
        waitText(name)
        screenshot("07-history.png")
        rule.onNodeWithText(name).performClick()
        waitText("Patient name in document: Avery Example")
        rule.onNodeWithText("Back").performClick()
        rule.onNodeWithText("Back").performClick()
        logoutFromProfile()
        login(second)
        profileHistory()
        waitText("No server documents yet.")
        rule.onNodeWithText(name).assertDoesNotExist()
        assertEquals(404, runBlocking { api.detail(doc.id).code() })
        screenshot("08-second-patient-empty.png")
        rule.onNodeWithText("Back").performClick()
        logoutFromProfile()
        login(first)
        profileHistory(); waitText(name)
        screenshot("09-restored-history.png")
        // Leave the isolated app on its real server history for the presenter.
    }

}
