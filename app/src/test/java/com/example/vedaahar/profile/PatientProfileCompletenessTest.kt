package com.example.vedaahar.profile

import com.example.vedaahar.PatientProfileField
import com.example.vedaahar.PatientProfileUiState
import com.example.vedaahar.PatientProfileViewModel
import com.example.vedaahar.agentic.AgenticApiResult
import com.example.vedaahar.agentic.AgenticApiErrorType
import com.example.vedaahar.network.ProfileApi
import com.example.vedaahar.network.dto.PatientProfileDto
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.*
import org.junit.*
import org.junit.Assert.*
import retrofit2.Response

@OptIn(ExperimentalCoroutinesApi::class)
class PatientProfileCompletenessTest {
    @Before fun mainDispatcher() { Dispatchers.setMain(UnconfinedTestDispatcher()) }
    @After fun resetDispatcher() { Dispatchers.resetMain() }
    private val empty = StoredPatientProfile("", "", "", "", "")
    private val gateway = object : PatientProfileGateway {
        override suspend fun loadProfile() = PatientProfileLoadResult.Remote(empty)
        override suspend fun saveProfile(profile: StoredPatientProfile) = AgenticApiResult.Success(profile)
    }

    @Test fun unansweredSafetyListsRemainUnknownUntilExplicitlyConfirmed() {
        val viewModel = PatientProfileViewModel(gateway)
        assertNull(viewModel.uiState.value.toStoredProfile().allergies)
        viewModel.confirmNoneRecorded(PatientProfileField.Allergies)
        assertEquals(emptyList<String>(), viewModel.uiState.value.toStoredProfile().allergies)
        assertNull(viewModel.uiState.value.toStoredProfile().healthConditions)
        viewModel.addListValue(PatientProfileField.Allergies, "Peanuts")
        assertEquals(listOf("Peanuts"), viewModel.uiState.value.toStoredProfile().allergies)
        viewModel.removeListValue(PatientProfileField.Allergies, "Peanuts")
        assertEquals(emptyList<String>(), viewModel.uiState.value.toStoredProfile().allergies)
    }

    @Test fun loadingUnknownDoesNotTurnItIntoConfirmedNone() = runTest {
        val viewModel = PatientProfileViewModel(gateway)
        viewModel.loadProfile()
        assertNull(viewModel.uiState.value.toStoredProfile().allergies)
        assertFalse(PatientProfileField.Allergies in viewModel.uiState.value.knownListFields)
    }

    @Test fun savingIncludesTypedAllergyWithoutRequiringTheAddButton() = runTest {
        val viewModel = PatientProfileViewModel(gateway)
        mapOf(PatientProfileField.FullName to "Synthetic Patient", PatientProfileField.Age to "34",
            PatientProfileField.Gender to "Female", PatientProfileField.Height to "164", PatientProfileField.Weight to "58",
            PatientProfileField.DietaryPreference to "vegetarian", PatientProfileField.Goal to "general wellness",
            PatientProfileField.ActivityLevel to "moderate", PatientProfileField.PregnancyInformation to "not_pregnant")
            .forEach { (field, value) -> viewModel.updateField(field, value) }
        viewModel.updatePendingListValue(PatientProfileField.Allergies, "Peanuts")
        viewModel.confirmNoneRecorded(PatientProfileField.Allergies)
        assertFalse(PatientProfileField.Allergies in viewModel.uiState.value.knownListFields)
        var completed = false
        viewModel.saveProfile { completed = true }
        assertTrue(completed)
        assertEquals(listOf("Peanuts"), viewModel.uiState.value.toStoredProfile().allergies)
        assertTrue(viewModel.uiState.value.pendingListValues.isEmpty())
    }

    @Test fun accountSwitchDuringHttpNeverPublishesOrCachesPreviousPatient() = runTest {
        var current = "A"
        var saved = false
        val cache = object : PatientProfileCache {
            override fun current() = empty
            override fun save(profile: StoredPatientProfile) { saved = true }
        }
        val api = object : ProfileApi {
            override suspend fun profile(): Response<PatientProfileDto> {
                current = "B"
                return Response.success(PatientProfileDto(name = "Patient A", allergies = listOf("Peanuts")))
            }
            override suspend fun putProfile(profile: PatientProfileDto) = profile()
            override suspend fun patchProfile(profile: PatientProfileDto) = profile()
        }
        val repository = PatientProfileRepository(api, { "token" }, cache, { current == "A" })
        assertTrue(repository.loadProfile() is PatientProfileLoadResult.Error)
        assertFalse(saved)
        current = "A"
        assertTrue(repository.saveProfile(empty) is AgenticApiResult.Error)
        assertFalse(saved)
    }
}
