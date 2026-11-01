package com.example.vedaahar.profile

import com.example.vedaahar.network.dto.PatientProfileDto
import org.junit.Assert.*
import org.junit.Test

class PatientGenderTest {
    private fun stored(gender: String) = StoredPatientProfile(
        fullName = "Synthetic patient", age = "34", gender = gender, heightCm = "170", weightKg = "65")
    @Test fun maleVariantsHaveOneWireValueAndDisplayLabel() {
        listOf("Male", "male", "MALE", " mAlE ").forEach {
            assertEquals("male", normalizePatientGender(it))
            assertEquals("Male", displayPatientGender(it))
            assertEquals("male", stored(it).toDto().gender)
        }
    }
    @Test fun femaleVariantsHaveOneWireValueAndDisplayLabel() {
        listOf("Female", "female", "FEMALE", " FeMaLe ").forEach {
            assertEquals("female", normalizePatientGender(it))
            assertEquals("Female", displayPatientGender(it))
            assertEquals("female", stored(it).toDto().gender)
        }
    }
    @Test fun otherMustBeExplicit() {
        listOf("Other", "other", "OTHER").forEach { assertEquals("other", normalizePatientGender(it)) }
        assertEquals("", displayPatientGender(null))
        assertEquals("", normalizePatientGender(""))
    }
    @Test fun unknownValuesArePreservedWithoutInventingMeaning() {
        listOf("Unknown", "unknown", "Nonbinary", "Not provided", "   ").forEach {
            assertEquals(it, normalizePatientGender(it))
            assertEquals(it, displayPatientGender(it))
            assertEquals(it, stored(it).toDto().gender)
        }
    }
    @Test fun legacyDtoRoundTripPreservesServerOwnedVersion() {
        val version = "a".repeat(64)
        val stored = PatientProfileDto(gender = "FEMALE", profileVersion = version).toStoredProfile()
        assertEquals("Female", stored.gender)
        assertEquals(version, stored.profileVersion)
        assertEquals("female", stored.toDto().gender)
    }
}
