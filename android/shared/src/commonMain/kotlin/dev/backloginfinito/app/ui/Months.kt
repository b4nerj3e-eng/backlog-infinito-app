package dev.backloginfinito.app.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.outlined.KeyboardArrowRight
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.GameCard
import dev.backloginfinito.app.data.MonthDetail

private val months =
  listOf("Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre")

private fun monthTitle(month: String): String = "${months[(month.takeLast(2).toIntOrNull() ?: 1).coerceIn(1, 12) - 1]} ${month.take(4)}"

private fun plural(n: Int, one: String, many: String) = "$n ${if (n == 1) one else many}"

/** Historial mes a mes, sin límite hacia atrás: horas, juegos jugados y terminados. Las flechas saltan los meses vacíos. */
@Composable
fun MonthCard() {
  val app = LocalApp.current
  val current = todayIso().take(7)
  var month by rememberSaveable { mutableStateOf(current) }
  val data = rememberLoad(month, cache = "month") { app.api.month(month) }
  // Mientras llega el mes nuevo se queda el anterior, para que la tarjeta no salte
  var last by remember { mutableStateOf<MonthDetail?>(null) }
  data.value?.let { last = it }
  val d = last ?: return
  if (month == current && d.prev == null && d.games.isEmpty() && d.finished.isEmpty() && d.trophies.isEmpty()) return
  StatCard("Mes a mes", null) {
    Row(verticalAlignment = Alignment.CenterVertically) {
      val back = d.prev
      // Desde un mes pasado siempre se puede volver al actual, aunque aún no tenga nada
      val forward = d.next?.takeIf { it <= current } ?: current.takeIf { d.month < current }
      IconButton(enabled = back != null, onClick = { back?.let { month = it } }) {
        Icon(Icons.AutoMirrored.Outlined.KeyboardArrowLeft, "Mes anterior", tint = if (back != null) Palette.text else Palette.outline)
      }
      Text(monthTitle(d.month), fontWeight = FontWeight.Bold, fontSize = 17.sp, textAlign = TextAlign.Center, modifier = Modifier.weight(1f))
      IconButton(enabled = forward != null, onClick = { forward?.let { month = it } }) {
        Icon(Icons.AutoMirrored.Outlined.KeyboardArrowRight, "Mes siguiente", tint = if (forward != null) Palette.text else Palette.outline)
      }
    }
    Text(
      listOfNotNull(
          if (d.hours > 0) "${fmtHours(d.hours)} en ${plural(d.days, "día", "días")}" else "Sin sesiones apuntadas",
          plural(d.finished.size, "terminado", "terminados").takeIf { d.finished.isNotEmpty() },
        )
        .joinToString(" · "),
      fontWeight = FontWeight.Medium,
      fontSize = 14.sp,
    )
    if (d.finished.isNotEmpty()) {
      Text("Terminados", color = Palette.textMuted, fontSize = 13.sp)
      d.finished.forEach { g ->
        MonthRow(
          g,
          d.games.firstOrNull { it.id == g.id }?.let { fmtHours(it.hoursPlayed) },
          fmtDayMonth(g.completionDate) + (g.myRating?.let { " · $it/10" } ?: ""),
        )
      }
    }
    // Cada juego sale una sola vez: los terminados ya llevan arriba sus horas del mes
    val others = d.games.filter { g -> d.finished.none { it.id == g.id } }
    if (others.isNotEmpty()) {
      Text(if (d.finished.isEmpty()) "Jugados" else "También jugados", color = Palette.textMuted, fontSize = 13.sp)
      others.forEach { g -> MonthRow(g, fmtHours(g.hoursPlayed)) }
    }
    // Meses antiguos sin sesiones: los trofeos dicen a qué jugabas
    val trophies = d.trophies.filter { t -> d.games.none { it.id == t.game.id } && d.finished.none { it.id == t.game.id } }
    if (trophies.isNotEmpty()) {
      Text("Con trofeos o logros ese mes", color = Palette.textMuted, fontSize = 13.sp)
      trophies.forEach { t -> MonthRow(t.game, "${t.earned}") }
    }
    if (d.yearOnly > 0) {
      Text(
        "Además, ${plural(d.yearOnly, "terminado", "terminados")} en ${d.month.take(4)} sin mes conocido.",
        color = Palette.textMuted,
        fontSize = 12.5.sp,
      )
    }
    if (d.sessions.isNotEmpty()) {
      var open by remember(d.month) { mutableStateOf(false) }
      TextButton(onClick = { open = !open }) { Text(if (open) "Ocultar las sesiones" else if (d.sessions.size == 1) "Ver la sesión" else "Ver las ${d.sessions.size} sesiones") }
      if (open) {
        d.sessions.forEach { s ->
          Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(fmtDayMonth(s.day), color = Palette.textMuted, fontSize = 13.sp, modifier = Modifier.width(46.dp))
            Text(listOfNotNull(s.game, s.note).joinToString(": "), fontSize = 13.sp, lineHeight = 17.sp, modifier = Modifier.weight(1f))
            Text(fmtMinutes(s.minutes), color = Palette.textMuted, fontSize = 13.sp, maxLines = 1, softWrap = false)
          }
        }
      }
    }
  }
}

@Composable
private fun MonthRow(game: GameCard, trailing: String?, detail: String? = null) {
  val app = LocalApp.current
  Row(
    Modifier.fillMaxWidth().clip(RoundedCornerShape(6.dp)).clickable { app.openGame(game.id) }.padding(vertical = 3.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(10.dp),
  ) {
    Cover(game.coverUrl, game.name, Modifier.width(30.dp).height(40.dp), corner = 5.dp, showName = false)
    Column(Modifier.weight(1f)) {
      Text(game.name, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
      if (detail != null) Text(detail, color = Palette.textMuted, fontSize = 12.5.sp, maxLines = 1)
    }
    if (trailing != null) Text(trailing, color = Palette.textMuted, fontSize = 13.sp, maxLines = 1, softWrap = false)
  }
}
