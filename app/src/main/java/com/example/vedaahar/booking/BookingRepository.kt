package com.example.vedaahar.booking

import com.example.vedaahar.network.BookingAvailabilityApi
import com.example.vedaahar.network.BookingPatientApi
import com.example.vedaahar.network.dto.*
import kotlinx.coroutines.CancellationException
import retrofit2.Response
import java.io.IOException
import java.security.MessageDigest

enum class BookingError { AUTH, FORBIDDEN, CONFLICT, UNAVAILABLE, NOT_FOUND, INVALID, OFFLINE, SERVER, PARSE }
class BookingFailure(val kind: BookingError) : Exception(kind.name)
internal fun bookingOwnerHash(owner: String?): String? = owner?.let { value ->
    MessageDigest.getInstance("SHA-256").digest(value.toByteArray()).joinToString("") { "%02x".format(it) }
}

class BookingRepository(
    private val availability: BookingAvailabilityApi,
    private val patient: BookingPatientApi,
    private val owner: String?,
    private val currentOwner: () -> String?
) {
    val ownerHash: String? = bookingOwnerHash(owner)
    fun currentSession() = owner != null && owner == currentOwner()
    private fun requireSession() { if (!currentSession()) throw BookingFailure(BookingError.AUTH) }

    suspend fun slots(doctorId: Long?, hospitalId: Long?, page: Int): CarePage<BookingSlotDto> = call {
        availability.slots(doctorId, hospitalId, page)
    }
    suspend fun appointments(page: Int): CarePage<AppointmentDto> = privateCall { patient.appointments(page) }
    suspend fun detail(id: Long): AppointmentDto = privateCall { patient.appointment(id) }
    suspend fun request(slot: Long, key: String): AppointmentDto = privateCall { patient.request(AppointmentRequestDto(slot, key)) }
    suspend fun cancel(id: Long, revision: Int): AppointmentDto = privateCall { patient.cancel(id, AppointmentCancelDto(revision)) }

    private suspend fun <T> privateCall(block: suspend () -> Response<T>): T {
        requireSession()
        try {
            val value = call(block)
            requireSession()
            return value
        } catch (error: CancellationException) { throw error }
        catch (error: Exception) {
            requireSession()
            throw error
        }
    }
    private suspend fun <T> call(block: suspend () -> Response<T>): T {
        try {
            val response = block()
            if (!response.isSuccessful) throw BookingFailure(when (response.code()) {
                400 -> BookingError.INVALID; 401 -> BookingError.AUTH; 403 -> BookingError.FORBIDDEN
                404 -> BookingError.NOT_FOUND; 409 -> BookingError.CONFLICT; 503 -> BookingError.UNAVAILABLE
                else -> BookingError.SERVER
            })
            return response.body() ?: throw BookingFailure(BookingError.PARSE)
        } catch (cancelled: CancellationException) { throw cancelled }
        catch (error: BookingFailure) { throw error }
        catch (_: IOException) { throw BookingFailure(BookingError.OFFLINE) }
        catch (_: Exception) { throw BookingFailure(BookingError.PARSE) }
    }
}
