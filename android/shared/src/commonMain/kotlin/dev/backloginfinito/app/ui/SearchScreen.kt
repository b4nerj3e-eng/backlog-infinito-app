package dev.backloginfinito.app.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.ui.graphics.Color
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.AddGameBody
import dev.backloginfinito.app.data.SearchResult
import dev.backloginfinito.app.data.SubgenreHint
import kotlinx.coroutines.delay

@Composable
fun SearchScreen() {
  val app = LocalApp.current
  var query by rememberSaveable { mutableStateOf("") }
  // Al volver a la pestaña con una búsqueda escrita, sus resultados siguen ahí
  var results by remember {
    @Suppress("UNCHECKED_CAST")
    mutableStateOf(app.cache[listOf("search", query.trim())] as List<SearchResult>?)
  }
  var error by remember { mutableStateOf<String?>(null) }
  var loading by remember { mutableStateOf(false) }
  var adding by remember { mutableStateOf<SearchResult?>(null) }
  // Ver la ficha antes de añadir: el servidor la trae de IGDB sin meterlo en la colección
  fun preview(r: SearchResult) = app.run { app.openGame(app.api.previewGame(r.igdbId).id) }
  var searchTick by remember { mutableStateOf(0) }

  LaunchedEffect(app.pendingSearch) {
    app.pendingSearch?.let {
      query = it
      app.pendingSearch = null
    }
  }

  LaunchedEffect(query, searchTick, app.version) {
    val q = query.trim()
    if (q.length < 2) {
      results = null
      return@LaunchedEffect
    }
    if (searchTick == 0 && results != null && app.cache[listOf("search", q)] === results) return@LaunchedEffect
    delay(350) // espera a que se deje de escribir
    loading = true
    error = null
    try {
      results = app.api.search(q).results.also { app.cache[listOf("search", q)] = it }
    } catch (e: Exception) {
      if (e is kotlinx.coroutines.CancellationException) throw e
      error = e.message
    } finally {
      loading = false
    }
  }

  Column {
    ScreenTitle("Buscar")
    OutlinedTextField(
      value = query,
      onValueChange = { query = it },
      leadingIcon = { Icon(Icons.Outlined.Search, contentDescription = null) },
      placeholder = { Text("Busca un juego") },
      singleLine = true,
      shape = RoundedCornerShape(50),
      colors =
        OutlinedTextFieldDefaults.colors(
          unfocusedContainerColor = Palette.field,
          focusedContainerColor = Palette.field,
          unfocusedBorderColor = Color.White.copy(alpha = 0.12f),
          focusedBorderColor = Palette.pick,
          cursorColor = Palette.pick,
          unfocusedPlaceholderColor = Color(0xFFD0D3D9),
          focusedPlaceholderColor = Color(0xFFD0D3D9),
          unfocusedLeadingIconColor = Palette.pick,
          focusedLeadingIconColor = Palette.pick,
        ),
      modifier = Modifier.fillMaxWidth().padding(horizontal = 20.dp),
    )
    if (query.trim().length >= 2) {
      Text(
        if (loading) "Buscando en IGDB…" else "Resultados de IGDB · duración de HowLongToBeat",
        color = Palette.textQuiet,
        fontSize = 12.sp,
        modifier = Modifier.padding(horizontal = 20.dp, vertical = 8.dp),
      )
    } else {
      Spacer(Modifier.height(14.dp))
    }
    when {
      query.trim().length < 2 ->
        DiscoverHome(onPick = { item -> if (item.gameId != null) app.openGame(item.gameId) else preview(item.asResult()) })
      error != null -> ErrorBox(error!!, onRetry = { searchTick++ })
      results != null && results!!.isEmpty() -> Text("Sin resultados.", color = Palette.textMuted, modifier = Modifier.padding(20.dp))
      results != null ->
        LazyColumn(contentPadding = PaddingValues(start = 20.dp, end = 20.dp, top = 4.dp, bottom = LocalBottomSpace.current)) {
          items(results!!, key = { it.igdbId }) { r ->
            ResultRow(r, onOpen = { if (r.gameId != null) app.openGame(r.gameId) else preview(r) }, onAdd = { adding = r })
            HorizontalDivider(color = Palette.surfaceHigh)
          }
        }
    }
  }

  adding?.let { r ->
    AddSheet(
      result = r,
      onDismiss = { adding = null },
      onAdded = { name, gameId ->
        adding = null
        app.toast("$name añadido")
        app.changed()
        app.openGame(gameId)
      },
    )
  }
}

@Composable
private fun ResultRow(r: SearchResult, onOpen: () -> Unit, onAdd: () -> Unit) {
  Row(
    Modifier.fillMaxWidth().clickable(onClick = onOpen).padding(vertical = 10.dp),
    horizontalArrangement = Arrangement.spacedBy(12.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    Cover(r.coverUrl, r.name, Modifier.width(52.dp).height(70.dp), corner = 8.dp, showName = false)
    Column(Modifier.weight(1f)) {
      Text(r.name, style = MaterialTheme.typography.titleSmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
      Text(
        listOf(year(r.releaseDate), r.platforms.take(4).joinToString(" · ")).filter { it.isNotBlank() }.joinToString(" · "),
        color = Palette.textMuted,
        fontSize = 12.sp,
        maxLines = 1,
        overflow = TextOverflow.Ellipsis,
      )
      val state =
        when {
          r.lane != null -> "En la cola del carril ${r.lane}"
          r.inCollection -> "En tu colección"
          r.wishlist -> "En tu wishlist"
          else -> null
        }
      val hltb = r.hltbMain?.let { "HLTB ${fmtHours(it)}" }
      val line = listOfNotNull(hltb, state).joinToString(" · ")
      if (line.isNotEmpty()) Text(line, color = Palette.good, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
    }
    if (!r.inCollection) {
      FilledTonalIconButton(onClick = onAdd) { Icon(Icons.Outlined.Add, contentDescription = "Añadir ${r.name}") }
    }
  }
}

private val formats = listOf("Digital", "Físico")

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
internal fun AddSheet(result: SearchResult, onDismiss: () -> Unit, onAdded: (String, Int) -> Unit) {
  val app = LocalApp.current
  val subgenres = rememberLoad { app.api.subgenres() }
  val lanes = rememberLoad { app.api.lanes() }
  val lists = rememberLoad { app.api.lists() }
  // Sitio excluyente: una lista (Reserva por defecto), la wishlist o la cola de un carril
  var destination by remember { mutableStateOf("reserva") }
  var listId by remember { mutableStateOf<Int?>(null) }
  val known = rememberLoad { app.api.platforms() }
  var platform by remember { mutableStateOf("") }
  var playPlatform by remember { mutableStateOf("") }
  var format by remember { mutableStateOf("Digital") }
  var service by remember { mutableStateOf("") }
  var subgenreId by remember { mutableStateOf<Int?>(null) }
  // Subgénero según IGDB (o el que ya tuviera) y carril que mejor le viene, contando todos
  val hints = rememberLoad(subgenreId) { app.api.addHints(igdbId = result.igdbId, gameId = result.gameId, subgenreId = subgenreId) }
  var auto by remember { mutableStateOf<SubgenreHint?>(null) }
  LaunchedEffect(hints.value) { if (subgenreId == null) hints.value?.let { auto = it.subgenre } }
  var lane by remember { mutableStateOf<String?>(null) }
  var saving by remember { mutableStateOf(false) }

  ModalBottomSheet(
    onDismissRequest = onDismiss,
    sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
    containerColor = Palette.sheet,
  ) {
    Column(
      Modifier.verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).padding(bottom = 28.dp),
      verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
      Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
        Cover(result.coverUrl, result.name, Modifier.width(48.dp).height(64.dp), corner = 8.dp, showName = false)
        Column {
          Text(result.name, style = MaterialTheme.typography.headlineSmall, fontSize = 18.sp)
          Text(
            listOf(year(result.releaseDate), "HLTB se rellena al añadirlo").filter { it.isNotBlank() }.joinToString(" · "),
            color = Palette.textMuted,
            fontSize = 12.5.sp,
          )
        }
      }

      Section("Añadir a") {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
          val all = lists.value.orEmpty()
          val reserva = all.firstOrNull { it.role == "reserva" }
          SoftChip(
            selected = destination == "reserva" && lane == null,
            onClick = { destination = "reserva"; listId = reserva?.id; lane = null },
            label = { Text("Reserva") },
          )
          all.filter { it.role != "reserva" }.forEach { l ->
            SoftChip(
              selected = destination == "list" && listId == l.id && lane == null,
              onClick = { destination = "list"; listId = l.id; lane = null },
              label = { Text(l.name) },
            )
          }
          SoftChip(
            selected = destination == "wishlist" && lane == null,
            onClick = { destination = "wishlist"; listId = null; lane = null },
            label = { Text("Wishlist") },
          )
        }
      }

      if (destination != "wishlist") {
        Section("Plataforma") {
          // Solo las plataformas en las que salió según IGDB (si IGDB no dice ninguna, todas)
          val igdbPlats = result.platforms
          val options = if (igdbPlats.isEmpty()) known.value?.platforms.orEmpty().map { it.name } else (igdbPlats + "Streaming").distinct()
          SearchableField(if (igdbPlats.isEmpty()) "Plataforma" else "Plataforma (las de IGDB)", platform, options, { platform = it }, Modifier.fillMaxWidth())
          if (igdbPlats.isNotEmpty() && platform.isNotBlank() && igdbPlats.none { it.equals(platform.trim(), ignoreCase = true) } &&
            !platform.trim().equals("Streaming", ignoreCase = true)) {
            Text("Según IGDB no salió en ${platform.trim()}: ${igdbPlats.joinToString(", ")}.", color = Palette.warning, fontSize = 12.sp)
          }
          FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            formats.forEach { f -> SoftChip(selected = format == f, onClick = { format = f }, label = { Text(f) }) }
          }
          if (format != "Físico") {
            SearchableField("Tienda o servicio", service, known.value?.services.orEmpty().map { it.name }, { service = it }, Modifier.fillMaxWidth())
          }
          var showPlayOn by remember { mutableStateOf(false) }
          if (showPlayOn) {
            val all = (known.value?.platforms.orEmpty().map { it.name } + igdbPlats).distinct()
            SearchableField("Lo juegas en (si es otra, p. ej. Steam Deck)", playPlatform, all, { playPlatform = it }, Modifier.fillMaxWidth())
          } else {
            androidx.compose.material3.TextButton(onClick = { showPlayOn = true }) { Text("Lo juego en otra plataforma (Steam Deck, emulador…)") }
          }
        }
      }

      val picked = subgenres.value?.firstOrNull { it.id == subgenreId }
      val summary =
        when {
          picked != null -> "${picked.label} · elegido por ti"
          auto != null -> auto!!.label + if (auto!!.source == "igdb") " · según IGDB" else ""
          hints.value == null && hints.errorMessage == null -> "Mirando en IGDB…"
          else -> "IGDB no lo aclara: puedes elegirlo tú"
        }
      Collapsible("Subgénero", summary) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
          subgenres.value?.forEach { s ->
            val on = s.id == (subgenreId ?: auto?.id)
            SoftChip(selected = on, onClick = { subgenreId = if (subgenreId == s.id) null else s.id }, label = { Text(s.label) })
          }
        }
      }

      val lanesOut = lanes.value
      if (lanesOut != null && lanesOut.lanes.isNotEmpty() && destination != "wishlist") {
        Section("O directamente a la cola de un carril") {
          FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            lanesOut.lanes.forEach { l ->
              SoftChip(selected = lane == l.code, onClick = { lane = if (lane == l.code) null else l.code }, label = { Text("${l.code} · ${fmtHours(l.remainingHours)}") })
            }
          }
          hints.value?.lane?.let { hint ->
            LaneAdvice(hint, selected = lane == hint.code) { lane = if (lane == hint.code) null else hint.code }
          }
        }
      }

      Button(
        enabled = !saving,
        onClick = {
          saving = true
          app.run {
            try {
              val game =
                app.api.addGame(
                  AddGameBody(
                    igdbId = result.igdbId,
                    destination = if (lane != null) "lane" else if (destination == "list") "reserva" else destination,
                    laneCode = lane,
                    listId = listId.takeIf { lane == null && destination != "wishlist" },
                    platform = platform.ifBlank { null }.takeIf { destination != "wishlist" },
                    playPlatform = playPlatform.ifBlank { null }.takeIf { destination != "wishlist" },
                    format = format.takeIf { destination != "wishlist" },
                    service = service.ifBlank { null }.takeIf { format != "Físico" },
                    subgenreId = subgenreId,
                  )
                )
              onAdded(game.name, game.id)
            } finally {
              saving = false
            }
          }
        },
        modifier = Modifier.fillMaxWidth().height(50.dp),
        shape = RoundedCornerShape(14.dp),
      ) {
        Text(
          when {
            lane != null -> "Añadir a la cola de $lane"
            destination == "wishlist" -> "Añadir a la wishlist"
            destination == "list" -> "Añadir a ${lists.value.orEmpty().firstOrNull { it.id == listId }?.name ?: "la lista"}"
            else -> "Añadir a la Reserva"
          },
          fontWeight = FontWeight.Bold,
        )
      }
    }
  }
}

@Composable
private fun Section(title: String, content: @Composable () -> Unit) {
  Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
    Text(title, color = Palette.textMuted, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
    content()
  }
}
