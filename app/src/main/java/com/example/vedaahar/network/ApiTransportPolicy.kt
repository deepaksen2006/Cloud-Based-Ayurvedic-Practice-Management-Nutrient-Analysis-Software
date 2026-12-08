package com.example.vedaahar.network

import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.Interceptor
import okhttp3.Response
import java.io.IOException

/** Retains platform certificate and hostname validation; no alternate TLS path. */
class ApiTransportPolicy(baseUrl:String,private val release:Boolean):Interceptor {
    private val origin=validateBase(baseUrl,release)
    override fun intercept(chain:Interceptor.Chain):Response {
        val url=chain.request().url
        if((release&&!url.isHttps)||url.host!=origin.host||url.port!=origin.port||url.scheme!=origin.scheme||
            url.username.isNotEmpty()||url.password.isNotEmpty()||url.queryParameterNames.any {it.lowercase() in sensitive})
            throw IOException("API transport policy rejected this request.")
        return chain.proceed(chain.request())
    }
    companion object {
        private val sensitive=setOf("password","current_password","new_password","token","access","access_token","refresh","refresh_token","credential","api_key","secret","authorization")
        fun validateBase(value:String,release:Boolean):HttpUrl {
            val url=value.toHttpUrl()
            require((!release||url.isHttps)&&url.username.isEmpty()&&url.password.isEmpty()&&url.query==null&&url.fragment==null&&value.endsWith('/')) {
                "API base must use HTTPS in release and contain no credentials, query or fragment."
            }
            return url
        }
    }
}
