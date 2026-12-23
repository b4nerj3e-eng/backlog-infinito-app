package dev.backloginfinito.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil3.compose.AsyncImage
import dev.backloginfinito.app.data.DiscoverItem
import dev.backloginfinito.app.data.DiscoverSection

/** Portada del buscador cuando no se ha escrito nada. */
@Composable
fun DiscoverHome(onPick: (DiscoverItem) -> Unit) {
  val app = LocalApp.current
  val data = rememberLoad(cache = "discover") { app.api.discover() }
  val out = data.value
  when {
    out == null && data.errorMessage != null -> ErrorBox(data.errorMessage!!, onRetry = { data.reload() })
    out == null -> Text("Cargando novedades…", color = Palette.textMuted, modifier = Modifier.padding(20.dp))
    out.sections.isEmpty() ->
      Text(
        if (out.igdb) "Nada que enseñar todavía." else "Configura IGDB en el servidor para ver novedades y próximos lanzamientos.",
        color = Palette.textMuted,
        modifier = Modifier.padding(20.dp),
      )
    else ->
      LazyColumn(contentPadding = PaddingValues(bottom = LocalBottomSpace.current), verticalArrangement = Arrangement.spacedBy(22.dp)) {
        items(out.sections, key = { it.key }) { s -> DiscoverRow(s, onPick) }
      }
  }
}

@Composable
private fun DiscoverRow(section: DiscoverSection, onPick: (DiscoverItem) -> Unit) {
  Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
    Column(Modifier.padding(horizontal = 20.dp)) {
      Text(section.title, fontWeight = FontWeight.Bold, fontSize = 17.sp, color = Palette.text)
      section.subtitle?.let { Text(it, color = Color(0xFFD0D3D9), fontSize = 12.sp) }
    }
    LazyRow(contentPadding = PaddingValues(horizontal = 20.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
      items(section.items, key = { it.igdbId }) { item ->
        if (section.style == "hero") HeroCard(item) { onPick(item) } else CoverCard(item, showDate = section.style == "dates") { onPick(item) }
      }
    }
  }
}

@Composable
private fun HeroCard(item: DiscoverItem, onClick: () -> Unit) {
  Box(Modifier.width(300.dp).height(168.dp).clip(RoundedCornerShape(22.dp)).background(colorFor(item.name).copy(alpha = 0.5f)).clickable(onClick = onClick)) {
    AsyncImage(item.backgroundUrl, null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
    Box(
      Modifier.fillMaxSize().background(
        Brush.verticalGradient(0.35f to Color.Transparent, 1f to Palette.background.copy(alpha = 0.95f))
      )
    )
    Row(
      Modifier.align(Alignment.BottomStart).padding(12.dp),
      horizontalArrangement = Arrangement.spacedBy(10.dp),
      verticalAlignment = Alignment.Bottom,
    ) {
      Cover(item.coverUrl, item.name, Modifier.width(46.dp).height(62.dp), corner = 6.dp, showName = false)
      Column {
        Text(item.name, fontWeight = FontWeight.Bold, fontSize = 16.sp, color = Color.White, maxLines = 2, overflow = TextOverflow.Ellipsis)
        Text(
          listOfNotNull(item.releaseDate?.let { fmtDate(it) }, item.platforms.take(3).joinToString(" · ").ifBlank { null }).joinToString(" · "),
          color = Color.White.copy(alpha = 0.8f),
          fontSize = 12.sp,
          maxLines = 1,
          overflow = TextOverflow.Ellipsis,
        )
      }
    }
    StateBadge(item, Modifier.align(Alignment.TopEnd).padding(10.dp))
  }
}

@Composable
private fun CoverCard(item: DiscoverItem, showDate: Boolean, onClick: () -> Unit) {
  Column(Modifier.width(112.dp).clickable(onClick = onClick), verticalArrangement = Arrangement.spacedBy(6.dp)) {
    Box {
      Cover(item.coverUrl, item.name, Modifier.fillMaxWidth().height(150.dp), corner = 10.dp)
      item.cut?.takeIf { it > 0 }?.let {
        Text(
          "-$it %",
          color = Color.Black,
          fontWeight = FontWeight.Bold,
          fontSize = 12.sp,
          modifier =
            Modifier.align(Alignment.TopStart).padding(6.dp).clip(RoundedCornerShape(50))
              .background(if (item.atLow) Palette.good else Palette.warning).padding(horizontal = 6.dp, vertical = 2.dp),
        )
      }
      StateBadge(item, Modifier.align(Alignment.TopEnd).padding(6.dp))
    }
    Text(item.name, fontSize = 13.sp, lineHeight = 16.sp, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis, color = Palette.text)
    val sub =
      when {
        item.price != null -> priceText(item.price, item.currency) + if (item.atLow) " · mínimo" else ""
        showDate || item.releaseDate != null && item.releaseDate > todayIso() -> item.releaseDate?.let { fmtDate(it) }
        item.hltbMain != null -> "HLTB ${fmtHours(item.hltbMain)}"
        else -> year(item.releaseDate).ifBlank { null }
      }
    sub?.let { Text(it, fontSize = 12.5.sp, lineHeight = 15.sp, color = if (item.atLow) Palette.good else Color(0xFFD0D3D9), maxLines = 1) }
  }
}

@Composable
private fun StateBadge(item: DiscoverItem, modifier: Modifier) {
  val label =
    when {
      item.inCollection -> "Lo tienes"
      item.wishlist && item.cut == null -> "Wishlist"
      else -> return
    }
  Text(
    label,
    color = Color.White,
    fontSize = 10.5.sp,
    fontWeight = FontWeight.SemiBold,
    modifier = modifier.clip(RoundedCornerShape(50)).background(Color.Black.copy(alpha = 0.6f)).padding(horizontal = 6.dp, vertical = 2.dp),
  )
}

private fun priceText(price: Double, currency: String?): String {
  val cents = kotlin.math.round(price * 100).toLong()
  val txt = "${cents / 100},${(cents % 100).toString().padStart(2, '0')}"
  return if (currency == null || currency == "EUR") "$txt €" else "$txt $currency"
}
