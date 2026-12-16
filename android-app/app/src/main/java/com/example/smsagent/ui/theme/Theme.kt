package com.example.smsagent.ui.theme

import android.os.Build
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

private val GeminiDarkScheme = darkColorScheme(
    primary = GeminiPrimary,
    onPrimary = Color(0xFF062E6F),
    primaryContainer = GeminiUserBubble,
    onPrimaryContainer = GeminiOnBackground,
    secondary = GeminiPrimaryDim,
    background = GeminiBackground,
    onBackground = GeminiOnBackground,
    surface = GeminiSurface,
    onSurface = GeminiOnBackground,
    surfaceVariant = GeminiSurfaceHigh,
    onSurfaceVariant = GeminiOnSurfaceVariant,
    outline = GeminiOutline,
    surfaceContainerHigh = GeminiSurfaceBright,
    errorContainer = GeminiErrorContainer,
    onErrorContainer = Color(0xFFFFDAD6),
)

private val GeminiLightScheme = lightColorScheme(
    primary = GeminiPrimaryLight,
    onPrimary = Color.White,
    primaryContainer = GeminiUserBubbleLight,
    onPrimaryContainer = Color(0xFF041E49),
    background = GeminiBackgroundLight,
    onBackground = GeminiOnBackgroundLight,
    surface = GeminiSurfaceLight,
    onSurface = GeminiOnBackgroundLight,
    surfaceVariant = GeminiSurfaceHighLight,
    onSurfaceVariant = Color(0xFF444746),
    outline = Color(0xFFC7C7C7),
    surfaceContainerHigh = Color.White,
)

private val GeminiShapes = Shapes(
    extraSmall = RoundedCornerShape(12.dp),
    small = RoundedCornerShape(16.dp),
    medium = RoundedCornerShape(20.dp),
    large = RoundedCornerShape(24.dp),
    extraLarge = RoundedCornerShape(28.dp),
)

@Composable
fun SmsagentTheme(
    darkTheme: Boolean = isSystemInDarkTheme(),
    content: @Composable () -> Unit,
) {
    val scheme = if (darkTheme) GeminiDarkScheme else GeminiLightScheme
    MaterialTheme(
        colorScheme = scheme,
        typography = Typography,
        shapes = GeminiShapes,
        content = content,
    )
}
