package com.example.vedaahar.onboarding

data class OnboardingProgress(
    val consentCompleted: Boolean = false,
    val profileCompleted: Boolean = false,
    val doshaTestCompleted: Boolean = false,
    val patientFullName: String = ""
)

enum class OnboardingStep { Loading, Welcome, Consent, Profile, Home }

data class OnboardingState(
    val loading: Boolean = true,
    val isLoggedIn: Boolean = false,
    val owner: String? = null,
    val progress: OnboardingProgress = OnboardingProgress()
) {
    val consentCompleted get() = progress.consentCompleted
    val profileCompleted get() = progress.profileCompleted
    val doshaTestCompleted get() = progress.doshaTestCompleted
    val step: OnboardingStep get() = when {
        loading -> OnboardingStep.Loading
        !isLoggedIn || owner == null -> OnboardingStep.Welcome
        !consentCompleted -> OnboardingStep.Consent
        !profileCompleted -> OnboardingStep.Profile
        else -> OnboardingStep.Home
    }
}

interface OnboardingPersistence {
    fun read(owner: String): OnboardingProgress
    fun write(owner: String, progress: OnboardingProgress): Boolean
}

/** Authentication is verified by the existing AuthRepository, never by flags. */
class OnboardingController(private val persistence: OnboardingPersistence, private val currentOwner: () -> String?) {
    fun signedOut() = OnboardingState(loading = false)
    fun authenticated(): OnboardingState {
        val owner = currentOwner() ?: return signedOut()
        val saved = persistence.read(owner)
        return if (currentOwner() == owner) OnboardingState(false, true, owner, saved) else signedOut()
    }
    fun update(state: OnboardingState, progress: OnboardingProgress): OnboardingState {
        val owner = state.owner
        check(state.isLoggedIn && owner != null && currentOwner() == owner) { "Patient session changed." }
        check(persistence.write(owner, progress)) { "Onboarding could not be saved. Please retry." }
        return if (currentOwner() == owner) state.copy(progress = progress) else signedOut()
    }
}
