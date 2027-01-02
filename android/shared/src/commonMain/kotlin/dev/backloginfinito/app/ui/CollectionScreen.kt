package dev.backloginfinito.app.ui

import androidx.compose.foundation.layout.widthIn

import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material.icons.outlined.CheckCircle

import androidx.compose.foundation.border

import androidx.compose.foundation.background
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.size
import androidx.compose.ui.focus.focusRequester
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.material.icons.outlined.ViewModule
import androidx.compose.material.icons.outlined.GridView
import androidx.compose.material.icons.outlined.Check
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.ViewAgenda
import androidx.compose.material.icons.automirrored.outlined.ViewList
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.grid.rememberLazyGridState
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ArrowDownward
import androidx.compose.material.icons.outlined.ArrowUpward
import androidx.compose.material.icons.outlined.KeyboardArrowDown
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.Deal
import dev.backloginfinito.app.data.GameDetail
import dev.backloginfinito.app.data.GameCard

private val views =
  listOf(
    "pending" to "Pendientes",
    "playing" to "Jugando",
    "wishlist" to "Wishlist",
    "done" to "Terminados",
    "paused" to "Pausados",
    "all" to "Todo",
  )
private val groups = listOf("subgenre" to "Subgénero", "family" to "Familia", "platform" to "Plataforma", "status" to "Estado", "tag" to "Etiqueta", "year" to "Año de terminado", "rating" to "Nota", "none" to "Sin agrupar")
private val layouts =
  listOf("covers" to "Carátulas", "detail" to "Lista detallada", "list" to "Lista compacta")

private val wishlistSorts = listOf("price" to "Precio", "cut" to "Descuento")

private val sorts = listOf("hltb" to "Duración", "remaining" to "Horas restantes", "name" to "Nombre", "release" to "Lanzamiento", "added" to "Fecha de alta", "completed" to "Fecha de terminado", "rating" to "Nota")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CollectionScreen() {
  val app = LocalApp.current
  var view by rememberSaveable { mutableStateOf("pending") }
  var listId by rememberSaveable { mutableStateOf<Int?>(null) }
  var editing by remember { mutableStateOf<GameDetail?>(null) }
  val selection = remember { Selection() }
  var bulkOpen by remember { mutableStateOf(false) }
  var sizeOpen by rememberSaveable { mutableStateOf(false) }
  var layout by remember { mutableStateOf(app.prefs.collectionLayout) }
  val isList = layout == "list" || layout == "detail"

  val lists = rememberLoad(cache = "lists") { app.api.lists() }
  val storeGames = rememberLoad(cache = "store-games") { app.api.newStoreGames() }
  val showDeals = view == "wishlist" && listId == null
  val deals = rememberLoad(showDeals, cache = "deals") { if (showDeals) app.api.deals() else null }
  val dealById = deals.value?.games.orEmpty().associate { it.id to it.deal }
  // Buscador: busca dentro de la vista o lista elegida; en Todo, también en la wishlist.
  var query by rememberSaveable { mutableStateOf("") }
  var searchOpen by rememberSaveable { mutableStateOf(query.isNotEmpty()) }
  var search by rememberSaveable { mutableStateOf("") }
  LaunchedEffect(query) {
    kotlinx.coroutines.delay(300)
    search = query.trim()
  }
  // Cada vista (y cada lista) recuerda su propio agrupar/ordenar.
  val orderKey = listId?.let { "list-$it" } ?: view
  var orderTick by remember { mutableStateOf(0) }
  val order = remember(orderKey, orderTick) { app.prefs.collectionOrder(orderKey) }
  val group = order.first
  val sort = order.second
  val desc = order.third
  fun setOrder(g: String = group, s: String = sort, d: Boolean = desc) {
    app.prefs.setCollectionOrder(orderKey, g, s, d)
    orderTick++
  }
  var showFinished by remember { mutableStateOf(app.prefs.showFinished) }
  val searching = search.length >= 2
  val finishedToggle = listId == null && !searching && view == "all"
  val placeName = listId?.let { id -> lists.value?.firstOrNull { it.id == id }?.name } ?: views.firstOrNull { it.first == view }?.second ?: "Colección"
  val data =
    rememberLoad(view, listId, group, sort, desc, search, showFinished, cache = "games") {
      app.api.games(view, listId, group, sort, desc, search.takeIf { searching }, hideDone = finishedToggle && !showFinished)
    }
  val grid = rememberLazyGridState()
  val wanted = app.collectionView
  LaunchedEffect(wanted) {
    if (wanted != null) {
      view = wanted
      listId = null
      query = ""
      search = ""
      searchOpen = false
      app.collectionView = null
      grid.scrollToItem(0)
    }
  }

  androidx.compose.foundation.layout.BoxWithConstraints {
  // El tamaño de las carátulas se ajusta con la barra (móvil y web, cada uno el suyo)
  val wide = maxWidth > 700.dp
  // Cada paso de la barra quita o pone una columna, así siempre se nota el cambio.
  val colRange = if (wide) 2..12 else 1..5
  val usable = maxWidth - 32.dp
  fun fromWidth(size: Float) = ((usable + 10.dp) / (size.dp + 10.dp)).toInt().coerceIn(colRange.first, colRange.last)
  var columns by remember(wide) {
    mutableStateOf(
      (if (wide) app.prefs.coverColumns else app.prefs.coverColumnsMobile)
        ?: fromWidth(if (wide) app.prefs.coverSize else app.prefs.coverSizeMobile)
    )
  }
  fun saveSize() {
    if (wide) app.prefs.coverColumns = columns else app.prefs.coverColumnsMobile = columns
  }
  LazyVerticalGrid(
    state = grid,
    columns =
      if (!isList) GridCells.Fixed(columns) else GridCells.Fixed(3),
    contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = LocalBottomSpace.current),
    horizontalArrangement = Arrangement.spacedBy(10.dp),
    verticalArrangement = Arrangement.spacedBy(14.dp),
  ) {
    item(span = { GridItemSpan(maxLineSpan) }) {
      Column {
        ScreenTitle(
          "Colección",
          inset = 0.dp,
          subtitle = data.value?.let { "${it.count} ${if (it.count == 1) "juego" else "juegos"} · ${fmtThousands(it.hours)} h por jugar" },
          trailing = {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
              NoticesButton()
              RoundButton(
                if (searchOpen) androidx.compose.material.icons.Icons.Outlined.Close else androidx.compose.material.icons.Icons.Outlined.Search,
                if (searchOpen) "Cerrar búsqueda" else "Buscar en tu colección",
                onClick = {
                  if (searchOpen) query = ""
                  searchOpen = !searchOpen
                },
              )
            }
          },
        )
        if (searchOpen) {
          val focus = remember { androidx.compose.ui.focus.FocusRequester() }
          LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
          Row(
            Modifier.fillMaxWidth().padding(bottom = 6.dp).height(46.dp).clip(RoundedCornerShape(50))
              .background(Palette.field).padding(horizontal = 16.dp),
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Icon(
              androidx.compose.material.icons.Icons.Outlined.Search,
              contentDescription = null,
              tint = Palette.textMuted,
              modifier = Modifier.size(18.dp),
            )
            Spacer(Modifier.width(8.dp))
            Box(Modifier.weight(1f)) {
              if (query.isEmpty()) Text(if (listId == null && view == "all") "Buscar en todo, también en la wishlist" else "Buscar en $placeName", color = Palette.textMuted, fontSize = 14.sp, maxLines = 1)
              androidx.compose.foundation.text.BasicTextField(
                query,
                { query = it },
                singleLine = true,
                textStyle = androidx.compose.ui.text.TextStyle(color = Palette.text, fontSize = 14.sp),
                cursorBrush = androidx.compose.ui.graphics.SolidColor(Palette.text),
                modifier = Modifier.fillMaxWidth().focusRequester(focus),
              )
            }
          }
        }
        Row(
          Modifier.horizontalScroll(rememberScrollState()).padding(top = 4.dp),
          horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
          views.forEach { (key, label) ->
            Chip(label, selected = listId == null && view == key) {
              listId = null
              view = key
            }
          }
          // «Pendientes» ya es la primera vista
          lists.value?.filter { it.role != "pendientes" }?.forEach { l ->
            Chip(l.name, selected = listId == l.id) {
              listId = l.id
            }
          }
        }
        Row(
          Modifier.horizontalScroll(rememberScrollState()).padding(top = 4.dp),
          horizontalArrangement = Arrangement.spacedBy(5.dp),
          verticalAlignment = Alignment.CenterVertically,
        ) {
          Picker("Agrupar", groups, group) { setOrder(g = it) }
          Picker("Ordenar", if (view == "wishlist" && listId == null) sorts + wishlistSorts else sorts, sort) { setOrder(s = it) }
          Box(Modifier.size(38.dp).clip(RoundedCornerShape(50)).clickable { setOrder(d = !desc) }, contentAlignment = Alignment.Center) {
            Icon(
              if (desc) Icons.Outlined.ArrowDownward else Icons.Outlined.ArrowUpward,
              contentDescription = if (desc) "Descendente" else "Ascendente",
              tint = Palette.textMuted,
              modifier = Modifier.size(20.dp),
            )
          }
          if (finishedToggle) {
            SoftChip(
              selected = showFinished,
              onClick = {
                showFinished = !showFinished
                app.prefs.showFinished = showFinished
              },
              label = { Text("Terminados", maxLines = 1, softWrap = false) },
              leadingIcon =
                if (showFinished) {
                  { Icon(Icons.Outlined.Check, contentDescription = null, modifier = Modifier.size(16.dp)) }
                } else null,
            )
          }
          LayoutPicker(layout) {
            layout = it
            app.prefs.collectionLayout = it
          }
          if (!isList) {
            Box(Modifier.size(38.dp).clip(RoundedCornerShape(50)).clickable { sizeOpen = !sizeOpen }, contentAlignment = Alignment.Center) {
              Icon(Icons.Outlined.Tune, contentDescription = "Tamaño de las carátulas", tint = if (sizeOpen) Palette.text else Palette.textMuted, modifier = Modifier.size(21.dp))
            }
          }
        }
        if (!isList && sizeOpen) {
          CoverSizeBar(columns = columns, range = colRange, onChange = { columns = it }, onDone = { saveSize() })
        }
      }
    }

    storeGames.value?.games?.takeIf { it.isNotEmpty() && !searchOpen }?.let { news ->
      item(span = { GridItemSpan(maxLineSpan) }, key = "store-games") { NewPurchasesBanner(news.size) { app.purchasesOpen = true } }
    }

    if (showDeals && deals.value?.configured == false) {
      item(span = { GridItemSpan(maxLineSpan) }) {
        Text(
          "Para ver precios, pon ITAD_API_KEY en el .env del servidor.",
          color = Palette.textMuted,
          fontSize = 12.5.sp,
        )
      }
    }
    val out = data.value
    when {
      out != null -> {
        if (out.count == 0) {
          item(span = { GridItemSpan(maxLineSpan) }) {
            if (searching) {
              Column(Modifier.padding(top = 20.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                val everywhere = listId == null && view == "all"
                Text(if (everywhere) "No tienes ningún juego que se llame así." else "No está en $placeName.", color = Palette.textMuted)
                if (!everywhere) PillButton("Buscar en todo", androidx.compose.material.icons.Icons.Outlined.Search, { listId = null; view = "all" })
              }
            } else Text("No hay juegos aquí.", color = Palette.textMuted, modifier = Modifier.padding(24.dp))
          }
        }
        out.groups.forEach { g ->
          if (group != "none") {
            item(span = { GridItemSpan(maxLineSpan) }, key = "h-${g.key}") {
              Row(Modifier.padding(top = 14.dp), verticalAlignment = Alignment.CenterVertically) {
                Dot(chipColor(g.key), 12.dp)
                Text(
                  g.key,
                  style = androidx.compose.material3.MaterialTheme.typography.titleLarge,
                  color = chipColor(g.key),
                  modifier = Modifier.padding(start = 9.dp),
                )
                Text("  ${g.count}", color = Palette.textMuted, fontSize = 14.sp)
                Box(Modifier.weight(1f))
                Text("${fmtThousands(g.hours)} h", color = Palette.textMuted, fontSize = 12.sp)
              }
            }
          }
          items(
            g.items,
            key = { "${g.key}-${it.id}" },
            span = { if (isList) GridItemSpan(maxLineSpan) else GridItemSpan(1) },
          ) { card ->
            // Mantener pulsado empieza a elegir juegos (edición en bloque); mientras eliges, tocar marca o desmarca
            val onLong: () -> Unit = { selection.toggle(card.id) }
            val onOpen: () -> Unit = { if (selection.active) selection.toggle(card.id) else app.openGame(card.id) }
            val sel = card.id in selection.ids
            // Buscando en Todo se mezclan wishlist, terminados…: cada uno dice qué es
            val place = if (searching && listId == null && view == "all") placeLabel(card) else null
            when (layout) {
              "list" -> GameRow(card, compact = true, deal = dealById[card.id], selected = sel, place = place, onLongClick = onLong, onClick = onOpen)
              "detail" -> GameRow(card, compact = false, deal = dealById[card.id], selected = sel, place = place, onLongClick = onLong, onClick = onOpen)
              else -> GameTile(card, deal = dealById[card.id], selected = sel, place = place, onLongClick = onLong, onClick = onOpen)
            }
          }
        }
      }
      data.errorMessage != null ->
        item(span = { GridItemSpan(maxLineSpan) }) { ErrorBox(data.errorMessage!!, onRetry = { data.reload() }) }
      else -> item(span = { GridItemSpan(maxLineSpan) }) { Loading() }
    }
  }
  if (selection.active) {
    Box(Modifier.align(Alignment.BottomCenter).widthIn(max = 640.dp).padding(bottom = LocalBottomSpace.current - 12.dp)) {
      SelectionBar(selection, data.value?.groups.orEmpty().flatMap { it.items }) {
        if (selection.ids.size == 1) app.run { editing = app.api.game(selection.ids.first()); selection.clear() } else bulkOpen = true
      }
    }
  }
  }
  if (app.purchasesOpen) {
    ModalBottomSheet(onDismissRequest = { app.purchasesOpen = false }, containerColor = Palette.sheet) {
      NewPurchasesSheet(
        storeGames.value?.games.orEmpty(),
        onAdd = { g ->
          app.purchasesOpen = false
          app.run {
            storeGames.set(app.api.storeGameHandled(g.id))
            app.searchFor(g.name)
          }
        },
        onIgnore = { g -> app.run { storeGames.set(app.api.storeGameHandled(g.id)) } },
      )
    }
  }
  editing?.let { game -> EditGameSheet(game, onDismiss = { editing = null }, onSaved = { editing = null }) }
  if (bulkOpen) {
    val cards = data.value?.groups.orEmpty().flatMap { it.items }
    BulkEditSheet(selection.ids.toList(), cards, onDismiss = { bulkOpen = false }, onDone = {
      bulkOpen = false
      selection.clear()
      data.reload()
    })
  }
}

@Composable
private fun Chip(label: String, selected: Boolean, onClick: () -> Unit) {
  SoftChip(
    selected = selected,
    onClick = onClick,
    label = { Text(label) },
  )
}

@Composable
private fun Picker(label: String, options: List<Pair<String, String>>, value: String, onPick: (String) -> Unit) {
  var open by remember { mutableStateOf(false) }
  Box {
    Row(
      Modifier.clip(RoundedCornerShape(50)).clickable(onClickLabel = label) { open = true }.padding(vertical = 9.dp),
      verticalAlignment = Alignment.CenterVertically,
    ) {
      Text(options.firstOrNull { it.first == value }?.second ?: value, fontSize = 14.5.sp, fontWeight = FontWeight.Medium)
      Icon(Icons.Outlined.KeyboardArrowDown, contentDescription = null, tint = Palette.textMuted)
    }
    DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
      options.forEach { (key, text) ->
        DropdownMenuItem(
          text = { Text(text) },
          onClick = {
            open = false
            onPick(key)
          },
        )
      }
    }
  }
}

private fun placeLabel(card: GameCard): String? =
  when {
    card.wishlist && !card.inCollection -> "Wishlist"
    card.status == null || card.status == "pendiente" -> null
    else -> statusLabel(card.status)
  }

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun GameTile(card: GameCard, deal: Deal? = null, selected: Boolean = false, place: String? = null, onLongClick: (() -> Unit)? = null, onClick: () -> Unit) {
  Column(Modifier.combinedClickable(onClick = onClick, onLongClick = onLongClick), verticalArrangement = Arrangement.spacedBy(5.dp)) {
    Box {
      Cover(card.coverUrl, card.name, Modifier.fillMaxWidth().aspectRatio(3f / 4f))
      if (selected) SelectedMark(Modifier.matchParentSize())
      deal?.price?.let { price ->
        Text(
          (deal.cut?.takeIf { it > 0 }?.let { "-$it% " } ?: "") + fmtMoney(price, deal.currency),
          color = Palette.background,
          fontSize = 11.sp,
          fontWeight = FontWeight.Bold,
          maxLines = 1,
          modifier =
            Modifier.align(Alignment.BottomStart)
              .padding(6.dp)
              .clip(RoundedCornerShape(50))
              .background(if (deal.atLow) Palette.good else Palette.warning)
              .padding(horizontal = 7.dp, vertical = 3.dp),
        )
      }
    }
    Column(Modifier.padding(top = 3.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
      Text(card.name, fontSize = 14.sp, lineHeight = 17.sp, fontWeight = FontWeight.Medium, maxLines = 2, overflow = TextOverflow.Ellipsis)
      place?.let { Text(it, color = Palette.pick, fontSize = 12.5.sp, lineHeight = 15.sp, fontWeight = FontWeight.Medium) }
      Text(
        listOfNotNull(
            card.estimateHours?.let { fmtHours(it) },
            card.platform,
            card.tags.firstOrNull { it in setOf("Pausa", "PSPlus", "SteamDeck") },
          )
          .joinToString(" · "),
        color = Palette.textMuted,
        fontSize = 12.sp,
        lineHeight = 15.sp,
        maxLines = 2,
        overflow = TextOverflow.Ellipsis,
      )
    }
  }
}

@Composable
private fun LayoutPicker(value: String, onPick: (String) -> Unit) {
  var open by remember { mutableStateOf(false) }
  Box {
    Box(Modifier.size(38.dp).clip(RoundedCornerShape(50)).clickable { open = true }, contentAlignment = Alignment.Center) {
      Icon(
        when (value) {
          "list" -> Icons.AutoMirrored.Outlined.ViewList
          "detail" -> Icons.Outlined.ViewAgenda
          else -> Icons.Outlined.ViewModule
        },
        contentDescription = "Vista",
        tint = Palette.textMuted,
        modifier = Modifier.size(22.dp),
      )
    }
    DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
      layouts.forEach { (key, text) ->
        DropdownMenuItem(
          text = { Text(text, fontWeight = if (key == value) FontWeight.Bold else FontWeight.Normal) },
          onClick = {
            open = false
            onPick(key)
          },
        )
      }
    }
  }
}

/** Fila de la vista en lista: compacta (nombre y datos clave) o detallada (más portada, estado y etiquetas). */
@OptIn(ExperimentalFoundationApi::class, ExperimentalLayoutApi::class)
@Composable
fun GameRow(card: GameCard, compact: Boolean, deal: Deal? = null, selected: Boolean = false, place: String? = null, onLongClick: (() -> Unit)? = null, onClick: () -> Unit) {
  val hours = card.estimateHours
  Row(
    Modifier.fillMaxWidth()
      .clip(RoundedCornerShape(12.dp))
      .combinedClickable(onClick = onClick, onLongClick = onLongClick)
      .background(if (selected) Palette.accent.copy(alpha = 0.22f) else Color.Transparent)
      .padding(horizontal = 2.dp, vertical = if (compact) 4.dp else 6.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    Cover(
      card.coverUrl,
      card.name,
      if (compact) Modifier.width(38.dp).height(52.dp) else Modifier.width(66.dp).height(90.dp),
      corner = if (compact) 6.dp else 10.dp,
    )
    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
      Text(card.name, fontSize = 14.sp, fontWeight = FontWeight.SemiBold, maxLines = if (compact) 1 else 2, overflow = TextOverflow.Ellipsis)
      Text(
        (if (compact) listOfNotNull(place, card.subgenre?.label, card.platform) else listOfNotNull(place.takeIf { card.wishlist }, card.subgenre?.label))
          .joinToString(" · ")
          .ifEmpty { "Sin subgénero" },
        color = Palette.textMuted,
        fontSize = 12.sp,
        maxLines = 1,
        overflow = TextOverflow.Ellipsis,
      )
      if (!compact) {
        Text(
          listOfNotNull(
              card.status?.let { statusLabel(it) },
              card.remainingHours?.takeIf { card.status !in listOf("terminado", "completado", "abandonado") }?.let { "quedan ${fmtHours(it)}" },
            )
            .joinToString(" · "),
          color = Color(0xFFB4BAC6),
          fontSize = 12.sp,
          maxLines = 1,
          overflow = TextOverflow.Ellipsis,
        )
        if (card.tags.isNotEmpty() || card.platform != null) {
          FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            card.platform?.let { ColorPill(it, small = true) }
            card.tags.take(4).forEach { ColorPill(it, small = true) }
          }
        }
      }
    }
    Column(horizontalAlignment = Alignment.End) {
      Text(fmtHours(hours), fontSize = 13.sp, fontWeight = FontWeight.Bold, maxLines = 1, softWrap = false)
      deal?.price?.let { price ->
        Text(
          (deal.cut?.takeIf { it > 0 }?.let { "-$it% " } ?: "") + fmtMoney(price, deal.currency),
          color = if (deal.atLow) Palette.good else Palette.warning,
          fontSize = 12.sp,
          fontWeight = FontWeight.Bold,
          maxLines = 1,
          softWrap = false,
        )
      }
    }
  }
}


/** Tamaño de las carátulas: − barra + (se puede tocar cada icono o deslizar). */
@OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)
@Composable
private fun CoverSizeBar(
  columns: Int,
  range: IntRange,
  onChange: (Int) -> Unit,
  onDone: () -> Unit,
) {
  // La barra va de pequeñas (muchas columnas) a grandes (pocas): posición = máximo - columnas.
  fun nudge(bigger: Boolean) {
    onChange((if (bigger) columns - 1 else columns + 1).coerceIn(range.first, range.last))
    onDone()
  }
  Row(
    Modifier.widthIn(max = 360.dp).fillMaxWidth().clip(RoundedCornerShape(50)).background(Palette.glass).padding(horizontal = 6.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    androidx.compose.material3.IconButton(onClick = { nudge(false) }, modifier = Modifier.size(36.dp)) {
      Icon(Icons.Outlined.ViewModule, contentDescription = "Carátulas más pequeñas", tint = Palette.textMuted, modifier = Modifier.size(16.dp))
    }
    androidx.compose.material3.Slider(
      value = (range.last + range.first - columns).toFloat(),
      onValueChange = { onChange(range.last + range.first - kotlin.math.round(it).toInt()) },
      onValueChangeFinished = onDone,
      valueRange = range.first.toFloat()..range.last.toFloat(),
      steps = (range.last - range.first - 1).coerceAtLeast(0),
      colors =
        androidx.compose.material3.SliderDefaults.colors(
          thumbColor = Palette.accent,
          activeTrackColor = Palette.accent.copy(alpha = 0.75f),
          inactiveTrackColor = Palette.surfaceHigh,
        ),
      modifier = Modifier.weight(1f).height(28.dp),
    )
    androidx.compose.material3.IconButton(onClick = { nudge(true) }, modifier = Modifier.size(36.dp)) {
      Icon(Icons.Outlined.GridView, contentDescription = "Carátulas más grandes", tint = Palette.textMuted, modifier = Modifier.size(22.dp))
    }
  }
}


/** Marca de juego elegido (edición en bloque): borde y check sobre la carátula. */
@Composable
internal fun SelectedMark(modifier: Modifier) {
  Box(
    modifier
      .clip(RoundedCornerShape(14.dp))
      .background(Palette.accent.copy(alpha = 0.28f))
      .border(3.dp, Palette.accent, RoundedCornerShape(14.dp))
  ) {
    androidx.compose.material3.Icon(
      androidx.compose.material.icons.Icons.Outlined.CheckCircle,
      contentDescription = "Elegido",
      tint = Palette.accent,
      modifier = Modifier.align(Alignment.TopStart).padding(6.dp).size(26.dp).clip(androidx.compose.foundation.shape.CircleShape).background(Palette.background),
    )
  }
}
