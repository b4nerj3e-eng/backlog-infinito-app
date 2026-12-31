package dev.backloginfinito.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.background
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.GameCard
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.putJsonObject

/** Juegos elegidos para editar en bloque. Mantener pulsado un juego empieza la selección. */
class Selection {
  val ids = mutableStateListOf<Int>()
  val active: Boolean get() = ids.isNotEmpty()

  fun toggle(id: Int) {
    if (id in ids) ids.remove(id) else ids.add(id)
  }

  fun clear() = ids.clear()
}

/** Barra que sale mientras eliges juegos: cuántos, elegir todos, editar y cancelar. */
@Composable
fun SelectionBar(selection: Selection, all: List<GameCard>, onEdit: () -> Unit) {
  Row(
    Modifier.fillMaxWidth()
      .padding(horizontal = 12.dp, vertical = 6.dp)
      .background(Palette.surfaceHigh, RoundedCornerShape(14.dp))
      .padding(horizontal = 6.dp, vertical = 2.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    IconButton(onClick = { selection.clear() }) { Icon(Icons.Outlined.Close, contentDescription = "Cancelar") }
    Text("${selection.ids.size} elegidos", fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
    val allIds = all.map { it.id }.distinct()
    TextButton(onClick = {
      if (selection.ids.containsAll(allIds)) selection.clear()
      else allIds.forEach { if (it !in selection.ids) selection.ids.add(it) }
    }) { Text(if (selection.ids.containsAll(allIds)) "Ninguno" else "Todos") }
    Button(onClick = onEdit) {
      Icon(Icons.Outlined.Edit, contentDescription = null)
      Text("  Editar")
    }
  }
}

/** Cambiar varios juegos a la vez. Lo que dejes sin tocar no cambia. */
@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun BulkEditSheet(ids: List<Int>, cards: List<GameCard>, onDismiss: () -> Unit, onDone: () -> Unit) {
  val app = LocalApp.current
  val subgenres = rememberLoad { app.api.subgenres() }
  val allLists = rememberLoad { app.api.lists() }
  val allLanes = rememberLoad { app.api.lanes() }
  val allTags = rememberLoad { app.api.tags() }
  val known = rememberLoad { app.api.platforms() }
  val platformNames = known.value?.platforms.orEmpty().map { it.name }
  val serviceNames = known.value?.services.orEmpty().map { it.name }

  var status by remember { mutableStateOf<String?>(null) }
  var subgenreId by remember { mutableStateOf<Int?>(null) }
  var movePlace by remember { mutableStateOf(false) }
  var place by remember { mutableStateOf<String?>(null) }
  var platform by remember { mutableStateOf("") }
  var format by remember { mutableStateOf<String?>(null) }
  var service by remember { mutableStateOf("") }
  var priority by remember { mutableStateOf<String?>(null) }
  var addTag by remember { mutableStateOf("") }
  var removeTags by remember { mutableStateOf(setOf<String>()) }
  var saving by remember { mutableStateOf(false) }

  val selectedTags = cards.filter { it.id in ids }.flatMap { it.tags }.distinct().sorted()
  val nothing =
    status == null && subgenreId == null && !movePlace && platform.isBlank() && format == null && service.isBlank() &&
      priority == null && addTag.isBlank() && removeTags.isEmpty()

  fun apply() {
    saving = true
    val body = buildJsonObject {
      putJsonArray("ids") { ids.forEach { add(JsonPrimitive(it)) } }
      putJsonObject("changes") {
        status?.let { put("status", it) }
        subgenreId?.let { put("subgenre_id", it) }
        platform.trim().takeIf { it.isNotEmpty() }?.let { put("platform", it) }
        format?.let { put("format", it) }
        if (format == "Physical") put("service", "") else service.trim().takeIf { it.isNotEmpty() }?.let { put("service", it) }
        priority?.let { put("priority", it) }
      }
      if (movePlace) {
        put("move", true)
        put("place", place?.let { JsonPrimitive(it) } ?: kotlinx.serialization.json.JsonNull)
      }
      addTag.trim().takeIf { it.isNotEmpty() }?.let { t -> putJsonArray("add_tags") { add(JsonPrimitive(t)) } }
      if (removeTags.isNotEmpty()) putJsonArray("remove_tags") { removeTags.forEach { add(JsonPrimitive(it)) } }
    }
    app.run {
      try {
        app.api.bulkEdit(body)
        app.toast("${ids.size} juegos cambiados")
        app.changed()
        onDone()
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
      Text("Editar ${ids.size} juegos", style = MaterialTheme.typography.titleLarge)
      Text("Solo cambia lo que toques; lo demás se queda como está en cada juego.", color = Palette.textMuted, fontSize = 12.5.sp)

      Block("Dónde están") {
        if (!movePlace) {
          TextButton(onClick = { movePlace = true }) { Text("Moverlos a…") }
        } else {
          val options = buildList {
            // En Carriles solo si caben todos
            val free = allLanes.value?.lanes.orEmpty().filter { it.current == null }
            if (free.size >= ids.size) add(Triple("lane:${free.first().code}", "Carriles (huecos libres)", Palette.accent))
            allLists.value?.forEach { l -> add(Triple("list:${l.id}", l.name, chipColor(l.name))) }
            add(Triple("wishlist", "Wishlist", Palette.warning))
            add(Triple(null, "En ningún sitio (terminados)", Palette.textMuted))
          }
          PlacePicker(place, options) { place = it }
          TextButton(onClick = { movePlace = false; place = null }) { Text("No moverlos") }
        }
      }

      Block("Plataforma") {
        SearchableField("Plataforma (vacío = sin cambios)", platform, platformNames, { platform = it }, Modifier.fillMaxWidth())
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
          listOf("Digital" to "Digital", "Physical" to "Físico").forEach { (k, l) ->
            SoftChip(selected = format == k, onClick = { format = if (format == k) null else k }, label = { Text(l) })
          }
        }
        if (format != "Physical") {
          SearchableField("Tienda (vacío = sin cambios)", service, serviceNames, { service = it }, Modifier.fillMaxWidth())
        }
      }

      Block("Subgénero") {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
          subgenres.value?.forEach { s ->
            ColoredChip(s.label, subgenreId == s.id, chipColor(s.label)) { subgenreId = if (subgenreId == s.id) null else s.id }
          }
        }
      }

      Block("Estado") {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
          gameStatuses.forEach { s ->
            ColoredChip(statusLabel(s), status == s, statusTint(s)) { status = if (status == s) null else s }
          }
        }
        if (status in listOf("terminado", "completado")) {
          Text("Se les pone la fecha de hoy si no tenían.", color = Palette.textQuiet, fontSize = 11.5.sp)
        }
      }

      Block("Etiquetas") {
        OutlinedTextField(
          addTag,
          { addTag = it },
          label = { Text("Añadir etiqueta") },
          singleLine = true,
          modifier = Modifier.fillMaxWidth(),
        )
        val suggestions = allTags.value.orEmpty().map { it.tag }.filter { it !in selectedTags }.take(12)
        if (suggestions.isNotEmpty() && addTag.isBlank()) {
          FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            suggestions.forEach { t -> TextButton(onClick = { addTag = t }) { Text("+ $t", fontSize = 12.sp) } }
          }
        }
        if (selectedTags.isNotEmpty()) {
          Text("Quitar:", color = Palette.textMuted, fontSize = 12.sp)
          FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            selectedTags.forEach { t ->
              val on = t in removeTags
              SoftChip(selected = on, onClick = { removeTags = if (on) removeTags - t else removeTags + t }, label = { Text(t) })
            }
          }
        }
      }

      Block("Prioridad") {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
          listOf("Alta", "Media", "Baja").forEach { p ->
            ColoredChip(p, priority == p, when (p) { "Alta" -> Color(0xFFE58A8A); "Media" -> Palette.warning; else -> Palette.accent }) {
              priority = if (priority == p) null else p
            }
          }
        }
      }

      Button(onClick = { apply() }, enabled = !saving && !nothing, modifier = Modifier.fillMaxWidth().padding(bottom = 16.dp)) {
        Text(if (saving) "Guardando…" else "Aplicar a ${ids.size} juegos", fontWeight = FontWeight.Bold)
      }
    }
  }
}

@Composable
private fun Block(title: String, content: @Composable () -> Unit) {
  Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
    Text(title, style = MaterialTheme.typography.titleSmall)
    content()
  }
}
