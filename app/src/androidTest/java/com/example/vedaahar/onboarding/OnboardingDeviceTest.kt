package com.example.vedaahar.onboarding

import android.content.Context
import android.content.ContextWrapper
import android.view.WindowManager
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.example.vedaahar.MainActivity
import com.example.vedaahar.network.PatientSession
import org.junit.Assert.*
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import java.util.UUID

@RunWith(AndroidJUnit4::class)
class OnboardingDeviceTest {
    @get:Rule val rule = createAndroidComposeRule<MainActivity>()
    @Before fun isolatedPackageOnly() {
        check(rule.activity.packageName == "com.vedamrit.stabilizationtest")
        rule.runOnUiThread { rule.activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
    }
    private inner class Fixture : AutoCloseable {
        val prefix = "phase7_onboarding_${UUID.randomUUID()}_"
        val created = mutableSetOf<String>()
        var owner: String? = "synthetic-backend|101"
        val context = object : ContextWrapper(rule.activity.applicationContext) {
            override fun getApplicationContext(): Context = this
            override fun getSharedPreferences(name: String, mode: Int): android.content.SharedPreferences {
                val isolated = prefix + name; created.add(isolated)
                return baseContext.getSharedPreferences(isolated, mode)
            }
        }
        val legacy get() = context.getSharedPreferences("vedaahaar_onboarding", Context.MODE_PRIVATE)
        fun store() = PatientOnboardingStore(context) { owner }
        override fun close() {
            for (name in created) {
                check(name.startsWith(prefix))
                rule.activity.getSharedPreferences(name, Context.MODE_PRIVATE).edit().clear().commit()
            }
        }
    }
    @Test fun completionCommitsAndRestoresFromRealPreferences() {
        Fixture().use { f ->
            val controller = OnboardingController(f.store()) { f.owner }
            val first = controller.authenticated()
            assertEquals(OnboardingStep.Consent, first.step)
            val consent = controller.update(first, OnboardingProgress(consentCompleted = true))
            assertEquals(OnboardingStep.Profile, consent.step)
            val complete = controller.update(consent, consent.progress.copy(profileCompleted = true, patientFullName = "Synthetic Patient"))
            assertEquals(OnboardingStep.Home, complete.step)
            assertEquals(complete, OnboardingController(f.store()) { f.owner }.authenticated())
        }
    }
    @Test fun upgradeCopiesLegacyOnlyToTheSelectedAccountOnce() {
        Fixture().use { f ->
            f.legacy.edit().putBoolean("is_logged_in", true).putBoolean("consent_completed", true)
                .putBoolean("profile_completed", true).putString("patient_full_name", "Selected Test Patient").commit()
            val before = f.legacy.all.toMap()
            val store = f.store()
            val selected = store.read(f.owner!!)
            assertTrue(selected.consentCompleted && selected.profileCompleted)
            f.owner = "synthetic-backend|202"
            assertEquals(OnboardingProgress(), store.read(f.owner!!))
            assertTrue(store.write(f.owner!!, OnboardingProgress(consentCompleted = true)))
            f.owner = "synthetic-backend|101"
            assertEquals(selected, f.store().read(f.owner!!))
            assertEquals(before, f.legacy.all)
        }
    }
    @Test fun unownedLegacyCannotBeInheritedByALaterLogin() {
        Fixture().use { f ->
            f.legacy.edit().putBoolean("is_logged_in", true).putBoolean("consent_completed", true)
                .putBoolean("profile_completed", true).putString("patient_full_name", "Unowned Test Name").commit()
            f.owner = null
            f.store()
            f.owner = "synthetic-backend|101"
            assertEquals(OnboardingProgress(), f.store().read(f.owner!!))
        }
    }
    @Test fun logoutAndAccountSwitchPreserveEachCompletionAndAssessmentPartition() {
        Fixture().use { f ->
            val store = f.store(); val controller = OnboardingController(store) { f.owner }
            val first = controller.update(controller.authenticated(), OnboardingProgress(true, true, patientFullName = "First Test Patient"))
            val draft = PatientSession.preferences(f.context, "vedaahar_assessment_drafts", f.owner)!!
            draft.edit().putString("prakriti", "{\"1\":\"B\"}").commit()
            assertEquals(OnboardingStep.Welcome, controller.signedOut().step)
            f.owner = "synthetic-backend|202"
            assertEquals(OnboardingStep.Consent, controller.authenticated().step)
            assertNull(PatientSession.preferences(f.context, "vedaahar_assessment_drafts", f.owner)!!.getString("prakriti", null))
            f.owner = "synthetic-backend|101"
            assertEquals(first, controller.authenticated())
            assertEquals("{\"1\":\"B\"}", draft.getString("prakriti", null))
        }
    }
    @Test fun freshInstalledMainActivityUsesWelcomeBeforeAndAfterRecreation() {
        rule.waitForIdle()
        rule.onNodeWithText("Join as a Patient").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("Complete Your Patient Profile").assertDoesNotExist()
        rule.activityRule.scenario.recreate()
        rule.waitForIdle()
        rule.onNodeWithText("Join as a Patient").performScrollTo().assertIsDisplayed()
        rule.onNodeWithText("Complete Your Patient Profile").assertDoesNotExist()
    }
}
