package com.example.vedaahar.booking

import android.content.Context
import android.util.AtomicFile
import org.json.JSONObject
import java.io.File
import java.util.UUID

data class PendingBooking(val ownerHash: String, val slotId: Long, val key: String)
interface BookingPendingStore {
    fun read(): PendingBooking?
    fun save(value: PendingBooking)
    fun clear()
}
class MemoryBookingPendingStore : BookingPendingStore {
    private var value: PendingBooking? = null
    override fun read() = value
    override fun save(value: PendingBooking) { this.value = value }
    override fun clear() { value = null }
}

/** Only an unfinished request UUID/slot/account hash, never an appointment cache. */
class PatientBookingPendingStore(context: Context, owner: String?) : BookingPendingStore {
    private val file = bookingOwnerHash(owner)?.let { hash -> AtomicFile(File(context.noBackupFilesDir, "booking-pending/$hash.json")) }
    override fun read(): PendingBooking? = runCatching {
        val json = JSONObject(file?.readFully()?.toString(Charsets.UTF_8) ?: return null)
        val hash = json.getString("owner")
        val id = json.getLong("slot").takeIf { it > 0 } ?: return null
        val key = json.getString("key")
        UUID.fromString(key)
        PendingBooking(hash, id, key)
    }.getOrNull()
    override fun save(value: PendingBooking) {
        val target = checkNotNull(file)
        val stream = target.startWrite()
        try {
            val json = JSONObject().put("owner", value.ownerHash).put("slot", value.slotId).put("key", value.key)
            stream.write(json.toString().toByteArray(Charsets.UTF_8))
            target.finishWrite(stream)
        } catch (error: Exception) { target.failWrite(stream); throw error }
    }
    override fun clear() { file?.delete() }
}
