package dev.backloginfinito.app.ui

import kotlinx.coroutines.launch
import androidx.compose.foundation.gestures.draggable
import androidx.compose.material.icons.outlined.ChevronRight
import androidx.compose.material.icons.outlined.ChevronLeft
import androidx.compose.foundation.background
import androidx.compose.ui.graphics.Brush
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.material.icons.outlined.ViewTimeline
import androidx.compose.material.icons.outlined.ViewAgenda
import androidx.compose.material.icons.outlined.GridView
import androidx.compose.material.icons.automirrored.outlined.ViewList
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Check
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.KeyboardArrowDown
import androidx.compose.material.icons.outlined.KeyboardArrowUp
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material.icons.outlined.ShoppingBag
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.GameCard
import dev.backloginfinito.app.data.LaneOut
import dev.backloginfinito.app.data.LanesOut

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LanesScreen() {
  val app = LocalApp.current
  val data = rememberLoad { app.api.lanes() }
  var finishing by remember { mutableStateOf<GameCard?>(null) }
  var suggestLane by remember { mutableStateOf<String?>(null) }
  var justFinished by remember { mutableStateOf<String?>(null) }
  val storeGames = rememberLoad { app.api.newStoreGames() }
  val alerts = rememberLoad { runCatching { app.api.alerts() }.getOrDefault(emptyList()) }
  var storeSheet by remember { mutableStateOf(false) }

  var layout by remember { mutableStateOf(app.prefs.lanesLayout) }

  PullToRefreshBox(isRefreshing = false, onRefresh = { data.reload() }) {
    val lanes = data.value
    LazyColumn(contentPadding = androidx.compose.foundation.layout.PaddingValues(bottom = 24.dp)) {
      item {
        ScreenTitle(
          "Carriles",
          subtitle = lanes?.let {
            "${fmtHours(it.hoursPerDay)} al día · " +
              (if (it.parallel in 1 until it.lanes.size) "${it.parallel} a la vez de ${it.lanes.size} carriles" else "${it.lanes.size} carriles")
          },
          trailing = {
            LanesLayoutPicker(layout) {
              layout = it
              app.prefs.lanesLayout = it
            }
          },
        )
      }
      when {
        lanes != null -> {
          alerts.value.orEmpty().forEach { a -> item(key = "alert-${a.key}") { AlertBanner(a) } }
          storeGames.value?.games?.takeIf { it.isNotEmpty() }?.let { news ->
            item { NewPurchasesBanner(news.size) { storeSheet = true } }
          }
          item { Summary(lanes) { code -> suggestLane = code } }
          when (layout) {
            "compact" -> items(lanes.lanes, key = { it.code }) { lane -> LaneCompactRow(lane, onFinish = { finishing = it }) }
            "covers" ->
              item {
                // 2 por fila en el móvil; más en pantallas anchas (PC).
                androidx.compose.foundation.layout.BoxWithConstraints(Modifier.fillMaxWidth()) {
                  val cols = (maxWidth / 200.dp).toInt().coerceIn(2, 6)
                  Column {
                    lanes.lanes.chunked(cols).forEach { row ->
                      Row(Modifier.padding(horizontal = 16.dp, vertical = 5.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        row.forEach { lane -> LaneCoverCard(lane, Modifier.weight(1f)) }
                        repeat(cols - row.size) { Spacer(Modifier.weight(1f)) }
                      }
                    }
                  }
                }
              }
            "timeline" -> item { LanesTimeline(lanes) }
            else ->
              items(lanes.lanes, key = { it.code }) { lane ->
                LaneCard(lane, onFinish = { finishing = it }, onReorder = { ids -> app.run { data.set(app.api.reorder(lane.code, ids)) } })
              }
          }
        }
        data.errorMessage != null -> item { ErrorBox(data.errorMessage!!, onRetry = { data.reload() }) }
        else -> item { Loading() }
      }
    }
  }

  finishing?.let { game ->
    FinishDialog(game.name, hours = game.hoursPlayed, onDismiss = { finishing = null }) { status, rating, review, hours, finishedOn ->
      finishing = null
      val code = lanes(data.value, game)
      app.run {
        data.set(app.api.finish(game.itemId!!, status, rating, review, hours, finishedOn))
        justFinished = game.name
        suggestLane = code
      }
    }
  }

  if (storeSheet) {
    ModalBottomSheet(onDismissRequest = { storeSheet = false }, containerColor = Palette.surface) {
      NewPurchasesSheet(
        storeGames.value?.games.orEmpty(),
        onAdd = { g ->
          storeSheet = false
          app.run {
            storeGames.set(app.api.storeGameHandled(g.id))
            app.searchFor(g.name)
          }
        },
        onIgnore = { g -> app.run { storeGames.set(app.api.storeGameHandled(g.id)) } },
      )
    }
  }

  suggestLane?.let { code ->
    ModalBottomSheet(
      onDismissRequest = {
        suggestLane = null
        justFinished = null
      },
      containerColor = Palette.surface,
    ) {
      SuggestionsSheet(code, justFinished) { gameId, now ->
        suggestLane = null
        justFinished = null
        app.run {
          data.set(app.api.addToLane(code, gameId, now))
          app.toast(if (now) "Ahora juegas a otro en $code" else "Añadido a la cola de $code")
        }
      }
    }
  }
}

@Composable
private fun Summary(lanes: LanesOut, onSuggest: (String) -> Unit) {
  Column(
    Modifier.padding(horizontal = 16.dp, vertical = 8.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(18.dp))
      .background(Palette.surface)
      .border(1.dp, Palette.outline, RoundedCornerShape(18.dp))
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
      Stat("Pendientes", lanes.pending.toString(), Modifier.weight(0.9f))
      Stat("Quedan", "${fmtThousands(lanes.remainingHours)} h", Modifier.weight(1.1f))
      Stat("Fin del backlog", fmtMonthYear(lanes.endWithFullLanes), Modifier.weight(1.4f))
    }
    lanes.nextToFinish?.let { next ->
      Row(
        Modifier.fillMaxWidth()
          .clip(RoundedCornerShape(12.dp))
          .background(Palette.warningBg)
          .clickable { onSuggest(next.code) }
          .padding(horizontal = 12.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
      ) {
        Icon(Icons.Outlined.Schedule, contentDescription = null, tint = Palette.warning, modifier = Modifier.size(18.dp))
        Text(
          "${laneName(next.code)} se libera antes: ${next.game} acaba hacia el ${fmtDate(next.end)}. " +
            (next.nextUp?.let { up ->
              val info = listOfNotNull(
                if (up.code == next.code) "mismo carril" else laneName(up.code).replace("El carril", "carril"),
                up.subgenre,
                up.hours?.let { fmtHours(it) },
                up.end?.let { "hasta el ${fmtDate(it)}" },
              ).joinToString(" · ")
              "Entonces empieza ${up.game} ($info)."
            } ?: next.nextGame?.let { "Luego entra $it." } ?: "No tiene nada en cola."),
          color = Palette.warning,
          fontSize = 13.sp,
          lineHeight = 17.sp,
          modifier = Modifier.weight(1f),
        )
        Text("Sugerir", color = Palette.warning, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
      }
    }
  }
}

private fun laneName(code: String) = code.removePrefix("C").toIntOrNull()?.let { "El carril $it" } ?: "El carril $code"

@Composable
private fun Stat(label: String, value: String, modifier: Modifier) {
  Column(modifier) {
    Text(label, color = Palette.textMuted, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
    Text(value, fontSize = 19.sp, fontWeight = FontWeight.Bold, maxLines = 1, softWrap = false)
  }
}

@Composable
private fun LaneCard(lane: LaneOut, onFinish: (GameCard) -> Unit, onReorder: (List<Int>) -> Unit) {
  val app = LocalApp.current
  val color = Palette.parse(lane.color)
  var expanded by remember { mutableStateOf(false) }
  val current = lane.current
  val queue = lane.items.filter { !it.done }

  Column(
    Modifier.padding(horizontal = 16.dp, vertical = 5.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(16.dp))
      .background(Palette.surface)
      .border(1.dp, Palette.outline, RoundedCornerShape(16.dp))
  ) {
    Row(
      Modifier.fillMaxWidth().clickable(enabled = current != null) { current?.let { app.openGame(it.id) } }.padding(12.dp),
      horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
      Cover(current?.coverUrl, current?.name ?: lane.code, Modifier.width(62.dp).height(84.dp))
      Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
          Dot(color)
          Text(lane.code, color = color, fontWeight = FontWeight.SemiBold, fontSize = 12.sp)
          current?.subgenre?.let {
            Text("· ${it.label}", color = Palette.textMuted, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
          }
        }
        if (current == null) {
          Text("Carril libre", style = MaterialTheme.typography.titleSmall)
          Text("Elige algo de la Reserva o la Wishlist.", color = Palette.textMuted, fontSize = 12.sp)
        } else {
          Text(current.name, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
          Text(
            listOfNotNull(
              current.platform,
              "${fmtHours(current.remainingHours)} restantes",
              lane.waitingUntil?.let { "empieza ${fmtDate(it)}" },
              "fin ${fmtDate(current.end)}",
            )
              .joinToString(" · "),
            color = Color(0xFFB4BAC6),
            fontSize = 12.sp,
          )
          val total = current.totalHours ?: 0.0
          val played = current.hoursPlayed ?: 0.0
          LinearProgressIndicator(
            progress = { if (total > 0) (played / total).toFloat().coerceIn(0f, 1f) else 0f },
            color = color,
            trackColor = Palette.surfaceHigh,
            drawStopIndicator = {},
            modifier = Modifier.fillMaxWidth().padding(top = 4.dp).height(4.dp).clip(RoundedCornerShape(2.dp)),
          )
          Text(
            queue.getOrNull(1)?.let { "Siguiente: ${it.name}" } ?: "Nada más en cola",
            color = Palette.textQuiet,
            fontSize = 11.5.sp,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
          )
          val clashing = queue.filter { it.clashes.isNotEmpty() }
          if (clashing.isNotEmpty()) {
            // En amarillo y con ⚠: juegos de este carril que coinciden en el tiempo con otro
            // del mismo subgénero en otro carril. Ocultos tras un botón.
            var showClashes by remember { mutableStateOf(false) }
            Text(
              "⚠ ${clashing.size} " + (if (clashing.size == 1) "aviso" else "avisos") + " de subgénero " + if (showClashes) "▴" else "▾",
              color = Palette.warning,
              fontSize = 11.5.sp,
              fontWeight = FontWeight.SemiBold,
              modifier = Modifier.padding(top = 4.dp).clip(RoundedCornerShape(6.dp)).clickable { showClashes = !showClashes }.padding(vertical = 2.dp),
            )
            if (showClashes) clashing.forEach { g ->
              val c = g.clashes.first()
              Text(
                "⚠ ${g.name} se juega a la vez que ${c.game} (${c.lane})" + (c.family?.let { ", los dos de $it" } ?: ", mismo subgénero"),
                color = Palette.warning,
                fontSize = 11.5.sp,
                modifier = Modifier.padding(top = 2.dp),
              )
            }
          }
        }
      }
    }
    // Botones en su fila y la cola debajo, a todo el ancho, para que nada se corte en el móvil.
    if (current != null) {
      Row(
        Modifier.fillMaxWidth().padding(horizontal = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.End),
        verticalAlignment = Alignment.CenterVertically,
      ) {
        ActiveToggle(current)
        OutlinedButton(
          onClick = { onFinish(current) },
          contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
        ) {
          Icon(Icons.Outlined.Check, contentDescription = null, modifier = Modifier.size(16.dp))
          Spacer(Modifier.width(6.dp))
          Text("Terminado", fontSize = 13.sp, maxLines = 1, softWrap = false)
        }
      }
    }
    TextButton(
      onClick = { expanded = !expanded },
      modifier = Modifier.fillMaxWidth().padding(start = 4.dp, end = 4.dp, bottom = 4.dp),
    ) {
      Text(
        "Cola: ${lane.pending} · ${fmtHours(lane.remainingHours)} · se vacía ${fmtMonthYear(lane.emptiesOn)}",
        color = Palette.textMuted,
        fontSize = 12.sp,
        maxLines = 2,
        overflow = TextOverflow.Ellipsis,
        modifier = Modifier.weight(1f),
      )
      Icon(
        if (expanded) Icons.Outlined.KeyboardArrowUp else Icons.Outlined.KeyboardArrowDown,
        contentDescription = null,
        tint = Palette.textMuted,
      )
    }
    if (expanded) {
      QueueList(queue, color, onReorder, onRemove = { item -> app.run { app.api.removeFromLane(item.itemId!!); app.changed() } })
    }
  }
}

@Composable
private fun QueueList(
  queue: List<GameCard>,
  color: Color,
  onReorder: (List<Int>) -> Unit,
  onRemove: (GameCard) -> Unit,
) {
  val app = LocalApp.current
  val ids = queue.mapNotNull { it.itemId }
  Column(Modifier.padding(start = 12.dp, end = 4.dp, bottom = 10.dp)) {
    queue.forEachIndexed { index, item ->
      Row(
        Modifier.fillMaxWidth().clickable { app.openGame(item.id) }.padding(vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
      ) {
        Text("${index + 1}", color = if (index == 0) color else Palette.textQuiet, fontWeight = FontWeight.Bold, modifier = Modifier.width(18.dp))
        Cover(item.coverUrl, item.name, Modifier.width(30.dp).height(40.dp), corner = 6.dp, showName = false)
        val clash = item.clashes.isNotEmpty()
        Column(Modifier.weight(1f)) {
          Text(
            (if (clash) "⚠ " else "") + item.name,
            color = if (clash) Palette.warning else Color.Unspecified,
            fontSize = 13.sp,
            fontWeight = FontWeight.SemiBold,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
            lineHeight = 16.sp,
          )
          Text(
            listOfNotNull(item.subgenre?.label, fmtHours(item.remainingHours), "fin ${fmtDate(item.end)}").joinToString(" · "),
            color = Palette.textMuted,
            fontSize = 11.5.sp,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
            lineHeight = 14.sp,
          )
        }
        // Botones pequeños para dejar sitio al título.
        SmallIconButton(Icons.Outlined.KeyboardArrowUp, "Subir", enabled = index > 0) {
          onReorder(ids.toMutableList().apply { add(index - 1, removeAt(index)) })
        }
        SmallIconButton(Icons.Outlined.KeyboardArrowDown, "Bajar", enabled = index < queue.lastIndex) {
          onReorder(ids.toMutableList().apply { add(index + 1, removeAt(index)) })
        }
        SmallIconButton(Icons.Outlined.Close, "Quitar de la cola") { onRemove(item) }
      }
    }
  }
}

@Composable
private fun SuggestionsSheet(code: String, finished: String?, onPick: (Int, Boolean) -> Unit) {
  val app = LocalApp.current
  val data = rememberLoad(code) { app.api.suggestions(code) }
  Column(Modifier.padding(horizontal = 20.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
    Text(
      if (finished != null) "$finished, hecho. ¿Qué sigue en ${laneName(code).lowercase()}?" else "Para la cola de ${laneName(code).lowercase()}",
      style = MaterialTheme.typography.titleMedium,
    )
    val out = data.value
    out?.current?.let { next ->
      Column(
        Modifier.fillMaxWidth()
          .clip(RoundedCornerShape(12.dp))
          .background(if (next.clashes.isEmpty()) Palette.surfaceHigh else Palette.warningBg)
          .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(2.dp),
      ) {
        Text("Ahora entra de la cola", color = Palette.textMuted, fontSize = 12.sp)
        Text(next.name, style = MaterialTheme.typography.titleSmall)
        Text(
          listOfNotNull(next.subgenre?.label, fmtHours(next.remainingHours), next.end?.let { "acaba ${fmtDate(it)}" }).joinToString(" · "),
          color = Palette.textMuted,
          fontSize = 12.sp,
        )
        next.clashes.forEach { c ->
          Text("Coincide con ${c.game} (${laneName(c.lane).lowercase()}), también ${c.family}", color = Palette.warning, fontSize = 12.sp)
        }
      }
    }
    if (finished != null && out?.current == null && out != null) {
      Text("La cola de este carril está vacía. Elige qué entra:", color = Palette.textMuted, fontSize = 12.5.sp)
    }
    Text(
      "Recomendados de la Reserva y la Wishlist" +
        (out?.busy?.takeIf { it.isNotEmpty() }?.let { ", sin repetir lo que juegas en otros carriles (${it.joinToString(", ")})." } ?: "."),
      color = Palette.textMuted,
      fontSize = 12.5.sp,
    )
    when {
      out != null && out.results.isEmpty() -> Text("No hay sugerencias.", color = Palette.textMuted)
      out != null ->
        LazyColumn {
          items(out.results, key = { it.id }) { g ->
            Row(
              Modifier.fillMaxWidth().padding(vertical = 8.dp),
              horizontalArrangement = Arrangement.spacedBy(12.dp),
              verticalAlignment = Alignment.CenterVertically,
            ) {
              Cover(g.coverUrl, g.name, Modifier.width(44.dp).height(60.dp), corner = 8.dp, showName = false)
              Column(Modifier.weight(1f)) {
                Text(g.name, style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Text(
                  listOfNotNull(g.subgenre?.label, fmtHours(g.estimateHours), if (g.source == "wishlist") "wishlist" else "reserva")
                    .joinToString(" · "),
                  color = Palette.textMuted,
                  fontSize = 12.sp,
                )
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                  TextButton(onClick = { onPick(g.id, true) }, contentPadding = PaddingValues(horizontal = 8.dp)) { Text("Jugar ya") }
                  TextButton(onClick = { onPick(g.id, false) }, contentPadding = PaddingValues(horizontal = 8.dp)) { Text("A la cola") }
                }
              }
            }
          }
        }
      data.errorMessage != null -> ErrorBox(data.errorMessage!!, onRetry = { data.reload() })
      else -> Loading()
    }
  }
}

private fun lanes(out: LanesOut?, game: GameCard): String? =
  out?.lanes?.firstOrNull { lane -> lane.items.any { it.itemId == game.itemId } }?.code

@Composable
private fun NewPurchasesBanner(count: Int, onOpen: () -> Unit) {
  Row(
    Modifier.padding(horizontal = 16.dp, vertical = 4.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(14.dp))
      .background(Palette.surfaceHigh)
      .clickable(onClick = onOpen)
      .padding(horizontal = 14.dp, vertical = 12.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(10.dp),
  ) {
    Icon(Icons.Outlined.ShoppingBag, contentDescription = null, tint = Palette.accent)
    Text(
      if (count == 1) "Tienes 1 juego nuevo en Steam" else "Tienes $count juegos nuevos en Steam",
      fontWeight = FontWeight.SemiBold,
      modifier = Modifier.weight(1f),
    )
    Text("Ver", color = Palette.accent, fontWeight = FontWeight.Bold)
  }
}

@Composable
private fun NewPurchasesSheet(
  games: List<dev.backloginfinito.app.data.StoreGame>,
  onAdd: (dev.backloginfinito.app.data.StoreGame) -> Unit,
  onIgnore: (dev.backloginfinito.app.data.StoreGame) -> Unit,
) {
  val uriHandler = androidx.compose.ui.platform.LocalUriHandler.current
  Column(Modifier.padding(horizontal = 20.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
    Text("Compras nuevas en Steam", style = MaterialTheme.typography.titleMedium)
    Text(
      "Decide si los quieres en la colección. Al añadir, se abre el buscador con el nombre.",
      color = Palette.textMuted,
      fontSize = 12.5.sp,
    )
    if (games.isEmpty()) Text("No hay nada pendiente.", color = Palette.textMuted)
    games.forEach { g ->
      Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(
          g.name,
          style = MaterialTheme.typography.titleSmall,
          maxLines = 2,
          overflow = TextOverflow.Ellipsis,
          modifier =
            Modifier.weight(1f).clickable(enabled = g.url != null) {
              g.url?.let { uriHandler.openUri(it) }
            },
        )
        TextButton(onClick = { onIgnore(g) }) { Text("Ignorar") }
        TextButton(onClick = { onAdd(g) }) { Text("Añadir") }
      }
    }
  }
}

@Composable
private fun SmallIconButton(icon: androidx.compose.ui.graphics.vector.ImageVector, label: String, enabled: Boolean = true, onClick: () -> Unit) {
  Box(
    Modifier.size(30.dp).clip(RoundedCornerShape(8.dp)).clickable(enabled = enabled, onClick = onClick),
    contentAlignment = Alignment.Center,
  ) {
    Icon(icon, contentDescription = label, modifier = Modifier.size(20.dp), tint = if (enabled) Palette.text else Palette.textQuiet)
  }
}

// ---------------------------------------------------------------- Otras vistas de Carriles

private val laneLayouts =
  listOf("cards" to "Tarjetas con cola", "compact" to "Lista compacta", "covers" to "Carátulas", "timeline" to "Línea de tiempo")

@Composable
private fun LanesLayoutPicker(value: String, onPick: (String) -> Unit) {
  var open by remember { mutableStateOf(false) }
  Box {
    Box(Modifier.clip(RoundedCornerShape(10.dp)).background(Palette.surface).clickable { open = true }.padding(9.dp)) {
      Icon(
        when (value) {
          "compact" -> Icons.AutoMirrored.Outlined.ViewList
          "covers" -> Icons.Outlined.GridView
          "timeline" -> Icons.Outlined.ViewTimeline
          else -> Icons.Outlined.ViewAgenda
        },
        contentDescription = "Vista",
        tint = Palette.text,
      )
    }
    androidx.compose.material3.DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
      laneLayouts.forEach { (key, text) ->
        androidx.compose.material3.DropdownMenuItem(
          text = { Text(text, fontWeight = if (key == value) FontWeight.Bold else FontWeight.Normal) },
          onClick = {
            open = false
            onPick(key)
          },
        )
      }
    }
  }
}

private fun progressOf(card: GameCard?): Float {
  val total = card?.totalHours ?: return 0f
  if (total <= 0) return 0f
  return ((card.hoursPlayed ?: 0.0) / total).toFloat().coerceIn(0f, 1f)
}

@Composable
private fun LaneCompactRow(lane: LaneOut, onFinish: (GameCard) -> Unit) {
  val app = LocalApp.current
  val color = Palette.parse(lane.color)
  val current = lane.current
  Row(
    Modifier.padding(horizontal = 16.dp, vertical = 3.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(12.dp))
      .background(Palette.surface)
      .clickable(enabled = current != null) { current?.let { app.openGame(it.id) } }
      .padding(end = 4.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    Box(Modifier.width(4.dp).height(60.dp).background(color))
    Spacer(Modifier.width(10.dp))
    Cover(current?.coverUrl, current?.name ?: lane.code, Modifier.width(36.dp).height(48.dp), corner = 6.dp, showName = false)
    Spacer(Modifier.width(10.dp))
    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
      Row(verticalAlignment = Alignment.CenterVertically) {
        Text(lane.code, color = color, fontWeight = FontWeight.Bold, fontSize = 12.sp)
        Spacer(Modifier.width(6.dp))
        Text(current?.name ?: "Vacío", fontWeight = FontWeight.SemiBold, fontSize = 13.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
      }
      LinearProgressIndicator(
        progress = { progressOf(current) },
        color = color,
        trackColor = Palette.surfaceHigh,
        drawStopIndicator = {},
        modifier = Modifier.fillMaxWidth().height(3.dp).clip(RoundedCornerShape(2.dp)),
      )
      Text(
        // Corto para que quepa en una línea: «5 ene → 13 mar 2027 · cola 8».
        listOfNotNull(
            when {
              current?.end == null -> null
              lane.waitingUntil != null -> "${fmtDayMonth(lane.waitingUntil)} → ${fmtDate(current.end)}"
              else -> "fin ${fmtDate(current.end)}"
            },
            "cola ${lane.pending}",
          )
          .joinToString(" · "),
        color = Palette.textMuted,
        fontSize = 11.5.sp,
        maxLines = 1,
        overflow = TextOverflow.Ellipsis,
      )
    }
    if (current != null) {
      ActiveToggle(current, compact = true)
      IconButton(onClick = { onFinish(current) }) { Icon(Icons.Outlined.Check, contentDescription = "Terminado", tint = Palette.textMuted) }
    }
  }
}

/** «Jugando ahora»: los juegos marcados salen en Hoy (Relleno). Puede haber varios. */
@Composable
private fun ActiveToggle(card: GameCard, compact: Boolean = false) {
  val app = LocalApp.current
  val toggle = {
    app.run {
      app.api.setActive(card.id, !card.active)
      app.changed()
      app.toast(if (card.active) "${card.name} ya no sale en Hoy" else "${card.name} saldrá en Hoy")
    }
  }
  if (compact) {
    IconButton(onClick = { toggle() }) {
      Icon(Icons.Outlined.PlayArrow, contentDescription = "Jugando ahora", tint = if (card.active) Palette.good else Palette.textQuiet)
    }
  } else {
    androidx.compose.material3.FilterChip(
      selected = card.active,
      onClick = { toggle() },
      label = { Text(if (card.active) "Jugando ahora" else "Jugar ahora", fontSize = 12.5.sp, maxLines = 1, softWrap = false) },
      leadingIcon = { Icon(Icons.Outlined.PlayArrow, contentDescription = null, modifier = Modifier.size(16.dp)) },
    )
  }
}

@Composable
private fun LaneCoverCard(lane: LaneOut, modifier: Modifier) {
  val app = LocalApp.current
  val color = Palette.parse(lane.color)
  val current = lane.current
  Box(
    modifier
      .aspectRatio(0.72f)
      .clip(RoundedCornerShape(14.dp))
      .border(2.dp, color, RoundedCornerShape(14.dp))
      .clickable(enabled = current != null) { current?.let { app.openGame(it.id) } }
  ) {
    Cover(current?.coverUrl, current?.name ?: lane.code, Modifier.fillMaxSize(), corner = 0.dp)
    if (current != null) {
      Box(Modifier.align(Alignment.TopEnd).padding(4.dp).clip(RoundedCornerShape(50)).background(Color(0xAA0B0D11))) {
        ActiveToggle(current, compact = true)
      }
    }
    Column(
      Modifier.align(Alignment.BottomStart)
        .fillMaxWidth()
        .background(Brush.verticalGradient(listOf(Color.Transparent, Color(0xEE0B0D11))))
        .padding(start = 10.dp, end = 10.dp, top = 28.dp, bottom = 10.dp),
      verticalArrangement = Arrangement.spacedBy(3.dp),
    ) {
      Text(lane.code + (current?.subgenre?.label?.let { " · $it" } ?: ""), color = color, fontWeight = FontWeight.Bold, fontSize = 11.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
      Text(current?.name ?: "Vacío", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 13.sp, maxLines = 2, overflow = TextOverflow.Ellipsis, lineHeight = 15.sp)
      LinearProgressIndicator(
        progress = { progressOf(current) },
        color = color,
        trackColor = Color(0x33FFFFFF),
        drawStopIndicator = {},
        modifier = Modifier.fillMaxWidth().height(3.dp).clip(RoundedCornerShape(2.dp)),
      )
      Text(current?.end?.let { "fin ${fmtDate(it)} · cola ${lane.pending}" } ?: "cola ${lane.pending}", color = Color(0xFFC9CED8), fontSize = 11.sp, maxLines = 1)
    }
  }
}

/** Diagrama de Gantt: cada carril es una fila y cada juego de su cola un bloque, de hoy hasta que se vacía. */
@Composable
private fun LanesTimeline(lanes: LanesOut) {
  val app = LocalApp.current
  val today = epochDay(lanes.today) ?: return
  val ends = lanes.lanes.flatMap { l -> l.items.filter { !it.done }.mapNotNull { epochDay(it.end) } }
  val last = (ends.maxOrNull() ?: (today + 90)).coerceAtLeast(today + 30)
  val dpPerDay = 2.2f
  val labelWidth = 44.dp
  val totalWidth = ((last - today + 20) * dpPerDay).dp
  // Primer día de cada mes entre hoy y el final, para las marcas de arriba.
  val ticks = buildList {
    val (y0, m0) = lanes.today.substring(0, 4).toInt() to lanes.today.substring(5, 7).toInt()
    var y = y0
    var m = m0 + 1
    while (true) {
      if (m > 12) {
        m = 1
        y++
      }
      val iso = "$y-${m.toString().padStart(2, '0')}-01"
      val day = epochDay(iso) ?: break
      if (day > last) break
      add(Triple(day, m, y))
      m++
    }
  }
  Column(
    Modifier.padding(horizontal = 16.dp, vertical = 8.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(16.dp))
      .background(Palette.surface)
      .border(1.dp, Palette.outline, RoundedCornerShape(16.dp))
      .padding(vertical = 10.dp)
  ) {
    val scroll = rememberScrollState()
    val scope = androidx.compose.runtime.rememberCoroutineScope()
    fun jump(dx: Int) = scope.launch { scroll.animateScrollTo((scroll.value + dx).coerceIn(0, scroll.maxValue)) }
    Row(Modifier.padding(start = 12.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
      Text(
        "De hoy a ${fmtMonthYear(lanes.endOfLastLane ?: lanes.endWithFullLanes)} · arrastra, desliza o usa las flechas",
        color = Palette.textMuted,
        fontSize = 12.sp,
        modifier = Modifier.weight(1f),
      )
      androidx.compose.material3.IconButton(onClick = { jump(-600) }, enabled = scroll.value > 0) {
        Icon(Icons.Outlined.ChevronLeft, contentDescription = "Antes", tint = Palette.text)
      }
      androidx.compose.material3.IconButton(onClick = { jump(600) }, enabled = scroll.value < scroll.maxValue) {
        Icon(Icons.Outlined.ChevronRight, contentDescription = "Después", tint = Palette.text)
      }
    }
    Row {
      // Columna fija con los códigos de carril
      Column(Modifier.width(labelWidth).padding(top = 22.dp)) {
        lanes.lanes.forEach { lane ->
          Box(Modifier.height(46.dp).fillMaxWidth(), contentAlignment = Alignment.Center) {
            Text(lane.code, color = Palette.parse(lane.color), fontWeight = FontWeight.Bold, fontSize = 13.sp)
          }
        }
      }
      // Con ratón: se puede arrastrar el diagrama (y la rueda con mayúsculas)
      val drag = androidx.compose.foundation.gestures.rememberDraggableState { d -> scroll.dispatchRawDelta(-d) }
      Box(
        Modifier.weight(1f)
          .horizontalScroll(scroll)
          .draggable(drag, androidx.compose.foundation.gestures.Orientation.Horizontal)
      ) {
        Column(Modifier.width(totalWidth)) {
          Box(Modifier.height(22.dp).fillMaxWidth()) {
            ticks.forEach { (day, m, y) ->
              Text(
                if (m == 1) "${shortMonth(m)} $y" else shortMonth(m),
                color = if (m == 1) Palette.text else Palette.textQuiet,
                fontSize = 10.5.sp,
                fontWeight = if (m == 1) FontWeight.Bold else FontWeight.Normal,
                modifier = Modifier.offset(x = ((day - today) * dpPerDay).dp + 2.dp),
              )
            }
          }
          lanes.lanes.forEach { lane ->
            val color = Palette.parse(lane.color)
            Box(Modifier.height(46.dp).fillMaxWidth()) {
              ticks.forEach { (day, _, _) ->
                Box(Modifier.offset(x = ((day - today) * dpPerDay).dp).width(1.dp).fillMaxHeight().background(Palette.outline))
              }
              lane.items.filter { !it.done }.forEachIndexed { i, g ->
                val start = (epochDay(g.start) ?: today).coerceAtLeast(today)
                val end = epochDay(g.end) ?: return@forEachIndexed
                val w = ((end - start).coerceAtLeast(1L) * dpPerDay).dp
                Box(
                  Modifier.offset(x = ((start - today) * dpPerDay).dp, y = 6.dp)
                    .width(w)
                    .height(34.dp)
                    .padding(end = 2.dp)
                    .clip(RoundedCornerShape(7.dp))
                    .background(color.copy(alpha = if (i == 0) 0.95f else if (i % 2 == 1) 0.5f else 0.35f))
                    .clickable { app.openGame(g.id) }
                    .padding(horizontal = 6.dp),
                  contentAlignment = Alignment.CenterStart,
                ) {
                  Text(
                    g.name,
                    color = if (i == 0) Palette.background else Palette.text,
                    fontSize = 11.sp,
                    fontWeight = if (i == 0) FontWeight.Bold else FontWeight.Medium,
                    maxLines = 1,
                    softWrap = false,
                    overflow = TextOverflow.Clip,
                  )
                }
              }
            }
          }
        }
      }
    }
  }
}


/** Aviso de algo que tienes que arreglar tú (token caducado…). */
@Composable
private fun AlertBanner(a: dev.backloginfinito.app.data.AlertOut) {
  Column(
    Modifier.padding(horizontal = 16.dp, vertical = 6.dp)
      .fillMaxWidth()
      .clip(androidx.compose.foundation.shape.RoundedCornerShape(14.dp))
      .background(Palette.warningBg)
      .padding(14.dp),
    verticalArrangement = Arrangement.spacedBy(4.dp),
  ) {
    Text("⚠ ${a.title}", color = Palette.warning, fontWeight = FontWeight.Bold)
    Text(a.text, color = Palette.text, fontSize = 12.5.sp)
  }
}
