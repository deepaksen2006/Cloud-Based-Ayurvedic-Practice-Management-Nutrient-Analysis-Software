package com.example.vedaahar.document.upload

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody
import okio.BufferedSink
import java.io.File
import java.io.FileOutputStream
import java.io.InputStream
import java.security.MessageDigest
import java.util.UUID

const val MAX_DOCUMENT_BYTES = 10L * 1024 * 1024
fun documentOwnerHash(value: String) = MessageDigest.getInstance("SHA-256").digest(value.toByteArray())
    .joinToString("") { "%02x".format(it) }
data class UploadOperation(val key: String, val name: String, val mime: String, val size: Long,
    val path: String?, val posts: Int = 0, val started: Boolean = false, val documentId: String? = null)
interface UploadJournal {
    fun load(): UploadOperation?
    fun save(operation: UploadOperation)
    fun clear()
}

/** Flat, feature-owned namespace; no legacy document files are read or adopted. */
class DocumentFileStager(private val folder: File, private val guard: () -> Unit) {
    fun stage(name: String?, declaredMime: String?, declaredSize: Long?, checkActive: () -> Unit = {}, open: () -> InputStream): UploadOperation {
        guard()
        if (declaredSize != null && declaredSize > MAX_DOCUMENT_BYTES) fail("Choose a document of 10 MiB or less.")
        val key = UUID.randomUUID().toString()
        folder.mkdirs()
        val part = File(folder, "$key.part")
        check(part.createNewFile())
        try {
            var count = 0L
            val signature = java.io.ByteArrayOutputStream(8)
            open().use { input ->
                FileOutputStream(part).use { output ->
                    val buffer = ByteArray(65536)
                    while (true) {
                        guard()
                        checkActive()
                        val read = input.read(buffer)
                        if (read < 0) break
                        if (read == 0) continue
                        count += read
                        if (count > MAX_DOCUMENT_BYTES) fail("Choose a document of 10 MiB or less.")
                        if (signature.size() < 8) signature.write(buffer, 0, minOf(read, 8 - signature.size()))
                        output.write(buffer, 0, read)
                    }
                    output.fd.sync()
                }
            }
            if (count == 0L) fail("The selected document is empty.")
            val prefix = signature.toByteArray()
            val extension = when {
                prefix.take(5).toByteArray().contentEquals("%PDF-".toByteArray()) -> "pdf"
                prefix.contentEquals(byteArrayOf(0x89.toByte(), 80, 78, 71, 13, 10, 26, 10)) -> "png"
                prefix.size >= 3 && prefix[0] == 0xff.toByte() && prefix[1] == 0xd8.toByte() && prefix[2] == 0xff.toByte() -> "jpg"
                else -> fail("Use a valid PDF, JPEG or PNG document.")
            }
            val mime = when (extension) { "pdf" -> "application/pdf"; "png" -> "image/png"; else -> "image/jpeg" }
            val originalName = name.orEmpty().replace('\\', '/').substringAfterLast('/').filter { !it.isISOControl() }.take(180)
            val safeName = originalName.ifBlank { "document.$extension" }.let {
                if (!it.contains('.')) "$it.$extension" else it
            }
            val suffix = safeName.substringAfterLast('.').lowercase()
            if (suffix !in (if (extension == "jpg") setOf("jpg", "jpeg") else setOf(extension)) ||
                (!declaredMime.isNullOrBlank() && declaredMime !in setOf(mime, "application/octet-stream")))
                fail("The document content does not match its file type.")
            guard()
            val final = File(folder, "$key.$extension")
            check(!final.exists() && part.renameTo(final))
            return UploadOperation(key, safeName, mime, count, final.absolutePath)
        } catch (error: Throwable) {
            part.delete()
            throw error
        }
    }

    fun file(operation: UploadOperation): File {
        guard()
        val file = operation.path?.let(::File) ?: fail("Choose the original document again.")
        if (file.canonicalFile.parentFile != folder.canonicalFile ||
            !file.name.matches(Regex("[0-9a-f-]{36}\\.(pdf|jpg|png)")) ||
            !file.isFile || file.length() != operation.size || operation.size !in 1..MAX_DOCUMENT_BYTES)
            fail("The staged original is unavailable. Choose the document again.")
        return file
    }

    fun remove(operation: UploadOperation?) {
        operation?.path?.let { path ->
            val file = File(path)
            if (file.canonicalFile.parentFile == folder.canonicalFile &&
                file.name.matches(Regex("[0-9a-f-]{36}\\.(pdf|jpg|png|part)"))) file.delete()
        }
    }

    /** Called once before this process starts preparation; retain the replayable operation. */
    fun cleanupOrphans(keep: UploadOperation?) {
        guard()
        val retained = keep?.path?.let { File(it).canonicalFile }
        folder.listFiles()?.filter { file -> file.isFile &&
            file.canonicalFile.parentFile == folder.canonicalFile && file.canonicalFile != retained &&
            file.name.matches(Regex("[0-9a-f-]{36}\\.(pdf|jpg|png|part)")) }?.forEach { it.delete() }
    }

    private fun fail(message: String): Nothing = throw DocumentUploadException(DocumentErrorType.File, message)
}

class DocumentProgressBody(private val file: File, private val mime: String, private val guard: () -> Unit,
                           private val progress: (Long, Long) -> Unit) : RequestBody() {
    override fun contentType() = mime.toMediaType()
    override fun contentLength() = file.length()
    override fun writeTo(sink: BufferedSink) {
        val total = contentLength()
        if (total !in 1..MAX_DOCUMENT_BYTES) throw java.io.IOException("Staged document size is invalid.")
        guard()
        progress(0, total)
        file.inputStream().use { input ->
            val buffer = ByteArray(32768)
            var sent = 0L
            while (true) {
                guard()
                val read = input.read(buffer)
                if (read < 0) break
                if (read == 0) continue
                sink.write(buffer, 0, read)
                sent += read
                if (sent > total) throw java.io.IOException("Staged document changed.")
                progress(sent, total)
            }
            if (sent != total) throw java.io.IOException("Staged document changed.")
        }
    }
}
