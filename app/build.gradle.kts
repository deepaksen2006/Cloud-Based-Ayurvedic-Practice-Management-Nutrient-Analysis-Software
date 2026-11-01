import java.util.Properties
import java.net.URI

plugins {
    id("com.android.application")
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
}

val localProperties = Properties().apply {
    val localPropertiesFile = rootProject.file("local.properties")
    if (localPropertiesFile.isFile) {
        localPropertiesFile.inputStream().use(::load)
    }
}

// Client keys are extractable from an APK. Use a dedicated, restricted Android key,
// never the backend geocoding key. No credential fallback in versioned source.
val mapTilerApiKey = providers.environmentVariable("MAPTILER_ANDROID_API_KEY")
    .orElse(providers.provider { localProperties.getProperty("mapTilerApiKey", "") })
    .get().trim()
require(mapTilerApiKey.isEmpty() || mapTilerApiKey.matches(Regex("[A-Za-z0-9_-]+"))) {
    "MapTiler Android key must contain only letters, digits, underscore or hyphen."
}

val developmentApiBaseUrl = providers.gradleProperty("agenticApiBaseUrl")
    .orElse(providers.provider { localProperties.getProperty("agenticApiBaseUrl") })
    .orElse("http://10.0.2.2:8000/")
    .get()
// Optional local debug socket address; retains API origin/patient partitions.
val developmentApiConnectHost = providers.gradleProperty("agenticApiConnectHost")
    .orElse(providers.provider { localProperties.getProperty("agenticApiConnectHost", "") })
    .get().trim()
require(developmentApiConnectHost.isEmpty() || developmentApiConnectHost.matches(Regex("[0-9.]+"))) {
    "agenticApiConnectHost must be a private IPv4 literal."
}
val releaseApiBaseUrl = providers.gradleProperty("agenticReleaseApiBaseUrl")
    .orElse(providers.provider { localProperties.getProperty("agenticReleaseApiBaseUrl") })
    .orElse("")
    .get()
val hospitalDiscoveryApiBaseUrl = providers.gradleProperty("hospitalDiscoveryApiBaseUrl").orElse(developmentApiBaseUrl).get()

// Owner-supplied candidates are opt-in local debug assets, never public API images.
val localHospitalPhotoPreview = providers.gradleProperty("localHospitalPhotoPreview").orElse("false").get().toBooleanStrict()
val candidatePhotoAssets = layout.buildDirectory.dir("generated/localHospitalPhotoPreviewAssets")
val copyCandidatePhotoAssets = tasks.register<Sync>("copyCandidatePhotoAssets") {
    from(rootProject.file("backend/hospital_images/udaipur")) {
        include("node_6734493685.jpg", "node_7686699318.jpg")
        into("hospital-candidates")
    }
    into(candidatePhotoAssets)
    doFirst {
        for (name in listOf("node_6734493685.jpg", "node_7686699318.jpg")) {
            require(rootProject.file("backend/hospital_images/udaipur/$name").isFile) {
                "Local hospital photo preview requires both owner-supplied candidate files."
            }
        }
    }
}
if (localHospitalPhotoPreview) {
    tasks.matching { it.name == "preDebugBuild" }.configureEach { dependsOn(copyCandidatePhotoAssets) }
}

// A separate UID prevents integration tests from accessing the owner's session.
val bookingIsolationMarker = providers.gradleProperty("bookingIsolationMarker").orElse("").get()
// Device voice tests use a separate UID; never replace the owner's installed app.
val voiceUiTest = providers.gradleProperty("voiceUiTest").orElse("false").get().toBooleanStrict()
val stabilizationUiTest = providers.gradleProperty("stabilizationUiTest").orElse("false").get().toBooleanStrict()
val medicalUploadUiTest = providers.gradleProperty("medicalUploadUiTest").orElse("false").get().toBooleanStrict()
require(!medicalUploadUiTest || (!voiceUiTest && !stabilizationUiTest && bookingIsolationMarker.isEmpty())) { "Choose one isolated test build." }
require(!stabilizationUiTest || (!voiceUiTest && bookingIsolationMarker.isEmpty())) { "Choose one isolated test build." }
require(!voiceUiTest || bookingIsolationMarker.isEmpty()) { "Choose one isolated test build." }
require(bookingIsolationMarker.isEmpty() || bookingIsolationMarker.matches(Regex("[a-f0-9]{32}")))
if (bookingIsolationMarker.isNotEmpty()) {
    val isolatedUri = URI(developmentApiBaseUrl)
    require(isolatedUri.host == "127.0.0.1" && isolatedUri.scheme == "http" && isolatedUri.port in 1024..65535 && isolatedUri.port != 8000)
}
val isolationAssetsDirectory = layout.buildDirectory.dir("generated/bookingIsolationAssets")
val writeBookingIsolationAsset = tasks.register("writeBookingIsolationAsset") {
    inputs.property("marker", bookingIsolationMarker)
    inputs.property("base", developmentApiBaseUrl)
    outputs.dir(isolationAssetsDirectory)
    doLast {
        val directory = isolationAssetsDirectory.get().asFile.apply { mkdirs() }
        directory.resolve("booking-isolation.json").writeText(
            """{"marker":"$bookingIsolationMarker","base":"$developmentApiBaseUrl"}"""
        )
    }
}
tasks.matching { it.name == "preDebugBuild" }.configureEach { dependsOn(writeBookingIsolationAsset) }

fun validateApiBaseUrl(value: String, property: String, httpsOnly: Boolean) {
    val uri = runCatching { URI(value) }.getOrNull()
    require(uri != null && !uri.host.isNullOrBlank() &&
        uri.scheme in (if (httpsOnly) setOf("https") else setOf("http", "https")) &&
        uri.rawUserInfo == null && uri.rawQuery == null && uri.rawFragment == null &&
        value.endsWith("/")) {
        "$property must be an absolute ${if (httpsOnly) "HTTPS" else "HTTP(S)"} URL ending in /, without credentials, query, or fragment."
    }
}

validateApiBaseUrl(developmentApiBaseUrl, "agenticApiBaseUrl", httpsOnly = false)
validateApiBaseUrl(hospitalDiscoveryApiBaseUrl, "hospitalDiscoveryApiBaseUrl", httpsOnly = false)
val validateReleaseApiBaseUrl = tasks.register("validateReleaseApiBaseUrl") {
    doLast { validateApiBaseUrl(releaseApiBaseUrl, "agenticReleaseApiBaseUrl", httpsOnly = true) }
}
tasks.matching { it.name == "preReleaseBuild" }.configureEach {
    dependsOn(validateReleaseApiBaseUrl)
    doFirst { require(bookingIsolationMarker.isEmpty() && !stabilizationUiTest && !voiceUiTest && !medicalUploadUiTest) { "Isolation builds are debug only." } }
}

android {
    sourceSets.getByName("debug").assets.srcDir(isolationAssetsDirectory)
    if (localHospitalPhotoPreview) sourceSets.getByName("debug").assets.srcDir(candidatePhotoAssets)
    namespace = "com.example.vedaahar"
    compileSdk {
        version = release(36)
    }

    defaultConfig {
        applicationId = "com.vedamrit"
        minSdk = 24
        targetSdk = 36
        versionCode = 1
        versionName = "1.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        buildConfigField("String", "MAPTILER_API_KEY", "\"$mapTilerApiKey\"")
        manifestPlaceholders["appDisplayName"] = "@string/app_name"
    }

    buildTypes {
        debug {
            buildConfigField("String", "DEBUG_API_CONNECT_HOST", "\"$developmentApiConnectHost\"")
            buildConfigField("boolean", "LOCAL_HOSPITAL_PHOTO_PREVIEW", localHospitalPhotoPreview.toString())
            buildConfigField("String", "HOSPITAL_DISCOVERY_API_BASE_URL", "\"$hospitalDiscoveryApiBaseUrl\"")
            if (bookingIsolationMarker.isNotEmpty()) {
                applicationIdSuffix = ".bookingtest"
                manifestPlaceholders["appDisplayName"] = "VedAmrit Booking Test"
            }
            if (voiceUiTest) {
                applicationIdSuffix = ".voicetest"
                manifestPlaceholders["appDisplayName"] = "VedAmrit Voice Test"
            }
            if (stabilizationUiTest) {
                applicationIdSuffix = ".stabilizationtest"
                manifestPlaceholders["appDisplayName"] = "VedAmrit Stabilization Test"
            }
            if (medicalUploadUiTest) {
                applicationIdSuffix = ".medicaluploadtest"
                manifestPlaceholders["appDisplayName"] = "VedAmrit Document Test"
            }
            buildConfigField("String", "BOOKING_ISOLATION_MARKER", "\"$bookingIsolationMarker\"")
            buildConfigField("boolean", "AGENTIC_DRAFT_PREVIEW", "true")
            buildConfigField("String", "AGENTIC_API_BASE_URL", "\"$developmentApiBaseUrl\"")
        }

        release {
            buildConfigField("String", "DEBUG_API_CONNECT_HOST", "\"\"")
            buildConfigField("boolean", "LOCAL_HOSPITAL_PHOTO_PREVIEW", "false")
            buildConfigField("String", "HOSPITAL_DISCOVERY_API_BASE_URL", "\"$releaseApiBaseUrl\"")
            buildConfigField("String", "BOOKING_ISOLATION_MARKER", "\"\"")
            buildConfigField("boolean", "AGENTIC_DRAFT_PREVIEW", "false")
            buildConfigField("String", "AGENTIC_API_BASE_URL", "\"$releaseApiBaseUrl\"")
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_11
        targetCompatibility = JavaVersion.VERSION_11
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_11)
    }
}

dependencies {
    implementation(libs.coil.compose)
    implementation("org.maplibre.gl:android-sdk:13.7.1")
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.security.crypto)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.navigation.compose)
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.retrofit)
    implementation(libs.retrofit.converter.gson)
    implementation(libs.okhttp)
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.compose.material3)
    testImplementation(libs.junit)
    testImplementation(libs.kotlinx.coroutines.test)
    testImplementation(libs.okhttp.mockwebserver)
    testImplementation(libs.json)
    androidTestImplementation(libs.androidx.junit)
    androidTestImplementation(libs.androidx.espresso.core)
    androidTestImplementation(libs.okhttp.mockwebserver)
    androidTestImplementation(platform(libs.androidx.compose.bom))
    androidTestImplementation(libs.androidx.compose.ui.test.junit4)
    debugImplementation(libs.androidx.compose.ui.tooling)
    debugImplementation(libs.androidx.compose.ui.test.manifest)
}
