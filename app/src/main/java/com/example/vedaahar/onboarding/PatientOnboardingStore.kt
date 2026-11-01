package com.example.vedaahar.onboarding

import android.content.Context
import com.example.vedaahar.network.PatientSession

/** Completion/name only. Never writes JWTs, clinical answers, results or outbox. */
class PatientOnboardingStore(context: Context, private val currentOwner: () -> String? = { PatientSession.currentKey(context) }) : OnboardingPersistence {
    private val application = context.applicationContext
    private val legacy = application.getSharedPreferences("vedaahaar_onboarding", Context.MODE_PRIVATE)
    private val migration = application.getSharedPreferences("vedaahar_onboarding_upgrade_v1", Context.MODE_PRIVATE)

    init {
        // Capture the selected account BEFORE login/refresh can switch patients.
        // Unowned legacy flags are never offered to a later/new login.
        synchronized(MigrationLock) {
            if (!migration.getBoolean("captured", false)) {
                val selected = currentOwner().takeIf { legacy.getBoolean("is_logged_in", false) }
                check(migration.edit().putBoolean("captured", true).putString("owner", selected).commit())
            }
        }
    }

    override fun read(owner: String): OnboardingProgress {
        check(currentOwner() == owner) { "Patient session changed." }
        val prefs = requireNotNull(PatientSession.preferences(application, Name, owner))
        if (!prefs.getBoolean("initialized", false) && migration.getString("owner", null) == owner) {
            // Copy once, only after the caller's successful JWT authentication.
            check(write(owner, OnboardingProgress(legacy.getBoolean(Consent, false), legacy.getBoolean(Profile, false),
                legacy.getBoolean(Dosha, false), legacy.getString(FullName, "").orEmpty())))
        }
        return OnboardingProgress(prefs.getBoolean(Consent, false), prefs.getBoolean(Profile, false),
            prefs.getBoolean(Dosha, false), prefs.getString(FullName, "").orEmpty())
    }

    override fun write(owner: String, progress: OnboardingProgress): Boolean {
        if (currentOwner() != owner) return false
        return PatientSession.preferences(application, Name, owner)!!.edit()
            .putBoolean("initialized", true).putBoolean(Consent, progress.consentCompleted)
            .putBoolean(Profile, progress.profileCompleted).putBoolean(Dosha, progress.doshaTestCompleted)
            .putString(FullName, progress.patientFullName).commit()
    }

    companion object {
        private val MigrationLock = Any()
        private const val Name = "vedaahar_onboarding_completion"
        private const val Consent = "consent_completed"
        private const val Profile = "profile_completed"
        private const val Dosha = "dosha_test_completed"
        private const val FullName = "patient_full_name"
    }
}
