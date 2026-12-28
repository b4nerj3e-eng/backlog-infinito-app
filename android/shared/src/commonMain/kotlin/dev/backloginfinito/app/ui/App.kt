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
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.ColorMatrix
import androidx.compose.ui.unit.dp
import androidx.compose.material.icons.outlined.Settings
import dev.backloginfinito.app.platform.PlatformBackHandler
import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.layout.asPaddingValues
import androidx.compose.foundation.layout.navigationBars
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.ui.draw.blur
import androidx.compose.ui.graphics.graphicsLayer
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

@kotlinx.serialization.Serializable
private data class PlaceItem(val game: Int? = null, val filter: dev.backloginfinito.app.data.GameFilter? = null)

@kotlinx.serialization.Serializable private data class Place(val tab: Int = 0, val open: List<PlaceItem> = emptyList())

private val placeJson = kotlinx.serialization.json.Json { ignoreUnknownKeys = true }

/** Lo que comparten todas las pantallas. */
class AppState(
  val api: Api,
  val prefs: Prefs,
  private val scope: CoroutineScope,
  private val snackbar: SnackbarHostState,
) {
  val stack = mutableStateListOf<Int>() // juegos abiertos encima de la pestaña
  /** La pestaña vive en Palette porque también decide el color de la pantalla. */
  var tab: Int by Palette::tab
  /** Sube cada vez que algo cambia en el servidor, para que las pantallas recarguen. */
  var version by mutableIntStateOf(0)
  /** Imagen de fondo elegida en Ajustes > Apariencia. */
  var backdropMode by mutableStateOf(prefs.backdrop)
  var backdropLevel by mutableStateOf(prefs.backdropLevel)
  /** Imagen del juego en marcha: en Carriles tiñe el fondo con sus colores, difuminada. */
  var ambientUrl by mutableStateOf<String?>(null)

  val cache = LoadCache()
  private var staleJob: kotlinx.coroutines.Job? = null

  /** Avisa una sola vez de que lo que se ve es lo último cargado, aunque fallen varias peticiones. */
  fun staleNotice() {
    if (staleJob?.isActive == true) return
    staleJob = scope.launch { snackbar.showSnackbar("No se pudo actualizar: ves lo último que se cargó") }
  }

  /** Pide por adelantado lo que enseñan las demás pestañas, para que se abran ya pintadas. */
  suspend fun preload() {
    suspend fun load(vararg key: Any?, call: suspend () -> Any?) {
      if (key.toList() in cache) return
      try {
        val value = call()
        if (key.toList() !in cache) cache[key.toList()] = value
      } catch (e: kotlinx.coroutines.CancellationException) {
        throw e
      } catch (e: Exception) {
        // Ya se pedirá al abrir la pestaña
      }
    }
    val (group, sort, desc) = prefs.collectionOrder("pending")
    load("games", "pending", null, group, sort, desc, "", prefs.showFinished) { api.games("pending", null, group, sort, desc) }
    load("lists") { api.lists() }
    load("notices") { api.notices() }
    load("store-games") { api.newStoreGames() }
    load("relleno") { api.relleno() }
    load("stats") { api.stats() }
    load("releases") { api.wishlistReleases(30) }
    load("sessions-summary") { api.sessionsSummary() }
    dev.backloginfinito.app.platform.localToday().take(7).let { m -> load("month", m) { api.month(m) } }
    load("trophy-summary") { api.trophySummary() }
    load("finish-dates") { api.finishDates() }
    load("store-proposals") { api.storeProposals() }
    load("years") { api.years() }
    @Suppress("UNCHECKED_CAST")
    (cache[listOf("years")] as List<dev.backloginfinito.app.data.YearSummary>?)
      ?.firstOrNull { it.finished > 0 || it.sessionHours > 0 }
      ?.let { y -> load("year", y.year) { api.year(y.year) } }
    load("reserva") { api.reservaStale() }
    load("discover") { api.discover() }
  }

  fun openGame(id: Int) = stack.add(id)

  /** Listas filtradas abiertas en la pila: ids negativos (los positivos son juegos). */
  val filters = mutableMapOf<Int, dev.backloginfinito.app.data.GameFilter>()
  private var nextFilter = 0

  fun openFilter(filter: dev.backloginfinito.app.data.GameFilter) {
    nextFilter--
    filters[nextFilter] = filter
    stack.add(nextFilter)
  }

  /** Guarda la pestaña y lo que hay abierto encima (solo en la web). */
  fun savePlace() {
    val open = stack.map { id -> if (id < 0) PlaceItem(filter = filters[id]) else PlaceItem(game = id) }
    dev.backloginfinito.app.platform.savedPlace = placeJson.encodeToString(Place.serializer(), Place(tab, open))
  }

  fun restorePlace() {
    val saved = dev.backloginfinito.app.platform.savedPlace ?: return
    val place = runCatching { placeJson.decodeFromString(Place.serializer(), saved) }.getOrNull() ?: return
    tab = place.tab.coerceIn(0, SETTINGS_TAB)
    place.open.forEach { item -> item.game?.let { openGame(it) } ?: item.filter?.let { openFilter(it) } }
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

  /** Colección abre las compras nuevas de la tienda (desde los avisos). */
  var purchasesOpen by mutableStateOf(false)

  fun openPurchases() {
    stack.clear()
    purchasesOpen = true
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
    val app = remember(api) { AppState(api, prefs, scope, snackbar).apply { restorePlace() } }

    CompositionLocalProvider(LocalApp provides app) {
      LaunchedEffect(app) {
        kotlinx.coroutines.delay(1200) // primero, la pantalla que se está viendo
        app.preload()
      }
      LaunchedEffect(app.tab, app.stack.toList()) { app.savePlace() }
      // Cada pestaña recuerda por dónde ibas al volver a ella
      val tabStates = androidx.compose.runtime.saveable.rememberSaveableStateHolder()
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
          containerColor = androidx.compose.ui.graphics.Color.Transparent,
          contentColor = Palette.text,
          snackbarHost = {
            SnackbarHost(
              snackbar,
              Modifier.navigationBarsPadding().padding(bottom = if (!wide && app.stack.isEmpty()) NAV_HEIGHT + 20.dp else 8.dp),
            )
          },
          contentWindowInsets = WindowInsets(0),
        ) { padding ->
          androidx.compose.foundation.layout.Row(Modifier.fillMaxSize().padding(padding)) {
            if (wide) SideMenu(app)
            Box(
              Modifier.weight(1f).fillMaxHeight(),
              contentAlignment = Alignment.TopCenter,
            ) {
              Box((if (wide) Modifier.widthIn(max = 1240.dp) else Modifier).fillMaxSize()) {
                // La pestaña sigue viva debajo de la ficha, para que al volver conserve la posición.
                val systemBottom = WindowInsets.navigationBars.asPaddingValues().calculateBottomPadding()
                CompositionLocalProvider(LocalBottomSpace provides systemBottom + if (wide) 24.dp else NAV_HEIGHT + 32.dp) {
                Box(Modifier.fillMaxSize().statusBarsPadding()) {
                  tabStates.SaveableStateProvider(app.tab) {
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
                }
                }
                if (!wide) {
                  FloatingNav(app, Modifier.align(Alignment.BottomCenter))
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
                        Box(Modifier.statusBarsPadding()) {
                          FilteredGamesScreen(filter, onBack = { app.stack.removeAt(app.stack.lastIndex) })
                        }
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


private val NAV_HEIGHT = 62.dp

/** Barra de pestañas flotante: solo la elegida enseña su nombre. */
@Composable
private fun FloatingNav(app: AppState, modifier: Modifier) {
  val pill = androidx.compose.foundation.shape.RoundedCornerShape(50)
  Box(
    modifier
      .fillMaxWidth()
      .background(
        androidx.compose.ui.graphics.Brush.verticalGradient(
          0f to Palette.background.copy(alpha = 0f),
          0.6f to Palette.background.copy(alpha = 0.9f),
          1f to Palette.background,
        )
      )
      .navigationBarsPadding()
      .padding(top = 26.dp, bottom = 10.dp),
    contentAlignment = Alignment.Center,
  ) {
    androidx.compose.foundation.layout.Row(
      Modifier.height(NAV_HEIGHT)
        .clip(pill)
        .background(Palette.surfaceHigh)
        .border(1.dp, androidx.compose.ui.graphics.Color.White.copy(alpha = 0.07f), pill)
        .padding(6.dp),
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(2.dp),
    ) {
      tabs.forEachIndexed { i, tab ->
        val on = app.tab == i || (app.tab == SETTINGS_TAB && i == 4)
        androidx.compose.foundation.layout.Row(
          Modifier.fillMaxHeight()
            .clip(pill)
            .background(if (on) Palette.tabColor(i) else androidx.compose.ui.graphics.Color.Transparent)
            .selectable(selected = on, role = androidx.compose.ui.semantics.Role.Tab) { app.tab = i }
            .animateContentSize()
            .padding(horizontal = if (on) 16.dp else 13.dp),
          verticalAlignment = Alignment.CenterVertically,
          horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(8.dp),
        ) {
          Icon(tab.icon, contentDescription = if (on) null else tab.label, tint = if (on) Palette.background else Palette.tabColor(i))
          if (on) {
            Text(
              tab.label,
              color = Palette.background,
              fontSize = 14.sp,
              fontWeight = androidx.compose.ui.text.font.FontWeight.Medium,
              maxLines = 1,
              softWrap = false,
            )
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
      SideItem(tab.label, tab.icon, Palette.tabColor(i), selected = app.tab == i && app.stack.isEmpty()) {
        app.stack.clear()
        app.tab = i
      }
    }
    Box(Modifier.weight(1f))
    SideItem("Ajustes", Icons.Outlined.Settings, Palette.tabColor(SETTINGS_TAB), selected = app.tab == SETTINGS_TAB && app.stack.isEmpty()) {
      app.stack.clear()
      app.tab = SETTINGS_TAB
    }
  }
}

@Composable
private fun SideItem(label: String, icon: ImageVector, color: androidx.compose.ui.graphics.Color, selected: Boolean, onClick: () -> Unit) {
  val source = remember { androidx.compose.foundation.interaction.MutableInteractionSource() }
  val hovered by source.collectIsHoveredAsState()
  val bg =
    when {
      selected -> color
      hovered -> Palette.glass
      else -> androidx.compose.ui.graphics.Color.Transparent
    }
  androidx.compose.foundation.layout.Row(
    Modifier.fillMaxWidth()
      .clip(androidx.compose.foundation.shape.RoundedCornerShape(50))
      .background(bg)
      .hoverable(source)
      .clickable(interactionSource = source, indication = null, onClick = onClick)
      .padding(horizontal = 12.dp, vertical = 11.dp),
    verticalAlignment = Alignment.CenterVertically,
    horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(12.dp),
  ) {
    Icon(icon, contentDescription = null, tint = if (selected) Palette.background else color)
    Text(
      label,
      color = if (selected) Palette.background else if (hovered) Palette.text else Palette.textMuted,
      fontSize = 15.sp,
      fontWeight = if (selected) androidx.compose.ui.text.font.FontWeight.SemiBold else androidx.compose.ui.text.font.FontWeight.Normal,
    )
  }
}


/** Intensidad de la imagen de fondo: viveza de los colores y cuánto se oscurece arriba, en medio y abajo. */
private class BackdropLook(val saturation: Float, val blurSaturation: Float, val top: Float, val middle: Float, val bottom: Float)

private val backdropLooks =
  mapOf(
    "soft" to BackdropLook(1f, 1.3f, top = 0.66f, middle = 0.76f, bottom = 0.95f),
    "normal" to BackdropLook(1.25f, 1.8f, top = 0.52f, middle = 0.63f, bottom = 0.88f),
    "vivid" to BackdropLook(1.5f, 2.2f, top = 0.38f, middle = 0.5f, bottom = 0.8f),
  )

/**
 * Fondo de la app: tu imagen elegida en Ajustes, nítida, con los colores avivados y más oscura hacia abajo.
 * En Carriles las tarjetas ya enseñan la imagen de cada juego, así que ahí va difuminada.
 */
@Composable
private fun Backdrop(app: AppState) {
  val mode = app.backdropMode
  androidx.compose.runtime.SideEffect { Palette.translucent = mode != "none" }
  val data = rememberLoad(mode) { if (mode == "none") null else app.api.backdrop(mode) }
  val chosen = data.value?.url
  if (mode == "none") return
  val soft = app.tab == 0 && app.ambientUrl != null
  val url = (if (soft) app.ambientUrl else chosen) ?: return
  val bg = Palette.background
  val look = backdropLooks[app.backdropLevel] ?: backdropLooks.getValue("vivid")
  val filter = remember(look, soft) { ColorFilter.colorMatrix(ColorMatrix().apply { setToSaturation(if (soft) look.blurSaturation else look.saturation) }) }
  Box(Modifier.fillMaxSize().clipToBounds()) {
    if (soft) {
      // Se pide muy pequeña: difuminada no se nota y no gasta memoria
      val context = coil3.compose.LocalPlatformContext.current
      coil3.compose.AsyncImage(
        model = remember(url) { coil3.request.ImageRequest.Builder(context).data(url).size(96).build() },
        contentDescription = null,
        contentScale = androidx.compose.ui.layout.ContentScale.Crop,
        colorFilter = filter,
        modifier = Modifier.fillMaxSize().graphicsLayer { scaleX = 1.3f; scaleY = 1.3f }.blur(40.dp),
      )
    } else {
      coil3.compose.AsyncImage(
        model = url,
        contentDescription = null,
        contentScale = androidx.compose.ui.layout.ContentScale.Crop,
        colorFilter = filter,
        modifier = Modifier.fillMaxSize(),
      )
    }
    // Un velo con el color del tema, para que también se note sobre la imagen
    Box(Modifier.fillMaxSize().background(Palette.accent.copy(alpha = 0.10f)))
    Box(
      Modifier.fillMaxSize().background(
        androidx.compose.ui.graphics.Brush.verticalGradient(
          0f to bg.copy(alpha = look.top),
          0.35f to bg.copy(alpha = look.middle),
          1f to bg.copy(alpha = look.bottom),
        )
      )
    )
  }
}
