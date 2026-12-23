package dev.backloginfinito.app.ui

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.shared.resources.Res
import dev.backloginfinito.shared.resources.outfit_bold
import dev.backloginfinito.shared.resources.outfit_medium
import dev.backloginfinito.shared.resources.outfit_regular
import org.jetbrains.compose.resources.Font

/** Colores de un tema (todos oscuros, cada uno con su gama). */
data class ThemeColors(
  val key: String,
  val name: String,
  val background: Color,
  val surface: Color,
  val surfaceHigh: Color,
  val outline: Color,
  val accent: Color,
  /** Un color por pestaña: Carriles, Colección, Relleno, Buscar y Resumen. */
  val tabs: List<Color>,
)

val themes =
  listOf(
    ThemeColors("grafito", "Grafito", Color(0xFF0E1014), Color(0xFF15181E), Color(0xFF1C2029), Color(0xFF2A2F3A), Color(0xFF8EA6FF),
      listOf(Color(0xFFF2A65A), Color(0xFF8EA6FF), Color(0xFF5CC8A8), Color(0xFFE98AB0), Color(0xFFB79CFF))),
    ThemeColors("medianoche", "Medianoche", Color(0xFF0A0F1E), Color(0xFF111A2E), Color(0xFF19243F), Color(0xFF27355A), Color(0xFF6FA8FF),
      listOf(Color(0xFF6FA8FF), Color(0xFF9C9BFF), Color(0xFF5FD0E8), Color(0xFFC79CFF), Color(0xFF7FE0C8))),
    ThemeColors("violeta", "Violeta", Color(0xFF110C19), Color(0xFF1A1326), Color(0xFF251B36), Color(0xFF372A52), Color(0xFFC59CFF),
      listOf(Color(0xFFC59CFF), Color(0xFFF08FD0), Color(0xFF8FA0FF), Color(0xFFFFA6B8), Color(0xFF7FC8FF))),
    ThemeColors("bosque", "Bosque", Color(0xFF0A1411), Color(0xFF111E19), Color(0xFF182A23), Color(0xFF254037), Color(0xFF5CD6A8),
      listOf(Color(0xFF5CD6A8), Color(0xFFB2DB74), Color(0xFFE9CF6A), Color(0xFF74CFE0), Color(0xFFF2A97A))),
    ThemeColors("atardecer", "Atardecer", Color(0xFF16100C), Color(0xFF211712), Color(0xFF2D2019), Color(0xFF45322A), Color(0xFFFFB36B),
      listOf(Color(0xFFFFB36B), Color(0xFFFF8F7A), Color(0xFFF58FB5), Color(0xFFFFD66E), Color(0xFFD9A0F0))),
    ThemeColors("neon", "Neón", Color(0xFF110A1C), Color(0xFF1A102C), Color(0xFF25173D), Color(0xFF3B2560), Color(0xFFFF6AD5),
      listOf(Color(0xFFFF6AD5), Color(0xFF5CE1FF), Color(0xFFB98CFF), Color(0xFFFFE45C), Color(0xFF5CFFB0))),
    ThemeColors("oceano", "Océano", Color(0xFF071417), Color(0xFF0D1E23), Color(0xFF142A31), Color(0xFF1F424B), Color(0xFF4FD1E0),
      listOf(Color(0xFF4FD1E0), Color(0xFF6BAEFF), Color(0xFF6FE3B8), Color(0xFFA3B4FF), Color(0xFFC3EE9A))),
  )

object Palette {
  /** Tema actual: al cambiarlo se repinta toda la app. */
  var theme by androidx.compose.runtime.mutableStateOf(themes.first())

  /** Si hay imagen de fondo, las superficies dejan verla un poco. */
  var translucent by androidx.compose.runtime.mutableStateOf(false)

  val background: Color get() = theme.background
  val surface: Color get() = if (translucent) theme.surface.copy(alpha = 0.72f) else theme.surface
  /** Ventanas que suben desde abajo: siempre opacas, aunque haya imagen de fondo. */
  val sheet: Color get() = theme.surface
  val surfaceHigh: Color get() = theme.surfaceHigh
  val outline: Color get() = theme.outline

  /** Cada pestaña tiene su color, según el tema: lo llevan su icono, los filtros elegidos y los botones de esa pantalla. */
  var tab by androidx.compose.runtime.mutableStateOf(0)

  fun tabColor(index: Int): Color = theme.tabs[index.coerceIn(0, theme.tabs.lastIndex)]

  val pick: Color get() = tabColor(tab)

  /** Relleno suave para botones y píldoras: deja ver lo que hay detrás. */
  val glass: Color get() = lerp(Color.White, pick, 0.35f).copy(alpha = 0.17f)
  /** Fondo de los campos de búsqueda: casi opaco, para leerlos bien sobre la imagen. */
  val field: Color get() = theme.surfaceHigh.copy(alpha = 0.92f)
  val track: Color get() = Color.White.copy(alpha = 0.14f)
  val text = Color(0xFFF1F1EE)
  val textMuted = Color(0xFFBCC1CB)
  val textQuiet = Color(0xFFA6ACB8)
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

/** Outfit, la misma letra que Bramante. */
@Composable
private fun outfit() =
  FontFamily(
    Font(Res.font.outfit_regular, FontWeight.Normal),
    Font(Res.font.outfit_medium, FontWeight.Medium),
    Font(Res.font.outfit_medium, FontWeight.SemiBold),
    Font(Res.font.outfit_bold, FontWeight.Bold),
    Font(Res.font.outfit_bold, FontWeight.ExtraBold),
  )

private fun typography(f: FontFamily): Typography {
  val base = Typography()
  return Typography(
    displayLarge = base.displayLarge.copy(fontFamily = f),
    displayMedium = base.displayMedium.copy(fontFamily = f),
    displaySmall = base.displaySmall.copy(fontFamily = f),
    headlineLarge = TextStyle(fontFamily = f, fontSize = 32.sp, lineHeight = 36.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.4).sp),
    headlineMedium = base.headlineMedium.copy(fontFamily = f),
    headlineSmall = TextStyle(fontFamily = f, fontSize = 24.sp, lineHeight = 28.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.3).sp),
    titleLarge = TextStyle(fontFamily = f, fontSize = 20.sp, lineHeight = 25.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.2).sp),
    titleMedium = TextStyle(fontFamily = f, fontSize = 18.sp, lineHeight = 23.sp, fontWeight = FontWeight.Bold),
    titleSmall = TextStyle(fontFamily = f, fontSize = 15.5.sp, lineHeight = 19.sp, fontWeight = FontWeight.Medium),
    bodyLarge = TextStyle(fontFamily = f, fontSize = 15.5.sp, lineHeight = 21.sp),
    bodyMedium = TextStyle(fontFamily = f, fontSize = 14.sp, lineHeight = 21.sp),
    bodySmall = TextStyle(fontFamily = f, fontSize = 12.5.sp, lineHeight = 17.sp),
    labelLarge = TextStyle(fontFamily = f, fontSize = 14.sp, lineHeight = 19.sp, fontWeight = FontWeight.Medium),
    labelMedium = TextStyle(fontFamily = f, fontSize = 12.5.sp, lineHeight = 16.sp, fontWeight = FontWeight.Medium),
    labelSmall = TextStyle(fontFamily = f, fontSize = 11.5.sp, lineHeight = 15.sp, fontWeight = FontWeight.Medium),
  )
}

/** Formas más redondas: `small` es la de las píldoras (FilterChip). */
private val shapes =
  Shapes(
    extraSmall = RoundedCornerShape(14.dp),
    small = RoundedCornerShape(20.dp),
    medium = RoundedCornerShape(20.dp),
    large = RoundedCornerShape(24.dp),
    extraLarge = RoundedCornerShape(28.dp),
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
  val family = outfit()
  MaterialTheme(colorScheme = scheme, typography = androidx.compose.runtime.remember(family) { typography(family) }, shapes = shapes) {
    androidx.compose.runtime.CompositionLocalProvider(
      androidx.compose.material3.LocalContentColor provides Palette.text,
      content = content,
    )
  }
}
