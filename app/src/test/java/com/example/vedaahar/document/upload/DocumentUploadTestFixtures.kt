package com.example.vedaahar.document.upload

import okhttp3.MultipartBody
import okhttp3.RequestBody
import okhttp3.ResponseBody
import okio.Buffer
import retrofit2.Response
import java.io.ByteArrayInputStream
import java.util.UUID

val testPng = byteArrayOf(0x89.toByte(), 80, 78, 71, 13, 10, 26, 10) + ByteArray(100)
fun source(bytes: ByteArray = testPng, name: String = "synthetic.png", mime: String? = "image/png", size: Long? = null) = object : DocumentSelection {
    override val name = name
    override val mime = mime
    override val declaredSize = size
    override fun open() = ByteArrayInputStream(bytes)
}
class MemoryJournal : UploadJournal {
    var operation: UploadOperation? = null
    override fun load() = operation
    override fun save(operation: UploadOperation) { this.operation = operation }
    override fun clear() { operation = null }
}
fun document(status: String = "completed_with_warnings", id: String = UUID.randomUUID().toString()) = ServerMedicalDocument(
    id, "Synthetic document", status, 1, ServerDocumentFile("synthetic.png", "image/png", testPng.size.toLong(), 1))
class FakeDocumentApi : MedicalDocumentApi {
    var onList: suspend () -> Response<MedicalDocumentPage> = { Response.success(MedicalDocumentPage(emptyList(), null)) }
    override suspend fun list(offset: Int, limit: Int) = onList()
    val keys = mutableListOf<String>()
    val payloads = mutableListOf<ByteArray>()
    var onUpload: suspend () -> Response<ServerMedicalDocument> = { Response.success(202, document()) }
    var onResolve: suspend () -> Response<ServerMedicalDocument> = { Response.error(404, ResponseBody.create(null, "{}")) }
    var onDetail: suspend () -> Response<ServerMedicalDocument> = { Response.success(document()) }
    var resolves = 0
    var details = 0
    var onContent: suspend () -> Response<ResponseBody> = { throw UnsupportedOperationException() }
    override suspend fun upload(key: String, file: MultipartBody.Part, type: RequestBody): Response<ServerMedicalDocument> {
        keys.add(key)
        val buffer = Buffer(); file.body.writeTo(buffer); payloads.add(buffer.readByteArray())
        return onUpload()
    }
    override suspend fun resolve(key: String): Response<ServerMedicalDocument> { resolves++; return onResolve() }
    override suspend fun detail(id: String): Response<ServerMedicalDocument> { details++; return onDetail() }
    override suspend fun content(id: String): Response<ResponseBody> = onContent()
    override suspend fun retry(id: String, key: String, request: RetryDocumentRequest): Response<ServerMedicalDocument> = throw UnsupportedOperationException()
}
