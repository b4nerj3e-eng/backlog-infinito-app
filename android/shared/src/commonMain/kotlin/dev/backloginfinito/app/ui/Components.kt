package dev.backloginfinito.app.ui

import androidx.compose.foundation.interaction.collectIsHoveredAsState
import androidx.compose.runtime.remember
import androidx.compose.runtime.getValue
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.foundation.hoverable
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil3.compose.SubcomposeAsyncImage
import kotlin.math.abs
import kotlin.math.roundToLong

private val shortMonths = listOf("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")

/** (año, mes, día) de una fecha ISO "2026-12-16...". */
private fun parseIso(iso: String?): Triple<Int, Int, Int>? {
  if (iso == null || iso.length < 10) return null
  val y = iso.substring(0, 4).toIntOrNull() ?: return null
  val m = iso.substring(5, 7).toIntOrNull()?.takeIf { it in 1..12 } ?: return null
  val d = iso.substring(8, 10).toIntOrNull() ?: return null
  return Triple(y, m, d)
}

/** Días desde 1970-01-01 de una fecha ISO (para dibujar líneas de tiempo). */
fun epochDay(iso: String?): Long? {
  val (y0, m, d) = parseIso(iso) ?: return null
  val y = if (m <= 2) y0 - 1 else y0
  val era = (if (y >= 0) y else y - 399) / 400
  val yoe = y - era * 400
  val doy = (153 * (m + (if (m > 2) -3 else 9)) + 2) / 5 + d - 1
  val doe = yoe * 365 + yoe / 4 - yoe / 100 + doy
  return era * 146097L + doe - 719468L
}

fun shortMonth(month: Int): String = shortMonths[(month - 1).coerceIn(0, 11)]

fun fmtDate(iso: String?): String = parseIso(iso)?.let { (y, m, d) -> "$d ${shortMonths[m - 1]} $y" } ?: "—"

fun fmtDayMonth(iso: String?): String = parseIso(iso)?.let { (_, m, d) -> "$d ${shortMonths[m - 1]}" } ?: "—"

fun fmtMonthYear(iso: String?): String = parseIso(iso)?.let { (y, m, _) -> "${shortMonths[m - 1]} $y" } ?: "—"

/** Número con [decimals] decimales y coma decimal, al estilo español. */
fun fmtDecimal(value: Double, decimals: Int): String {
  var factor = 1L
  repeat(decimals) { factor *= 10 }
  val scaled = (abs(value) * factor).roundToLong()
  val whole = scaled / factor
  val frac = (scaled % factor).toString().padStart(decimals, '0')
  val sign = if (value < 0 && scaled != 0L) "-" else ""
  return if (decimals == 0) "$sign$whole" else "$sign$whole,$frac"
}

fun fmtHours(h: Double?): String {
  if (h == null) return "—"
  val text = if (abs(h - h.roundToLong()) < 0.05) h.roundToLong().toString() else fmtDecimal(h, 1)
  return "$text h"
}

/** Entero con punto de miles: 1.742 */
fun fmtThousands(h: Double): String {
  val n = h.roundToLong()
  val digits = abs(n).toString()
  val grouped = digits.reversed().chunked(3).joinToString(".").reversed()
  return if (n < 0) "-$grouped" else grouped
}

fun year(iso: String?): String = iso?.take(4) ?: ""

/** Color estable para un nombre, para las portadas que aún no tienen imagen. */
fun colorFor(name: String): Color = Palette.lanes[abs(name.hashCode()) % Palette.lanes.size]

@Composable
fun Cover(
  url: String?,
  name: String,
  modifier: Modifier = Modifier,
  corner: Dp = 10.dp,
  showName: Boolean = true,
) {
  val shape = RoundedCornerShape(corner)
  // Con ratón (web): la portada se acerca un poco al pasar por encima
  val source = remember { androidx.compose.foundation.interaction.MutableInteractionSource() }
  val hovered by source.collectIsHoveredAsState()
  val zoom by androidx.compose.animation.core.animateFloatAsState(if (hovered) 1.06f else 1f, label = "zoom")
  Box(modifier.clip(shape).background(colorFor(name).copy(alpha = 0.85f)).hoverable(source)) {
    if (url != null) {
      SubcomposeAsyncImage(
        model = url,
        contentDescription = null,
        contentScale = ContentScale.Crop,
        modifier = Modifier.fillMaxSize().graphicsLayer { scaleX = zoom; scaleY = zoom },
        loading = { Fallback(name, showName) },
        error = { Fallback(name, showName) },
      )
    } else {
      Fallback(name, showName)
    }
  }
}

@Composable
private fun Fallback(name: String, showName: Boolean) {
  Box(Modifier.fillMaxSize().padding(6.dp), contentAlignment = Alignment.BottomStart) {
    if (showName) {
      Text(
        name,
        color = Palette.background,
        fontSize = 10.sp,
        fontWeight = FontWeight.Bold,
        lineHeight = 11.sp,
        maxLines = 3,
        overflow = TextOverflow.Ellipsis,
      )
    }
  }
}

@Composable
fun Loading(modifier: Modifier = Modifier) {
  Box(modifier.fillMaxWidth().padding(48.dp), contentAlignment = Alignment.Center) {
    CircularProgressIndicator(color = Palette.accent)
  }
}

@Composable
fun ErrorBox(message: String, onRetry: (() -> Unit)? = null, modifier: Modifier = Modifier) {
  Column(
    modifier.fillMaxWidth().padding(24.dp),
    horizontalAlignment = Alignment.CenterHorizontally,
    verticalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    Text(message, color = Palette.warning, style = MaterialTheme.typography.bodyMedium)
    if (onRetry != null) Button(onClick = onRetry) { Text("Reintentar") }
  }
}

@Composable
fun Pill(text: String, color: Color = Palette.textMuted, background: Color = Palette.surfaceHigh) {
  Text(
    text,
    color = color,
    fontSize = 12.sp,
    fontWeight = FontWeight.Medium,
    modifier = Modifier.clip(RoundedCornerShape(8.dp)).background(background).padding(horizontal = 10.dp, vertical = 5.dp),
  )
}

@Composable
fun Dot(color: Color, size: Dp = 8.dp) {
  Box(Modifier.size(size).clip(RoundedCornerShape(50)).background(color))
}

@Composable
fun ScreenTitle(
  title: String,
  subtitle: String? = null,
  inset: Dp = 20.dp,
  trailing: @Composable (() -> Unit)? = null,
) {
  Row(
    Modifier.fillMaxWidth().padding(start = inset, end = 12.dp, top = 16.dp, bottom = 8.dp),
    verticalAlignment = Alignment.Bottom,
  ) {
    Column(Modifier.weight(1f)) {
      if (subtitle != null) Text(subtitle, color = Palette.textMuted, fontSize = 13.sp, fontWeight = FontWeight.Medium)
      Text(title, style = MaterialTheme.typography.headlineLarge)
    }
    trailing?.invoke()
  }
}

fun statusLabel(status: String?): String =
  when (status) {
    "jugando" -> "Jugando"
    "pausado" -> "Pausado"
    "terminado" -> "Terminado"
    "completado" -> "Completado"
    "abandonado" -> "Abandonado"
    "pendiente" -> "Pendiente"
    else -> "Sin estado"
  }

/** Fecha de hoy (UTC) como "2026-12-16". */
@OptIn(kotlin.time.ExperimentalTime::class)
fun todayIso(): String = kotlin.time.Clock.System.now().toString().take(10)
