package com.example.vedaahar.document

import android.app.Application
import android.content.ContentValues
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.os.SystemClock
import android.provider.MediaStore
import android.view.WindowManager
import android.view.accessibility.AccessibilityNodeInfo
import androidx.compose.runtime.*
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.lifecycle.ViewModelStore
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.document.ui.MedicalDocumentResultsScreen
import com.example.vedaahar.document.ui.UploadMedicalDocumentScreen
import com.example.vedaahar.document.ui.UploadMedicalDocumentSection
import com.example.vedaahar.document.upload.*
import com.example.vedaahar.network.ApiClient
import com.example.vedaahar.network.PatientSession
import com.example.vedaahar.network.TokenStorage
import com.example.vedaahar.network.dto.AuthRequest
import com.example.vedaahar.ui.theme.VedAaharTheme
import com.google.gson.GsonBuilder
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.runBlocking
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.UUID

/** Real system picker/HTTP/worker/OCR; synthetic account and memory-only session. */
@RunWith(AndroidJUnit4::class)
class MedicalDocumentsRuntimeTest {
    @get:Rule val rule = createComposeRule()
    private val app get() = InstrumentationRegistry.getInstrumentation().targetContext.applicationContext as Application
    private val models = ViewModelStore()
    private val runId = UUID.randomUUID().toString()
    private lateinit var tokens: MemoryTokens
    private lateinit var repository: MedicalDocumentRepository
    private lateinit var api: MedicalDocumentApi
    private lateinit var upload: MedicalDocumentViewModel
    private lateinit var evidence: File
    private val session = MutableStateFlow<String?>("synthetic-runtime-$runId")

    @Before fun prepareIsolatedRuntime() {
        check(app.packageName == "com.vedamrit.stabilizationtest")
        check(BuildConfig.AGENTIC_API_BASE_URL == "http://172.16.106.25:8000/")
        check(BuildConfig.DEBUG_API_CONNECT_HOST == "127.0.0.1")
        InstrumentationRegistry.getInstrumentation().runOnMainSync {
            ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED)
                .filter { it.packageName == app.packageName }.forEach {
                    it.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
                }
        }
        val registration = runBlocking { ApiClient.authApi().register(AuthRequest(
            "medical-runtime-$runId@example.invalid", "Synthetic-only-${UUID.randomUUID()}")) }
        assertEquals("Synthetic registration", 201, registration.code())
        val pair = requireNotNull(registration.body())
        tokens = MemoryTokens(pair.access, pair.refresh)
        val captured = requireNotNull(session.value)
        val guard = { check(session.value == captured) { "Synthetic session changed" } }
        val folder = File(app.cacheDir, "medical-runtime-stage-$runId").apply { check(mkdirs()) }
        evidence = File(File(app.cacheDir, "medical-runtime-evidence"), runId).apply { check(mkdirs()) }
        api = ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL, tokens, MedicalDocumentApi::class.java,
            PatientSession.keyFor(pair.access, BuildConfig.AGENTIC_API_BASE_URL), { session.value == captured })
        repository = MedicalDocumentRepository(api, captured, { session.value }, DocumentFileStager(folder, guard),
            PrivateUploadJournal(folder, guard), DocumentPreviewDecoder::decode)
        rule.runOnIdle {
            upload = MedicalDocumentViewModel(repository, session)
            models.put("synthetic-upload", upload)
        }
    }

    @After fun releaseSyntheticModels() {
        if (app.packageName == "com.vedamrit.stabilizationtest") {
            rule.runOnIdle { models.clear() }
            if (::tokens.isInitialized) tokens.clear()
        }
    }

    private fun fixture(): Pair<String, ByteArray> {
        val name = "MedicalRuntime-Synthetic-Avery-${runId.take(8)}.png"
        val bitmap = Bitmap.createBitmap(1800, 700, Bitmap.Config.ARGB_8888).apply { eraseColor(Color.WHITE) }
        val canvas = Canvas(bitmap)
        val paint = Paint().apply { color = Color.BLACK; textSize = 42f }
        listOf("SYNTHETIC DEMO - NOT A REAL PATIENT", "Patient Name: Avery Example",
            "Hospital Name: Synthetic Test Laboratory", "Report Date: 12/06/2026",
            "Medical document runtime integration check").forEachIndexed { index, text ->
            canvas.drawText(text, 50f, 90f + index * 110, paint)
        }
        val bytes = ByteArrayOutputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it); it.toByteArray() }
        bitmap.recycle()
        val values = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, name); put(MediaStore.Downloads.MIME_TYPE, "image/png")
            put(MediaStore.Downloads.RELATIVE_PATH, "Download/"); put(MediaStore.Downloads.IS_PENDING, 1)
        }
        val uri = requireNotNull(app.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values))
        app.contentResolver.openOutputStream(uri)!!.use { it.write(bytes) }
        app.contentResolver.update(uri, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null)
        return name to bytes
    }

    private fun pickNativeFile(name: String) {
        val automation = InstrumentationRegistry.getInstrumentation().uiAutomation
        fun find(node: AccessibilityNodeInfo?): AccessibilityNodeInfo? {
            if (node == null) return null
            if (node.text?.toString() == name) return node
            for (index in 0 until node.childCount) find(node.getChild(index))?.let { return it }
            return null
        }
        val deadline = SystemClock.elapsedRealtime() + 25000
        while (SystemClock.elapsedRealtime() < deadline) {
            var node = find(automation.rootInActiveWindow)
            while (node != null && !node.isClickable) node = node.parent
            if (node?.performAction(AccessibilityNodeInfo.ACTION_CLICK) == true) return
            SystemClock.sleep(250)
        }
        fail("The generated synthetic PNG was not visible in the system file picker")
    }

    private fun capture(name: String) {
        File(evidence, name).outputStream().use {
            rule.onRoot().captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG, 100, it)
        }
    }

    @Test fun nativePickerRealUploadOcrResultsHistoryAndOriginal() {
        val (name, original) = fixture()
        rule.setContent {
            var showUpload by remember { mutableStateOf(false) }
            var selectedId by remember { mutableStateOf<String?>(null) }
            var results by remember { mutableStateOf<MedicalDocumentResultsViewModel?>(null) }
            VedAaharTheme {
                when {
                    selectedId != null -> MedicalDocumentResultsScreen(selectedId!!, { selectedId = null }, requireNotNull(results))
                    showUpload -> UploadMedicalDocumentScreen(onBack = { showUpload = false },
                        onNavigateToMyDocuments = { fail("Unexpected legacy navigation") },
                        onViewDocument = { fail("Unexpected local document navigation") }, model = upload,
                        onOpenServerDocument = { id ->
                            results = MedicalDocumentResultsViewModel(repository, session, id).also { models.put("synthetic-results", it) }
                            selectedId = id
                        })
                    else -> UploadMedicalDocumentSection(onUploadClick = { showUpload = true })
                }
            }
        }
        capture("01-home.png")
        rule.onNodeWithText("Upload Document").performClick()
        rule.onNodeWithText("Upload from Files").performScrollTo().performClick()
        pickNativeFile(name)
        rule.waitUntil(20000) { upload.state.value.stage in setOf(UploadStage.PreviewReady, UploadStage.Failed) }
        assertEquals(upload.state.value.notice, UploadStage.PreviewReady, upload.state.value.stage)
        capture("02-selected-png.png")
        rule.onNodeWithText("Upload Document").performScrollTo().performClick()
        rule.waitUntil(180000) { upload.state.value.document?.status in setOf("completed", "completed_with_warnings", "no_readable_text", "failed") }
        val document = requireNotNull(upload.state.value.document)
        assertTrue("OCR must complete: ${document.status}", document.status in setOf("completed", "completed_with_warnings"))
        assertFalse(document.verified); assertTrue(document.reviewRequired)
        capture("03-upload-completed.png")
        rule.onNodeWithText("View OCR results").performScrollTo().performClick()
        rule.waitUntil(20000) { rule.onAllNodesWithText("Patient name in document: Avery Example").fetchSemanticsNodes().isNotEmpty() }
        rule.onNodeWithText("OCR Extracted \u2014 Not Medically Verified").performScrollTo().assertIsDisplayed()
        capture("04-ocr-results.png")
        val detail = runBlocking { repository.detail(document.id) }
        assertEquals(name, detail.file.name)
        assertTrue(detail.extraction!!.asJsonObject.get("raw_text").asString.contains("Avery Example"))
        assertFalse(detail.verified); assertTrue(detail.reviewRequired)
        assertTrue(runBlocking { repository.history().results.any { it.id == detail.id } })
        runBlocking {
            val response = api.content(detail.id)
            assertEquals(200, response.code())
            assertArrayEquals(original, requireNotNull(response.body()).use { it.bytes() })
        }
        File(evidence, "extraction.json").writeText(GsonBuilder().setPrettyPrinting().create().toJson(detail))
    }

    private class MemoryTokens(@Volatile private var access: String?, @Volatile private var refresh: String?) : TokenStorage {
        override fun getAccessToken() = access
        override fun getRefreshToken() = refresh
        override fun hasTokens() = !access.isNullOrBlank() && !refresh.isNullOrBlank()
        override fun saveTokens(accessToken: String, refreshToken: String?) { access = accessToken; if (refreshToken != null) refresh = refreshToken }
        override fun clear() { access = null; refresh = null }
    }
}
