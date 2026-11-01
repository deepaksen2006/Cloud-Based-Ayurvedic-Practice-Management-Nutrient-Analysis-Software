package com.example.vedaahar.network.dto

import com.google.gson.annotations.SerializedName

data class BookingSlotDto(
    val id: Long = 0,
    @SerializedName("doctor_id") val doctorId: Long = 0,
    @SerializedName("doctor_name") val doctorName: String? = null,
    @SerializedName("hospital_id") val hospitalId: Long = 0,
    @SerializedName("hospital_name") val hospitalName: String? = null,
    @SerializedName("starts_at") val startsAt: String? = null,
    @SerializedName("ends_at") val endsAt: String? = null,
    @SerializedName("time_zone") val timeZone: String? = null,
    val capacity: Int = 0
)

data class AppointmentDto(
    val id: Long = 0,
    @SerializedName("slot_id") val slotId: Long = 0,
    @SerializedName("doctor_id") val doctorId: Long = 0,
    @SerializedName("doctor_name") val doctorName: String? = null,
    @SerializedName("hospital_id") val hospitalId: Long = 0,
    @SerializedName("hospital_name") val hospitalName: String? = null,
    @SerializedName("starts_at") val startsAt: String? = null,
    @SerializedName("ends_at") val endsAt: String? = null,
    @SerializedName("time_zone") val timeZone: String? = null,
    val status: String? = null,
    val revision: Int = 0,
    @SerializedName("created_at") val createdAt: String? = null,
    @SerializedName("updated_at") val updatedAt: String? = null
)

data class AppointmentRequestDto(@SerializedName("slot_id") val slotId: Long,
                                 @SerializedName("idempotency_key") val idempotencyKey: String)
data class AppointmentCancelDto(@SerializedName("expected_revision") val expectedRevision: Int,
                                val reason: String = "PATIENT_REQUEST")
