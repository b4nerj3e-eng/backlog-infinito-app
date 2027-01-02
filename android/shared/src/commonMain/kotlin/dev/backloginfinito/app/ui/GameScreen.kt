package dev.backloginfinito.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.material.icons.outlined.Image
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material.icons.outlined.Check
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import coil3.compose.AsyncImage
import dev.backloginfinito.app.data.GameDetail
import dev.backloginfinito.app.data.storeLabel
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

private val statuses = listOf("pendiente", "jugando", "pausado", "terminado", "completado", "abandonado")

@Composable
fun GameScreen(gameId: Int, onBack: () -> Unit) {
  val app = LocalApp.current
  val data = rememberLoad(gameId, cache = "game") { app.api.game(gameId) }
  val game = data.value
  when {
    game != null -> GameContent(game, onBack, onChange = { data.set(it); app.changed() })
    data.errorMessage != null ->
      Column {
        BackButton(onBack)
        ErrorBox(data.errorMessage!!, onRetry = { data.reload() })
      }
    else ->
      Column {
        BackButton(onBack)
        Loading()
      }
  }
}

@Composable
private fun BackButton(onBack: () -> Unit, modifier: Modifier = Modifier) {
  RoundButton(
    Icons.AutoMirrored.Outlined.ArrowBack,
    "Volver",
    onBack,
    modifier.statusBarsPadding().padding(start = 16.dp, top = 10.dp),
    background = overImage,
  )
}

/** Fondo de los botones que van encima de una imagen. */
private val overImage: Color
  get() = Palette.background.copy(alpha = 0.55f)

/** IGDB da géneros y temas en inglés. Se traduce lo que se lee; el filtro sigue usando el original. */
private val genreNames =
  mapOf(
    "Adventure" to "Aventura",
    "Role-playing (RPG)" to "Rol",
    "Turn-based strategy (TBS)" to "Estrategia por turnos",
    "Real Time Strategy (RTS)" to "Estrategia en tiempo real",
    "Strategy" to "Estrategia",
    "Tactical" to "Táctico",
    "Hack and slash/Beat 'em up" to "Hack and slash",
    "Fighting" to "Lucha",
    "Shooter" to "Disparos",
    "Platform" to "Plataformas",
    "Puzzle" to "Puzle",
    "Racing" to "Carreras",
    "Sport" to "Deportes",
    "Simulator" to "Simulación",
    "Music" to "Música",
    "Visual Novel" to "Novela visual",
    "Card & Board Game" to "Cartas y tablero",
    "Point-and-click" to "Aventura gráfica",
    "Action" to "Acción",
    "Fantasy" to "Fantasía",
    "Science fiction" to "Ciencia ficción",
    "Horror" to "Terror",
    "Survival" to "Supervivencia",
    "Historical" to "Histórico",
    "Stealth" to "Sigilo",
    "Comedy" to "Comedia",
    "Drama" to "Drama",
    "Mystery" to "Misterio",
    "Open world" to "Mundo abierto",
    "Warfare" to "Bélico",
    "Romance" to "Romance",
    "Kids" to "Infantil",
    "Business" to "Gestión",
    "Educational" to "Educativo",
  )

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun GameContent(game: GameDetail, onBack: () -> Unit, onChange: (GameDetail) -> Unit) {
  val app = LocalApp.current
  val uriHandler = LocalUriHandler.current
  val laneColor = game.subgenre?.let { chipColor(it.label) } ?: Palette.good
  var viewer by remember { mutableStateOf<Int?>(null) }
  var hoursDialog by remember { mutableStateOf(false) }
  var estimateDialog by remember { mutableStateOf(false) }
  var subgenreMenu by remember { mutableStateOf(false) }
  var statusMenu by remember { mutableStateOf(false) }
  var editSheet by remember { mutableStateOf(false) }
  var addSheet by remember { mutableStateOf(false) }
  var coverSheet by remember { mutableStateOf(false) }
  var rematchSheet by remember { mutableStateOf(false) }
  var moreMenu by remember { mutableStateOf(false) }
  var storeSheet by remember { mutableStateOf(false) }
  var afterSheet by remember { mutableStateOf(false) }
  var sessionDialog by remember { mutableStateOf(false) }
  var sessionsVersion by remember { mutableStateOf(0) }
  var finishDialog by remember { mutableStateOf(false) }
  val subgenres = rememberLoad(cache = "subgenres") { app.api.subgenres() }

  fun patch(vararg pairs: Pair<String, Any?>) {
    val body = buildJsonObject {
      pairs.forEach { (k, v) ->
        when (v) {
          null -> put(k, JsonNull)
          is Boolean -> put(k, v)
          is Number -> put(k, v)
          else -> put(k, JsonPrimitive(v.toString()))
        }
      }
    }
    app.run { onChange(app.api.patchEntry(game.id, body)) }
  }

  SelectionContainer { Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
    // Cabecera
    Box(Modifier.fillMaxWidth().height(350.dp)) {
      val bg = game.backgroundUrl ?: game.screenshots.firstOrNull()
      if (bg != null || game.coverUrl != null) {
        AsyncImage(
          bg ?: game.coverUrl,
          null,
          contentScale = ContentScale.Crop,
          // La imagen se funde con el fondo en vez de cortarse
          modifier =
            Modifier.fillMaxSize().graphicsLayer { compositingStrategy = CompositingStrategy.Offscreen }.drawWithContent {
              drawContent()
              drawRect(Brush.verticalGradient(0.3f to Color.Black, 0.65f to Color.Black.copy(alpha = 0.42f), 1f to Color.Transparent), blendMode = BlendMode.DstIn)
            },
        )
      }
      Box(Modifier.fillMaxSize().background(Brush.verticalGradient(0f to Palette.background.copy(alpha = 0.45f), 0.35f to Color.Transparent)))
      BackButton(onBack)
      Row(
        Modifier.align(Alignment.TopEnd).statusBarsPadding().padding(end = 16.dp, top = 10.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
      ) {
        RoundButton(Icons.Outlined.Edit, "Editar", { editSheet = true }, background = overImage)
        // Lo que se usa poco va en el menú de los tres puntos
        Box {
          RoundButton(Icons.Outlined.MoreVert, "Más opciones", { moreMenu = true }, background = overImage)
          DropdownMenu(expanded = moreMenu, onDismissRequest = { moreMenu = false }) {
            game.rommUrl?.let { url ->
              DropdownMenuItem(
                leadingIcon = { Icon(androidx.compose.material.icons.Icons.Outlined.PlayArrow, contentDescription = null) },
                text = { Text("Abrir en RoMM" + (game.rommPlatform?.let { " ($it)" } ?: "")) },
                onClick = { moreMenu = false; uriHandler.openUri(url) },
              )
            }
            DropdownMenuItem(
              leadingIcon = { Icon(Icons.Outlined.Image, contentDescription = null) },
              text = { Text("Cambiar portada") },
              onClick = { moreMenu = false; coverSheet = true },
            )
            DropdownMenuItem(
              leadingIcon = { Icon(Icons.Outlined.Refresh, contentDescription = null) },
              text = { Text("Actualizar datos (IGDB, HLTB)") },
              onClick = {
                moreMenu = false
                app.toast("Actualizando datos de ${game.name}…")
                app.run { onChange(app.api.refreshGame(game.id)); app.toast("Datos actualizados") }
              },
            )
            val linked = game.entry?.storePlaytime
            if (linked != null) {
              DropdownMenuItem(
                text = { Text("Las horas de ${storeLabel(linked.store)} no son de este juego") },
                onClick = {
                  moreMenu = false
                  app.run { onChange(app.api.unlinkStore(game.id)); app.changed(); app.toast("Enlace quitado") }
                },
              )
            } else if (game.mine) {
              DropdownMenuItem(text = { Text("Coger las horas de PlayStation o Steam") }, onClick = { moreMenu = false; storeSheet = true })
            }
            if (!game.relleno) DropdownMenuItem(text = { Text("Va después de otro juego…") }, onClick = { moreMenu = false; afterSheet = true })
            DropdownMenuItem(
              text = { Text("¿No es este juego? Corregir en IGDB") },
              onClick = { moreMenu = false; rematchSheet = true },
            )
          }
        }
      }
    }
    Row(
      Modifier.padding(horizontal = 20.dp).offset(y = (-150).dp),
      verticalAlignment = Alignment.Bottom,
      horizontalArrangement = Arrangement.spacedBy(16.dp),
    ) {
      Cover(
        game.coverUrl,
        game.name,
        Modifier.width(120.dp).height(160.dp).shadow(18.dp, RoundedCornerShape(16.dp)).clickable { coverSheet = true },
        corner = 16.dp,
      )
      Column(Modifier.padding(bottom = 2.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(
          game.name,
          fontWeight = FontWeight.Bold,
          fontSize = if (game.name.length > 26) 23.sp else 28.sp,
          lineHeight = if (game.name.length > 26) 26.sp else 31.sp,
        )
        Text(
          listOf(year(game.releaseDate), game.developers.firstOrNull().orEmpty()).filter { it.isNotBlank() }.joinToString(" · "),
          color = Color(0xFFD0D3D9),
          fontSize = 14.sp,
        )
        Box {
          Text(
            game.subgenre?.label ?: "Elegir subgénero",
            color = laneColor,
            fontWeight = FontWeight.Medium,
            fontSize = 14.sp,
            modifier = Modifier.clip(RoundedCornerShape(8.dp)).clickable { subgenreMenu = true }.padding(vertical = 3.dp),
          )
            DropdownMenu(expanded = subgenreMenu, onDismissRequest = { subgenreMenu = false }) {
              game.subgenre?.let { sg ->
                DropdownMenuItem(
                  text = { Text("Ver todos los de ${sg.label}", fontWeight = FontWeight.SemiBold) },
                  onClick = { subgenreMenu = false; app.openFilter(dev.backloginfinito.app.data.GameFilter(title = sg.label, subgenreId = sg.id)) },
                )
                HorizontalDivider()
              }
              subgenres.value?.forEach { s ->
                DropdownMenuItem(text = { Text(s.label) }, onClick = { subgenreMenu = false; patch("subgenre_id" to s.id) })
              }
              DropdownMenuItem(text = { Text("Sin subgénero") }, onClick = { subgenreMenu = false; patch("clear_subgenre" to true) })
            }
        }
      }
    }

    Column(Modifier.offset(y = (-134).dp), verticalArrangement = Arrangement.spacedBy(24.dp)) {
      // Tu partida
      Column(Modifier.padding(horizontal = 20.dp).fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        val endless = game.endless
        val played = maxOf(game.entry?.hoursPlayed ?: 0.0, if (endless) game.loggedHours else 0.0)
        val total = game.estimateHours
        val over = game.status in listOf("terminado", "completado", "abandonado")
        Row(verticalAlignment = Alignment.CenterVertically) {
          Row(Modifier.weight(1f).clip(RoundedCornerShape(8.dp)).clickable(enabled = !endless) { estimateDialog = true }, verticalAlignment = Alignment.Bottom) {
            // Lo que ya no vas a jugar no tiene horas por jugar: cuentan las que le echaste
            Text(
              if (!over && !endless) fmtHours(game.remainingHours) else if (played > 0) fmtHours(played) else "Sin horas",
              fontWeight = FontWeight.Bold,
              fontSize = 30.sp,
            )
            Text(if (!over && !endless) " por jugar" else if (played > 0) " jugadas" else " apuntadas", color = Color(0xFFD0D3D9), fontSize = 16.sp, modifier = Modifier.padding(bottom = 4.dp))
          }
          Box {
            Text(
              statusLabel(game.status),
              maxLines = 1,
              softWrap = false,
              fontWeight = FontWeight.Medium,
              fontSize = 13.5.sp,
              modifier = Modifier.clip(RoundedCornerShape(50)).background(Palette.glass).clickable { statusMenu = true }.padding(horizontal = 14.dp, vertical = 8.dp),
            )
            DropdownMenu(expanded = statusMenu, onDismissRequest = { statusMenu = false }) {
              statuses.forEach { s ->
                DropdownMenuItem(text = { Text(statusLabel(s)) }, onClick = { statusMenu = false; patch("status" to s) })
              }
            }
          }
        }
        val synced = game.entry?.storePlaytime?.takeIf { game.entry?.playtimeSource == "auto" }?.let { "sincronizado con ${storeLabel(it.store)}" }
        if (endless) synced?.let { Text(it.replaceFirstChar(Char::uppercase), color = Palette.textMuted, fontSize = 13.sp) }
        else ProgressLine(if (game.status == "terminado" || game.status == "completado") 1f else if (total != null && total > 0) (played / total).toFloat().coerceIn(0f, 1f) else 0f, laneColor)
        if (!endless) Text(
          (if (over) (if (total != null) "Suele durar ${fmtHours(total)}" else "Sin duración conocida") else "${fmtHours(played)} de ${fmtHours(total)}") + durationSource(game) +
            (synced?.let { " · $it" } ?: ""),
          color = Palette.textMuted,
          fontSize = 13.sp,
          modifier = Modifier.clickable { estimateDialog = true },
        )
        if (over && played == 0.0 && game.inCollection) {
          Text(
            "Buscar sus horas en PlayStation o Steam",
            color = laneColor,
            fontSize = 13.5.sp,
            fontWeight = FontWeight.Medium,
            modifier = Modifier.clip(RoundedCornerShape(8.dp)).clickable { storeSheet = true }.padding(vertical = 4.dp),
          )
        }
        // Dos acciones a la vista: apuntar lo jugado y terminar (o añadir). Editar está en el lápiz de arriba.
        val lane = game.lane
        val finished = game.status == "terminado" || game.status == "completado"
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
          if (game.mine) {
            PillButton("Apuntar sesión", Icons.Outlined.PlayArrow, { sessionDialog = true }, Modifier.weight(1.25f), color = laneColor)
          }
          if ((lane != null && !lane.done) || (game.inCollection && !finished)) {
            PillButton("Terminado", Icons.Outlined.Check, { finishDialog = true }, Modifier.weight(1f))
          } else if (!game.mine) {
            PillButton(if (game.wishlist) "Lo tengo: añadir" else "Añadir", null, { addSheet = true }, Modifier.weight(1f), color = laneColor)
          }
        }
        if (lane != null && !lane.done) {
          Row(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(50)).background(laneColor.copy(alpha = 0.16f)).padding(start = 16.dp, end = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Text("En un hueco de Carriles", fontWeight = FontWeight.Medium, fontSize = 13.5.sp, modifier = Modifier.weight(1f))
            TextButton(onClick = { backToReserva(app, lane.itemId, game.name) }) { Text("Pasar a la Reserva", color = laneColor) }
          }
        }
        val copy = game.copies.firstOrNull { it.kind == "principal" } ?: game.copies.firstOrNull()
        val where = listOfNotNull(copy?.platform, copy?.playPlatform?.takeIf { it != copy?.platform }, copy?.service).distinct()
        if (where.isNotEmpty() || game.tags.isNotEmpty() || copy?.format != null) {
          FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            where.forEach { w ->
              ColorPill(w) {
                app.openFilter(
                  if (w == copy?.service && w != copy?.platform && w != copy?.playPlatform) dev.backloginfinito.app.data.GameFilter(title = w, service = w)
                  else dev.backloginfinito.app.data.GameFilter(title = w, platform = w)
                )
              }
            }
            copy?.format?.let { Pill(if (it == "Physical") "Físico" else it) }
            game.tags.forEach { t -> ColorPill("#$t") { app.openFilter(dev.backloginfinito.app.data.GameFilter(title = "#$t", view = "all", tag = t)) } }
          }
        }
        game.entry?.rating?.let { r ->
          Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            StarRating(r, size = 20.dp)
            game.entry?.completionDate?.let { Text("terminado ${fmtDate(it)}", color = Palette.textMuted, fontSize = 12.sp) }
          }
        }
        game.entry?.review?.takeIf { it.isNotBlank() }?.let {
          Text("“$it”", color = Color(0xFFD5D9E1), fontSize = 13.sp)
        }
        if (!game.inCollection) {
          Text(if (game.relleno) "En tu Relleno" else if (game.wishlist) "En tu wishlist" else if (game.mine) "En tus listas" else "Fuera de tu colección", color = Palette.textMuted, fontSize = 12.5.sp)
        }

        val genres = (game.genres + game.themes).distinct()
        if (genres.isNotEmpty()) {
          FlowRow(horizontalArrangement = Arrangement.spacedBy(5.dp)) {
            genres.take(8).forEachIndexed { i, g ->
              Text(
                (genreNames[g] ?: g) + if (i < minOf(genres.size, 8) - 1) " ·" else "",
                color = Palette.textMuted,
                fontSize = 13.5.sp,
                modifier =
                  Modifier.clickable { app.openFilter(dev.backloginfinito.app.data.GameFilter(title = genreNames[g] ?: g, view = "all", genre = g)) }.padding(vertical = 3.dp),
              )
            }
          }
        }
      }

      game.deal?.let { deal -> DealCard(deal) }

      game.retro?.takeIf { game.trophies.none { t -> t.store == "retro" } || it.presence != null }?.let { r ->
        // RetroAchievements: lo que registra el emulador al jugar (logros, última vez, qué haces ahora)
        Column(
          Modifier.padding(horizontal = 20.dp)
            .fillMaxWidth()
            .clip(androidx.compose.foundation.shape.RoundedCornerShape(22.dp))
            .background(Palette.surface)
            .clickable(enabled = r.url != null) { r.url?.let { uriHandler.openUri(it) } }
            .padding(14.dp),
          verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
          Text("RetroAchievements" + (r.console?.let { " · $it" } ?: ""), style = MaterialTheme.typography.titleSmall)
          if (r.total > 0 && game.trophies.none { it.store == "retro" }) {
            Text("${r.achieved} de ${r.total} logros" + (r.percent?.let { " ($it %)" } ?: ""), fontSize = 13.5.sp)
            androidx.compose.material3.LinearProgressIndicator(
              progress = { r.achieved.toFloat() / r.total },
              color = Palette.accent,
              trackColor = Palette.surfaceHigh,
              drawStopIndicator = {},
              modifier = Modifier.fillMaxWidth().height(5.dp).clip(androidx.compose.foundation.shape.RoundedCornerShape(3.dp)),
            )
          }
          r.lastPlayed?.let { Text("Última vez: ${fmtDate(it.take(10))}", color = Palette.textMuted, fontSize = 12.5.sp) }
          r.presence?.let { Text("Ahora: $it", color = Palette.textMuted, fontSize = 12.5.sp) }
        }
      }

      game.saga?.let { saga ->
        Column(Modifier.padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
          SectionTitle("Saga")
          SagaCard(saga, expanded = true, onToggle = null, onSaved = { all -> onChange(game.copy(saga = all.firstOrNull { s -> s.games.any { it.id == game.id } })) }, onOpen = { app.openGame(it) }, current = game.id)
        }
      }

      HistorySection(game)
      TrophiesSection(game.id, game.name, game.trophies, laneColor, onChange)

      if (game.mine) {
        Column(Modifier.padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
          SectionTitle("Sesiones")
          GameSessionsSection(game.id, sessionsVersion)
        }
      }

      // HLTB
      if (!game.endless) Column(Modifier.padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(verticalAlignment = Alignment.Bottom) {
          SectionTitle("Cuánto dura")
          Text(
            when (game.hltb.source) {
              "hltb" -> "  HowLongToBeat"
              "igdb" -> "  IGDB"
              else -> "  sin datos todavía"
            },
            color = Palette.textMuted,
            fontSize = 13.sp,
            modifier = Modifier.padding(bottom = 1.dp),
          )
        }
        val max = listOfNotNull(game.hltb.main, game.hltb.extra, game.hltb.complete).maxOrNull() ?: 0.0
        // La elegida es la que cuenta en los carriles y las fechas; escribir las horas a mano manda sobre las tres
        val entry = game.entry
        val goal = entry?.durationGoal.takeIf { entry?.estimateHours == null }
        listOf("main" to game.hltb.main, "extra" to game.hltb.extra, "complete" to game.hltb.complete).forEach { (key, hours) ->
          HltbBar(
            durationGoals.getValue(key),
            hours,
            max,
            laneColor,
            selected = goal == key,
            onClick = if (entry != null && hours != null) ({ if (goal != key) patch("duration_goal" to key) }) else null,
          )
        }
        if (entry != null && max > 0) {
          Text(
            if (goal != null) "Cuenta «${durationGoals[goal]}» para tus fechas. Toca otra para cambiarla."
            else "Cuentan las ${fmtHours(entry.estimateHours)} ${if (entry.estimateManual) "que pusiste tú" else "importadas"}. Toca una para usarla.",
            color = Palette.textMuted,
            fontSize = 12.5.sp,
          )
        }
      }

      if (!game.summary.isNullOrBlank()) {
        Column(Modifier.padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
          SectionTitle("Resumen")
          Text(game.summary, color = Color(0xFFC9CED8), style = MaterialTheme.typography.bodyMedium)
        }
      }

      if (game.videos.isNotEmpty() || game.screenshots.isNotEmpty()) {
        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
          SectionTitle("Vídeos y capturas", Modifier.padding(horizontal = 20.dp))
          LazyRow(contentPadding = PaddingValues(horizontal = 20.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(game.videos) { v ->
              Box(
                Modifier.width(224.dp)
                  .height(126.dp)
                  .clip(RoundedCornerShape(16.dp))
                  .background(Palette.surfaceHigh)
                  .clickable {
                    uriHandler.openUri("https://www.youtube.com/watch?v=${v.youtubeId}")
                  }
              ) {
                AsyncImage(
                  "https://i.ytimg.com/vi/${v.youtubeId}/hqdefault.jpg",
                  null,
                  contentScale = ContentScale.Crop,
                  modifier = Modifier.fillMaxSize(),
                )
                Box(
                  Modifier.align(Alignment.Center).size(44.dp).clip(RoundedCornerShape(50)).background(Palette.background.copy(alpha = 0.75f)),
                  contentAlignment = Alignment.Center,
                ) {
                  Icon(Icons.Outlined.PlayArrow, contentDescription = "Reproducir ${v.name ?: "vídeo"}", tint = Palette.text)
                }
                Text(
                  v.name ?: "Vídeo",
                  color = Palette.text,
                  fontSize = 11.5.sp,
                  fontWeight = FontWeight.SemiBold,
                  maxLines = 1,
                  modifier = Modifier.align(Alignment.BottomStart).padding(8.dp),
                )
              }
            }
            items(game.screenshots.size) { i ->
              AsyncImage(
                game.screenshots[i],
                null,
                contentScale = ContentScale.Crop,
                modifier = Modifier.width(224.dp).height(126.dp).clip(RoundedCornerShape(16.dp)).clickable { viewer = i },
              )
            }
          }
        }
      }

      if (game.similar.isNotEmpty()) {
        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
          SectionTitle("Parecidos", Modifier.padding(horizontal = 20.dp))
          LazyRow(contentPadding = PaddingValues(horizontal = 20.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(game.similar, key = { it.igdbId }) { s ->
              Column(Modifier.width(96.dp)) {
                Cover(s.coverUrl, s.name ?: "", Modifier.width(96.dp).aspectRatio(3f / 4f), corner = 14.dp)
                Text(s.name ?: "", fontSize = 12.5.sp, lineHeight = 15.sp, maxLines = 2, color = Palette.textMuted, modifier = Modifier.padding(top = 4.dp))
              }
            }
          }
        }
      }

      if (game.lists.isNotEmpty()) {
        Text(
          "Listas: " + game.lists.joinToString(", ") { it.name },
          color = Palette.textMuted,
          fontSize = 12.5.sp,
          modifier = Modifier.padding(horizontal = 20.dp),
        )
      }
      game.entry?.notes?.takeIf { it.isNotBlank() }?.let {
        Text("Notas: $it", color = Palette.textMuted, fontSize = 12.5.sp, modifier = Modifier.padding(horizontal = 20.dp))
      }
    }
    // La ficha no lleva barra flotante: basta con el hueco de la del sistema
    Spacer(Modifier.navigationBarsPadding().height(8.dp))
  } }

  if (finishDialog) {
    val lane = game.lane
    val synced = game.entry?.storePlaytime?.takeIf { game.entry?.playtimeSource == "auto" }
    FinishDialog(
      game.name,
      hours = game.entry?.hoursPlayed,
      synced = synced?.let { storeLabel(it.store) },
      onDismiss = { finishDialog = false },
    ) { status, rating, review, hours, finishedOn ->
      finishDialog = false
      if (lane != null && !lane.done) {
        app.run {
          app.api.finish(lane.itemId, status, rating, review, hours, finishedOn)
          onChange(app.api.game(game.id))
          app.changed()
          app.toast(if (status == "abandonado") "Hecho. Queda un hueco libre en Carriles" else "¡Terminado! Queda un hueco libre en Carriles")
        }
      } else {
        patch(
          *listOfNotNull(
            "status" to status,
            rating?.let { "rating" to it },
            review?.let { "review" to it },
            hours?.let { "hours_played" to it },
            finishedOn?.let { "completion_date" to it },
          ).toTypedArray(),
        )
      }
    }
  }
  if (addSheet && game.igdbId != null) {
    AddSheet(
      result =
        dev.backloginfinito.app.data.SearchResult(
          igdbId = game.igdbId,
          name = game.name,
          releaseDate = game.releaseDate,
          coverUrl = game.coverUrl,
          platforms = game.igdbPlatforms,
          gameId = game.id,
        ),
      onDismiss = { addSheet = false },
      onAdded = { name, _ ->
        addSheet = false
        app.toast("$name añadido")
        app.changed()
      },
    )
  }
  if (editSheet) {
    EditGameSheet(game, onDismiss = { editSheet = false }, onSaved = { editSheet = false; onChange(it) }, onDeleted = { editSheet = false; onBack() })
  }
  if (rematchSheet) {
    RematchSheet(game, onDismiss = { rematchSheet = false }, onSaved = { rematchSheet = false; onChange(it) })
  }
  if (coverSheet) {
    CoverPickerSheet(game, onDismiss = { coverSheet = false }, onSaved = onChange)
  }
  if (storeSheet) {
    StoreLinkSheet(game.id, game.name, onDismiss = { storeSheet = false }, onLinked = onChange)
  }
  if (afterSheet) GoesAfterSheet(game.id, game.name) { afterSheet = false }
  if (sessionDialog) {
    LogSessionDialog(
      game.id,
      game.name,
      onDismiss = { sessionDialog = false },
      onSaved = {
        sessionsVersion++
        app.run { onChange(app.api.game(game.id)) }
      },
    )
  }
  if (hoursDialog) {
    NumberDialog(
      title = "Horas jugadas en esta sesión",
      initial = "",
      onDismiss = { hoursDialog = false },
      onConfirm = { h ->
        hoursDialog = false
        patch("add_hours" to h)
      },
    )
  }
  if (estimateDialog) {
    NumberDialog(
      title = "Duración total (horas)",
      initial = game.entry?.estimateHours?.toString().orEmpty(),
      hint = "Vacío para usar HowLongToBeat",
      onDismiss = { estimateDialog = false },
      onConfirm = { h ->
        estimateDialog = false
        if (h == null) patch("clear_estimate" to true) else patch("estimate_hours" to h)
      },
      allowEmpty = true,
    )
  }
  viewer?.let { start ->
    Dialog(onDismissRequest = { viewer = null }, properties = DialogProperties(usePlatformDefaultWidth = false)) {
      Box(Modifier.fillMaxSize().background(Color.Black).clickable { viewer = null }, contentAlignment = Alignment.Center) {
        AsyncImage(game.screenshots[start], null, contentScale = ContentScale.Fit, modifier = Modifier.fillMaxWidth())
      }
    }
  }
}

/** De dónde sale la duración que se usa en los cálculos. */
private fun durationSource(game: GameDetail): String =
  when {
    game.entry?.estimateHours != null -> if (game.entry.estimateManual) " (puesta por ti)" else " (importada, HowLongToBeat no la tiene)"
    game.hltb.main == null -> ""
    game.hltb.source == "igdb" -> " (IGDB)"
    game.entry != null && game.entry.durationGoal != "main" -> " (${durationGoals[game.entry.durationGoal]?.lowercase()}, HowLongToBeat)"
    else -> " (HowLongToBeat)"
  }

/** Las tres duraciones de HowLongToBeat. */
internal val durationGoals = mapOf("main" to "Historia", "extra" to "Historia + extras", "complete" to "Completarlo todo")

@Composable
private fun HltbBar(label: String, hours: Double?, max: Double, base: Color, selected: Boolean, onClick: (() -> Unit)?) {
  val color = if (selected) base else base.copy(alpha = 0.4f)
  Row(
    Modifier.clip(RoundedCornerShape(8.dp)).then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier).padding(vertical = 5.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(10.dp),
  ) {
    Text(
      label,
      color = if (selected) Palette.text else Color(0xFFD0D3D9),
      fontWeight = if (selected) FontWeight.Bold else FontWeight.Normal,
      fontSize = 14.sp,
      modifier = Modifier.width(132.dp),
    )
    ProgressLine(if (hours != null && max > 0) (hours / max).toFloat() else 0f, color, Modifier.weight(1f), height = 8.dp)
    Text(fmtHours(hours), fontWeight = FontWeight.Bold, fontSize = 14.sp, modifier = Modifier.width(54.dp), textAlign = androidx.compose.ui.text.style.TextAlign.End)
  }
}

@Composable
private fun NumberDialog(
  title: String,
  initial: String,
  onDismiss: () -> Unit,
  onConfirm: (Double?) -> Unit,
  hint: String? = null,
  allowEmpty: Boolean = false,
) {
  var text by remember { mutableStateOf(initial) }
  val value = text.replace(",", ".").toDoubleOrNull()
  AlertDialog(
    onDismissRequest = onDismiss,
    title = { Text(title) },
    text = {
      OutlinedTextField(
        value = text,
        onValueChange = { text = it },
        singleLine = true,
        placeholder = { hint?.let { Text(it) } },
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
      )
    },
    confirmButton = {
      TextButton(enabled = value != null || (allowEmpty && text.isBlank()), onClick = { onConfirm(value) }) { Text("Guardar") }
    },
    dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } },
  )
}

fun fmtMoney(amount: Double?, currency: String?): String {
  if (amount == null) return "—"
  val symbol = when (currency) { "EUR", null -> "€"; "USD" -> "$"; "GBP" -> "£"; else -> currency }
  return "${fmtDecimal(amount, 2)} $symbol"
}

@Composable
fun DealCard(deal: dev.backloginfinito.app.data.Deal) {
  val uriHandler = LocalUriHandler.current
  val link = deal.url ?: deal.itadUrl
  Column(
    Modifier.padding(horizontal = 20.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(22.dp))
      .background(Palette.surface)
      .clickable(enabled = link != null) {
        link?.let { uriHandler.openUri(it) }
      }
      .padding(14.dp),
    verticalArrangement = Arrangement.spacedBy(4.dp),
  ) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
      Text("Mejor precio", style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
      deal.cut?.takeIf { it > 0 }?.let { Pill("-$it%", color = Palette.background, background = Palette.good) }
    }
    if (deal.price == null) {
      Text("Ahora mismo no está a la venta en las tiendas que sigue IsThereAnyDeal.", color = Palette.textMuted, fontSize = 12.5.sp)
    } else {
      Text(
        fmtMoney(deal.price, deal.currency) + (deal.shop?.let { " en $it" } ?: ""),
        fontWeight = FontWeight.Bold,
        fontSize = 16.sp,
      )
      Text(
        listOfNotNull(
            deal.regular?.takeIf { it > (deal.price ?: 0.0) }?.let { "antes ${fmtMoney(it, deal.currency)}" },
            deal.low?.let { "mínimo histórico ${fmtMoney(it, deal.currency)}" },
          )
          .joinToString(" · "),
        color = Palette.textMuted,
        fontSize = 12.5.sp,
      )
      if (deal.atLow) Text("Está en su mínimo histórico", color = Palette.good, fontSize = 12.5.sp, fontWeight = FontWeight.SemiBold)
    }
  }
}
