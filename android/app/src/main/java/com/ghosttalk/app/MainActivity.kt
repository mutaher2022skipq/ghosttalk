package com.ghosttalk.app

import android.Manifest
import android.content.pm.PackageManager
import android.os.Bundle
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.core.content.ContextCompat
import com.ghosttalk.app.ui.theme.GhostTalkTheme

class MainActivity : ComponentActivity() {

    private val viewModel: GhostTalkViewModel by viewModels()

    private val requestPermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        if (granted) {
            // If the user came from a pending action, retry it
            viewModel.onMicPermissionResult(granted = true)
        } else {
            Toast.makeText(
                this,
                "Microphone permission is required for acoustic communication.",
                Toast.LENGTH_LONG
            ).show()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        // Give the ViewModel a way to request mic permission from the Activity
        viewModel.onRequestMicPermission = {
            requestPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
        }

        // Request microphone permission up-front if not already granted
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO)
            != PackageManager.PERMISSION_GRANTED) {
            requestPermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
        }

        setContent {
            GhostTalkTheme {
                GhostTalkApp(viewModel = viewModel)
            }
        }
    }
}
