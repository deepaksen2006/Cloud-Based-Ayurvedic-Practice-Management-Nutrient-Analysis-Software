package com.example.vedaahar.agentic

import android.content.Context
import android.content.ContextWrapper
import android.content.SharedPreferences
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.network.AuthTokenStore
import com.example.vedaahar.profile.PatientProfileStore
import com.example.vedaahar.profile.StoredPatientProfile
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import java.util.UUID

@RunWith(AndroidJUnit4::class)
class PatientDietIsolationTest {
    private val real = InstrumentationRegistry.getInstrumentation().targetContext
    private val namespace = "diet_isolation_${UUID.randomUUID()}_"
    private val files = mutableSetOf<String>()
    private val context = object : ContextWrapper(real) {
        override fun getApplicationContext(): Context = this
        override fun getSharedPreferences(name: String, mode: Int): SharedPreferences {
            val path = namespace + name; files += path
            return real.getSharedPreferences(path, mode)
        }
    }
    private fun jwt(id: Int, marker: String) = "header." + android.util.Base64.encodeToString(
        "{\"user_id\":$id,\"fixture\":\"$marker\"}".toByteArray(), android.util.Base64.URL_SAFE or android.util.Base64.NO_WRAP or android.util.Base64.NO_PADDING) + ".synthetic"
    @After fun clearSyntheticFilesOnly() {
        files.forEach { real.getSharedPreferences(it, Context.MODE_PRIVATE).edit().clear().commit(); real.deleteSharedPreferences(it) }
    }
    @Test fun twoPatientProfilesAndPlanPointersSurviveRefreshLogoutAndAccountSwitch() {
        check(real.packageName == "com.vedamrit.stabilizationtest")
        val tokens = AuthTokenStore(context)
        val a = StoredPatientProfile("Synthetic Patient A", "34", "Female", "164", "58", dietaryPreference = "vegetarian", allergies = listOf("Peanuts"))
        val b = a.copy(fullName = "Synthetic Patient B", dietaryPreference = "non-vegetarian", allergies = listOf("Milk"))
        tokens.saveTokens(jwt(101, "login"), "synthetic-refresh-A")
        PatientProfileStore.save(context, a); AgenticPlanStore.saveLatestPlanId(context, 11)
        tokens.saveTokens(jwt(101, "refresh"), "synthetic-refresh-A")
        assertEquals(listOf("Peanuts"), PatientProfileStore.current(context).allergies)
        assertEquals(11L, AgenticPlanStore.latestPlanId(context))
        tokens.clear()
        assertNull(PatientProfileStore.current(context).allergies); assertNull(AgenticPlanStore.latestPlanId(context))
        tokens.saveTokens(jwt(202, "login"), "synthetic-refresh-B")
        assertNull(PatientProfileStore.current(context).allergies); assertNull(AgenticPlanStore.latestPlanId(context))
        PatientProfileStore.save(context, b); AgenticPlanStore.saveLatestPlanId(context, 22)
        tokens.clear(); tokens.saveTokens(jwt(101, "new-login"), "synthetic-refresh-A2")
        assertEquals("Synthetic Patient A", PatientProfileStore.current(context).fullName)
        assertEquals(listOf("Peanuts"), PatientProfileStore.current(context).allergies)
        assertEquals(11L, AgenticPlanStore.latestPlanId(context))
        tokens.clear(); tokens.saveTokens(jwt(202, "new-login"), "synthetic-refresh-B2")
        assertEquals(listOf("Milk"), PatientProfileStore.current(context).allergies)
        assertEquals(22L, AgenticPlanStore.latestPlanId(context))
    }
}
