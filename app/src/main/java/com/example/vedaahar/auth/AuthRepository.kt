package com.example.vedaahar.auth

import com.example.vedaahar.agentic.AgenticApiErrorType
import com.example.vedaahar.agentic.AgenticApiResult
import com.example.vedaahar.network.AuthApi
import com.example.vedaahar.network.TokenStorage
import com.example.vedaahar.network.dto.AuthRequest
import com.example.vedaahar.network.dto.AuthResponse
import com.example.vedaahar.network.dto.TokenRefreshRequest
import com.google.gson.JsonSyntaxException
import com.google.gson.JsonParser
import kotlinx.coroutines.CancellationException
import retrofit2.Response
import java.io.IOException
import java.net.ConnectException
import java.net.SocketTimeoutException

class AuthRepository(
    private val authApi: AuthApi,
    private val tokenStore: TokenStorage
) {
    suspend fun login(email: String, password: String): AgenticApiResult<AuthResponse> {
        return authenticate(saveSession = true) {
            authApi.login(AuthRequest(email.trim(), password))
        }
    }

    suspend fun register(email: String, password: String): AgenticApiResult<AuthResponse> {
        return authenticate(saveSession = false) {
            authApi.register(AuthRequest(email.trim(), password))
        }
    }

    suspend fun refreshSession(): AgenticApiResult<Unit> {
        val captured = tokenStore.snapshot()
        val refresh = captured.refresh?.takeIf { it.isNotBlank() }
        if (refresh == null) {
            tokenStore.clearIfCurrent(captured)
            return AgenticApiResult.Error(AgenticApiErrorType.AuthenticationRequired, "Please sign in to continue.")
        }
        return try {
            val response = authApi.refresh(TokenRefreshRequest(refresh))
            if (!captured.matches(tokenStore.snapshot())) {
                response.errorBody()?.close()
                return AgenticApiResult.Error(AgenticApiErrorType.AuthenticationRequired, "Your patient session changed. Please retry.")
            }
            if (response.isSuccessful) {
                val access = response.body()?.access
                if (access.isNullOrBlank()) {
                    // A malformed response does not prove the saved session expired.
                    AgenticApiResult.Error(AgenticApiErrorType.Parse, "Django returned an unreadable session response. Your saved session is kept; retry when the server is available.")
                } else {
                    if (tokenStore.replace(captured, access, refresh)) AgenticApiResult.Success(Unit)
                    else AgenticApiResult.Error(AgenticApiErrorType.AuthenticationRequired, "Your session changed. Please sign in again.")
                }
            } else {
                response.errorBody()?.close()
                if (response.code() in setOf(400, 401, 403)) {
                    tokenStore.clearIfCurrent(captured)
                    AgenticApiResult.Error(AgenticApiErrorType.AuthenticationExpired, "Your session expired. Please sign in again.")
                } else {
                    AgenticApiResult.Error(response.errorType(), "Django could not restore your session. Your saved session is kept. Check the backend and retry.")
                }
            }
        } catch (error: CancellationException) {
            throw error
        } catch (_: SocketTimeoutException) {
            AgenticApiResult.Error(AgenticApiErrorType.Timeout, "Django did not respond. Start the backend and reconnect the phone, then retry. Your saved session is kept.")
        } catch (_: IOException) {
            AgenticApiResult.Error(AgenticApiErrorType.Network, "Cannot reach Django. Check the backend and phone connection, then retry. Your saved session is kept.")
        } catch (_: RuntimeException) {
            AgenticApiResult.Error(AgenticApiErrorType.Parse, "Django's session response could not be read. Your saved session is kept; please retry.")
        }
    }

    fun isSessionAvailable(): Boolean = tokenStore.hasTokens()

    fun logout() {
        tokenStore.clear()
    }

    private suspend fun authenticate(
        saveSession: Boolean,
        block: suspend () -> Response<AuthResponse>
    ): AgenticApiResult<AuthResponse> {
        val captured = tokenStore.snapshot()
        if (saveSession && tokenStore is com.example.vedaahar.network.AuthTokenStore && !tokenStore.canStartSession()) {
            return AgenticApiResult.Error(AgenticApiErrorType.Network, "Reconnect and finish pending server sign-outs before signing in again.")
        }
        return try {
            val response = block()
            if (response.isSuccessful) {
                if (!saveSession && response.code()==202) return AgenticApiResult.Success(AuthResponse("","",null))
                val body = response.body()
                    ?: return AgenticApiResult.Error(
                        AgenticApiErrorType.Parse,
                        "Authentication response was empty."
                    )
                if (body.access.isNullOrBlank() || body.refresh.isNullOrBlank()) {
                    return AgenticApiResult.Error(
                        AgenticApiErrorType.Parse,
                        "Authentication response did not contain valid session tokens. Please try again."
                    )
                }
                if (saveSession) {
                    if (!tokenStore.replace(captured, body.access, body.refresh, newSession = true)) {
                        return AgenticApiResult.Error(AgenticApiErrorType.AuthenticationRequired, "Your session changed. Please retry signing in.")
                    }
                }
                AgenticApiResult.Success(body)
            } else {
                AgenticApiResult.Error(response.errorType(), response.errorMessage())
            }
        } catch (error: CancellationException) {
            throw error
        } catch (_: SocketTimeoutException) {
            AgenticApiResult.Error(
                AgenticApiErrorType.Timeout,
                "The authentication request timed out. Check that Django is running and reachable from your phone."
            )
        } catch (_: javax.net.ssl.SSLException) {
            AgenticApiResult.Error(AgenticApiErrorType.Network,"The secure connection could not be verified. Check your device date and network, then retry.")
        } catch (_: ConnectException) {
            AgenticApiResult.Error(
                AgenticApiErrorType.Network,
                if(com.example.vedaahar.BuildConfig.DEBUG) "Cannot reach Django. For USB, reconnect the phone and restore ADB reverse on port 8000. For Wi-Fi, check the configured PC address and firewall."
                else "Cannot connect to the secure service. Check your connection and retry."
            )
        } catch (_: IOException) {
            AgenticApiResult.Error(
                AgenticApiErrorType.Network,
                "Network is unavailable or the backend cannot be reached."
            )
        } catch (_: JsonSyntaxException) {
            AgenticApiResult.Error(
                AgenticApiErrorType.Parse,
                "Authentication response could not be read."
            )
        } catch (_: RuntimeException) {
            AgenticApiResult.Error(
                AgenticApiErrorType.Unknown,
                "Authentication failed. Please try again."
            )
        }
    }

    private fun <T> Response<T>.errorType(): AgenticApiErrorType {
        return when (code()) {
            400 -> AgenticApiErrorType.BadRequest
            401 -> AgenticApiErrorType.AuthenticationExpired
            403 -> AgenticApiErrorType.AuthorizationDenied
            in 500..599 -> AgenticApiErrorType.BackendFailure
            else -> AgenticApiErrorType.Unknown
        }
    }

    private fun <T> Response<T>.errorMessage(): String {
        if(code()==429) return "Too many requests. Wait ${headers()["Retry-After"]?.toIntOrNull()?.coerceIn(1,86400) ?: 60} seconds before retrying."
        if (code() in setOf(400, 401, 403)) {
            val validationMessage = runCatching {
                val json = JsonParser.parseString(errorBody()?.string().orEmpty()).asJsonObject
                listOf("detail", "non_field_errors", "identifier", "password").mapNotNull { field ->
                    val value = json.get(field) ?: return@mapNotNull null
                    val message = if (value.isJsonArray) {
                        value.asJsonArray.filter { it.isJsonPrimitive }.joinToString(" ") { it.asString }
                    } else if (value.isJsonPrimitive) value.asString else ""
                    if (message.isBlank()) null else when (field) {
                        "identifier" -> "Email: $message"
                        "password" -> "Password: $message"
                        else -> message
                    }
                }.joinToString(" ").take(400)
            }.getOrNull()
            if (!validationMessage.isNullOrBlank()) return validationMessage
        }
        return when (code()) {
            400 -> "The email or password is invalid, or the account already exists."
            401 -> "Incorrect email or password."
            403 -> "Authentication was rejected by the backend."
            in 500..599 -> "The authentication service returned HTTP ${code()}. Check Django and PostgreSQL."
            else -> "Authentication failed with HTTP ${code()}."
        }
    }
}
