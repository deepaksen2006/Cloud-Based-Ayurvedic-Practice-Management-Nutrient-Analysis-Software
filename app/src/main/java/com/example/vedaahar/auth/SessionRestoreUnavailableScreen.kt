package com.example.vedaahar.auth

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.example.vedaahar.ui.theme.Cream
import com.example.vedaahar.ui.theme.DarkForestGreen

@Composable
fun SessionRestoreUnavailableScreen(message: String, onRetry: () -> Unit, onSignIn: () -> Unit) {
    Surface(Modifier.fillMaxSize(), color = Cream) {
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding()
            .verticalScroll(rememberScrollState()).padding(24.dp), verticalArrangement = Arrangement.Center) {
            Text("Unable to connect", style = MaterialTheme.typography.headlineMedium,
                fontWeight = FontWeight.Bold, color = DarkForestGreen)
            Spacer(Modifier.height(16.dp))
            Text(message)
            Spacer(Modifier.height(12.dp))
            Text("Your saved assessments and voice answers are still on this device. Sign-in must be verified before continuing.")
            Spacer(Modifier.height(24.dp))
            Button(onClick = onRetry, modifier = Modifier.fillMaxWidth()) { Text("Retry connection") }
            TextButton(onClick = onSignIn, modifier = Modifier.fillMaxWidth()) { Text("Use sign-in screen") }
        }
    }
}
