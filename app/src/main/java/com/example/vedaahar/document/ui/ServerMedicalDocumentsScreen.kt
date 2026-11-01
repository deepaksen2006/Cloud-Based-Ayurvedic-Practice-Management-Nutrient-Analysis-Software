package com.example.vedaahar.document.ui

import android.app.Application
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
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
fun MyMedicalDocumentsScreen(onBack: () -> Unit, onUploadClick: () -> Unit, initialViewDocId: String? = null) {
    var selected by rememberSaveable(initialViewDocId) { mutableStateOf(initialViewDocId) }
    if (selected != null) MedicalDocumentResultsScreen(selected!!, onBack = {
        if (initialViewDocId != null) onBack() else selected = null
    }) else ServerHistory(onBack, onUploadClick, { selected = it })
}

@Composable
private fun ServerHistory(onBack: () -> Unit, onUploadClick: () -> Unit, onOpen: (String) -> Unit) {
    val app = LocalContext.current.applicationContext as Application
    val model: MedicalDocumentHistoryViewModel = viewModel(factory = MedicalDocumentHistoryViewModel.factory(app))
    val state by model.state.collectAsState()
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    DisposableEffect(model, lifecycle) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_START) model.activate(true)
            if (event == Lifecycle.Event.ON_STOP) model.activate(false)
        }
        lifecycle.addObserver(observer); model.activate(lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED))
        onDispose { lifecycle.removeObserver(observer); model.activate(false) }
    }
    BackHandler(onBack = onBack)
    Surface(Modifier.fillMaxSize(), color = Cream) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().padding(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            TextButton(onClick = onBack) { Text("Back") }
            Text("My Medical Documents", fontSize = 25.sp, fontWeight = FontWeight.Bold, color = DarkForestGreen)
            Text("Private documents for your signed-in patient account.", color = MutedCharcoal)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Button(onClick = onUploadClick) { Text("Upload document") }
                OutlinedButton(onClick = model::refresh, enabled = !state.sessionChanged) { Text("Refresh") }
            }
            if (state.loading) LinearProgressIndicator(Modifier.fillMaxWidth())
            state.error?.let { Text(it, color = MutedCharcoal) }
            if (!state.loading && state.error == null && state.documents.isEmpty()) Text("No server documents yet.")
            LazyColumn(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                items(state.documents, key = { it.id }) { document ->
                    Card(Modifier.fillMaxWidth().clickable { onOpen(document.id) }, colors = CardDefaults.cardColors(containerColor = PureWhite)) {
                        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                            Text(document.file.name, fontWeight = FontWeight.Bold, color = DarkForestGreen)
                            Text("Uploaded: ${document.uploadedAt?.take(10) ?: "Date unavailable"}")
                            Text("Status: ${document.status.replace('_', ' ')}")
                            Text("Tap for OCR results", color = ForestGreen)
                        }
                    }
                }
                if (state.nextOffset != null) item { OutlinedButton(onClick = model::more) { Text("Load more") } }
            }
        }
    }
}
