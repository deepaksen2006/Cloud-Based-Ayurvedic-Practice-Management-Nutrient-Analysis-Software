package com.example.vedaahar.booking

import android.graphics.Bitmap
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.CommunityCareScreen
import com.example.vedaahar.care.*
import com.example.vedaahar.network.*
import com.example.vedaahar.network.dto.*
import com.example.vedaahar.ui.theme.VedAaharTheme
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.Rule
import org.junit.runner.RunWith
import java.io.File
import java.util.UUID

/** Real HTTP + PostgreSQL, exclusively in com.vedamrit.bookingtest's separate UID.
 * No MockWebServer, hardcoded doctors, credentials, private account or DB imports.
 */
@RunWith(AndroidJUnit4::class)
class RealBookingIntegrationTest {
    @get:Rule val rule = createAndroidComposeRule<ComponentActivity>()
    private val context get() = InstrumentationRegistry.getInstrumentation().targetContext
    private fun scroll(text: String) = rule.onNodeWithTag("appointments-screen").performScrollToNode(hasText(text))
    private fun screenshot(name: String) {
        val folder = File(context.cacheDir, "booking-real-evidence").apply { mkdirs() }
        File(folder, name).outputStream().use {
            rule.onRoot().captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG, 100, it)
        }
    }

    @Test fun realPostgresBookingConflictRefreshCancellationIsolationAndOffline() {
        assumeTrue(BuildConfig.DEBUG && BuildConfig.BOOKING_ISOLATION_MARKER.isNotEmpty())
        assertEquals("com.vedamrit.bookingtest", context.packageName)
        val bootstrap = File(context.filesDir, "booking-bootstrap.json")
        val config = JSONObject(bootstrap.readText()); assertTrue(bootstrap.delete())
        val base = config.getString("base")
        assertEquals(BuildConfig.AGENTIC_API_BASE_URL, base)
        assertEquals(BuildConfig.BOOKING_ISOLATION_MARKER, config.getString("marker"))
        val auth = ApiClient.createAuthApi(base)
        fun login(name: String): AuthResponse = runBlocking {
            val response = auth.login(AuthRequest(name, config.getString("password")))
            assertEquals(200, response.code()); requireNotNull(response.body())
        }
        val first = login(config.getString("username"))
        val second = login(config.getString("other_username"))
        val tokens = AuthTokenStore(context)
        // A genuine signed expired access token + valid refresh exercises real 401 recovery.
        tokens.saveTokens(config.getString("expired_access"), first.refresh)
        val owner = PatientSession.keyFor(tokens.getAccessToken(), base)
        val patient = ApiClient.createAuthenticatedApi(base, tokens, BookingPatientApi::class.java, owner)
        assertEquals(200, runBlocking { patient.appointments() }.code())
        val previousIds = runBlocking { patient.appointments() }.body()!!.results.map { it.id }.toSet()
        assertFalse(tokens.getAccessToken() == config.getString("expired_access"))
        val repository = BookingRepository(ApiClient.createAuthApiService(base, BookingAvailabilityApi::class.java),
            patient, owner, { PatientSession.keyFor(tokens.getAccessToken(), base) })
        val model = BookingViewModel(repository, PatientBookingPendingStore(context, owner))
        model.observeSession(tokens.observeChanges(model::sessionChanged))
        val care = CareDirectoryClient.create(base)
        val hospitals = CareDirectoryViewModel(CareDirectoryRepository(care))
        val doctors = DoctorDirectoryViewModel(DoctorDirectoryRepository(care))
        rule.runOnUiThread { rule.activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
        rule.setContent { VedAaharTheme { CommunityCareScreen(doctorModel = doctors, bookingModel = model) } }
        rule.onNodeWithTag("community-care-landing").performScrollToNode(hasText("Browse Doctors"))
        rule.onNodeWithText("Browse Doctors").performClick()
        rule.waitUntil(20_000) { !doctors.state.value.loading }
        rule.onNodeWithTag("doctor-card-${config.getLong("doctor_id")}").performScrollTo().performClick()
        rule.waitUntil(20_000) { doctors.state.value.profile != null && model.state.value.doctor != null && !model.state.value.slotsLoading }
        rule.onNodeWithTag("doctor-directory").performScrollToNode(hasText("Book Appointment"))
        rule.onNodeWithText("Book Appointment").performClick()
        rule.waitUntil(20_000) { model.state.value.page == BookingPage.SLOTS && !model.state.value.slotsLoading }
        rule.onNodeWithTag("booking-hospital-${config.getLong("hospital_id")}").performClick()
        rule.waitUntil(20_000) { !model.state.value.slotsLoading }
        val selected = model.state.value.slots.first()
        val date = BookingTime.dateKey(selected.startsAt, selected.timeZone)
        rule.onNodeWithTag("booking-date-$date").performClick()
        rule.onNodeWithTag("booking-slot-${selected.id}").performScrollTo().performClick()
        scroll("Review appointment"); rule.onNodeWithText("Review appointment").performClick()
        // A second real account wins the selected slot while the first is reviewing.
        val otherTokens = object : TokenStorage {
            override fun getAccessToken() = second.access
            override fun getRefreshToken() = second.refresh
            override fun hasTokens() = true
            override fun saveTokens(accessToken: String, refreshToken: String?) = Unit
            override fun clear() = Unit
        }
        val other = ApiClient.createAuthenticatedApi(base, otherTokens, BookingPatientApi::class.java,
            PatientSession.keyFor(second.access, base))
        val competing = runBlocking { other.request(AppointmentRequestDto(selected.id, UUID.randomUUID().toString())) }
        assertEquals(201, competing.code())
        scroll("Confirm appointment request"); rule.onNodeWithText("Confirm appointment request").performClick()
        rule.waitUntil(20_000) { model.state.value.page == BookingPage.SLOTS && !model.state.value.slotsLoading &&
            model.state.value.slots.none { it.id == selected.id } }
        assertFalse(model.state.value.slots.any { it.id == selected.id })
        assertFalse(model.state.value.pending)
        screenshot("real-postgres-conflict.png")
        val next = model.state.value.slots.first()
        rule.onNodeWithTag("booking-slot-${next.id}").performScrollTo().performClick()
        scroll("Review appointment"); rule.onNodeWithText("Review appointment").performClick()
        scroll("Confirm appointment request"); rule.onNodeWithText("Confirm appointment request").performClick()
        rule.runOnUiThread { model.confirm(); model.confirm() }
        rule.waitUntil(20_000) { model.state.value.page == BookingPage.RESULT }
        rule.onNodeWithText("Appointment requested").assertIsDisplayed()
        val appointment = requireNotNull(model.state.value.detail)
        screenshot("real-postgres-requested.png")
        scroll("View My Appointments"); rule.onNodeWithText("View My Appointments").performClick()
        rule.waitUntil(20_000) { !model.state.value.privateLoading }
        assertEquals(listOf(appointment.id), model.state.value.appointments.map { it.id }.filterNot { it in previousIds })
        rule.onNodeWithTag("appointment-${appointment.id}").performScrollTo().performClick()
        rule.waitUntil(20_000) { model.state.value.page == BookingPage.DETAIL && !model.state.value.privateLoading }
        scroll("Cancel appointment"); rule.onNodeWithText("Cancel appointment").performClick()
        rule.onNodeWithText("Keep appointment").performClick()
        rule.onNodeWithText("Cancel appointment").performClick()
        rule.onNodeWithText("Yes, cancel appointment").performClick()
        rule.waitUntil(20_000) { model.state.value.detail?.status == "CANCELLED" }
        rule.onNodeWithText("Appointment cancelled.").assertIsDisplayed()
        screenshot("real-postgres-cancelled.png")
        // PostgreSQL API denies the cancelled appointment to the other real account.
        assertEquals(404, runBlocking { other.appointment(appointment.id) }.code())
        tokens.saveTokens(second.access, second.refresh)
        rule.waitUntil(10_000) { model.state.value.detail == null && model.state.value.appointments.isEmpty() }
        assertFalse(model.state.value.sessionReady)
        // Invalid refresh clears this isolated app's session; no owner's tokens are accessible.
        tokens.saveTokens(config.getString("expired_access"), config.getString("expired_refresh"))
        assertEquals(401, runBlocking { patient.appointments() }.code())
        assertFalse(tokens.hasTokens())
        // Driver removes ONLY this APK's USB forwarding, then restores it after OFFLINE.
        File(context.filesDir, "offline-ready").writeText("ready")
        rule.waitUntil(30_000) { File(context.filesDir, "offline-active").exists() }
        rule.runOnUiThread { model.openHome() }
        rule.waitUntil(20_000) { !model.state.value.slotsLoading && model.state.value.slotsError == BookingError.OFFLINE }
        screenshot("real-usb-offline.png")
        File(context.filesDir, "offline-observed").writeText("observed")
        rule.waitUntil(30_000) { File(context.filesDir, "online-again").exists() }
        rule.runOnUiThread { model.loadSlots() }
        rule.waitUntil(20_000) { !model.state.value.slotsLoading && model.state.value.slots.isNotEmpty() }
        assertNull(model.state.value.slotsError)
        tokens.clear()
        File(context.filesDir, "real-booking-passed").writeText("passed")
    }
}
