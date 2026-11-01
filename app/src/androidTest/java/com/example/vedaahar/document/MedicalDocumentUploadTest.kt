package com.example.vedaahar.document

import android.app.Application
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.pdf.PdfDocument
import android.media.ExifInterface
import androidx.compose.runtime.*
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.core.content.FileProvider
import androidx.lifecycle.ViewModelStore
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import android.view.WindowManager
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.document.ui.UploadMedicalDocumentScreen
import com.example.vedaahar.document.ui.UploadMedicalDocumentSection
import com.example.vedaahar.document.upload.*
import com.example.vedaahar.network.*
import com.example.vedaahar.network.dto.AuthRequest
import com.example.vedaahar.network.dto.TokenRefreshRequest
import com.example.vedaahar.ui.theme.VedAaharTheme
import kotlinx.coroutines.runBlocking
import org.junit.*
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.runner.RunWith
import java.io.File
import java.util.UUID

/** Runs only in the fresh, separately installed medicaluploadtest application UID. */
@RunWith(AndroidJUnit4::class)
class MedicalDocumentUploadTest {
    @get:Rule val rule = createComposeRule()
    private val instrumentation get() = InstrumentationRegistry.getInstrumentation()
    private val app get() = instrumentation.targetContext.applicationContext as Application
    private val tokens get() = AuthTokenStore(app)
    private val store = ViewModelStore()
    private val fixtures = mutableListOf<File>()
    private lateinit var model: MedicalDocumentViewModel
    @Before fun setup() {
        assumeTrue(app.packageName == "com.vedamrit.medicaluploadtest")
        assumeTrue(BuildConfig.AGENTIC_API_BASE_URL.startsWith("http://127.0.0.1:"))
        instrumentation.runOnMainSync {
            listOf(Stage.RESUMED, Stage.STARTED, Stage.PAUSED, Stage.STOPPED).flatMap {
                ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(it)
            }.filter { it.packageName == app.packageName }.forEach {
                it.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            }
        }
        val auth = runBlocking { ApiClient.authApi().register(AuthRequest("doc-${UUID.randomUUID()}@example.invalid", "Synthetic-test-${UUID.randomUUID()}")) }
        assertEquals(201, auth.code())
        val pair = requireNotNull(auth.body())
        instrumentation.runOnMainSync { tokens.saveTokens(pair.access, pair.refresh) }
    }
    @After fun cleanup() {
        if (app.packageName == "com.vedamrit.medicaluploadtest") {
            instrumentation.runOnMainSync { store.clear(); tokens.clear() }
            fixtures.forEach { it.delete() }
        }
    }
    private fun screen(homeEntry: Boolean = false) {
        rule.setContent {
            var showUpload by remember { mutableStateOf(!homeEntry) }
            VedAaharTheme {
                if (!showUpload) UploadMedicalDocumentSection(onUploadClick = { showUpload = true })
                else {
                    val remembered = remember {
                        MedicalDocumentViewModel.factory(app).create(MedicalDocumentViewModel::class.java).also { model = it; store.put("document", it) }
                    }
                    UploadMedicalDocumentScreen(onBack = {}, onNavigateToMyDocuments = { fail("Legacy history was opened") },
                        onViewDocument = { fail("Legacy clinical viewer was opened") }, model = remembered)
                }
            }
        }
    }
    private fun fixture(extension: String): File = File(File(app.cacheDir, "camera_documents").apply { mkdirs() },
        "fixture-${UUID.randomUUID()}.$extension").also { fixtures.add(it) }
    private fun png(): File = fixture("png").also { file ->
        val bitmap = Bitmap.createBitmap(1600, 500, Bitmap.Config.ARGB_8888)
        bitmap.eraseColor(Color.WHITE)
        val paint = Paint().apply { color = Color.BLACK; textSize = 42f }
        val canvas = Canvas(bitmap)
        listOf("Patient Name: Avery Example", "Hospital: Synthetic Test Laboratory", "Report Date: 12/06/2026").forEachIndexed { i, text -> canvas.drawText(text, 50f, 90f + 100 * i, paint) }
        file.outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }; bitmap.recycle()
    }
    private fun select(file: File, unknownSize: Boolean = false) {
        val uri = FileProvider.getUriForFile(app, "${app.packageName}.fileprovider", file)
        rule.runOnIdle { model.select {
            val source = UriDocumentSelection(app, uri)
            if (!unknownSize) source else object : DocumentSelection {
                override val name = source.name; override val mime = source.mime; override val declaredSize: Long? = null
                override fun open() = source.open()
            }
        } }
        rule.waitUntil(15000) { model.state.value.stage in setOf(UploadStage.PreviewReady, UploadStage.Failed) }
        assertEquals(model.state.value.notice, UploadStage.PreviewReady, model.state.value.stage)
    }
    private fun screenshot(name: String) {
        val folder = File(app.cacheDir, "medical-upload-evidence").apply { mkdirs() }
        File(folder, name).outputStream().use { rule.onRoot().captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG, 100, it) }
    }
    @Test fun homeEntryRealPngUploadPollsDjangoAndKeepsHistoryUntouched() {
        val legacy = app.getSharedPreferences("vedamrit_medical_documents", 0).all.toMap()
        screen(homeEntry = true)
        rule.onNodeWithText("Upload Document").performClick()
        rule.onNodeWithText("Upload Medical Document").assertIsDisplayed()
        val original = png(); select(original, unknownSize = true)
        assertNotNull(model.state.value.preview!!.bitmap)
        rule.onNodeWithContentDescription("Selected image preview").performScrollTo()
        rule.onNodeWithText("Upload Medical Document").assertIsDisplayed()
        screenshot("selected-png.png")
        rule.onNodeWithText("Upload Document").performScrollTo().performClick()
        rule.waitUntil(90000) { model.state.value.stage in setOf(UploadStage.Completed, UploadStage.CompletedWithWarnings, UploadStage.NoReadableText, UploadStage.Failed) }
        assertEquals(model.state.value.notice, UploadStage.CompletedWithWarnings, model.state.value.stage)
        val result = requireNotNull(model.state.value.document)
        assertFalse(result.verified); assertTrue(result.reviewRequired)
        val key = requireNotNull(model.state.value.operation).key
        val api = ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL, tokens, MedicalDocumentApi::class.java)
        runBlocking {
            assertEquals(result.id, api.resolve(key).body()!!.id)
            val received = api.content(result.id).body()!!.use { it.bytes() }
            assertArrayEquals(original.readBytes(), received)
        }
        assertEquals(legacy, app.getSharedPreferences("vedamrit_medical_documents", 0).all)
        screenshot("completed-png.png")
    }
    @Test fun realTwoPagePdfPreviewAndUploadPreserveEveryOriginalPage() {
        screen()
        val file = fixture("pdf")
        val pdf = PdfDocument()
        try {
            for (pageNumber in 1..2) {
                val page = pdf.startPage(PdfDocument.PageInfo.Builder(612, 792, pageNumber).create())
                val paint = Paint().apply { color = Color.BLACK; textSize = 18f }
                page.canvas.drawText("Patient Name: Avery Example", 40f, 100f, paint)
                page.canvas.drawText("Report Date: 12/06/2026", 40f, 140f, paint)
                page.canvas.drawText("Synthetic document page $pageNumber", 40f, 180f, paint)
                pdf.finishPage(page)
            }
            file.outputStream().use { pdf.writeTo(it) }
        } finally { pdf.close() }
        select(file)
        assertEquals(2, model.state.value.preview!!.pages)
        rule.onNodeWithContentDescription("PDF preview · page 1 of 2").assertExists()
        rule.onNodeWithText("PDF preview · page 1 of 2").performScrollTo()
        screenshot("selected-pdf.png")
        rule.onNodeWithText("Upload Document").performScrollTo().performClick()
        rule.waitUntil(90000) { model.state.value.document?.status in setOf("completed", "completed_with_warnings", "no_readable_text", "failed") }
        assertEquals("completed_with_warnings", model.state.value.document!!.status)
        assertEquals(2, model.state.value.document!!.file.pages)
        val api = ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL, tokens, MedicalDocumentApi::class.java)
        runBlocking { assertArrayEquals(file.readBytes(), api.content(model.state.value.document!!.id).body()!!.use { it.bytes() }) }
    }
    @Test fun sameUserLogoutReloginClearsPreviewEvenWithIdenticalTokenPair() {
        screen(); select(png())
        val epoch = tokens.sessionEpoch(); val access = tokens.getAccessToken()!!; val refresh = tokens.getRefreshToken()!!
        rule.runOnIdle { tokens.clear(); tokens.saveTokens(access, refresh) }
        rule.waitUntil(5000) { model.state.value.stage == UploadStage.SessionExpired }
        assertNotEquals(epoch, tokens.sessionEpoch())
        assertNull(model.state.value.preview); assertNull(model.state.value.operation)
    }
    @Test fun accountSwitchClearsPreparedDocumentAndRejectsOldRepository() {
        screen(); select(png())
        val second = runBlocking { ApiClient.authApi().register(AuthRequest("doc-${UUID.randomUUID()}@example.invalid", "Synthetic-${UUID.randomUUID()}")) }.body()!!
        rule.runOnIdle { tokens.saveTokens(second.access, second.refresh) }
        rule.waitUntil(5000) { model.state.value.stage == UploadStage.SessionExpired }
        assertFalse(model.repository.valid()); assertNull(model.state.value.preview)
    }
    @Test fun invalidAccessRefreshesThroughRealDjangoWithoutChangingSessionEpoch() {
        screen(); select(png())
        val epoch = tokens.sessionEpoch()
        val original = tokens.getAccessToken()!!
        val pieces = original.split('.')
        val signature = (if (pieces[2].first() == 'A') "B" else "A") + pieces[2].drop(1)
        rule.runOnIdle { tokens.saveTokens("${pieces[0]}.${pieces[1]}.$signature") }
        rule.runOnIdle { model.upload() }
        rule.waitUntil(90000) { model.state.value.document?.status in setOf("completed", "completed_with_warnings", "failed") }
        assertEquals("completed_with_warnings", model.state.value.document!!.status)
        assertEquals(epoch, tokens.sessionEpoch())
        assertNotEquals("${pieces[0]}.${pieces[1]}.$signature", tokens.getAccessToken())
    }
    @Test fun nativePhotoTargetPreservesExifOrientationAndDeletesOwnedCaptureAfterStaging() {
        screen()
        lateinit var uri: android.net.Uri
        rule.runOnIdle { uri = model.cameraTarget(app) }
        val file = File(File(app.cacheDir, "camera_documents"), uri.lastPathSegment!!)
        val bitmap = Bitmap.createBitmap(1200, 600, Bitmap.Config.ARGB_8888); bitmap.eraseColor(Color.WHITE)
        app.contentResolver.openOutputStream(uri)!!.use { bitmap.compress(Bitmap.CompressFormat.JPEG, 95, it) }; bitmap.recycle()
        ExifInterface(file.path).apply { setAttribute(ExifInterface.TAG_ORIENTATION, "6"); saveAttributes() }
        rule.runOnIdle { model.finishCamera(app, true) }
        rule.waitUntil(15000) { model.state.value.stage in setOf(UploadStage.PreviewReady, UploadStage.Failed) }
        assertEquals(model.state.value.notice, UploadStage.PreviewReady, model.state.value.stage)
        val preview = model.state.value.preview!!.bitmap!!
        assertTrue(preview.height > preview.width)
        rule.waitUntil(5000) { !file.exists() }
    }
    @Test fun corruptImagesAndEncryptedPdfAreRejectedBeforeUpload() {
        screen()
        val badImage = fixture("png").apply { writeBytes(byteArrayOf(0x89.toByte(), 80, 78, 71, 13, 10, 26, 10)) }
        val encrypted = fixture("pdf").apply {
            outputStream().use { output -> instrumentation.context.assets.open("medical_upload/encrypted.pdf").use { it.copyTo(output) } }
        }
        for (file in listOf(badImage, encrypted)) {
            val uri = FileProvider.getUriForFile(app, "${app.packageName}.fileprovider", file)
            rule.runOnIdle { model.select { UriDocumentSelection(app, uri) } }
            rule.waitUntil(15000) { model.state.value.stage == UploadStage.Failed }
            assertNull(model.state.value.document)
            assertNull(model.state.value.preview)
            assertTrue(model.state.value.notice!!.contains("previewed"))
        }
    }
}
