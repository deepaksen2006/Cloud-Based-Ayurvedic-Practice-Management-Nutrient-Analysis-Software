package com.example.vedaahar.booking

import android.content.Context
import android.graphics.Bitmap
import android.util.Base64
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.espresso.Espresso
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.CommunityCareScreen
import com.example.vedaahar.care.*
import com.example.vedaahar.network.*
import com.example.vedaahar.ui.theme.VedAaharTheme
import okhttp3.mockwebserver.*
import org.json.JSONObject
import org.junit.*
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.runner.RunWith
import java.io.File
import java.text.SimpleDateFormat
import java.util.*
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

/** Synthetic HTTP fixtures only. No live POSTs, auth-store changes or DB fixtures. */
@RunWith(AndroidJUnit4::class)
class AppointmentScreenTest {
    @get:Rule val rule=createAndroidComposeRule<ComponentActivity>()
    private val server=MockWebServer()
    private val tokens=FixtureTokens()
    private lateinit var model:BookingViewModel
    private lateinit var base:String
    private val posts=AtomicInteger()
    private val cancels=AtomicInteger()
    private val keys=Collections.synchronizedList(mutableListOf<String>())
    @Volatile private var available=true
    @Volatile private var created=false
    @Volatile private var status="REQUESTED"
    @Volatile private var revision=1
    @Volatile private var bookingCode=201
    @Volatile private var listCode=200
    @Volatile private var availabilityCode=200
    @Volatile private var cancelConflict=false
    @Volatile private var delayBooking=false
    private var serverStopped=false
    private val start=System.currentTimeMillis()+2*86400000L
    private fun iso(time:Long)=SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ssXXX",Locale.US).apply{timeZone=TimeZone.getTimeZone("UTC")}.format(Date(time))
    private fun json(body:String,code:Int=200)=MockResponse().setResponseCode(code).setHeader("Content-Type","application/json").setBody(body)
    private fun page(rows:String="")="""{"count":${if(rows.isBlank())0 else 1},"next":null,"previous":null,"results":[$rows]}"""
    private val doctor get()="""{"id":41,"full_name":"Isolated booking doctor","qualifications":["Fixture qualification"],
        "specialization":"Fixture specialty","registration_number":"FIXTURE-41","registration_council":"Fixture council",
        "experience_years":2,"bio":"Synthetic UI fixture only.","verification_status":"VERIFIED","updated_at":"2026-10-28T00:00:00Z",
        "credentials_reviewed_at":"2026-10-28T00:00:00Z","affiliations":[
        {"id":1,"hospital_id":51,"hospital_name":"Isolated booking hospital","city":"Fixture city","consultation_mode":"IN_PERSON","fees":"0","verification_status":"VERIFIED"},
        {"id":2,"hospital_id":52,"hospital_name":"Second isolated hospital","city":"Fixture city","consultation_mode":"IN_PERSON","fees":"0","verification_status":"VERIFIED"}]}"""
    private fun slot(id:Long=7,hospital:Long=51)="""{"id":$id,"doctor_id":41,"doctor_name":"Isolated booking doctor",
        "hospital_id":$hospital,"hospital_name":"${if(hospital==51L)"Isolated booking hospital" else "Second isolated hospital"}",
        "starts_at":"${iso(start)}","ends_at":"${iso(start+1800000)}","time_zone":"Asia/Kolkata","capacity":1}"""
    private fun appointment(id:Long=101,past:Boolean=false):String {
        val begins=if(past)start-5*86400000L else start
        return """{"id":$id,"slot_id":7,"doctor_id":41,"doctor_name":"${if(past)"Past fixture doctor" else "Isolated booking doctor"}",
            "hospital_id":51,"hospital_name":"Isolated booking hospital","starts_at":"${iso(begins)}","ends_at":"${iso(begins+1800000)}",
            "time_zone":"Asia/Kolkata","status":"${if(past)"COMPLETED" else status}","revision":$revision,"created_at":null,"updated_at":null}"""
    }

    @Before fun setup() {
        server.start();base=server.url("/").toString();tokens.saveTokens(jwt(701),"isolated-refresh")
        model=createModel(tokens)
        server.dispatcher=object:Dispatcher(){override fun dispatch(request:RecordedRequest):MockResponse {
            val path=request.requestUrl!!.encodedPath
            return when {
                path=="/api/auth/token/refresh/" -> json("{}",401)
                path=="/api/care/doctors/" -> json(page(doctor))
                path=="/api/care/doctors/41/" -> json(doctor)
                path=="/api/care/hospitals/" -> json(page())
                path=="/api/booking/availability/" -> {
                    val hospital=request.requestUrl!!.queryParameter("hospital_id")
                    json(if(!available)page() else if(hospital=="52")page(slot(8,52)) else page(slot()),availabilityCode)
                }
                path=="/api/booking/appointments/" && request.method=="POST" -> {
                    posts.incrementAndGet()
                    val body=JSONObject(request.body.readUtf8());keys+=body.getString("idempotency_key")
                    if(bookingCode==409){available=false;json("""{"detail":"PRIVATE_DATABASE_DIAGNOSTIC"}""",409)}
                    else {
                        created=true
                        val result=json(appointment(),bookingCode)
                        if(delayBooking)result.setBodyDelay(2,TimeUnit.SECONDS) else result
                    }
                }
                path=="/api/booking/appointments/" -> json(if(created)page(appointment()+","+appointment(102,true)) else page(),listCode)
                path=="/api/booking/appointments/101/" -> json(appointment())
                path=="/api/booking/appointments/101/cancel/" -> {
                    cancels.incrementAndGet()
                    if(cancelConflict){status="CONFIRMED";revision=2;json("{}",409)}
                    else {status="CANCELLED";revision++;json(appointment())}
                }
                else -> json("{}",404)
            }
        }}
        rule.runOnUiThread {rule.activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)}
    }
    @After fun teardown(){if(!serverStopped)server.shutdown()}
    private fun createModel(storage:TokenStorage,pending:BookingPendingStore=MemoryBookingPendingStore()):BookingViewModel {
        val owner=PatientSession.keyFor(storage.getAccessToken(),base)
        return BookingViewModel(BookingRepository(ApiClient.createAuthApiService(base,BookingAvailabilityApi::class.java),
            ApiClient.createAuthenticatedApi(base,storage,BookingPatientApi::class.java,owner),owner,
            {PatientSession.keyFor(storage.getAccessToken(),base)}),pending)
    }
    private fun display() {rule.setContent{VedAaharTheme{AppointmentScreen(model,onSignIn={},onBrowseDoctors={model.back()})}}}
    private fun scroll(text:String){rule.onNodeWithTag("appointments-screen").performScrollToNode(hasText(text))}
    private fun waitSlots(){rule.waitUntil(10_000){!model.state.value.slotsLoading}}
    private fun prepareReview(){
        model.prepareDoctor(com.google.gson.Gson().fromJson(doctor,com.example.vedaahar.network.dto.CareDoctorDto::class.java))
        rule.waitUntil(10_000){!model.state.value.slotsLoading}
        model.openSlots();waitSlots();model.selectSlot(7);model.review()
    }
    private fun screenshot(name:String){
        rule.waitForIdle()
        val folder=File(InstrumentationRegistry.getInstrumentation().targetContext.cacheDir,"android-booking-verification").apply{mkdirs()}
        File(folder,name).outputStream().use{rule.onRoot().captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG,100,it)}
    }

    @Test fun profileEntryHospitalDateSlotReviewAndDuplicateTapFlow(){
        val care=CareDirectoryClient.create(base)
        val hospitals=CareDirectoryViewModel(CareDirectoryRepository(care))
        val doctors=DoctorDirectoryViewModel(DoctorDirectoryRepository(care))
        rule.setContent{VedAaharTheme{CommunityCareScreen(doctorModel=doctors,bookingModel=model)}}
        rule.onNodeWithTag("community-care-landing").performScrollToNode(hasText("Browse Doctors"))
        rule.onNodeWithText("Browse Doctors").performClick()
        rule.waitUntil(10_000){!doctors.state.value.loading}
        rule.onNodeWithTag("doctor-card-41").performScrollTo().performClick()
        rule.waitUntil(10_000){doctors.state.value.profile!=null&&!model.state.value.slotsLoading&&model.state.value.doctor!=null}
        rule.onNodeWithTag("doctor-directory").performScrollToNode(hasText("Book Appointment"))
        rule.onNodeWithText("Book Appointment").performClick();waitSlots()
        rule.waitUntil(10_000){model.state.value.page==BookingPage.SLOTS}
        scroll("Hospital")
        rule.onNodeWithTag("booking-hospitals").performScrollToNode(hasTestTag("booking-hospital-52"))
        rule.onNodeWithTag("booking-hospital-52").performClick();waitSlots()
        val date=BookingTime.dateKey(iso(start),"Asia/Kolkata")
        rule.onNodeWithTag("booking-date-$date").performClick()
        rule.onNodeWithTag("booking-slot-8").performScrollTo().performClick()
        scroll("Review appointment");rule.onNodeWithText("Review appointment").performClick()
        rule.onNodeWithText("Second isolated hospital").assertExists()
        // This selection/confirmation fixture returns the selected slot/hospital.
        server.dispatcher=object:Dispatcher(){override fun dispatch(request:RecordedRequest):MockResponse {
            posts.incrementAndGet()
            val body=JSONObject(request.body.readUtf8());keys+=body.getString("idempotency_key")
            return json(appointment().replace("\"slot_id\":7","\"slot_id\":8").replace("\"hospital_id\":51","\"hospital_id\":52")
                .replace("Isolated booking hospital","Second isolated hospital"),201).setBodyDelay(2,TimeUnit.SECONDS)
        }}
        scroll("Confirm appointment request");rule.onNodeWithText("Confirm appointment request").performClick()
        rule.onNodeWithText("Confirm appointment request").assertIsNotEnabled();model.confirm()
        rule.waitUntil(10_000){model.state.value.page==BookingPage.RESULT}
        rule.onNodeWithText("Appointment requested").assertIsDisplayed()
        assertEquals(1,posts.get());assertEquals("REQUESTED",model.state.value.detail!!.status)
        screenshot("synthetic-booking-requested.png")
    }

    @Test fun uncertainSubmissionRetryUsesSameUuidAndOneAppointmentIntent(){
        prepareReview();display();bookingCode=503
        scroll("Confirm appointment request");rule.onNodeWithText("Confirm appointment request").performClick()
        rule.waitUntil(10_000){model.state.value.page==BookingPage.RECOVER&&!model.state.value.submitting}
        assertTrue(model.state.value.pending);bookingCode=200
        scroll("Retry same request");rule.onNodeWithText("Retry same request").performClick()
        rule.waitUntil(10_000){model.state.value.page==BookingPage.RESULT}
        assertEquals(2,posts.get());assertEquals(1,keys.toSet().size)
        rule.onNodeWithText("Appointment requested").assertIsDisplayed()
    }

    @Test fun conflictRefreshesUnavailableSlotsAndOffersNoConfirmation(){
        prepareReview();display();bookingCode=409
        scroll("Confirm appointment request");rule.onNodeWithText("Confirm appointment request").performClick()
        rule.waitUntil(10_000){model.state.value.page==BookingPage.SLOTS&&!model.state.value.slotsLoading}
        scroll(BookingUnavailableText);rule.onNodeWithText(BookingUnavailableText).assertIsDisplayed()
        rule.onNodeWithText("Confirm appointment request").assertDoesNotExist()
        rule.onNodeWithText("PRIVATE_DATABASE_DIAGNOSTIC").assertDoesNotExist()
        assertFalse(model.state.value.pending)
    }

    @Test fun myAppointmentsGroupsHistoryAndCancellationRequiresConfirmation(){
        created=true;model.openMine();display()
        rule.waitUntil(10_000){!model.state.value.privateLoading}
        scroll("Upcoming");rule.onNodeWithText("Upcoming").assertIsDisplayed()
        scroll("Past and closed");rule.onNodeWithText("Past and closed").assertIsDisplayed()
        rule.onNodeWithTag("appointments-screen").performScrollToNode(hasTestTag("appointment-101"))
        rule.onNodeWithTag("appointment-101").performClick()
        rule.waitUntil(10_000){model.state.value.detail!=null}
        scroll("Cancel appointment");rule.onNodeWithText("Cancel appointment").performClick()
        assertEquals(0,cancels.get());rule.onNodeWithText("Keep appointment").performClick();assertEquals(0,cancels.get())
        rule.onNodeWithText("Cancel appointment").performClick();rule.onNodeWithText("Yes, cancel appointment").performClick()
        rule.waitUntil(10_000){model.state.value.detail?.status=="CANCELLED"}
        rule.onNodeWithText("Appointment cancelled.").assertIsDisplayed()
        rule.onNodeWithText("Cancel appointment").assertDoesNotExist();assertEquals(1,cancels.get())
        screenshot("synthetic-booking-cancelled.png")
        Espresso.pressBack();rule.waitUntil(10_000){model.state.value.page==BookingPage.MINE&&!model.state.value.privateLoading}
    }

    @Test fun cancellationConflictReloadsRevisionWithoutAutomaticSecondPost(){
        created=true;model.openDetail(101);display();rule.waitUntil(10_000){model.state.value.detail!=null}
        cancelConflict=true;scroll("Cancel appointment");rule.onNodeWithText("Cancel appointment").performClick()
        rule.onNodeWithText("Yes, cancel appointment").performClick()
        rule.waitUntil(10_000){model.state.value.detail?.revision==2}
        assertEquals("CONFIRMED",model.state.value.detail!!.status);assertEquals(1,cancels.get())
        rule.onNodeWithText("The appointment changed. Review its latest status before cancelling.").assertIsDisplayed()
    }

    @Test fun emptyServerErrorRetryAndUnauthorizedStatesNeverShowCachedAppointments(){
        listCode=500;model.openMine();display();rule.waitUntil(10_000){model.state.value.error==BookingError.SERVER}
        scroll("Retry appointments");listCode=200;rule.onNodeWithText("Retry appointments").performClick()
        rule.waitUntil(10_000){!model.state.value.privateLoading&&model.state.value.error==null}
        scroll("You have no appointments.");rule.onNodeWithText("You have no appointments.").assertIsDisplayed()
        created=true;model.openMine();rule.waitUntil(10_000){model.state.value.appointments.isNotEmpty()}
        listCode=401;model.openMine();rule.waitUntil(10_000){model.state.value.error==BookingError.AUTH}
        assertTrue(model.state.value.appointments.isEmpty());rule.onNodeWithText("Isolated booking doctor").assertDoesNotExist()
        scroll("Sign in again");rule.onNodeWithText("Sign in again").assertIsDisplayed()
    }

    @Test fun offlineAndAccountSwitchClearPrivateDetails(){
        created=true;model.openMine();display();rule.waitUntil(10_000){model.state.value.appointments.isNotEmpty()}
        tokens.saveTokens(jwt(702),"second-isolated-refresh");model.sessionChanged()
        rule.waitUntil(10_000){model.state.value.appointments.isEmpty()}
        rule.onNodeWithText("Isolated booking doctor").assertDoesNotExist()
        tokens.saveTokens(jwt(701),"isolated-refresh");server.shutdown();serverStopped=true
        model.openMine();rule.waitUntil(15_000){model.state.value.error==BookingError.OFFLINE}
        scroll(bookingErrorMessage(BookingError.OFFLINE));rule.onNodeWithText(bookingErrorMessage(BookingError.OFFLINE)).assertIsDisplayed()
    }

    @Test fun pendingMetadataPersistsInNoBackupStorageAndIsPartitionedByOwner(){
        val context=InstrumentationRegistry.getInstrumentation().targetContext
        val ownerA="isolated-pending-test-A-${UUID.randomUUID()}";val ownerB="isolated-pending-test-B-${UUID.randomUUID()}"
        val first=PatientBookingPendingStore(context,ownerA);val second=PatientBookingPendingStore(context,ownerB)
        try {
            val pending=PendingBooking(bookingOwnerHash(ownerA)!!,7,UUID.randomUUID().toString())
            first.save(pending)
            assertEquals(pending,PatientBookingPendingStore(context,ownerA).read());assertNull(second.read())
            assertTrue(File(context.noBackupFilesDir,"booking-pending/${bookingOwnerHash(ownerA)}.json").exists())
        } finally {first.clear();second.clear()}
    }

    @Test fun verifiedProfileEmptyOrUnavailableBackendNeverOffersNewBooking(){
        available=false
        val value=com.google.gson.Gson().fromJson(doctor,com.example.vedaahar.network.dto.CareDoctorDto::class.java)
        model.prepareDoctor(value)
        rule.setContent{VedAaharTheme{DoctorBookingEntry(value,model,onSignIn={})}}
        rule.waitUntil(10_000){model.state.value.doctor!=null&&!model.state.value.slotsLoading}
        rule.onNodeWithText(BookingUnavailableText).assertIsDisplayed()
        rule.onNodeWithText("Book Appointment").assertDoesNotExist()
        available=true;model.loadSlots();waitSlots();rule.onNodeWithText("Book Appointment").assertIsDisplayed()
        availabilityCode=503;model.loadSlots(true)
        rule.waitUntil(10_000){model.state.value.slotsError==BookingError.UNAVAILABLE}
        rule.onNodeWithText("Book Appointment").assertDoesNotExist();assertTrue(model.state.value.slots.isEmpty())
    }

    @Test fun tokenObserverClearsStateWithoutTouchingProductionPatientSession(){
        val context=InstrumentationRegistry.getInstrumentation().targetContext
        val prefName="isolated-booking-auth-${UUID.randomUUID()}"
        val prefs=context.getSharedPreferences(prefName,Context.MODE_PRIVATE)
        val isolated=AuthTokenStore.forNamespace(context,prefName)
        isolated.saveTokens(jwt(701),"isolated-observer-refresh")
        model=createModel(isolated);created=true;model.openMine();display()
        rule.waitUntil(10_000){model.state.value.appointments.isNotEmpty()}
        val remove=isolated.observeChanges(model::sessionChanged)
        try {
            rule.runOnUiThread {isolated.clear()}
            rule.waitUntil(10_000){model.state.value.appointments.isEmpty()&&!model.state.value.sessionReady}
            rule.onNodeWithText("Isolated booking doctor").assertDoesNotExist()
        } finally {remove();prefs.edit().clear().commit()}
    }

    @Test fun liveBookingIsUnavailableAndNeverOffersBookOrConfirmation(){
        assumeTrue(InstrumentationRegistry.getArguments().getString("verifyLiveBooking")=="true")
        val context=InstrumentationRegistry.getInstrumentation().targetContext
        // Anonymous live verification does not read/change the owner's saved JWTs.
        val liveTokens=FixtureTokens()
        val owner:String?=null
        model=BookingViewModel(BookingRepository(
            ApiClient.createAuthApiService(BuildConfig.AGENTIC_API_BASE_URL,BookingAvailabilityApi::class.java),
            ApiClient.createAuthenticatedApi(BuildConfig.AGENTIC_API_BASE_URL,liveTokens,BookingPatientApi::class.java,owner),owner,
            {null}),MemoryBookingPendingStore())
        model.openHome();display();rule.waitUntil(40_000){!model.state.value.slotsLoading}
        assertNull(model.state.value.slotsError);assertTrue(model.state.value.slots.isEmpty())
        scroll(BookingUnavailableText);rule.onNodeWithText(BookingUnavailableText).assertIsDisplayed()
        rule.onNodeWithText("Book Appointment").assertDoesNotExist();rule.onNodeWithText("Confirm appointment request").assertDoesNotExist()
        screenshot("live-booking-unavailable.png")
        scroll("My Appointments");rule.onNodeWithText("My Appointments").performClick()
        rule.waitUntil(40_000){!model.state.value.privateLoading}
        assertTrue(model.state.value.error in setOf(BookingError.UNAVAILABLE,BookingError.AUTH))
        assertTrue(model.state.value.appointments.isEmpty())
    }

    private fun jwt(user:Int)="e30."+Base64.encodeToString("""{"user_id":$user}""".toByteArray(),Base64.URL_SAFE or Base64.NO_WRAP or Base64.NO_PADDING)+".isolated"
}

private class FixtureTokens:TokenStorage {
    @Volatile private var access:String?=null
    @Volatile private var refresh:String?=null
    override fun getAccessToken()=access
    override fun getRefreshToken()=refresh
    override fun hasTokens()=access!=null&&refresh!=null
    override fun saveTokens(accessToken:String,refreshToken:String?){access=accessToken;if(refreshToken!=null)refresh=refreshToken}
    override fun clear(){access=null;refresh=null}
}
