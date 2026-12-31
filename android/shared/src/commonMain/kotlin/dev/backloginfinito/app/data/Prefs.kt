package dev.backloginfinito.app.data

import dev.backloginfinito.app.platform.keyValueStore

/** Dirección del servidor, token y preferencias de vista, guardados en el móvil o en el navegador. */
class Prefs {
  private val store = keyValueStore()

  var serverUrl: String
    get() = store.get("server_url").orEmpty()
    set(value) = store.set("server_url", value.trim())

  var token: String
    get() = store.get("token").orEmpty()
    set(value) = store.set("token", value.trim())

  /** Vista de la colección: covers_large, covers, list o detail. */
  var collectionLayout: String
    get() = store.get("collection_layout").orEmpty().ifBlank { "covers" }.let { if (it == "covers_large") "covers" else it }
    set(value) = store.set("collection_layout", value)

  /** Vista de Carriles: cards, covers o timeline. */
  var lanesLayout: String
    get() = store.get("lanes_layout").orEmpty().ifBlank { "cards" }.let { if (it == "compact") "cards" else it }
    set(value) = store.set("lanes_layout", value)

  /** Orden de la Reserva en Carriles: fit, order, short o name. */
  var reserveSort: String
    get() = store.get("reserve_sort").orEmpty().ifBlank { "fit" }
    set(value) = store.set("reserve_sort", value)

  /** Ancho mínimo de las carátulas en pantallas grandes (web), en dp. */
  var coverSize: Float
    get() = store.get("cover_size")?.toFloatOrNull() ?: 180f
    set(value) = store.set("cover_size", value.toString())

  /** Tema de colores (todos oscuros). */
  var theme: String
    get() = store.get("theme").orEmpty().ifBlank { "grafito" }
    set(value) = store.set("theme", value)

  /** Imagen de fondo: none | playing (el juego que juegas) | random (uno de tu colección, cambia cada día). */
  var backdrop: String
    get() = store.get("backdrop").orEmpty().ifBlank { "none" }
    set(value) = store.set("backdrop", value)

  /** Cuánto se ve la imagen de fondo: soft | normal | vivid. */
  var backdropLevel: String
    get() = store.get("backdrop_level").orEmpty().ifBlank { "vivid" }
    set(value) = store.set("backdrop_level", value)

  /** «Tu año en juegos»: carátulas (por defecto) o lista. */
  var yearCovers: Boolean
    get() = store.get("year_covers") != "0"
    set(value) = store.set("year_covers", if (value) "1" else "0")

  /** Orden de «Tu año en juegos»: "date", "rating" o "name", con "-" delante si va al revés. */
  var yearSort: String
    get() = store.get("year_sort") ?: "date"
    set(value) = store.set("year_sort", value)

  /** Lo mismo en el móvil (por defecto, 3 columnas). */
  var coverSizeMobile: Float
    get() = store.get("cover_size_mobile")?.toFloatOrNull() ?: 105f
    set(value) = store.set("cover_size_mobile", value.toString())

  /** Columnas de carátulas en la web y en el móvil (null = según el ancho). Cada paso de la barra es una columna. */
  var coverColumns: Int?
    get() = store.get("cover_columns")?.toIntOrNull()
    set(value) = store.set("cover_columns", value?.toString().orEmpty())

  var coverColumnsMobile: Int?
    get() = store.get("cover_columns_mobile")?.toIntOrNull()
    set(value) = store.set("cover_columns_mobile", value?.toString().orEmpty())

  /** En Todo y En colección: mostrar también los terminados. */
  var showFinished: Boolean
    get() = store.get("show_finished") != "0"
    set(value) = store.set("show_finished", if (value) "1" else "0")

  /** Agrupar, ordenar y sentido de cada vista de Colección (pendientes, wishlist, cada lista...), por separado. */
  fun collectionOrder(view: String): Triple<String, String, Boolean> {
    val parts = store.get("coll_order_$view").orEmpty().split('|')
    return Triple(
      parts.getOrNull(0)?.ifBlank { null } ?: if (view == "done") "year" else "subgenre",
      parts.getOrNull(1)?.ifBlank { null } ?: if (view == "done") "completed" else "hltb",
      if (parts.size > 2) parts[2] == "1" else view == "done",
    )
  }

  fun setCollectionOrder(view: String, group: String, sort: String, desc: Boolean) {
    store.set("coll_order_$view", "$group|$sort|${if (desc) "1" else "0"}")
  }

  /** Última versión nueva que has dicho que ya verás luego. */
  var skippedVersion: Int
    get() = store.get("skipped_version")?.toIntOrNull() ?: 0
    set(value) = store.set("skipped_version", value.toString())

  val configured: Boolean
    get() = serverUrl.isNotBlank() && token.isNotBlank()
}
