package com.example.vedaahar.voice

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.Settings
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.*
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.viewmodel.compose.viewModel
import com.example.vedaahar.network.ApiClient
import com.example.vedaahar.network.AuthTokenStore
import com.example.vedaahar.network.PatientSession
import com.example.vedaahar.assessment.AssessmentMethodGlyph
import com.example.vedaahar.ui.theme.DarkForestGreen
import com.example.vedaahar.ui.theme.ForestGreen

@Composable
fun VoiceAssessmentScreen(onBack: () -> Unit, onTextAssessment: () -> Unit, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val app = context.applicationContext
    val owner = remember { PatientSession.currentKey(app) }
    val factory = remember(app, owner) { object : ViewModelProvider.Factory {
        @Suppress("UNCHECKED_CAST")
        override fun <T : ViewModel> create(modelClass: Class<T>): T = VoiceAssessmentViewModel(
            VoiceGatewayRepository(ApiClient.voiceApi(app, owner), owner) { PatientSession.currentKey(app) },
            AndroidVoiceRecorder(), AndroidVoicePlayer(), AndroidVoiceProgress(app, owner)) as T
    } }
    val model: VoiceAssessmentViewModel = viewModel(factory = factory)
    val state by model.state.collectAsState()
    val lifecycle = LocalLifecycleOwner.current
    val legacyVoice = LocalVoiceAssistantController.current
    DisposableEffect(model, app, lifecycle) {
        model.activate()
        model.observeSession(AuthTokenStore(app).observeChanges(model::sessionChanged))
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_STOP) model.leave()
            if (event == Lifecycle.Event.ON_RESUME) model.activate()
        }
        lifecycle.lifecycle.addObserver(observer)
        onDispose { lifecycle.lifecycle.removeObserver(observer); model.leave() }
    }
    fun back() { model.leave(); onBack() }
    fun text() { model.leave(); onTextAssessment() }
    BackHandler(onBack = ::back)
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        val activity = context.activity()
        val blocked = !granted && activity != null && !ActivityCompat.shouldShowRequestPermissionRationale(activity, Manifest.permission.RECORD_AUDIO)
        model.permissionResult(granted, blocked)
    }
    VoiceAssessmentContent(state, ::back, ::text,
        onMicrophone = {
            legacyVoice?.stopSpeaking()
            val allowed = ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
            if (model.microphone(allowed)) permission.launch(Manifest.permission.RECORD_AUDIO)
        }, onConfirm = model::confirm, onRetry = model::retry, onTypeInstead = model::typeInstead,
        onSelect = model::select, onLanguage = model::language,
        onPlay = { legacyVoice?.stopSpeaking(); model.playQuestion() },
        onSettings = { context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:${context.packageName}"))) }, modifier = modifier)
}

private fun Context.activity(): Activity? = when (this) { is Activity -> this; is ContextWrapper -> baseContext.activity(); else -> null }

/** Stateless surface for accessibility/device tests; no fake capture is shown as real. */
@Composable
fun VoiceAssessmentContent(state: VoiceAssessmentState, onBack: () -> Unit, onTextAssessment: () -> Unit,
    onMicrophone: () -> Unit, onConfirm: () -> Unit, onRetry: () -> Unit, onTypeInstead: () -> Unit,
    onSelect: (String) -> Unit, onLanguage: (String) -> Unit, onPlay: () -> Unit,
    onSettings: () -> Unit = {}, modifier: Modifier = Modifier) {
    val q = state.question
    val displayed = state.displayedQuestion
    Column(modifier.fillMaxSize().background(MaterialTheme.colorScheme.background)
        .windowInsetsPadding(WindowInsets.safeDrawing).verticalScroll(rememberScrollState())
        .padding(horizontal = 20.dp, vertical = 12.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back to assessment selection") }
            Text("Voice Based Assessment", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold,
                color = DarkForestGreen, modifier = Modifier.semantics { heading() })
        }
        Text("${state.progress.answered} of 53 answers confirmed", modifier = Modifier.testTag("voice-progress"))
        LinearProgressIndicator(progress = { state.progress.answered / 53f }, modifier = Modifier.fillMaxWidth())
        if (!state.sessionReady) Text("Sign in to continue with this patient's assessment.", color = MaterialTheme.colorScheme.error)
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            FilterChip(selected = state.locale == "en", onClick = { onLanguage("en") }, label = { Text("English input") })
            FilterChip(selected = state.locale == "hi", onClick = { onLanguage("hi") }, label = { Text("Hindi input") })
        }
        if (state.locale == "en") Text("Questions, options and playback are in English.", style = MaterialTheme.typography.bodySmall)
        else if (state.hindiPresentation == null) Text("Hindi translations are unavailable; English reference shown. Hindi speech input remains supported.", style = MaterialTheme.typography.bodySmall)
        else if (state.hindiPresentation.preview) Text("हिन्दी अनुवाद का परीक्षण — मानव समीक्षा बाकी है। Hindi translation preview — not human-reviewed.",
            color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall, modifier = Modifier.testTag("voice-translation-preview"))
        if (q == null) {
            Text("Assessment complete", style = MaterialTheme.typography.headlineSmall)
            Text("Your confirmed answers were scored with the existing assessment engines.")
            Button(onClick = onTextAssessment, modifier = Modifier.fillMaxWidth()) { Text("View assessment results") }
        } else {
            Text("${q.component.replaceFirstChar { it.uppercase() }} · Question ${NativeVoiceQuestions.all.indexOf(q) + 1} of 53", color = ForestGreen)
            Text(requireNotNull(displayed).prompt, style = MaterialTheme.typography.headlineSmall, modifier = Modifier.semantics { heading() }.testTag("voice-question"))
            OutlinedButton(onClick = onPlay, enabled = state.playbackAvailable && state.sessionReady && !state.busy) {
                Text(if (state.locale == "hi") "हिन्दी प्रश्न सुनें · Play Hindi question" else "Play English question")
            }
            displayed.options.forEachIndexed { i, option ->
                val selected = state.candidate == option.id
                Card(onClick = { onSelect(option.id) }, enabled = state.stage == VoiceStage.TYPING && state.sessionReady,
                    shape = RoundedCornerShape(16.dp), colors = CardDefaults.cardColors(
                        containerColor = if (selected) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceVariant,
                        disabledContainerColor = if (selected) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceVariant,
                        disabledContentColor = MaterialTheme.colorScheme.onSurface),
                    modifier = Modifier.fillMaxWidth().testTag("voice-option-${option.id}")) {
                    Row(Modifier.padding(16.dp), verticalAlignment = Alignment.CenterVertically) {
                        if (state.stage == VoiceStage.TYPING) RadioButton(selected, onClick = { onSelect(option.id) }, enabled = state.sessionReady)
                        Text("${i + 1}. ${option.label}")
                    }
                }
            }
            if (state.stage in setOf(VoiceStage.PROCESSING, VoiceStage.PLAYING, VoiceStage.PERMISSION, VoiceStage.LOADING_LANGUAGE)) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    CircularProgressIndicator(Modifier.size(24.dp))
                    Text(when (state.stage) {
                        VoiceStage.PLAYING -> "Loading or playing question audio…"
                        VoiceStage.PERMISSION -> "Waiting for microphone permission…"
                        VoiceStage.LOADING_LANGUAGE -> "हिन्दी प्रश्न लोड हो रहे हैं…"
                        else -> "Transcribing and checking your answer…"
                    })
                }
            }
            if (state.stage == VoiceStage.RECORDING) Text("Recording on this device. Stop when finished; maximum 15 seconds.", modifier = Modifier.testTag("voice-recording"))
            Button(onClick = onMicrophone, enabled = state.sessionReady && (!state.busy || state.stage == VoiceStage.RECORDING),
                modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp).testTag("voice-microphone"), shape = RoundedCornerShape(20.dp)) {
                AssessmentMethodGlyph(true, MaterialTheme.colorScheme.onPrimary, Modifier.size(24.dp))
                Spacer(Modifier.width(10.dp))
                Text(if (state.stage == VoiceStage.RECORDING) "Stop recording" else "Record answer")
            }
            if (state.transcript.isNotBlank()) {
                Text("Recognized transcript", fontWeight = FontWeight.Bold)
                Text(state.transcript, modifier = Modifier.testTag("voice-transcript"))
            }
            state.candidate?.let { id ->
                displayed.options.firstOrNull { it.id == id }?.let { Text("Confirm this answer: ${it.label}", fontWeight = FontWeight.Bold) }
            }
            Button(onClick = onConfirm, enabled = state.sessionReady && state.candidate != null && state.candidateQuestion == q.key &&
                q.options.any { it.id == state.candidate } &&
                state.stage in setOf(VoiceStage.REVIEW, VoiceStage.TYPING), modifier = Modifier.fillMaxWidth().testTag("voice-confirm")) {
                Text("Confirm answer")
            }
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                OutlinedButton(onClick = onRetry) { Text("Retry") }
                OutlinedButton(onClick = onTypeInstead) { Text("Type Instead") }
            }
        }
        state.message?.let { Text(it, color = MaterialTheme.colorScheme.error, modifier = Modifier.testTag("voice-message")) }
        if (state.permissionBlocked) TextButton(onClick = onSettings) { Text("Open microphone settings") }
        OutlinedButton(onClick = onTextAssessment, modifier = Modifier.fillMaxWidth()) { Text("Continue in text assessment") }
        TextButton(onClick = onBack) { Text("Back to assessment selection") }
        Spacer(Modifier.height(20.dp))
    }
}
