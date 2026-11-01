package com.example.vedaahar.document.upload

import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import okio.Buffer
import java.io.ByteArrayInputStream
import java.io.IOException
import java.io.InputStream

class DocumentUploadFilesTest {
    @get:Rule val temp = TemporaryFolder()
    private fun stager(guard: () -> Unit = {}) = DocumentFileStager(temp.root, guard)
    @Test fun unknownSizeReadsActualBytesAndPreservesOriginal() {
        val staged = stager().stage("report.png", "image/png", null) { ByteArrayInputStream(testPng) }
        assertEquals(testPng.size.toLong(), staged.size)
        assertArrayEquals(testPng, stager().file(staged).readBytes())
    }
    @Test fun emptyAndUnsupportedAndMismatchedContentRejectedWithoutFiles() {
        for ((bytes, name, mime) in listOf(Triple(byteArrayOf(), "a.png", "image/png"),
                Triple("hello".toByteArray(), "a.pdf", "application/pdf"), Triple(testPng, "a.jpg", "image/jpeg"),
                Triple(testPng, "a.exe", "image/png"))) {
            try { stager().stage(name, mime, null) { ByteArrayInputStream(bytes) }; fail() }
            catch (error: DocumentUploadException) { assertEquals(DocumentErrorType.File, error.type) }
        }
        assertEquals(0, temp.root.listFiles()!!.size)
    }
    @Test fun declaredOversizeRejectedWithoutOpeningSource() {
        try { stager().stage("a.png", "image/png", MAX_DOCUMENT_BYTES + 1) { throw AssertionError("opened") }; fail() }
        catch (_: DocumentUploadException) { }
    }
    @Test fun lyingOrUnknownSizeStopsAtStreamLimitAndCleansPartialFile() {
        var consumed = 0L
        val stream = object : InputStream() {
            override fun read(): Int = 0
            override fun read(buffer: ByteArray, offset: Int, length: Int): Int {
                consumed += length; buffer.fill(0, offset, offset + length); return length
            }
        }
        try { stager().stage("a.png", "image/png", 1) { stream }; fail() }
        catch (_: DocumentUploadException) { }
        assertTrue(consumed <= MAX_DOCUMENT_BYTES + 65536)
        assertEquals(0, temp.root.listFiles()!!.size)
    }
    @Test fun safeFilenameHasNoPathComponentsAndInternalKeyIsOpaque() {
        val staged = stager().stage("C:\\private\\report.png", "image/png", null) { ByteArrayInputStream(testPng) }
        assertEquals("report.png", staged.name)
        assertFalse(staged.path!!.contains("report"))
        assertTrue(staged.key.matches(Regex("[a-f0-9-]{36}")))
    }
    @Test fun jpgAndPdfSignaturesAndOctetStreamAcceptedForDecoderValidation() {
        for ((bytes, name) in listOf("%PDF-1.7\nsynthetic".toByteArray() to "a.pdf", byteArrayOf(-1, -40, -1, 0) to "a.jpeg")) {
            val staged = stager().stage(name, "application/octet-stream", null) { ByteArrayInputStream(bytes) }
            assertEquals(bytes.size.toLong(), staged.size)
        }
    }
    @Test fun sourceFailureAndCancellationCleanPartialFiles() {
        try { stager().stage("a.png", null, null) { throw IOException("private path") }; fail() } catch (_: IOException) { }
        try { stager().stage("a.png", null, null, { throw kotlinx.coroutines.CancellationException() }) { ByteArrayInputStream(testPng) }; fail() }
        catch (_: kotlinx.coroutines.CancellationException) { }
        assertEquals(0, temp.root.listFiles()!!.size)
    }
    @Test fun progressIsRealAndRequestBodyIsRepeatable() {
        val files = stager()
        val staged = files.stage("a.png", "image/png", null) { ByteArrayInputStream(testPng) }
        val progress = mutableListOf<Long>()
        val body = DocumentProgressBody(files.file(staged), staged.mime, {}, { sent, total ->
            assertEquals(staged.size, total); progress.add(sent)
        })
        repeat(2) {
            val buffer = Buffer(); body.writeTo(buffer); assertArrayEquals(testPng, buffer.readByteArray())
        }
        assertEquals(listOf(0L, staged.size, 0L, staged.size), progress)
    }
    @Test fun sessionChangePreventsReplayAndForeignPathCannotBeOpened() {
        val files = stager()
        val staged = files.stage("a.png", "image/png", null) { ByteArrayInputStream(testPng) }
        try { DocumentProgressBody(files.file(staged), staged.mime, { throw IOException("session changed") }, { _, _ -> }).writeTo(Buffer()); fail() }
        catch (_: IOException) { }
        try { files.file(staged.copy(path = temp.newFolder().resolve("foreign.png").path)); fail() }
        catch (_: DocumentUploadException) { }
    }
    @Test fun ownerAndEpochBothPartitionTheCache() {
        assertNotEquals(documentOwnerHash("origin|a|epoch-1"), documentOwnerHash("origin|b|epoch-1"))
        assertNotEquals(documentOwnerHash("origin|a|epoch-1"), documentOwnerHash("origin|a|epoch-2"))
    }
    @Test fun restartCleanupKeepsPendingReplayAndNeverSweepsUnmanagedFiles() {
        val files = stager()
        val pending = files.stage("a.png", "image/png", null) { ByteArrayInputStream(testPng) }
        val orphan = files.stage("b.png", "image/png", null) { ByteArrayInputStream(testPng) }
        val unmanaged = temp.newFile("unmanaged-original.txt").apply { writeText("preserve") }
        files.cleanupOrphans(pending)
        assertTrue(java.io.File(pending.path!!).exists())
        assertFalse(java.io.File(orphan.path!!).exists())
        assertEquals("preserve", unmanaged.readText())
    }
}
