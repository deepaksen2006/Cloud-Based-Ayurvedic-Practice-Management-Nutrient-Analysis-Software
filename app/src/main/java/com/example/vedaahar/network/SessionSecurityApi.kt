package com.example.vedaahar.network

import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.POST

class PasswordChangeRequest(val current_password:String,val new_password:String) {
    override fun toString()="PasswordChangeRequest(redacted)"
}

interface SessionSecurityApi {
    @POST("api/auth/logout-all/") suspend fun logoutAll():Response<Unit>
    @POST("api/auth/password/change/") suspend fun changePassword(@Body body:PasswordChangeRequest):Response<Unit>
}
