package com.example.vedaahar.network

import com.example.vedaahar.network.dto.FinalReportResponse
import okhttp3.ResponseBody
import retrofit2.Response
import retrofit2.http.GET
import retrofit2.http.Headers
import retrofit2.http.Path
import retrofit2.http.Query
import retrofit2.http.Streaming

interface ApprovedPdfApi {
    @Streaming
    @Headers("Accept: application/pdf")
    @GET("api/agentic/plans/{id}/report/")
    suspend fun download(@Path("id") id: Long, @Query("version") version: Int,
                         @Query("content_fingerprint") fingerprint: String): Response<ResponseBody>

    @Headers("Accept: application/json")
    @GET("api/agentic/plans/{id}/report/")
    suspend fun metadata(@Path("id") id: Long, @Query("version") version: Int,
                         @Query("content_fingerprint") fingerprint: String): Response<FinalReportResponse>
}
