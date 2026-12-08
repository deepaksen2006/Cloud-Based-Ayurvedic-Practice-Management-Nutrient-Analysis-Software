package com.example.vedaahar

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Box
import androidx.compose.ui.Modifier
import com.example.vedaahar.ui.theme.VedAaharTheme

class MainActivity : ComponentActivity() {
    override fun onResume() {
        super.onResume()
        com.example.vedaahar.network.SessionRevocations.kick(applicationContext)
    }
    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        setContent {
            VedAaharTheme {
                Column(Modifier.fillMaxSize()) {
                    com.example.vedaahar.auth.PendingSignOutNotice()
                    Box(Modifier.weight(1f)) {VedaAhaarNavHost(modifier = Modifier.fillMaxSize())}
                }
            }
        }
    }
}
