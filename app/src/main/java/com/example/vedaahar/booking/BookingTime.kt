package com.example.vedaahar.booking

import com.example.vedaahar.network.dto.AppointmentDto
import com.example.vedaahar.network.dto.BookingSlotDto
import java.text.ParsePosition
import java.text.SimpleDateFormat
import java.util.*

/** RFC3339 instants on API 24+, including Django microseconds. No naive-time guesses. */
object BookingTime {
    private val pattern = Regex("^(\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}:\\d{2})(?:\\.(\\d{1,9}))?(Z|[+-]\\d{2}:\\d{2})$")
    private val zones = TimeZone.getAvailableIDs().toSet()
    fun millis(value: String?): Long? {
        val match = pattern.matchEntire(value ?: return null) ?: return null
        val normalized = "${match.groupValues[1]}.${match.groupValues[2].padEnd(3, '0').take(3)}${match.groupValues[3]}"
        val format = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSSXXX", Locale.US).apply { isLenient = false }
        val position = ParsePosition(0)
        return format.parse(normalized, position)?.time?.takeIf { position.index == normalized.length }
    }
    fun validZone(value: String?) = value != null && value in zones
    private fun format(value: String?, zone: String?, pattern: String): String {
        val timestamp = millis(value) ?: return "Time unavailable"
        if (!validZone(zone)) return "Time zone unavailable"
        return SimpleDateFormat(pattern, Locale.getDefault()).apply { timeZone = TimeZone.getTimeZone(zone) }.format(Date(timestamp))
    }
    fun dateKey(value: String?, zone: String?) = format(value, zone, "yyyy-MM-dd")
    fun date(value: String?, zone: String?) = format(value, zone, "EEE, d MMM yyyy")
    fun time(value: String?, zone: String?) = format(value, zone, "h:mm a Z")
}

fun BookingSlotDto.validFuture(now: Long): Boolean {
    val start = BookingTime.millis(startsAt) ?: return false
    val end = BookingTime.millis(endsAt) ?: return false
    return id > 0 && doctorId > 0 && hospitalId > 0 && !doctorName.isNullOrBlank() && !hospitalName.isNullOrBlank() &&
        capacity == 1 && BookingTime.validZone(timeZone) && start > now && end - start in 60_000L..(4 * 60 * 60 * 1000L)
}

val AppointmentStatuses = setOf("REQUESTED", "CONFIRMED", "CANCELLED", "DECLINED", "COMPLETED", "NO_SHOW")
fun AppointmentDto.valid(): Boolean = id > 0 && slotId > 0 && doctorId > 0 && hospitalId > 0 &&
    !doctorName.isNullOrBlank() && !hospitalName.isNullOrBlank() && status in AppointmentStatuses && revision > 0 &&
    BookingTime.validZone(timeZone) && BookingTime.millis(startsAt)?.let { start -> BookingTime.millis(endsAt)?.let { it > start } } == true
fun AppointmentDto.canCancel(now: Long): Boolean = status in setOf("REQUESTED", "CONFIRMED") && (BookingTime.millis(startsAt) ?: 0) > now
fun AppointmentDto.upcoming(now: Long): Boolean = status in setOf("REQUESTED", "CONFIRMED") && (BookingTime.millis(endsAt) ?: 0) > now
fun appointmentStatus(value: String?): String = when (value) {
    "REQUESTED" -> "Requested — awaiting confirmation"
    "CONFIRMED" -> "Confirmed"
    "CANCELLED" -> "Cancelled"
    "DECLINED" -> "Declined"
    "COMPLETED" -> "Completed"
    "NO_SHOW" -> "No show"
    else -> "Status unavailable"
}
