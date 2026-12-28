package dev.backloginfinito.app.platform

import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import io.ktor.client.HttpClient
import io.ktor.client.HttpClientConfig
import io.ktor.client.engine.js.Js
import kotlinx.browser.document
import kotlinx.browser.localStorage
import kotlinx.browser.sessionStorage
import kotlinx.browser.window
import org.khronos.webgl.ArrayBuffer
import org.khronos.webgl.Int8Array
import org.khronos.webgl.get
import org.khronos.webgl.set
import org.w3c.dom.HTMLAnchorElement
import org.w3c.dom.HTMLInputElement
import org.w3c.dom.url.URL
import org.w3c.files.Blob
import org.w3c.files.BlobPropertyBag
import org.w3c.files.FileReader
import org.w3c.files.get

private object BrowserStore : KeyValueStore {
  override fun get(key: String): String? = localStorage.getItem("bi_$key")

  override fun set(key: String, value: String) = localStorage.setItem("bi_$key", value)
}

actual fun keyValueStore(): KeyValueStore = BrowserStore

actual fun createHttpClient(block: HttpClientConfig<*>.() -> Unit): HttpClient = HttpClient(Js) { block() }

actual val isWeb: Boolean = true

actual val installedVersion: Pair<Int, String>? = null

private fun jsLocalToday(): String =
  js("(function(){var d=new Date();return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')})()")

actual fun localToday(): String = jsLocalToday()

/** La web la sirve el propio servidor en .../web/, así que el servidor es lo de antes. */
actual fun suggestedServerUrl(): String {
  val href = window.location.href.substringBefore("?").substringBefore("#")
  val base = if ("/web" in href) href.substringBeforeLast("/web") else href.trimEnd('/')
  return base.trimEnd('/')
}

actual var savedPlace: String?
  get() = sessionStorage.getItem("bi_place")
  set(value) = if (value == null) sessionStorage.removeItem("bi_place") else sessionStorage.setItem("bi_place", value)

@Composable actual fun PlatformBackHandler(enabled: Boolean, onBack: () -> Unit) {}

private fun historyDepth(): Int = js("(typeof history.state === 'number' ? history.state : 0)")

private fun pushHistory(depth: Int): Unit = js("history.pushState(depth, '')")

/** Entradas que hemos metido en el historial del navegador y cuántos «atrás» provocados por la app hay que ignorar. */
private object WebHistory {
  // Cada entrada guarda su profundidad: al recargar, las que ya había siguen valiendo
  var pushed = historyDepth()
  var ignore = 0
  var onBack: () -> Unit = {}
  var listening = false
}

@Composable
actual fun BrowserHistorySync(depth: Int, onBack: () -> Unit) {
  WebHistory.onBack = onBack
  androidx.compose.runtime.DisposableEffect(Unit) {
    if (!WebHistory.listening) {
      WebHistory.listening = true
      window.addEventListener("popstate", {
        if (WebHistory.ignore > 0) {
          WebHistory.ignore--
        } else if (WebHistory.pushed > 0) {
          WebHistory.pushed--
          WebHistory.onBack()
        }
      })
    }
    onDispose {}
  }
  androidx.compose.runtime.LaunchedEffect(depth) {
    when {
      depth > WebHistory.pushed -> repeat(depth - WebHistory.pushed) {
        WebHistory.pushed++
        pushHistory(WebHistory.pushed)
      }
      depth < WebHistory.pushed -> {
        // Se volvió atrás con los botones de la app: se quitan del historial las entradas que sobran.
        val extra = WebHistory.pushed - depth
        WebHistory.pushed = depth
        WebHistory.ignore += 1
        window.history.go(-extra)
      }
    }
  }
}

private fun ArrayBuffer.toByteArray(): ByteArray {
  val view = Int8Array(this)
  return ByteArray(view.length) { view[it] }
}

@Composable
actual fun rememberFilePicker(multiple: Boolean, mimeTypes: List<String>, onPicked: (List<PickedFile>) -> Unit): () -> Unit =
  remember(multiple, mimeTypes) {
    {
      val input = document.createElement("input") as HTMLInputElement
      input.type = "file"
      input.multiple = multiple
      val accept = mimeTypes.filter { it != "*/*" }
      if (accept.isNotEmpty()) input.accept = accept.joinToString(",")
      input.onchange = {
        val files = input.files
        val count = files?.length ?: 0
        val out = mutableListOf<PickedFile>()
        var pending = count
        for (i in 0 until count) {
          val file = files!![i] ?: continue
          val reader = FileReader()
          reader.onload = {
            val buffer = reader.result as ArrayBuffer
            out.add(PickedFile(file.name, buffer.toByteArray()))
            pending--
            if (pending == 0) onPicked(out.toList())
          }
          reader.readAsArrayBuffer(file)
        }
      }
      input.click()
    }
  }

@Composable
actual fun rememberFileSaver(onSaved: (Boolean) -> Unit): (String, String, ByteArray) -> Unit =
  remember {
    { name, mime, bytes ->
      val array = Int8Array(bytes.size)
      for (i in bytes.indices) array[i] = bytes[i]
      val parts = JsArray<JsAny?>()
      parts[0] = array
      val blob = Blob(parts, BlobPropertyBag(type = mime))
      val url = URL.createObjectURL(blob)
      val a = document.createElement("a") as HTMLAnchorElement
      a.href = url
      a.download = name
      a.click()
      URL.revokeObjectURL(url)
      onSaved(true)
    }
  }
