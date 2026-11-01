package com.example.vedaahar.network

import com.example.vedaahar.network.dto.*
import retrofit2.Response
import retrofit2.http.*

interface BookingAvailabilityApi {
    @GET("api/booking/availability/")
    suspend fun slots(@Query("doctor_id") doctorId: Long? = null,
                      @Query("hospital_id") hospitalId: Long? = null,
                      @Query("page") page: Int = 1,
                      @Query("page_size") pageSize: Int = 20): Response<CarePage<BookingSlotDto>>
}

/** Patient endpoints only; no staff, activation or verification capability. */
interface BookingPatientApi {
    @GET("api/booking/appointments/")
    suspend fun appointments(@Query("page") page: Int = 1, @Query("page_size") pageSize: Int = 20): Response<CarePage<AppointmentDto>>

    @GET("api/booking/appointments/{id}/")
    suspend fun appointment(@Path("id") id: Long): Response<AppointmentDto>

    @POST("api/booking/appointments/")
    suspend fun request(@Body body: AppointmentRequestDto): Response<AppointmentDto>

    @POST("api/booking/appointments/{id}/cancel/")
    suspend fun cancel(@Path("id") id: Long, @Body body: AppointmentCancelDto): Response<AppointmentDto>
}
