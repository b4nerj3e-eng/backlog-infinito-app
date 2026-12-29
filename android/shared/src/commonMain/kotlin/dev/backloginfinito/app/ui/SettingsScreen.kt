package dev.backloginfinito.app.ui

import androidx.compose.ui.Alignment
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.clickable
import androidx.compose.foundation.border
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import dev.backloginfinito.app.data.IntegrationsBody
import dev.backloginfinito.app.data.IntegrationsOut
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import dev.backloginfinito.app.data.Api
import dev.backloginfinito.app.data.Prefs
import dev.backloginfinito.app.platform.rememberFilePicker
import dev.backloginfinito.app.platform.rememberFileSaver
import kotlinx.coroutines.launch
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/** Primera pantalla: dirección del servidor y token. */
@Composable
fun SetupScreen(prefs: Prefs, onDone: () -> Unit) {
  var url by remember { mutableStateOf(prefs.serverUrl.ifBlank { dev.backloginfinito.app.platform.suggestedServerUrl() }) }
  var token by remember { mutableStateOf(prefs.token) }
  var checking by remember { mutableStateOf(false) }
  var error by remember { mutableStateOf<String?>(null) }
  val scope = rememberCoroutineScope()

  Column(
    Modifier.fillMaxSize().background(Palette.background).statusBarsPadding().padding(24.dp),
    verticalArrangement = Arrangement.spacedBy(14.dp),
  ) {
    Text("Backlog Infinito", fontSize = 30.sp, fontWeight = FontWeight.ExtraBold, color = Palette.text)
    Text(
      "Conecta la app con tu servidor. El token es el BI_API_TOKEN del fichero .env.",
      color = Palette.textMuted,
      fontSize = 14.sp,
    )
    OutlinedTextField(
      url,
      { url = it },
      label = { Text("Dirección del servidor") },
      placeholder = { Text("https://juegos.tudominio") },
      singleLine = true,
      keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
      modifier = Modifier.fillMaxWidth(),
    )
    OutlinedTextField(
      token,
      { token = it },
      label = { Text("Token") },
      singleLine = true,
      visualTransformation = PasswordVisualTransformation(),
      modifier = Modifier.fillMaxWidth(),
    )
    error?.let { Text(it, color = Palette.warning, fontSize = 13.sp) }
    Button(
      enabled = !checking && url.length > 8 && token.isNotBlank(),
      onClick = {
        checking = true
        error = null
        scope.launch {
          val api = Api(url, token)
          try {
            if (!api.health()) {
              error = "No llego al servidor. Revisa la dirección y el proxy."
            } else {
              api.settings() // comprueba el token
              prefs.serverUrl = url
              prefs.token = token
              onDone()
            }
          } catch (e: Exception) {
            error = e.message ?: "No se pudo conectar."
          } finally {
            api.close()
            checking = false
          }
        }
      },
      modifier = Modifier.fillMaxWidth().height(50.dp),
    ) {
      Text(if (checking) "Comprobando…" else "Conectar", fontWeight = FontWeight.Bold)
    }
  }
}

@Composable
fun SettingsScreen(onDisconnect: () -> Unit) {
  val app = LocalApp.current
  val scope = rememberCoroutineScope()
  val settings = rememberLoad { app.api.settings() }
  val status = rememberLoad { app.api.metadataStatus() }
  var hours by remember { mutableStateOf("") }
  var importing by remember { mutableStateOf(false) }
  // Mientras el servidor rellena datos, refresca el progreso cada pocos segundos.
  LaunchedEffect(status.value) {
    if (status.value?.running == true) {
      kotlinx.coroutines.delay(3000)
      status.reload()
    }
  }
  LaunchedEffect(settings.value) { settings.value?.let { hours = fmtHours(it.hoursPerDay).removeSuffix(" h") } }

  fun upload(path: String, files: Map<String, Pair<String, ByteArray>>) {
    importing = true
    scope.launch {
      try {
        val report = app.api.upload(path, files)
        val parts =
          listOf(
              "games" to "juegos",
              "wishlist" to "de wishlist",
              "list_items" to "en listas",
              "lane_items" to "en carriles",
              "goals" to "objetivos",
              "created" to "nuevos",
            )
            .mapNotNull { (key, label) -> runCatching { report[key]?.jsonPrimitive?.intOrNull }.getOrNull()?.let { "$it $label" } } +
            listOfNotNull(runCatching { report["trackers"]?.jsonObject?.size }.getOrNull()?.let { "$it seguimientos de Relleno" })
        app.toast("Importado: " + parts.joinToString(", "))
        app.changed()
      } catch (e: Exception) {
        app.toast(e.message ?: "No se pudo importar.")
      } finally {
        importing = false
      }
    }
  }

  val pickCsv =
    rememberFilePicker(multiple = true, mimeTypes = listOf("text/csv", "text/comma-separated-values", "text/plain", "*/*")) { files ->
      val byField =
        files.mapNotNull { file ->
          val n = file.name.lowercase()
          when {
            "collection" in n -> "collection" to (file.name to file.bytes)
            "wishlist" in n -> "wishlist" to (file.name to file.bytes)
            "lists" in n -> "lists" to (file.name to file.bytes)
            else -> null
          }
        }.toMap()
      if (byField.isEmpty()) app.toast("No reconozco los CSV: deben llamarse como los exporta Infinite Backlog.")
      else upload("/api/import/infinite-backlog", byField)
    }
  var restoreBytes by remember { mutableStateOf<ByteArray?>(null) }
  val saveFile = rememberFileSaver { ok -> if (ok) app.toast("Copia guardada") }
  val pickBackup =
    rememberFilePicker(multiple = false, mimeTypes = listOf("application/json", "*/*")) { files ->
      restoreBytes = files.firstOrNull()?.bytes
    }
  val pickExcel =
    rememberFilePicker(
      multiple = false,
      mimeTypes = listOf("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "*/*"),
    ) { files ->
      files.firstOrNull()?.let { upload("/api/import/carriles", mapOf("file" to (it.name to it.bytes))) }
    }
  val pickPlans =
    rememberFilePicker(
      multiple = false,
      mimeTypes = listOf("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "*/*"),
    ) { files ->
      files.firstOrNull()?.let { upload("/api/import/planes", mapOf("file" to (it.name to it.bytes))) }
    }
  val pickFinished =
    rememberFilePicker(multiple = false, mimeTypes = listOf("text/csv", "application/zip", "*/*")) { files ->
      files.firstOrNull()?.let { upload("/api/import/terminados", mapOf("file" to (it.name to it.bytes))) }
    }
  val pickGoalsExcel =
    rememberFilePicker(
      multiple = false,
      mimeTypes = listOf("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "*/*"),
    ) { files ->
      files.firstOrNull()?.let { upload("/api/import/objetivos", mapOf("file" to (it.name to it.bytes))) }
    }

  Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(bottom = LocalBottomSpace.current)) {
    ScreenTitle("Ajustes")
    Card("Ritmo de juego") {
      Text("Horas al día que juegas. Se reparten entre los juegos que llevas a la vez.", color = Palette.textMuted, fontSize = 12.5.sp)
      Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedTextField(
          hours,
          { hours = it },
          singleLine = true,
          suffix = { Text("h/día") },
          keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
          modifier = Modifier.weight(1f),
        )
        Button(
          onClick = {
            val v = hours.replace(",", ".").toDoubleOrNull()
            if (v == null || v <= 0) app.toast("Escribe un número de horas.")
            else app.run { settings.set(app.api.saveSettings(hoursPerDay = v)); app.changed(); app.toast("Guardado") }
          }
        ) {
          Text("Guardar")
        }
      }
      settings.value?.let { st ->
        Text("Las fechas de los carriles se calculan con:", color = Palette.textMuted, fontSize = 12.5.sp)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
          SoftChip(
            selected = st.paceMode != "real",
            onClick = { app.run { settings.set(app.api.saveSettings(paceMode = "fixed")); app.changed() } },
            label = { Text("Estas horas") },
          )
          SoftChip(
            selected = st.paceMode == "real",
            onClick = { app.run { settings.set(app.api.saveSettings(paceMode = "real")); app.changed() } },
            label = { Text("Mi ritmo real") },
          )
        }
        Text("Juegos de los carriles que llevas a la vez:", color = Palette.textMuted, fontSize = 12.5.sp)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
          listOf(1 to "1", 2 to "2", 3 to "3", 0 to "Todos").forEach { (n, label) ->
            SoftChip(
              selected = st.parallelGames == n,
              onClick = { app.run { settings.set(app.api.saveSettings(parallelGames = n)); app.changed() } },
              label = { Text(label) },
            )
          }
        }
        Text(
          "Empiezan los marcados «Jugando ahora»; el resto de carriles espera su turno y, al terminar uno, entra el juego que mejor encaja.",
          color = Palette.textQuiet,
          fontSize = 12.sp,
        )
        Text(
          st.realHoursPerDay?.let {
            "Según tus sesiones de las últimas 4 semanas juegas ${fmtHours(it)} al día de media. Los días sin jugar cuentan, así que las fechas son realistas, pero no hay avisos ni retrasos."
          } ?: "«Mi ritmo real» usa tus sesiones apuntadas. Con menos de 3 días apuntados en las últimas 4 semanas se siguen usando las horas de arriba.",
          color = Palette.textQuiet,
          fontSize = 12.sp,
        )
      }
    }

    AppearanceCard()

    OnlineGamesCard()

    Card("Importar") {
      Text(
        "Desde Infinite Backlog: elige a la vez los tres CSV exportados. Desde el Excel: elige el fichero de carriles. Puedes repetirlo: actualiza sin duplicar.",
        color = Palette.textMuted,
        fontSize = 12.5.sp,
      )
      OutlinedButton(enabled = !importing, onClick = { pickCsv() }, modifier = Modifier.fillMaxWidth()) {
        Text("CSV de Infinite Backlog")
      }
      OutlinedButton(enabled = !importing, onClick = { pickExcel() }, modifier = Modifier.fillMaxWidth()) {
        Text("Excel de carriles")
      }
      OutlinedButton(enabled = !importing, onClick = { pickGoalsExcel() }, modifier = Modifier.fillMaxWidth()) {
        Text("Excel de objetivos (Relleno y meses de fin de tus juegos)")
      }
      OutlinedButton(enabled = !importing, onClick = { pickPlans() }, modifier = Modifier.fillMaxWidth()) {
        Text("Planes por fases (FF14 del Excel de objetivos, o Planning WoW Forever)")
      }
      OutlinedButton(enabled = !importing, onClick = { pickFinished() }, modifier = Modifier.fillMaxWidth()) {
        Text("Juegos terminados por año (CSV o .zip de Notion)")
      }
      if (importing) Text("Subiendo…", color = Palette.textMuted, fontSize = 12.5.sp)
    }

    Card("Subgéneros automáticos") {
      Text(
        "Pone subgénero, según los géneros, la desarrolladora y el año de IGDB, a los juegos que no tienen. Los terminados lo toman solos al rellenarse sus datos; aquí puedes forzarlo. Luego puedes cambiarlo a mano en la ficha.",
        color = Palette.textMuted,
        fontSize = 12.5.sp,
      )
      listOf(false to "Solo terminados", true to "Todos los que no tienen").forEach { (all, label) ->
        OutlinedButton(
          onClick = {
            app.run {
              val r = app.api.autoSubgenres(all)
              val set = (r["set"] as? kotlinx.serialization.json.JsonPrimitive)?.content ?: "0"
              val none = (r["without_data"] as? kotlinx.serialization.json.JsonPrimitive)?.content ?: "0"
              app.changed()
              app.toast("$set con subgénero nuevo" + if (none != "0") " · $none sin datos de IGDB aún" else "")
            }
          },
          modifier = Modifier.fillMaxWidth(),
        ) { Text(label) }
      }
    }

    Card("Datos de los juegos") {
      val s = status.value
      Text(
        if (s == null) "…"
        else
          listOf(
              "IGDB " + if (s.igdb) "configurado" else "sin configurar",
              "HLTB " + if (s.hltb) "activo" else "desactivado",
              "SteamGridDB " + if (s.steamgriddb) "configurado" else "sin configurar",
            )
            .joinToString(" · "),
        color = Palette.textMuted,
        fontSize = 12.5.sp,
      )
      if (s?.running == true) {
        val progress = if (s.total > 0) s.done.toFloat() / s.total else 0f
        Text(
          "Descargando ${s.done} de ${s.total}" + (s.current?.let { " · $it" } ?: ""),
          fontSize = 12.5.sp,
          maxLines = 1,
          overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis,
        )
        androidx.compose.material3.LinearProgressIndicator(progress = { progress }, modifier = Modifier.fillMaxWidth())
      } else if (s?.lastRun != null) {
        Text(
          "Última pasada: ${s.done} juegos" + if (s.failed > 0) ", ${s.failed} con fallos" else "",
          color = Palette.textMuted,
          fontSize = 12.5.sp,
        )
      }
      s?.lastError?.let { Text("Último error: $it", color = Palette.warning, fontSize = 12.sp) }
      Text(
        "El servidor rellena solo lo que falte al arrancar, tras importar y cada 6 horas.",
        color = Palette.textQuiet,
        fontSize = 12.sp,
      )
      OutlinedButton(
        enabled = s?.running != true,
        onClick = { app.run { app.api.refreshMetadata(); app.toast("Rellenando lo que falte"); status.reload() } },
        modifier = Modifier.fillMaxWidth(),
      ) {
        Text("Rellenar lo que falte")
      }
      OutlinedButton(
        enabled = s?.running != true,
        onClick = { app.run { app.api.refreshMetadata(force = true); app.toast("Volviendo a descargar todo"); status.reload() } },
        modifier = Modifier.fillMaxWidth(),
      ) {
        Text("Volver a descargar todo")
      }
    }

    Card("Copias de seguridad") {
      Text(
        "El servidor guarda solo una copia al día de la base de datos (las últimas 14, en data/backups). " +
          "Además puedes guardar una copia completa en el móvil y restaurarla cuando quieras.",
        color = Palette.textMuted,
        fontSize = 12.5.sp,
      )
      OutlinedButton(
        onClick = {
          app.run {
            val bytes = app.api.exportBackup()
            val today = todayIso()
            saveFile("backlog-infinito-$today.json", "application/json", bytes)
          }
        },
        modifier = Modifier.fillMaxWidth(),
      ) {
        Text("Exportar copia")
      }
      OutlinedButton(onClick = { pickBackup() }, modifier = Modifier.fillMaxWidth()) {
        Text("Restaurar una copia")
      }
      OutlinedButton(
        onClick = { app.run { saveFile("backlog-infinito-juegos-${todayIso()}.csv", "text/csv", app.api.exportGamesCsv()) } },
        modifier = Modifier.fillMaxWidth(),
      ) {
        Text("Exportar lista de juegos (CSV para Excel)")
      }
    }

    Card("Versión") { VersionInfo() }

    Card("Servidor") {
      Text(app.prefs.serverUrl, color = Palette.textMuted, fontSize = 12.5.sp)
      OutlinedButton(onClick = onDisconnect, modifier = Modifier.fillMaxWidth()) { Text("Cambiar servidor o token") }
    }
  }

  restoreBytes?.let { bytes ->
    androidx.compose.material3.AlertDialog(
      onDismissRequest = { restoreBytes = null },
      title = { Text("¿Restaurar esta copia?") },
      text = { Text("Se sustituye todo lo que hay ahora en el servidor por el contenido de la copia. Antes, el servidor guarda una copia de cómo está ahora.") },
      confirmButton = {
        androidx.compose.material3.TextButton(
          onClick = {
            restoreBytes = null
            app.run {
              app.api.restoreBackup(bytes)
              app.changed()
              app.toast("Copia restaurada")
            }
          }
        ) {
          Text("Restaurar")
        }
      },
      dismissButton = { androidx.compose.material3.TextButton(onClick = { restoreBytes = null }) { Text("Cancelar") } },
    )
  }
}

@Composable
private fun Card(title: String, content: @Composable () -> Unit) {
  Column(
    Modifier.padding(horizontal = 20.dp, vertical = 6.dp)
      .fillMaxWidth()
      .clip(RoundedCornerShape(22.dp))
      .background(Palette.surface)
      .padding(16.dp),
    verticalArrangement = Arrangement.spacedBy(10.dp),
  ) {
    Text(title, fontWeight = FontWeight.Bold, fontSize = 15.sp)
    content()
  }
}

private val integrationNames = listOf("ff14" to "FF14", "gw2" to "Guild Wars 2", "wow" to "WoW Forever", "wow_retail" to "WoW", "warframe" to "Warframe", "hsr" to "Star Rail", "romm" to "RoMM", "retro" to "RetroAchievements")

/** Una línea por API: "FF14: 3 actualizados", "GW2: sin configurar"... */
fun integrationSummary(out: IntegrationsOut): List<String> =
  integrationNames.mapNotNull { (key, label) ->
    val r = out.results[key] ?: return@mapNotNull null
    val configured = (r["configured"] as? JsonPrimitive)?.booleanOrNull ?: false
    val error = (r["error"] as? JsonPrimitive)?.contentOrNull
    val updated = (r["updated"] as? JsonPrimitive)?.intOrNull
    val missing = (r["missing"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }.orEmpty()
    when {
      !configured -> null
      error != null -> "$label: $error"
      else ->
        "$label: " + (if (updated == 0) "al día" else "$updated actualizados") +
          (if (missing.isNotEmpty()) " · no encontrados: ${missing.joinToString()}" else "")
    }
  }

@Composable
private fun OnlineGamesCard() {
  val app = LocalApp.current
  val data = rememberLoad { app.api.integrations() }
  var ff14 by remember { mutableStateOf("") }
  var realm by remember { mutableStateOf("") }
  var retail by remember { mutableStateOf("") }
  var warframe by remember { mutableStateOf("") }
  var wfPlatform by remember { mutableStateOf("pc") }
  var hsrUid by remember { mutableStateOf("") }
  var busy by remember { mutableStateOf(false) }
  LaunchedEffect(data.value == null) {
    data.value?.let {
      ff14 = it.ff14LodestoneId
      realm = it.wowRealm
      retail = it.wowRetailCharacters
      warframe = it.warframeName
      wfPlatform = it.warframePlatform
      hsrUid = it.hsrUid
    }
  }
  Card("Juegos online (Relleno)") {
    Text(
      "Actualiza solos los niveles y el progreso de tus seguimientos de Relleno cada 6 horas. " +
        "Las claves de Guild Wars 2 y Blizzard van en el .env del servidor.",
      color = Palette.textMuted,
      fontSize = 12.5.sp,
    )
    val d = data.value
    if (d != null) {
      Text(
        "Guild Wars 2 " + (if (d.gw2) "configurado" else "sin clave") + " · Blizzard " + if (d.blizzard) "configurado" else "sin clave",
        color = Palette.textMuted,
        fontSize = 12.5.sp,
      )
      d.storesSync?.let { st ->
        fun span(m: Int) = if (m < 60) "$m min" else "${m / 60} h" + (if (m % 60 >= 5) " ${m % 60} min" else "")
        Text(
          listOfNotNull(
              "Steam y PSN se revisan cada ${st.everyHours} h",
              st.agoMinutes?.let { "última vez hace ${span(it)}" },
              st.nextInMinutes?.let { "próxima dentro de ${span(it)}" },
            )
            .joinToString(" · ") + ". El botón de sincronizar de Relleno las revisa al momento.",
          color = Palette.textMuted,
          fontSize = 12.5.sp,
        )
      }
    }
    OutlinedTextField(ff14, { ff14 = it }, label = { Text("FF14: ID o URL de Lodestone") }, singleLine = true, modifier = Modifier.fillMaxWidth())
    Text(
      "WoW Forever no usa reinos: se buscan los personajes de tu seguimiento por nombre y apellido (p. ej. «Garrok Puñohierro»). La API solo los ve a partir de nivel 10.",
      color = Palette.textMuted,
      fontSize = 12.sp,
    )
    OutlinedTextField(
      retail,
      { retail = it },
      label = { Text("Personajes de WoW (Nombre o Nombre-Reino)") },
      placeholder = { Text("Garrok, Brannok-Zuljin") },
      modifier = Modifier.fillMaxWidth(),
    )
    OutlinedTextField(
      warframe,
      { warframe = it },
      label = { Text("Warframe: tu ID de cuenta") },
      singleLine = true,
      modifier = Modifier.fillMaxWidth(),
    )
    @OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
    androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
      listOf("pc" to "PC", "ps" to "PlayStation", "xbox" to "Xbox", "switch" to "Switch").forEach { (key, label) ->
        SoftChip(selected = wfPlatform == key, onClick = { wfPlatform = key }, label = { Text(label) })
      }
    }
    Text(
      "Warframe ya no busca por nombre: hace falta tu ID de cuenta (24 letras y cifras). En el ordenador, entra con tu cuenta en warframe.com, " +
        "pulsa F12 y ve a Almacenamiento (o Aplicación) > Cookies. Copia el valor de «user-info» y pégalo aquí. No copies las demás cookies: dan acceso a tu cuenta.",
      color = Palette.textMuted,
      fontSize = 12.sp,
    )
    val links = androidx.compose.ui.platform.LocalUriHandler.current
    TextButton(onClick = { links.openUri("https://www.warframe.com") }) { Text("Abrir warframe.com") }
    OutlinedTextField(
      hsrUid,
      { hsrUid = it.filter(Char::isDigit) },
      label = { Text("Honkai: Star Rail: tu UID") },
      singleLine = true,
      keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
      modifier = Modifier.fillMaxWidth(),
    )
    Text(
      "Son 9 cifras, abajo a la izquierda en el juego; en Europa empieza por 7. No es el ID de tu cuenta de HoYoverse ni el de HoYoLAB.",
      color = Palette.textMuted,
      fontSize = 12.sp,
    )
    Button(
      enabled = !busy,
      onClick = {
        busy = true
        app.run {
          try {
            app.api.saveIntegrations(IntegrationsBody(ff14, realm, retail, warframe, wfPlatform, hsrUid))
            val out = app.api.syncIntegrations()
            data.set(out)
            app.changed()
            app.toast(integrationSummary(out).joinToString(" · ").ifEmpty { "Guardado" })
          } finally {
            busy = false
          }
        }
      },
      modifier = Modifier.fillMaxWidth(),
    ) {
      Text(if (busy) "Sincronizando…" else "Guardar y sincronizar")
    }
    d?.let { integrationSummary(it) }?.forEach { Text(it, color = Palette.textMuted, fontSize = 12.sp) }
  }
}


@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
private fun AppearanceCard() {
  val app = LocalApp.current
  Card("Apariencia") {
    Text("Tema (todos oscuros)", color = Palette.textMuted, fontSize = 12.5.sp)
    androidx.compose.foundation.layout.FlowRow(
      horizontalArrangement = Arrangement.spacedBy(8.dp),
      verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
      themes.forEach { t ->
        val selected = Palette.theme.key == t.key
        Row(
          Modifier.clip(androidx.compose.foundation.shape.RoundedCornerShape(50))
            .background(t.surface)
            .border(if (selected) 2.dp else 1.dp, if (selected) t.accent else t.outline, androidx.compose.foundation.shape.RoundedCornerShape(50))
            .clickable {
              Palette.theme = t
              app.prefs.theme = t.key
            }
            .padding(horizontal = 12.dp, vertical = 9.dp),
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
          Row(horizontalArrangement = Arrangement.spacedBy((-4).dp)) { t.tabs.forEach { Dot(it, 13.dp) } }
          Text(t.name, fontSize = 13.sp, color = Palette.text, fontWeight = if (selected) FontWeight.Bold else FontWeight.Normal)
        }
      }
    }
    Text("Imagen de fondo", color = Palette.textMuted, fontSize = 12.5.sp)
    androidx.compose.foundation.layout.FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
      listOf("none" to "Sin imagen", "playing" to "Del juego que estás jugando", "random" to "Uno de tu colección (cambia cada día)").forEach { (key, label) ->
        SoftChip(
          selected = app.backdropMode == key,
          onClick = {
            app.backdropMode = key
            app.prefs.backdrop = key
          },
          label = { Text(label) },
        )
      }
    }
    if (app.backdropMode != "none") {
      Text("Intensidad", color = Palette.textMuted, fontSize = 12.5.sp)
      Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        listOf("soft" to "Suave", "normal" to "Normal", "vivid" to "Viva").forEach { (key, label) ->
          SoftChip(
            selected = app.backdropLevel == key,
            onClick = {
              app.backdropLevel = key
              app.prefs.backdropLevel = key
            },
            label = { Text(label) },
          )
        }
      }
    }
    Text(
      "En Carriles el fondo toma los colores del juego que tienes en marcha. La imagen sale de IGDB o SteamGridDB (la cabecera o una captura del juego) y se oscurece para que se lea todo bien.",
      color = Palette.textQuiet,
      fontSize = 12.sp,
    )
  }
}
