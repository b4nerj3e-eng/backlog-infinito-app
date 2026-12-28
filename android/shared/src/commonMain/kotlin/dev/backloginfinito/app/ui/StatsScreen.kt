package dev.backloginfinito.app.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import dev.backloginfinito.app.data.GameFilter
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.MonthStat
import dev.backloginfinito.app.data.StatsOut

private val monthNames = listOf("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")

private fun monthLabel(m: String): String {
  val (y, mm) = m.split("-").let { it[0] to it.getOrNull(1)?.toIntOrNull() }
  return "${monthNames.getOrElse((mm ?: 1) - 1) { "" }} ${y.takeLast(2)}"
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun StatsScreen() {
  val app = LocalApp.current
  val data = rememberLoad(cache = "stats") { app.api.stats() }
  PullToRefreshBox(isRefreshing = false, onRefresh = { data.reload() }) {
    LazyColumn(contentPadding = PaddingValues(bottom = LocalBottomSpace.current)) {
      item {
        ScreenTitle(
          "Estadísticas",
          subtitle = data.value?.let { "${it.totals.collection} juegos en tu colección" },
          trailing = {
            RoundButton(androidx.compose.material.icons.Icons.Outlined.Settings, "Ajustes", { app.tab = SETTINGS_TAB })
          },
        )
      }
      val s = data.value
      when {
        s != null -> statsContent(s) { app.openFilter(it) }
        data.errorMessage != null -> item { ErrorBox(data.errorMessage!!, onRetry = { data.reload() }) }
        else -> item { Loading() }
      }
    }
  }
}

private fun androidx.compose.foundation.lazy.LazyListScope.statsContent(s: StatsOut, open: (GameFilter) -> Unit) {
  item { Totals(s) }
  item { ReleasesCard() }
  item { SessionsStatsCard() }
  item { MonthCard() }
  item { YearsCard() }
  item { TrophySummaryCard() }
  item { FinishDatesCard() }
  item { StoreProposalsCard() }
  item { ReservaReviewCard() }
  if (s.evolution.any { it.backlog > 0 }) {
    item {
      StatCard("Evolución del backlog", "Pendientes al final de cada mes (línea) y terminados ese mes (barras; tócalas para verlos)") {
        EvolutionChart(s.evolution) { p ->
          open(GameFilter(title = "Terminados en ${monthLabel(p.month)}", view = "done", month = p.month))
        }
      }
    }
  }
  if (s.bySubgenre.isNotEmpty()) {
    item {
      StatCard("Por subgénero", "Pendientes y horas que te quedan") {
        val max = s.bySubgenre.maxOf { it.pending }.coerceAtLeast(1)
        s.bySubgenre.filter { it.pending > 0 }.forEach { r ->
          BarRow(
            label = r.label,
            value = r.pending.toFloat() / max,
            color = chipColor(r.label),
            trailing = "${r.pending} · ${fmtThousands(r.hoursLeft)} h",
            onClick = r.id?.let { id -> { open(GameFilter(title = "${r.label} · pendientes", view = "pending", subgenreId = id)) } },
          )
        }
      }
    }
  }
  if (s.byYear.isNotEmpty()) {
    item {
      StatCard("Terminados por año", null) {
        val max = s.byYear.maxOf { it.finished }.coerceAtLeast(1)
        s.byYear.forEach { y ->
          BarRow(
            label = y.year.toString(),
            value = y.finished.toFloat() / max,
            color = Palette.good,
            trailing = "${y.finished}" + if (y.hours > 0) " · ${fmtThousands(y.hours)} h" else "",
            onClick = { open(GameFilter(title = "Terminados en ${y.year}", view = "done", year = y.year)) },
          )
        }
      }
    }
  }
  if (s.byPlatform.isNotEmpty()) {
    item {
      StatCard("Dónde juegas", null) {
        val max = s.byPlatform.maxOf { it.games }.coerceAtLeast(1)
        s.byPlatform.forEach { p ->
          BarRow(
            label = p.name,
            value = p.games.toFloat() / max,
            color = chipColor(p.name),
            trailing = "${p.games}",
            onClick = { open(GameFilter(title = "Juegas en ${p.name}", view = "all", playedOn = p.name)) },
          )
        }
        androidx.compose.material3.TextButton(onClick = {
          open(GameFilter(title = "Plataforma que no cuadra con IGDB", view = "all", platformMismatch = true))
        }) { Text("Revisar plataformas que no cuadran con IGDB") }
      }
    }
  }
  if (s.durations.isNotEmpty()) {
    item {
      StatCard("Duraciones por completar", "Juegos por jugar que no tienen la de HowLongToBeat") {
        val max = s.durations.maxOf { it.games }.coerceAtLeast(1)
        s.durations.forEach { d ->
          BarRow(
            label = d.label,
            value = d.games.toFloat() / max,
            color = if (d.key == "none") Palette.warning else Palette.pick,
            trailing = "${d.games}",
            onClick = { open(GameFilter(title = d.label, view = "all", duration = d.key)) },
          )
        }
        Text("Abre un juego y toca sus horas para ponerle la duración a mano.", color = Palette.textMuted, fontSize = 12.5.sp)
      }
    }
  }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Totals(s: StatsOut) {
  val t = s.totals
  FlowRow(
    Modifier.padding(horizontal = 20.dp, vertical = 6.dp).fillMaxWidth(),
    horizontalArrangement = Arrangement.spacedBy(8.dp),
    verticalArrangement = Arrangement.spacedBy(8.dp),
    maxItemsInEachRow = 2,
  ) {
    val app = LocalApp.current
    // Las que tienen vista abren la lista de esos juegos en Colección.
    val cells =
      listOf(
        Triple("Pendientes", t.pending.toString(), "pending"),
        Triple("Jugando", t.playing.toString(), "playing"),
        Triple("Terminados", t.finished.toString(), "done"),
        Triple("Pausados", t.paused.toString(), "paused"),
        Triple("Horas que quedan", "${fmtThousands(t.hoursLeft)} h", null),
        Triple("Horas jugadas", "${fmtThousands(t.hoursPlayed)} h", null),
        Triple("Wishlist", t.wishlist.toString(), "wishlist"),
        Triple("Todo", t.collection.toString(), "all"),
      )
    cells.forEachIndexed { i, (label, value, view) ->
      val color = Palette.tabColor(i % Palette.theme.tabs.size)
      Column(
        Modifier.weight(1f)
          .clip(RoundedCornerShape(20.dp))
          .background(Palette.surface)
          .background(tintBrush(color))
          .then(if (view != null) Modifier.clickable { app.openCollection(view) } else Modifier)
          .padding(horizontal = 16.dp, vertical = 13.dp)
      ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
          Text(label, color = Color(0xFFD0D3D9), fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
          if (view != null) Text("›", color = Palette.textMuted, fontSize = 14.sp)
        }
        Text(value, fontSize = 24.sp, fontWeight = FontWeight.Bold, maxLines = 1)
      }
    }
  }
}

@Composable
internal fun StatCard(title: String, subtitle: String?, content: @Composable () -> Unit) {
  Column(
    Modifier.padding(horizontal = 20.dp, vertical = 6.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(22.dp))
      .background(Palette.surface)
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(8.dp),
  ) {
    Text(title, style = MaterialTheme.typography.titleMedium)
    subtitle?.let { Text(it, color = Palette.textMuted, fontSize = 13.sp, lineHeight = 17.sp) }
    content()
  }
}

@Composable
internal fun BarRow(label: String, value: Float, color: Color, trailing: String, onClick: (() -> Unit)? = null) {
  Column(
    Modifier.clip(RoundedCornerShape(6.dp)).then(if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier).padding(vertical = 2.dp),
    verticalArrangement = Arrangement.spacedBy(3.dp),
  ) {
    Row(verticalAlignment = Alignment.CenterVertically) {
      Text(label, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
      Text(trailing, fontSize = 14.sp, fontWeight = FontWeight.Bold, color = Palette.textMuted, maxLines = 1, softWrap = false)
      if (onClick != null) Text("  ›", color = Palette.textMuted, fontSize = 13.sp)
    }
    ProgressLine(value, color)
  }
}

@Composable
private fun EvolutionChart(points: List<MonthStat>, onMonth: (MonthStat) -> Unit = {}) {
  val maxBacklog = points.maxOf { it.backlog }.coerceAtLeast(1)
  val maxFinished = points.maxOf { it.finished }.coerceAtLeast(1)
  val line = Palette.accent
  val bars = Palette.good.copy(alpha = 0.55f)
  val grid = Palette.outline
  Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
    Row {
      Text("máx. ${maxBacklog} pendientes", color = line, fontSize = 11.5.sp, modifier = Modifier.weight(1f))
      Text("máx. ${maxFinished} terminados en un mes", color = Palette.good, fontSize = 11.5.sp)
    }
    // Tocar una columna abre los terminados de ese mes
    Canvas(
      Modifier.fillMaxWidth().height(150.dp).pointerInput(points) {
        detectTapGestures { pos ->
          val i = (pos.x / (size.width.toFloat() / points.size)).toInt().coerceIn(0, points.lastIndex)
          points[i].takeIf { it.finished > 0 }?.let(onMonth)
        }
      }
    ) {
      val n = points.size
      val step = size.width / n
      for (i in 0..3) {
        val y = size.height * i / 3f
        drawLine(grid, Offset(0f, y), Offset(size.width, y), strokeWidth = 1f)
      }
      points.forEachIndexed { i, p ->
        if (p.finished > 0) {
          val h = size.height * 0.45f * p.finished / maxFinished
          drawRect(bars, topLeft = Offset(i * step + step * 0.2f, size.height - h), size = androidx.compose.ui.geometry.Size(step * 0.6f, h))
        }
      }
      val path = Path()
      points.forEachIndexed { i, p ->
        val x = i * step + step / 2
        val y = size.height - size.height * 0.95f * p.backlog / maxBacklog
        if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
      }
      drawPath(path, line, style = Stroke(width = 5f))
    }
    Row {
      Text(monthLabel(points.first().month), color = Palette.textQuiet, fontSize = 11.sp, modifier = Modifier.weight(1f))
      Text(
        "ahora: ${points.last().backlog} pendientes",
        color = Palette.textMuted,
        fontSize = 11.sp,
        modifier = Modifier.width(150.dp),
        maxLines = 1,
      )
      Text(monthLabel(points.last().month), color = Palette.textQuiet, fontSize = 11.sp)
    }
  }
}
