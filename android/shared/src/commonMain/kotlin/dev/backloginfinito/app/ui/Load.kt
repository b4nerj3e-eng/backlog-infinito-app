package dev.backloginfinito.app.ui

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.MutableState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue

/** Estado de una carga desde el servidor. */
class Loaded<T>(
  private val state: MutableState<T?>,
  private val error: MutableState<String?>,
  private val store: (T) -> Unit,
  private val bump: () -> Unit,
) {
  val value: T?
    get() = state.value

  val errorMessage: String?
    get() = error.value

  /** Sustituye el valor sin volver a pedirlo (cuando una acción ya devuelve el dato nuevo). */
  fun set(newValue: T) {
    state.value = newValue
    error.value = null
    store(newValue)
  }

  fun reload() = bump()
}

/** Lo último que devolvió el servidor, para pintar cada pantalla al instante mientras se vuelve a pedir. */
class LoadCache {
  private val values = LinkedHashMap<List<Any?>, Any?>()

  operator fun get(key: List<Any?>): Any? = values[key]

  operator fun contains(key: List<Any?>) = key in values

  operator fun set(key: List<Any?>, value: Any?) {
    values.remove(key)
    values[key] = value
    if (values.size > 80) values.remove(values.keys.first())
  }
}

/**
 * Carga del servidor. Con [cache] se enseña primero lo último que llegó con ese nombre y esas claves,
 * y se cambia solo cuando llega lo nuevo. El mismo nombre tiene que pedir siempre lo mismo.
 */
@Composable
fun <T> rememberLoad(vararg keys: Any?, cache: String? = null, loader: suspend () -> T): Loaded<T> {
  val app = LocalApp.current
  val key = cache?.let { listOf(it, *keys) }
  @Suppress("UNCHECKED_CAST")
  val state = remember(*keys) { mutableStateOf(key?.let { app.cache[it] } as T?) }
  val error = remember(*keys) { mutableStateOf<String?>(null) }
  var tick by remember { mutableIntStateOf(0) }
  val store: (T) -> Unit = { if (key != null) app.cache[key] = it }
  LaunchedEffect(*keys, tick, app.version) {
    error.value = null
    try {
      val fresh = loader()
      state.value = fresh
      store(fresh)
    } catch (e: Exception) {
      if (e is kotlinx.coroutines.CancellationException) throw e
      error.value = dev.backloginfinito.app.data.friendlyError(e)
      if (key != null && state.value != null) app.staleNotice()
    }
  }
  return remember(state, error) { Loaded(state, error, store) { tick++ } }
}
