package dev.backloginfinito.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.EmojiEvents
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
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
import dev.backloginfinito.app.data.RecentTrophy
import dev.backloginfinito.app.data.Trophy
import dev.backloginfinito.app.data.TrophySet
import dev.backloginfinito.app.data.storeLabel
import io.ktor.http.encodeURLParameter

private class Grade(val key: String, val one: String, val many: String, val color: Color)

private val grades =
  listOf(
    Grade("platinum", "platino", "platinos", Color(0xFFA9C6E8)),
    Grade("gold", "oro", "oros", Color(0xFFE8C15A)),
    Grade("silver", "plata", "platas", Color(0xFFC3C8D0)),
    Grade("bronze", "bronce", "bronces", Color(0xFFCB8A5E)),
  )

private fun plural(n: Int, one: String, many: String) = "$n ${if (n == 1) one else many}"

/** Los trae la sincronización de Relleno: son de la cuenta, no se pueden quitar de su juego. */
private val mmoStores = setOf("ff14", "wow", "wow_forever", "gw2", "warframe")
private val askedStores = setOf("ff14", "wow", "wow_forever")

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
fun TrophiesSection(gameId: Int, name: String, trophies: List<TrophySet>, color: Color, onChange: (GameDetail) -> Unit = {}) {
  var open by remember { mutableStateOf<Int?>(null) }
  val asked = if (trophies.any { it.total == null && it.earned == 0 }) askedTrophies(gameId) else null
  val sets = asked?.value ?: trophies
  if (sets.isEmpty()) return
  Column(Modifier.padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
    SectionTitle(if (sets.all { it.store == "psn" }) "Trofeos" else if (sets.none { it.store == "psn" }) "Logros" else "Trofeos y logros")
    sets.forEach { t -> TrophyCard(t, color, failed = asked?.errorMessage) { open = t.id } }
  }
  open?.let { id -> TrophySheet(gameId, name, id, color, onDismiss = { open = null }, onChange = onChange) }
}

/** Los logros que el servidor aún no ha bajado se piden al abrir la ficha (comparte caché con la lista). */
@Composable
private fun askedTrophies(gameId: Int): Loaded<List<TrophySet>> {
  val app = LocalApp.current
  return rememberLoad(gameId, cache = "trophies") { app.api.trophies(gameId) }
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
private fun TrophySheet(gameId: Int, name: String, setId: Int, color: Color, onDismiss: () -> Unit, onChange: (GameDetail) -> Unit) {
  val app = LocalApp.current
  val uriHandler = LocalUriHandler.current
  val data = rememberLoad(gameId, cache = "trophies") { app.api.trophies(gameId) }
  val set = data.value?.firstOrNull { it.id == setId }
  var open by remember { mutableStateOf<Trophy?>(null) }
  ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Palette.sheet) {
    Column(Modifier.padding(horizontal = 20.dp).navigationBarsPadding(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
      Text(set?.name?.ifBlank { null } ?: name, style = MaterialTheme.typography.titleLarge, maxLines = 2, overflow = TextOverflow.Ellipsis)
      when {
        set != null -> {
          Text(
            listOfNotNull(storeLabel(set.store), set.total?.let { "${set.earned} de $it" } ?: kind(set.store, set.earned)).joinToString(" · "),
            color = Palette.textMuted,
            fontSize = 13.sp,
          )
          set.error?.let { Text(it, color = Palette.warning, fontSize = 13.sp, lineHeight = 17.sp) }
          LazyColumn(Modifier.heightIn(max = 620.dp)) {
            items(set.items) { t -> TrophyRow(t, color) { open = t } }
            item {
              Row {
                set.url?.let { url -> TextButton(onClick = { uriHandler.openUri(url) }) { Text("Verlos en ${storeLabel(set.store)}") } }
                if (set.store !in mmoStores) {
                  TextButton(onClick = {
                    app.run {
                      onChange(app.api.unlinkTrophies(set.id))
                      app.toast("Quitados de $name")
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
  if (set != null) open?.let { TrophyInfoSheet(it, set.id, set.store, set.url, name, color) { open = null } }
}

@Composable
private fun TrophyRow(t: Trophy, color: Color, onClick: () -> Unit) {
  val secret = t.hidden && !t.earned // sin destripar hasta que lo tocas
  Row(
    Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable(onClick = onClick).padding(vertical = 8.dp),
    horizontalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    TrophyIcon(t.icon.takeIf { !secret }, 44, faded = !t.earned)
    Column(Modifier.weight(1f)) {
      Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        grades.firstOrNull { it.key == t.type }?.let { Box(Modifier.size(9.dp).clip(CircleShape).background(it.color)) }
        Text(
          if (secret) "Secreto" else t.name,
          fontWeight = FontWeight.SemiBold,
          fontSize = 14.sp,
          color = if (t.earned) Palette.text else Palette.textMuted,
        )
      }
      val detail = if (secret) "Toca para verlo" else t.detail
      if (!detail.isNullOrBlank()) Text(detail, color = Palette.textMuted, fontSize = 13.sp, lineHeight = 17.sp)
      val line =
        listOfNotNull(
          if (t.earned) t.day?.let { fmtDate(it) } ?: "Conseguido" else t.progress?.let { (now, goal) -> "${thousands(now)} de ${thousands(goal)}" },
          "de un DLC".takeIf { t.dlc },
          t.rarity?.let { "lo tiene el ${fmtDecimal(it, 1)} %" },
        )
      if (line.isNotEmpty()) Text(line.joinToString(" · "), color = if (t.earned) color else Palette.textQuiet, fontSize = 12.5.sp)
    }
  }
}

private fun thousands(n: Int) = fmtThousands(n.toDouble())

/** Los mismos tramos que usa PlayStation. */
private fun rarityLabel(percent: Double) =
  when {
    percent <= 5 -> "ultra raro"
    percent <= 10 -> "muy raro"
    percent <= 20 -> "raro"
    percent <= 50 -> "poco común"
    else -> "común"
  }

/** Todo lo que se sabe de un trofeo o logro. */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
private fun TrophyInfoSheet(
  trophy: Trophy,
  setId: Int,
  store: String,
  setUrl: String?,
  gameName: String,
  color: Color,
  onGame: (() -> Unit)? = null,
  onDismiss: () -> Unit,
) {
  val app = LocalApp.current
  val uriHandler = LocalUriHandler.current
  val id = trophy.id
  // WoW y FF14 dan la descripción aparte: se pide ahora si aún no estaba
  val pending = id != null && store in askedStores && !trophy.asked
  val loaded = if (pending) rememberLoad(setId, id, cache = "trophy") { app.api.trophy(setId, id!!) } else null
  val t = loaded?.value ?: trophy
  val grade = grades.firstOrNull { it.key == t.type }
  ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Palette.sheet) {
    SelectionContainer { Column(
      Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).navigationBarsPadding(),
      verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
      Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp)) {
        TrophyIcon(t.icon, 84, faded = !t.earned)
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
          Text(t.name, style = MaterialTheme.typography.titleLarge)
          Text(listOf(gameName, storeLabel(store)).distinct().joinToString(" · "), color = Palette.textMuted, fontSize = 13.sp)
          grade?.let { GradeCount(it, it.one.replaceFirstChar { c -> c.uppercase() }) }
        }
      }
      val detail = t.detail
      when {
        !detail.isNullOrBlank() -> Text(detail, fontSize = 15.sp, lineHeight = 21.sp)
        loaded != null && loaded.value == null && loaded.errorMessage == null -> Text("Pidiendo la descripción…", color = Palette.textMuted, fontSize = 14.sp)
        store == "steam" && t.hidden -> Text("Steam no cuenta en qué consisten los logros ocultos.", color = Palette.textMuted, fontSize = 14.sp)
        else -> Text("Sin descripción.", color = Palette.textMuted, fontSize = 14.sp)
      }
      t.progress?.takeIf { !t.earned }?.let { (now, goal) ->
        ProgressLine(now.toFloat() / goal, color)
        Text("Llevas ${thousands(now)} de ${thousands(goal)}", color = Palette.textMuted, fontSize = 13.sp)
      }
      val rows =
        listOfNotNull(
          "Conseguido" to (if (t.earned) t.day?.let { fmtDate(it) } ?: "Sí, sin fecha" else "Todavía no"),
          t.rarity?.let { "Lo tiene" to "${fmtDecimal(it, 1)} % · ${rarityLabel(it)}" },
          t.points?.let { "Puntos" to "$it" },
          t.category?.let { "Categoría" to it },
          t.reward?.let { "Recompensa" to it },
          if (t.dlc) "Contenido" to "De un DLC o ampliación" else null,
          if (t.missable) "Ojo" to "Se puede perder si no lo sacas en su momento" else null,
        )
      rows.forEach { (label, value) ->
        Row {
          Text(label, color = Color(0xFFD0D3D9), fontSize = 14.sp, lineHeight = 18.sp, modifier = Modifier.width(104.dp))
          Text(value, fontWeight = FontWeight.Bold, fontSize = 14.sp, lineHeight = 18.sp, modifier = Modifier.weight(1f))
        }
      }
      FlowRow(Modifier.padding(bottom = 8.dp)) {
        onGame?.let { TextButton(onClick = it) { Text("Ir al juego") } }
        val page =
          when (store) {
            "wow" -> id?.let { "Verlo en Wowhead" to "https://www.wowhead.com/es/achievement=$it" }
            "ff14" -> if (id != null && setUrl != null) "Verlo en Lodestone" to "${setUrl}detail/$id/" else null
            else -> null
          }
        page?.let { (label, url) -> TextButton(onClick = { uriHandler.openUri(url) }) { Text(label) } }
        val query = "$gameName ${t.name} ${if (store == "psn") "trofeo" else "logro"} guía"
        TextButton(onClick = { uriHandler.openUri("https://www.google.com/search?q=${query.encodeURLParameter()}") }) { Text("Buscar una guía") }
      }
    } }
  }
}

@Composable
private fun TrophyIcon(url: String?, size: Int, faded: Boolean = false) {
  Box(Modifier.size(size.dp).clip(RoundedCornerShape((size / 5).dp)).background(Palette.surfaceHigh), contentAlignment = Alignment.Center) {
    if (url != null) {
      AsyncImage(url, null, contentScale = ContentScale.Crop, modifier = Modifier.size(size.dp).alpha(if (faded) 0.45f else 1f))
    } else {
      Icon(Icons.Outlined.EmojiEvents, null, tint = if (faded) Palette.textQuiet else Palette.textMuted, modifier = Modifier.size((size / 2).dp))
    }
  }
}

/** Resumen: cuántos trofeos y logros tienes y los últimos. */
@Composable
fun TrophySummaryCard() {
  val app = LocalApp.current
  val data = rememberLoad(cache = "trophy-summary") { app.api.trophySummary() }
  val s = data.value ?: return
  var open by remember { mutableStateOf<RecentTrophy?>(null) }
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
          Modifier.fillMaxWidth().clip(RoundedCornerShape(6.dp)).clickable { if (r.item != null) open = r else app.openGame(r.gameId) }.padding(vertical = 3.dp),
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
  open?.let { r ->
    val item = r.item ?: return@let
    TrophyInfoSheet(item, r.setId ?: 0, r.store, r.url, r.game, Palette.accent, onGame = { open = null; app.openGame(r.gameId) }) { open = null }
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
