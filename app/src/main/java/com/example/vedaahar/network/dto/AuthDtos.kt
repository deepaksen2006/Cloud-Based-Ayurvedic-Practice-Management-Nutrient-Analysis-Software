package com.example.vedaahar.network.dto

data class AuthRequest(
    val identifier: String,
    val password: String
) { override fun toString() = "AuthRequest(redacted)" }

data class TokenRefreshRequest(
    val refresh: String
) { override fun toString() = "TokenRefreshRequest(redacted)" }

data class TokenRefreshResponse(
    val access: String
) { override fun toString() = "TokenRefreshResponse(redacted)" }

data class AuthUserDto(
    val id: Long,
    val username: String?,
    val email: String?
)

data class AuthResponse(
    val access: String,
    val refresh: String,
    val user: AuthUserDto?
) { override fun toString() = "AuthResponse(redacted)" }
