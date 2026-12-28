package dev.backloginfinito.app.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Search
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.GameDetail
import dev.backloginfinito.app.data.StoreHours
import dev.backloginfinito.app.data.storeLabel

private fun StoreHours.line() = "${platform ?: storeLabel(store)} · ${fmtHours(hours)}"

/** Resumen: juegos sin horas que se parecen a uno de PlayStation o Steam. Se confirman uno a uno. */
@Composable
fun StoreProposalsCard() {
  val app = LocalApp.current
  val data = rememberLoad(cache = "store-proposals") { app.api.storeProposals() }
  val rows = data.value.orEmpty()
  var choosing by remember { mutableStateOf<Pair<Int, String>?>(null) }
  var expanded by remember { mutableStateOf(false) }
  choosing?.let { (id, name) -> StoreLinkSheet(id, name, onDismiss = { choosing = null }, onLinked = { data.reload() }) }
  if (rows.isEmpty()) return
  StatCard("Horas de PlayStation y Steam por confirmar", "No tienen horas y se parecen a un juego de tus tiendas. ¿Son el mismo?") {
    (if (expanded) rows else rows.take(4)).forEach { p ->
      Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Cover(p.game.coverUrl, p.game.name, Modifier.width(38.dp).height(52.dp).clickable { app.openGame(p.game.id) }, corner = 6.dp, showName = false)
        Column(Modifier.weight(1f)) {
          Text(p.game.name, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
          Text("¿Es «${p.store.name}»? ${p.store.line()}", color = Palette.textMuted, fontSize = 13.sp, lineHeight = 17.sp)
          Row {
            TextButton(onClick = {
              app.run {
                app.api.linkStore(p.store.id, p.game.id)
                app.toast("${p.game.name}: ${fmtHours(p.store.hours)}")
                data.reload()
                app.changed()
              }
            }) { Text("Sí") }
            TextButton(onClick = { app.run { app.api.notSameStore(p.store.id, p.game.id); data.reload() } }) { Text("No") }
            TextButton(onClick = { choosing = p.game.id to p.game.name }) { Text("Es otro") }
          }
        }
      }
    }
    if (rows.size > 4) TextButton(onClick = { expanded = !expanded }) { Text(if (expanded) "Ver menos" else "Ver los ${rows.size}") }
  }
}

/** Elegir a mano qué juego de PlayStation o Steam es este, para coger sus horas. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun StoreLinkSheet(gameId: Int, name: String, onDismiss: () -> Unit, onLinked: (GameDetail) -> Unit) {
  val app = LocalApp.current
  val data = rememberLoad(gameId) { app.api.storeOptions(gameId) }
  var query by remember { mutableStateOf("") }
  val options = data.value
  ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Palette.sheet) {
    Column(Modifier.padding(horizontal = 20.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
      Text("Horas de $name", style = MaterialTheme.typography.titleLarge)
      Text(
        "Elige cuál es en PlayStation o Steam. Salen los que tienen horas y no están enlazados, primero los más parecidos.",
        color = Palette.textMuted,
        fontSize = 13.sp,
        lineHeight = 17.sp,
      )
      OutlinedTextField(
        value = query,
        onValueChange = { query = it },
        placeholder = { Text("Buscar por nombre") },
        leadingIcon = { Icon(Icons.Outlined.Search, contentDescription = null) },
        singleLine = true,
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier.fillMaxWidth(),
      )
      when {
        data.errorMessage != null -> ErrorBox(data.errorMessage!!, onRetry = { data.reload() })
        options == null -> Loading()
        options.isEmpty() -> Text("No queda ningún juego de tus tiendas con horas por enlazar.", color = Palette.textMuted, fontSize = 13.sp)
        else -> {
          val shown = options.filter { it.name.contains(query.trim(), ignoreCase = true) }
          if (shown.isEmpty()) Text("Ninguno se llama así.", color = Palette.textMuted, fontSize = 13.sp)
          LazyColumn(Modifier.heightIn(max = 460.dp)) {
            items(shown, key = { it.id }) { o ->
              Row(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable {
                  app.run {
                    val updated = app.api.linkStore(o.id, gameId)
                    app.toast("$name: ${fmtHours(o.hours)}")
                    onLinked(updated)
                    app.changed()
                    onDismiss()
                  }
                }.padding(vertical = 10.dp, horizontal = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
              ) {
                Text(o.name, fontSize = 14.sp, maxLines = 2, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f).padding(end = 10.dp))
                Text(o.line(), color = Palette.textMuted, fontSize = 13.sp, maxLines = 1, softWrap = false)
              }
            }
          }
        }
      }
    }
  }
}
