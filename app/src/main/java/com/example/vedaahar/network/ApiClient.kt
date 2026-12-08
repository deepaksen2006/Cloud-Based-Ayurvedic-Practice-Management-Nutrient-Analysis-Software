package com.example.vedaahar.network

import android.content.Context
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.document.upload.MedicalDocumentApi
import com.example.vedaahar.document.upload.DocumentHttpBoundary
import okhttp3.OkHttpClient
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import java.util.concurrent.TimeUnit

object ApiClient {
    fun voiceApi(context: Context, owner: String?): VoiceGatewayApi = createAuthenticatedApi(
        BuildConfig.AGENTIC_API_BASE_URL, AuthTokenStore(context), VoiceGatewayApi::class.java, owner)
    fun authApi(): AuthApi = createAuthApi(BuildConfig.AGENTIC_API_BASE_URL)

    fun agenticApi(context: Context): AgenticApi {
        val tokenStore = AuthTokenStore(context)
        return createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL, tokenStore, AgenticApi::class.java,
            PatientSession.currentKey(context))
    }

    fun profileApi(context: Context): ProfileApi {
        val tokenStore = AuthTokenStore(context)
        return createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL, tokenStore, ProfileApi::class.java,
            PatientSession.currentKey(context))
    }

    fun createAuthApi(baseUrl: String): AuthApi {
        return createAuthApiService(baseUrl, AuthApi::class.java)
    }

    fun <T> createAuthApiService(baseUrl: String, service: Class<T>): T {
        ApiTransportPolicy.validateBase(baseUrl,!BuildConfig.DEBUG)
        val client = OkHttpClient.Builder()
            .addInterceptor(ApiTransportPolicy(baseUrl,!BuildConfig.DEBUG))
            .followRedirects(false)
            .followSslRedirects(false)
            .withDebugApiConnection(baseUrl)
            .withBookingIsolation()
            .connectTimeout(20, TimeUnit.SECONDS)
            .readTimeout(if (service == HospitalDiscoveryApi::class.java) 80 else 30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            .apply {
                if (service == AuthApi::class.java || service == SessionLogoutApi::class.java || service == com.example.vedaahar.doctor.data.DoctorAuthApi::class.java) {
                    // One bounded attempt. Auth requests must neither follow a
                    // redirect carrying refresh credentials nor retry an outage.
                    connectTimeout(5, TimeUnit.SECONDS)
                    readTimeout(10, TimeUnit.SECONDS)
                    writeTimeout(10, TimeUnit.SECONDS)
                    callTimeout(12, TimeUnit.SECONDS)
                    retryOnConnectionFailure(false)
                    followRedirects(false)
                    followSslRedirects(false)
                }
            }
            .build()

        return Retrofit.Builder()
            .baseUrl(baseUrl)
            .client(client)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(service)
    }

    fun <T> createAuthenticatedApi(
        baseUrl: String,
        tokenStore: TokenStorage,
        service: Class<T>,
        expectedPatientKey: String? = null,
        requestGuard: (() -> Boolean)? = null
    ): T {
        ApiTransportPolicy.validateBase(baseUrl,!BuildConfig.DEBUG)
        val authApi = createAuthApi(baseUrl)
        val client = OkHttpClient.Builder()
            .addInterceptor(ApiTransportPolicy(baseUrl,!BuildConfig.DEBUG))
            .followRedirects(false)
            .followSslRedirects(false)
            .withDebugApiConnection(baseUrl)
            .withBookingIsolation()
            .connectTimeout(20, TimeUnit.SECONDS)
            .readTimeout(if (service == AgenticApi::class.java) 180 else 60, TimeUnit.SECONDS)
            .writeTimeout(60, TimeUnit.SECONDS)
            .apply {
                if (service == VoiceGatewayApi::class.java || service == MedicalDocumentApi::class.java ||
                    service == ApprovedPdfApi::class.java || service == DraftPdfApi::class.java ||
                    service == com.example.vedaahar.doctor.data.DoctorApi::class.java) {
                    callTimeout(if (service == MedicalDocumentApi::class.java) 75 else 40, TimeUnit.SECONDS)
                    retryOnConnectionFailure(false)
                    followRedirects(false)
                    followSslRedirects(false)
                }
            }
            .apply {
                if (requestGuard != null) addInterceptor { chain ->
                    if (!runCatching { requestGuard() }.getOrDefault(false)) throw java.io.IOException("Patient session changed.")
                    chain.proceed(chain.request())
                }
                if (service == MedicalDocumentApi::class.java) addNetworkInterceptor(DocumentHttpBoundary {
                    requestGuard?.invoke() != false
                })
            }
            .addInterceptor(AuthInterceptor(
                tokenProvider = { tokenStore.getAccessToken() },
                refreshTokenProvider = { tokenStore.getRefreshToken() },
                expectedPatientKey = expectedPatientKey,
                patientKeyForToken = { PatientSession.keyFor(it, baseUrl) },
                snapshotProvider = tokenStore::snapshot
            ))
            .addInterceptor { chain ->
                val request = chain.request().newBuilder()
                if (BuildConfig.AGENTIC_DRAFT_PREVIEW) request.header("X-VedAmrit-Draft-Preview", "1")
                chain.proceed(request.build())
            }
            .authenticator(TokenRefreshAuthenticator(tokenStore, authApi))
            .build()

        return Retrofit.Builder()
            .baseUrl(baseUrl)
            .client(client)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(service)
    }

    private fun OkHttpClient.Builder.withDebugApiConnection(baseUrl: String): OkHttpClient.Builder = apply {
        if (BuildConfig.DEBUG && BuildConfig.DEBUG_API_CONNECT_HOST.isNotBlank() &&
            baseUrl.trimEnd('/') == BuildConfig.AGENTIC_API_BASE_URL.trimEnd('/')) {
            addInterceptor(DebugApiConnectionInterceptor(baseUrl, BuildConfig.DEBUG_API_CONNECT_HOST))
        }
    }
}
