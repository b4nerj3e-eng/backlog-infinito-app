package dev.backloginfinito.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.outlined.Casino
import androidx.compose.material.icons.outlined.Check
import androidx.compose.material.icons.outlined.ChevronRight
import androidx.compose.material.icons.outlined.HourglassEmpty
import androidx.compose.material.icons.outlined.LocalOffer
import androidx.compose.material.icons.outlined.Replay
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.MutableState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.CriterionFilter
import dev.backloginfinito.app.data.CriterionOut
import dev.backloginfinito.app.data.GameCard
import dev.backloginfinito.app.data.SuggestionsOut

/** Lo que se puede hacer con un juego propuesto. */
internal class SlotActions(
  val free: Int,
  val enter: (GameCard, Boolean) -> Unit,
  val swap: (GameCard) -> Unit,
  val pin: (GameCard) -> Unit,
  val snooze: (GameCard, Boolean) -> Unit,
)

/** Lo que se abre dentro de la hoja «Sugerir». */
internal sealed interface SuggestPage {
  /** Uno por criterio; [finished] es el juego que acabas de terminar. */
  data class Overview(val finished: String?) : SuggestPage

  data class Criterion(val key: String) : SuggestPage

  data class Why(val game: GameCard) : SuggestPage
}

private val BEST_COLOR = Color(0xFFE3CF6A)

private fun look(key: String): Pair<ImageVector, Color> =
  when (key) {
    "short" -> Icons.Outlined.HourglassEmpty to Color(0xFF7FD3E8)
    "genre" -> Icons.Outlined.Schedule to Color(0xFFF28B82)
    "resume" -> Icons.Outlined.Replay to Color(0xFF5CC8A8)
    "taste" -> Icons.Filled.Favorite to Color(0xFFE98AB0)
    "rated" -> Icons.Filled.Star to Color(0xFFE3CF6A)
    "deal" -> Icons.Outlined.LocalOffer to Color(0xFFF2A65A)
    else -> Icons.Outlined.Casino to Color(0xFFB79CFF)
  }

/** Qué juego entra en un hueco: el que mejor encaja, uno por criterio, la lista de cada criterio y el porqué de cada juego. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun SuggestSheet(
  pages: List<SuggestPage>,
  actions: SlotActions,
  onOpen: (SuggestPage) -> Unit,
  onBack: () -> Unit,
  onDismiss: () -> Unit,
) {
  val app = LocalApp.current
  val page = pages.last()
  // Desde la Reserva se abre directamente el porqué de un juego: ahí no hace falta pedirlas
  val needed = pages.first() is SuggestPage.Overview
  val data = rememberLoad(needed) { if (needed) app.api.suggestions() else SuggestionsOut() }
  // Los criterios marcados se conservan al abrir el porqué de un juego y volver
  val key = pages.filterIsInstance<SuggestPage.Criterion>().lastOrNull()?.key
  val chosen = remember(key) { mutableStateOf(listOfNotNull(key)) }
  ModalBottomSheet(
    onDismissRequest = onDismiss,
    sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
    containerColor = Palette.sheet,
  ) {
    val back = onBack.takeIf { pages.size > 1 }
    when (page) {
      is SuggestPage.Overview -> OverviewPage(page.finished, data, actions, onOpen, onDismiss)
      is SuggestPage.Criterion -> CriterionPage(chosen, data.value?.filters.orEmpty(), actions, onOpen, back)
      is SuggestPage.Why -> WhyPage(page.game, actions, back)
    }
  }
}

@Composable
private fun PageTitle(text: String, back: (() -> Unit)?) {
  Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
    if (back != null) RoundButton(Icons.AutoMirrored.Outlined.ArrowBack, "Volver", back, size = 38.dp)
    Text(text, style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
  }
}

@Composable
private fun OverviewPage(finished: String?, data: Loaded<SuggestionsOut>, actions: SlotActions, onOpen: (SuggestPage) -> Unit, onDismiss: () -> Unit) {
  val out = data.value
  LazyColumn(contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 28.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
    item {
      Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(if (finished != null) "$finished, hecho" else "¿Qué juego entra?", style = MaterialTheme.typography.titleLarge)
        Text(
          when {
            finished != null && !out?.playing.isNullOrEmpty() -> "Sigues con ${out!!.playing.joinToString(" y ")}. Esto es lo que puede entrar en el hueco:"
            out?.freesOn != null -> "Los huecos están llenos hasta hacia el ${fmtDayMonth(out.freesOn)}. Una propuesta por cada criterio:"
            else -> "Una propuesta por cada criterio, de tus Pendientes, la Reserva y la wishlist."
          },
          color = Color(0xFFD0D3D9),
          fontSize = 13.5.sp,
          lineHeight = 18.sp,
        )
      }
    }
    when {
      out != null && out.best == null && out.criteria.isEmpty() ->
        item { Text("No hay nada que proponer: no te queda nada o todo está en «Ahora no».", color = Palette.textMuted, fontSize = 14.sp) }
      out != null -> {
        out.best?.let { best -> item(key = "best") { BestCard(best, actions) { onOpen(SuggestPage.Why(best)) } } }
        item(key = "criteria") {
          Column(Modifier.clip(RoundedCornerShape(18.dp)).background(Palette.surfaceHigh.copy(alpha = 0.6f)).padding(horizontal = 13.dp, vertical = 3.dp)) {
            out.criteria.forEachIndexed { i, c ->
              if (i > 0) HorizontalDivider(color = Color.White.copy(alpha = 0.07f))
              // «Sorpréndeme» no tiene lista: enseña el juego
              CriterionRow(c) { onOpen(if (c.key == "random") SuggestPage.Why(c.game) else SuggestPage.Criterion(c.key)) }
            }
          }
        }
        if (finished != null) {
          item(key = "later") {
            TextButton(onClick = onDismiss, modifier = Modifier.fillMaxWidth()) { Text("Dejar el hueco libre por ahora") }
          }
        }
      }
      data.errorMessage != null -> item { ErrorBox(data.errorMessage!!, onRetry = { data.reload() }) }
      else -> item { Loading() }
    }
  }
}

@Composable
private fun BestCard(g: GameCard, actions: SlotActions, onWhy: () -> Unit) {
  val app = LocalApp.current
  Column(Modifier.fillMaxWidth().clip(RoundedCornerShape(18.dp)).background(BEST_COLOR.copy(alpha = 0.16f)).clickable(onClick = onWhy).padding(14.dp)) {
    Row(horizontalArrangement = Arrangement.spacedBy(13.dp)) {
      Cover(g.coverUrl, g.name, Modifier.width(78.dp).height(104.dp).clickable { app.openGame(g.id) }, corner = 10.dp)
      Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Text("El que mejor te encaja", color = BEST_COLOR, fontWeight = FontWeight.Medium, fontSize = 13.sp)
        Text(g.name, fontWeight = FontWeight.SemiBold, fontSize = 18.sp, lineHeight = 21.sp)
        GameFacts(g)
        g.why.forEach { reason ->
          Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Icon(Icons.Outlined.Check, contentDescription = null, tint = BEST_COLOR, modifier = Modifier.padding(top = 2.dp).size(14.dp))
            Text(reason.replaceFirstChar { it.uppercase() }, fontSize = 13.sp, lineHeight = 17.5.sp)
          }
        }
      }
    }
    EnterLinks(g, actions) { TextButton(onClick = onWhy, contentPadding = PaddingValues(horizontal = 8.dp)) { Text("Ver por qué") } }
  }
}

/** Con un hueco libre, meterlo; con todos llenos, dejarlo el siguiente o cambiarlo por otro. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun EnterLinks(g: GameCard, actions: SlotActions, more: @Composable () -> Unit = {}) {
  val pad = PaddingValues(horizontal = 8.dp)
  FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.End)) {
    if (actions.free > 0) {
      TextButton(onClick = { actions.enter(g, false) }, contentPadding = pad) { Text("Al hueco") }
      TextButton(onClick = { actions.enter(g, true) }, contentPadding = pad) { Text("Jugar ya") }
    } else {
      if (g.pinned != 1) TextButton(onClick = { actions.pin(g) }, contentPadding = pad) { Text("El siguiente") }
      TextButton(onClick = { actions.swap(g) }, contentPadding = pad) { Text("Cambiar por…") }
    }
    more()
  }
}

@Composable
private fun CriterionRow(c: CriterionOut, onClick: () -> Unit) {
  val (icon, color) = look(c.key)
  Row(
    Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable(onClick = onClick).padding(vertical = 8.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = Arrangement.spacedBy(11.dp),
  ) {
    Box(Modifier.size(36.dp).clip(CircleShape).background(color.copy(alpha = 0.24f)), contentAlignment = Alignment.Center) {
      Icon(icon, contentDescription = null, tint = color, modifier = Modifier.size(20.dp))
    }
    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
      Text(c.title, color = color, fontWeight = FontWeight.Medium, fontSize = 13.sp)
      Text(c.game.name, fontWeight = FontWeight.Medium, fontSize = 15.sp, lineHeight = 18.sp)
      Text(c.text, color = Color(0xFFD0D3D9), fontSize = 12.5.sp, lineHeight = 16.sp)
    }
    Cover(c.game.coverUrl, c.game.name, Modifier.width(42.dp).height(56.dp), corner = 8.dp, showName = false)
    Icon(Icons.Outlined.ChevronRight, contentDescription = null, tint = Palette.textQuiet, modifier = Modifier.size(20.dp))
  }
}

/** La lista de un criterio. Marcando más, salen los que cumplen todos. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun CriterionPage(chosen: MutableState<List<String>>, filters: List<CriterionFilter>, actions: SlotActions, onOpen: (SuggestPage) -> Unit, back: (() -> Unit)?) {
  val app = LocalApp.current
  var picked by chosen
  val data = rememberLoad(picked, cache = "suggestions") { app.api.suggestionList(picked) }
  val out = data.value
  val single = filters.firstOrNull { it.key == picked.singleOrNull() }
  LazyColumn(contentPadding = PaddingValues(start = 20.dp, end = 20.dp, bottom = 28.dp)) {
    item {
      Column(Modifier.padding(bottom = 10.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        PageTitle(single?.title ?: filters.filter { it.key in picked }.joinToString(" y ") { it.label.lowercase() }.replaceFirstChar { it.uppercase() }, back)
        Text("Marca varios para combinarlos.", color = Palette.textMuted, fontSize = 13.sp)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
          filters.forEach { f ->
            val on = f.key in picked
            // Siempre queda uno marcado
            SoftChip(selected = on, onClick = { if (!on) picked = picked + f.key else if (picked.size > 1) picked = picked - f.key }, label = { Text(f.label) })
          }
        }
      }
    }
    when {
      out != null && out.results.isEmpty() -> item { Text("Ningún juego cumple todo eso.", color = Palette.textMuted, fontSize = 14.sp) }
      out != null ->
        itemsIndexed(out.results, key = { _, g -> g.id }) { i, g ->
          Row(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable { onOpen(SuggestPage.Why(g)) }.padding(vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(11.dp),
          ) {
            Text("${i + 1}", color = Palette.accent, fontWeight = FontWeight.Bold, fontSize = 15.sp, modifier = Modifier.width(20.dp))
            Cover(g.coverUrl, g.name, Modifier.width(46.dp).height(61.dp), corner = 8.dp, showName = false)
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
              Text(g.name, fontWeight = FontWeight.Medium, fontSize = 15.sp, lineHeight = 18.sp)
              g.subgenre?.let { Text(it.label, color = g.color, fontWeight = FontWeight.Medium, fontSize = 12.5.sp) }
              g.text?.takeIf { it.isNotBlank() }?.let { Text(it, color = Color(0xFFD0D3D9), fontSize = 12.5.sp, lineHeight = 16.sp) }
              g.blockText?.let { Text(it, color = Palette.warning, fontSize = 12.sp, lineHeight = 15.sp) }
            }
            val free = actions.free > 0
            Box(
              Modifier.height(36.dp).clip(RoundedCornerShape(50)).background(Palette.glass).clickable { if (free) actions.enter(g, false) else actions.pin(g) }.padding(horizontal = 13.dp),
              contentAlignment = Alignment.Center,
            ) {
              Text(if (free) "Al hueco" else "El siguiente", fontWeight = FontWeight.Bold, fontSize = 13.sp, maxLines = 1, softWrap = false)
            }
          }
        }
      data.errorMessage != null -> item { ErrorBox(data.errorMessage!!, onRetry = { data.reload() }) }
      else -> item { Loading() }
    }
  }
}

/** Un juego de la Reserva o la wishlist, con lo que tiene a favor y en contra. */
@Composable
private fun WhyPage(g: GameCard, actions: SlotActions, back: (() -> Unit)?) {
  val app = LocalApp.current
  Column(
    Modifier.verticalScroll(rememberScrollState()).padding(start = 20.dp, end = 20.dp, bottom = 28.dp),
    verticalArrangement = Arrangement.spacedBy(12.dp),
  ) {
    if (back != null) PageTitle("Por qué este", back)
    Row(horizontalArrangement = Arrangement.spacedBy(14.dp)) {
      Cover(g.coverUrl, g.name, Modifier.width(72.dp).height(96.dp).clickable { app.openGame(g.id) }, corner = 10.dp)
      Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(g.name, style = MaterialTheme.typography.titleLarge)
        GameFacts(g)
        TextButton(onClick = { app.openGame(g.id) }, contentPadding = PaddingValues(0.dp)) { Text("Ver la ficha") }
      }
    }
    g.blockText?.let { WarningText(it, fontSize = 13.5.sp) }
    Column {
      g.factors.forEachIndexed { i, f ->
        if (i > 0) HorizontalDivider(color = Color.White.copy(alpha = 0.07f))
        Column(Modifier.padding(vertical = 9.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
          Row {
            Text(f.label, fontWeight = FontWeight.Medium, fontSize = 15.sp, modifier = Modifier.weight(1f))
            val (word, color) =
              when (f.verdict) {
                "favor" -> "A favor" to Palette.good
                "contra" -> "En contra" to Palette.warning
                else -> "Neutro" to Color(0xFFD0D3D9)
              }
            Text(word, color = color, fontWeight = FontWeight.Medium, fontSize = 13.sp)
          }
          Text(f.text, color = Color(0xFFD0D3D9), fontSize = 13.sp, lineHeight = 17.5.sp)
        }
      }
    }
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
      if (g.block == "saga") {
        PillButton("Ver la saga", null, { app.openGame(g.id) }, Modifier.weight(1f))
      } else if (actions.free > 0) {
        PillButton("Al hueco", null, { actions.enter(g, false) }, Modifier.weight(1f), color = Palette.good)
        PillButton("Jugar ya", null, { actions.enter(g, true) }, Modifier.weight(1f))
      } else {
        if (g.pinned != 1) PillButton("El siguiente", null, { actions.pin(g) }, Modifier.weight(1f), color = Palette.good)
        PillButton("Cambiar por…", null, { actions.swap(g) }, Modifier.weight(1f))
      }
    }
    val away = g.block == "snoozed"
    TextButton(onClick = { actions.snooze(g, !away) }, modifier = Modifier.fillMaxWidth()) { Text(if (away) "Volver a proponerlo" else "Ahora no") }
    Text(
      if (away) "Lo pusiste en «Ahora no»." else "Con «Ahora no» deja de proponerse durante un mes. Sigue en su sitio.",
      color = Palette.textMuted,
      fontSize = 12.5.sp,
      textAlign = TextAlign.Center,
      modifier = Modifier.fillMaxWidth(),
    )
  }
}

/** Con los huecos llenos: cuál de los seis vuelve a la Reserva. */
@Composable
internal fun SwapDialog(game: GameCard, slots: List<GameCard>, onDismiss: () -> Unit, onPick: (GameCard) -> Unit) {
  AlertDialog(
    onDismissRequest = onDismiss,
    title = { Text("¿Cuál sale de su hueco?") },
    text = {
      Column(Modifier.verticalScroll(rememberScrollState())) {
        Text("En su lugar entra ${game.name}. El que salga vuelve a su lista y no se pierde lo que llevas jugado.", color = Palette.textMuted, fontSize = 13.sp, lineHeight = 17.sp)
        slots.forEach { s ->
          Row(
            Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).clickable { onPick(s) }.padding(vertical = 7.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(11.dp),
          ) {
            Cover(s.coverUrl, s.name, Modifier.width(36.dp).height(48.dp), corner = 7.dp, showName = false)
            Column(Modifier.weight(1f)) {
              Text(s.name, fontWeight = FontWeight.Medium, fontSize = 14.5.sp, lineHeight = 17.5.sp)
              GameFacts(s)
            }
          }
        }
      }
    },
    confirmButton = {},
    dismissButton = { TextButton(onClick = onDismiss) { Text("Cancelar") } },
  )
}
