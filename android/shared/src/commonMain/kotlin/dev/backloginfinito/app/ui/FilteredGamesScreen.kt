package dev.backloginfinito.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.horizontalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.GameFilter

private val sorts = listOf("name" to "Nombre", "hltb" to "Duración", "release" to "Lanzamiento", "completed" to "Terminado")
private val groups = listOf("status" to "Por estado", "none" to "Todo junto", "subgenre" to "Por subgénero", "platform" to "Por plataforma")

/** Juegos de un subgénero, plataforma, año, etiqueta o género (se abre al tocarlos en Resumen o en una ficha). */
@Composable
fun FilteredGamesScreen(filter: GameFilter, onBack: () -> Unit) {
  val app = LocalApp.current
  var sort by rememberSaveable { mutableStateOf(if (filter.year != null) "completed" else "name") }
  var group by rememberSaveable { mutableStateOf(if (filter.year != null) "none" else "status") }
  val data = rememberLoad(filter, sort, group) { app.api.filtered(filter, sort, group) }
  val selection = androidx.compose.runtime.remember { Selection() }
  var bulkOpen by androidx.compose.runtime.remember { mutableStateOf(false) }
  val cards = data.value?.groups.orEmpty().flatMap { it.items }
  if (bulkOpen) {
    BulkEditSheet(selection.ids.toList(), cards, onDismiss = { bulkOpen = false }, onDone = {
      bulkOpen = false
      selection.clear()
      data.reload()
    })
  }
  Column(Modifier.fillMaxSize()) {
    if (selection.active) SelectionBar(selection, cards) { bulkOpen = true }
    Row(verticalAlignment = Alignment.CenterVertically) {
      IconButton(onClick = onBack, modifier = Modifier.padding(start = 4.dp, top = 8.dp)) {
        Icon(Icons.AutoMirrored.Outlined.ArrowBack, contentDescription = "Atrás")
      }
      ScreenTitle(filter.title, subtitle = data.value?.let { "${it.count} juegos" + if (it.hours > 0) " · ${fmtHours(it.hours)}" else "" }, inset = 4.dp)
    }
    Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
      sorts.forEach { (k, l) -> FilterChip(selected = sort == k, onClick = { sort = k }, label = { Text(l) }) }
      Text("·", color = Palette.textQuiet, modifier = Modifier.align(Alignment.CenterVertically))
      groups.forEach { (k, l) -> FilterChip(selected = group == k, onClick = { group = k }, label = { Text(l) }) }
    }
    val out = data.value
    when {
      data.errorMessage != null -> ErrorBox(data.errorMessage!!, onRetry = { data.reload() })
      out == null -> Loading()
      out.count == 0 -> Text("No hay juegos aquí.", color = Palette.textMuted, modifier = Modifier.padding(20.dp))
      else ->
        LazyVerticalGrid(
          columns = GridCells.Adaptive(108.dp),
          contentPadding = PaddingValues(16.dp),
          horizontalArrangement = Arrangement.spacedBy(12.dp),
          verticalArrangement = Arrangement.spacedBy(14.dp),
        ) {
          out.groups.forEach { g ->
            if (out.groups.size > 1) {
              item(span = { GridItemSpan(maxLineSpan) }, key = "h-${g.key}") {
                Text(
                  (if (group == "status") statusLabel(g.key) else g.key) + " · ${g.count}",
                  fontWeight = FontWeight.Bold,
                  fontSize = 15.sp,
                  modifier = Modifier.padding(top = 6.dp),
                )
              }
            }
            items(g.items, key = { "${g.key}-${it.id}" }) { card ->
              GameTile(
                card,
                selected = card.id in selection.ids,
                onLongClick = { selection.toggle(card.id) },
              ) { if (selection.active) selection.toggle(card.id) else app.openGame(card.id) }
            }
          }
        }
    }
  }
}
