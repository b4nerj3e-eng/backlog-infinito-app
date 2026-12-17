package dev.backloginfinito.app.ui

import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil3.compose.AsyncImage
import dev.backloginfinito.app.data.GameDetail

/** Elegir otra portada (IGDB o SteamGridDB) para un juego. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CoverPickerSheet(game: GameDetail, onDismiss: () -> Unit, onSaved: (GameDetail) -> Unit) {
  val app = LocalApp.current
  val covers = rememberLoad(game.id) { app.api.covers(game.id) }

  fun choose(url: String?) {
    app.run {
      val updated = app.api.setCover(game.id, url)
      onSaved(updated)
      app.changed()
      onDismiss()
    }
  }

  ModalBottomSheet(
    onDismissRequest = onDismiss,
    sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
    containerColor = Palette.surface,
  ) {
    Column(Modifier.padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
      Text("Portada", style = MaterialTheme.typography.titleLarge)
      Text(game.name, color = Palette.textMuted, fontSize = 12.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
      val data = covers.value
      when {
        covers.errorMessage != null -> ErrorBox(covers.errorMessage!!, onRetry = { covers.reload() })
        data == null ->
          Box(Modifier.fillMaxWidth().height(200.dp), contentAlignment = Alignment.Center) { CircularProgressIndicator() }
        else -> {
          data.error?.let { Text(it, color = Palette.warning, fontSize = 12.5.sp) }
          if (data.custom) {
            OutlinedButton(onClick = { choose(null) }, modifier = Modifier.fillMaxWidth()) { Text("Volver a la automática") }
          }
          if (data.options.isEmpty() && data.error == null) {
            Text("No he encontrado portadas para este juego.", color = Palette.textMuted, fontSize = 12.5.sp)
          }
          LazyVerticalGrid(
            columns = GridCells.Fixed(3),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
            contentPadding = PaddingValues(bottom = 32.dp),
            modifier = Modifier.fillMaxWidth().height(560.dp),
          ) {
            items(data.options, key = { it.url }) { option ->
              val selected = option.url == data.current
              Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                AsyncImage(
                  model = option.thumb ?: option.url,
                  contentDescription = option.label,
                  contentScale = ContentScale.Crop,
                  modifier =
                    Modifier.fillMaxWidth()
                      .aspectRatio(2f / 3f)
                      .clip(RoundedCornerShape(10.dp))
                      .border(
                        if (selected) 3.dp else 1.dp,
                        if (selected) Palette.accent else Palette.outline,
                        RoundedCornerShape(10.dp),
                      )
                      .clickable { choose(option.url) },
                )
                Row {
                  Text(
                    listOfNotNull(option.source, option.label).joinToString(" · "),
                    color = Palette.textQuiet,
                    fontSize = 10.5.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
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
