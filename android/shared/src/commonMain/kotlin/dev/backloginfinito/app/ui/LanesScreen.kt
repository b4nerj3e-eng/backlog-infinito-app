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
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.runtime.LaunchedEffect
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
  val data = rememberLoad(cache = "lanes") { app.api.lanes() }
  var finishing by remember { mutableStateOf<GameCard?>(null) }
  var suggestLane by remember { mutableStateOf<String?>(null) }
  var justFinished by remember { mutableStateOf<String?>(null) }
  val storeGames = rememberLoad(cache = "store-games") { app.api.newStoreGames() }
  val alerts = rememberLoad(cache = "alerts") { runCatching { app.api.alerts() }.getOrDefault(emptyList()) }
  var storeSheet by remember { mutableStateOf(false) }

  var layout by remember { mutableStateOf(app.prefs.lanesLayout) }

  // Los colores del fondo salen del juego que tienes en marcha
  val ambient = data.value?.let { l -> (playingLanes(l).firstOrNull() ?: l.lanes.firstOrNull { it.current != null })?.current }?.let { it.coverUrl ?: it.backgroundUrl }
  LaunchedEffect(ambient) { app.ambientUrl = ambient }

  PullToRefreshBox(isRefreshing = false, onRefresh = { data.reload() }) {
    BoxWithConstraints {
    val wide = maxWidth >= 900.dp
    val lanes = data.value
    LazyColumn(contentPadding = PaddingValues(bottom = LocalBottomSpace.current)) {
      item {
        ScreenTitle(
          "Carriles",
          subtitle = lanes?.let {
            listOfNotNull(
                playingLanes(it).size.takeIf { n -> n > 0 }?.let { n -> "$n jugando" },
                "${it.pending} pendientes",
                "${fmtThousands(it.remainingHours)} h",
              )
              .joinToString(" · ") + "\nFin del backlog: ${fmtMonthYear(it.endWithFullLanes)} · ${fmtHours(it.hoursPerDay)} al día"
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
          val playing = if (layout == "cards" || layout == "compact") playingLanes(lanes) else emptyList()
          if (playing.isNotEmpty()) {
            item(key = "playing") {
              PlayingCards(playing, withQueue = layout == "cards", onFinish = { finishing = it }, onReorder = { code, ids -> app.run { data.set(app.api.reorder(code, ids)) } })
            }
          }
          item(key = "notice") { NextNotice(lanes) { code -> suggestLane = code } }
          val waiting = lanes.lanes.filter { it !in playing }.sortedBy { it.waitingUntil ?: "" }
          when (layout) {
            "compact" ->
              item(key = "waiting") {
                AdaptiveColumns(waiting) { lane, m -> LaneCompactRow(lane, m, onFinish = { finishing = it }) }
              }
            "covers" ->
              item {
                // 2 por fila en el móvil; más en pantallas anchas (PC).
                androidx.compose.foundation.layout.BoxWithConstraints(Modifier.fillMaxWidth()) {
                  val cols = (maxWidth / 200.dp).toInt().coerceIn(2, 6)
                  Column {
                    lanes.lanes.chunked(cols).forEach { row ->
                      Row(Modifier.padding(horizontal = 20.dp, vertical = 6.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                        row.forEach { lane -> LaneCoverCard(lane, Modifier.weight(1f)) }
                        repeat(cols - row.size) { Spacer(Modifier.weight(1f)) }
                      }
                    }
                  }
                }
              }
            "timeline" -> item { LanesTimeline(lanes) }
            else ->
              items(waiting, key = { it.code }) { lane ->
                LaneCard(lane, onFinish = { finishing = it }, onReorder = { ids -> app.run { data.set(app.api.reorder(lane.code, ids)) } })
              }
          }
          // En pantallas anchas cabe también la línea de tiempo
          if (layout == "compact" && wide) {
            item(key = "timeline") {
              SectionTitle("Línea de tiempo", Modifier.padding(start = 20.dp, top = 22.dp, bottom = 4.dp))
              LanesTimeline(lanes)
            }
          }
        }
        data.errorMessage != null -> item { ErrorBox(data.errorMessage!!, onRetry = { data.reload() }) }
        else -> item { Loading() }
      }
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

/** Los carriles que estás jugando ya: los marcados «Jugando ahora» o, si no hay, los que no esperan turno. */
private fun playingLanes(out: LanesOut): List<LaneOut> {
  val marked = out.lanes.filter { it.current?.active == true }
  return marked.ifEmpty { out.lanes.filter { it.current != null && it.waitingUntil == null }.takeIf { it.size <= 3 }.orEmpty() }
}

/** Reparte los carriles en columnas según lo ancha que sea la pantalla. */
@Composable
private fun AdaptiveColumns(lanes: List<LaneOut>, content: @Composable (LaneOut, Modifier) -> Unit) {
  BoxWithConstraints(Modifier.fillMaxWidth().padding(horizontal = 20.dp)) {
    val cols = (maxWidth / 320.dp).toInt().coerceIn(1, 3)
    Column {
      lanes.chunked(cols).forEach { row ->
        Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
          row.forEach { content(it, Modifier.weight(1f)) }
          repeat(cols - row.size) { Spacer(Modifier.weight(1f)) }
        }
      }
    }
  }
}

/** Los juegos en marcha, cada uno con su imagen: uno solo se ve más grande; si caben, van lado a lado. */
@Composable
private fun PlayingCards(
  lanes: List<LaneOut>,
  withQueue: Boolean,
  onFinish: (GameCard) -> Unit,
  onReorder: (String, List<Int>) -> Unit,
) {
  BoxWithConstraints(Modifier.fillMaxWidth().padding(horizontal = 20.dp)) {
    val cols = if (maxWidth >= 600.dp) lanes.size.coerceIn(1, if (maxWidth >= 1000.dp) 3 else 2) else 1
    val height = if (lanes.size == 1) 270.dp else if (cols > 1) 230.dp else 176.dp
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
      lanes.chunked(cols).forEach { row ->
        Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
          row.forEach { lane ->
            Column(Modifier.weight(1f)) {
              PlayingCard(lane, Modifier.fillMaxWidth().height(height), big = lanes.size == 1, onFinish = onFinish)
              if (withQueue) LaneQueue(lane, onReorder = { onReorder(lane.code, it) })
            }
          }
          repeat(cols - row.size) { Spacer(Modifier.weight(1f)) }
        }
      }
    }
  }
}

@Composable
private fun PlayingCard(lane: LaneOut, modifier: Modifier, big: Boolean, onFinish: (GameCard) -> Unit) {
  val app = LocalApp.current
  val game = lane.current ?: return
  val color = Palette.parse(lane.color)
  val shape = RoundedCornerShape(24.dp)
  val long = game.name.length > 30
  Box(modifier.clip(shape).border(1.dp, Color.White.copy(alpha = 0.10f), shape).clickable { app.openGame(game.id) }) {
    Cover(game.backgroundUrl ?: game.coverUrl, game.name, Modifier.fillMaxSize(), corner = 0.dp, showName = false)
    Box(
      Modifier.fillMaxSize().background(
        Brush.verticalGradient(
          (if (big) 0.3f else 0.08f) to Color.Transparent,
          (if (big) 0.6f else 0.38f) to Palette.background.copy(alpha = 0.62f),
          0.8f to Palette.background.copy(alpha = 0.88f),
          1f to Palette.background.copy(alpha = 0.95f),
        )
      )
    )
    Column(Modifier.align(Alignment.BottomStart).padding(16.dp), verticalArrangement = Arrangement.spacedBy(11.dp)) {
      Row(verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
          Text(
            listOfNotNull(lane.code, game.subgenre?.label).joinToString(" · "),
            color = color,
            fontWeight = FontWeight.Medium,
            fontSize = 13.sp,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
          )
          Text(
            game.name,
            fontWeight = FontWeight.Bold,
            fontSize = if (big) 24.sp else if (long) 17.5.sp else 20.sp,
            lineHeight = if (big) 27.sp else if (long) 20.sp else 23.sp,
            // Los nombres largos se leen enteros
            maxLines = 3,
            overflow = TextOverflow.Ellipsis,
          )
          Text(
            listOfNotNull("Quedan ${fmtHours(game.remainingHours)}", game.end?.let { "acaba el ${fmtDayMonth(it)}" }).joinToString(" · "),
            color = Color(0xFFD8DADF),
            fontSize = 13.sp,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
          )
        }
        ActiveButton(game, color)
        RoundButton(Icons.Outlined.Check, "Terminado", { onFinish(game) }, size = 42.dp, background = Color.White.copy(alpha = 0.18f))
      }
      ProgressLine(progressOf(game), color, height = 5.dp)
    }
  }
}

/** Qué carril se libera antes y qué juego empieza entonces. */
@Composable
private fun NextNotice(lanes: LanesOut, onSuggest: (String) -> Unit) {
  val next = lanes.nextToFinish ?: return
  val app = LocalApp.current
  val color = Palette.parse(lanes.lanes.firstOrNull { it.code == next.code }?.color)
  Row(
    Modifier.padding(horizontal = 20.dp, vertical = 12.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(22.dp))
      .background(Palette.surface)
      .background(color.copy(alpha = 0.32f))
      .clickable(enabled = next.nextUp?.gameId != null) { next.nextUp?.gameId?.let { app.openGame(it) } }
      .padding(start = 14.dp, end = 12.dp, top = 11.dp, bottom = 11.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    Icon(Icons.Outlined.Schedule, contentDescription = null, tint = color, modifier = Modifier.size(22.dp))
    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
      Text("${next.code} se libera hacia el ${fmtDayMonth(next.end)}", color = Color(0xFFD8DADF), fontSize = 12.5.sp)
      Text(
        (next.nextUp?.game ?: next.nextGame)?.let { "Luego, $it" } ?: "No hay nada en cola",
        fontWeight = FontWeight.Medium,
        fontSize = 15.sp,
        lineHeight = 18.sp,
        maxLines = 3,
        overflow = TextOverflow.Ellipsis,
      )
      next.nextUp?.let { up ->
        Text(
          listOfNotNull(up.code, up.subgenre, up.hours?.let { fmtHours(it) }, up.end?.let { "hasta el ${fmtDate(it)}" }).joinToString(" · "),
          color = Color(0xFFD0D3D9),
          fontSize = 12.sp,
          lineHeight = 15.sp,
        )
      }
    }
    Box(
      Modifier.height(38.dp).clip(RoundedCornerShape(50)).background(color).clickable { onSuggest(next.code) }.padding(horizontal = 15.dp),
      contentAlignment = Alignment.Center,
    ) {
      Text("Sugerir", color = Palette.background, fontWeight = FontWeight.Bold, fontSize = 13.5.sp, maxLines = 1, softWrap = false)
    }
  }
}

private fun laneName(code: String) = code.removePrefix("C").toIntOrNull()?.let { "El carril $it" } ?: "El carril $code"

@Composable
private fun LaneCard(lane: LaneOut, onFinish: (GameCard) -> Unit, onReorder: (List<Int>) -> Unit) {
  val app = LocalApp.current
  val color = Palette.parse(lane.color)
  val current = lane.current
  val queue = lane.items.filter { !it.done }

  Column(
    Modifier.padding(horizontal = 20.dp, vertical = 6.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(22.dp))
      .background(Palette.surface)
      .background(tintBrush(color))
  ) {
    Row(
      Modifier.fillMaxWidth().clickable(enabled = current != null) { current?.let { app.openGame(it.id) } }.padding(12.dp),
      horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
      Cover(current?.coverUrl, current?.name ?: lane.code, Modifier.width(72.dp).height(96.dp))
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
          Text(current.name, style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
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
          ClashNotice(queue)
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
    LaneQueue(lane, onReorder)
  }
}

/** «Cola: 8 · 287 h…» que se despliega para ordenarla o quitar juegos. */
@Composable
private fun LaneQueue(lane: LaneOut, onReorder: (List<Int>) -> Unit) {
  val app = LocalApp.current
  val color = Palette.parse(lane.color)
  val queue = lane.items.filter { !it.done }
  var expanded by remember { mutableStateOf(false) }
  Column {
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

/** Juegos de este carril que coinciden en el tiempo con otro del mismo subgénero. */
@Composable
private fun ClashNotice(queue: List<GameCard>) {
  Column {
    val clashing = queue.filter { it.clashes.isNotEmpty() }
    if (clashing.isNotEmpty()) {
      // En amarillo: juegos de este carril que coinciden en el tiempo con otro
      // del mismo subgénero en otro carril. Ocultos tras un botón.
      var showClashes by remember { mutableStateOf(false) }
      WarningText(
        "${clashing.size} " + (if (clashing.size == 1) "aviso" else "avisos") + " de subgénero",
        Modifier.padding(top = 4.dp).clip(RoundedCornerShape(6.dp)).clickable { showClashes = !showClashes }.padding(vertical = 2.dp),
        trailing = if (showClashes) Icons.Outlined.KeyboardArrowUp else Icons.Outlined.KeyboardArrowDown,
        bold = true,
      )
      if (showClashes) clashing.forEach { g ->
        val c = g.clashes.first()
        WarningText(
          "${g.name} se juega a la vez que ${c.game} (${c.lane})" + (c.family?.let { ", los dos de $it" } ?: ", mismo subgénero"),
          Modifier.padding(top = 2.dp),
        )
      }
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
            item.name,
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
    Modifier.padding(horizontal = 20.dp, vertical = 5.dp)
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
    Box(Modifier.size(44.dp).clip(RoundedCornerShape(50)).background(Palette.glass).clickable { open = true }, contentAlignment = Alignment.Center) {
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
private fun LaneCompactRow(lane: LaneOut, modifier: Modifier, onFinish: (GameCard) -> Unit) {
  val app = LocalApp.current
  val color = Palette.parse(lane.color)
  val current = lane.current
  Row(
    modifier
      .padding(vertical = 5.dp)
      .clip(RoundedCornerShape(20.dp))
      .background(Palette.surface)
      .background(tintBrush(color))
      .clickable(enabled = current != null) { current?.let { app.openGame(it.id) } }
      .padding(start = 9.dp, top = 9.dp, bottom = 9.dp, end = 3.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    Cover(current?.coverUrl, current?.name ?: lane.code, Modifier.width(48.dp).height(64.dp), corner = 10.dp, showName = false)
    Spacer(Modifier.width(12.dp))
    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
      Text(
        current?.name ?: "Carril libre",
        fontWeight = FontWeight.Medium,
        fontSize = 15.5.sp,
        lineHeight = 18.5.sp,
        maxLines = 3,
        overflow = TextOverflow.Ellipsis,
      )
      Row {
        Text(lane.code, color = color, fontWeight = FontWeight.Bold, fontSize = 13.sp)
        Spacer(Modifier.width(8.dp))
        Text(
          when {
            current?.end == null -> "cola ${lane.pending}"
            lane.waitingUntil != null -> "${fmtDayMonth(lane.waitingUntil)} → ${fmtDate(current.end)}"
            else -> "fin ${fmtDate(current.end)}"
          },
          color = Color(0xFFD0D3D9),
          fontSize = 13.sp,
          maxLines = 1,
          overflow = TextOverflow.Ellipsis,
        )
      }
      val p = progressOf(current)
      if (p > 0f) ProgressLine(p, color, height = 3.dp)
    }
    if (current != null) {
      ActiveToggle(current, compact = true)
      IconButton(onClick = { onFinish(current) }, modifier = Modifier.size(42.dp)) {
        Icon(Icons.Outlined.Check, contentDescription = "Terminado", tint = Palette.textMuted)
      }
    }
  }
}

/** Botón redondo de «Jugando ahora» de las tarjetas grandes: relleno si está marcado. */
@Composable
private fun ActiveButton(card: GameCard, color: Color) {
  val app = LocalApp.current
  RoundButton(
    Icons.Filled.PlayArrow,
    if (card.active) "Jugando ahora (quitar)" else "Jugando ahora",
    onClick = { toggleActive(app, card) },
    size = 42.dp,
    background = if (card.active) color else Color.White.copy(alpha = 0.18f),
    tint = if (card.active) Palette.background else Palette.text,
  )
}

private fun toggleActive(app: AppState, card: GameCard) =
  app.run {
    app.api.setActive(card.id, !card.active)
    app.changed()
    app.toast(if (card.active) "${card.name} ya no sale en Hoy" else "${card.name} saldrá en Hoy")
  }

/** «Jugando ahora»: los juegos marcados salen en Hoy (Relleno). Puede haber varios. */
@Composable
private fun ActiveToggle(card: GameCard, compact: Boolean = false) {
  val app = LocalApp.current
  val toggle = { toggleActive(app, card) }
  if (compact) {
    IconButton(onClick = { toggle() }, modifier = Modifier.size(42.dp)) {
      Icon(Icons.Outlined.PlayArrow, contentDescription = "Jugando ahora", tint = if (card.active) Palette.good else Palette.textQuiet)
    }
  } else {
    SoftChip(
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
    Modifier.padding(horizontal = 20.dp, vertical = 8.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(16.dp))
      .background(Palette.surface)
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
    Modifier.padding(horizontal = 20.dp, vertical = 6.dp)
      .fillMaxWidth()
      .clip(androidx.compose.foundation.shape.RoundedCornerShape(14.dp))
      .background(Palette.warningBg)
      .padding(14.dp),
    verticalArrangement = Arrangement.spacedBy(4.dp),
  ) {
    WarningText(a.title, bold = true, fontSize = 15.sp)
    Text(a.text, color = Palette.text, fontSize = 12.5.sp)
  }
}
