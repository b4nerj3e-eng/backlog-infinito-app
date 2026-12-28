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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.height
import androidx.compose.material3.Icon
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.WarningAmber
import androidx.compose.ui.unit.TextUnit
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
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

/** Lo contrario de [epochDay]: la fecha ISO de un número de días desde 1970-01-01. */
fun isoFromEpochDay(days: Long): String {
  val z = days + 719468L
  val era = z.floorDiv(146097L)
  val doe = z - era * 146097L
  val yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365
  val doy = doe - (365 * yoe + yoe / 4 - yoe / 100)
  val mp = (5 * doy + 2) / 153
  val d = doy - (153 * mp + 2) / 5 + 1
  val m = if (mp < 10) mp + 3 else mp - 9
  val y = yoe + era * 400 + (if (m <= 2) 1 else 0)
  return "$y-${m.toString().padStart(2, '0')}-${d.toString().padStart(2, '0')}"
}

fun shortMonth(month: Int): String = shortMonths[(month - 1).coerceIn(0, 11)]

fun fmtDate(iso: String?): String = parseIso(iso)?.let { (y, m, d) -> "$d ${shortMonths[m - 1]} $y" } ?: "—"

fun fmtDayMonth(iso: String?): String = parseIso(iso)?.let { (_, m, d) -> "$d ${shortMonths[m - 1]}" } ?: "—"

/** Mes en que se terminó («mar»), o null si solo se sabe el año: esos se guardan como 31 de diciembre. */
fun finishedMonth(iso: String?): String? = parseIso(iso)?.takeIf { (_, m, d) -> !(m == 12 && d == 31) }?.let { (_, m, _) -> shortMonths[m - 1] }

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
  corner: Dp = 14.dp,
  showName: Boolean = true,
) {
  val shape = RoundedCornerShape(corner)
  // Con ratón (web): la portada se acerca un poco al pasar por encima
  val source = remember { androidx.compose.foundation.interaction.MutableInteractionSource() }
  val hovered by source.collectIsHoveredAsState()
  val zoom by androidx.compose.animation.core.animateFloatAsState(if (hovered) 1.06f else 1f, label = "zoom")
  val tint = colorFor(name)
  val base = Palette.background
  val blank = remember(tint, base) { Brush.linearGradient(listOf(lerp(base, tint, 0.45f), lerp(base, tint, 0.18f))) }
  Box(modifier.clip(shape).background(blank).hoverable(source)) {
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
  Box(Modifier.fillMaxSize().padding(9.dp), contentAlignment = Alignment.TopStart) {
    if (showName) {
      Text(
        name,
        color = Palette.text,
        fontSize = 12.sp,
        fontWeight = FontWeight.Bold,
        lineHeight = 14.sp,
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
fun Pill(text: String, color: Color = Palette.textMuted, background: Color = Palette.glass) {
  Text(
    text,
    color = color,
    fontSize = 12.5.sp,
    fontWeight = FontWeight.Medium,
    modifier = Modifier.clip(RoundedCornerShape(50)).background(background).padding(horizontal = 12.dp, vertical = 6.dp),
  )
}

/** Chip de elegir: del color de la pestaña si está marcado, translúcido y sin borde si no. */
@Composable
fun SoftChip(selected: Boolean, onClick: () -> Unit, label: @Composable () -> Unit, modifier: Modifier = Modifier, leadingIcon: @Composable (() -> Unit)? = null, color: Color = Palette.pick) {
  FilterChip(
    selected = selected,
    onClick = onClick,
    label = label,
    modifier = modifier,
    leadingIcon = leadingIcon,
    border = null,
    colors =
      FilterChipDefaults.filterChipColors(
        containerColor = Palette.glass,
        selectedContainerColor = color,
        selectedLabelColor = Palette.background,
        labelColor = Palette.text,
      ),
  )
}

/** Aviso en amarillo con su icono (la letra Outfit no trae el símbolo de advertencia). */
@Composable
fun WarningText(text: String, modifier: Modifier = Modifier, trailing: ImageVector? = null, bold: Boolean = false, fontSize: TextUnit = 12.5.sp) {
  Row(modifier, verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
    Icon(Icons.Outlined.WarningAmber, contentDescription = null, tint = Palette.warning, modifier = Modifier.size(15.dp))
    Text(text, color = Palette.warning, fontSize = fontSize, lineHeight = fontSize * 1.25f, fontWeight = if (bold) FontWeight.Bold else null, modifier = Modifier.weight(1f, fill = false))
    if (trailing != null) Icon(trailing, contentDescription = null, tint = Palette.warning, modifier = Modifier.size(16.dp))
  }
}

/** Fondo de una fila teñido con el color de su carril o juego. */
fun tintBrush(color: Color): Brush = Brush.horizontalGradient(listOf(color.copy(alpha = 0.40f), color.copy(alpha = 0.14f)))

@Composable
fun Dot(color: Color, size: Dp = 8.dp) {
  Box(Modifier.size(size).clip(RoundedCornerShape(50)).background(color))
}

/** Hueco que hay que dejar al final de las listas para que la barra flotante no tape nada. */
val LocalBottomSpace = androidx.compose.runtime.staticCompositionLocalOf { 24.dp }

@Composable
fun ScreenTitle(
  title: String,
  subtitle: String? = null,
  inset: Dp = 20.dp,
  trailing: @Composable (() -> Unit)? = null,
) {
  Row(
    Modifier.fillMaxWidth().padding(start = inset, end = inset, top = 14.dp, bottom = 10.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
      Text(title, style = MaterialTheme.typography.headlineLarge)
      if (subtitle != null) Text(subtitle, color = Color(0xFFD0D3D9), fontSize = 13.5.sp, lineHeight = 18.sp)
    }
    trailing?.invoke()
  }
}

/** Título de sección dentro de una pantalla o ficha. */
@Composable
fun SectionTitle(text: String, modifier: Modifier = Modifier) {
  Text(text, style = MaterialTheme.typography.titleLarge, modifier = modifier)
}

/** Botón redondo de icono, como los de la cabecera. */
@Composable
fun RoundButton(
  icon: ImageVector,
  label: String,
  onClick: () -> Unit,
  modifier: Modifier = Modifier,
  size: Dp = 44.dp,
  background: Color = Palette.glass,
  tint: Color = Palette.text,
  enabled: Boolean = true,
) {
  Box(
    modifier.size(size).clip(CircleShape).background(background).clickable(enabled = enabled, onClickLabel = label, onClick = onClick),
    contentAlignment = Alignment.Center,
  ) {
    Icon(icon, contentDescription = label, tint = if (enabled) tint else Palette.textQuiet, modifier = Modifier.size(size * 0.54f))
  }
}

/** Botón ancho en forma de píldora: relleno de color (principal) o translúcido. */
@Composable
fun PillButton(
  text: String,
  icon: ImageVector?,
  onClick: () -> Unit,
  modifier: Modifier = Modifier,
  color: Color? = null,
) {
  val fg = if (color != null) Palette.background else Palette.text
  Row(
    modifier.height(48.dp).clip(RoundedCornerShape(50)).background(color ?: Palette.glass).clickable(onClick = onClick).padding(horizontal = 16.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.CenterHorizontally),
  ) {
    if (icon != null) Icon(icon, contentDescription = null, tint = fg, modifier = Modifier.size(21.dp))
    Text(text, color = fg, fontWeight = FontWeight.Bold, fontSize = 15.sp, maxLines = 1, softWrap = false, overflow = TextOverflow.Ellipsis)
  }
}

/** Barra de progreso fina y redondeada. */
@Composable
fun ProgressLine(value: Float, color: Color, modifier: Modifier = Modifier, height: Dp = 6.dp) {
  Box(modifier.fillMaxWidth().height(height).clip(RoundedCornerShape(50)).background(Palette.track)) {
    if (value > 0f) Box(Modifier.fillMaxWidth(value.coerceIn(0.02f, 1f)).height(height).clip(RoundedCornerShape(50)).background(color))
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

/** Fecha de hoy, en la hora del aparato, como "2026-12-16". */
fun todayIso(): String = dev.backloginfinito.app.platform.localToday()
