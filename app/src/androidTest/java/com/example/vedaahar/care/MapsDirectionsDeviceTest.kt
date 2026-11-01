package com.example.vedaahar.care

import android.content.ContextWrapper
import android.content.Intent
import androidx.activity.ComponentActivity
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.network.ExternalHospital
import org.json.JSONObject
import org.junit.*
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.runner.RunWith
import java.io.File

/** Actual external app launch, with an explicitly synthetic coordinate fixture. */
@RunWith(AndroidJUnit4::class)
class MapsDirectionsDeviceTest {
    @get:Rule val rule=createAndroidComposeRule<ComponentActivity>()
    @Test fun installedMapsHandlerReceivesSelectedFixtureCoordinate(){
        assumeTrue(InstrumentationRegistry.getArguments().getString("verifyMapsDirections")=="true")
        val place=ExternalHospital(latitude=24.59,longitude=73.69)
        val intents=mutableListOf<Intent>()
        val context=object:ContextWrapper(rule.activity){override fun startActivity(intent:Intent){
            intents+=intent;super.startActivity(intent)
        }}
        assertTrue(openHospitalDirections(context,place))
        assertEquals(Intent.ACTION_VIEW,intents.last().action)
        assertEquals(hospitalDirectionsUrl(place),intents.last().dataString)
        val folder=File(InstrumentationRegistry.getInstrumentation().targetContext.cacheDir,"hospital-finder-evidence").apply{mkdirs()}
        File(folder,"maps-device-intent.json").writeText(JSONObject().put("synthetic_coordinate_fixture",true)
            .put("uri",intents.last().dataString).put("package",intents.last().`package`?:"fallback handler").toString(2))
    }
}
