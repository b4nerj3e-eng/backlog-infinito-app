package dev.backloginfinito.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.LatestVersion
import dev.backloginfinito.app.data.VersionOut
import dev.backloginfinito.app.platform.installedVersion
import dev.backloginfinito.app.platform.isWeb

/** La versión que se está usando: la del móvil o, en la web, la que sirve el servidor. */
private fun installedCode(v: VersionOut): Int? = if (isWeb) v.webCode else installedVersion?.first

private fun newer(v: VersionOut?): LatestVersion? = v?.latest?.takeIf { l -> installedCode(v)?.let { it < l.code } == true }

/** El servidor (y la web) van por detrás de la última versión. */
private fun serverBehind(v: VersionOut): Boolean = v.latest != null && v.webCode != null && v.webCode < v.latest.code

/** Aviso de versión nueva, en Carriles. «Luego» lo quita hasta la siguiente. */
@Composable
fun UpdateBanner() {
  val app = LocalApp.current
  val uriHandler = LocalUriHandler.current
  val data = rememberLoad(cache = "version") { runCatching { app.api.version() }.getOrDefault(VersionOut()) }
  var skipped by remember { mutableIntStateOf(app.prefs.skippedVersion) }
  val latest = newer(data.value)?.takeIf { it.code > skipped } ?: return
  Column(
    Modifier.padding(horizontal = 20.dp, vertical = 6.dp).fillMaxWidth().clip(RoundedCornerShape(22.dp)).background(Palette.surface).padding(start = 16.dp, end = 16.dp, top = 14.dp, bottom = 4.dp),
    verticalArrangement = Arrangement.spacedBy(4.dp),
  ) {
    Text("Versión nueva: ${latest.name}", fontWeight = FontWeight.Bold, fontSize = 15.sp)
    if (latest.notes.isNotBlank()) Text(latest.notes, color = Palette.textMuted, fontSize = 13.sp, lineHeight = 17.sp, maxLines = 6)
    if (data.value?.let { serverBehind(it) } == true) {
      Text("En el servidor: ./actualizar.sh", fontSize = 13.sp)
    }
    Row {
      val url = latest.apkUrl ?: latest.pageUrl
      if (!isWeb && url != null) TextButton(onClick = { uriHandler.openUri(url) }) { Text("Descargar") }
      TextButton(onClick = { app.prefs.skippedVersion = latest.code; skipped = latest.code }) { Text("Luego", color = Palette.textMuted) }
    }
  }
}

/** Ajustes: qué versión tienes y si hay otra. */
@Composable
fun VersionInfo() {
  val app = LocalApp.current
  val uriHandler = LocalUriHandler.current
  val data = rememberLoad(cache = "version") { app.api.version() }
  val v = data.value
  val mine = if (isWeb) v?.webCode?.let { "0.1.$it" } else installedVersion?.second
  val latest = newer(v)
  Text(
    when {
      mine == null -> "Versión desconocida"
      latest != null -> "Tienes la $mine y ya está la ${latest.name}."
      v?.latest != null -> "Tienes la $mine, la última."
      else -> "Tienes la $mine."
    },
    fontSize = 14.sp,
  )
  if (v != null && !isWeb && serverBehind(v)) Text("El servidor va por la 0.1.${v.webCode}: actualízalo con ./actualizar.sh", color = Palette.textMuted, fontSize = 12.5.sp)
  if (latest != null) {
    if (isWeb) Text("Se actualiza en el servidor con ./actualizar.sh", color = Palette.textMuted, fontSize = 12.5.sp)
    else (latest.apkUrl ?: latest.pageUrl)?.let { url -> TextButton(onClick = { uriHandler.openUri(url) }) { Text("Descargar la ${latest.name}") } }
  }
}
