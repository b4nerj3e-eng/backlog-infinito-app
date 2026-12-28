package dev.backloginfinito.app.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.outlined.KeyboardArrowDown
import androidx.compose.material.icons.outlined.KeyboardArrowUp
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.ui.draw.clip
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.AssistChip
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.GameDetail
import dev.backloginfinito.app.data.LaneHint
import dev.backloginfinito.app.data.storeLabel
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray

val gameStatuses = listOf("pendiente", "jugando", "pausado", "terminado", "completado", "abandonado")
private val priorities = listOf("Alta", "Media", "Baja")
private val formats = listOf("Digital", "Physical")

private fun Double?.asField(): String =
  when {
    this == null -> ""
    this % 1.0 == 0.0 -> this.toLong().toString()
    else -> this.toString().replace('.', ',')
  }

private fun String.asHours(): Double? = trim().replace(',', '.').toDoubleOrNull()

/** Hoja para editar todo lo tuyo de un juego: subgénero, estado, plataforma, etiquetas, listas, horas y notas. */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun EditGameSheet(game: GameDetail, onDismiss: () -> Unit, onSaved: (GameDetail) -> Unit, onDeleted: () -> Unit = {}) {
  val app = LocalApp.current
  val subgenres = rememberLoad { app.api.subgenres() }
  val allLists = rememberLoad { app.api.lists() }
  val allLanes = rememberLoad { app.api.lanes() }
  val allTags = rememberLoad { app.api.tags() }
  val known = rememberLoad { app.api.platforms() }
  val platformNames = known.value?.platforms.orEmpty().map { it.name }
  val serviceNames = known.value?.services.orEmpty().map { it.name }
  val copy = game.copies.firstOrNull { it.kind == "principal" } ?: game.copies.firstOrNull()

  var subgenreId by remember { mutableStateOf(game.subgenre?.id) }
  var status by remember { mutableStateOf(game.status ?: "pendiente") }
  var priority by remember { mutableStateOf(game.priority) }
  var place by remember { mutableStateOf(game.place) }
  var platform by remember { mutableStateOf(copy?.platform.orEmpty()) }
  var playPlatform by remember { mutableStateOf(copy?.playPlatform.orEmpty()) }
  var format by remember { mutableStateOf(copy?.format) }
  var service by remember { mutableStateOf(copy?.service.orEmpty()) }
  var tags by remember { mutableStateOf(game.tags.toSet()) }
  var newTag by remember { mutableStateOf("") }
  var played by remember { mutableStateOf(game.entry?.hoursPlayed.asField()) }
  var estimate by remember { mutableStateOf(game.entry?.estimateHours.asField()) }
  val storePlaytime = game.entry?.storePlaytime
  var playtimeAuto by remember { mutableStateOf(storePlaytime != null && game.entry?.playtimeSource != "manual") }
  var notes by remember { mutableStateOf(game.entry?.notes.orEmpty()) }
  var rating by remember { mutableStateOf(game.entry?.rating) }
  var finishedOn by remember { mutableStateOf(game.entry?.completionDate.orEmpty()) }
  var review by remember { mutableStateOf(game.entry?.review.orEmpty()) }
  var startedOn by remember { mutableStateOf(game.entry?.startedOn.orEmpty()) }
  var durationGoal by remember { mutableStateOf(game.entry?.durationGoal ?: "main") }
  var newSubgenre by remember { mutableStateOf(false) }
  var saving by remember { mutableStateOf(false) }
  var confirmDelete by remember { mutableStateOf(false) }

  val hints = rememberLoad(subgenreId) { app.api.addHints(gameId = game.id, subgenreId = subgenreId) }

  fun save() {
    saving = true
    val body = buildJsonObject {
      if (subgenreId != game.subgenre?.id) {
        if (subgenreId == null) put("clear_subgenre", true) else put("subgenre_id", subgenreId)
      }
      if (status != game.status) put("status", status)
      if (priority != game.priority) put("priority", priority?.let { JsonPrimitive(it) } ?: JsonNull)
      if (platform != copy?.platform.orEmpty()) put("platform", platform)
      if (playPlatform != copy?.playPlatform.orEmpty()) put("play_platform", playPlatform)
      if (format != copy?.format) put("format", format.orEmpty())
      val finalService = if (format == "Physical") "" else service
      if (finalService != copy?.service.orEmpty()) put("service", finalService)
      val finalTags = tags + listOfNotNull(newTag.trim().takeIf { it.isNotEmpty() })
      if (finalTags != game.tags.toSet()) putJsonArray("tags") { finalTags.forEach { add(JsonPrimitive(it)) } }
      val wasAuto = storePlaytime != null && game.entry?.playtimeSource != "manual"
      if (storePlaytime != null && playtimeAuto != wasAuto) put("playtime_source", if (playtimeAuto) "auto" else "manual")
      if (!playtimeAuto) played.asHours()?.let { if (it != (game.entry?.hoursPlayed ?: 0.0)) put("hours_played", it) }
      val est = estimate.asHours()
      if (est != game.entry?.estimateHours) {
        if (est == null) put("clear_estimate", true) else put("estimate_hours", est)
      }
      if (notes != game.entry?.notes.orEmpty()) put("notes", notes)
      if (rating != game.entry?.rating) {
        if (rating == null) put("clear_rating", true) else put("rating", rating)
      }
      if (review != game.entry?.review.orEmpty()) put("review", review)
      if (durationGoal != (game.entry?.durationGoal ?: "main")) put("duration_goal", durationGoal)
      if (startedOn != game.entry?.startedOn.orEmpty()) put("started_on", startedOn.ifBlank { null }?.let { JsonPrimitive(it) } ?: JsonNull)
      val finished = normalizeFinishDate(finishedOn)
      if (finished != game.entry?.completionDate) put("completion_date", finished?.let { JsonPrimitive(it) } ?: JsonNull)
    }
    app.run {
      try {
        if (place != game.place) app.api.setPlace(game.id, place)
        val updated = if (body.isEmpty()) app.api.game(game.id) else app.api.patchEntry(game.id, body)
        onSaved(updated)
        app.changed()
        app.toast("Guardado")
      } finally {
        saving = false
      }
    }
  }

  ModalBottomSheet(
    onDismissRequest = onDismiss,
    sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
    containerColor = Palette.sheet,
  ) {
    Column(
      Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).navigationBarsPadding(),
      verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
      Text("Editar", color = Palette.textMuted, fontSize = 12.5.sp)
      Text(game.name, style = MaterialTheme.typography.titleLarge, maxLines = 2, overflow = TextOverflow.Ellipsis)

      // Lo básico, siempre a la vista: estado y dónde está
      Section("Estado") {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
          gameStatuses.forEach { s ->
            ColoredChip(statusLabel(s), status == s, statusTint(s)) {
              status = s
              if (s in listOf("terminado", "completado") && finishedOn.isBlank()) finishedOn = todayIso()
            }
          }
        }
        if (status in listOf("terminado", "completado", "abandonado") || finishedOn.isNotBlank()) {
          DateField(
            finishedOn,
            { finishedOn = it },
            if (status in listOf("terminado", "completado")) "Terminado el (obligatorio)" else "Terminado el",
            Modifier.fillMaxWidth(),
            partial = true,
          )
          if (status in listOf("terminado", "completado") && normalizeFinishDate(finishedOn) == null) {
            Text("Pon al menos el año en que lo terminaste.", color = Color(0xFFE58A8A), fontSize = 12.sp)
          }
        }
      }

      val placeOptions = buildList {
        allLanes.value?.lanes?.forEach { l ->
          add(Triple("lane:${l.code}", "Carril ${l.code.removePrefix("C")}", Palette.parse(l.color)))
        }
        allLists.value?.forEach { l -> add(Triple("list:${l.id}", l.name, chipColor(l.name))) }
        add(Triple("wishlist", "Wishlist", Palette.warning))
        if (status in listOf("terminado", "completado")) add(Triple(null, "En ningún sitio", Palette.textMuted))
      }
      Section("Dónde está") {
        PlacePicker(place, placeOptions) { place = it }
        // Si aún no está en un carril, cuál le viene mejor
        val hint = hints.value?.lane
        if (hint != null && game.lane == null && status !in listOf("terminado", "completado", "abandonado")) {
          LaneAdvice(hint, selected = place == "lane:${hint.code}") { place = "lane:${hint.code}" }
        }
      }

      // El resto, plegado con un resumen de lo que tiene
      val fromStores = game.history?.takeIf { it.startedFrom != "manual" }?.startedOn
      Collapsible("Empezado", if (startedOn.isNotBlank()) fmtDate(startedOn) else fromStores?.let { "${fmtDate(it)} (automático)" } ?: "Sin fecha") {
        DateField(startedOn, { startedOn = it }, "Empezado el", Modifier.fillMaxWidth())
        if (startedOn.isNotBlank()) {
          TextButton(onClick = { startedOn = "" }) { Text("Quitar la mía y usar la de tus tiendas y trofeos") }
        }
      }

      val sub = subgenres.value?.firstOrNull { it.id == subgenreId }
      Collapsible("Subgénero", sub?.label ?: "Sin subgénero") {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
          SoftChip(selected = subgenreId == null, onClick = { subgenreId = null }, label = { Text("Ninguno") })
          subgenres.value?.forEach { s ->
            ColoredChip(s.label, subgenreId == s.id, chipColor(s.label)) { subgenreId = s.id }
          }
          AssistChip(
            onClick = { newSubgenre = true },
            label = { Text("Nuevo") },
            leadingIcon = { Icon(Icons.Outlined.Add, contentDescription = null) },
          )
        }
      }

      val platformSummary =
        listOfNotNull(
            platform.ifBlank { null },
            when (format) { "Physical" -> "Físico"; "Digital" -> "Digital"; else -> null },
            service.ifBlank { null }?.takeIf { format != "Physical" },
            playPlatform.ifBlank { null }?.let { "lo juegas en $it" },
          )
          .joinToString(" · ")
          .ifEmpty { "Sin plataforma" }
      var showPlayOn by remember { mutableStateOf(playPlatform.isNotBlank()) }
      Collapsible("Plataforma", platformSummary) {
        // Solo las plataformas en las que salió según IGDB (si IGDB no dice nada, todas)
        val igdbPlats = game.igdbPlatforms
        val ownedOptions = if (igdbPlats.isEmpty()) platformNames else (igdbPlats + "Streaming").distinct()
        SearchableField(
          if (igdbPlats.isEmpty()) "Plataforma" else "Plataforma (las de IGDB)",
          platform,
          ownedOptions,
          { platform = it },
          Modifier.fillMaxWidth(),
        )
        if (igdbPlats.isNotEmpty() && platform.isNotBlank() && igdbPlats.none { it.equals(platform.trim(), ignoreCase = true) } &&
          !platform.trim().equals("Streaming", ignoreCase = true)) {
          Text("Según IGDB no salió en ${platform.trim()}: ${igdbPlats.joinToString(", ")}.", color = Palette.warning, fontSize = 12.sp)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
          formats.forEach { f ->
            SoftChip(
              selected = format == f,
              onClick = { format = if (format == f) null else f },
              label = { Text(if (f == "Physical") "Físico" else f) },
            )
          }
        }
        if (format != "Physical") {
          SearchableField("Tienda o servicio", service, serviceNames, {
            service = it
            if (it.isNotBlank() && format == null) format = "Digital"
          }, Modifier.fillMaxWidth())
        }
        if (showPlayOn) {
          SearchableField("Lo juegas en (si es otra, p. ej. Steam Deck)", playPlatform, platformNames, { playPlatform = it }, Modifier.fillMaxWidth())
        } else {
          TextButton(onClick = { showPlayOn = true }) { Text("Lo juego en otra plataforma (Steam Deck, emulador…)") }
        }
      }

      val hoursSummary =
        listOfNotNull(
            (if (playtimeAuto) storePlaytime?.hours else played.asHours())?.let { "${it.asField()} h jugadas" },
            estimate.asHours()?.let { "dura ${it.asField()} h" },
          )
          .joinToString(" · ")
          .ifEmpty { "Sin horas" }
      Collapsible("Horas", hoursSummary) {
        if (storePlaytime != null) {
          FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            SoftChip(
              selected = playtimeAuto,
              onClick = { playtimeAuto = true; played = storePlaytime.hours.asField() },
              label = { Text("Sincronizadas (${storeLabel(storePlaytime.store)}: ${storePlaytime.hours.asField()} h)") },
            )
            SoftChip(selected = !playtimeAuto, onClick = { playtimeAuto = false }, label = { Text("Manual") })
          }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
          if (playtimeAuto) {
            Field("Jugadas", storePlaytime?.hours.asField(), {}, Modifier.weight(1f), number = true, enabled = false)
          } else {
            Field("Jugadas", played, { played = it }, Modifier.weight(1f), number = true)
          }
          Field("Duración a mano", estimate, { estimate = it }, Modifier.weight(1f), number = true, hint = "vacío = HLTB")
        }
        if (estimate.isBlank()) {
          Text("Qué cuenta de HowLongToBeat", color = Palette.textMuted, fontSize = 12.5.sp)
          FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            listOf("main" to game.hltb.main, "extra" to game.hltb.extra, "complete" to game.hltb.complete).forEach { (key, h) ->
              SoftChip(
                selected = durationGoal == key,
                onClick = { durationGoal = key },
                label = { Text(durationGoals.getValue(key) + (h?.let { " · ${fmtHours(it)}" } ?: "")) },
              )
            }
          }
        }
      }

      val opinionSummary =
        listOfNotNull(
            rating?.let { "${it / 2.0}".removeSuffix(".0").replace('.', ',') + " estrellas" },
            "con comentario".takeIf { review.isNotBlank() },
            "con notas".takeIf { notes.isNotBlank() },
          )
          .joinToString(" · ")
          .ifEmpty { "Sin nota" }
      Collapsible("Nota y comentarios", opinionSummary) {
        StarRating(rating, onChange = { rating = it })
        OutlinedTextField(
          value = review,
          onValueChange = { review = it },
          label = { Text("Comentario (tu reseña)") },
          modifier = Modifier.fillMaxWidth(),
          minLines = 2,
        )
        OutlinedTextField(
          value = notes,
          onValueChange = { notes = it },
          label = { Text("Notas para ti") },
          modifier = Modifier.fillMaxWidth(),
          minLines = 2,
        )
      }

      Collapsible("Etiquetas", tags.sorted().joinToString(", ").ifEmpty { "Sin etiquetas" }) {
        val suggestions = (allTags.value.orEmpty().map { it.tag } + tags).distinct()
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
          suggestions.forEach { t ->
            val on = t in tags
            SoftChip(selected = on, onClick = { tags = if (on) tags - t else tags + t }, label = { Text(t) })
          }
        }
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
          Field("Etiqueta nueva", newTag, { newTag = it }, Modifier.weight(1f))
          TextButton(
            enabled = newTag.isNotBlank(),
            onClick = {
              tags = tags + newTag.trim()
              newTag = ""
            },
          ) {
            Text("Añadir")
          }
        }
      }

      // La prioridad solo ordena las sugerencias de Reserva y la wishlist: no pinta nada en un carril
      if (place?.startsWith("lane:") != true) {
        Collapsible("Prioridad", priority ?: "Sin prioridad") {
          Text("Ordena las sugerencias cuando se libera un carril (Alta primero).", color = Palette.textMuted, fontSize = 12.sp)
          FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            SoftChip(selected = priority == null, onClick = { priority = null }, label = { Text("Sin prioridad") })
            priorities.forEach { p ->
              ColoredChip(p, priority == p, when (p) { "Alta" -> Color(0xFFE58A8A); "Media" -> Palette.warning; else -> Palette.accent }) { priority = p }
            }
          }
        }
      }

      val missingDate = status in listOf("terminado", "completado") && normalizeFinishDate(finishedOn) == null
      Button(onClick = { save() }, enabled = !saving && !missingDate, modifier = Modifier.fillMaxWidth()) {
        Text(if (saving) "Guardando…" else "Guardar", fontWeight = FontWeight.Bold)
      }
      TextButton(onClick = { confirmDelete = true }, modifier = Modifier.fillMaxWidth().padding(bottom = 16.dp)) {
        Text("Borrar juego", color = androidx.compose.ui.graphics.Color(0xFFE58A8A))
      }
    }
  }

  if (confirmDelete) {
    AlertDialog(
      onDismissRequest = { confirmDelete = false },
      title = { Text("¿Borrar ${game.name}?") },
      text = {
        Text(
          "Se borra del todo: tu ficha, copias, horas, nota, carriles, listas y su seguimiento de Relleno si lo tiene. No se puede deshacer. " +
            "Si solo quieres moverlo, cámbialo en «Dónde está»."
        )
      },
      confirmButton = {
        TextButton(onClick = {
          confirmDelete = false
          app.run {
            app.api.deleteGame(game.id)
            app.toast("${game.name} borrado")
            app.changed()
            onDeleted()
          }
        }) { Text("Borrar", color = androidx.compose.ui.graphics.Color(0xFFE58A8A)) }
      },
      dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("Cancelar") } },
    )
  }
  if (newSubgenre) {
    NewSubgenreDialog(
      onDismiss = { newSubgenre = false },
      onCreate = { family, variant ->
        newSubgenre = false
        app.run {
          val created = app.api.createSubgenre(family, variant)
          subgenres.reload()
          subgenreId = created.id
        }
      },
    )
  }
}

/** Bloque plegable: cerrado enseña solo el título y un resumen de lo que tiene. */
@Composable
internal fun Collapsible(title: String, summary: String, startOpen: Boolean = false, content: @Composable () -> Unit) {
  var open by remember { mutableStateOf(startOpen) }
  Column(
    Modifier.fillMaxWidth()
      .clip(RoundedCornerShape(14.dp))
      .background(Palette.surfaceHigh.copy(alpha = 0.6f))
  ) {
    Row(
      Modifier.fillMaxWidth().clickable { open = !open }.padding(horizontal = 14.dp, vertical = 12.dp),
      verticalAlignment = Alignment.CenterVertically,
    ) {
      Column(Modifier.weight(1f)) {
        Text(title, style = MaterialTheme.typography.titleSmall)
        if (!open) Text(summary, color = Palette.textMuted, fontSize = 12.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
      }
      Icon(
        if (open) Icons.Outlined.KeyboardArrowUp else Icons.Outlined.KeyboardArrowDown,
        contentDescription = if (open) "Plegar" else "Desplegar",
        tint = Palette.textMuted,
      )
    }
    AnimatedVisibility(open) {
      Column(Modifier.padding(start = 14.dp, end = 14.dp, bottom = 14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        content()
      }
    }
  }
}

/** Carril recomendado y por qué; al tocarlo se elige. */
@Composable
internal fun LaneAdvice(hint: LaneHint, selected: Boolean, onPick: () -> Unit) {
  val color = Palette.parse(hint.color)
  Row(
    Modifier.fillMaxWidth()
      .clip(RoundedCornerShape(12.dp))
      .background(color.copy(alpha = if (selected) 0.28f else 0.14f))
      .clickable(onClick = onPick)
      .padding(horizontal = 14.dp, vertical = 10.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(10.dp),
  ) {
    Box(Modifier.size(10.dp).clip(CircleShape).background(color))
    Column(Modifier.weight(1f)) {
      Text(
        "Recomendado: carril ${hint.code.removePrefix("C")} · ${fmtHours(hint.hours)}",
        fontWeight = FontWeight.SemiBold,
        fontSize = 13.5.sp,
      )
      Text(hint.reason, color = Palette.textMuted, fontSize = 12.sp)
    }
    Text(if (selected) "Elegido" else "Elegir", color = color, fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
  }
}

/** Selector de un solo sitio (carril, lista o wishlist) en un desplegable en vez de una pared de chips. */
@Composable
internal fun PlacePicker(place: String?, options: List<Triple<String?, String, Color>>, onPick: (String?) -> Unit) {
  var open by remember { mutableStateOf(false) }
  val current = options.firstOrNull { it.first == place }
  Box {
    Row(
      Modifier.fillMaxWidth()
        .clip(RoundedCornerShape(12.dp))
        .clickable { open = true }
        .padding(horizontal = 14.dp, vertical = 12.dp),
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
      Box(Modifier.size(10.dp).clip(CircleShape).background(current?.third ?: Palette.textMuted))
      Text(current?.second ?: "Elige dónde", Modifier.weight(1f), maxLines = 1, overflow = TextOverflow.Ellipsis)
      Icon(Icons.Outlined.KeyboardArrowDown, contentDescription = "Cambiar", tint = Palette.textMuted)
    }
    DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
      options.forEach { (key, label, color) ->
        DropdownMenuItem(
          leadingIcon = { Box(Modifier.size(10.dp).clip(CircleShape).background(color)) },
          text = { Text(label, fontWeight = if (key == place) FontWeight.Bold else null) },
          onClick = {
            onPick(key)
            open = false
          },
        )
      }
    }
  }
  Text("Un solo sitio: al cambiarlo se mueve, no se duplica.", color = Palette.textQuiet, fontSize = 11.5.sp)
}

@Composable
private fun Section(title: String, content: @Composable () -> Unit) {
  Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
    Text(title, style = MaterialTheme.typography.titleSmall)
    content()
  }
}

@Composable
private fun Field(
  label: String,
  value: String,
  onChange: (String) -> Unit,
  modifier: Modifier = Modifier,
  number: Boolean = false,
  hint: String? = null,
  enabled: Boolean = true,
) {
  OutlinedTextField(
    value = value,
    onValueChange = onChange,
    enabled = enabled,
    label = { Text(label, maxLines = 1, overflow = TextOverflow.Ellipsis) },
    placeholder = hint?.let { { Text(it) } },
    singleLine = true,
    keyboardOptions = if (number) KeyboardOptions(keyboardType = KeyboardType.Decimal) else KeyboardOptions.Default,
    modifier = modifier,
  )
}

@Composable
private fun NewSubgenreDialog(onDismiss: () -> Unit, onCreate: (String, String?) -> Unit) {
  var family by remember { mutableStateOf("") }
  var variant by remember { mutableStateOf("") }
  AlertDialog(
    onDismissRequest = onDismiss,
    title = { Text("Nuevo subgénero") },
    text = {
      Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Field("Familia (p. ej. JRPG)", family, { family = it }, Modifier.fillMaxWidth())
        Field("Variante (opcional, p. ej. clásico retro)", variant, { variant = it }, Modifier.fillMaxWidth())
      }
    },
    confirmButton = {
      TextButton(enabled = family.isNotBlank(), onClick = { onCreate(family.trim(), variant.trim().ifEmpty { null }) }) { Text("Crear") }
    },
    dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } },
  )
}


/** "2024" -> 31 dic, "2024-05" -> último día de mayo, "2024-05-12" tal cual; vacío o no válido -> null. */
internal fun normalizeFinishDate(text: String): String? {
  val t = text.trim().replace('/', '-')
  val parts = t.split("-").map { it.trim() }
  val y = parts.getOrNull(0)?.toIntOrNull()?.takeIf { it in 1970..2100 } ?: return null
  val m = parts.getOrNull(1)?.toIntOrNull()?.takeIf { it in 1..12 }
  val d = parts.getOrNull(2)?.toIntOrNull()
  val month = m ?: 12
  val leap = (y % 4 == 0 && y % 100 != 0) || y % 400 == 0
  val last = listOf(31, if (leap) 29 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]
  val day = d?.coerceIn(1, last) ?: last
  return "$y-${month.toString().padStart(2, '0')}-${day.toString().padStart(2, '0')}"
}


/** Chip con el color de lo que representa (subgénero, estado, carril…). */
@Composable
internal fun ColoredChip(label: String, selected: Boolean, color: Color, onClick: () -> Unit) {
  androidx.compose.material3.FilterChip(
    selected = selected,
    onClick = onClick,
    label = { Text(label) },
    colors =
      androidx.compose.material3.FilterChipDefaults.filterChipColors(
        labelColor = color.copy(alpha = 0.9f),
        selectedContainerColor = color.copy(alpha = 0.28f),
        selectedLabelColor = Palette.text,
      ),
    border = androidx.compose.foundation.BorderStroke(1.dp, color.copy(alpha = if (selected) 0.9f else 0.35f)),
  )
}

internal fun statusTint(status: String): Color =
  when (status) {
    "jugando" -> Color(0xFF8EA6FF)
    "pausado" -> Color(0xFFF5C98A)
    "terminado" -> Color(0xFF5CC8A8)
    "completado" -> Color(0xFF3FB68B)
    "abandonado" -> Color(0xFFE58A8A)
    else -> Color(0xFFB4BAC6)
  }
