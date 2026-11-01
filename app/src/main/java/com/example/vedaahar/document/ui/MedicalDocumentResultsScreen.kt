package com.example.vedaahar.document.ui

import android.app.Application
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.Image
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.viewmodel.compose.viewModel
import com.example.vedaahar.document.upload.*
import com.example.vedaahar.ui.theme.*

@Composable
fun MedicalDocumentResultsScreen(documentId: String, onBack: () -> Unit,
    model: MedicalDocumentResultsViewModel? = null) {
    val app = LocalContext.current.applicationContext as Application
    val results = model ?: viewModel<MedicalDocumentResultsViewModel>(key = "ocr-results-$documentId",
        factory = MedicalDocumentResultsViewModel.factory(app, documentId))
    val state by results.state.collectAsState()
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    DisposableEffect(results, lifecycle) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_START) results.activate(true)
            if (event == Lifecycle.Event.ON_STOP) results.activate(false)
        }
        lifecycle.addObserver(observer); results.activate(lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED))
        onDispose { lifecycle.removeObserver(observer); results.activate(false) }
    }
    BackHandler(onBack = onBack)
    Surface(Modifier.fillMaxSize(), color = Cream) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().padding(18.dp)) {
            TextButton(onClick = onBack) { Text("Back") }
            Text("Medical document results", fontSize = 25.sp, fontWeight = FontWeight.Bold, color = DarkForestGreen)
            Spacer(Modifier.height(12.dp))
            Column(Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(14.dp)) {
                Card(colors = CardDefaults.cardColors(containerColor = LightSage)) {
                    Text("OCR Extracted — Not Medically Verified", Modifier.padding(16.dp), fontWeight = FontWeight.Bold, color = DarkForestGreen)
                }
                if (state.loading) CircularProgressIndicator()
                state.error?.let { Text(it, color = MutedCharcoal) }
                state.document?.let { document ->
                    Text(document.file.name, fontWeight = FontWeight.Bold, fontSize = 20.sp)
                    Text("Status: ${document.status.replace('_', ' ')}", color = DarkForestGreen)
                    OutlinedButton(onClick = results::openOriginal, enabled = !state.originalLoading) { Text("View original") }
                    if (state.originalLoading) LinearProgressIndicator(Modifier.fillMaxWidth())
                    state.original?.let { original ->
                        original.bitmap?.let { Image(it.asImageBitmap(), "Authenticated original preview", Modifier.fillMaxWidth().height(260.dp), contentScale = ContentScale.Fit) }
                        Text(original.label)
                    }
                    if (document.status in setOf("queued", "processing")) Text("Your original is stored. Extraction is still pending.")
                    if (document.status == "failed") Text("Extraction failed. Your original remains stored unless deleted.")
                    if (document.status == "no_readable_text") Text("No readable text was extracted. A clearer copy may help.")
                    val display = remember(document) { ocrDisplay(document) }
                    if (display.fields.isNotEmpty()) {
                        Text("Extracted details", fontWeight = FontWeight.Bold, fontSize = 19.sp)
                        display.fields.forEach { (label, value) -> Text("$label: $value") }
                    }
                    if (display.labs.isNotEmpty()) {
                        Text("Lab results — source values", fontWeight = FontWeight.Bold, fontSize = 19.sp)
                        display.labs.forEach { values -> Card(Modifier.fillMaxWidth()) {
                            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                                values.forEach { (label, value) -> Text("$label: $value") }
                            }
                        } }
                        Text("Shows up to 100 returned lab rows. Values and units are not inferred.", fontSize = 12.sp)
                    }
                    if (display.warnings.isNotEmpty()) {
                        Text("OCR warnings", fontWeight = FontWeight.Bold, fontSize = 19.sp)
                        display.warnings.forEach { Text("• $it") }
                    }
                    display.sections.forEach { (label, value) ->
                        Text(label, fontWeight = FontWeight.Bold)
                        Text(value)
                    }
                    Text("Extracted medical text", fontWeight = FontWeight.Bold, fontSize = 19.sp)
                    if (display.rawText.isBlank()) Text("No extracted text is available yet.")
                    else {
                        Text(display.rawText.take(24000))
                        if (display.rawText.length > 24000) Text("Showing the first 24,000 characters of extracted text.", fontSize = 12.sp)
                    }
                }
                if (!state.sessionChanged) OutlinedButton(onClick = results::refresh) { Text("Refresh status") }
                Spacer(Modifier.height(20.dp))
            }
        }
    }
}
