package com.example.vedaahar.assessment

import android.graphics.Bitmap
import android.content.Context
import android.content.ContextWrapper
import androidx.activity.ComponentActivity
import androidx.activity.compose.LocalActivityResultRegistryOwner
import androidx.activity.compose.LocalOnBackPressedDispatcherOwner
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.material3.Button
import androidx.compose.material3.Text
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.espresso.Espresso
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import com.example.vedaahar.SequentialDoshaTestScreen
import com.example.vedaahar.ui.theme.VedAaharTheme
import com.example.vedaahar.voice.VoiceAssessmentContent
import com.example.vedaahar.voice.VoiceAssessmentState
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Before
import android.view.WindowManager
import org.junit.Test
import org.junit.runner.RunWith
import java.io.File
import java.util.UUID

/** Isolated UI tests: no authentication, patient preferences, microphone or backend calls. */
@RunWith(AndroidJUnit4::class)
class AssessmentMethodSelectionTest {
    @get:Rule val rule = createAndroidComposeRule<ComponentActivity>()
    @Before fun keepTestVisible() {
        rule.runOnUiThread { rule.activity.window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) }
    }

    @Test
    fun selectionExposesDistinctTextVoiceAndBackActions() {
        var text = 0
        var voice = 0
        var back = 0
        rule.setContent {
            VedAaharTheme { AssessmentMethodSelectionScreen({ back++ }, { text++ }, { voice++ }) }
        }
        rule.onNodeWithText("Dosha Test").assertIsDisplayed()
        listOf("Vata", "Pitta", "Kapha").forEach { rule.onNodeWithText(it).assertExists() }
        capture("dosha-selection")
        rule.onNodeWithText("Text Based Assessment").performScrollTo().performClick()
        rule.runOnIdle { assertEquals(1, text); assertEquals(0, voice) }
        rule.onNodeWithText("Voice Based Assessment").performScrollTo().performClick()
        rule.runOnIdle { assertEquals(1, voice) }
        rule.onNodeWithContentDescription("Back to home").performScrollTo().performClick()
        rule.runOnIdle { assertEquals(1, back) }
    }

    @Test
    fun voiceScreenHasCurrentQuestionAndBackAndTextActionsWork() {
        var back = 0
        var text = 0
        rule.setContent {
            VedAaharTheme {
                VoiceAssessmentContent(VoiceAssessmentState(), { back++ }, { text++ }, {}, {}, {}, {}, {}, {}, {})
            }
        }
        rule.onNodeWithText("What is your skin usually like?").assertIsDisplayed()
        capture("voice-assessment")
        rule.onNodeWithText("Back to assessment selection").performScrollTo().performClick()
        rule.runOnIdle { assertEquals(1, back) }
        rule.onNodeWithContentDescription("Back to assessment selection").performScrollTo().performClick()
        rule.runOnIdle { assertEquals(2, back) }
        rule.onNodeWithText("Continue in text assessment").performScrollTo().performClick()
        rule.runOnIdle { assertEquals(1, text) }
    }

    @Test
    fun productionMethodRoutesOpenExistingQuestionnaireAndReturnWithoutPatientData() {
        val openedPreferences = mutableSetOf<String>()
        val prefix = "phase1_navigation_${UUID.randomUUID()}_"
        val isolatedContext = object : ContextWrapper(rule.activity.applicationContext) {
            override fun getApplicationContext(): Context = this
            override fun getSharedPreferences(name: String, mode: Int): android.content.SharedPreferences {
                val isolatedName = prefix + name
                openedPreferences += isolatedName
                return super.getSharedPreferences(isolatedName, mode)
            }
        }
        try {
            rule.setContent {
                CompositionLocalProvider(LocalContext provides isolatedContext,
                    LocalActivityResultRegistryOwner provides rule.activity,
                    LocalOnBackPressedDispatcherOwner provides rule.activity) {
                    VedAaharTheme {
                        val nav = rememberNavController()
                        NavHost(nav, startDestination = "test_home") {
                            composable("test_home") {
                                Button(onClick = { nav.navigate(AssessmentMethodRoutes.Selection) }) { Text("Open Dosha Test") }
                            }
                            assessmentMethodDestinations(nav, "test_existing_text")
                            composable("test_existing_text") {
                                SequentialDoshaTestScreen(onBack = { nav.popBackStack() })
                            }
                        }
                    }
                }
            }
            rule.onNodeWithText("Open Dosha Test").performClick()
            rule.onNodeWithText("Voice Based Assessment").performScrollTo().performClick()
            rule.onNodeWithText("Voice Based Assessment").assertIsDisplayed()
            rule.onNodeWithContentDescription("Back to assessment selection").performClick()
            rule.onNodeWithText("Dosha Test").assertIsDisplayed()
            rule.onNodeWithText("Text Based Assessment").performScrollTo().performClick()
            rule.onNodeWithText("What is your skin usually like?").assertIsDisplayed()
            capture("existing-text-entry")
            Espresso.pressBack()
            rule.onNodeWithText("Dosha Test").assertIsDisplayed()
            rule.onNodeWithText("Voice Based Assessment").performScrollTo().performClick()
            rule.onNodeWithText("Continue in text assessment").performScrollTo().performClick()
            rule.onNodeWithText("What is your skin usually like?").assertIsDisplayed()
            Espresso.pressBack()
            // Placeholder is removed from this path, so back returns directly to selection.
            rule.onNodeWithText("Dosha Test").assertIsDisplayed()
            rule.onNodeWithContentDescription("Back to home").performClick()
            rule.onNodeWithText("Open Dosha Test").assertIsDisplayed()
        } finally {
            openedPreferences.forEach { rule.activity.applicationContext.getSharedPreferences(it, Context.MODE_PRIVATE).edit().clear().commit() }
        }
    }

    @Test
    fun smallViewportAndLargeTextKeepBothMethodsReachable() {
        var selected = ""
        rule.setContent {
            val density = LocalDensity.current
            CompositionLocalProvider(LocalDensity provides Density(density.density, 1.6f)) {
                VedAaharTheme {
                    Box(Modifier.size(320.dp, 480.dp)) {
                        AssessmentMethodSelectionScreen({}, { selected = "text" }, { selected = "voice" })
                    }
                }
            }
        }
        rule.onNodeWithText("Text Based Assessment").performScrollTo().assertIsDisplayed().performClick()
        rule.runOnIdle { assertEquals("text", selected) }
        rule.onNodeWithText("Voice Based Assessment").performScrollTo().assertIsDisplayed().performClick()
        rule.runOnIdle { assertEquals("voice", selected) }
        capture("dosha-selection-large-text")
    }

    private fun capture(name: String) {
        val bitmap = rule.onRoot().captureToImage().asAndroidBitmap()
        val directory = File(rule.activity.filesDir, "phase1-evidence").apply { mkdirs() }
        File(directory, "$name.png").outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }
}
