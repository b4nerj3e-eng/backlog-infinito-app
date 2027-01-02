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
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.material.icons.outlined.Add
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Check
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Text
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
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.GameCard
import dev.backloginfinito.app.data.LaneOut
import dev.backloginfinito.app.data.LanesOut
import dev.backloginfinito.app.data.Upcoming

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LanesScreen() {
  val app = LocalApp.current
  val data = rememberLoad(cache = "lanes") { app.api.lanes() }
  val reserve = rememberLoad(cache = "reserve") { app.api.reserve() }
  val alerts = rememberLoad(cache = "alerts") { runCatching { app.api.alerts() }.getOrDefault(emptyList()) }
  var finishing by remember { mutableStateOf<GameCard?>(null) }
  // La hoja de sugerencias, con lo que se ha ido abriendo dentro
  var sheet by remember { mutableStateOf<List<SuggestPage>>(emptyList()) }
  // Con los huecos llenos: el juego que quieres meter y si es para jugarlo ya
  var swapping by remember { mutableStateOf<GameCard?>(null) }
  var layout by remember { mutableStateOf(app.prefs.lanesLayout) }
  var sagas by remember { mutableStateOf(false) }

  // Los colores del fondo salen del juego que tienes en marcha
  val ambient = data.value?.let { l -> (playingLanes(l).firstOrNull() ?: l.lanes.firstOrNull { it.current != null })?.current }?.let { it.coverUrl ?: it.backgroundUrl }
  LaunchedEffect(ambient) { app.ambientUrl = ambient }

  fun enter(game: GameCard, active: Boolean, replace: GameCard? = null) =
    app.run {
      data.set(app.api.enterSlot(game.id, active, replace?.id))
      sheet = emptyList()
      app.changed()
      app.toast(
        when {
          replace != null -> "Entra ${game.name} y ${replace.name} vuelve a su lista"
          active -> "Ahora juegas a ${game.name}"
          else -> "${game.name} ya está en un hueco"
        }
      )
    }

  val actions =
    SlotActions(
      free = data.value?.free ?: 0,
      enter = { g, active -> enter(g, active) },
      swap = { swapping = it },
      pin = { g ->
        app.run {
          reserve.set(app.api.pinNext(g.id))
          sheet = emptyList()
          app.changed()
          app.toast("${g.name} será el siguiente")
        }
      },
      snooze = { g, on ->
        app.run {
          reserve.set(app.api.snooze(g.id, on))
          sheet = sheet.dropLast(1)
          app.changed()
          app.toast(if (on) "No se propone ${g.name} durante un mes" else "${g.name} vuelve a proponerse")
        }
      },
    )

  PullToRefreshBox(isRefreshing = false, onRefresh = { data.reload(); reserve.reload() }) {
    BoxWithConstraints {
      // En el plegable abierto y en el PC: los huecos a la izquierda y la Reserva a la derecha
      val wide = maxWidth >= 680.dp
      val huge = maxWidth >= 1000.dp
      val lanes = data.value
      val suggest = { sheet = listOf(SuggestPage.Overview(null)) }

      val notice: LazyListScope.() -> Unit = { if (lanes != null && lanes.free == 0) item(key = "notice") { NextNotice(lanes, suggest) } }
      val slots: LazyListScope.() -> Unit = {
        item {
          ScreenTitle(
            "Carriles",
            subtitle = lanes?.let { headline(it) },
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
            item(key = "update") { UpdateBanner() }
            alerts.value.orEmpty().forEach { a -> item(key = "alert-${a.key}") { AlertBanner(a) } }
            when (layout) {
              "covers" -> {
                if (!wide) notice()
                item(key = "covers") { SlotCovers(lanes) }
              }
              "timeline" -> {
                if (!wide) notice()
                item(key = "timeline") { LanesTimeline(lanes) }
              }
              else -> {
                val playing = playingLanes(lanes).mapNotNull { it.current }
                val waiting = lanes.lanes.mapNotNull { it.current }.filter { it !in playing }
                if (playing.isNotEmpty()) item(key = "playing") { PlayingCards(playing) { finishing = it } }
                if (!wide) notice()
                if (waiting.isNotEmpty()) {
                  item(key = "waiting") {
                    SectionHead("Para intercalar", if (waiting.size == 1) "1 hueco" else "${waiting.size} huecos")
                    AdaptiveColumns(waiting) { game, m -> SlotTile(game, m) { finishing = it } }
                  }
                }
              }
            }
            if (lanes.free > 0) item(key = "free") { FreeSlot(lanes.free, suggest) }
            // En pantallas muy anchas cabe también la línea de tiempo
            if (huge && layout == "cards") {
              item(key = "timeline") {
                SectionHead("Línea de tiempo")
                LanesTimeline(lanes)
              }
            }
          }
          data.errorMessage != null -> item { ErrorBox(data.errorMessage!!, onRetry = { data.reload() }) }
          else -> item { Loading() }
        }
      }
      val pool = rememberReserveState()
      val pinned = reserve.value?.next.orEmpty()
      val reserveList: LazyListScope.() -> Unit = {
        reserveItems(
          reserve.value,
          pool,
          onOpen = { sheet = listOf(SuggestPage.Why(it)) },
          onNext = { ids -> app.run { reserve.set(app.api.setNext(ids)); app.changed() } },
          onPin = { g -> app.run { reserve.set(app.api.setNext(pinned.map { it.id } + g.id)); app.changed() } },
          onSagas = { sagas = true },
        )
      }
      val space = PaddingValues(bottom = LocalBottomSpace.current)
      if (wide) {
        Row {
          LazyColumn(Modifier.weight(1f), contentPadding = space, content = slots)
          LazyColumn(Modifier.weight(1f), contentPadding = space) {
            item { Spacer(Modifier.height(14.dp)) }
            notice()
            reserveList()
          }
        }
      } else {
        LazyColumn(contentPadding = space) {
          slots()
          if (lanes != null) reserveList()
        }
      }
    }
  }

  finishing?.let { game ->
    FinishDialog(game.name, hours = game.hoursPlayed, onDismiss = { finishing = null }) { status, rating, review, hours, finishedOn ->
      finishing = null
      app.run {
        data.set(app.api.finish(game.itemId!!, status, rating, review, hours, finishedOn))
        app.changed()
        sheet = listOf(SuggestPage.Overview(game.name))
      }
    }
  }

  if (sheet.isNotEmpty()) {
    SuggestSheet(sheet, actions, onOpen = { sheet = sheet + it }, onBack = { sheet = sheet.dropLast(1) }, onDismiss = { sheet = emptyList() })
  }

  if (sagas) SagasSheet { sagas = false }

  swapping?.let { game ->
    SwapDialog(game, data.value?.lanes.orEmpty().mapNotNull { it.current }, onDismiss = { swapping = null }) { out ->
      swapping = null
      enter(game, active = out.active, replace = out)
    }
  }
}

private fun headline(l: LanesOut): String {
  val playing = playingLanes(l).size
  val waiting = l.pending - playing
  return listOfNotNull(
      playing.takeIf { it > 0 }?.let { "$it jugando" },
      waiting.takeIf { it > 0 }?.let { "$it para intercalar" },
      l.free.takeIf { it > 0 }?.let { if (it == 1) "1 hueco libre" else "$it huecos libres" },
    )
    .joinToString(" · ") + "\n${l.waiting} pendientes · ${l.reserve} en la Reserva\n${fmtThousands(l.remainingHours)} h sin contar la Reserva, hasta ${fmtMonthYear(l.endWithFullLanes)} a ${fmtHours(l.hoursPerDay)} al día"
}

/** Los huecos que estás jugando ya: los marcados «Jugando ahora» o, si no hay, los que no esperan turno. */
private fun playingLanes(out: LanesOut): List<LaneOut> {
  val marked = out.lanes.filter { it.current?.active == true }
  return marked.ifEmpty { out.lanes.filter { it.current != null && it.waitingUntil == null }.takeIf { it.size <= 3 }.orEmpty() }
}

/** El color de un juego en Carriles: el de su subgénero. */
internal fun gameColor(subgenre: String?, name: String): Color = subgenre?.let { chipColor(it) } ?: colorFor(name)

internal val GameCard.color: Color
  get() = gameColor(subgenre?.label, name)

/** Título de sección con un dato a la derecha. */
@Composable
internal fun SectionHead(title: String, detail: String? = null, trailing: @Composable (() -> Unit)? = null) {
  Row(
    Modifier.fillMaxWidth().padding(start = 22.dp, end = 20.dp, top = 16.dp, bottom = 6.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    SectionTitle(title, Modifier.weight(1f))
    if (detail != null) Text(detail, color = Color(0xFFD0D3D9), fontSize = 13.sp)
    trailing?.invoke()
  }
}

/** Reparte los huecos en columnas según lo ancha que sea la pantalla. */
@Composable
private fun AdaptiveColumns(games: List<GameCard>, content: @Composable (GameCard, Modifier) -> Unit) {
  BoxWithConstraints(Modifier.fillMaxWidth().padding(horizontal = 20.dp)) {
    val cols = (maxWidth / 320.dp).toInt().coerceIn(1, 3)
    Column {
      games.chunked(cols).forEach { row ->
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
private fun PlayingCards(games: List<GameCard>, onFinish: (GameCard) -> Unit) {
  BoxWithConstraints(Modifier.fillMaxWidth().padding(horizontal = 20.dp)) {
    val cols = if (maxWidth >= 600.dp) games.size.coerceIn(1, if (maxWidth >= 1000.dp) 3 else 2) else 1
    val height = if (games.size == 1) 250.dp else if (cols > 1) 230.dp else 168.dp
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
      games.chunked(cols).forEach { row ->
        Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
          row.forEach { PlayingCard(it, Modifier.weight(1f).height(height), big = games.size == 1, onFinish = onFinish) }
          repeat(cols - row.size) { Spacer(Modifier.weight(1f)) }
        }
      }
    }
  }
}

@Composable
private fun PlayingCard(game: GameCard, modifier: Modifier, big: Boolean, onFinish: (GameCard) -> Unit) {
  val app = LocalApp.current
  val color = game.color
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
          KindAndPlatform(game)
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

/** Cuándo queda un hueco y qué entraría entonces de la Reserva. */
@Composable
private fun NextNotice(lanes: LanesOut, onSuggest: () -> Unit) {
  val next = lanes.nextToFinish ?: return
  val app = LocalApp.current
  val up = next.nextUp
  val color = up?.let { gameColor(it.subgenre, it.game) } ?: Palette.accent
  Column(
    Modifier.padding(horizontal = 20.dp, vertical = 12.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(22.dp))
      .background(Palette.surface)
      .background(color.copy(alpha = 0.32f))
      .clickable(enabled = up?.gameId != null) { up?.gameId?.let { app.openGame(it) } }
      .padding(start = 14.dp, end = 12.dp, top = 11.dp, bottom = 11.dp),
    verticalArrangement = Arrangement.spacedBy(9.dp),
  ) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
      Icon(Icons.Outlined.Schedule, contentDescription = null, tint = color, modifier = Modifier.size(22.dp))
      Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text("Queda un hueco hacia el ${fmtDayMonth(next.end)}", color = Color(0xFFD8DADF), fontSize = 12.5.sp)
        Text(
          up?.let { "Luego, ${it.game}" } ?: "No queda nada por jugar",
          fontWeight = FontWeight.Medium,
          fontSize = 15.sp,
          lineHeight = 18.sp,
          maxLines = 3,
          overflow = TextOverflow.Ellipsis,
        )
        if (up != null) {
          Text(
            listOfNotNull(up.subgenre, up.hours?.let { fmtHours(it) }, if (up.source == "pendientes") "de Pendientes" else "de la Reserva").joinToString(" · "),
            color = Color(0xFFD0D3D9),
            fontSize = 12.sp,
            lineHeight = 15.sp,
          )
        }
      }
      SuggestButton(color, onSuggest)
    }
    up?.why?.let { Text(it, color = Color(0xFFE4E6EA), fontSize = 13.sp, lineHeight = 17.5.sp) }
  }
}

@Composable
private fun SuggestButton(color: Color, onClick: () -> Unit) {
  Box(
    Modifier.height(38.dp).clip(RoundedCornerShape(50)).background(color).clickable(onClick = onClick).padding(horizontal = 15.dp),
    contentAlignment = Alignment.Center,
  ) {
    Text("Sugerir", color = Palette.background, fontWeight = FontWeight.Bold, fontSize = 13.5.sp, maxLines = 1, softWrap = false)
  }
}

/** «JRPG · Nintendo Switch»: el subgénero de su color y dónde lo juegas. */
@Composable
private fun KindAndPlatform(game: GameCard) {
  Text(
    buildAnnotatedString {
      withStyle(SpanStyle(color = game.color, fontWeight = FontWeight.Medium)) { append(game.subgenre?.label ?: "Sin subgénero") }
      game.platform?.let { append(" · $it") }
    },
    color = Color(0xFFD8DADF),
    fontSize = 13.sp,
    lineHeight = 16.sp,
    maxLines = 2,
    overflow = TextOverflow.Ellipsis,
  )
}

/** Uno de los juegos para intercalar. */
@Composable
private fun SlotTile(game: GameCard, modifier: Modifier, onFinish: (GameCard) -> Unit) {
  val app = LocalApp.current
  val color = game.color
  Row(
    modifier
      .padding(vertical = 5.dp)
      .clip(RoundedCornerShape(20.dp))
      .background(Palette.surface)
      .background(tintBrush(color))
      .clickable { app.openGame(game.id) }
      .padding(start = 9.dp, top = 9.dp, bottom = 9.dp, end = 3.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    Cover(game.coverUrl, game.name, Modifier.width(48.dp).height(64.dp), corner = 10.dp, showName = false)
    Spacer(Modifier.width(12.dp))
    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
      Text(game.name, fontWeight = FontWeight.Medium, fontSize = 15.5.sp, lineHeight = 18.5.sp, maxLines = 3, overflow = TextOverflow.Ellipsis)
      KindAndPlatform(game)
      val started = (game.hoursPlayed ?: 0.0) > 0
      Text(
        when {
          game.remainingHours == null -> if (started) "Empezado" else "Sin empezar"
          started -> "Empezado, quedan ${fmtHours(game.remainingHours)}"
          else -> "Sin empezar, ${fmtHours(game.remainingHours)}"
        },
        color = Color(0xFFD0D3D9),
        fontSize = 13.sp,
      )
      val p = progressOf(game)
      if (p > 0f) ProgressLine(p, color, height = 3.dp)
      game.clashes.firstOrNull()?.let { WarningText("Coincide con ${it.game}, también ${it.family}") }
    }
    ActiveToggle(game)
    IconButton(onClick = { onFinish(game) }, modifier = Modifier.size(42.dp)) {
      Icon(Icons.Outlined.Check, contentDescription = "Terminado", tint = Palette.textMuted)
    }
  }
}

/** Los huecos sin juego, todos en una fila. */
@Composable
private fun FreeSlot(free: Int, onSuggest: () -> Unit) {
  val stroke = Color.White.copy(alpha = 0.34f)
  Row(
    Modifier.padding(horizontal = 20.dp, vertical = 5.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(20.dp))
      .background(Palette.surface.copy(alpha = 0.5f))
      .drawBehind {
        val w = 1.5.dp.toPx()
        drawRoundRect(
          stroke,
          topLeft = Offset(w / 2, w / 2),
          size = Size(size.width - w, size.height - w),
          cornerRadius = CornerRadius(20.dp.toPx()),
          style = Stroke(w, pathEffect = PathEffect.dashPathEffect(floatArrayOf(6.dp.toPx(), 5.dp.toPx()))),
        )
      }
      .clickable(onClick = onSuggest)
      .padding(9.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    Box(Modifier.width(48.dp).height(64.dp).clip(RoundedCornerShape(10.dp)).background(Palette.glass), contentAlignment = Alignment.Center) {
      Icon(Icons.Outlined.Add, contentDescription = null, tint = Palette.text)
    }
    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
      Text(if (free == 1) "Hueco libre" else "$free huecos libres", fontWeight = FontWeight.Medium, fontSize = 15.5.sp)
      Text("Elige qué entra cuando quieras", color = Color(0xFFD0D3D9), fontSize = 13.sp, lineHeight = 16.sp)
    }
    SuggestButton(Palette.accent, onSuggest)
  }
}

/** Saca un juego de su hueco: vuelve a Pendientes o a la Reserva, de donde saliera. */
internal fun backToReserva(app: AppState, itemId: Int, name: String) =
  app.run {
    app.api.removeFromLane(itemId)
    app.changed()
    app.toast("$name vuelve a su lista")
  }

// ---------------------------------------------------------------- Otras vistas de Carriles

private val laneLayouts = listOf("cards" to "Tarjetas", "covers" to "Carátulas", "timeline" to "Línea de tiempo")

@Composable
private fun LanesLayoutPicker(value: String, onPick: (String) -> Unit) {
  var open by remember { mutableStateOf(false) }
  Box {
    Box(Modifier.size(44.dp).clip(RoundedCornerShape(50)).background(Palette.glass).clickable { open = true }, contentAlignment = Alignment.Center) {
      Icon(
        when (value) {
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

/** «Jugando ahora»: pasa un juego de los de intercalar a los que juegas de verdad, y sale en Hoy. */
@Composable
private fun ActiveToggle(card: GameCard) {
  val app = LocalApp.current
  IconButton(onClick = { toggleActive(app, card) }, modifier = Modifier.size(42.dp)) {
    Icon(Icons.Outlined.PlayArrow, contentDescription = "Jugando ahora", tint = if (card.active) Palette.good else Palette.textMuted)
  }
}

@Composable
private fun SlotCovers(lanes: LanesOut) {
  BoxWithConstraints(Modifier.fillMaxWidth()) {
    // 2 por fila en el móvil; más en pantallas anchas (PC).
    val cols = (maxWidth / 200.dp).toInt().coerceIn(2, 6)
    Column {
      lanes.lanes.mapNotNull { it.current }.sortedByDescending { it.active }.chunked(cols).forEach { row ->
        Row(Modifier.padding(horizontal = 20.dp, vertical = 6.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
          row.forEach { SlotCover(it, Modifier.weight(1f)) }
          repeat(cols - row.size) { Spacer(Modifier.weight(1f)) }
        }
      }
    }
  }
}

@Composable
private fun SlotCover(current: GameCard, modifier: Modifier) {
  val app = LocalApp.current
  val color = current.color
  Box(
    modifier
      .aspectRatio(0.72f)
      .clip(RoundedCornerShape(14.dp))
      .border(2.dp, color, RoundedCornerShape(14.dp))
      .clickable { app.openGame(current.id) }
  ) {
    Cover(current.coverUrl, current.name, Modifier.fillMaxSize(), corner = 0.dp)
    Box(Modifier.align(Alignment.TopEnd).padding(4.dp).clip(RoundedCornerShape(50)).background(Color(0xAA0B0D11))) {
      ActiveToggle(current)
    }
    Column(
      Modifier.align(Alignment.BottomStart)
        .fillMaxWidth()
        .background(Brush.verticalGradient(listOf(Color.Transparent, Color(0xEE0B0D11))))
        .padding(start = 10.dp, end = 10.dp, top = 28.dp, bottom = 10.dp),
      verticalArrangement = Arrangement.spacedBy(3.dp),
    ) {
      Text(current.subgenre?.label ?: "Sin subgénero", color = color, fontWeight = FontWeight.Bold, fontSize = 11.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
      Text(current.name, color = Color.White, fontWeight = FontWeight.Bold, fontSize = 13.sp, maxLines = 2, overflow = TextOverflow.Ellipsis, lineHeight = 15.sp)
      LinearProgressIndicator(
        progress = { progressOf(current) },
        color = color,
        trackColor = Color(0x33FFFFFF),
        drawStopIndicator = {},
        modifier = Modifier.fillMaxWidth().height(3.dp).clip(RoundedCornerShape(2.dp)),
      )
      Text(
        listOfNotNull(current.platform, current.end?.let { "fin ${fmtDate(it)}" } ?: "Sin duración").joinToString(" · "),
        color = Color(0xFFC9CED8),
        fontSize = 11.sp,
        lineHeight = 14.sp,
        maxLines = 2,
      )
    }
  }
}

/** Diagrama de Gantt: cada hueco es una fila, con su juego y lo que iría entrando de la Reserva. */
@Composable
private fun LanesTimeline(lanes: LanesOut) {
  val app = LocalApp.current
  val today = epochDay(lanes.today) ?: return
  val ends = lanes.lanes.flatMap { l -> listOf(l.current?.end).plus(l.upcoming.map { it.end }).mapNotNull { epochDay(it) } }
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
      // Columna fija con el número de hueco
      Column(Modifier.width(labelWidth).padding(top = 22.dp)) {
        lanes.lanes.forEachIndexed { n, _ ->
          Box(Modifier.height(46.dp).fillMaxWidth(), contentAlignment = Alignment.Center) {
            Text("${n + 1}", color = Palette.textMuted, fontWeight = FontWeight.Bold, fontSize = 13.sp)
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
            val current = lane.current?.let { Upcoming(it.id, it.name, it.subgenre?.label, it.start, it.end) }
            Box(Modifier.height(46.dp).fillMaxWidth()) {
              ticks.forEach { (day, _, _) ->
                Box(Modifier.offset(x = ((day - today) * dpPerDay).dp).width(1.dp).fillMaxHeight().background(Palette.outline))
              }
              (listOfNotNull(current) + lane.upcoming).forEach { g ->
                val color = gameColor(g.subgenre, g.name)
                val mine = g === current
                val start = (epochDay(g.start) ?: today).coerceAtLeast(today)
                val end = epochDay(g.end) ?: return@forEach
                val w = ((end - start).coerceAtLeast(1L) * dpPerDay).dp
                Box(
                  Modifier.offset(x = ((start - today) * dpPerDay).dp, y = 6.dp)
                    .width(w)
                    .height(34.dp)
                    .padding(end = 2.dp)
                    .clip(RoundedCornerShape(7.dp))
                    .background(color.copy(alpha = if (mine) 0.95f else 0.4f))
                    .clickable { app.openGame(g.id) }
                    .padding(horizontal = 6.dp),
                  contentAlignment = Alignment.CenterStart,
                ) {
                  Text(
                    g.name,
                    color = if (mine) Palette.background else Palette.text,
                    fontSize = 11.sp,
                    fontWeight = if (mine) FontWeight.Bold else FontWeight.Medium,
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
