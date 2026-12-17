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
class Loaded<T>(private val state: MutableState<T?>, private val error: MutableState<String?>, private val bump: () -> Unit) {
  val value: T?
    get() = state.value

  val errorMessage: String?
    get() = error.value

  /** Sustituye el valor sin volver a pedirlo (cuando una acción ya devuelve el dato nuevo). */
  fun set(newValue: T) {
    state.value = newValue
    error.value = null
  }

  fun reload() = bump()
}

@Composable
fun <T> rememberLoad(vararg keys: Any?, loader: suspend () -> T): Loaded<T> {
  val app = LocalApp.current
  val state = remember(*keys) { mutableStateOf<T?>(null) }
  val error = remember(*keys) { mutableStateOf<String?>(null) }
  var tick by remember { mutableIntStateOf(0) }
  LaunchedEffect(*keys, tick, app.version) {
    error.value = null
    try {
      state.value = loader()
    } catch (e: Exception) {
      if (e is kotlinx.coroutines.CancellationException) throw e
      error.value = e.message ?: "No se pudo conectar con el servidor."
    }
  }
  return remember(state, error) { Loaded(state, error) { tick++ } }
}
