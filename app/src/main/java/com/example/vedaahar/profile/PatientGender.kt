package com.example.vedaahar.profile

import java.util.Locale

/** Only supported values are canonicalized. Unknown values are never "Other". */
fun normalizePatientGender(value: String): String = when (val key = value.trim().lowercase(Locale.ROOT)) {
    "male", "female", "other" -> key
    else -> value
}

fun displayPatientGender(value: String?): String = when (normalizePatientGender(value.orEmpty())) {
    "male" -> "Male"
    "female" -> "Female"
    "other" -> "Other"
    else -> value.orEmpty()
}
