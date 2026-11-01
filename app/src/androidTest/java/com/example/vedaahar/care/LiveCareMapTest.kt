package com.example.vedaahar.care

import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.runtime.collectAsState
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.example.vedaahar.ui.theme.VedAaharTheme
import org.junit.*
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.runner.RunWith

/** Legacy map component regression only. This component is absent from patient discovery. */
@RunWith(AndroidJUnit4::class)
class LiveCareMapTest {
    @get:Rule val rule=createAndroidComposeRule<ComponentActivity>()
    @Test fun verifiedOnlyMapComponentRemainsEmptyWithLivePublicDirectory(){
        assumeTrue(InstrumentationRegistry.getArguments().getString("verifyLiveCareMap")=="true")
        val model=CareDirectoryViewModel()
        rule.setContent{VedAaharTheme{
            val state=model.state.collectAsState().value
            HospitalMap(state.hospitals,state.search.center,state.selectedId,model::select,Modifier.fillMaxWidth().height(350.dp))
        }}
        rule.waitUntil(40_000){!model.state.value.loading}
        assertNull(model.state.value.error);assertEquals(0,model.state.value.count)
        rule.waitUntil(40_000){rule.onAllNodesWithTag("care-map-ready").fetchSemanticsNodes().isNotEmpty()}
        rule.runOnUiThread{model.search(CareSearch("Udaipur",CarePoint(24.588336,73.679142),20.0))}
        rule.waitUntil(40_000){!model.state.value.loading&&model.state.value.search.center!=null}
        assertNull(model.state.value.error);assertTrue(model.state.value.hospitals.isEmpty())
    }
}
