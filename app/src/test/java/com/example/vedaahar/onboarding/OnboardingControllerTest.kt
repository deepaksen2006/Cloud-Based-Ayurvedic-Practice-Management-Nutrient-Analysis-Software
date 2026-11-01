package com.example.vedaahar.onboarding

import org.junit.Assert.*
import org.junit.Test

class OnboardingControllerTest {
    private class Memory : OnboardingPersistence {
        val records = mutableMapOf<String, OnboardingProgress>()
        var writes = 0
        var fail = false
        var afterRead: () -> Unit = {}
        var afterWrite: () -> Unit = {}
        override fun read(owner: String): OnboardingProgress = (records[owner] ?: OnboardingProgress()).also { afterRead() }
        override fun write(owner: String, progress: OnboardingProgress): Boolean {
            writes++
            if (fail) return false
            records[owner] = progress
            afterWrite()
            return true
        }
    }
    @Test fun startupRemainsLoadingUntilAuthenticationFinishes() {
        assertEquals(OnboardingStep.Loading, OnboardingState().step)
        assertEquals(OnboardingStep.Welcome, OnboardingController(Memory()) { null }.authenticated().step)
    }
    @Test fun freshAuthenticatedPatientStartsAtConsent() {
        val db = Memory()
        val state = OnboardingController(db) { "A" }.authenticated()
        assertEquals(OnboardingStep.Consent, state.step)
        assertEquals(0, db.writes)
    }
    @Test fun completedProgressSurvivesNewControllerAndAuthentication() {
        val db = Memory(); val controller = OnboardingController(db) { "A" }
        val consent = controller.update(controller.authenticated(), OnboardingProgress(consentCompleted = true))
        assertEquals(OnboardingStep.Profile, consent.step)
        val done = controller.update(consent, consent.progress.copy(profileCompleted = true, patientFullName = "Test Patient"))
        assertEquals(OnboardingStep.Home, done.step)
        assertEquals(done, OnboardingController(db) { "A" }.authenticated())
    }
    @Test fun logoutDoesNotEraseCompletionAndReloginSkipsOnboarding() {
        val db = Memory(); db.records["A"] = OnboardingProgress(true, true)
        val controller = OnboardingController(db) { "A" }
        assertEquals(OnboardingStep.Welcome, controller.signedOut().step)
        assertEquals(0, db.writes)
        assertEquals(OnboardingStep.Home, controller.authenticated().step)
    }
    @Test fun changingPatientsDoesNotCopyNameConsentOrProfile() {
        val db = Memory(); var owner: String? = "A"
        db.records["A"] = OnboardingProgress(true, true, true, "First Patient")
        val controller = OnboardingController(db) { owner }
        val first = controller.authenticated()
        owner = "B"
        val second = controller.authenticated()
        assertEquals(OnboardingStep.Consent, second.step)
        assertEquals("", second.progress.patientFullName)
        owner = "A"
        assertEquals(first, controller.authenticated())
    }
    @Test fun staleCompletionCannotWriteForAnotherPatient() {
        val db = Memory(); var owner: String? = "A"
        val controller = OnboardingController(db) { owner }; val old = controller.authenticated()
        owner = "B"
        try { controller.update(old, OnboardingProgress(true, true)); fail() } catch (_: IllegalStateException) { }
        assertEquals(0, db.writes)
        assertNull(db.records["B"])
    }
    @Test fun ownerChangeDuringRestorationDiscardsPrivateState() {
        val db = Memory(); var owner: String? = "A"
        db.records["A"] = OnboardingProgress(true, true, patientFullName = "First Patient")
        db.afterRead = { owner = "B" }
        assertEquals(OnboardingStep.Welcome, OnboardingController(db) { owner }.authenticated().step)
    }
    @Test fun failedCommitNeverAdvancesOrChangesTheSavedRecord() {
        val db = Memory(); db.fail = true
        val controller = OnboardingController(db) { "A" }; val before = controller.authenticated()
        try { controller.update(before, OnboardingProgress(true, true)); fail() } catch (_: IllegalStateException) { }
        assertEquals(OnboardingStep.Consent, before.step)
        assertTrue(db.records.isEmpty())
    }
    @Test fun samePatientTokenRefreshAndPartialCompletionAreStable() {
        val db = Memory(); db.records["A"] = OnboardingProgress(consentCompleted = true)
        val controller = OnboardingController(db) { "A" }
        assertEquals(OnboardingStep.Profile, controller.authenticated().step)
        assertEquals(controller.authenticated(), controller.authenticated())
        assertEquals(0, db.writes)
    }
    @Test fun ownerChangeDuringCommitCannotPublishAnAuthenticatedOldState() {
        val db = Memory(); var owner: String? = "A"
        val controller = OnboardingController(db) { owner }; val before = controller.authenticated()
        db.afterWrite = { owner = "B" }
        assertEquals(OnboardingStep.Welcome, controller.update(before, OnboardingProgress(true, true)).step)
        assertNull(db.records["B"])
    }
}
