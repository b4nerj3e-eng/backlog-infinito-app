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
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.GameDetail
import dev.backloginfinito.app.data.SearchResult
import kotlinx.coroutines.delay

/** Busca en IGDB el juego correcto y rehace la ficha con sus datos (cuando el emparejamiento automático falló). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun RematchSheet(game: GameDetail, onDismiss: () -> Unit, onSaved: (GameDetail) -> Unit) {
  val app = LocalApp.current
  var query by remember { mutableStateOf(game.name) }
  var results by remember { mutableStateOf<List<SearchResult>?>(null) }
  var error by remember { mutableStateOf<String?>(null) }
  var picked by remember { mutableStateOf<SearchResult?>(null) }
  var saving by remember { mutableStateOf(false) }

  LaunchedEffect(query) {
    val q = query.trim()
    if (q.length < 2) return@LaunchedEffect
    delay(350)
    try {
      error = null
      results = app.api.search(q).results
    } catch (e: Exception) {
      if (e is kotlinx.coroutines.CancellationException) throw e
      error = e.message
    }
  }

  ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = Palette.surface) {
    Column(Modifier.padding(horizontal = 20.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
      Text("Corregir juego", style = MaterialTheme.typography.titleMedium)
      Text(
        "Elige el juego bueno en IGDB. Se cambian el nombre, los datos, las portadas y la duración. Tu estado, horas, nota, copias y carril se quedan.",
        color = Palette.textMuted,
        fontSize = 12.5.sp,
      )
      OutlinedTextField(
        value = query,
        onValueChange = { query = it },
        leadingIcon = { Icon(Icons.Outlined.Search, contentDescription = null) },
        singleLine = true,
        shape = RoundedCornerShape(14.dp),
        modifier = Modifier.fillMaxWidth(),
      )
      error?.let { ErrorBox(it) }
      LazyColumn(Modifier.heightIn(max = 460.dp)) {
        items(results.orEmpty(), key = { it.igdbId }) { r ->
          val current = r.igdbId == game.igdbId
          Row(
            Modifier.fillMaxWidth().clickable(enabled = !current) { picked = r }.padding(vertical = 8.dp),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Cover(r.coverUrl, r.name, Modifier.width(44.dp).height(60.dp), corner = 6.dp, showName = false)
            Column(Modifier.weight(1f)) {
              Text(r.name, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
              Text(
                listOf(year(r.releaseDate), r.platforms.take(4).joinToString(" · ")).filter { it.isNotBlank() }.joinToString(" · "),
                color = Palette.textMuted,
                fontSize = 12.sp,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
              )
              if (current) Text("El que tiene ahora", color = Palette.warning, fontSize = 12.sp)
              else if (r.gameId != null) Text("Ya está en tu colección como otra ficha", color = Palette.textQuiet, fontSize = 12.sp)
            }
          }
        }
      }
    }
  }

  picked?.let { r ->
    AlertDialog(
      onDismissRequest = { picked = null },
      title = { Text("¿Cambiar a «${r.name}»?") },
      text = { Text("«${game.name}» pasará a ser «${r.name}»" + (year(r.releaseDate).takeIf { it.isNotBlank() }?.let { " ($it)" } ?: "") + " con los datos de IGDB.") },
      confirmButton = {
        TextButton(enabled = !saving, onClick = {
          saving = true
          app.run {
            try {
              val updated = app.api.rematchIgdb(game.id, r.igdbId)
              picked = null
              app.toast("Ahora es ${updated.name}")
              onSaved(updated)
            } finally {
              saving = false
            }
          }
        }) { Text(if (saving) "Cambiando…" else "Cambiar") }
      },
      dismissButton = { TextButton(onClick = { picked = null }) { Text("Cancelar") } },
    )
  }
}
