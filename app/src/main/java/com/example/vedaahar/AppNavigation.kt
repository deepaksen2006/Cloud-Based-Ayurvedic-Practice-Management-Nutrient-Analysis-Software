package com.example.vedaahar

import android.app.Application
import android.content.Context
import android.widget.Toast
import androidx.compose.animation.AnimatedContentTransitionScope
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.zIndex
import androidx.navigation.NavHostController
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.NavType
import androidx.navigation.navArgument
import androidx.lifecycle.viewmodel.compose.viewModel
import com.example.vedaahar.auth.AuthUiState
import com.example.vedaahar.auth.AuthRepository
import com.example.vedaahar.auth.AuthViewModel
import com.example.vedaahar.auth.SessionRestoreUnavailableScreen
import com.example.vedaahar.dosha.DoshaResultStore
import com.example.vedaahar.dosha.RetakeDoshaAssessmentRoute
import com.example.vedaahar.doctor.ui.DoctorModuleRoute
import com.example.vedaahar.document.ui.UploadMedicalDocumentScreen
import com.example.vedaahar.document.ui.MyMedicalDocumentsScreen
import com.example.vedaahar.symptoms.SymptomsAnalysisModuleScreen
import com.example.vedaahar.network.ApiClient
import com.example.vedaahar.network.AuthTokenStore
import com.example.vedaahar.network.PatientSession
import com.example.vedaahar.onboarding.OnboardingController
import com.example.vedaahar.onboarding.OnboardingState
import com.example.vedaahar.onboarding.OnboardingStep
import com.example.vedaahar.onboarding.PatientOnboardingStore
import com.example.vedaahar.profile.PatientProfileRepository
import com.example.vedaahar.ui.theme.Cream
import com.example.vedaahar.ui.theme.ForestGreen
import com.example.vedaahar.assessment.AssessmentMethodRoutes
import com.example.vedaahar.assessment.assessmentMethodDestinations

private object VedaAhaarRoute {
    const val Loading = "loading"
    const val Welcome = "welcome"
    const val Login = "login"
    const val ConsentPrivacy = "consent_privacy"
    const val PatientProfile = "patient_profile"
    const val DoshaAssessment = "dosha_assessment"
    const val DoshaTestSelection = AssessmentMethodRoutes.Selection
    const val VoiceAssessmentPlaceholder = AssessmentMethodRoutes.VoicePlaceholder
    const val DoshaRetake = "dosha_retake"
    const val DietAssessment = "diet_assessment"
    const val PatientDashboard = "patient_dashboard"
    const val Shopping = "shopping"
    const val YogaMeditation = "yoga_meditation"
    const val HealthReminder = "health_reminder"
    const val IngredientBook = "ingredient_book"
    const val SymptomsAnalysis = "symptoms_analysis"
    const val CommunityCare = "community_care"
    const val DoctorModule = "doctor_module"
    const val UploadMedicalDocument = "upload_medical_document"
    const val MyMedicalDocuments = "my_medical_documents"
}

private val OnboardingState.protectedRoute: String get() = when (step) {
    OnboardingStep.Loading -> VedaAhaarRoute.Loading
    OnboardingStep.Welcome -> VedaAhaarRoute.Welcome
    OnboardingStep.Consent -> VedaAhaarRoute.ConsentPrivacy
    OnboardingStep.Profile -> VedaAhaarRoute.PatientProfile
    OnboardingStep.Home -> VedaAhaarRoute.PatientDashboard
}

@Composable
fun VedaAhaarNavHost(
    modifier: Modifier = Modifier,
    navController: NavHostController = rememberNavController()
) {
    val context = LocalContext.current
    val application = remember(context) { context.applicationContext as Application }
    val tokenStore = remember(application) { AuthTokenStore(application) }
    val authViewModelFactory = remember(application, tokenStore) {
        AuthViewModel.Factory(
            application = application,
            repository = AuthRepository(
                authApi = ApiClient.authApi(),
                tokenStore = tokenStore
            )
        )
    }
    val authViewModel: AuthViewModel = viewModel(factory = authViewModelFactory)
    val authState by authViewModel.uiState.collectAsState()
    val onboardingController = remember(application) {
        OnboardingController(PatientOnboardingStore(application)) { PatientSession.currentKey(application) }
    }
    var onboardingState by remember { mutableStateOf(OnboardingState()) }
    var dashboardTab by rememberSaveable { mutableStateOf("Home") }
    val backStackEntry by navController.currentBackStackEntryAsState()
    val currentRoute = backStackEntry?.destination?.route
    val isMedicalDocumentRoute = currentRoute == VedaAhaarRoute.UploadMedicalDocument ||
        currentRoute?.startsWith(VedaAhaarRoute.MyMedicalDocuments) == true

    fun restoreAuthenticated() {
        onboardingState = runCatching { onboardingController.authenticated() }.getOrElse {
            Toast.makeText(context, "Unable to restore onboarding. Please retry signing in.", Toast.LENGTH_LONG).show()
            onboardingController.signedOut()
        }
    }

    fun persistAndUpdate(
        isLoggedIn: Boolean = onboardingState.isLoggedIn,
        consentCompleted: Boolean = onboardingState.consentCompleted,
        profileCompleted: Boolean = onboardingState.profileCompleted,
        doshaTestCompleted: Boolean = onboardingState.doshaTestCompleted,
        patientFullName: String = onboardingState.progress.patientFullName
    ): OnboardingState {
        if (!isLoggedIn) {
            onboardingState = onboardingController.signedOut()
        } else {
            runCatching {
                onboardingController.update(onboardingState, onboardingState.progress.copy(
                    consentCompleted = consentCompleted, profileCompleted = profileCompleted,
                    doshaTestCompleted = doshaTestCompleted, patientFullName = patientFullName))
            }.onSuccess { onboardingState = it }.onFailure {
                Toast.makeText(context, "Unable to save onboarding. Please retry.", Toast.LENGTH_LONG).show()
            }
        }
        return onboardingState
    }

    fun navigateToAllowedRoute(state: OnboardingState = onboardingState) {
        navController.navigate(state.protectedRoute) {
            popUpTo(0)
            launchSingleTop = true
        }
    }

    fun logoutToWelcome() {
        runCatching {
            authViewModel.logout()
            onboardingState = OnboardingState(loading = false)
            dashboardTab = "Home"
            navController.navigate(VedaAhaarRoute.Welcome) {
                popUpTo(0)
                launchSingleTop = true
            }
        }.onFailure {
            Toast.makeText(
                context,
                "Unable to logout right now. Please try again.",
                Toast.LENGTH_LONG
            ).show()
        }
    }

    LaunchedEffect(Unit) {
        authViewModel.restoreSession(
            onAuthenticated = {
                restoreAuthenticated()
            },
            onUnauthenticated = {
                onboardingState = onboardingController.signedOut()
            }
        )
    }

    DisposableEffect(tokenStore) {
        val unsubscribe = tokenStore.observeChanges {
            if (onboardingState.owner != null && PatientSession.currentKey(application) != onboardingState.owner) {
                onboardingState = onboardingController.signedOut()
                dashboardTab = "Home"
            }
        }
        onDispose(unsubscribe)
    }

    // Login already renders errors inline; restoration errors also need to be
    // visible when the existing navigation flow returns to the welcome screen.
    LaunchedEffect(authState) {
        val error = authState as? AuthUiState.Error
        if (error != null && currentRoute != VedaAhaarRoute.Login) {
            Toast.makeText(context, error.message, Toast.LENGTH_LONG).show()
        }
    }

    LaunchedEffect(onboardingState, currentRoute) {
        if (onboardingState.loading || currentRoute == null) return@LaunchedEffect

        if (currentRoute == VedaAhaarRoute.Loading) {
            navController.navigate(onboardingState.protectedRoute) {
                popUpTo(VedaAhaarRoute.Loading) { inclusive = true }
                launchSingleTop = true
            }
            return@LaunchedEffect
        }

        val routeIsPublic = currentRoute == VedaAhaarRoute.Welcome ||
            currentRoute == VedaAhaarRoute.Login ||
            currentRoute == VedaAhaarRoute.DoctorModule
        if (!onboardingState.isLoggedIn) {
            if (!routeIsPublic) {
                navController.navigate(VedaAhaarRoute.Welcome) {
                    popUpTo(0)
                    launchSingleTop = true
                }
            }
            return@LaunchedEffect
        }

        val allowedRoute = onboardingState.protectedRoute
        val routeIsAllowed = currentRoute == allowedRoute || currentRoute == VedaAhaarRoute.DoctorModule ||
            currentRoute == VedaAhaarRoute.ConsentPrivacy ||
            (onboardingState.consentCompleted && currentRoute == VedaAhaarRoute.PatientProfile) ||
            (onboardingState.step == OnboardingStep.Home && (
                currentRoute == VedaAhaarRoute.DoshaAssessment ||
                    currentRoute == VedaAhaarRoute.DoshaTestSelection ||
                    currentRoute == VedaAhaarRoute.VoiceAssessmentPlaceholder ||
                    currentRoute == VedaAhaarRoute.DoshaRetake ||
                    currentRoute == VedaAhaarRoute.Shopping ||
                    currentRoute == VedaAhaarRoute.DietAssessment ||
                    currentRoute == VedaAhaarRoute.YogaMeditation ||
                    currentRoute == VedaAhaarRoute.HealthReminder ||
                    currentRoute == VedaAhaarRoute.IngredientBook ||
                    currentRoute == VedaAhaarRoute.SymptomsAnalysis ||
                    currentRoute == VedaAhaarRoute.CommunityCare ||
                    currentRoute == VedaAhaarRoute.DoctorModule ||
                    currentRoute.startsWith(VedaAhaarRoute.UploadMedicalDocument) ||
                    currentRoute.startsWith(VedaAhaarRoute.MyMedicalDocuments)
                ))

        if (!routeIsAllowed) {
            navController.navigate(allowedRoute) {
                popUpTo(0)
                launchSingleTop = true
            }
        }
    }

    fun handleBack() {
        when (currentRoute) {
            VedaAhaarRoute.ConsentPrivacy -> {
                authViewModel.logout()
                onboardingState = onboardingController.signedOut()
                navController.navigate(VedaAhaarRoute.Login) {
                    popUpTo(0)
                    launchSingleTop = true
                }
            }

            VedaAhaarRoute.PatientProfile -> {
                navController.navigate(VedaAhaarRoute.ConsentPrivacy) {
                    popUpTo(0)
                    launchSingleTop = true
                }
            }

            else -> {
                if (!navController.popBackStack()) {
                    navController.navigate(VedaAhaarRoute.Welcome) {
                        popUpTo(0)
                        launchSingleTop = true
                    }
                }
            }
        }
    }

    val routesWithLocalBackButton = setOf(
        VedaAhaarRoute.Shopping,
        VedaAhaarRoute.DietAssessment,
        VedaAhaarRoute.SymptomsAnalysis,
        VedaAhaarRoute.DoshaAssessment,
        VedaAhaarRoute.DoshaTestSelection,
        VedaAhaarRoute.VoiceAssessmentPlaceholder,
        VedaAhaarRoute.DoshaRetake,
        VedaAhaarRoute.HealthReminder,
        VedaAhaarRoute.IngredientBook,
        VedaAhaarRoute.CommunityCare,
        VedaAhaarRoute.DoctorModule,
        VedaAhaarRoute.ConsentPrivacy,
        VedaAhaarRoute.UploadMedicalDocument,
        VedaAhaarRoute.MyMedicalDocuments
    )

    val isMainAppRoute = currentRoute != null &&
        currentRoute != VedaAhaarRoute.Loading &&
        currentRoute != VedaAhaarRoute.Welcome &&
        currentRoute != VedaAhaarRoute.Login &&
        currentRoute != VedaAhaarRoute.ConsentPrivacy &&
        currentRoute != VedaAhaarRoute.PatientProfile &&
        currentRoute != VedaAhaarRoute.DoshaAssessment &&
        currentRoute != VedaAhaarRoute.DoshaTestSelection &&
        currentRoute != VedaAhaarRoute.VoiceAssessmentPlaceholder &&
        currentRoute != VedaAhaarRoute.DoshaRetake &&
        currentRoute != VedaAhaarRoute.DietAssessment &&
        currentRoute != VedaAhaarRoute.SymptomsAnalysis

    val activeNavTab = if (isMedicalDocumentRoute) "Profile" else when (currentRoute) {
        VedaAhaarRoute.PatientDashboard -> dashboardTab
        VedaAhaarRoute.Shopping -> "Shopping"
        VedaAhaarRoute.YogaMeditation, VedaAhaarRoute.HealthReminder, VedaAhaarRoute.IngredientBook -> "Wellness"
        VedaAhaarRoute.CommunityCare -> "Consult"
        VedaAhaarRoute.MyMedicalDocuments, VedaAhaarRoute.UploadMedicalDocument -> "Profile"
        else -> dashboardTab
    }

    fun handleTabSelected(tab: String) {
        dashboardTab = tab
        if (currentRoute != VedaAhaarRoute.PatientDashboard) {
            navController.navigate(VedaAhaarRoute.PatientDashboard) {
                popUpTo(VedaAhaarRoute.PatientDashboard) {
                    saveState = true
                }
                launchSingleTop = true
                restoreState = true
            }
        }
    }

    val showGlobalBackButton = currentRoute != null &&
        !isMedicalDocumentRoute &&
        currentRoute != VedaAhaarRoute.Loading &&
        currentRoute != VedaAhaarRoute.Welcome &&
        currentRoute != VedaAhaarRoute.PatientDashboard &&
        currentRoute !in routesWithLocalBackButton

    val unavailableSession = authState as? AuthUiState.RestoreUnavailable
    if (unavailableSession != null) {
        SessionRestoreUnavailableScreen(unavailableSession.message, onRetry = {
            authViewModel.restoreSession(onAuthenticated = ::restoreAuthenticated,
                onUnauthenticated = { onboardingState = onboardingController.signedOut() })
        }, onSignIn = {
            authViewModel.dismissRestoreFailure()
            onboardingState = onboardingController.signedOut()
            navController.navigate(VedaAhaarRoute.Login) { popUpTo(0); launchSingleTop = true }
        })
        return
    }
    if (onboardingState.loading) {
        LoadingScreen()
        return
    }
    Box(modifier = modifier.fillMaxSize()) {
        NavHost(
            navController = navController,
            startDestination = VedaAhaarRoute.Loading,
            modifier = Modifier
                .fillMaxSize()
                // These screens own system insets; reserve the existing 76dp tab
                // bar so upload/results/history controls cannot sit beneath it.
                .padding(bottom = if (isMedicalDocumentRoute) 76.dp else 0.dp)
                .padding(top = if (showGlobalBackButton) 52.dp else 0.dp)
        ) {
            composable(route = VedaAhaarRoute.Loading) {
                LoadingScreen()
            }

            composable(
                route = VedaAhaarRoute.Welcome,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 280, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 360, easing = FastOutSlowInEasing)
                    )
            },
            exitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 360, easing = FastOutSlowInEasing)
                    )
            }
            ) {
                WelcomeScreen(
                    onStartAssessment = {
                        navController.navigate(VedaAhaarRoute.Login) {
                            launchSingleTop = true
                        }
                    },
                    onJoinAsPatient = {
                        navController.navigate(VedaAhaarRoute.Login) {
                            launchSingleTop = true
                        }
                    },
                    onJoinAsDoctor = {
                        navController.navigate(VedaAhaarRoute.DoctorModule) {
                            launchSingleTop = true
                        }
                    }
                )
            }
        composable(
            route = VedaAhaarRoute.DoctorModule,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 300, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 400, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            DoctorModuleRoute(onBack = { navController.popBackStack() })
        }

        composable(
            route = VedaAhaarRoute.Login,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 300, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 400, easing = FastOutSlowInEasing)
                    )
            },
            exitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 360, easing = FastOutSlowInEasing)
                    )
            },
            popEnterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 260, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 360, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            LoginScreen(
                onLogin = { identifier, password ->
                    authViewModel.login(identifier, password) {
                        restoreAuthenticated()
                    }
                },
                onCreateAccount = { identifier, password ->
                    authViewModel.register(identifier, password) {
                        restoreAuthenticated()
                    }
                },
                loading = authState is AuthUiState.Loading,
                errorMessage = (authState as? AuthUiState.Error)?.message,
                successMessage = if (authState is AuthUiState.AccountCreated) {
                    "Continue to sign in with these details or your existing account."
                } else {
                    null
                }
            )
        }

        composable(
            route = VedaAhaarRoute.ConsentPrivacy,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 420, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            val consentOwner = onboardingState.owner
            ConsentPrivacyScreen(
                onAgreeContinue = {
                    if (consentOwner != null && PatientSession.currentKey(application) == consentOwner && onboardingState.owner == consentOwner) {
                        navigateToAllowedRoute(persistAndUpdate(consentCompleted = true))
                    }
                },
                onDecline = {
                    authViewModel.logout()
                    onboardingState = onboardingController.signedOut()
                    navController.navigate(VedaAhaarRoute.Welcome) {
                        popUpTo(0)
                        launchSingleTop = true
                    }
                },
                onBack = {
                    authViewModel.logout()
                    onboardingState = onboardingController.signedOut()
                    navController.navigate(VedaAhaarRoute.Login) {
                        popUpTo(0)
                        launchSingleTop = true
                    }
                }
            )
        }

        composable(
            route = VedaAhaarRoute.PatientProfile,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 300, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 400, easing = FastOutSlowInEasing)
                    )
            },
            exitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 360, easing = FastOutSlowInEasing)
                    )
            },
            popEnterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 260, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 360, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            val profileOwner = onboardingState.owner
            val profileFactory = remember(application, profileOwner) {
                PatientProfileViewModel.Factory(PatientProfileRepository(
                    api = ApiClient.profileApi(application), accessTokenProvider = { tokenStore.getAccessToken() }, context = application))
            }
            val patientProfileViewModel: PatientProfileViewModel = viewModel(key = "patient-profile:$profileOwner", factory = profileFactory)
            PatientProfileScreen(
                viewModel = patientProfileViewModel,
                onSaveContinue = { fullName ->
                    if (profileOwner != null && PatientSession.currentKey(application) == profileOwner && onboardingState.owner == profileOwner) {
                        navigateToAllowedRoute(persistAndUpdate(profileCompleted = true, patientFullName = fullName))
                    }
                }
            )
        }

        assessmentMethodDestinations(navController, VedaAhaarRoute.DoshaAssessment)
        composable(
            route = VedaAhaarRoute.DoshaAssessment,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 420, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            SequentialDoshaTestScreen(
                onBack = { navController.popBackStack() },
                onVoiceAssessment = {
                    navController.navigate(VedaAhaarRoute.VoiceAssessmentPlaceholder) {
                        popUpTo(VedaAhaarRoute.DoshaAssessment) { inclusive = true }
                        launchSingleTop = true
                    }
                },
                onGeneratePersonalizedDiet = {
                    navController.navigate(VedaAhaarRoute.DietAssessment) {
                        launchSingleTop = true
                    }
                }
            )
        }
        composable(
            route = VedaAhaarRoute.PatientDashboard,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 420, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            PatientDashboardScreen(
                selectedTab = dashboardTab,
                onTabSelected = ::handleTabSelected,
                onShoppingClick = {
                    navController.navigate(VedaAhaarRoute.Shopping) {
                        launchSingleTop = true
                    }
                },
                onYogaMeditationClick = {
                    navController.navigate(VedaAhaarRoute.YogaMeditation) {
                        launchSingleTop = true
                    }
                },
                onHealthReminderClick = {
                    navController.navigate(VedaAhaarRoute.HealthReminder) {
                        launchSingleTop = true
                    }
                },
                onIngredientBookClick = {
                    navController.navigate(VedaAhaarRoute.IngredientBook) {
                        launchSingleTop = true
                    }
                },
                onCommunityCareClick = {
                    navController.navigate(VedaAhaarRoute.CommunityCare) {
                        launchSingleTop = true
                    }
                },
                onCareSignIn = {
                    logoutToWelcome()
                    navController.navigate(VedaAhaarRoute.Login) { popUpTo(0); launchSingleTop = true }
                },
                onRetakeDoshaClick = {
                    navController.navigate(VedaAhaarRoute.DoshaTestSelection) {
                        launchSingleTop = true
                    }
                },
                onDietPlanClick = {
                    navController.navigate(VedaAhaarRoute.DietAssessment) {
                        launchSingleTop = true
                    }
                },
                onSymptomsAnalysisClick = {
                    navController.navigate(VedaAhaarRoute.SymptomsAnalysis) {
                        launchSingleTop = true
                    }
                },
                onUploadDocumentClick = {
                    navController.navigate(VedaAhaarRoute.UploadMedicalDocument) {
                        launchSingleTop = true
                    }
                },
                onViewAllDocumentsClick = {
                    navController.navigate(VedaAhaarRoute.MyMedicalDocuments) {
                        launchSingleTop = true
                    }
                },
                onViewDocumentClick = { doc ->
                    navController.navigate("${VedaAhaarRoute.MyMedicalDocuments}?docId=${doc.id}") {
                        launchSingleTop = true
                    }
                },
                onLogout = ::logoutToWelcome
            )
        }

        composable(
            route = VedaAhaarRoute.UploadMedicalDocument,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 300, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 380, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            UploadMedicalDocumentScreen(
                onBack = { navController.popBackStack() },
                onOpenServerDocument = { id ->
                    navController.navigate("${VedaAhaarRoute.MyMedicalDocuments}?docId=$id") { launchSingleTop = true }
                },
                onNavigateToMyDocuments = {
                    navController.navigate(VedaAhaarRoute.MyMedicalDocuments) {
                        popUpTo(VedaAhaarRoute.UploadMedicalDocument) { inclusive = true }
                        launchSingleTop = true
                    }
                },
                onViewDocument = { doc ->
                    navController.navigate("${VedaAhaarRoute.MyMedicalDocuments}?docId=${doc.id}") {
                        popUpTo(VedaAhaarRoute.UploadMedicalDocument) { inclusive = true }
                        launchSingleTop = true
                    }
                }
            )
        }

        composable(
            route = "${VedaAhaarRoute.MyMedicalDocuments}?docId={docId}",
            arguments = listOf(
                navArgument("docId") {
                    type = NavType.StringType
                    nullable = true
                    defaultValue = null
                }
            ),
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 300, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 380, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) { backStackEntry ->
            val docId = backStackEntry.arguments?.getString("docId")
            MyMedicalDocumentsScreen(
                onBack = { navController.popBackStack() },
                onUploadClick = {
                    navController.navigate(VedaAhaarRoute.UploadMedicalDocument) {
                        launchSingleTop = true
                    }
                },
                initialViewDocId = docId
            )
        }

        composable(
            route = VedaAhaarRoute.MyMedicalDocuments,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 300, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 380, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            MyMedicalDocumentsScreen(
                onBack = { navController.popBackStack() },
                onUploadClick = {
                    navController.navigate(VedaAhaarRoute.UploadMedicalDocument) {
                        launchSingleTop = true
                    }
                }
            )
        }
        composable(
            route = VedaAhaarRoute.DietAssessment,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 300, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 400, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            val context = LocalContext.current
            val currentDosha = remember { DoshaResultStore.current(context)?.profileName ?: "Vata-Pitta" }
            DietAssessmentScreen(
                prakriti = currentDosha,
                onBack = { navController.popBackStack() },
                onEditPrakriti = {
                    navController.navigate(VedaAhaarRoute.DoshaAssessment) {
                        launchSingleTop = true
                    }
                },
                onTakeDoshaTest = {
                    navController.navigate(VedaAhaarRoute.DoshaAssessment) {
                        launchSingleTop = true
                    }
                }
            )
        }
        composable(
            route = VedaAhaarRoute.SymptomsAnalysis,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 300, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 400, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            SymptomsAnalysisModuleScreen(onBack = { navController.popBackStack() })
        }
        composable(
            route = VedaAhaarRoute.DoshaRetake,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 300, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 400, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            RetakeDoshaAssessmentRoute(
                onBackToDashboard = { navController.popBackStack() },
                onContinueToDashboard = {
                    navController.navigate(VedaAhaarRoute.PatientDashboard) {
                        popUpTo(VedaAhaarRoute.DoshaRetake) { inclusive = true }
                        launchSingleTop = true
                    }
                }
            )
        }
        composable(
            route = VedaAhaarRoute.YogaMeditation,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 260, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 360, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            YogaMeditationScreen(
                onBack = { navController.popBackStack() }
            )
        }
        composable(
            route = VedaAhaarRoute.HealthReminder,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 260, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 360, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            HealthReminderScreen(
                onBack = { navController.popBackStack() }
            )
        }
        composable(
            route = VedaAhaarRoute.IngredientBook,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 260, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 360, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            IngredientBookScreen(
                onBack = { navController.popBackStack() }
            )
        }
        composable(
            route = VedaAhaarRoute.CommunityCare,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 260, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 360, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            CommunityCareScreen(
                onBack = { navController.popBackStack() },
                onSignIn = {
                    // Reuse the existing logout boundary so a different login cannot
                    // inherit the previous patient's onboarding/name preferences.
                    logoutToWelcome()
                    navController.navigate(VedaAhaarRoute.Login) {
                        popUpTo(0)
                        launchSingleTop = true
                    }
                }
            )
        }
        composable(
            route = VedaAhaarRoute.Shopping,
            enterTransition = {
                fadeIn(animationSpec = tween(durationMillis = 260, easing = FastOutSlowInEasing)) +
                    slideIntoContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Left,
                        animationSpec = tween(durationMillis = 360, easing = FastOutSlowInEasing)
                    )
            },
            popExitTransition = {
                fadeOut(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)) +
                    slideOutOfContainer(
                        towards = AnimatedContentTransitionScope.SlideDirection.Right,
                        animationSpec = tween(durationMillis = 320, easing = FastOutSlowInEasing)
                    )
            }
        ) {
            ShoppingScreen(
                onBack = { navController.popBackStack() }
            )
        }
        }

        AnimatedVisibility(
            visible = showGlobalBackButton,
            modifier = Modifier
                .align(Alignment.TopStart)
                .statusBarsPadding()
                .padding(start = 16.dp, top = 12.dp)
                .zIndex(2f),
            enter = fadeIn(animationSpec = tween(durationMillis = 180, easing = FastOutSlowInEasing)),
            exit = fadeOut(animationSpec = tween(durationMillis = 120, easing = FastOutSlowInEasing))
        ) {
            BackButton(onClick = ::handleBack)
        }

        if (isMainAppRoute) {
            VedamritBottomNavigationBar(
                selectedLabel = activeNavTab,
                onTabSelected = ::handleTabSelected,
                modifier = Modifier.align(Alignment.BottomCenter)
            )
        }

    }
}

@Composable
private fun LoadingScreen() {
    Surface(modifier = Modifier.fillMaxSize(), color = Cream) {
        Box(modifier = Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            CircularProgressIndicator(color = ForestGreen)
        }
    }
}

