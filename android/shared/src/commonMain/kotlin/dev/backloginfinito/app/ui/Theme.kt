package dev.backloginfinito.app.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/** Colores de un tema (todos oscuros, con su toque de color). */
data class ThemeColors(
  val key: String,
  val name: String,
  val background: Color,
  val surface: Color,
  val surfaceHigh: Color,
  val outline: Color,
  val accent: Color,
)

val themes =
  listOf(
    ThemeColors("grafito", "Grafito", Color(0xFF0E1014), Color(0xFF15181E), Color(0xFF1C2029), Color(0xFF2A2F3A), Color(0xFF8EA6FF)),
    ThemeColors("medianoche", "Medianoche", Color(0xFF0A0F1E), Color(0xFF111A2E), Color(0xFF19243F), Color(0xFF27355A), Color(0xFF6FA8FF)),
    ThemeColors("violeta", "Violeta", Color(0xFF110C19), Color(0xFF1A1326), Color(0xFF251B36), Color(0xFF372A52), Color(0xFFC59CFF)),
    ThemeColors("bosque", "Bosque", Color(0xFF0A1411), Color(0xFF111E19), Color(0xFF182A23), Color(0xFF254037), Color(0xFF5CD6A8)),
    ThemeColors("atardecer", "Atardecer", Color(0xFF16100C), Color(0xFF211712), Color(0xFF2D2019), Color(0xFF45322A), Color(0xFFFFB36B)),
    ThemeColors("neon", "Neón", Color(0xFF110A1C), Color(0xFF1A102C), Color(0xFF25173D), Color(0xFF3B2560), Color(0xFFFF6AD5)),
    ThemeColors("oceano", "Océano", Color(0xFF071417), Color(0xFF0D1E23), Color(0xFF142A31), Color(0xFF1F424B), Color(0xFF4FD1E0)),
  )

object Palette {
  /** Tema actual: al cambiarlo se repinta toda la app. */
  var theme by androidx.compose.runtime.mutableStateOf(themes.first())

  /** Si hay imagen de fondo, las superficies dejan verla un poco. */
  var translucent by androidx.compose.runtime.mutableStateOf(false)

  val background: Color get() = theme.background
  val surface: Color get() = if (translucent) theme.surface.copy(alpha = 0.86f) else theme.surface
  val surfaceHigh: Color get() = theme.surfaceHigh
  val outline: Color get() = theme.outline
  val text = Color(0xFFECEEF3)
  val textMuted = Color(0xFF9AA1AE)
  val textQuiet = Color(0xFF8A91A0)
  val accent: Color get() = theme.accent
  val warning = Color(0xFFF5C98A)
  val warningBg = Color(0xFF2A2113)
  val good = Color(0xFF5CC8A8)

  val lanes =
    listOf(
      Color(0xFF8EA6FF),
      Color(0xFFF2A65A),
      Color(0xFF5CC8A8),
      Color(0xFFE98AB0),
      Color(0xFFB79CFF),
      Color(0xFFE3CF6A),
      Color(0xFF7FD3E8),
      Color(0xFFF28B82),
    )

  fun parse(hex: String?, fallback: Color = accent): Color =
    hex?.trim()?.removePrefix("#")?.let { h ->
      when (h.length) {
        6 -> h.toLongOrNull(16)?.let { Color(0xFF000000 or it) }
        8 -> h.toLongOrNull(16)?.let { Color(it) }
        else -> null
      }
    } ?: fallback
}

private val type =
  Typography(
    headlineLarge = TextStyle(fontSize = 30.sp, fontWeight = FontWeight.ExtraBold, letterSpacing = (-0.5).sp),
    headlineSmall = TextStyle(fontSize = 22.sp, fontWeight = FontWeight.ExtraBold),
    titleMedium = TextStyle(fontSize = 16.sp, fontWeight = FontWeight.Bold),
    titleSmall = TextStyle(fontSize = 15.sp, fontWeight = FontWeight.Bold),
    bodyMedium = TextStyle(fontSize = 13.5.sp, lineHeight = 20.sp),
    bodySmall = TextStyle(fontSize = 12.sp, lineHeight = 16.sp),
    labelMedium = TextStyle(fontSize = 12.sp, fontWeight = FontWeight.SemiBold),
  )

@Composable
fun BacklogTheme(content: @Composable () -> Unit) {
  val t = Palette.theme
  val scheme =
    darkColorScheme(
      primary = t.accent,
      onPrimary = t.background,
      background = t.background,
      onBackground = Palette.text,
      surface = t.surface,
      onSurface = Palette.text,
      surfaceVariant = t.surfaceHigh,
      onSurfaceVariant = Palette.textMuted,
      surfaceContainer = t.surface,
      surfaceContainerHigh = t.surfaceHigh,
      surfaceContainerLow = t.surface,
      outline = t.outline,
      outlineVariant = t.outline,
      secondaryContainer = t.surfaceHigh,
      onSecondaryContainer = Palette.text,
    )
  // Con fondo de imagen las superficies son translúcidas y no coinciden con el esquema:
  // sin esto el texto caería en el color por defecto (negro).
  MaterialTheme(colorScheme = scheme, typography = type) {
    androidx.compose.runtime.CompositionLocalProvider(
      androidx.compose.material3.LocalContentColor provides Palette.text,
      content = content,
    )
  }
}
