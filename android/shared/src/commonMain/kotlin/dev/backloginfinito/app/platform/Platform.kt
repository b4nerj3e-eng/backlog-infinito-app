package dev.backloginfinito.app.platform

import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue
import io.ktor.client.HttpClient
import io.ktor.client.HttpClientConfig

/** Lo poco que cambia entre el móvil y el navegador. */
interface KeyValueStore {
  fun get(key: String): String?

  fun set(key: String, value: String)
}

expect fun keyValueStore(): KeyValueStore

expect fun createHttpClient(block: HttpClientConfig<*>.() -> Unit): HttpClient

/** true en la versión web (navegador). */
expect val isWeb: Boolean

/** Número y nombre de la versión instalada (25, "0.1.25"). En la web null: la dice el servidor, que es quien la sirve. */
expect val installedVersion: Pair<Int, String>?

/** Hoy en la hora del aparato: "2026-12-16". */
expect fun localToday(): String

/** Dirección del servidor que se propone al configurar (en la web, la misma desde la que se abre). */
expect fun suggestedServerUrl(): String

/** En la web, dónde estabas en esta pestaña del navegador, para volver ahí al recargar. En Android no guarda nada. */
expect var savedPlace: String?

@Composable expect fun PlatformBackHandler(enabled: Boolean, onBack: () -> Unit)

/**
 * En la web, hace que el botón atrás del navegador (o del ratón) vuelva atrás dentro de la app:
 * `depth` es cuántos pasos se puede retroceder ahora mismo. En Android no hace nada.
 */
@Composable expect fun BrowserHistorySync(depth: Int, onBack: () -> Unit)

class PickedFile(val name: String, val bytes: ByteArray)

/** Devuelve una función que abre el selector de ficheros. */
@Composable
expect fun rememberFilePicker(multiple: Boolean, mimeTypes: List<String>, onPicked: (List<PickedFile>) -> Unit): () -> Unit

/** Devuelve una función que guarda bytes como fichero (diálogo en Android, descarga en la web). */
@Composable expect fun rememberFileSaver(onSaved: (Boolean) -> Unit = {}): (fileName: String, mimeType: String, bytes: ByteArray) -> Unit

/** Lo que llega desde "Compartir" (solo Android), ya convertido en texto de búsqueda. */
object SharedSearch {
  var text: String? by androidx.compose.runtime.mutableStateOf(null)
  /** Juego que hay que abrir (al tocar un aviso). */
  var openGame: Int? by androidx.compose.runtime.mutableStateOf(null)
}
