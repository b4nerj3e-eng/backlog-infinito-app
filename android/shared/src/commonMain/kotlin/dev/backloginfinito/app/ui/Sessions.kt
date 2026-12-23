package dev.backloginfinito.app.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.PlaySessionOut
import dev.backloginfinito.app.data.SessionBody

fun fmtMinutes(minutes: Int): String {
  val h = minutes / 60
  val m = minutes % 60
  return when {
    h == 0 -> "$m min"
    m == 0 -> "$h h"
    else -> "$h h $m min"
  }
}

private val quick = listOf(30 to "30 min", 60 to "1 h", 90 to "1 h 30", 120 to "2 h", 180 to "3 h")

/** Apuntar una sesión: unos segundos. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LogSessionDialog(gameId: Int, gameName: String, onDismiss: () -> Unit, onSaved: () -> Unit = {}) {
  val app = LocalApp.current
  val info = rememberLoad(gameId) { app.api.sessions(gameId, limit = 1) }
  var minutes by remember { mutableStateOf<Int?>(60) }
  var custom by remember { mutableStateOf("") }
  var day by remember { mutableStateOf(todayIso()) }
  var note by remember { mutableStateOf("") }
  var step by remember { mutableStateOf(false) }
  val customMinutes = custom.trim().replace(',', '.').toDoubleOrNull()?.let { (it * 60).toInt() }
  val total = customMinutes ?: minutes
  val validDay = Regex("""\d{4}-\d{2}-\d{2}""").matches(day.trim())
  AlertDialog(
    onDismissRequest = onDismiss,
    title = { Text("Sesión de $gameName", maxLines = 2, overflow = TextOverflow.Ellipsis) },
    text = {
      Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
          quick.forEach { (m, label) ->
            SoftChip(selected = customMinutes == null && minutes == m, onClick = { minutes = m; custom = "" }, label = { Text(label) })
          }
        }
        OutlinedTextField(
          custom,
          { custom = it },
          label = { Text("Otra duración (horas)") },
          placeholder = { Text("p. ej. 2,5") },
          singleLine = true,
          modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
          day,
          { day = it },
          label = { Text("Día") },
          isError = !validDay,
          singleLine = true,
          modifier = Modifier.fillMaxWidth(),
        )
        OutlinedTextField(
          note,
          { note = it },
          label = { Text("Nota (opcional)") },
          placeholder = { Text("capítulo 4, jefe X…") },
          modifier = Modifier.fillMaxWidth(),
        )
        info.value?.nextStep?.let { next ->
          Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.clickable { step = !step }) {
            Checkbox(checked = step, onCheckedChange = { step = it })
            Column {
              Text("Marcar hecho el siguiente paso", fontSize = 13.sp)
              Text(next, color = Palette.textMuted, fontSize = 12.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
            }
          }
        }
      }
    },
    confirmButton = {
      TextButton(
        enabled = total != null && total > 0 && validDay,
        onClick = {
          app.run {
            app.api.logSession(SessionBody(gameId, total!!, day.trim(), note.trim().ifEmpty { null }, step))
            app.toast("Sesión apuntada: ${fmtMinutes(total)}")
            onSaved()
            onDismiss()
            app.changed()
          }
        },
      ) { Text("Guardar") }
    },
    dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } },
  )
}

/** Historial de sesiones en la ficha del juego. */
@Composable
fun GameSessionsSection(gameId: Int, version: Int = 0) {
  val app = LocalApp.current
  val data = rememberLoad(gameId, version) { app.api.sessions(gameId) }
  Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
    Row(verticalAlignment = Alignment.CenterVertically) {
      val out = data.value
      Text(
        when {
          out == null -> "Sesiones"
          out.sessions.isEmpty() -> "Aún no has apuntado sesiones."
          else -> "${out.sessions.size} sesiones · ${fmtMinutes(out.totalMinutes ?: 0)} en total"
        },
        color = Palette.textMuted,
        fontSize = 12.5.sp,
        modifier = Modifier.weight(1f),
      )
    }
    data.value?.sessions?.take(12)?.forEach { s -> SessionRow(s, onDelete = { app.run { app.api.deleteSession(s.id); data.reload(); app.changed() } }) }
  }
}

@Composable
private fun SessionRow(s: PlaySessionOut, onDelete: () -> Unit) {
  Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
    Text(fmtDate(s.day), color = Palette.textQuiet, fontSize = 12.sp, modifier = Modifier.width(84.dp))
    Text(fmtMinutes(s.minutes), fontWeight = FontWeight.SemiBold, fontSize = 12.5.sp, modifier = Modifier.width(72.dp))
    Text(
      s.note ?: if (s.source == "tiendas") "desde Steam/PSN" else "",
      color = Palette.textMuted,
      fontSize = 12.sp,
      maxLines = 2,
      overflow = TextOverflow.Ellipsis,
      modifier = Modifier.weight(1f),
    )
    IconButton(onClick = onDelete, modifier = Modifier.size(28.dp)) {
      Icon(Icons.Outlined.Close, contentDescription = "Borrar sesión", tint = Palette.textQuiet, modifier = Modifier.size(16.dp))
    }
  }
}

/** Propuestas a partir de las horas de Steam/PSN: «¿Jugaste X 1 h hoy?». */
@Composable
fun PendingSessions() {
  val app = LocalApp.current
  val data = rememberLoad { app.api.pendingSessions() }
  val rows = data.value.orEmpty()
  if (rows.isEmpty()) return
  Column(verticalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(bottom = 6.dp)) {
    rows.forEach { s ->
      Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(Palette.surfaceHigh).padding(horizontal = 10.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
      ) {
        Column(Modifier.weight(1f)) {
          Text("¿Sesión de ${s.game}?", fontSize = 13.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
          Text("${fmtMinutes(s.minutes)} el ${fmtDate(s.day)}, según Steam/PSN", color = Palette.textMuted, fontSize = 12.sp)
        }
        TextButton(onClick = { app.run { app.api.deleteSession(s.id); data.reload() } }) { Text("No") }
        TextButton(onClick = { app.run { app.api.confirmSession(s.id); data.reload(); app.changed() } }) { Text("Apuntar") }
      }
    }
  }
}

/** Resumen: horas por semana, juegos del último mes y ritmo. */
@Composable
fun SessionsStatsCard() {
  val app = LocalApp.current
  val data = rememberLoad(cache = "sessions-summary") { app.api.sessionsSummary() }
  val s = data.value ?: return
  if (s.weeks.all { it.hours == 0.0 }) return
  StatCard("Sesiones", "Horas por semana (últimas 12)") {
    val max = s.weeks.maxOf { it.hours }.coerceAtLeast(0.1)
    val bar = Palette.accent
    val grid = Palette.outline
    Canvas(Modifier.fillMaxWidth().height(110.dp)) {
      val step = size.width / s.weeks.size
      drawLine(grid, Offset(0f, size.height), Offset(size.width, size.height), strokeWidth = 1f)
      s.weeks.forEachIndexed { i, w ->
        val h = (size.height * (w.hours / max)).toFloat()
        drawRect(bar, topLeft = Offset(i * step + step * 0.18f, size.height - h), size = Size(step * 0.64f, h))
      }
    }
    Row {
      Text(fmtDate(s.weeks.first().start), color = Palette.textQuiet, fontSize = 11.sp, modifier = Modifier.weight(1f))
      Text("esta semana: ${fmtHours(s.weeks.last().hours)}", color = Palette.textMuted, fontSize = 11.sp)
    }
    s.pace.real?.let {
      Text("Tu media de las últimas 4 semanas: ${fmtHours(it)} al día.", color = Palette.textMuted, fontSize = 12.sp)
    }
    if (s.topGames.isNotEmpty()) {
      Text("Último mes", color = Palette.textQuiet, fontSize = 12.sp)
      val top = s.topGames.maxOf { it.hours }.coerceAtLeast(0.1)
      s.topGames.forEach { g ->
        BarRow(g.name, (g.hours / top).toFloat(), chipColor(g.name), fmtHours(g.hours), onClick = { app.openGame(g.gameId) })
      }
    }
  }
}

/** Resumen de cada año y comparación con el anterior. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun YearsCard() {
  val app = LocalApp.current
  val years = rememberLoad(cache = "years") { app.api.years() }
  val list = years.value.orEmpty().filter { it.finished > 0 || it.sessionHours > 0 }
  if (list.isEmpty()) return
  var selected by remember { mutableStateOf<Int?>(null) }
  val year = selected ?: list.first().year
  val cur = list.firstOrNull { it.year == year } ?: return
  val prev = list.firstOrNull { it.year == year - 1 }
  val detail = rememberLoad(year, cache = "year") { app.api.year(year) }
  StatCard("Tu año en juegos", null) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
      list.take(8).forEach { y -> SoftChip(selected = y.year == year, onClick = { selected = y.year }, label = { Text(y.year.toString()) }) }
    }
    fun diff(a: Number, b: Number?): String {
      if (b == null) return ""
      val d = a.toDouble() - b.toDouble()
      return when {
        d > 0.05 -> "  (+${fmtDecimal(d, if (d % 1.0 == 0.0) 0 else 1)} vs ${year - 1})"
        d < -0.05 -> "  (${fmtDecimal(d, if (d % 1.0 == 0.0) 0 else 1)} vs ${year - 1})"
        else -> "  (igual que ${year - 1})"
      }
    }
    Text("${cur.finished} terminados${diff(cur.finished, prev?.finished)}", fontWeight = FontWeight.Bold, fontSize = 15.sp)
    if (cur.completed > 0) Text("${cur.completed} al 100 %", color = Palette.textMuted, fontSize = 12.5.sp)
    if (cur.hours > 0) Text("${fmtThousands(cur.hours)} h en lo terminado${diff(cur.hours, prev?.hours)}", fontSize = 13.sp)
    if (cur.sessionHours > 0) Text("${fmtThousands(cur.sessionHours)} h en sesiones apuntadas", fontSize = 13.sp)
    cur.avgRating?.let { Text("Nota media ${fmtDecimal(it, 1)}/10${prev?.avgRating?.let { p -> diff(it, p) } ?: ""}", fontSize = 13.sp) }
    if (cur.topSubgenres.isNotEmpty()) {
      Text("Lo que más: " + cur.topSubgenres.joinToString(", ") { "${it.label} (${it.games})" }, color = Palette.textMuted, fontSize = 12.5.sp)
    }
    detail.value?.let { d ->
      if (d.best.isNotEmpty()) Text("Mejor nota: " + d.best.joinToString(", "), color = Palette.textMuted, fontSize = 12.5.sp)
      d.longest?.let { Text("El más largo: ${it.name} (${fmtHours(it.hours)})", color = Palette.textMuted, fontSize = 12.5.sp) }
      val saveRecap = dev.backloginfinito.app.platform.rememberFileSaver { ok ->
        if (ok) app.toast("Guardado: ábrelo en el navegador para verlo, compartirlo o imprimirlo en PDF")
      }
      OutlinedButton(onClick = { app.run { saveRecap("mi-$year-en-juegos.html", "text/html", app.api.exportRecap(year)) } }) {
        Text("Guardar resumen para compartir")
      }
      var covers by remember { mutableStateOf(app.prefs.yearCovers) }
      Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        SoftChip(selected = covers, onClick = { covers = true; app.prefs.yearCovers = true }, label = { Text("Carátulas") })
        SoftChip(selected = !covers, onClick = { covers = false; app.prefs.yearCovers = false }, label = { Text("Lista") })
      }
      if (covers) {
        // Siempre a todo el ancho: 3 columnas en el móvil y más si caben
        BoxWithConstraints(Modifier.fillMaxWidth()) {
          val cols = ((maxWidth + 10.dp) / 130.dp).toInt().coerceAtLeast(3)
          Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
            d.games.chunked(cols).forEach { row ->
              Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                row.forEach { g ->
                  Column(
                    Modifier.weight(1f).clickable { app.openGame(g.id) },
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                  ) {
                    Cover(g.coverUrl, g.name, Modifier.fillMaxWidth().aspectRatio(3f / 4f), corner = 12.dp, showName = false)
                    Text(g.name, fontSize = 12.5.sp, lineHeight = 15.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    g.myRating?.let { Text("$it/10", color = Palette.textMuted, fontSize = 12.sp, lineHeight = 15.sp) }
                  }
                }
                repeat(cols - row.size) { Spacer(Modifier.weight(1f)) }
              }
            }
          }
        }
      } else Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        d.games.forEach { g ->
          Row(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(6.dp)).clickable { app.openGame(g.id) }.padding(vertical = 3.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
          ) {
            Cover(g.coverUrl, g.name, Modifier.width(26.dp).height(35.dp), corner = 4.dp, showName = false)
            Text(g.name, fontSize = 12.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
            g.myRating?.let { Text("$it/10", color = Palette.textMuted, fontSize = 12.sp) }
          }
        }
      }
    }
  }
}

/** Repaso de la Reserva: lo que lleva medio año parado. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ReservaReviewCard() {
  val app = LocalApp.current
  val data = rememberLoad(cache = "reserva") { app.api.reservaStale() }
  val lanes = rememberLoad(cache = "lanes") { app.api.lanes() }
  val lists = rememberLoad(cache = "lists") { app.api.lists() }
  val rows = data.value.orEmpty()
  if (rows.isEmpty()) return
  var expanded by remember { mutableStateOf(false) }
  StatCard("Repaso de la Reserva", "${rows.size} juegos llevan más de medio año sin moverse. ¿Qué hacemos con ellos?") {
    (if (expanded) rows else rows.take(4)).forEach { g ->
      Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Row(
          Modifier.clip(RoundedCornerShape(6.dp)).clickable { app.openGame(g.id) },
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
          Cover(g.coverUrl, g.name, Modifier.width(30.dp).height(40.dp), corner = 4.dp, showName = false)
          Column(Modifier.weight(1f)) {
            Text(g.name, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(
              listOfNotNull(g.subgenre?.label, g.idleDays?.let { "parado ${it / 30} meses" }).joinToString(" · "),
              color = Palette.textMuted,
              fontSize = 11.5.sp,
            )
          }
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
          lanes.value?.lanes?.forEach { l ->
            SoftChip(selected = false, onClick = {
              app.run { app.api.setPlace(g.id, "lane:${l.code}"); data.reload(); app.changed(); app.toast("${g.name} → cola del ${l.code}") }
            }, label = { Text(l.code) })
          }
          lists.value?.firstOrNull { it.role == "abandonados" }?.let { ab ->
            SoftChip(selected = false, onClick = {
              app.run { app.api.setPlace(g.id, "list:${ab.id}"); data.reload(); app.changed(); app.toast("${g.name} → ${ab.name}") }
            }, label = { Text("Abandonar") })
          }
          SoftChip(selected = false, onClick = { app.run { app.api.reservaKeep(g.id); data.reload() } }, label = { Text("Sigue en Reserva") })
        }
      }
    }
    if (rows.size > 4) {
      TextButton(onClick = { expanded = !expanded }) { Text(if (expanded) "Ver menos" else "Ver los ${rows.size}") }
    }
  }
}

/** Wishlist: lo que sale en los próximos 30 días. */
@Composable
fun ReleasesCard() {
  val app = LocalApp.current
  val data = rememberLoad(cache = "releases") { app.api.wishlistReleases(30) }
  val rows = data.value.orEmpty()
  if (rows.isEmpty()) return
  StatCard("Sale pronto de tu wishlist", null) {
    rows.forEach { g ->
      Row(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(6.dp)).clickable { app.openGame(g.id) }.padding(vertical = 3.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
      ) {
        Cover(g.coverUrl, g.name, Modifier.width(30.dp).height(40.dp), corner = 4.dp, showName = false)
        Text(g.name, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        val d = g.daysLeft ?: 0
        Text(
          when {
            d < 0 -> "salió ayer"
            d == 0 -> "sale hoy"
            d == 1 -> "mañana"
            else -> "en $d días"
          },
          color = if (d <= 0) Palette.good else Palette.textMuted,
          fontSize = 12.sp,
          fontWeight = FontWeight.SemiBold,
        )
      }
    }
  }
}
