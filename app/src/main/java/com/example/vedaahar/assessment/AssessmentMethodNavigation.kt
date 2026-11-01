package com.example.vedaahar.assessment

import androidx.navigation.NavGraphBuilder
import androidx.navigation.NavHostController
import androidx.navigation.compose.composable
import com.example.vedaahar.voice.VoiceAssessmentScreen

internal object AssessmentMethodRoutes {
    const val Selection = "dosha_test_selection"
    const val VoicePlaceholder = "voice_assessment_placeholder"
}

/** Shares only method-entry navigation; the existing text destination stays owned by the app graph. */
internal fun NavGraphBuilder.assessmentMethodDestinations(
    navController: NavHostController,
    textAssessmentRoute: String
) {
    composable(AssessmentMethodRoutes.Selection) {
        AssessmentMethodSelectionScreen(
            onBack = { navController.popBackStack() },
            onTextAssessment = { navController.navigate(textAssessmentRoute) { launchSingleTop = true } },
            onVoiceAssessment = {
                navController.navigate(AssessmentMethodRoutes.VoicePlaceholder) { launchSingleTop = true }
            }
        )
    }
    composable(AssessmentMethodRoutes.VoicePlaceholder) {
        VoiceAssessmentScreen(
            onBack = { navController.popBackStack() },
            onTextAssessment = {
                navController.navigate(textAssessmentRoute) {
                    popUpTo(AssessmentMethodRoutes.VoicePlaceholder) { inclusive = true }
                    launchSingleTop = true
                }
            }
        )
    }
}
