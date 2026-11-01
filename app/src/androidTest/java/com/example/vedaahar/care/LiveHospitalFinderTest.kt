package com.example.vedaahar.care

import android.graphics.Bitmap
import android.content.ContextWrapper
import android.content.Intent
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.foundation.layout.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.Alignment
import androidx.compose.ui.platform.testTag
import com.example.vedaahar.VedamritBottomNavigationBar
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.BuildConfig
import com.example.vedaahar.ui.theme.VedAaharTheme
import okhttp3.OkHttpClient
import okhttp3.Request
import org.json.JSONObject
import org.json.JSONArray
import org.junit.*
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.runner.RunWith
import java.io.File

/** Real configured backend + public providers. Provider failures are recorded, never fabricated as empty successes. */
@RunWith(AndroidJUnit4::class)
class LiveHospitalFinderTest {
    @get:Rule val rule=createAndroidComposeRule<ComponentActivity>()
    @Test fun udaipurRealProviderOutcome()=check("Udaipur, Rajasthan","udaipur")
    @Test fun jaipurRealProviderOutcome()=check("Jaipur, Rajasthan","jaipur")
    private fun check(query:String,name:String){
        assumeTrue(InstrumentationRegistry.getArguments().getString("verifyLiveHospitalFinder")=="true")
        val base=BuildConfig.HOSPITAL_DISCOVERY_API_BASE_URL
        OkHttpClient().newCall(Request.Builder().url(base+"health/").build()).execute().use {
            assertEquals(200,it.code);assertEquals("disabled",JSONObject(it.body!!.string()).getString("database_access"))
        }
        rule.runOnUiThread{rule.activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)}
        val model=HospitalFinderViewModel()
        val stageA=InstrumentationRegistry.getArguments().getString("verifyNoLocalHospitalPhotos")=="true"
        val preview=InstrumentationRegistry.getArguments().getString("verifyCandidateHospitalPhotos")=="true"
        if(preview)assertTrue("Candidate preview must be explicitly enabled in this debug APK",BuildConfig.LOCAL_HOSPITAL_PHOTO_PREVIEW)
        val candidateIds=setOf("osm:node:6734493685","osm:node:7686699318")
        val directions=JSONObject()
        val mapsContext=object:ContextWrapper(rule.activity){override fun startActivity(intent:Intent){
            super.startActivity(intent)
            directions.put("action",intent.action).put("package",intent.`package`?:"fallback handler")
        }}
        rule.setContent{VedAaharTheme{Box(Modifier.fillMaxSize()) {
            FindHospitalsScreen(model,{},onDirections={row->
                val opened=openHospitalDirections(mapsContext,row)
                directions.put("osm_id",row.placeId).put("uri",hospitalDirectionsUrl(row)).put("opened",opened)
                opened
            })
            if(stageA||preview)VedamritBottomNavigationBar("Consult",{},Modifier.align(Alignment.BottomCenter).testTag("care-bottom"))
        }}}
        rule.onNodeWithTag("hospital-location").performTextInput(query);rule.onNodeWithText("Search Hospitals").performClick()
        rule.waitUntil(100_000){model.state.value.searched&&!model.state.value.loading}
        val state=model.state.value
        if(stageA)assertTrue("Stage A must retain placeholders",state.results.all{it.localPhoto==null})
        if(preview)assertTrue("Preview must not manufacture public API approvals",state.results.all{it.localPhoto==null})
        val evidence=JSONObject().put("query",query).put("fixture",false).put("result_count",state.results.size)
            .put("error",state.error?.name?:JSONObject.NULL).put("provider_positive_path",state.error==null&&state.results.isNotEmpty())
            .put("display_verified",false).put("results",JSONArray().apply {
                state.results.forEach { row->put(JSONObject().put("osm_id",row.placeId).put("name",row.name)
                    .put("address",row.address).put("latitude",row.latitude).put("longitude",row.longitude)
                    .put("distance_km",row.distanceKm).put("directions_url",hospitalDirectionsUrl(row))
                    .put("licensed_photo_reference_present",row.photo?.let(::validCommonsPhoto)==true)) }
            })
            .put("stage_a_no_local_photos",stageA&&state.results.all{it.localPhoto==null})
            .put("local_debug_candidate_preview",preview).put("candidate_photos_displayed",JSONArray())
        assertTrue(state.results.all{it.valid()})
        rule.onNodeWithTag("care-map").assertDoesNotExist();rule.onNodeWithText("Coordinates").assertDoesNotExist()
        val folder=File(InstrumentationRegistry.getInstrumentation().targetContext.cacheDir,"hospital-finder-evidence").apply{mkdirs()}
        File(folder,"live-$name.json").writeText(evidence.toString(2))
        // Assert the actual user-visible outcome, not just completion of the request.
        when(state.error){
            FinderError.SERVER -> rule.onNodeWithText("Hospital search is temporarily unavailable. Please retry.").assertExists()
            FinderError.RATE -> rule.onNodeWithText("Hospital search is busy or its free daily limit has been reached. Please try later.").assertExists()
            FinderError.OFFLINE -> rule.onNodeWithText("You appear to be offline. Check your connection and retry.").assertExists()
            FinderError.LOCATION -> rule.onNodeWithText("Location not found. Check the spelling or add the state.").assertExists()
            FinderError.AMBIGUOUS -> rule.onNodeWithText("Several locations match. Add the district or state.").assertExists()
            FinderError.CONFIGURATION -> fail("MapTiler discovery configuration is missing")
            FinderError.INPUT -> fail("A known city must be valid input")
            null -> if(state.results.isEmpty())rule.onNodeWithText("No Ayurvedic facilities are listed here. Try another location. OpenStreetMap coverage may be incomplete.").assertExists()
                else {
                    state.results.forEach { row->
                        rule.onNodeWithTag("hospital-finder").performScrollToNode(hasText(row.name))
                        rule.onNodeWithText(row.name).assertIsDisplayed()
                        val ancestor=hasAnyAncestor(hasTestTag("external-hospital-${row.placeId}"))
                        if(preview&&row.placeId in candidateIds) {
                            val loaded=hasTestTag("hospital-candidate-photo-loaded") and ancestor
                            rule.waitUntil(10_000){rule.onAllNodes(loaded,useUnmergedTree=true).fetchSemanticsNodes().isNotEmpty()}
                            rule.onNode(loaded,useUnmergedTree=true).assertIsDisplayed()
                            rule.onNode(hasTestTag("hospital-photo-placeholder") and ancestor).assertDoesNotExist()
                            rule.onNode(hasTestTag("hospital-approved-photo") and ancestor).assertDoesNotExist()
                            rule.onNode(hasText(if(row.placeId=="osm:node:7686699318") "Unverified photo" else "Debug photo preview") and ancestor).assertIsDisplayed()
                            evidence.getJSONArray("candidate_photos_displayed").put(row.placeId)
                        } else if(stageA||preview)rule.onNode(hasTestTag("hospital-photo-placeholder") and ancestor).assertExists()
                        if(row.address.isNotBlank()) {
                            rule.onNodeWithTag("hospital-finder").performScrollToNode(hasText(row.address))
                            rule.onNodeWithText(row.address).assertIsDisplayed()
                        }
                        val rowTag="external-hospital-${row.placeId}"
                        rule.onNodeWithTag("hospital-finder").performScrollToNode(hasText("Directions") and hasAnyAncestor(hasTestTag(rowTag)))
                        rule.onNode(hasText("Directions") and hasAnyAncestor(hasTestTag(rowTag))).assertIsDisplayed()
                    }
                    if(stageA||preview) {
                        rule.onNodeWithTag("hospital-finder").performScrollToNode(hasText("Location search: © MapTiler"))
                        rule.onNodeWithTag("hospital-finder").performTouchInput{swipeUp()}
                        val lastTag="external-hospital-${state.results.last().placeId}"
                        val button=rule.onNode(hasText("Directions") and hasAnyAncestor(hasTestTag(lastTag)))
                        button.assertIsDisplayed()
                        assertTrue(button.fetchSemanticsNode().boundsInRoot.bottom<=rule.onNodeWithTag("care-bottom").fetchSemanticsNode().boundsInRoot.top)
                        evidence.put("last_directions_above_bottom_nav",true)
                        File(folder,"live-$name-bottom.png").outputStream().use {
                            rule.onRoot().captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG,100,it)
                        }
                    }
                    rule.onNodeWithTag("hospital-finder").performScrollToNode(hasText(state.results.first().name))
                    rule.onNodeWithText(state.results.first().name).assertIsDisplayed()
                    assertTrue(state.results.all{it.distanceKm?.let{d->d.isFinite()&&d<=20}==true})
                    evidence.put("display_verified",true).put("displayed_result_count",state.results.size)
                    if(preview&&name=="udaipur")assertEquals(candidateIds,evidence.getJSONArray("candidate_photos_displayed").let{a->(0 until a.length()).map{a.getString(it)}.toSet()})
                }
        }
        File(folder,"live-$name.png").outputStream().use { rule.onRoot().captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG,100,it) }
        if(state.results.isNotEmpty()&&InstrumentationRegistry.getArguments().getString("verifyLiveHospitalDirections")=="true") {
            val rowTag="external-hospital-${state.results.first().placeId}"
            rule.onNodeWithTag("hospital-finder").performScrollToNode(hasText("Directions") and hasAnyAncestor(hasTestTag(rowTag)))
            rule.onNode(hasText("Directions") and hasAnyAncestor(hasTestTag(rowTag))).performClick()
            assertTrue(directions.getBoolean("opened"));evidence.put("directions",directions)
        }
        File(folder,"live-$name.json").writeText(evidence.toString(2))
        if(InstrumentationRegistry.getArguments().getString("requireLiveHospitalResults")=="true") {
            assertNull("A genuine result requires a successful provider response",state.error)
            assertTrue("No matching hospitals is distinct from verified live discovery",state.results.isNotEmpty())
        }
    }
}
