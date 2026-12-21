package dev.backloginfinito.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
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
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material.icons.outlined.MoreVert
import androidx.compose.material.icons.outlined.Image
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.MaterialTheme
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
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
  val data = rememberLoad(gameId) { app.api.game(gameId) }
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
  IconButton(
    onClick = onBack,
    modifier = modifier.padding(8.dp),
    colors = IconButtonDefaults.iconButtonColors(containerColor = Palette.background.copy(alpha = 0.7f)),
  ) {
    Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "Volver", tint = Palette.text)
  }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun GameContent(game: GameDetail, onBack: () -> Unit, onChange: (GameDetail) -> Unit) {
  val app = LocalApp.current
  val uriHandler = LocalUriHandler.current
  val laneColor = Palette.parse(game.lane?.color, Palette.good)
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
  var sessionDialog by remember { mutableStateOf(false) }
  var sessionsVersion by remember { mutableStateOf(0) }
  var finishDialog by remember { mutableStateOf(false) }
  val subgenres = rememberLoad { app.api.subgenres() }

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

  Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState())) {
    // Cabecera
    Box(Modifier.fillMaxWidth().height(230.dp)) {
      val bg = game.backgroundUrl ?: game.screenshots.firstOrNull()
      Box(Modifier.fillMaxSize().background(colorFor(game.name).copy(alpha = 0.35f)))
      if (bg != null) AsyncImage(bg, null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
      Box(Modifier.fillMaxSize().background(Palette.background.copy(alpha = 0.25f)))
      BackButton(onBack)
      Row(Modifier.align(Alignment.TopEnd).padding(8.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        IconButton(
          onClick = { editSheet = true },
          colors = IconButtonDefaults.iconButtonColors(containerColor = Palette.background.copy(alpha = 0.7f)),
        ) {
          Icon(Icons.Outlined.Edit, contentDescription = "Editar", tint = Palette.text)
        }
        // Lo que se usa poco va en el menú de los tres puntos
        Box {
          IconButton(
            onClick = { moreMenu = true },
            colors = IconButtonDefaults.iconButtonColors(containerColor = Palette.background.copy(alpha = 0.7f)),
          ) {
            Icon(Icons.Outlined.MoreVert, contentDescription = "Más opciones", tint = Palette.text)
          }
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
            DropdownMenuItem(
              text = { Text("¿No es este juego? Corregir en IGDB") },
              onClick = { moreMenu = false; rematchSheet = true },
            )
          }
        }
      }
    }
    Row(
      Modifier.padding(horizontal = 20.dp).offset(y = (-56).dp),
      verticalAlignment = Alignment.Bottom,
      horizontalArrangement = Arrangement.spacedBy(14.dp),
    ) {
      Cover(
        game.coverUrl,
        game.name,
        Modifier.width(100.dp)
          .height(134.dp)
          .border(3.dp, Palette.background, RoundedCornerShape(12.dp))
          .clip(RoundedCornerShape(12.dp))
          .clickable { coverSheet = true },
        corner = 12.dp,
      )
      Column(Modifier.padding(bottom = 4.dp)) {
        Text(game.name, style = MaterialTheme.typography.headlineSmall, lineHeight = 26.sp)
        Text(
          listOf(year(game.releaseDate), game.developers.firstOrNull().orEmpty()).filter { it.isNotBlank() }.joinToString(" · "),
          color = Palette.textMuted,
          fontSize = 12.5.sp,
        )
      }
    }

    Column(Modifier.offset(y = (-44).dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
      val chips = (game.genres + game.themes).distinct()
      if (chips.isNotEmpty()) {
        FlowRow(
          Modifier.padding(horizontal = 20.dp),
          horizontalArrangement = Arrangement.spacedBy(6.dp),
          verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
          chips.take(8).forEach { g -> ColorPill(g) { app.openFilter(dev.backloginfinito.app.data.GameFilter(title = g, view = "all", genre = g)) } }
        }
      }

      // Tu partida
      Column(
        Modifier.padding(horizontal = 16.dp)
          .fillMaxWidth()
          .clip(RoundedCornerShape(16.dp))
          .background(Palette.surface)
          .border(1.dp, Palette.outline, RoundedCornerShape(16.dp))
          .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
      ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
          Box(Modifier.weight(1f)) {
            Row(
              Modifier.clip(RoundedCornerShape(8.dp)).clickable { subgenreMenu = true }.padding(vertical = 4.dp),
              verticalAlignment = Alignment.CenterVertically,
              horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
              Dot(laneColor)
              Text(
                listOfNotNull(game.lane?.let { "Carril ${it.code.removePrefix("C")}" }, game.subgenre?.label ?: "Elegir subgénero")
                  .joinToString(" · "),
                color = laneColor,
                fontWeight = FontWeight.SemiBold,
                fontSize = 12.5.sp,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
              )
            }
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
          Box {
            Text(
              statusLabel(game.status),
              maxLines = 1,
              softWrap = false,
              color = Palette.good,
              fontWeight = FontWeight.Bold,
              fontSize = 11.5.sp,
              modifier =
                Modifier.clip(RoundedCornerShape(8.dp))
                  .background(Palette.good.copy(alpha = 0.15f))
                  .clickable { statusMenu = true }
                  .padding(horizontal = 9.dp, vertical = 4.dp),
            )
            DropdownMenu(expanded = statusMenu, onDismissRequest = { statusMenu = false }) {
              statuses.forEach { s ->
                DropdownMenuItem(text = { Text(statusLabel(s)) }, onClick = { statusMenu = false; patch("status" to s) })
              }
            }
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
          Text(if (game.wishlist) "En tu wishlist" else "Fuera de tu colección", color = Palette.textMuted, fontSize = 12.5.sp)
        }

        val played = game.entry?.hoursPlayed ?: 0.0
        val total = game.estimateHours
        Row {
          Text(
            "${fmtHours(played)} de ${fmtHours(total)}" + (if (game.entry?.estimateHours != null) " (tu estimación)" else "") +
              (game.entry?.storePlaytime?.takeIf { game.entry?.playtimeSource == "auto" }?.let { " · sinc. ${storeLabel(it.store)}" } ?: ""),
            color = Palette.textMuted,
            fontSize = 12.5.sp,
            modifier = Modifier.weight(1f).clickable { estimateDialog = true },
          )
          Text("quedan ${fmtHours(game.remainingHours)}", fontWeight = FontWeight.Bold, fontSize = 12.5.sp)
        }
        Box(Modifier.fillMaxWidth().height(6.dp).clip(RoundedCornerShape(3.dp)).background(Palette.surfaceHigh)) {
          val p = if (total != null && total > 0) (played / total).toFloat().coerceIn(0f, 1f) else 0f
          Box(Modifier.fillMaxWidth(p).height(6.dp).background(laneColor))
        }
        // Dos acciones a la vista: apuntar lo jugado y terminar (o añadir). Editar está en el lápiz de arriba.
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
          if (game.entry != null && game.inCollection) {
            Button(
              onClick = { sessionDialog = true },
              modifier = Modifier.weight(1f),
              colors = ButtonDefaults.buttonColors(containerColor = laneColor, contentColor = Palette.background),
              contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 8.dp, vertical = 8.dp),
            ) {
              // En el móvil el botón es estrecho: una sola línea y centrado
              Text(
                "Apuntar sesión",
                fontWeight = FontWeight.Bold,
                maxLines = 1,
                softWrap = false,
                overflow = TextOverflow.Ellipsis,
                textAlign = androidx.compose.ui.text.style.TextAlign.Center,
              )
            }
          }
          val lane = game.lane
          val finished = game.status == "terminado" || game.status == "completado"
          if ((lane != null && !lane.done) || (game.inCollection && !finished)) {
            OutlinedButton(
              onClick = { finishDialog = true },
              modifier = Modifier.weight(1f),
            ) {
              Text("Terminado", maxLines = 1, softWrap = false, overflow = TextOverflow.Ellipsis)
            }
          } else if (!game.inCollection) {
            androidx.compose.material3.Button(onClick = { addSheet = true }, modifier = Modifier.weight(1f)) {
              Text(if (game.wishlist) "Lo tengo: añadir" else "Añadir")
            }
          }
        }
      }

      game.deal?.let { deal -> DealCard(deal) }

      game.retro?.let { r ->
        // RetroAchievements: lo que registra el emulador al jugar (logros, última vez, qué haces ahora)
        Column(
          Modifier.padding(horizontal = 20.dp)
            .fillMaxWidth()
            .clip(androidx.compose.foundation.shape.RoundedCornerShape(14.dp))
            .background(Palette.surface)
            .clickable(enabled = r.url != null) { r.url?.let { uriHandler.openUri(it) } }
            .padding(14.dp),
          verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
          Text("RetroAchievements" + (r.console?.let { " · $it" } ?: ""), style = MaterialTheme.typography.titleSmall)
          if (r.total > 0) {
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

      if (game.entry != null && game.inCollection) {
        Column(Modifier.padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
          Text("Sesiones", style = MaterialTheme.typography.titleSmall)
          GameSessionsSection(game.id, sessionsVersion)
        }
      }

      // HLTB
      Column(Modifier.padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(verticalAlignment = Alignment.Bottom) {
          Text("Cuánto dura", style = MaterialTheme.typography.titleSmall)
          Text(
            when (game.hltb.source) {
              "hltb" -> "  HowLongToBeat"
              "igdb" -> "  IGDB"
              else -> "  sin datos todavía"
            },
            color = Palette.textQuiet,
            fontSize = 12.sp,
          )
        }
        val max = listOfNotNull(game.hltb.main, game.hltb.extra, game.hltb.complete).maxOrNull() ?: 0.0
        HltbBar("Historia", game.hltb.main, max, laneColor)
        HltbBar("Historia + extras", game.hltb.extra, max, laneColor.copy(alpha = 0.8f))
        HltbBar("Completarlo todo", game.hltb.complete, max, laneColor.copy(alpha = 0.6f))
      }

      if (!game.summary.isNullOrBlank()) {
        Column(Modifier.padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
          Text("Resumen", style = MaterialTheme.typography.titleSmall)
          Text(game.summary, color = Color(0xFFC9CED8), style = MaterialTheme.typography.bodyMedium)
        }
      }

      if (game.videos.isNotEmpty() || game.screenshots.isNotEmpty()) {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
          Text("Vídeos y capturas", style = MaterialTheme.typography.titleSmall, modifier = Modifier.padding(horizontal = 20.dp))
          LazyRow(contentPadding = PaddingValues(horizontal = 20.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            items(game.videos) { v ->
              Box(
                Modifier.width(200.dp)
                  .height(112.dp)
                  .clip(RoundedCornerShape(12.dp))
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
                modifier = Modifier.width(200.dp).height(112.dp).clip(RoundedCornerShape(12.dp)).clickable { viewer = i },
              )
            }
          }
        }
      }

      if (game.similar.isNotEmpty()) {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
          Text("Parecidos", style = MaterialTheme.typography.titleSmall, modifier = Modifier.padding(horizontal = 20.dp))
          LazyRow(contentPadding = PaddingValues(horizontal = 20.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            items(game.similar, key = { it.igdbId }) { s ->
              Column(Modifier.width(80.dp)) {
                Cover(s.coverUrl, s.name ?: "", Modifier.width(80.dp).aspectRatio(3f / 4f), corner = 10.dp)
                Text(s.name ?: "", fontSize = 11.sp, maxLines = 2, color = Palette.textMuted, modifier = Modifier.padding(top = 4.dp))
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
      Spacer(Modifier.height(8.dp))
    }
  }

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
          app.toast(if (status == "abandonado") "Hecho: entra el siguiente de la cola" else "¡Terminado! Entra el siguiente de la cola")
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
      title = "Tu estimación total (horas)",
      initial = game.entry?.estimateHours?.toString().orEmpty(),
      hint = "Vacío para usar HLTB",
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

@Composable
private fun HltbBar(label: String, hours: Double?, max: Double, color: Color) {
  Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
    Text(label, color = Color(0xFFB4BAC6), fontSize = 12.5.sp, modifier = Modifier.width(118.dp))
    Box(Modifier.weight(1f).height(8.dp).clip(RoundedCornerShape(4.dp)).background(Palette.surfaceHigh)) {
      val f = if (hours != null && max > 0) (hours / max).toFloat() else 0f
      Box(Modifier.fillMaxWidth(f).height(8.dp).background(color))
    }
    Text(fmtHours(hours), fontWeight = FontWeight.Bold, fontSize = 12.5.sp, modifier = Modifier.width(48.dp))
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
      .clip(RoundedCornerShape(16.dp))
      .background(Palette.surface)
      .border(1.dp, if (deal.atLow) Palette.good else Palette.outline, RoundedCornerShape(16.dp))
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
