package dev.backloginfinito.app.platform

import android.annotation.SuppressLint
import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.platform.LocalContext
import io.ktor.client.HttpClient
import io.ktor.client.HttpClientConfig
import io.ktor.client.engine.okhttp.OkHttp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Se rellena desde MainActivity antes de mostrar nada. */
@SuppressLint("StaticFieldLeak")
object AndroidPlatform {
  lateinit var context: Context
}

private class SharedPrefsStore(context: Context) : KeyValueStore {
  private val prefs = context.getSharedPreferences("backlog_infinito", Context.MODE_PRIVATE)

  override fun get(key: String): String? = prefs.getString(key, null)

  override fun set(key: String, value: String) {
    prefs.edit().putString(key, value).apply()
  }
}

actual fun keyValueStore(): KeyValueStore = SharedPrefsStore(AndroidPlatform.context.applicationContext)

actual fun createHttpClient(block: HttpClientConfig<*>.() -> Unit): HttpClient = HttpClient(OkHttp) { block() }

actual val isWeb: Boolean = false

actual val installedVersion: Pair<Int, String>? by lazy {
  runCatching {
      val info = AndroidPlatform.context.run { packageManager.getPackageInfo(packageName, 0) }
      @Suppress("DEPRECATION") val code = if (android.os.Build.VERSION.SDK_INT >= 28) info.longVersionCode.toInt() else info.versionCode
      code to info.versionName.orEmpty()
    }
    .getOrNull()
}

actual fun localToday(): String = java.time.LocalDate.now().toString()

actual var savedPlace: String?
  get() = null
  set(value) {}

actual fun suggestedServerUrl(): String = "https://"

@Composable
actual fun PlatformBackHandler(enabled: Boolean, onBack: () -> Unit) = BackHandler(enabled = enabled, onBack = onBack)

private fun Context.readUri(uri: Uri): PickedFile {
  val name =
    contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
      if (c.moveToFirst()) c.getString(0) else null
    } ?: uri.lastPathSegment.orEmpty()
  val bytes = contentResolver.openInputStream(uri)?.use { it.readBytes() } ?: ByteArray(0)
  return PickedFile(name, bytes)
}

@Composable
actual fun rememberFilePicker(multiple: Boolean, mimeTypes: List<String>, onPicked: (List<PickedFile>) -> Unit): () -> Unit {
  val context = LocalContext.current
  val scope = rememberCoroutineScope()
  val types = mimeTypes.ifEmpty { listOf("*/*") }.toTypedArray()
  return if (multiple) {
    val launcher =
      rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        if (uris.isNotEmpty()) scope.launch { onPicked(withContext(Dispatchers.IO) { uris.map { context.readUri(it) } }) }
      }
    remember(launcher) { { launcher.launch(types) } }
  } else {
    val launcher =
      rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) scope.launch { onPicked(listOf(withContext(Dispatchers.IO) { context.readUri(uri) })) }
      }
    remember(launcher) { { launcher.launch(types) } }
  }
}

private class PendingSave(var bytes: ByteArray? = null)

@Composable
actual fun rememberFileSaver(onSaved: (Boolean) -> Unit): (String, String, ByteArray) -> Unit {
  val context = LocalContext.current
  val scope = rememberCoroutineScope()
  val pending = remember { PendingSave() }
  // Tipo genérico: el nombre ya lleva la extensión (.json, .csv, .html) y así no se cambia.
  val launcher =
    rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("*/*")) { uri ->
      val bytes = pending.bytes
      pending.bytes = null
      if (uri == null || bytes == null) {
        onSaved(false)
        return@rememberLauncherForActivityResult
      }
      scope.launch {
        val ok =
          withContext(Dispatchers.IO) {
            runCatching { context.contentResolver.openOutputStream(uri)?.use { it.write(bytes) } != null }.getOrDefault(false)
          }
        onSaved(ok)
      }
    }
  return remember(launcher) {
    { name, _, bytes ->
      pending.bytes = bytes
      launcher.launch(name)
    }
  }
}

@androidx.compose.runtime.Composable
actual fun BrowserHistorySync(depth: Int, onBack: () -> Unit) {}
