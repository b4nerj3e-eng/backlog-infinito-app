package dev.backloginfinito.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.LocalOffer
import androidx.compose.material.icons.outlined.Notifications
import androidx.compose.material.icons.outlined.RocketLaunch
import androidx.compose.material.icons.outlined.ShoppingBag
import androidx.compose.material.icons.outlined.WarningAmber
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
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
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.NoticeOut
import dev.backloginfinito.app.data.NoticesOut
import dev.backloginfinito.app.data.StoreGame

/** Campana con los avisos que ya han salido en el móvil; lleva un punto si hay alguno sin ver. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun NoticesButton() {
  val app = LocalApp.current
  val data = rememberLoad(cache = "notices") { app.api.notices() }
  var open by remember { mutableStateOf(false) }
  val unseen = data.value?.unseen ?: 0
  Box {
    RoundButton(Icons.Outlined.Notifications, if (unseen > 0) "Avisos, $unseen sin ver" else "Avisos", { open = true })
    if (unseen > 0) Box(Modifier.align(Alignment.TopEnd).padding(3.dp).size(11.dp).clip(CircleShape).background(Palette.warning))
  }
  if (open) {
    // Se quedan resaltados los que no habías visto al abrir
    val shown = remember { mutableStateOf<NoticesOut?>(null) }
    LaunchedEffect(data.value) {
      val loaded = data.value
      if (loaded != null && shown.value == null) {
        shown.value = loaded
        if (loaded.unseen > 0) app.run { data.set(app.api.noticesSeen()) }
      }
    }
    ModalBottomSheet(
      onDismissRequest = { open = false },
      sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
      containerColor = Palette.sheet,
    ) {
      NoticesList(shown.value, data.errorMessage) { n ->
        open = false
        if (n.gameId != null) app.openGame(n.gameId) else app.openPurchases()
      }
    }
  }
}

@Composable
private fun NoticesList(out: NoticesOut?, error: String?, onOpen: (NoticeOut) -> Unit) {
  LazyColumn(contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 28.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
    item {
      Text("Avisos", style = MaterialTheme.typography.titleLarge, modifier = Modifier.padding(bottom = 4.dp))
    }
    when {
      out == null -> item { if (error != null) Text(error, color = Palette.textMuted) else Loading() }
      out.items.isEmpty() ->
        item {
          Text(
            "Aún no hay avisos. Aquí se guardan los mínimos históricos y lanzamientos de tu wishlist, las compras nuevas de Steam y los fallos del servidor.",
            color = Palette.textMuted,
          )
        }
      else -> items(out.items, key = { it.id }) { n -> NoticeRow(n, onOpen) }
    }
  }
}

@Composable
private fun NoticeRow(n: NoticeOut, onOpen: (NoticeOut) -> Unit) {
  val (icon, color) =
    when (n.kind) {
      "low" -> Icons.Outlined.LocalOffer to Palette.good
      "release" -> Icons.Outlined.RocketLaunch to Palette.accent
      "store" -> Icons.Outlined.ShoppingBag to Palette.pick
      else -> Icons.Outlined.WarningAmber to Palette.warning
    }
  val past =
    when {
      n.active -> null
      n.kind == "low" -> "ya no está a ese precio"
      n.kind == "alert" -> "resuelto"
      n.kind == "store" -> "ya decidido"
      else -> null
    }
  Row(
    Modifier.fillMaxWidth()
      .clip(RoundedCornerShape(16.dp))
      .background(color.copy(alpha = if (n.seen) 0.08f else 0.22f))
      .clickable(enabled = n.gameId != null || (n.kind == "store" && n.active)) { onOpen(n) }
      .padding(12.dp)
      .alpha(if (past != null) 0.65f else 1f),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    if (n.gameId != null) {
      Cover(n.coverUrl, n.title, Modifier.width(42.dp).height(56.dp), corner = 8.dp, showName = false)
    } else {
      Box(Modifier.size(42.dp).clip(CircleShape).background(color.copy(alpha = 0.2f)), contentAlignment = Alignment.Center) {
        Icon(icon, contentDescription = null, tint = color, modifier = Modifier.size(22.dp))
      }
    }
    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
      Text(n.title, fontWeight = FontWeight.SemiBold, fontSize = 14.5.sp, lineHeight = 18.sp)
      if (n.text.isNotBlank()) Text(n.text, color = Palette.textMuted, fontSize = 12.5.sp, lineHeight = 16.sp)
      Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(5.dp)) {
        if (n.gameId != null) Icon(icon, contentDescription = null, tint = color, modifier = Modifier.size(14.dp))
        Text(listOfNotNull(fmtDate(n.createdAt?.take(10)), past).joinToString(" · "), color = color, fontSize = 12.sp)
      }
    }
  }
}

@Composable
internal fun NewPurchasesBanner(count: Int, onOpen: () -> Unit) {
  Row(
    Modifier.fillMaxWidth()
      .clip(RoundedCornerShape(14.dp))
      .background(Palette.surfaceHigh)
      .clickable(onClick = onOpen)
      .padding(horizontal = 14.dp, vertical = 12.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(10.dp),
  ) {
    Icon(Icons.Outlined.ShoppingBag, contentDescription = null, tint = Palette.accent)
    Text(
      if (count == 1) "Tienes 1 juego nuevo en Steam" else "Tienes $count juegos nuevos en Steam",
      fontWeight = FontWeight.SemiBold,
      modifier = Modifier.weight(1f),
    )
    Text("Ver", color = Palette.accent, fontWeight = FontWeight.Bold)
  }
}

@Composable
internal fun NewPurchasesSheet(
  games: List<StoreGame>,
  onAdd: (StoreGame) -> Unit,
  onIgnore: (StoreGame) -> Unit,
) {
  val uriHandler = LocalUriHandler.current
  Column(Modifier.padding(horizontal = 20.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
    Text("Compras nuevas en Steam", style = MaterialTheme.typography.titleMedium)
    Text(
      "Decide si los quieres en la colección. Al añadir, se abre el buscador con el nombre.",
      color = Palette.textMuted,
      fontSize = 12.5.sp,
    )
    if (games.isEmpty()) Text("No hay nada pendiente.", color = Palette.textMuted)
    games.forEach { g ->
      Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(
          g.name,
          style = MaterialTheme.typography.titleSmall,
          maxLines = 2,
          overflow = TextOverflow.Ellipsis,
          modifier =
            Modifier.weight(1f).clickable(enabled = g.url != null) {
              g.url?.let { uriHandler.openUri(it) }
            },
        )
        TextButton(onClick = { onIgnore(g) }) { Text("Ignorar") }
        TextButton(onClick = { onAdd(g) }) { Text("Añadir") }
      }
    }
  }
}
