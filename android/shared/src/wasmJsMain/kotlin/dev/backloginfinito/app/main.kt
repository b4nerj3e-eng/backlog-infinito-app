package dev.backloginfinito.app

import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.window.ComposeViewport
import dev.backloginfinito.app.ui.BacklogApp
import kotlinx.browser.document

@OptIn(ExperimentalComposeUiApi::class)
fun main() {
  document.getElementById("cargando")?.remove()
  ComposeViewport(document.body!!) { BacklogApp() }
}
