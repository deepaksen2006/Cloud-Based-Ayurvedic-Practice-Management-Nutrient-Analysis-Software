package com.example.vedaahar.care

import android.content.ActivityNotFoundException
import android.content.ContextWrapper
import android.content.Intent
import android.view.WindowManager
import android.util.Base64
import android.graphics.Bitmap
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.VedamritBottomNavigationBar
import androidx.compose.ui.Alignment
import java.io.File
import coil.ImageLoader
import okhttp3.OkHttpClient
import okio.Buffer
import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.unit.dp
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.espresso.Espresso
import com.example.vedaahar.CommunityCareLanding
import com.example.vedaahar.CommunityCareScreen
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.booking.*
import com.example.vedaahar.network.*
import com.example.vedaahar.ui.theme.VedAaharTheme
import okhttp3.mockwebserver.*
import org.junit.*
import org.junit.Assert.*
import org.junit.runner.RunWith
import org.junit.Assume.assumeTrue
import java.util.concurrent.TimeUnit

@RunWith(AndroidJUnit4::class)
class CommunityCareScreenTest {
    @get:Rule val rule=createAndroidComposeRule<ComponentActivity>()
    private val server=MockWebServer()
    @Before fun start(){server.start();rule.runOnUiThread{rule.activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)}}
    @After fun stop(){server.shutdown()}
    private fun json(body:String,code:Int=200)=MockResponse().setHeader("Content-Type","application/json").setBody(body).setResponseCode(code)
    private val row="""{"provider":"openstreetmap","place_id":"osm:node:90000001","name":"Synthetic Ayurveda clinic","city":"Fixture city","state":"Fixture state","address":"1 Fixture Street","latitude":24.59,"longitude":73.69,"distance_km":1.0,"listing_type":"EXTERNAL_PUBLIC","booking_enabled":false,"photo":null}"""
    private fun body(rows:String=row)="""{"provider":"openstreetmap_overpass","location":{"label":"Fixture location"},"results":[$rows]}"""
    private fun model()=HospitalFinderViewModel(HospitalFinderRepository(ApiClient.createAuthApiService(server.url("/").toString(),HospitalDiscoveryApi::class.java),CityLocationResolver { DiscoveryLocation(it,24.59,73.69) }))
    private fun scroll(text:String){rule.onNodeWithTag("hospital-finder").performScrollToNode(hasText(text))}
    private fun screenshot(name:String){
        val folder=File(InstrumentationRegistry.getInstrumentation().targetContext.cacheDir,"hospital-finder-evidence").apply{mkdirs()}
        File(folder,name).outputStream().use{rule.onRoot().captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG,100,it)}
    }

    @Test fun referenceLandingWithFiveDestinationsAndConsultHighlighted(){
        rule.setContent{VedAaharTheme{Box(Modifier.fillMaxSize()){
            CommunityCareLanding(onHospitals={},onDoctors={},onAppointments={})
            VedamritBottomNavigationBar("Consult",{},Modifier.align(Alignment.BottomCenter))
        }}}
        rule.onNodeWithTag("community-care-landing").performScrollToNode(hasText("View Appointments"))
        rule.onNodeWithTag("community-care-landing").performScrollToIndex(0)
        screenshot("community-care-redesign.png")
        for(label in listOf("Home","Wellness","Consult","Shopping","Profile"))rule.onAllNodesWithText(label).onFirst().assertExists()
    }

    @Test fun exactlyThreeLandingActionsFitSmallWidthAndInvokeTheirCallbacks(){
        val calls=IntArray(3)
        rule.setContent{VedAaharTheme{Box(Modifier.width(320.dp)){CommunityCareLanding(onHospitals={calls[0]++},onDoctors={calls[1]++},onAppointments={calls[2]++})}}}
        for ((index,label) in listOf("Find Hospitals","Browse Doctors","View Appointments").withIndex()){
            rule.onNodeWithTag("community-care-landing").performScrollToNode(hasText(label))
            rule.onNodeWithText(label).performClick();assertEquals(1,calls[index])
            val bounds=rule.onNodeWithText(label).fetchSemanticsNode().boundsInRoot
            val root=rule.onNodeWithTag("community-care-landing").fetchSemanticsNode().boundsInRoot
            assertTrue(bounds.left>=root.left&&bounds.right<=root.right)
        }
        assertArrayEquals(intArrayOf(1,1,1),calls)
    }

    @Test fun finderUsesOnlyExternalEndpointAndCorrectDirectionsThenClear(){
        server.enqueue(json(body()));val model=model();var destination:String?=null
        rule.setContent{VedAaharTheme{FindHospitalsScreen(model,{},onDirections={destination=hospitalDirectionsUrl(it);true})}}
        rule.onNodeWithTag("hospital-location").performTextInput("Fixture city")
        rule.onNodeWithText("Search Hospitals").performClick()
        rule.waitUntil(10_000){!model.state.value.loading&&model.state.value.results.isNotEmpty()}
        val request=server.takeRequest(3,TimeUnit.SECONDS)!!
        assertEquals("/api/care/discovery/hospitals/",request.requestUrl!!.encodedPath)
        assertEquals("Fixture city",request.requestUrl!!.queryParameter("location"));assertNull(request.getHeader("Authorization"))
        assertNull(request.requestUrl!!.queryParameter("radius_km"));assertEquals("24.59",request.requestUrl!!.queryParameter("latitude"))
        scroll("Synthetic Ayurveda clinic");rule.onNodeWithText("Synthetic Ayurveda clinic").assertIsDisplayed()
        scroll("Directions");rule.onNodeWithText("Directions").performClick()
        assertTrue(destination!!.contains("destination=24.5900000,73.6900000"))
        screenshot("hospital-finder-synthetic-results.png")
        rule.onNodeWithTag("care-map").assertDoesNotExist();rule.onNodeWithText("Coordinates").assertDoesNotExist()
        rule.onNodeWithText("Book Appointment").assertDoesNotExist();rule.onNodeWithTag("hospital-photo-placeholder").assertExists()
        scroll("Search Hospitals");rule.onNodeWithContentDescription("Clear location").performClick()
        rule.onNodeWithText("Synthetic Ayurveda clinic").assertDoesNotExist()
    }

    @Test fun providerErrorRetryEmptyAndInvalidCityRemainDistinct(){
        server.enqueue(json("""{"code":"PROVIDER_UNAVAILABLE","detail":"PRIVATE_DIAGNOSTIC"}""",503))
        val model=model();rule.setContent{VedAaharTheme{FindHospitalsScreen(model,{})}}
        rule.onNodeWithTag("hospital-location").performTextInput("Fixture")
        rule.onNodeWithText("Search Hospitals").performClick();rule.waitUntil(10_000){model.state.value.error!=null}
        scroll("Retry");rule.onNodeWithText("PRIVATE_DIAGNOSTIC").assertDoesNotExist()
        server.enqueue(json(body("")));rule.onNodeWithText("Retry").performClick()
        rule.waitUntil(10_000){!model.state.value.loading&&model.state.value.error==null}
        scroll("No Ayurvedic facilities are listed here. Try another location. OpenStreetMap coverage may be incomplete.")
        server.enqueue(json("""{"code":"LOCATION_NOT_FOUND"}""",422))
        scroll("Search Hospitals");rule.onNodeWithText("Search Hospitals").performClick()
        rule.waitUntil(10_000){model.state.value.error==FinderError.LOCATION}
        scroll("Location not found. Check the spelling or add the state.")
    }

    @Test fun hospitalAndAppointmentsCardsOpenExistingScreens(){
        server.dispatcher=object:Dispatcher(){override fun dispatch(request:RecordedRequest)=
            json(if(request.path!!.startsWith("/api/booking")) """{"count":0,"results":[]}""" else body(""))}
        val base=server.url("/").toString()
        val booking=BookingViewModel(BookingRepository(ApiClient.createAuthApiService(base,BookingAvailabilityApi::class.java),
            ApiClient.createAuthApiService(base,BookingPatientApi::class.java),"isolated-owner",{"isolated-owner"}))
        rule.setContent{VedAaharTheme{CommunityCareScreen(bookingModel=booking,discoveryModel=model())}}
        rule.onNodeWithText("Find Hospitals").performClick();rule.onNodeWithTag("hospital-location").assertExists()
        Espresso.pressBack()
        rule.onNodeWithTag("community-care-landing").performScrollToNode(hasText("View Appointments"))
        rule.onNodeWithText("View Appointments").performClick()
        rule.waitUntil(10_000){booking.state.value.page==BookingPage.MINE&&!booking.state.value.privateLoading}
        rule.onNodeWithText("My Appointments").assertExists();rule.onNodeWithText("You have no appointments.").assertExists()
    }

    @Test fun directionsFallsBackFromGoogleMapsAndHandlesMissingApps(){
        val hospital=com.google.gson.Gson().fromJson(row,ExternalHospital::class.java)
        val calls=mutableListOf<Intent>()
        val context=object:ContextWrapper(rule.activity){override fun startActivity(intent:Intent){
            calls+=intent
            if(intent.`package`!=null)throw ActivityNotFoundException()
        }}
        assertTrue(openHospitalDirections(context,hospital));assertEquals(2,calls.size)
        assertEquals("com.google.android.apps.maps",calls[0].`package`);assertNull(calls[1].`package`)
        assertEquals(Intent.ACTION_VIEW,calls[1].action)
        val missing=object:ContextWrapper(rule.activity){override fun startActivity(intent:Intent){throw ActivityNotFoundException()}}
        assertFalse(openHospitalDirections(missing,hospital))
    }

    @Test fun approvedLocalPhotoFixtureLoadsThroughCoilWithAttribution(){
        // Synthetic one-pixel image only in MockWebServer, never a production hospital photo.
        val image=Bitmap.createBitmap(4,4,Bitmap.Config.ARGB_8888).apply{eraseColor(android.graphics.Color.GREEN)}
        val bytes=java.io.ByteArrayOutputStream().also{image.compress(Bitmap.CompressFormat.PNG,100,it)}.toByteArray()
        val digest="a".repeat(64)
        val path="/api/care/discovery/hospital-images/node/90000001/$digest/"
        val source="""{"url":"$path","osm_type":"node","osm_id":90000001,"sha256":"$digest","approval_status":"APPROVED","attribution":"Synthetic test author","license":"CC BY-SA 4.0","license_url":"https://creativecommons.org/licenses/by-sa/4.0/"}"""
        server.dispatcher=object:Dispatcher(){override fun dispatch(r:RecordedRequest)=
            if(r.path==path)MockResponse().setHeader("Content-Type","image/png").setHeader("Cache-Control","public, max-age=0, must-revalidate")
                .setBodyDelay(1500,TimeUnit.MILLISECONDS).setBody(Buffer().write(bytes))
            else json(body(row.dropLast(1)+",\"local_photo\":$source}"))}
        val client=OkHttpClient.Builder().build()
        val loader=ImageLoader.Builder(rule.activity).okHttpClient(client).build()
        val model=model();rule.setContent{VedAaharTheme{FindHospitalsScreen(model,{},imageLoader=loader,imageBaseUrl=server.url("/").toString())}}
        rule.onNodeWithTag("hospital-location").performTextInput("Fixture");rule.onNodeWithText("Search Hospitals").performClick()
        rule.waitUntil(10_000){!model.state.value.loading&&model.state.value.results.isNotEmpty()}
        scroll("Photo: Synthetic test author");rule.onNodeWithText("Photo: Synthetic test author").assertExists()
        rule.waitUntil(10_000){server.requestCount>=2}
        rule.onNodeWithTag("hospital-photo-placeholder").assertExists()
        val loadingBounds=rule.onNodeWithTag("hospital-approved-photo").getUnclippedBoundsInRoot()
        val loadingHeight=loadingBounds.bottom-loadingBounds.top
        rule.waitUntil(10_000){rule.onAllNodesWithTag("hospital-photo-placeholder").fetchSemanticsNodes().isEmpty()}
        rule.onNodeWithTag("hospital-approved-photo").assertExists()
        val loadedBounds=rule.onNodeWithTag("hospital-approved-photo").getUnclippedBoundsInRoot()
        assertEquals(loadingHeight,loadedBounds.bottom-loadedBounds.top)
        assertTrue(server.requestCount>=2)
        loader.shutdown()
    }

    @Test fun missingImageBytesUseNeutralIconAndRetainAttribution(){
        val digest="b".repeat(64)
        val path="/api/care/discovery/hospital-images/node/90000001/$digest/"
        val photo="""{"url":"$path","osm_type":"node","osm_id":90000001,"sha256":"$digest","approval_status":"APPROVED","attribution":"Synthetic author","license":"CC BY 4.0","license_url":"https://creativecommons.org/licenses/by/4.0/"}"""
        server.dispatcher=object:Dispatcher(){override fun dispatch(r:RecordedRequest)=
            if(r.path==path)MockResponse().setResponseCode(404)
            else json(body(row.dropLast(1)+",\"local_photo\":$photo}"))}
        val loader=ImageLoader.Builder(rule.activity).okHttpClient(OkHttpClient.Builder().build()).build()
        val model=model();rule.setContent{VedAaharTheme{FindHospitalsScreen(model,{},imageLoader=loader,imageBaseUrl=server.url("/").toString())}}
        rule.onNodeWithTag("hospital-location").performTextInput("Fixture");rule.onNodeWithText("Search Hospitals").performClick()
        rule.waitUntil(10_000){!model.state.value.loading&&model.state.value.results.isNotEmpty()}
        scroll("Photo: Synthetic author");rule.waitUntil(10_000){server.requestCount>=2}
        rule.onNodeWithTag("hospital-photo-placeholder").assertExists();loader.shutdown()
    }

    @Test fun loadingAndActualTransportOfflineHaveClearFeedback(){
        server.enqueue(json(body(" ")).setBodyDelay(1200,TimeUnit.MILLISECONDS))
        val model=model();rule.setContent{VedAaharTheme{FindHospitalsScreen(model,{})}}
        rule.onNodeWithTag("hospital-location").performTextInput("Fixture");rule.onNodeWithText("Search Hospitals").performClick()
        rule.onNodeWithText("Finding healthcare facilities…").assertExists()
        rule.waitUntil(10_000){!model.state.value.loading}
        server.shutdown();rule.runOnUiThread{model.search("Offline fixture")}
        rule.waitUntil(10_000){model.state.value.error==FinderError.OFFLINE}
        scroll("You appear to be offline. Check your connection and retry.")
        rule.onNodeWithText("Retry").assertExists()
    }

    @Test fun compactLongCardsFitSmallWidthAndLastDirectionsClearsBottomNavigation(){
        val longName="Isolated Government Ayurveda Teaching College and Community Hospital with a Long Facility Name"
        val first=row.replace("Synthetic Ayurveda clinic",longName)
        val last=row.replace("90000001","90000002").replace("Synthetic Ayurveda clinic","Isolated last clinic")
        server.enqueue(json(body("$first,$last")));val model=model()
        rule.setContent{VedAaharTheme{Box(Modifier.width(320.dp).height(640.dp)){
            FindHospitalsScreen(model,{})
            VedamritBottomNavigationBar("Consult",{},Modifier.align(Alignment.BottomCenter).testTag("care-bottom"))
        }}}
        rule.onNodeWithTag("hospital-location").performTextInput("Fixture");rule.onNodeWithText("Search Hospitals").performClick()
        rule.waitUntil(10_000){model.state.value.results.size==2}
        scroll(longName);rule.onNodeWithText(longName).assertIsDisplayed()
        val card=rule.onNodeWithTag("external-hospital-osm:node:90000001").getUnclippedBoundsInRoot()
        assertTrue("Compact long-name card should remain under 350dp",card.bottom-card.top<350.dp)
        assertTrue(card.left>=0.dp&&card.right<=320.dp)
        scroll("Location search: © MapTiler")
        rule.onNodeWithTag("hospital-finder").performTouchInput{swipeUp()}
        val lastButton=rule.onNode(hasText("Directions") and hasAnyAncestor(hasTestTag("external-hospital-osm:node:90000002")))
        lastButton.assertIsDisplayed()
        assertTrue(lastButton.fetchSemanticsNode().boundsInRoot.bottom<=rule.onNodeWithTag("care-bottom").fetchSemanticsNode().boundsInRoot.top)
        screenshot("compact-cards-small-screen.png")
    }

    @Test fun draftLocalAndLegacyRemotePhotosDoNotReplaceThePlaceholder(){
        val digest="c".repeat(64)
        val local="""{"url":"/api/care/discovery/hospital-images/node/90000001/$digest/","osm_type":"node","osm_id":90000001,"sha256":"$digest","approval_status":"DRAFT","attribution":"Synthetic author","license":"CC BY 4.0"}"""
        val legacy="""{"url":"https://upload.wikimedia.org/never-request.png","author":"Synthetic author","license":"CC BY 4.0","license_url":"https://creativecommons.org/licenses/by/4.0/","source_url":"https://commons.wikimedia.org/wiki/File:Never-request.png"}"""
        server.enqueue(json(body(row.replace("\"photo\":null","\"photo\":$legacy").dropLast(1)+",\"local_photo\":$local}")))
        val model=model();rule.setContent{VedAaharTheme{FindHospitalsScreen(model,{},imageBaseUrl=server.url("/").toString())}}
        rule.onNodeWithTag("hospital-location").performTextInput("Fixture");rule.onNodeWithText("Search Hospitals").performClick()
        rule.waitUntil(10_000){model.state.value.results.isNotEmpty()};scroll("Synthetic Ayurveda clinic")
        rule.onNodeWithTag("hospital-photo-placeholder").assertExists();rule.onNodeWithTag("hospital-approved-photo").assertDoesNotExist()
        rule.waitForIdle();assertEquals(1,server.requestCount)
    }

    @Test fun debugCandidatesUseOnlyLocalAssetsAndNeverClaimApproval(){
        assumeTrue(BuildConfig.LOCAL_HOSPITAL_PHOTO_PREVIEW)
        val first=row.replace("90000001","6734493685").replace("Synthetic Ayurveda clinic","Isolated first candidate listing")
        val second=row.replace("90000001","7686699318").replace("Synthetic Ayurveda clinic","Isolated second candidate listing")
        server.enqueue(json(body("$first,$second")))
        val model=model();rule.setContent{VedAaharTheme{FindHospitalsScreen(model,{})}}
        rule.onNodeWithTag("hospital-location").performTextInput("Fixture");rule.onNodeWithText("Search Hospitals").performClick()
        rule.waitUntil(10_000){model.state.value.results.size==2}
        for((id,label) in listOf("6734493685" to "Debug photo preview","7686699318" to "Unverified photo")) {
            scroll(label)
            val ancestor=hasAnyAncestor(hasTestTag("external-hospital-osm:node:$id"))
            val loaded=hasTestTag("hospital-candidate-photo-loaded") and ancestor
            rule.waitUntil(10_000){rule.onAllNodes(loaded,useUnmergedTree=true).fetchSemanticsNodes().isNotEmpty()}
            rule.onNode(loaded,useUnmergedTree=true).assertIsDisplayed()
            rule.onNode(hasTestTag("hospital-approved-photo") and ancestor).assertDoesNotExist()
            rule.onNode(hasTestTag("hospital-photo-placeholder") and ancestor).assertDoesNotExist()
        }
        assertTrue(model.state.value.results.all{it.localPhoto==null&&!it.bookingEnabled})
        // Only the listing JSON was requested. Candidate images never come from Django or a photo host.
        assertEquals(1,server.requestCount)
    }
}
