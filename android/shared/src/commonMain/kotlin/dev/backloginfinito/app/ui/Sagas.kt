package dev.backloginfinito.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.KeyboardArrowDown
import androidx.compose.material.icons.outlined.KeyboardArrowUp
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.SagaGame
import dev.backloginfinito.app.data.SagaOut

/** Todas tus sagas: primero las que faltan por decidir si importa el orden. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun SagasSheet(onDismiss: () -> Unit) {
  val app = LocalApp.current
  val data = rememberLoad(cache = "sagas") { app.api.sagas() }
  var open by remember { mutableStateOf<Int?>(null) }
  ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Palette.sheet) {
    LazyColumn(contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 28.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
      item {
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
          Text("Sagas", style = MaterialTheme.typography.titleLarge)
          Text(
            "Donde importa el orden, un juego no entra en un hueco hasta que termines el anterior. Toca una saga para ver sus juegos.",
            color = Color(0xFFD0D3D9),
            fontSize = 13.5.sp,
            lineHeight = 18.sp,
          )
        }
      }
      val sagas = data.value
      when {
        sagas != null && sagas.isEmpty() -> item { Text("Aún no hay dos juegos de la misma saga.", color = Palette.textMuted, fontSize = 14.sp) }
        sagas != null ->
          items(sagas.sortedBy { if (it.ordered == null) 0 else if (it.ordered) 1 else 2 }, key = { it.id }) { s ->
            SagaCard(s, expanded = open == s.id, onToggle = { open = if (open == s.id) null else s.id }, onSaved = { data.set(it) }, onOpen = { onDismiss(); app.openGame(it) })
          }
        data.errorMessage != null -> item { ErrorBox(data.errorMessage!!, onRetry = { data.reload() }) }
        else -> item { Loading() }
      }
    }
  }
}

/** Una saga con sus juegos en orden. Con [onToggle] se pliega; [current] es el juego de la ficha abierta. */
@Composable
internal fun SagaCard(saga: SagaOut, expanded: Boolean, onToggle: (() -> Unit)?, onSaved: (List<SagaOut>) -> Unit, onOpen: (Int) -> Unit, current: Int? = null) {
  val app = LocalApp.current
  var editing by remember(saga.id) { mutableStateOf(false) }

  fun save(ordered: Boolean? = null, games: List<SagaGame>? = null) =
    app.run {
      onSaved(app.api.patchSaga(saga.id, ordered, games?.map { it.id }))
      app.changed()
    }

  Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).background(Palette.surfaceHigh.copy(alpha = 0.6f)).padding(vertical = 6.dp)) {
    Row(
      Modifier.fillMaxWidth().clickable(enabled = onToggle != null) { onToggle?.invoke() }.padding(horizontal = 14.dp, vertical = 6.dp),
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
      Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(saga.name, fontWeight = FontWeight.Medium, fontSize = 15.5.sp, lineHeight = 19.sp)
        val next = saga.games.firstOrNull { it.state == "playing" } ?: saga.games.firstOrNull { it.state == "next" }
        Text(
          when {
            saga.ordered == null -> "¿Importa el orden?"
            !saga.ordered -> "${saga.games.size} juegos, en cualquier orden"
            next == null -> "${saga.games.size} juegos, en orden"
            else -> "Toca ${next.name}"
          },
          color = if (saga.ordered == null) Palette.warning else Palette.textMuted,
          fontSize = 12.5.sp,
          lineHeight = 16.sp,
        )
      }
      if (saga.ordered == null) {
        SoftChip(selected = false, onClick = { save(ordered = true) }, label = { Text("Sí") })
        SoftChip(selected = false, onClick = { save(ordered = false) }, label = { Text("No") })
      } else {
        Switch(checked = saga.ordered, onCheckedChange = { save(ordered = it) })
      }
    }
    if (expanded) {
      saga.games.forEachIndexed { i, g ->
        Row(
          Modifier.fillMaxWidth()
            .background(if (g.id == current) Color.White.copy(alpha = 0.06f) else Color.Transparent)
            .clickable(enabled = g.id != current && !editing) { onOpen(g.id) }
            .padding(start = 14.dp, end = 6.dp, top = 6.dp, bottom = 6.dp),
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
          if (saga.ordered == true) Text("${i + 1}", color = Palette.accent, fontWeight = FontWeight.Bold, fontSize = 15.sp, modifier = Modifier.width(18.dp))
          Cover(g.coverUrl, g.name, Modifier.width(36.dp).height(48.dp), corner = 7.dp, showName = false)
          Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(g.name, fontWeight = FontWeight.Medium, fontSize = 14.sp, lineHeight = 17.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
            val (label, color) = stateOf(g)
            Text(listOf(year(g.releaseDate), label).filter { it.isNotBlank() }.joinToString(" · "), color = color, fontSize = 12.sp)
          }
          if (editing) {
            fun move(step: Int) = save(games = saga.games.toMutableList().apply { add(i + step, removeAt(i)) })
            IconButton(onClick = { move(-1) }, enabled = i > 0, modifier = Modifier.size(36.dp)) { Icon(Icons.Outlined.KeyboardArrowUp, contentDescription = "Subir ${g.name}") }
            IconButton(onClick = { move(1) }, enabled = i < saga.games.lastIndex, modifier = Modifier.size(36.dp)) {
              Icon(Icons.Outlined.KeyboardArrowDown, contentDescription = "Bajar ${g.name}")
            }
            IconButton(onClick = { save(games = saga.games - g) }, modifier = Modifier.size(36.dp)) {
              Icon(Icons.Outlined.Close, contentDescription = "Quitar ${g.name} de la saga", tint = Palette.textMuted, modifier = Modifier.size(18.dp))
            }
          }
        }
      }
      TextButton(onClick = { editing = !editing }, modifier = Modifier.padding(horizontal = 6.dp)) { Text(if (editing) "Listo" else "Cambiar el orden o quitar juegos") }
    }
  }
}

private fun stateOf(g: SagaGame): Pair<String, Color> =
  when (g.state) {
    "done" -> "Terminado" to Palette.good
    "dropped" -> "Abandonado, no cuenta" to Palette.textMuted
    "playing" -> "En un hueco" to Palette.accent
    "next" -> (if (g.wishlist) "Toca este, en la wishlist" else "Toca este") to Palette.accent
    "waits" -> "Espera al anterior" to Palette.warning
    else -> (if (g.wishlist) "En la wishlist" else "Pendiente") to Palette.textMuted
  }

/** «Va después de…»: elige qué juego hay que terminar antes que este. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun GoesAfterSheet(gameId: Int, name: String, onDismiss: () -> Unit) {
  val app = LocalApp.current
  var query by remember { mutableStateOf("") }
  val mine = rememberLoad { app.api.games("all", group = "none", sort = "name") }
  val wished = rememberLoad { app.api.games("wishlist", group = "none", sort = "name") }
  ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Palette.sheet) {
    Column(Modifier.padding(horizontal = 20.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
      Text("Va después de…", style = MaterialTheme.typography.titleLarge)
      Text("$name no entrará en un hueco hasta que termines el que elijas.", color = Palette.textMuted, fontSize = 13.sp, lineHeight = 17.sp)
      OutlinedTextField(
        value = query,
        onValueChange = { query = it },
        placeholder = { Text("Buscar por nombre") },
        leadingIcon = { Icon(Icons.Outlined.Search, contentDescription = null) },
        singleLine = true,
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier.fillMaxWidth(),
      )
      val games = (mine.value?.groups.orEmpty() + wished.value?.groups.orEmpty()).flatMap { it.items }.filter { it.id != gameId }.distinctBy { it.id }
      when {
        mine.errorMessage != null -> ErrorBox(mine.errorMessage!!, onRetry = { mine.reload() })
        mine.value == null -> Loading()
        else -> {
          val shown = games.filter { it.name.contains(query.trim(), ignoreCase = true) }
          if (shown.isEmpty()) Text("Ninguno se llama así.", color = Palette.textMuted, fontSize = 13.sp)
          LazyColumn(Modifier.heightIn(max = 460.dp)) {
            items(shown, key = { it.id }) { g ->
              Row(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable {
                  app.run {
                    app.api.goesAfter(gameId, g.id)
                    app.toast("$name va después de ${g.name}")
                    app.changed()
                    onDismiss()
                  }
                }.padding(vertical = 7.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(11.dp),
              ) {
                Cover(g.coverUrl, g.name, Modifier.width(36.dp).height(48.dp), corner = 7.dp, showName = false)
                Column(Modifier.weight(1f)) {
                  Text(g.name, fontWeight = FontWeight.Medium, fontSize = 14.5.sp, lineHeight = 17.5.sp)
                  Text(listOf(year(g.releaseDate), statusLabel(g.status)).filter { it.isNotBlank() }.joinToString(" · "), color = Palette.textMuted, fontSize = 12.sp)
                }
              }
            }
          }
        }
      }
    }
  }
}
