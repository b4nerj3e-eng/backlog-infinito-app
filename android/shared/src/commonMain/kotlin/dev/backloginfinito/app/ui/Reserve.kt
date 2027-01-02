package dev.backloginfinito.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.PushPin
import androidx.compose.material.icons.automirrored.outlined.KeyboardArrowRight
import androidx.compose.material.icons.outlined.DragHandle
import androidx.compose.material.icons.outlined.KeyboardArrowDown
import androidx.compose.material.icons.outlined.PushPin
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.zIndex
import dev.backloginfinito.app.data.GameCard
import dev.backloginfinito.app.data.Prefs
import dev.backloginfinito.app.data.ReserveOut
import dev.backloginfinito.app.data.SagaSummary

/** Horas a partir de las que un juego ya no es corto (como en el servidor). */
private const val SHORT = 15.0
private const val ONLY_SHORT = "Cortos"
private const val WAITING = "Pendientes"
private const val RESERVE = "Reserva"

private val reserveSorts =
  listOf("fit" to "Lo que mejor encaja", "order" to "El orden de la lista", "short" to "Los más cortos", "name" to "Por nombre")

/** Cómo se está mirando la Reserva: filtro y orden. */
internal class ReserveState(private val prefs: Prefs) {
  /** Subgénero (familia) elegido, [WAITING], [RESERVE], [ONLY_SHORT] o null para todos. */
  var filter by mutableStateOf<String?>(null)
  private var sortState by mutableStateOf(prefs.reserveSort)
  var sort: String
    get() = sortState
    set(value) {
      sortState = value
      prefs.reserveSort = value
    }

  fun apply(games: List<GameCard>): List<GameCard> {
    val shown =
      when (filter) {
        null -> games
        WAITING -> games.filter { it.source == "pendientes" }
        RESERVE -> games.filter { it.source != "pendientes" }
        ONLY_SHORT -> games.filter { (it.remainingHours ?: 999.0) <= SHORT }
        else -> games.filter { it.subgenre?.family == filter }
      }
    return when (sort) {
      "order" -> shown.sortedBy { it.order }
      "short" -> shown.sortedBy { it.remainingHours ?: 9999.0 }
      "name" -> shown.sortedBy { it.name.lowercase() }
      else -> shown
    }
  }
}

@Composable
internal fun rememberReserveState(): ReserveState {
  val app = LocalApp.current
  return remember { ReserveState(app.prefs) }
}

/** «Los siguientes», que ordenas tú, y el resto de Pendientes y de la Reserva. */
internal fun LazyListScope.reserveItems(
  data: ReserveOut?,
  state: ReserveState,
  onOpen: (GameCard) -> Unit,
  onNext: (List<Int>) -> Unit,
  onPin: (GameCard) -> Unit,
  onSagas: () -> Unit,
) {
  if (data == null) return
  item(key = "next") {
    SectionHead("Los siguientes", if (data.next.size > 1) "los ordenas tú" else null)
    if (data.next.isEmpty()) {
      Text(
        "Toca la chincheta de un juego para que entre antes que los demás. Si no fijas ninguno, se propone el que mejor encaja de Pendientes.",
        color = Palette.textMuted,
        fontSize = 13.sp,
        lineHeight = 17.5.sp,
        modifier = Modifier.padding(horizontal = 22.dp),
      )
    } else {
      NextList(data.next, onOpen, onNext)
    }
  }
  item(key = "reserve") {
    SectionHead("Pendientes y Reserva") { SortMenu(state) }
    val families = data.rest.mapNotNull { it.subgenre?.family }.groupingBy { it }.eachCount().entries.sortedByDescending { it.value }.map { it.key }
    Row(Modifier.horizontalScroll(rememberScrollState()).padding(horizontal = 20.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
      SoftChip(selected = state.filter == null, onClick = { state.filter = null }, label = { Text("Todos · ${data.rest.size}") })
      val waiting = data.rest.count { it.source == "pendientes" }
      val counts = mapOf(WAITING to waiting, RESERVE to data.rest.size - waiting)
      (counts.filterValues { it > 0 }.keys + ONLY_SHORT + families).forEach { f ->
        SoftChip(selected = state.filter == f, onClick = { state.filter = if (state.filter == f) null else f }, label = { Text(f + (counts[f]?.let { " · $it" } ?: "")) })
      }
    }
    if (data.sagas.count > 0) SagasLink(data.sagas, onSagas)
  }
  val shown = state.apply(data.rest)
  if (shown.isEmpty()) {
    item(key = "empty") {
      Text(
        if (data.rest.isEmpty()) "No queda nada por jugar. Añade juegos desde Buscar." else "Nada con ese filtro.",
        color = Palette.textMuted,
        fontSize = 13.sp,
        modifier = Modifier.padding(horizontal = 22.dp, vertical = 10.dp),
      )
    }
  }
  itemsIndexed(shown, key = { _, g -> "r${g.id}" }) { i, g ->
    val top = if (i == 0) 22.dp else 0.dp
    val bottom = if (i == shown.lastIndex) 22.dp else 0.dp
    Row(
      Modifier.padding(horizontal = 20.dp)
        .fillMaxWidth()
        .clip(RoundedCornerShape(top, top, bottom, bottom))
        .background(Palette.surface.copy(alpha = 0.88f))
        .clickable { onOpen(g) }
        .padding(start = 13.dp, end = 4.dp, top = 8.dp, bottom = 8.dp),
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.spacedBy(11.dp),
    ) {
      ReserveCard(g, Modifier.weight(1f))
      IconButton(onClick = { onPin(g) }) {
        Icon(Icons.Outlined.PushPin, contentDescription = "Poner en Los siguientes", tint = Palette.textQuiet, modifier = Modifier.size(20.dp))
      }
    }
  }
}

/** «Sagas · 3 por decidir»: abre la lista de sagas. */
@Composable
private fun SagasLink(sagas: SagaSummary, onClick: () -> Unit) {
  Row(
    Modifier.padding(horizontal = 14.dp, vertical = 4.dp).clip(RoundedCornerShape(10.dp)).clickable(onClick = onClick).padding(horizontal = 8.dp, vertical = 6.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(6.dp),
  ) {
    Text("Orden de las sagas", color = Palette.text, fontWeight = FontWeight.Medium, fontSize = 13.sp)
    if (sagas.undecided > 0) Text("${sagas.undecided} por decidir", color = Palette.warning, fontSize = 13.sp)
    Icon(Icons.AutoMirrored.Outlined.KeyboardArrowRight, contentDescription = null, tint = Palette.textMuted, modifier = Modifier.size(18.dp))
  }
}

@Composable
private fun SortMenu(state: ReserveState) {
  var open by remember { mutableStateOf(false) }
  Box {
    Row(
      Modifier.clip(RoundedCornerShape(10.dp)).clickable { open = true }.padding(start = 8.dp, top = 6.dp, bottom = 6.dp),
      verticalAlignment = Alignment.CenterVertically,
    ) {
      Text(reserveSorts.first { it.first == state.sort }.second, color = Palette.text, fontSize = 13.sp)
      Icon(Icons.Outlined.KeyboardArrowDown, contentDescription = "Cambiar el orden", tint = Palette.textMuted, modifier = Modifier.size(20.dp))
    }
    DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
      reserveSorts.forEach { (key, label) ->
        DropdownMenuItem(
          text = { Text(label, fontWeight = if (key == state.sort) FontWeight.Bold else null) },
          onClick = {
            state.sort = key
            open = false
          },
        )
      }
    }
  }
}

/** Carátula, nombre, subgénero, horas y lo que le impide entrar. */
@Composable
private fun ReserveCard(g: GameCard, modifier: Modifier) {
  Row(modifier, verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(11.dp)) {
    Cover(g.coverUrl, g.name, Modifier.width(42.dp).height(56.dp), corner = 8.dp, showName = false)
    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
      Text(g.name, fontWeight = FontWeight.Medium, fontSize = 14.5.sp, lineHeight = 17.5.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
      GameFacts(g)
      // Si espera a otro de su saga, el aviso ya dice a cuál
      g.saga?.takeIf { g.block == null || g.block == "repeated" }?.let { Text((if (it.number == 1) "Primero de ${it.name}" else "Siguiente de ${it.name}, ${it.number} de ${it.total}"), color = Palette.good, fontSize = 12.sp, lineHeight = 15.sp) }
      g.blockText?.let { Text(it, color = Palette.warning, fontSize = 12.sp, lineHeight = 15.sp) }
    }
  }
}

/** «JRPG · 45 h · ya llevas 6 h», con el subgénero de su color. */
@Composable
internal fun GameFacts(g: GameCard) {
  Text(
    buildAnnotatedString {
      g.subgenre?.let { withStyle(SpanStyle(color = g.color, fontWeight = FontWeight.Medium)) { append(it.label) } }
      val rest =
        listOfNotNull(
          g.remainingHours?.let { fmtHours(it) },
          g.hoursPlayed?.takeIf { it >= 1 }?.let { "ya llevas ${fmtHours(it)}" },
          "wishlist".takeIf { g.source == "wishlist" },
          "Reserva".takeIf { g.source == "reserva" },
        )
      if (g.subgenre != null && rest.isNotEmpty()) append(" · ")
      append(rest.joinToString(" · "))
    },
    color = Palette.textMuted,
    fontSize = 12.5.sp,
    lineHeight = 16.sp,
  )
}

/** «Los siguientes»: se ordenan arrastrando el asa y la chincheta los devuelve a la lista. */
@Composable
private fun NextList(games: List<GameCard>, onOpen: (GameCard) -> Unit, onChange: (List<Int>) -> Unit) {
  var order by remember(games) { mutableStateOf(games) }
  var dragged by remember(games) { mutableStateOf<Int?>(null) }
  var offset by remember(games) { mutableFloatStateOf(0f) }
  val heights = remember { mutableStateMapOf<Int, Int>() }
  Column(
    Modifier.padding(horizontal = 20.dp).fillMaxWidth().clip(RoundedCornerShape(22.dp)).background(Palette.surface.copy(alpha = 0.88f)).padding(vertical = 5.dp)
  ) {
    order.forEachIndexed { i, g ->
      key(g.id) {
        val moving = dragged == g.id
        Row(
          Modifier.zIndex(if (moving) 1f else 0f)
            .graphicsLayer { translationY = if (moving) offset else 0f }
            .fillMaxWidth()
            .onSizeChanged { heights[g.id] = it.height }
            .background(if (moving) Palette.surfaceHigh else androidx.compose.ui.graphics.Color.Transparent)
            .clickable { onOpen(g) }
            .padding(start = 13.dp, top = 8.dp, bottom = 8.dp, end = 2.dp),
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(4.dp),
        ) {
          Text("${i + 1}", color = Palette.accent, fontWeight = FontWeight.Bold, fontSize = 16.sp, modifier = Modifier.width(18.dp))
          ReserveCard(g, Modifier.weight(1f))
          IconButton(onClick = { onChange(order.filter { it.id != g.id }.map { it.id }) }, modifier = Modifier.size(38.dp)) {
            Icon(Icons.Filled.PushPin, contentDescription = "Quitar de Los siguientes", tint = Palette.accent, modifier = Modifier.size(20.dp))
          }
          if (games.size > 1) {
            Box(
              Modifier.size(width = 40.dp, height = 48.dp).pointerInput(games, g.id) {
                detectDragGestures(
                  onDragStart = {
                    dragged = g.id
                    offset = 0f
                  },
                  onDragEnd = {
                    dragged = null
                    offset = 0f
                    val ids = order.map { it.id }
                    if (ids != games.map { it.id }) onChange(ids)
                  },
                  onDragCancel = {
                    dragged = null
                    offset = 0f
                    order = games
                  },
                ) { change, amount ->
                  change.consume()
                  offset += amount.y
                  // Al pasar de la mitad del vecino, se cambian de sitio
                  val at = order.indexOfFirst { it.id == g.id }
                  val step = if (offset > 0) 1 else -1
                  val other = order.getOrNull(at + step)
                  val h = other?.let { heights[it.id] } ?: 0
                  if (other != null && h > 0 && kotlin.math.abs(offset) > h / 2) {
                    order = order.toMutableList().apply { add(at + step, removeAt(at)) }
                    offset -= step * h
                  }
                }
              },
              contentAlignment = Alignment.Center,
            ) {
              Icon(Icons.Outlined.DragHandle, contentDescription = "Arrastra para ordenar", tint = Palette.textQuiet)
            }
          }
        }
      }
    }
  }
}
