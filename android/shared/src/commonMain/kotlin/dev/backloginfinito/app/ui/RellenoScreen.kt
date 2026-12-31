package dev.backloginfinito.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Timer
import androidx.compose.material.icons.automirrored.outlined.OpenInNew
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material.icons.outlined.RadioButtonUnchecked
import androidx.compose.material.icons.outlined.Pause
import androidx.compose.material.icons.outlined.PlayArrow
import androidx.compose.material.icons.outlined.Remove
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material.icons.outlined.Block
import androidx.compose.material.icons.outlined.Sync
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.Button
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.material.icons.outlined.Check
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.ui.draw.alpha
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.PlanTargetOut
import dev.backloginfinito.app.data.Plan
import dev.backloginfinito.app.data.GameProfile
import dev.backloginfinito.app.data.NewTrackerItemBody
import dev.backloginfinito.app.data.RellenoOut
import dev.backloginfinito.app.data.Tracker
import dev.backloginfinito.app.data.TrackerItem
import dev.backloginfinito.app.data.UntrackedGame
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** Pestaña Relleno: MMO y gachas con su progreso, rotación y planes. */
@Composable
fun RellenoScreen() {
  var openTracker by remember { mutableStateOf<Int?>(null) }
  val header: @Composable () -> Unit = {
    Column {
      val app = LocalApp.current
      var syncing by remember { mutableStateOf(false) }
      ScreenTitle(
        "Relleno",
        trailing = {
          RoundButton(
            androidx.compose.material.icons.Icons.Outlined.Sync,
            "Sincronizar con FF14, GW2 y WoW",
            enabled = !syncing,
            onClick = {
              syncing = true
              app.run {
                try {
                  val out = app.api.syncIntegrations()
                  app.changed()
                  app.toast(integrationSummary(out).joinToString(" · ").ifEmpty { "Configura FF14, GW2 o WoW en Ajustes" })
                } finally {
                  syncing = false
                }
              }
            },
          )
        },
      )
    }
  }
  RellenoList(header) { openTracker = it }
  openTracker?.let { id -> TrackerSheet(id) { openTracker = null } }
}

@Composable
private fun SegChip(label: String, selected: Boolean, color: Color = Palette.pick, onClick: () -> Unit) {
  SoftChip(
    color = color,
    selected = selected,
    onClick = onClick,
    label = { Text(label) },
  )
}

@Composable
private fun SectionLabel(text: String, trailing: @Composable (() -> Unit)? = null) {
  Row(Modifier.fillMaxWidth().padding(start = 20.dp, end = 12.dp, top = 24.dp, bottom = 8.dp), verticalAlignment = Alignment.CenterVertically) {
    SectionTitle(text, Modifier.weight(1f))
    trailing?.invoke()
  }
}

@Composable
private fun Panel(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
  Column(
    modifier
      .padding(horizontal = 20.dp, vertical = 4.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(22.dp))
      .background(Palette.surface)
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(8.dp),
  ) {
    content()
  }
}

// ---------------------------------------------------------------- Relleno

@Composable
private fun RellenoList(header: @Composable () -> Unit, onOpen: (Int) -> Unit) {
  val app = LocalApp.current
  val data = rememberLoad(cache = "relleno") { app.api.relleno() }
  var rotationDialog by remember { mutableStateOf(false) }
  var showPaused by remember { mutableStateOf(false) }
  var showUntracked by remember { mutableStateOf(false) }
  LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(bottom = LocalBottomSpace.current)) {
    item { header() }
    val out = data.value
    if (out == null) {
      item { if (data.errorMessage != null) ErrorBox(data.errorMessage!!, onRetry = { data.reload() }) else Loading() }
    } else {
      item { TodayPanel(out.today, onOpenTracker = onOpen, onChanged = { data.set(out.copy(today = it)) }) }
      item { RotationPanel(out, onConfigure = { rotationDialog = true }, onOpen = onOpen) }
      val active = out.trackers.filter { !it.archived }
      item { SectionLabel("Seguimientos · ${active.size}") }
      if (active.isEmpty()) {
        item {
          Text(
            "Aún no hay ninguno. Créalos desde los juegos de abajo o importa tu Excel en Ajustes.",
            color = Palette.textMuted,
            fontSize = 13.sp,
            modifier = Modifier.padding(horizontal = 20.dp),
          )
        }
      }
      items(active, key = { it.id }) { t -> TrackerRow(t) { onOpen(t.id) } }
      val paused = out.trackers.filter { it.archived }
      if (paused.isNotEmpty()) {
        item {
          SectionLabel("En pausa · ${paused.size}") {
            TextButton(onClick = { showPaused = !showPaused }) { Text(if (showPaused) "Ocultar" else "Ver") }
          }
        }
        if (showPaused) items(paused, key = { "p${it.id}" }) { t -> TrackerRow(t) { onOpen(t.id) } }
      }
      if (out.untracked.isNotEmpty()) {
        item {
          SectionLabel("Relleno sin seguimiento · ${out.untracked.size}") {
            TextButton(onClick = { showUntracked = !showUntracked }) { Text(if (showUntracked) "Ocultar" else "Ver") }
          }
        }
        if (showUntracked) items(out.untracked, key = { "u${it.id}" }) { g ->
          UntrackedRow(g) { kind ->
            app.run {
              val t = app.api.createTracker(g.id, kind)
              data.reload()
              onOpen(t.id)
            }
          }
        }
      }
    }
  }
  if (rotationDialog) {
    data.value?.let { out ->
      RotationSheet(out, onDismiss = { rotationDialog = false }) {
        rotationDialog = false
        data.reload()
        app.changed()
      }
    }
  }
}

@Composable
private fun RotationPanel(out: RellenoOut, onConfigure: () -> Unit, onOpen: (Int) -> Unit) {
  Panel(Modifier.padding(top = 8.dp)) {
    Row(verticalAlignment = Alignment.CenterVertically) {
      Column(Modifier.weight(1f)) {
        Text("Rotación semanal", color = Palette.textMuted, fontSize = 13.sp)
        Text(
          if (out.rotation.weeks == 0) "Sin rotación · toca Ajustar" else "Semana ${out.rotation.current} de ${out.rotation.weeks}",
          fontWeight = FontWeight.Bold,
          fontSize = 17.sp,
        )
      }
      TextButton(onClick = onConfigure) { Text("Ajustar") }
    }
    if (out.rotation.weeks > 0) {
      if (out.thisWeek.isEmpty()) {
        Text("Nada asignado a esta semana. Toca «Ajustar» para repartir los juegos por semanas.", color = Palette.textMuted, fontSize = 13.sp)
      } else {
        Text(
          "No cambia por calendario: pasa a la siguiente cuando marques en Hoy el objetivo de todos los juegos de esta semana.",
          color = Palette.textMuted,
          fontSize = 12.5.sp,
        )
      }
      out.thisWeek.forEach { t ->
        Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable { onOpen(t.id) }.padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
          Cover(t.game?.coverUrl, t.title, Modifier.width(48.dp).height(64.dp), corner = 10.dp, showName = false)
          Spacer(Modifier.width(12.dp))
          Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(t.title, fontWeight = FontWeight.Medium, fontSize = 15.5.sp, lineHeight = 18.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Text(nextLabel(t), color = Palette.textMuted, fontSize = 13.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
          }
        }
      }
    }
  }
}

private fun nextLabel(t: Tracker): String {
  val n = t.next ?: return if (t.total > 0) "Todo hecho" else "Sin elementos"
  val prefix = n.section?.let { "$it · " } ?: ""
  return if (t.kind == "levels") {
    prefix + n.name + " · nivel ${n.level ?: "?"}" + (n.target?.let { " → $it" } ?: "")
  } else {
    prefix + n.name
  }
}

@Composable
private fun TrackerRow(t: Tracker, onClick: () -> Unit) {
  Row(
    Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 20.dp, vertical = 8.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    Cover(t.game?.coverUrl, t.title, Modifier.width(54.dp).height(72.dp), corner = 12.dp, showName = false)
    Spacer(Modifier.width(14.dp))
    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(5.dp)) {
      Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(t.title, fontWeight = FontWeight.Medium, fontSize = 16.sp, lineHeight = 19.sp, maxLines = 2, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        t.rotationWeek?.let { Text("S$it", color = Palette.accent, fontSize = 13.sp, fontWeight = FontWeight.Bold) }
        Text("${t.done}/${t.total}${t.unit?.let { " $it" }.orEmpty()}", color = Palette.textMuted, fontSize = 13.sp)
      }
      ProgressLine(if (t.total > 0) t.done.toFloat() / t.total else 0f, colorFor(t.title), height = 4.dp)
      Text(nextLabel(t), color = Palette.textMuted, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
  }
}

@Composable
private fun UntrackedRow(g: UntrackedGame, onCreate: (String) -> Unit) {
  var ask by remember { mutableStateOf(false) }
  Row(
    Modifier.fillMaxWidth().padding(horizontal = 20.dp, vertical = 6.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    Cover(g.coverUrl, g.name, Modifier.width(42.dp).height(56.dp), corner = 10.dp, showName = false)
    Spacer(Modifier.width(14.dp))
    Column(Modifier.weight(1f)) {
      Text(g.name, fontSize = 15.sp, lineHeight = 18.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
      g.list?.let { Text(it, color = Palette.textMuted, fontSize = 12.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis) }
    }
    TextButton(onClick = { ask = true }) { Text("Seguir") }
  }
  if (ask) {
    AlertDialog(
      onDismissRequest = { ask = false },
      title = { Text("¿Qué quieres seguir de ${g.name}?") },
      text = { Text("Lista: expansiones, zonas, capítulos… Niveles: personajes o clases con nivel actual y meta.") },
      confirmButton = { TextButton(onClick = { ask = false; onCreate("checklist") }) { Text("Lista") } },
      dismissButton = { TextButton(onClick = { ask = false; onCreate("levels") }) { Text("Niveles") } },
    )
  }
}

/**
 * Rotación semanal: cuántas semanas tiene el ciclo, cuál es esta, y en qué semana va cada juego de Relleno
 * con su objetivo del día. Los de la semana actual salen en Hoy; los que están fuera de la rotación
 * pero tienen objetivo salen todos los días.
 */
@OptIn(ExperimentalMaterial3Api::class, androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun RotationSheet(out: RellenoOut, onDismiss: () -> Unit, onSaved: () -> Unit) {
  val app = LocalApp.current
  var weeks by remember { mutableStateOf(out.rotation.weeks.coerceAtLeast(1)) }
  var current by remember { mutableStateOf(out.rotation.current ?: 1) }
  val trackers = out.trackers.filter { !it.archived }
  val week = remember { androidx.compose.runtime.mutableStateMapOf<Int, Int?>().apply { trackers.forEach { put(it.id, it.rotationWeek) } } }
  val goal = remember { androidx.compose.runtime.mutableStateMapOf<Int, String>().apply { trackers.forEach { put(it.id, it.dailyGoal.orEmpty()) } } }
  var saving by remember { mutableStateOf(false) }

  ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Palette.sheet) {
    LazyColumn(Modifier.padding(horizontal = 20.dp), contentPadding = PaddingValues(bottom = 28.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
      item {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
          Text("Rotación semanal", style = MaterialTheme.typography.titleMedium)
          Text(
            "Pon cada juego en su semana del ciclo. Los de la semana actual salen en Hoy con su objetivo. Si un juego está fuera de la rotación pero le pones objetivo, sale en Hoy todos los días (como FF14 o WoW Forever).",
            color = Palette.textMuted,
            fontSize = 12.5.sp,
          )
          Text("Semanas del ciclo", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
          androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            (1..6).forEach { n -> SegChip("$n", weeks == n) { weeks = n; if (current > n) current = n } }
          }
          Text("Esta semana es la", fontWeight = FontWeight.SemiBold, fontSize = 13.sp)
          androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            (1..weeks).forEach { n -> SegChip("Semana $n", current == n) { current = n } }
          }
        }
      }
      items(trackers, key = { it.id }) { t ->
        Column(
          Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(Palette.background).padding(12.dp),
          verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
          Row(verticalAlignment = Alignment.CenterVertically) {
            Cover(t.game?.coverUrl, t.title, Modifier.width(28.dp).height(38.dp), corner = 5.dp, showName = false)
            Spacer(Modifier.width(10.dp))
            Text(t.title, fontWeight = FontWeight.SemiBold, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
          }
          androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            SegChip("Fuera", week[t.id] == null) { week[t.id] = null }
            (1..weeks).forEach { n -> SegChip("S$n", week[t.id] == n) { week[t.id] = n } }
          }
          OutlinedTextField(
            goal[t.id].orEmpty(),
            { goal[t.id] = it },
            placeholder = { Text(if (week[t.id] != null) "Objetivo del día (vacío = uno por defecto)" else "Objetivo diario (vacío = no sale en Hoy)", fontSize = 13.sp) },
            singleLine = true,
            textStyle = androidx.compose.ui.text.TextStyle(fontSize = 13.5.sp, color = Palette.text),
            modifier = Modifier.fillMaxWidth(),
          )
        }
      }
      item {
        androidx.compose.material3.Button(
          enabled = !saving,
          onClick = {
            saving = true
            app.run {
              try {
                app.api.setRotation(weeks, current)
                trackers.forEach { t ->
                  val w = week[t.id]
                  val g = goal[t.id].orEmpty().trim()
                  if (w != t.rotationWeek || g != t.dailyGoal.orEmpty()) {
                    app.api.patchTracker(t.id, buildJsonObject {
                      put("rotation_week", w ?: 0)
                      put("daily_goal", g)
                    })
                  }
                }
                app.toast("Rotación guardada")
                onSaved()
              } finally {
                saving = false
              }
            }
          },
          modifier = Modifier.fillMaxWidth().height(48.dp),
        ) { Text(if (saving) "Guardando…" else "Guardar", fontWeight = FontWeight.Bold) }
      }
    }
  }
}

// ---------------------------------------------------------------- Ficha de seguimiento

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun TrackerSheet(id: Int, onDismiss: () -> Unit) {
  val app = LocalApp.current
  val data = rememberLoad(id, cache = "tracker") { app.api.tracker(id) }
  var editing by remember { mutableStateOf(false) }
  var editItem by remember { mutableStateOf<TrackerItem?>(null) }
  fun update(block: suspend () -> Tracker) = app.run { data.set(block()) }

  ModalBottomSheet(
    onDismissRequest = {
      app.changed()
      onDismiss()
    },
    sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
    containerColor = Palette.background,
    dragHandle = null,
  ) {
    val t = data.value
    if (t == null) {
      if (data.errorMessage != null) ErrorBox(data.errorMessage!!, onRetry = { data.reload() }) else Loading()
      return@ModalBottomSheet
    }
    val color = colorFor(t.title)
    LazyColumn(Modifier.fillMaxWidth().fillMaxHeight(0.94f), contentPadding = PaddingValues(bottom = 32.dp)) {
      item {
        TrackerHeader(
          t,
          color,
          onEdit = { editing = true },
          onPause = {
            app.run {
              val out = app.api.patchTracker(t.id, buildJsonObject { put("archived", !t.archived) })
              app.toast(
                when {
                  out.removed -> "${t.title} vuelve a «Relleno sin seguimiento» (no tenía progreso)"
                  t.archived -> "${t.title} vuelve a Relleno"
                  else -> "${t.title} en pausa. El progreso se queda guardado."
                }
              )
              app.changed()
              onDismiss()
            }
          },
        )
        t.notes?.let { Text(it, color = Palette.textMuted, fontSize = 14.sp, modifier = Modifier.padding(horizontal = 20.dp, vertical = 6.dp)) }
        t.profile?.let { ProfileCard(it, color) }
        val game = t.game
        if (game != null && t.trophies.isNotEmpty()) {
          Column(Modifier.padding(vertical = 14.dp)) { TrophiesSection(game.id, t.title, t.trophies, color) }
        }
        t.plan?.let { plan -> PlanCard(plan, color, update = { block -> update(block) }) }
        Text(
          if (t.kind == "levels") "Toca − / + para cambiar el nivel. Mantén pulsado para editar."
          else "Toca para cambiar el estado (pendiente → en curso → hecho). Mantén pulsado para editar.",
          color = Palette.textQuiet,
          fontSize = 12.5.sp,
          lineHeight = 16.sp,
          modifier = Modifier.padding(start = 20.dp, end = 20.dp, top = 14.dp, bottom = 4.dp),
        )
      }
      var lastSection: String? = null
      t.items.forEach { ti ->
        if (ti.section != null && ti.section != lastSection) {
          val label = ti.section
          item(key = "s${ti.id}") {
            val role = roleStyle(t.title, label)
            if (role != null && t.kind == "levels") RoleHeader(role) else SectionLabel(label)
          }
        }
        lastSection = ti.section
        item(key = ti.id) {
          if (t.kind == "levels") {
            LevelCard(
              ti,
              color = levelColor(t.title, ti),
              onLevel = { delta -> update { app.api.patchTrackerItem(ti.id, buildJsonObject { put("add_levels", delta) }) } },
              onEdit = { editItem = ti },
            )
          } else ItemRow(
            ti,
            levels = false,
            onCycle = {
              val nextStatus =
                when (ti.status) {
                  "pendiente" -> "en_curso"
                  "en_curso" -> "hecho"
                  else -> "pendiente"
                }
              update { app.api.patchTrackerItem(ti.id, buildJsonObject { put("status", nextStatus) }) }
            },
            onLevel = { delta -> update { app.api.patchTrackerItem(ti.id, buildJsonObject { put("add_levels", delta) }) } },
            onEdit = { editItem = ti },
          )
        }
      }
      item { AddItemRow(levels = t.kind == "levels", lastSection = t.items.lastOrNull()?.section) { body -> update { app.api.addTrackerItem(t.id, body) } } }
      if (t.kind == "checklist") {
        item {
          TextButton(
            onClick = {
              app.run {
                val before = t.items.size
                val out = app.api.trackerFromIgdb(t.id)
                data.set(out)
                val n = out.items.size - before
                app.toast(if (n > 0) "Añadidas $n expansiones y DLC de IGDB" else "IGDB no tiene más expansiones de este juego")
              }
            },
            modifier = Modifier.padding(horizontal = 12.dp),
          ) { Text("Añadir expansiones y DLC desde IGDB") }
          if (t.items.any { it.section == "Expansiones" || it.section == "DLC" }) {
            TextButton(
              onClick = { update { app.api.removeIgdbItems(t.id) } },
              modifier = Modifier.padding(horizontal = 12.dp),
            ) { Text("Quitar lo añadido desde IGDB (lo pendiente)", color = Palette.textMuted) }
          }
        }
      }
    }
    if (editing) {
      TrackerEditDialog(
        t,
        onDismiss = { editing = false },
        onSave = { changes ->
          editing = false
          update { app.api.patchTracker(t.id, changes) }
        },
        onDelete = {
          editing = false
          app.run {
            app.api.deleteTracker(t.id)
            app.changed()
            onDismiss()
          }
        },
      )
    }
    editItem?.let { item ->
      ItemEditDialog(
        item,
        levels = t.kind == "levels",
        color = if (t.kind == "levels") levelColor(t.title, item) else color,
        onDismiss = { editItem = null },
        onSave = { changes ->
          editItem = null
          update { app.api.patchTrackerItem(item.id, changes) }
        },
        onDelete = {
          editItem = null
          update { app.api.deleteTrackerItem(item.id) }
        },
      )
    }
  }
}

/** Cabecera de la ficha: la imagen del juego fundida con el fondo, su portada y lo que llevas. */
@Composable
private fun TrackerHeader(t: Tracker, color: Color, onEdit: () -> Unit, onPause: () -> Unit) {
  Box(Modifier.fillMaxWidth()) {
    (t.game?.backgroundUrl ?: t.game?.coverUrl)?.let { url ->
      coil3.compose.AsyncImage(
        url,
        contentDescription = null,
        contentScale = androidx.compose.ui.layout.ContentScale.Crop,
        modifier = Modifier.fillMaxWidth().height(230.dp),
      )
    }
    Box(
      Modifier.fillMaxWidth().height(231.dp).background(
        Brush.verticalGradient(
          0f to Palette.background.copy(alpha = 0.35f),
          0.35f to Palette.background.copy(alpha = 0.2f),
          0.7f to Palette.background.copy(alpha = 0.78f),
          1f to Palette.background,
        )
      )
    )
    Box(Modifier.align(Alignment.TopCenter).padding(top = 10.dp).size(width = 36.dp, height = 4.dp).clip(RoundedCornerShape(50)).background(Color.White.copy(alpha = 0.6f)))
    val overImage = Palette.background.copy(alpha = 0.6f)
    Row(Modifier.align(Alignment.TopEnd).padding(top = 22.dp, end = 16.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
      RoundButton(
        if (t.archived) Icons.Outlined.PlayArrow else Icons.Outlined.Pause,
        if (t.archived) "Reanudar" else "Pausar",
        onPause,
        background = overImage,
      )
      RoundButton(Icons.Outlined.Edit, "Editar seguimiento", onEdit, background = overImage)
    }
    Column(Modifier.padding(start = 20.dp, end = 20.dp, top = 112.dp, bottom = 10.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
      Row(verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(16.dp)) {
        Cover(t.game?.coverUrl, t.title, Modifier.width(90.dp).height(120.dp), corner = 16.dp, showName = false)
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
          Text(t.title, style = MaterialTheme.typography.headlineSmall)
          t.dailyGoal?.let { Text("Cada día: $it", color = color, fontSize = 14.sp, lineHeight = 18.sp, fontWeight = FontWeight.Medium) }
        }
      }
      if (t.total > 0) {
        Column(verticalArrangement = Arrangement.spacedBy(7.dp)) {
          Row(verticalAlignment = Alignment.Bottom) {
            Text("${t.done}", fontWeight = FontWeight.Bold, fontSize = 26.sp, lineHeight = 28.sp)
            Text(" de ${t.total} ${t.unit?.let { "$it " }.orEmpty()}hechos", color = Color(0xFFD0D3D9), fontSize = 15.sp, modifier = Modifier.weight(1f).padding(bottom = 2.dp))
            t.rotationWeek?.let { Text("Semana $it", color = Color(0xFFD0D3D9), fontSize = 14.sp, modifier = Modifier.padding(bottom = 2.dp)) }
          }
          ProgressLine(t.done.toFloat() / t.total, color)
        }
      }
    }
  }
}

private fun statusColor(status: String): Color =
  when (status) {
    "hecho" -> Color(0xFF5CC8A8)
    "en_curso" -> Color(0xFFF5C98A)
    "descartado" -> Color(0xFFE58A8A)
    else -> Color(0xFF8A91A0)
  }

@Composable
private fun ItemRow(item: TrackerItem, levels: Boolean, onCycle: () -> Unit, onLevel: (Int) -> Unit, onEdit: () -> Unit) {
  val reached = levels && item.target != null && item.level != null && item.level >= item.target
  val done = item.status == "hecho" || item.status == "descartado" || reached
  Row(
    Modifier.fillMaxWidth()
      .combinedClickable(onClick = { if (!levels) onCycle() else onEdit() }, onLongClick = onEdit)
      .padding(horizontal = 20.dp, vertical = 7.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    if (!levels) {
      Icon(
        when (item.status) {
          "hecho" -> Icons.Outlined.CheckCircle
          "en_curso" -> Icons.Outlined.Schedule
          "descartado" -> Icons.Outlined.Block
          else -> Icons.Outlined.RadioButtonUnchecked
        },
        contentDescription = item.status,
        tint = statusColor(item.status),
        modifier = Modifier.size(24.dp),
      )
      Spacer(Modifier.width(14.dp))
    }
    Column(Modifier.weight(1f)) {
      Text(
        item.name,
        fontSize = 15.5.sp,
        lineHeight = 19.sp,
        fontWeight = if (item.status == "en_curso") FontWeight.SemiBold else FontWeight.Normal,
        color = if (done) Palette.textMuted else Palette.text,
        textDecoration = if (item.status == "descartado") TextDecoration.LineThrough else null,
      )
      item.note?.let { Text(it, color = Palette.textQuiet, fontSize = 13.sp, lineHeight = 16.sp) }
    }
    if (levels) {
      SmallRoundButton(Icons.Outlined.Remove, "Bajar nivel") { onLevel(-1) }
      Text(
        "${item.level ?: 0}" + (item.target?.let { " / $it" } ?: ""),
        color = if (reached) Palette.good else Palette.text,
        fontWeight = FontWeight.Bold,
        fontSize = 14.sp,
        modifier = Modifier.padding(horizontal = 8.dp),
      )
      // El + se para en la meta (p. ej. 90): no se puede pasar de ahí a mano
      SmallRoundButton(Icons.Outlined.Add, "Subir nivel", enabled = item.target == null || (item.level ?: 0) < item.target) { onLevel(1) }
    }
  }
}

@Composable
private fun SmallRoundButton(
  icon: androidx.compose.ui.graphics.vector.ImageVector,
  label: String,
  enabled: Boolean = true,
  onClick: () -> Unit,
) {
  Box(
    Modifier.size(36.dp).clip(RoundedCornerShape(50)).background(Palette.glass).clickable(enabled = enabled, onClick = onClick),
    contentAlignment = Alignment.Center,
  ) {
    Icon(icon, contentDescription = label, modifier = Modifier.size(18.dp), tint = if (enabled) Palette.text else Palette.textQuiet.copy(alpha = 0.4f))
  }
}

@Composable
private fun AddItemRow(levels: Boolean, lastSection: String?, onAdd: (NewTrackerItemBody) -> Unit) {
  var name by remember { mutableStateOf("") }
  var section by remember(lastSection) { mutableStateOf(lastSection.orEmpty()) }
  var level by remember { mutableStateOf("") }
  var target by remember { mutableStateOf("") }
  var open by remember { mutableStateOf(false) }
  if (!open) {
    PillButton(
      if (levels) "Añadir personaje o clase" else "Añadir a la lista",
      Icons.Outlined.Add,
      { open = true },
      Modifier.padding(horizontal = 20.dp, vertical = 14.dp).fillMaxWidth(),
    )
    return
  }
  Column(Modifier.padding(horizontal = 20.dp, vertical = 14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
    SectionTitle("Añadir")
    OutlinedTextField(name, { name = it }, label = { Text(if (levels) "Personaje o clase" else "Nombre") }, singleLine = true, modifier = Modifier.fillMaxWidth())
    OutlinedTextField(section, { section = it }, label = { Text("Grupo (opcional)") }, singleLine = true, modifier = Modifier.fillMaxWidth())
    if (levels) {
      Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedTextField(level, { level = it.filter(Char::isDigit) }, label = { Text("Nivel") }, singleLine = true, modifier = Modifier.weight(1f))
        OutlinedTextField(target, { target = it.filter(Char::isDigit) }, label = { Text("Meta") }, singleLine = true, modifier = Modifier.weight(1f))
      }
    }
    Button(
      enabled = name.isNotBlank(),
      onClick = {
        onAdd(NewTrackerItemBody(name.trim(), section.trim().ifBlank { null }, null, level.toIntOrNull(), target.toIntOrNull()))
        name = ""
        level = ""
        target = ""
      },
      modifier = Modifier.fillMaxWidth(),
    ) {
      Text("Añadir")
    }
  }
}

@Composable
private fun TrackerEditDialog(t: Tracker, onDismiss: () -> Unit, onSave: (kotlinx.serialization.json.JsonObject) -> Unit, onDelete: () -> Unit) {
  var title by remember { mutableStateOf(t.title) }
  var week by remember { mutableStateOf(t.rotationWeek?.toString().orEmpty()) }
  var daily by remember { mutableStateOf(t.dailyGoal.orEmpty()) }
  var notes by remember { mutableStateOf(t.notes.orEmpty()) }
  var archived by remember { mutableStateOf(t.archived) }
  var cap by remember { mutableStateOf(t.levelCap?.toString().orEmpty()) }
  var confirmDelete by remember { mutableStateOf(false) }
  AlertDialog(
    onDismissRequest = onDismiss,
    title = { Text("Editar seguimiento") },
    text = {
      Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedTextField(title, { title = it }, label = { Text("Nombre") }, singleLine = true)
        OutlinedTextField(week, { week = it.filter(Char::isDigit) }, label = { Text("Semana de la rotación (vacío = ninguna)") }, singleLine = true)
        OutlinedTextField(daily, { daily = it }, label = { Text("Objetivo diario (opcional)") }, singleLine = true)
        OutlinedTextField(notes, { notes = it }, label = { Text("Notas") })
        if (t.kind == "levels") {
          OutlinedTextField(cap, { cap = it.filter(Char::isDigit) }, label = { Text("Nivel máximo de la expansión (vacío = ninguno)") }, singleLine = true)
          Text(
            "Cada clase sube por fases hasta este nivel y queda cerrada. Al subirlo (nueva expansión), las que ya estaban al máximo se quedan como están.",
            color = Palette.textMuted,
            fontSize = 11.5.sp,
          )
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
          Checkbox(archived, { archived = it })
          Text("En pausa (guarda el progreso)", fontSize = 13.sp)
        }
        TextButton(onClick = { confirmDelete = true }) { Text("Borrar seguimiento", color = Color(0xFFE58A8A)) }
      }
    },
    confirmButton = {
      TextButton(onClick = {
        onSave(
          buildJsonObject {
            put("title", title)
            put("rotation_week", week.toIntOrNull() ?: 0)
            put("daily_goal", daily)
            put("notes", notes)
            put("archived", archived)
            if (t.kind == "levels") put("level_cap", cap.toIntOrNull() ?: 0)
          }
        )
      }) { Text("Guardar") }
    },
    dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } },
  )
  if (confirmDelete) {
    AlertDialog(
      onDismissRequest = { confirmDelete = false },
      title = { Text("¿Borrar el seguimiento?") },
      text = { Text("Se pierde la lista con todo su progreso.") },
      confirmButton = { TextButton(onClick = { confirmDelete = false; onDelete() }) { Text("Borrar") } },
      dismissButton = { TextButton(onClick = { confirmDelete = false }) { Text("Cancelar") } },
    )
  }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ItemEditDialog(
  item: TrackerItem,
  levels: Boolean,
  color: Color,
  onDismiss: () -> Unit,
  onSave: (kotlinx.serialization.json.JsonObject) -> Unit,
  onDelete: () -> Unit,
) {
  var name by remember { mutableStateOf(item.name) }
  var section by remember { mutableStateOf(item.section.orEmpty()) }
  var note by remember { mutableStateOf(item.note.orEmpty()) }
  var status by remember { mutableStateOf(item.status) }
  var level by remember { mutableStateOf(item.level?.toString().orEmpty()) }
  var target by remember { mutableStateOf(item.target?.toString().orEmpty()) }
  var funScore by remember { mutableStateOf(item.`fun` ?: 0) }
  // La ventana lleva el color de la clase, como su tarjeta de la lista
  val scheme = MaterialTheme.colorScheme.copy(primary = readable(color), onPrimary = Palette.background, outline = color.copy(alpha = 0.55f))
  MaterialTheme(colorScheme = scheme, typography = MaterialTheme.typography, shapes = MaterialTheme.shapes) { AlertDialog(
    onDismissRequest = onDismiss,
    containerColor = lerp(Palette.theme.surface, color, 0.24f),
    title = {
      Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(item.name, style = MaterialTheme.typography.headlineSmall)
        item.section?.let { Text(it, color = readable(color), fontSize = 14.sp, fontWeight = FontWeight.Medium) }
      }
    },
    text = {
      Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedTextField(name, { name = it }, label = { Text("Nombre") }, singleLine = true)
        OutlinedTextField(section, { section = it }, label = { Text("Grupo") }, singleLine = true)
        OutlinedTextField(note, { note = it }, label = { Text("Nota") })
        if (levels) {
          Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(level, { level = it.filter(Char::isDigit) }, label = { Text("Nivel") }, singleLine = true, modifier = Modifier.weight(1f))
            OutlinedTextField(target, { target = it.filter(Char::isDigit) }, label = { Text("Meta") }, singleLine = true, modifier = Modifier.weight(1f))
          }
        }
        if (levels) {
          Text("Diversión", color = Palette.textMuted, fontSize = 12.5.sp)
          Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            (1..10).forEach { n ->
              val c = funColor(n)
              Box(
                Modifier.weight(1f).height(34.dp)
                  .clip(RoundedCornerShape(8.dp))
                  .background(if (funScore == n) c else c.copy(alpha = 0.18f))
                  .clickable { funScore = if (funScore == n) 0 else n },
                contentAlignment = Alignment.Center,
              ) {
                Text("$n", fontWeight = FontWeight.Bold, fontSize = 13.sp, color = if (funScore == n) Color(0xFF15171C) else c)
              }
            }
          }
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
          listOf("pendiente" to "Pendiente", "en_curso" to "En curso", "hecho" to "Hecho", "descartado" to "Descartado").forEach { (key, label) ->
            SegChip(label, status == key, readable(color)) { status = key }
          }
        }
        TextButton(onClick = onDelete) { Text("Quitar de la lista", color = Color(0xFFE58A8A)) }
      }
    },
    confirmButton = {
      TextButton(onClick = {
        onSave(
          buildJsonObject {
            put("name", name)
            put("section", section)
            put("note", note)
            put("status", status)
            if (levels) {
              level.toIntOrNull()?.let { put("level", it) }
              val tgt = target.toIntOrNull()
              if (tgt != null) put("target", tgt) else put("clear_target", true)
              put("fun", funScore)
            }
          }
        )
      }) { Text("Guardar") }
    },
    dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } },
  ) }
}

// ---------------------------------------------------------------- Personajes y clases (WoW, FF14…)

/** Colores oficiales de clase de WoW, buscados por nombre en español o inglés. */
private val wowClasses: List<Pair<List<String>, Color>> =
  listOf(
    listOf("cazador de demonios", "cazadora de demonios", "demon hunter") to Color(0xFFA330C9),
    listOf("caballero de la muerte", "death knight") to Color(0xFFC41E3A),
    listOf("evocador", "evocadora", "evoker") to Color(0xFF33937F),
    listOf("guerrer", "warrior") to Color(0xFFC69B6D),
    listOf("palad") to Color(0xFFF48CBA),
    listOf("cazador", "cazadora", "hunter") to Color(0xFFAAD372),
    listOf("pícar", "picar", "rogue") to Color(0xFFFFF468),
    listOf("sacerdot", "priest") to Color(0xFFF2F2F2),
    listOf("chamán", "chaman", "shaman") to Color(0xFF0070DD),
    listOf("brujo", "bruja", "warlock") to Color(0xFF8788EE),
    listOf("monje", "monk") to Color(0xFF00FF98),
    listOf("druid") to Color(0xFFFF7C0A),
    listOf("mago", "maga", "mage") to Color(0xFF3FC7EB),
  )

private val tankColor = Color(0xFF4A78E0)
private val healerColor = Color(0xFF4CB86A)
private val dpsColor = Color(0xFFD25A5A)
private val rangedColor = Color(0xFFE39A55)
private val casterColor = Color(0xFFB07BE0)

private val ff14Tanks = listOf("paladin", "paladín", "warrior", "dark knight", "gunbreaker", "gladiator", "marauder")
private val ff14Healers = listOf("white mage", "scholar", "astrologian", "sage", "conjurer")

private fun isWow(title: String) = title.contains("warcraft", true) || title.contains("wow", true)

private fun isFf14(title: String) = title.contains("final fantasy xiv", true) || title.contains("ff14", true) || title.contains("ffxiv", true)

/** Color de la clase de WoW que nombra el texto, si nombra alguna. */
private fun wowColor(text: String): Color? = text.lowercase().let { t -> wowClasses.firstOrNull { (keys, _) -> keys.any { it in t } }?.second }

/** El mismo color, aclarado si es demasiado oscuro para leerse sobre el fondo. */
private fun readable(color: Color): Color = if (color.luminance() < 0.3f) lerp(color, Color.White, 0.4f) else color

fun levelColor(trackerTitle: String, item: TrackerItem): Color {
  if (isFf14(trackerTitle)) return jobRole(item.name).color
  return wowColor(item.name + " " + item.note.orEmpty()) ?: colorFor(item.name)
}

private data class RoleStyle(val label: String, val color: Color)

private val jobRoles =
  listOf(
    RoleStyle("Tanques", tankColor),
    RoleStyle("Sanadores", healerColor),
    RoleStyle("DPS cuerpo a cuerpo", dpsColor),
    RoleStyle("DPS a distancia", rangedColor),
    RoleStyle("DPS mágico", casterColor),
  )

private fun jobRole(job: String): RoleStyle {
  val name = job.lowercase()
  return when {
    ff14Tanks.any { name.startsWith(it) } -> jobRoles[0]
    ff14Healers.any { name.startsWith(it) } -> jobRoles[1]
    listOf("archer", "bard", "machinist", "dancer").any { name.startsWith(it) } -> jobRoles[3]
    listOf("thaumaturge", "black mage", "arcanist", "summoner", "red mage", "pictomancer", "blue mage").any { name.startsWith(it) } -> jobRoles[4]
    else -> jobRoles[2]
  }
}

/** Cabeceras de rol de FF14 (Fending, Healing…) con su color. */
private fun roleStyle(trackerTitle: String, section: String): RoleStyle? {
  if (!isFf14(trackerTitle)) return null
  return when (section.lowercase()) {
    "fending", "tanks", "tanques" -> RoleStyle("Tanques", tankColor)
    "healing", "healers", "sanadores" -> RoleStyle("Sanadores", healerColor)
    "striking", "maiming", "scouting" -> RoleStyle("DPS cuerpo a cuerpo · $section", dpsColor)
    "aiming" -> RoleStyle("DPS a distancia · $section", rangedColor)
    "casting" -> RoleStyle("DPS mágico · $section", casterColor)
    else -> null
  }
}

@Composable
private fun RoleHeader(role: RoleStyle) {
  Row(
    Modifier.fillMaxWidth().padding(start = 20.dp, end = 20.dp, top = 22.dp, bottom = 6.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(9.dp),
  ) {
    Dot(role.color, 10.dp)
    Text(role.label, style = MaterialTheme.typography.titleMedium)
  }
}

private val funRegex = Regex("""(?i)diversi[oó]n\s*(\d+)""")

/** Color de la diversión como en el Excel: rojo (1) → amarillo (5-6) → verde (10). */
fun funColor(score: Int): Color {
  val t = ((score.coerceIn(1, 10) - 1) / 9f)
  val red = Color(0xFFE5675F)
  val yellow = Color(0xFFF2C14E)
  val green = Color(0xFF5CC97B)
  return if (t < 0.5f) androidx.compose.ui.graphics.lerp(red, yellow, t * 2) else androidx.compose.ui.graphics.lerp(yellow, green, (t - 0.5f) * 2)
}

@Composable
fun FunChip(score: Int) {
  val c = funColor(score)
  Row(
    Modifier.clip(RoundedCornerShape(50)).background(c.copy(alpha = 0.16f)).padding(horizontal = 8.dp, vertical = 2.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(3.dp),
  ) {
    Icon(Icons.Filled.Favorite, contentDescription = "Diversión", tint = c, modifier = Modifier.size(11.dp))
    Text("$score", color = c, fontSize = 12.sp, fontWeight = FontWeight.Bold)
  }
}

@Composable
private fun LevelCard(item: TrackerItem, color: Color, onLevel: (Int) -> Unit, onEdit: () -> Unit) {
  val level = item.level ?: 0
  // Con nivel máximo (FF14) manda el plan por fases: meta de la fase en curso o clase cerrada
  val capped = item.closed != null
  val target = if (capped) item.goal else item.target
  val reached = if (capped) item.closed == true else target != null && level >= target
  val fun_ = item.`fun` ?: item.note?.let { funRegex.find(it)?.groupValues?.get(1)?.toIntOrNull() }
  val subtitle = item.note?.takeIf { item.`fun` != null || funRegex.find(it) == null }
  Row(
    Modifier.padding(horizontal = 20.dp, vertical = 5.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(20.dp))
      .background(Palette.surface)
      .background(Brush.horizontalGradient(listOf(color.copy(alpha = 0.34f), color.copy(alpha = 0.08f))))
      .combinedClickable(onClick = onEdit, onLongClick = onEdit)
      .padding(start = 16.dp, end = 10.dp, top = 12.dp, bottom = 12.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
      Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(item.name, fontWeight = FontWeight.Medium, fontSize = 16.5.sp, lineHeight = 20.sp, maxLines = 2, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f, fill = false))
        if (fun_ != null) FunChip(fun_)
      }
      // «Al máximo» / «Cerrada en 90» en su propia línea, para que el nombre no se corte
      if (reached) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
          Icon(Icons.Outlined.Check, contentDescription = null, tint = Palette.good, modifier = Modifier.size(15.dp))
          Text(
            (if (capped) item.closedLabel ?: "cerrada" else "meta").replaceFirstChar { it.uppercase() },
            color = Palette.good,
            fontSize = 13.sp,
            fontWeight = FontWeight.Medium,
            maxLines = 1,
          )
        }
      }
      if (capped && item.goalLabel != null && !reached) Text(item.goalLabel, color = Color(0xFFD0D3D9), fontSize = 13.sp, lineHeight = 16.sp)
      subtitle?.let { Text(it, color = Color(0xFFD0D3D9), fontSize = 13.sp, lineHeight = 16.sp, maxLines = 1, overflow = TextOverflow.Ellipsis) }
      if (target != null && target > 0 && !reached) ProgressLine((level.toFloat() / target).coerceIn(0f, 1f), color, Modifier.padding(top = 3.dp), height = 5.dp)
    }
    Spacer(Modifier.width(12.dp))
    SmallRoundButton(Icons.Outlined.Remove, "Bajar nivel") { onLevel(-1) }
    Column(Modifier.width(54.dp), horizontalAlignment = Alignment.CenterHorizontally) {
      Text("$level", fontWeight = FontWeight.Bold, fontSize = 22.sp, lineHeight = 24.sp, color = if (reached) Palette.good else Palette.text)
      Text(target?.let { "de $it" } ?: "nivel", color = Palette.textMuted, fontSize = 12.sp, lineHeight = 14.sp)
    }
    // El + se para en la meta (p. ej. 90): no se puede pasar de ahí a mano
    SmallRoundButton(Icons.Outlined.Add, "Subir nivel", enabled = target == null || target <= 0 || level < target) { onLevel(1) }
  }
}

/** Lo que da la API del juego: personaje con retrato, datos, personajes de la cuenta y barras de experiencia. */
@Composable
private fun ProfileCard(p: GameProfile, color: Color) {
  var showAll by remember { mutableStateOf(false) }
  Panel(Modifier.padding(top = 6.dp)) {
    Row(horizontalArrangement = Arrangement.spacedBy(16.dp), verticalAlignment = Alignment.CenterVertically) {
      p.image?.let {
        coil3.compose.AsyncImage(
          it,
          contentDescription = null,
          contentScale = androidx.compose.ui.layout.ContentScale.Crop,
          modifier = Modifier.size(width = 104.dp, height = 142.dp).clip(RoundedCornerShape(16.dp)),
        )
      }
      Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(5.dp)) {
        p.title?.let { Text(it, style = MaterialTheme.typography.titleLarge) }
        // Título y mundo, cada uno en su línea para que no se partan
        p.subtitle?.split(" · ")?.filter { it.isNotBlank() }?.forEachIndexed { i, part ->
          Text(part, color = if (i == 0) color else Color(0xFFD0D3D9), fontSize = 14.sp, lineHeight = 18.sp, fontWeight = if (i == 0) FontWeight.Medium else null)
        }
      }
    }
    if (p.facts.isNotEmpty()) FactGrid(p.facts)
    if (p.characters.isNotEmpty()) {
      val shown = if (showAll) p.characters else p.characters.take(6)
      val uri = androidx.compose.ui.platform.LocalUriHandler.current
      shown.forEach { c ->
        var open by remember(c.name) { mutableStateOf(false) }
        val tint = if (p.source.startsWith("wow")) wowColor(c.line.orEmpty()) else null
        Row(
          Modifier.fillMaxWidth().then(
            when {
              c.details.isNotEmpty() -> Modifier.clickable { open = !open }
              c.url != null -> Modifier.clickable { runCatching { uri.openUri(c.url) } }
              else -> Modifier
            }
          ),
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
          if (c.image != null) {
            coil3.compose.AsyncImage(
              c.image,
              contentDescription = null,
              modifier = Modifier.size(46.dp).clip(RoundedCornerShape(14.dp)),
            )
          } else {
            Box(Modifier.size(46.dp).clip(RoundedCornerShape(14.dp)).background((tint ?: colorFor(c.name.orEmpty())).copy(alpha = 0.5f)), contentAlignment = Alignment.Center) {
              Text(c.name.orEmpty().take(1), fontWeight = FontWeight.Bold)
            }
          }
          Column(Modifier.weight(1f)) {
            Text(c.name.orEmpty(), fontWeight = FontWeight.Medium, fontSize = 15.5.sp, lineHeight = 19.sp)
            Text(listOfNotNull(c.line, c.extra).filter { it.isNotBlank() }.joinToString(" · "), color = Color(0xFFD0D3D9), fontSize = 13.sp, lineHeight = 16.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
          }
          c.level?.let { Text("$it", fontWeight = FontWeight.Bold, fontSize = 20.sp, color = tint?.let(::readable) ?: Palette.text) }
          if (c.url != null) {
            IconButton(onClick = { runCatching { uri.openUri(c.url) } }, modifier = Modifier.size(28.dp)) {
              Icon(Icons.AutoMirrored.Outlined.OpenInNew, contentDescription = "Abrir armería", tint = Palette.textQuiet, modifier = Modifier.size(16.dp))
            }
          }
        }
        if (open) {
          Box(Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(tint?.copy(alpha = 0.24f) ?: Palette.glass).padding(start = 14.dp, end = 14.dp, top = 6.dp, bottom = 12.dp)) {
            FactGrid(c.details)
          }
        }
      }
      if (p.characters.size > 6) {
        MoreLink(if (showAll) "Ver menos" else "Ver los ${p.characters.size}", color) { showAll = !showAll }
      }
    }
    if (p.bars.isNotEmpty()) {
      val crafts = p.bars.filter { it.group.startsWith("DoH") }
      jobRoles.forEach { role ->
        val jobs = p.bars.filter { !it.group.startsWith("DoH") && jobRole(it.name) == role }
        if (jobs.isNotEmpty()) JobGrid(role, jobs)
      }
      if (showAll) JobGrid(RoleStyle("Artesanía y recolección", Color(0xFFE0B252)), crafts)
      if (crafts.isNotEmpty()) MoreLink(if (showAll) "Ocultar artesanía y recolección" else "Ver artesanía y recolección", color) { showAll = !showAll }
    }
    p.updatedAt?.let { Text("Actualizado el ${fmtDayMonth(it)} a las ${it.drop(11).take(5)} UTC", color = Palette.textQuiet, fontSize = 12.sp) }
  }
}

/** Datos del personaje en dos columnas, con la etiqueta encima para que quepa el texto. */
@Composable
private fun FactGrid(facts: List<dev.backloginfinito.app.data.ProfileFact>) {
  Column(Modifier.padding(top = 6.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
    // Primero los cortos, por parejas; los largos ocupan toda la fila
    val (short, long) = facts.partition { it.value.length <= 24 }
    val rows = short.chunked(2) + long.map { listOf(it) }
    rows.forEach { row ->
      Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
        row.forEach { f ->
          Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(1.dp)) {
            Text(f.label, color = Palette.textQuiet, fontSize = 12.5.sp, lineHeight = 15.sp)
            Text(f.value.replace("/ ♀", "· mujer").replace("/ ♂", "· hombre"), fontSize = 14.5.sp, lineHeight = 18.sp)
          }
        }
        if (row.size == 1 && row[0].value.length <= 24) Spacer(Modifier.weight(1f))
      }
    }
  }
}

@Composable
private fun MoreLink(text: String, color: Color, onClick: () -> Unit) {
  Text(
    text,
    color = color,
    fontSize = 14.sp,
    fontWeight = FontWeight.Medium,
    modifier = Modifier.clip(RoundedCornerShape(8.dp)).clickable(onClick = onClick).padding(vertical = 6.dp),
  )
}

/** Clases de un rol: 3 columnas como mínimo, repartidas por todo el ancho. */
@Composable
private fun JobGrid(role: RoleStyle, jobs: List<dev.backloginfinito.app.data.ProfileBar>) {
  Column(Modifier.padding(top = 10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
      Dot(role.color)
      Text(role.label, fontWeight = FontWeight.Medium, fontSize = 14.5.sp)
    }
    BoxWithConstraints(Modifier.fillMaxWidth()) {
      val cols = ((maxWidth + 14.dp) / 120.dp).toInt().coerceAtLeast(3)
      Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        jobs.chunked(cols).forEach { row ->
          Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
            row.forEach { b ->
              Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text("${b.level}", fontSize = 20.sp, lineHeight = 22.sp, fontWeight = FontWeight.Bold, color = if (b.level >= 100) Palette.good else Palette.text)
                Text(b.name, color = Color(0xFFD0D3D9), fontSize = 12.5.sp, lineHeight = 15.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                val pr = (b.progress ?: if (b.level >= 100) 1.0 else 0.0).toFloat().coerceIn(0f, 1f)
                ProgressLine(pr, if (b.level >= 100) Palette.good else role.color, height = 4.dp)
              }
            }
            repeat(cols - row.size) { Spacer(Modifier.weight(1f)) }
          }
        }
      }
    }
  }
}

/** Plan por fases (FF14, WoW Forever) y paso a paso: la fase actual en tu orden y el siguiente paso. */
@Composable
private fun PlanCard(plan: Plan, color: Color, update: (suspend () -> Tracker) -> Unit) {
  val app = LocalApp.current
  var showPhases by remember { mutableStateOf(false) }
  val soft = Color(0xFFD0D3D9)
  var showSteps by remember { mutableStateOf(false) }
  plan.blocks.forEach { block ->
    val current = block.phases.firstOrNull { it.id == block.current }
    Panel(Modifier.padding(top = 6.dp)) {
      Row(verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
          Text(block.name ?: "Plan por fases", color = color, fontSize = 13.sp, fontWeight = FontWeight.Medium)
          Text(current?.title ?: "Todas las fases hechas", style = MaterialTheme.typography.titleMedium)
        }
        current?.let { Text("${it.progress.getOrElse(0) { 0 }}/${it.progress.getOrElse(1) { 0 }}", color = Palette.text, fontSize = 18.sp, fontWeight = FontWeight.Bold) }
      }
      current?.let { ProgressLine(it.progress.getOrElse(0) { 0 }.toFloat() / it.progress.getOrElse(1) { 0 }.coerceAtLeast(1), color) }
      current?.rule?.let { Text(it, color = soft, fontSize = 13.5.sp, lineHeight = 18.sp) }
      if (current?.autoOrder == true) {
        Text("Orden propuesto: sin repetir rol seguido y alternando tramos de nivel. Se recalcula con tus niveles.", color = Palette.textQuiet, fontSize = 12.5.sp, lineHeight = 16.sp)
      }
      if (current != null) {
        val up = current.targets.firstOrNull { it.next } ?: current.targets.firstOrNull { !it.done }
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
          current.targets.forEach { tg ->
            PlanTargetRow(tg, highlight = tg == up, color = color) { update { app.api.patchPlanTarget(tg.id, buildJsonObject { put("done", !tg.done) }) } }
          }
        }
      }
      if (current != null && current.targets.isNotEmpty() && current.targets.all { it.done }) {
        TextButton(onClick = { update { app.api.setPhaseDone(current.id, true) } }) { Text("Cerrar fase") }
      }
      MoreLink(if (showPhases) "Ocultar las demás fases" else "Ver todas las fases (${block.phases.size})", color) { showPhases = !showPhases }
      if (showPhases) {
        block.phases.filter { it.id != current?.id }.forEach { ph ->
          Column(Modifier.fillMaxWidth().padding(top = 4.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
              Icon(
                if (ph.done) Icons.Outlined.CheckCircle else Icons.Outlined.RadioButtonUnchecked,
                contentDescription = null,
                tint = if (ph.done) Palette.good else Palette.textQuiet,
                modifier = Modifier.size(16.dp),
              )
              Text(" ${ph.title}", fontWeight = FontWeight.Medium, fontSize = 14.5.sp, modifier = Modifier.weight(1f))
              Text("${ph.progress.getOrElse(0) { 0 }}/${ph.progress.getOrElse(1) { 0 }}", color = Palette.textMuted, fontSize = 13.sp)
            }
            if (!ph.done) {
              Text(
                ph.targets.filter { !it.done }.joinToString(" · ") { "${it.name.substringBefore(" (")} ${it.target ?: ""}".trim() },
                color = Palette.textMuted,
                fontSize = 13.sp,
                lineHeight = 17.sp,
                modifier = Modifier.padding(start = 20.dp),
              )
            }
          }
        }
      }
    }
  }
  if (plan.steps.isNotEmpty()) {
    val next = plan.steps.firstOrNull { it.id == plan.nextStep }
    Panel(Modifier.padding(top = 6.dp)) {
      Row(verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
          Text("Paso a paso · ${plan.stepsDone} de ${plan.steps.size}", color = color, fontSize = 13.sp, fontWeight = FontWeight.Medium)
          Text(next?.let { "Paso ${it.number}" } ?: "Todo hecho", style = MaterialTheme.typography.titleMedium)
        }
        if (next != null) {
          Button(onClick = { update { app.api.setStepDone(next.id, true) } }) { Text("Hecho") }
        }
      }
      ProgressLine(plan.stepsDone.toFloat() / plan.steps.size, Palette.good)
      next?.let {
        Text(it.who.orEmpty(), color = color, fontSize = 14.sp, fontWeight = FontWeight.Medium)
        Text(it.text, fontSize = 15.sp, lineHeight = 20.sp)
        it.phase?.let { ph -> Text(ph, color = Palette.textQuiet, fontSize = 13.sp) }
      }
      MoreLink(if (showSteps) "Ocultar los pasos" else "Ver todos los pasos", color) { showSteps = !showSteps }
      if (showSteps) {
        plan.steps.forEach { st ->
          Row(
            Modifier.fillMaxWidth().clickable { update { app.api.setStepDone(st.id, !st.done) } }.padding(vertical = 5.dp),
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Icon(
              if (st.done) Icons.Outlined.CheckCircle else Icons.Outlined.RadioButtonUnchecked,
              contentDescription = null,
              tint = if (st.done) Palette.good else Palette.textQuiet,
              modifier = Modifier.size(16.dp),
            )
            Text("${st.number}", color = Palette.textQuiet, fontSize = 13.sp, textAlign = androidx.compose.ui.text.style.TextAlign.End, modifier = Modifier.width(28.dp))
            Spacer(Modifier.width(10.dp))
            Text(
              listOfNotNull(st.who, st.text).filter { it.isNotBlank() }.joinToString(" · "),
              modifier = Modifier.weight(1f),
              fontSize = 13.5.sp,
              lineHeight = 17.sp,
              color = if (st.done) Palette.textQuiet else Palette.text,
              maxLines = 2,
              overflow = TextOverflow.Ellipsis,
            )
          }
        }
      }
    }
  }
}

@Composable
private fun PlanTargetRow(tg: PlanTargetOut, highlight: Boolean, color: Color, onToggle: () -> Unit) {
  Row(
    Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp))
      .background(if (highlight) color.copy(alpha = 0.22f) else Color.Transparent)
      .clickable(onClick = onToggle).padding(horizontal = 10.dp, vertical = 9.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    Text(tg.order?.toString() ?: "·", color = Palette.textQuiet, fontSize = 13.sp, modifier = Modifier.width(26.dp))
    Column(Modifier.weight(1f)) {
      Text(
        tg.name,
        fontSize = 15.sp,
        lineHeight = 18.sp,
        fontWeight = if (highlight) FontWeight.Bold else FontWeight.Normal,
        color = if (tg.done && !highlight) Palette.textQuiet else Palette.text,
      )
      if (highlight) tg.stepText?.let { Text(it, color = Color(0xFFD0D3D9), fontSize = 13.sp, lineHeight = 16.sp) }
    }
    Spacer(Modifier.width(8.dp))
    tg.`fun`?.let {
      FunChip(it)
      Spacer(Modifier.width(8.dp))
    }
    Text("${tg.level ?: 0} → ${tg.target ?: "?"}", fontSize = 14.sp, color = if (tg.done) Palette.good else Color(0xFFD0D3D9))
    Spacer(Modifier.width(8.dp))
    Icon(
      if (tg.done) Icons.Outlined.CheckCircle else Icons.Outlined.RadioButtonUnchecked,
      contentDescription = if (tg.done) "Hecho" else "Pendiente",
      tint = if (tg.done) Palette.good else Palette.textQuiet,
      modifier = Modifier.size(20.dp),
    )
  }
}


// ---------------------------------------------------------------- Hoy

@Composable
private fun TodayPanel(rows: List<dev.backloginfinito.app.data.TodayRow>, onOpenTracker: (Int) -> Unit, onChanged: (List<dev.backloginfinito.app.data.TodayRow>) -> Unit) {
  val app = LocalApp.current
  var logFor by remember { mutableStateOf<dev.backloginfinito.app.data.TodayRow?>(null) }
  var checking by remember { mutableStateOf(false) }
  logFor?.let { r -> LogSessionDialog(r.gameId!!, r.game, onDismiss = { logFor = null }) }
  val done = rows.count { it.done }
  Column(Modifier.padding(horizontal = 20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
    Row(Modifier.padding(top = 6.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(14.dp)) {
      if (rows.isNotEmpty()) TodayRing(done, rows.size)
      Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        SectionTitle("Hoy")
        if (rows.isNotEmpty()) {
          Text(
            if (done == rows.size) "Todo hecho por hoy" else "$done de ${rows.size} hechos",
            color = if (done == rows.size) Palette.good else Color(0xFFD0D3D9),
            fontSize = 14.sp,
          )
        }
      }
    }
    PendingSessions()
    if (checking) PlayedCheckDialog { checking = false }
    MoreLink("Comprobar lo jugado", Palette.accent) { checking = true }
    if (rows.none { it.kind == "backlog" }) {
      Text(
        "Marca en Carriles el juego (o los juegos) que tienes entre manos con «Jugando ahora» y saldrán aquí.",
        color = Palette.textMuted,
        fontSize = 13.sp,
      )
    }
    rows.forEach { r ->
      TodayItem(
        r,
        onOpen = { if (r.trackerId != null) onOpenTracker(r.trackerId) else r.gameId?.let { app.openGame(it) } },
        onLog = { logFor = r },
        onToggle = {
          app.run {
            val out = app.api.markToday(r.key, !r.done)
            onChanged(out.today)
            if (out.rotated) {
              app.toast("Objetivos de la semana cumplidos: pasas a la siguiente semana de la rotación")
              app.changed()
            }
          }
        },
      )
    }
  }
}

/** Anillo con lo que llevas hecho hoy. */
@Composable
private fun TodayRing(done: Int, total: Int) {
  Box(Modifier.size(56.dp), contentAlignment = Alignment.Center) {
    CircularProgressIndicator(
      progress = { done.toFloat() / total },
      modifier = Modifier.fillMaxSize(),
      color = Palette.good,
      trackColor = Palette.track,
      strokeWidth = 6.dp,
      gapSize = 0.dp,
    )
    Text("$done/$total", fontWeight = FontWeight.Bold, fontSize = 15.sp)
  }
}

@Composable
private fun TodayItem(r: dev.backloginfinito.app.data.TodayRow, onOpen: () -> Unit, onLog: () -> Unit, onToggle: () -> Unit) {
  // El de su subgénero si es del backlog; si no, uno fijo por juego
  val color = if (r.kind == "backlog" && r.badge != null) chipColor(r.badge) else colorFor(r.game)
  Row(
    Modifier.fillMaxWidth()
      .alpha(if (r.done) 0.55f else 1f)
      .clip(RoundedCornerShape(20.dp))
      .background(Palette.surface)
      .background(tintBrush(color))
      .clickable(onClick = onOpen)
      .padding(10.dp),
    horizontalArrangement = Arrangement.spacedBy(14.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    Cover(r.coverUrl, r.game, Modifier.width(66.dp).height(88.dp), showName = false)
    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
      r.badge?.let { Text(it, color = color, fontSize = 12.5.sp, fontWeight = FontWeight.Medium) }
      Text(r.game, fontWeight = FontWeight.Medium, fontSize = 17.sp, lineHeight = 20.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
      Text(
        r.goal,
        color = Color(0xFFD8DADF),
        fontSize = 14.sp,
        lineHeight = 17.sp,
        textDecoration = if (r.done) TextDecoration.LineThrough else null,
      )
      r.detail?.let { Text(it, color = Color(0xFFD0D3D9), fontSize = 12.5.sp, lineHeight = 15.sp, maxLines = 3, overflow = TextOverflow.Ellipsis) }
    }
    if (r.gameId != null) {
      RoundButton(Icons.Outlined.Timer, "Registrar sesión", onLog, size = 38.dp, background = Color.Transparent, tint = Palette.textMuted)
    }
    RoundButton(
      Icons.Outlined.Check,
      if (r.done) "Hecho (desmarcar)" else "Marcar como hecho",
      onToggle,
      size = 42.dp,
      background = if (r.done) Palette.good else Palette.glass,
      tint = if (r.done) Palette.background else Palette.text,
    )
  }
}
