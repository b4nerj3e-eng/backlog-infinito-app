package dev.backloginfinito.app.ui

import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.clickable
import androidx.compose.foundation.hoverable
import androidx.compose.foundation.interaction.collectIsHoveredAsState
import androidx.compose.ui.Alignment
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import androidx.compose.material.icons.outlined.Settings
import dev.backloginfinito.app.platform.PlatformBackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.runtime.key
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.GridView
import androidx.compose.material.icons.outlined.Search
import androidx.compose.material.icons.outlined.BarChart
import androidx.compose.material.icons.outlined.Checklist
import androidx.compose.material.icons.outlined.ViewWeek
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.sp
import androidx.compose.ui.graphics.vector.ImageVector
import dev.backloginfinito.app.data.Api
import dev.backloginfinito.app.data.Prefs
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch

/** Lo que comparten todas las pantallas. */
class AppState(
  val api: Api,
  val prefs: Prefs,
  private val scope: CoroutineScope,
  private val snackbar: SnackbarHostState,
) {
  val stack = mutableStateListOf<Int>() // juegos abiertos encima de la pestaña
  var tab by mutableIntStateOf(0)
  /** Sube cada vez que algo cambia en el servidor, para que las pantallas recarguen. */
  var version by mutableIntStateOf(0)
  /** Imagen de fondo elegida en Ajustes > Apariencia. */
  var backdropMode by mutableStateOf(prefs.backdrop)

  fun openGame(id: Int) = stack.add(id)

  /** Listas filtradas abiertas en la pila: ids negativos (los positivos son juegos). */
  val filters = mutableMapOf<Int, dev.backloginfinito.app.data.GameFilter>()
  private var nextFilter = 0

  fun openFilter(filter: dev.backloginfinito.app.data.GameFilter) {
    nextFilter--
    filters[nextFilter] = filter
    stack.add(nextFilter)
  }

  /** Texto que el buscador debe usar al abrirse (desde Compartir o un aviso). */
  var pendingSearch by mutableStateOf<String?>(null)

  /** Vista de Colección que hay que mostrar al cambiar de pestaña (desde Resumen). */
  var collectionView by mutableStateOf<String?>(null)

  fun openCollection(view: String) {
    stack.clear()
    collectionView = view
    tab = 1
  }

  fun searchFor(text: String) {
    stack.clear()
    pendingSearch = text
    tab = 3
  }

  fun changed() {
    version++
  }

  fun toast(message: String) {
    scope.launch { snackbar.showSnackbar(message) }
  }

  /** Ejecuta una llamada al servidor mostrando el error si falla. */
  fun run(block: suspend () -> Unit) {
    scope.launch {
      try {
        block()
      } catch (e: kotlinx.coroutines.CancellationException) {
        throw e
      } catch (e: Exception) {
        toast(dev.backloginfinito.app.data.friendlyError(e))
      }
    }
  }
}

val LocalApp = staticCompositionLocalOf<AppState> { error("Sin AppState") }

/** Ajustes no tiene pestaña propia: se abre desde Resumen. */
const val SETTINGS_TAB = 5

private data class Tab(val label: String, val icon: ImageVector)

private val tabs =
  listOf(
    Tab("Carriles", Icons.Outlined.ViewWeek),
    Tab("Colección", Icons.Outlined.GridView),
    Tab("Relleno", Icons.Outlined.Checklist),
    Tab("Buscar", Icons.Outlined.Search),
    Tab("Resumen", Icons.Outlined.BarChart),
  )

@Composable
fun BacklogApp() {
  val prefs = remember { Prefs() }
  remember { Palette.theme = themes.firstOrNull { it.key == prefs.theme } ?: themes.first(); 0 }
  BacklogTheme {
    ConfigureImages()
    var configured by remember { mutableStateOf(prefs.configured) }
    var session by remember { mutableIntStateOf(0) }

    if (!configured) {
      SetupScreen(prefs) {
        configured = true
        session++
      }
      return@BacklogTheme
    }

    val snackbar = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()
    val api = remember(session) { Api(prefs.serverUrl, prefs.token) }
    ImageProxy.base = prefs.serverUrl.trim().trimEnd('/')
    DisposableEffect(api) { onDispose { api.close() } }
    val app = remember(api) { AppState(api, prefs, scope, snackbar) }

    CompositionLocalProvider(LocalApp provides app) {
      val shared = dev.backloginfinito.app.platform.SharedSearch.text
      LaunchedEffect(shared) {
        if (shared != null) {
          app.searchFor(shared)
          dev.backloginfinito.app.platform.SharedSearch.text = null
        }
      }
      val toOpen = dev.backloginfinito.app.platform.SharedSearch.openGame
      LaunchedEffect(toOpen) {
        if (toOpen != null) {
          app.stack.clear()
          app.openGame(toOpen)
          dev.backloginfinito.app.platform.SharedSearch.openGame = null
        }
      }
      PlatformBackHandler(enabled = app.stack.isNotEmpty()) { app.stack.removeAt(app.stack.lastIndex) }
      PlatformBackHandler(enabled = app.stack.isEmpty() && app.tab != 0) { app.tab = if (app.tab == SETTINGS_TAB) 4 else 0 }
      dev.backloginfinito.app.platform.BrowserHistorySync(
        depth = app.stack.size + (if (app.tab != 0) 1 else 0) + (if (app.tab == SETTINGS_TAB) 1 else 0),
      ) {
        when {
          app.stack.isNotEmpty() -> app.stack.removeAt(app.stack.lastIndex)
          app.tab != 0 -> app.tab = if (app.tab == SETTINGS_TAB) 4 else 0
        }
      }

      androidx.compose.foundation.layout.BoxWithConstraints(Modifier.fillMaxSize().background(Palette.background)) {
        Backdrop(app)
        // En pantallas anchas (web en el PC): menú lateral y contenido centrado en vez de pestañas abajo
        val wide = maxWidth >= 900.dp
        Scaffold(
          containerColor = if (app.backdropMode != "none") androidx.compose.ui.graphics.Color.Transparent else Palette.background,
          contentColor = Palette.text,
          snackbarHost = { SnackbarHost(snackbar) },
          bottomBar = {
            if (!wide && app.stack.isEmpty()) {
              NavigationBar(containerColor = Palette.surface) {
                tabs.forEachIndexed { i, tab ->
                  NavigationBarItem(
                    selected = app.tab == i || (app.tab == SETTINGS_TAB && i == 4),
                    onClick = { app.tab = i },
                    icon = { Icon(tab.icon, contentDescription = null) },
                    label = { Text(tab.label, maxLines = 1, softWrap = false, fontSize = 11.sp) },
                    colors =
                      NavigationBarItemDefaults.colors(
                        selectedIconColor = Palette.text,
                        selectedTextColor = Palette.text,
                        unselectedIconColor = Palette.textQuiet,
                        unselectedTextColor = Palette.textQuiet,
                        indicatorColor = Palette.surfaceHigh,
                      ),
                  )
                }
              }
            }
          },
          contentWindowInsets = WindowInsets(0),
        ) { padding ->
          androidx.compose.foundation.layout.Row(Modifier.fillMaxSize().padding(padding)) {
            if (wide) SideMenu(app)
            Box(
              Modifier.weight(1f).fillMaxHeight().statusBarsPadding(),
              contentAlignment = Alignment.TopCenter,
            ) {
              Box((if (wide) Modifier.widthIn(max = 1240.dp) else Modifier).fillMaxSize()) {
                // La pestaña sigue viva debajo de la ficha, para que al volver conserve la posición.
                Box(Modifier.fillMaxSize()) {
                  when (app.tab) {
                    0 -> LanesScreen()
                    1 -> CollectionScreen()
                    2 -> RellenoScreen()
                    3 -> SearchScreen()
                    4 -> StatsScreen()
                    else ->
                      SettingsScreen(
                        onDisconnect = {
                          prefs.token = ""
                          configured = false
                        }
                      )
                  }
                }
                val top = app.stack.lastOrNull()
                if (top != null) {
                  Box(
                    Modifier.fillMaxSize()
                      .background(Palette.background)
                      .pointerInput(Unit) { awaitPointerEventScope { while (true) awaitPointerEvent() } }
                  ) {
                    key(top) {
                      val filter = app.filters[top]
                      if (top < 0 && filter != null) {
                        FilteredGamesScreen(filter, onBack = { app.stack.removeAt(app.stack.lastIndex) })
                      } else {
                        GameScreen(gameId = top, onBack = { app.stack.removeAt(app.stack.lastIndex) })
                      }
                    }
                  }
                }
              }
            }
          }
        }
      }
    }
  }
}


/** Menú lateral de la web en pantallas anchas. */
@Composable
private fun SideMenu(app: AppState) {
  androidx.compose.foundation.layout.Column(
    Modifier.width(232.dp)
      .fillMaxHeight()
      .background(Palette.surface)
      .padding(horizontal = 14.dp, vertical = 22.dp),
    verticalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(4.dp),
  ) {
    Text(
      "Backlog Infinito",
      color = Palette.text,
      fontSize = 19.sp,
      fontWeight = androidx.compose.ui.text.font.FontWeight.Bold,
      modifier = Modifier.padding(start = 10.dp, bottom = 18.dp),
    )
    tabs.forEachIndexed { i, tab ->
      SideItem(tab.label, tab.icon, selected = app.tab == i && app.stack.isEmpty()) {
        app.stack.clear()
        app.tab = i
      }
    }
    Box(Modifier.weight(1f))
    SideItem("Ajustes", Icons.Outlined.Settings, selected = app.tab == SETTINGS_TAB && app.stack.isEmpty()) {
      app.stack.clear()
      app.tab = SETTINGS_TAB
    }
  }
}

@Composable
private fun SideItem(label: String, icon: ImageVector, selected: Boolean, onClick: () -> Unit) {
  val source = remember { androidx.compose.foundation.interaction.MutableInteractionSource() }
  val hovered by source.collectIsHoveredAsState()
  val bg =
    when {
      selected -> Palette.surfaceHigh
      hovered -> Palette.surfaceHigh.copy(alpha = 0.55f)
      else -> androidx.compose.ui.graphics.Color.Transparent
    }
  androidx.compose.foundation.layout.Row(
    Modifier.fillMaxWidth()
      .clip(androidx.compose.foundation.shape.RoundedCornerShape(12.dp))
      .background(bg)
      .hoverable(source)
      .clickable(interactionSource = source, indication = null, onClick = onClick)
      .padding(horizontal = 12.dp, vertical = 11.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(12.dp),
  ) {
    if (selected) {
      Box(Modifier.width(3.dp).height(18.dp).clip(androidx.compose.foundation.shape.RoundedCornerShape(2.dp)).background(Palette.accent))
    }
    Icon(icon, contentDescription = null, tint = if (selected || hovered) Palette.text else Palette.textQuiet)
    Text(
      label,
      color = if (selected || hovered) Palette.text else Palette.textMuted,
      fontSize = 14.5.sp,
      fontWeight = if (selected) androidx.compose.ui.text.font.FontWeight.SemiBold else androidx.compose.ui.text.font.FontWeight.Normal,
    )
  }
}


/** Imagen de fondo a pantalla completa, oscurecida para que se lea bien el contenido. */
@Composable
private fun Backdrop(app: AppState) {
  val mode = app.backdropMode
  androidx.compose.runtime.SideEffect { Palette.translucent = mode != "none" }
  if (mode == "none") return
  val data = rememberLoad(mode) { app.api.backdrop(mode) }
  val url = data.value?.url ?: return
  Box(Modifier.fillMaxSize()) {
    coil3.compose.AsyncImage(
      model = url,
      contentDescription = null,
      contentScale = androidx.compose.ui.layout.ContentScale.Crop,
      modifier = Modifier.fillMaxSize(),
    )
    Box(
      Modifier.fillMaxSize().background(
        androidx.compose.ui.graphics.Brush.verticalGradient(
          listOf(Palette.background.copy(alpha = 0.72f), Palette.background.copy(alpha = 0.9f), Palette.background.copy(alpha = 0.97f))
        )
      )
    )
  }
}
