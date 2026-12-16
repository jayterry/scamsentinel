package com.example.smsagent

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import com.example.smsagent.data.UserProfileStore
import com.example.smsagent.ui.ChatScreen
import com.example.smsagent.ui.OnboardingScreen
import com.example.smsagent.ui.ProfileEditScreen
import com.example.smsagent.ui.theme.SmsagentTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            SmsagentTheme(darkTheme = isSystemInDarkTheme()) {
                val context = LocalContext.current
                var profile by remember { mutableStateOf(UserProfileStore.load(context)) }
                var showEditProfile by remember { mutableStateOf(false) }

                when {
                    !profile.onboardingCompleted -> {
                        OnboardingScreen(
                            onComplete = { profile = UserProfileStore.load(context) },
                            modifier = Modifier.fillMaxSize(),
                        )
                    }
                    showEditProfile -> {
                        ProfileEditScreen(
                            initial = profile,
                            onSaved = {
                                profile = it
                                showEditProfile = false
                            },
                            onBack = { showEditProfile = false },
                            modifier = Modifier.fillMaxSize(),
                        )
                    }
                    else -> {
                        ChatScreen(
                            userProfile = profile,
                            onEditProfile = { showEditProfile = true },
                            modifier = Modifier.fillMaxSize(),
                        )
                    }
                }
            }
        }
    }
}
