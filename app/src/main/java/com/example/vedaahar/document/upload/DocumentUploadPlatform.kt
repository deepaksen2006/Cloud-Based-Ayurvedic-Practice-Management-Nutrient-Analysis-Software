package com.example.vedaahar.document.upload

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.graphics.Matrix
import android.graphics.pdf.PdfRenderer
import android.media.ExifInterface
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.provider.OpenableColumns
import android.util.AtomicFile
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.network.AuthTokenStore
import com.example.vedaahar.network.PatientSession
import com.google.gson.Gson
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import java.io.File
import java.io.InputStream

interface DocumentSelection {
    val name: String?
    val mime: String?
    val declaredSize: Long?
    fun open(): InputStream
}
data class DocumentPreview(val bitmap: Bitmap?, val pages: Int, val label: String)

class UriDocumentSelection(context: Context, private val uri: Uri) : DocumentSelection {
    private val resolver = context.applicationContext.contentResolver
    override var name: String? = null; private set
    override var declaredSize: Long? = null; private set
    override val mime: String? get() = resolver.getType(uri)
    init {
        resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { cursor ->
            if (cursor.moveToFirst()) {
                val n = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                val s = cursor.getColumnIndex(OpenableColumns.SIZE)
                if (n >= 0) name = cursor.getString(n)
                if (s >= 0 && !cursor.isNull(s)) declaredSize = cursor.getLong(s).takeIf { it >= 0 }
            }
        }
    }
    override fun open() = resolver.openInputStream(uri) ?: throw DocumentUploadException(DocumentErrorType.File, "The document could not be opened.")
}

object DocumentPreviewDecoder {
    fun decode(file: File, mime: String): DocumentPreview = try {
        if (mime == "application/pdf") {
            ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY).use { descriptor ->
                PdfRenderer(descriptor).use { renderer ->
                    require(renderer.pageCount in 1..20)
                    renderer.openPage(0).use { page ->
                        require(page.width in 1..10000 && page.height in 1..10000)
                        val scale = 1280f / maxOf(page.width, page.height)
                        val bitmap = Bitmap.createBitmap(maxOf(1, (page.width * scale).toInt()),
                            maxOf(1, (page.height * scale).toInt()), Bitmap.Config.ARGB_8888)
                        bitmap.eraseColor(Color.WHITE)
                        try { page.render(bitmap, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY) }
                        catch (error: Exception) { bitmap.recycle(); throw error }
                        DocumentPreview(bitmap, renderer.pageCount, "PDF preview · page 1 of ${renderer.pageCount}")
                    }
                }
            }
        } else {
            val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeFile(file.path, bounds)
            require(bounds.outWidth > 0 && bounds.outHeight > 0 && bounds.outWidth.toLong() * bounds.outHeight <= 25000000)
            require(bounds.outMimeType == mime)
            var sample = 1
            while (maxOf(bounds.outWidth, bounds.outHeight) / sample > 1280) sample *= 2
            val source = requireNotNull(BitmapFactory.decodeFile(file.path, BitmapFactory.Options().apply { inSampleSize = sample }))
            val orientation = if (mime == "image/jpeg") ExifInterface(file.path).getAttributeInt(
                ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL) else ExifInterface.ORIENTATION_NORMAL
            val transform = Matrix().apply {
                when (orientation) {
                    2 -> setScale(-1f, 1f)
                    3 -> setRotate(180f)
                    4 -> setScale(1f, -1f)
                    5 -> { setRotate(90f); postScale(-1f, 1f) }
                    6 -> setRotate(90f)
                    7 -> { setRotate(270f); postScale(-1f, 1f) }
                    8 -> setRotate(270f)
                }
            }
            val oriented = Bitmap.createBitmap(source, 0, 0, source.width, source.height, transform, true)
            if (oriented !== source) source.recycle()
            DocumentPreview(oriented, 1, "Selected image preview")
        }
    } catch (_: Exception) {
        throw DocumentUploadException(DocumentErrorType.File, "The document cannot be previewed. It may be corrupt, encrypted or exceed page/image limits.")
    }
}

/** One application-context observer survives navigation; refresh does not change its stamp. */
class DocumentSessionMonitor private constructor(private val context: Context) {
    private val tokens = AuthTokenStore(context)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val state = MutableStateFlow(stamp())
    val changes: StateFlow<String?> = state
    private val unregister = tokens.observeChanges {
        val next = stamp()
        val previous = state.value
        if (next != previous) {
            state.value = next
            if (previous != null) scope.launch { eraseOwnedSession(folder(previous)) }
        }
    }
    init {
        // Only our new no-backup staging namespace; legacy local records are untouched.
        val root = File(context.noBackupFilesDir, "medical_uploads")
        val current = state.value
        val activeFolder = current?.let(::folder)
        root.listFiles()?.filter { it.isDirectory && it.name.matches(Regex("[a-f0-9]{64}")) &&
            it.canonicalFile != activeFolder?.canonicalFile }?.forEach(::eraseOwnedSession)
        if (current != null) runCatching {
            val guard = { check(stamp() == current) }
            val journal = PrivateUploadJournal(folder(current), guard)
            DocumentFileStager(folder(current), guard).cleanupOrphans(journal.load())
        }
    }
    fun stamp(): String? = PatientSession.keyFor(tokens.getAccessToken(), BuildConfig.AGENTIC_API_BASE_URL)
        ?.takeIf { !tokens.getRefreshToken().isNullOrBlank() }
        ?.let { "$it|${tokens.sessionEpoch()}|${documentOwnerHash(tokens.getRefreshToken().orEmpty())}" }
    fun folder(stamp: String) = File(context.noBackupFilesDir, "medical_uploads/${documentOwnerHash(stamp)}")
    private fun eraseOwnedSession(folder: File) {
        val root = File(context.noBackupFilesDir, "medical_uploads").canonicalFile
        if (folder.canonicalFile.parentFile != root) return
        folder.listFiles()?.filter { it.isFile && (it.name.matches(Regex("[0-9a-f-]{36}\\.(pdf|png|jpg|part)")) ||
            it.name in setOf("operation.json", "operation.json.bak", "operation.json.new")) }?.forEach { it.delete() }
        if (folder.listFiles()?.isEmpty() == true) folder.delete()
    }
    companion object {
        @Volatile private var instance: DocumentSessionMonitor? = null
        fun get(context: Context): DocumentSessionMonitor = instance ?: synchronized(this) {
            instance ?: DocumentSessionMonitor(context.applicationContext).also { instance = it }
        }
    }
}

class PrivateUploadJournal(private val folder: File, private val guard: () -> Unit) : UploadJournal {
    private val json = Gson()
    private fun atomic(): AtomicFile { folder.mkdirs(); return AtomicFile(File(folder, "operation.json")) }
    override fun load(): UploadOperation? {
        guard()
        val file = File(folder, "operation.json")
        if (!file.exists() && !File(folder, "operation.json.bak").exists()) return null
        return try {
            atomic().openRead().use { input ->
                val bytes = input.readNBytesCompat(8192)
                json.fromJson(String(bytes, Charsets.UTF_8), UploadOperation::class.java).also {
                    require(java.util.UUID.fromString(it.key).toString() == it.key && it.posts in 0..3 && it.size in 1..MAX_DOCUMENT_BYTES)
                    guard()
                }
            }
        } catch (error: DocumentUploadException) { throw error }
          catch (_: Exception) { clear(); null }
    }
    override fun save(operation: UploadOperation) {
        guard()
        val atomic = atomic()
        val output = atomic.startWrite()
        try {
            output.write(json.toJson(operation).toByteArray(Charsets.UTF_8))
            guard()
            atomic.finishWrite(output)
        } catch (error: Exception) { atomic.failWrite(output); throw error }
    }
    override fun clear() { atomic().delete() }
}

internal fun InputStream.readNBytesCompat(maximum: Int): ByteArray {
    val output = java.io.ByteArrayOutputStream()
    val buffer = ByteArray(1024)
    while (true) {
        val size = read(buffer, 0, minOf(buffer.size, maximum + 1 - output.size()))
        if (size < 0) break
        if (size == 0) continue
        output.write(buffer, 0, size)
        require(output.size() <= maximum)
    }
    return output.toByteArray()
}
