package dev.backloginfinito.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil3.compose.AsyncImage
import dev.backloginfinito.app.data.FinishDatesBody
import dev.backloginfinito.app.data.GameDetail
import dev.backloginfinito.app.data.Trophy
import dev.backloginfinito.app.data.TrophySet
import dev.backloginfinito.app.data.storeLabel

private class Grade(val key: String, val one: String, val many: String, val color: Color)

private val grades =
  listOf(
    Grade("platinum", "platino", "platinos", Color(0xFFA9C6E8)),
    Grade("gold", "oro", "oros", Color(0xFFE8C15A)),
    Grade("silver", "plata", "platas", Color(0xFFC3C8D0)),
    Grade("bronze", "bronce", "bronces", Color(0xFFCB8A5E)),
  )

private fun plural(n: Int, one: String, many: String) = "$n ${if (n == 1) one else many}"

/** En PlayStation son trofeos; en los demás sitios, logros. */
private fun kind(store: String, n: Int) = if (store == "psn") plural(n, "trofeo", "trofeos") else plural(n, "logro", "logros")

private fun awardLabel(award: String?): String? =
  when (award) {
    "mastered" -> "Dominado"
    "completed" -> "Completado"
    "beaten-hardcore", "beaten-softcore" -> "Terminado"
    else -> null
  }

@Composable
private fun GradeCount(grade: Grade, text: String) {
  Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
    Box(Modifier.size(9.dp).clip(CircleShape).background(grade.color))
    Text(text, color = Color(0xFFD0D3D9), fontSize = 13.sp, maxLines = 1, softWrap = false)
  }
}

/** Cuándo empezaste, la última vez y cuántas partidas. */
@Composable
fun HistorySection(game: GameDetail) {
  val h = game.history ?: return
  val from = h.startedFrom
  val rows =
    listOfNotNull(
      h.startedOn?.let { Triple("Empezado", fmtDate(it), if (from == null || from == "manual") null else if (from.startsWith("prim")) "según tu $from" else from) },
      h.lastOn?.let { Triple("Última vez", fmtDate(it), null) },
      h.plays?.let { Triple("Partidas", "$it", "veces que lo abriste") },
    )
  if (rows.isEmpty()) return
  Column(Modifier.padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
    SectionTitle("Tu historial")
    rows.forEach { (label, value, note) ->
      Row(verticalAlignment = Alignment.CenterVertically) {
        Text(label, color = Color(0xFFD0D3D9), fontSize = 14.sp, modifier = Modifier.width(104.dp))
        Text(value, fontWeight = FontWeight.Bold, fontSize = 14.sp)
        if (note != null) Text("  $note", color = Palette.textMuted, fontSize = 12.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
      }
    }
  }
}

/** Trofeos y logros de la ficha: una tarjeta por sitio; al tocarla sale la lista. */
@Composable
fun TrophiesSection(game: GameDetail, color: Color, onChange: (GameDetail) -> Unit) {
  var open by remember { mutableStateOf<Int?>(null) }
  val asked = if (game.trophies.any { it.total == null }) askedTrophies(game) else null
  val sets = asked?.value ?: game.trophies
  if (sets.isEmpty()) return
  Column(Modifier.padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
    SectionTitle(if (sets.all { it.store == "psn" }) "Trofeos" else if (sets.none { it.store == "psn" }) "Logros" else "Trofeos y logros")
    sets.forEach { t -> TrophyCard(t, color, failed = asked?.errorMessage) { open = t.id } }
  }
  open?.let { id -> TrophySheet(game, id, color, onDismiss = { open = null }, onChange = onChange) }
}

/** Los logros que el servidor aún no ha bajado se piden al abrir la ficha (comparte caché con la lista). */
@Composable
private fun askedTrophies(game: GameDetail): Loaded<List<TrophySet>> {
  val app = LocalApp.current
  return rememberLoad(game.id, cache = "trophies") { app.api.trophies(game.id) }
}

@Composable
private fun TrophyCard(t: TrophySet, color: Color, failed: String? = null, onClick: () -> Unit) {
  Column(
    Modifier.fillMaxWidth().clip(RoundedCornerShape(22.dp)).background(Palette.surface).clickable(onClick = onClick).padding(14.dp),
    verticalArrangement = Arrangement.spacedBy(8.dp),
  ) {
    val total = t.total
    Row(verticalAlignment = Alignment.CenterVertically) {
      Text(
        listOfNotNull(storeLabel(t.store), t.platform?.takeIf { it != "PC" && it != "Lodestone" }).joinToString(" · "),
        style = MaterialTheme.typography.titleSmall,
        maxLines = 1,
        overflow = TextOverflow.Ellipsis,
        modifier = Modifier.weight(1f),
      )
      Text(if (total != null) "${t.earned} de $total" else if (t.earned > 0) kind(t.store, t.earned) else "", fontWeight = FontWeight.Bold, fontSize = 14.sp)
      Text("  ›", color = Palette.textMuted, fontSize = 14.sp)
    }
    if (total != null && total > 0) ProgressLine(t.earned.toFloat() / total, color)
    if (t.counts.isNotEmpty()) {
      Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
        grades.forEach { g -> t.counts[g.key]?.takeIf { it.getOrElse(1) { 0 } > 0 }?.let { (got, all) -> GradeCount(g, "$got/$all") } }
      }
    }
    val line = listOfNotNull(awardLabel(t.award), t.lastOn?.let { "el último, el ${fmtDate(it)}" }).joinToString(" · ")
    if (line.isNotEmpty()) Text(line.replaceFirstChar { it.uppercase() }, color = Palette.textMuted, fontSize = 12.5.sp)
    val error = t.error ?: failed?.takeIf { total == null && t.earned == 0 }
    if (error != null) {
      Text(error, color = Palette.warning, fontSize = 13.sp, lineHeight = 17.sp)
    } else if (total == null && t.earned == 0) {
      Text("Pidiendo tus logros…", color = Palette.textMuted, fontSize = 12.5.sp)
    }
  }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun TrophySheet(game: GameDetail, setId: Int, color: Color, onDismiss: () -> Unit, onChange: (GameDetail) -> Unit) {
  val app = LocalApp.current
  val uriHandler = LocalUriHandler.current
  val data = rememberLoad(game.id, cache = "trophies") { app.api.trophies(game.id) }
  val set = data.value?.firstOrNull { it.id == setId }
  ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Palette.sheet) {
    Column(Modifier.padding(horizontal = 20.dp).navigationBarsPadding(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
      Text(set?.name?.ifBlank { null } ?: game.name, style = MaterialTheme.typography.titleLarge, maxLines = 2, overflow = TextOverflow.Ellipsis)
      when {
        set != null -> {
          Text(
            listOfNotNull(storeLabel(set.store), set.total?.let { "${set.earned} de $it" } ?: kind(set.store, set.earned)).joinToString(" · "),
            color = Palette.textMuted,
            fontSize = 13.sp,
          )
          set.error?.let { Text(it, color = Palette.warning, fontSize = 13.sp, lineHeight = 17.sp) }
          LazyColumn(Modifier.heightIn(max = 620.dp)) {
            items(set.items) { TrophyRow(it, color) }
            item {
              Row {
                set.url?.let { url -> TextButton(onClick = { uriHandler.openUri(url) }) { Text("Verlos en ${storeLabel(set.store)}") } }
                if (set.store != "ff14") {
                  TextButton(onClick = {
                    app.run {
                      onChange(app.api.unlinkTrophies(set.id))
                      app.toast("Quitados de ${game.name}")
                      onDismiss()
                    }
                  }) { Text("No son de este juego", color = Palette.textMuted) }
                }
              }
            }
          }
        }
        data.errorMessage != null -> ErrorBox(data.errorMessage!!, onRetry = { data.reload() })
        data.value != null -> Text("Ya no están en este juego.", color = Palette.textMuted, fontSize = 13.sp)
        else -> Loading()
      }
    }
  }
}

@Composable
private fun TrophyRow(t: Trophy, color: Color) {
  // Los secretos que no tienes no se destripan hasta que los tocas
  var shown by remember(t) { mutableStateOf(!t.hidden || t.earned) }
  Row(
    Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable(enabled = !shown) { shown = true }.padding(vertical = 8.dp),
    horizontalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    TrophyIcon(t.icon.takeIf { shown }, 44, faded = !t.earned)
    Column(Modifier.weight(1f)) {
      Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        grades.firstOrNull { it.key == t.type }?.let { Box(Modifier.size(9.dp).clip(CircleShape).background(it.color)) }
        Text(
          if (shown) t.name else "Secreto",
          fontWeight = FontWeight.SemiBold,
          fontSize = 14.sp,
          color = if (t.earned) Palette.text else Palette.textMuted,
        )
      }
      Text(if (shown) t.detail.orEmpty() else "Toca para verlo", color = Palette.textMuted, fontSize = 13.sp, lineHeight = 17.sp)
      val line =
        listOfNotNull(
          if (t.earned) t.day?.let { fmtDate(it) } ?: "Conseguido" else null,
          "de un DLC".takeIf { t.dlc },
          t.rarity?.let { "lo tiene el ${fmtDecimal(it, 1)} %" },
        )
      if (line.isNotEmpty()) Text(line.joinToString(" · "), color = if (t.earned) color else Palette.textQuiet, fontSize = 12.5.sp)
    }
  }
}

@Composable
private fun TrophyIcon(url: String?, size: Int, faded: Boolean = false) {
  Box(Modifier.size(size.dp).clip(RoundedCornerShape(9.dp)).background(Palette.surfaceHigh)) {
    if (url != null) AsyncImage(url, null, contentScale = ContentScale.Crop, modifier = Modifier.size(size.dp).alpha(if (faded) 0.45f else 1f))
  }
}

/** Resumen: cuántos trofeos y logros tienes y los últimos. */
@Composable
fun TrophySummaryCard() {
  val app = LocalApp.current
  val data = rememberLoad(cache = "trophy-summary") { app.api.trophySummary() }
  val s = data.value ?: return
  if (s.stores.isEmpty() && s.error == null) return
  StatCard("Trofeos y logros", null) {
    s.stores.forEach { st ->
      Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Row {
          Text(storeLabel(st.store), fontSize = 14.sp, modifier = Modifier.weight(1f))
          Text(
            "${fmtThousands(st.earned.toDouble())} en ${plural(st.games, "juego", "juegos")}" + if (st.complete > 0) " · ${st.complete} al 100 %" else "",
            color = Palette.textMuted,
            fontSize = 13.sp,
          )
        }
        if (st.counts.isNotEmpty()) {
          Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            grades.forEach { g -> st.counts[g.key]?.let { GradeCount(g, fmtThousands(it.toDouble())) } }
          }
        }
      }
    }
    if (s.recent.isNotEmpty()) {
      Text("Los últimos", color = Palette.textMuted, fontSize = 13.sp)
      s.recent.forEach { r ->
        Row(
          Modifier.fillMaxWidth().clip(RoundedCornerShape(6.dp)).clickable { app.openGame(r.gameId) }.padding(vertical = 3.dp),
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
          TrophyIcon(r.icon, 36)
          Column(Modifier.weight(1f)) {
            Text(r.name, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(r.game, color = Palette.textMuted, fontSize = 12.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
          }
          Text(fmtDate(r.day), color = Palette.textMuted, fontSize = 12.5.sp, maxLines = 1, softWrap = false)
        }
      }
    }
    if (s.waiting > 0) {
      Text(
        "Faltan por bajar las listas de ${plural(s.waiting, "juego", "juegos")}. Van llegando poco a poco, cada 6 horas o al sincronizar.",
        color = Palette.textMuted,
        fontSize = 12.5.sp,
        lineHeight = 16.sp,
      )
    }
    s.error?.let { Text(it, color = Palette.warning, fontSize = 12.5.sp, lineHeight = 16.sp) }
  }
}

/** Resumen: terminados de los que solo se sabe el año, con el día que sale de tus trofeos. Los confirmas tú. */
@Composable
fun FinishDatesCard() {
  val app = LocalApp.current
  val data = rememberLoad(cache = "finish-dates") { app.api.finishDates() }
  val rows = data.value.orEmpty()
  var expanded by remember { mutableStateOf(false) }
  if (rows.isEmpty()) return

  fun send(body: FinishDatesBody) =
    app.run {
      data.set(app.api.setFinishDates(body))
      if (body.accept.isNotEmpty()) {
        app.toast(if (body.accept.size == 1) "Fecha puesta" else "${body.accept.size} fechas puestas")
        app.changed()
      }
    }

  StatCard("Cuándo los terminaste", "De estos terminados solo tenías el año, o nada. Este es el día que sale de tus trofeos y tiendas.") {
    val shown = if (expanded) rows else rows.take(4)
    shown.forEach { p ->
      Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Cover(p.game.coverUrl, p.game.name, Modifier.width(38.dp).height(52.dp).clickable { app.openGame(p.game.id) }, corner = 6.dp, showName = false)
        Column(Modifier.weight(1f)) {
          Text(p.game.name, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
          Text(fmtDate(p.day), color = Palette.good, fontSize = 14.sp, fontWeight = FontWeight.Medium)
          Text(p.why, color = Palette.textMuted, fontSize = 13.sp, lineHeight = 17.sp)
          Row {
            TextButton(onClick = { send(FinishDatesBody(accept = listOf(p.game.id))) }) { Text("Poner esa fecha") }
            TextButton(onClick = { send(FinishDatesBody(refuse = listOf(p.game.id))) }) { Text("No", color = Palette.textMuted) }
          }
        }
      }
    }
    if (rows.size > 4) {
      Row {
        TextButton(onClick = { expanded = !expanded }) { Text(if (expanded) "Ver menos" else "Ver los ${rows.size}") }
        // Solo con todas a la vista, para no poner a ciegas las que no se ven
        if (expanded) TextButton(onClick = { send(FinishDatesBody(accept = rows.map { it.game.id })) }) { Text("Ponerlas todas") }
      }
    }
  }
}
