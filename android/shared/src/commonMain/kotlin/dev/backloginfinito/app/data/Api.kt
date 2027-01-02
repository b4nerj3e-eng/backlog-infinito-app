package dev.backloginfinito.app.data

import dev.backloginfinito.app.platform.createHttpClient
import io.ktor.client.call.body
import io.ktor.client.plugins.HttpTimeout
import io.ktor.client.plugins.contentnegotiation.ContentNegotiation
import io.ktor.client.plugins.defaultRequest
import io.ktor.client.request.HttpRequestBuilder
import io.ktor.client.request.delete
import io.ktor.client.request.forms.formData
import io.ktor.client.request.forms.submitFormWithBinaryData
import io.ktor.client.request.get
import io.ktor.client.request.header
import io.ktor.client.request.parameter
import io.ktor.client.request.patch
import io.ktor.client.request.post
import io.ktor.client.request.put
import io.ktor.client.request.setBody
import io.ktor.client.statement.HttpResponse
import io.ktor.client.statement.bodyAsText
import io.ktor.http.ContentType
import io.ktor.http.Headers
import io.ktor.http.HttpHeaders
import io.ktor.http.contentType
import io.ktor.http.isSuccess
import io.ktor.serialization.kotlinx.json.json
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.jsonPrimitive

class ApiException(message: String) : Exception(message)

/**
 * Texto claro para un fallo de conexión: distingue si el servidor contestó con error, si tardó
 * demasiado o si no se pudo llegar (red del móvil, DNS, Caddy o el servidor apagado).
 */
fun friendlyError(e: Throwable): String {
  if (e is ApiException) return e.message ?: "Error del servidor."
  val kind = e::class.simpleName.orEmpty()
  val msg = e.message.orEmpty()
  return when {
    "Timeout" in kind || "timeout" in msg.lowercase() -> "El servidor tarda demasiado en responder. Vuelve a intentarlo."
    "UnknownHost" in kind || "Unresolved" in kind -> "No encuentro el servidor: revisa la conexión a internet."
    "Connect" in kind || "Socket" in kind || "IOException" in kind || "EOF" in kind ->
      "No llego al servidor (sin red o el servidor no responde). Vuelve a intentarlo."
    else -> msg.ifBlank { "No se pudo conectar con el servidor." } + if (kind.isNotBlank()) " ($kind)" else ""
  }
}

/** Cliente de la API del servidor de Backlog Infinito. */
class Api(baseUrl: String, private val token: String) {

  private val base = baseUrl.trim().trimEnd('/')

  private val json = Json {
    ignoreUnknownKeys = true
    explicitNulls = false
    coerceInputValues = true
  }

  private val http =
    createHttpClient {
      install(ContentNegotiation) { json(json) }
      install(HttpTimeout) {
        requestTimeoutMillis = 60_000
        connectTimeoutMillis = 15_000
        // Sin esto, en el móvil el tiempo de espera de lectura es de 10 s y salta «Socket timeout»
        socketTimeoutMillis = 60_000
      }
      // Los cortes breves (el móvil cambia de wifi a datos, el servidor se reinicia) se reintentan
      // solos, solo en lecturas (GET), para no repetir un cambio dos veces.
      install(io.ktor.client.plugins.HttpRequestRetry) {
        maxRetries = 2
        retryIf { request, response ->
          request.method == io.ktor.http.HttpMethod.Get && response.status.value in listOf(502, 503, 504)
        }
        retryOnExceptionIf { request, cause ->
          request.method == io.ktor.http.HttpMethod.Get && cause !is kotlinx.coroutines.CancellationException
        }
        exponentialDelay()
      }
      expectSuccess = false
      defaultRequest { header(HttpHeaders.Authorization, "Bearer $token") }
    }

  private fun url(path: String) = "$base$path"

  private suspend fun check(resp: HttpResponse): HttpResponse {
    if (!resp.status.isSuccess()) {
      val text = runCatching { resp.bodyAsText() }.getOrDefault("")
      val detail =
        runCatching { json.parseToJsonElement(text) as JsonObject }
          .getOrNull()
          ?.get("detail")
          ?.let { runCatching { it.jsonPrimitive.content }.getOrNull() }
      throw ApiException(
        when (resp.status.value) {
          401 -> "Token no válido."
          502, 503, 504 -> "El servidor no responde ahora mismo (¿se está reiniciando o actualizando?)."
          else -> detail ?: "Error ${resp.status.value} del servidor."
        }
      )
    }
    return resp
  }

  private suspend inline fun <reified T> getJson(path: String, block: HttpRequestBuilder.() -> Unit = {}): T =
    check(http.get(url(path), block)).body()

  private suspend inline fun <reified T, reified B : Any> send(
    method: String,
    path: String,
    body: B?,
  ): T {
    val block: HttpRequestBuilder.() -> Unit = {
      if (body != null) {
        contentType(ContentType.Application.Json)
        setBody(body)
      }
    }
    val resp =
      when (method) {
        "POST" -> http.post(url(path), block)
        "PUT" -> http.put(url(path), block)
        "PATCH" -> http.patch(url(path), block)
        else -> http.delete(url(path), block)
      }
    return check(resp).body()
  }

  suspend fun health(): Boolean = runCatching { http.get(url("/health")).status.isSuccess() }.getOrDefault(false)

  // Carriles

  suspend fun lanes(): LanesOut = getJson("/api/lanes")

  suspend fun finish(
    itemId: Int,
    status: String = "terminado",
    rating: Int? = null,
    review: String? = null,
    hours: Double? = null,
    finishedOn: String? = null,
  ): LanesOut =
    send("POST", "/api/lanes/items/$itemId/done", FinishBody(status = status, hoursPlayed = hours, rating = rating, review = review, finishedOn = finishedOn))

  suspend fun newStoreGames(): StoreGamesOut = getJson("/api/stores/new")

  suspend fun syncStores(): StoreGamesOut = send<StoreGamesOut, JsonObject>("POST", "/api/stores/sync", null)

  suspend fun storeGameHandled(id: Int): StoreGamesOut = send<StoreGamesOut, JsonObject>("POST", "/api/stores/$id/handled", null)

  suspend fun undo(itemId: Int): LanesOut = send<LanesOut, JsonObject>("POST", "/api/lanes/items/$itemId/undo", null)

  suspend fun setPlace(id: Int, place: String?): GameDetail =
    send("PUT", "/api/games/$id/place", buildJsonObject { put("place", place?.let { JsonPrimitive(it) } ?: kotlinx.serialization.json.JsonNull) })

  suspend fun deleteGame(id: Int) {
    check(http.delete(url("/api/games/$id")))
  }

  suspend fun removeFromLane(itemId: Int): LanesOut =
    send<LanesOut, JsonObject>("DELETE", "/api/lanes/items/$itemId", null)

  /** Mete un juego en un hueco libre, o en el de [replace], que vuelve a la Reserva. */
  suspend fun enterSlot(gameId: Int, active: Boolean = false, replace: Int? = null): LanesOut =
    send("POST", "/api/lanes/enter", EnterBody(gameId, active, replace))

  suspend fun reserve(): ReserveOut = getJson("/api/lanes/reserve")

  /** «Los siguientes», en este orden. */
  suspend fun setNext(gameIds: List<Int>): ReserveOut = send("PUT", "/api/lanes/next", NextBody(gameIds))

  /** Lo pone el primero de «Los siguientes». */
  suspend fun pinNext(gameId: Int): ReserveOut = send<ReserveOut, JsonObject>("POST", "/api/lanes/next/$gameId", null)

  /** «Ahora no»: no se propone durante un mes. */
  suspend fun snooze(gameId: Int, on: Boolean): ReserveOut =
    send("PUT", "/api/lanes/snooze/$gameId", buildJsonObject { put("on", on) })

  suspend fun suggestions(): SuggestionsOut = getJson("/api/lanes/suggestions")

  suspend fun suggestionList(criteria: List<String>): SuggestionList =
    getJson("/api/lanes/suggestions/list") { parameter("criteria", criteria.joinToString(",")) }

  // Sagas

  suspend fun sagas(): List<SagaOut> = getJson("/api/sagas")

  /** Cambia si importa el orden, o qué juegos la forman y en qué orden. */
  suspend fun patchSaga(id: Int, ordered: Boolean? = null, gameIds: List<Int>? = null): List<SagaOut> =
    send("PATCH", "/api/sagas/$id", SagaBody(ordered, gameIds))

  /** El juego no entra en un hueco hasta que termines [previous]. */
  suspend fun goesAfter(gameId: Int, previous: Int): List<SagaOut> = send("PUT", "/api/games/$gameId/after", buildJsonObject { put("game_id", previous) })

  // Juegos

  suspend fun games(
    view: String = "pending",
    listId: Int? = null,
    group: String = "subgenre",
    sort: String = "hltb",
    desc: Boolean = false,
    q: String? = null,
    hideDone: Boolean = false,
  ): GamesOut =
    getJson("/api/games") {
      parameter("view", view)
      if (hideDone) parameter("hide_done", true)
      if (!q.isNullOrBlank()) parameter("q", q)
      if (listId != null) parameter("list_id", listId)
      parameter("group", group)
      parameter("sort", sort)
      parameter("desc", desc)
    }

  suspend fun filtered(f: GameFilter, sort: String, group: String): GamesOut =
    getJson("/api/games") {
      parameter("view", f.view)
      f.subgenreId?.let { parameter("subgenre_id", it) }
      f.platform?.let { parameter("platform", it) }
      f.service?.let { parameter("service", it) }
      f.genre?.let { parameter("genre", it) }
      f.tag?.let { parameter("tag", it) }
      f.year?.let { parameter("year", it) }
      f.month?.let { parameter("month", it) }
      f.playedOn?.let { parameter("played_on", it) }
      if (f.platformMismatch) parameter("platform_mismatch", true)
      f.duration?.let { parameter("duration", it) }
      parameter("sort", sort)
      parameter("desc", sort == "completed")
      parameter("group", group)
    }

  suspend fun game(id: Int): GameDetail = getJson("/api/games/$id")

  suspend fun addGame(body: AddGameBody): GameDetail = send("POST", "/api/games", body)

  /** Ficha de un juego de IGDB sin añadirlo. */
  suspend fun previewGame(igdbId: Int): GameDetail = send("POST", "/api/games/preview", buildJsonObject { put("igdb_id", igdbId) })

  suspend fun patchEntry(id: Int, changes: JsonObject): GameDetail = send("PATCH", "/api/games/$id/entry", changes)

  /** Edición en bloque: {ids, changes, place, move, add_tags, remove_tags}. */
  suspend fun bulkEdit(body: JsonObject): JsonObject = send("POST", "/api/games/bulk", body)

  suspend fun rematchIgdb(id: Int, igdbId: Int): GameDetail =
    send("PUT", "/api/games/$id/igdb", buildJsonObject { put("igdb_id", igdbId) })

  suspend fun refreshGame(id: Int): GameDetail = send<GameDetail, JsonObject>("POST", "/api/games/$id/refresh", null)

  suspend fun search(q: String): SearchOut = getJson("/api/search") { parameter("q", q) }

  suspend fun addHints(igdbId: Int? = null, gameId: Int? = null, subgenreId: Int? = null): AddHints =
    getJson("/api/add-hints") {
      igdbId?.let { parameter("igdb_id", it) }
      gameId?.let { parameter("game_id", it) }
      subgenreId?.let { parameter("subgenre_id", it) }
    }

  suspend fun discover(): DiscoverOut = getJson("/api/discover")

  // Ajustes, subgéneros y listas

  suspend fun subgenres(): List<Subgenre> = getJson("/api/subgenres")

  suspend fun autoSubgenres(all: Boolean = false): JsonObject =
    send<JsonObject, JsonObject>("POST", "/api/subgenres/auto?scope=" + if (all) "all" else "finished", null)

  suspend fun lists(): List<GameListOut> = getJson("/api/lists")

  suspend fun settings(): SettingsOut = getJson("/api/settings")

  suspend fun saveSettings(hoursPerDay: Double? = null, paceMode: String? = null, parallelGames: Int? = null): SettingsOut =
    send("PUT", "/api/settings", SettingsBody(hoursPerDay, paceMode, parallelGames))

  // Sesiones
  suspend fun sessions(gameId: Int? = null, limit: Int = 50): SessionsOut =
    getJson("/api/sessions") { gameId?.let { parameter("game_id", it) }; parameter("limit", limit) }

  suspend fun pendingSessions(): List<PlaySessionOut> = getJson("/api/sessions/pending")

  /** Con [sync] pregunta antes a Steam y PlayStation. */
  suspend fun checkPlayed(sync: Boolean): PlayedCheck =
    if (sync) send<PlayedCheck, JsonObject>("POST", "/api/sessions/check", null) else getJson("/api/sessions/check")

  suspend fun logSession(body: SessionBody): PlaySessionOut = send("POST", "/api/sessions", body)

  suspend fun confirmSession(id: Int, minutes: Int? = null): PlaySessionOut =
    send("POST", "/api/sessions/$id/confirm", buildJsonObject { minutes?.let { put("minutes", it) } })

  suspend fun deleteSession(id: Int) {
    check(http.delete(url("/api/sessions/$id")))
  }

  suspend fun sessionsSummary(): SessionsSummary = getJson("/api/sessions/summary")

  suspend fun years(): List<YearSummary> = getJson("/api/years")

  suspend fun year(year: Int): YearDetail = getJson("/api/years/$year")

  suspend fun month(month: String): MonthDetail = getJson("/api/months/$month")

  suspend fun storeProposals(): List<StoreProposal> = getJson("/api/stores/proposals")

  suspend fun storeOptions(gameId: Int): List<StoreHours> = getJson("/api/games/$gameId/store-options")

  suspend fun linkStore(storeId: Int, gameId: Int): GameDetail =
    send("PUT", "/api/stores/$storeId/link", buildJsonObject { put("game_id", gameId) })

  suspend fun notSameStore(storeId: Int, gameId: Int) {
    check(
      http.post(url("/api/stores/$storeId/not-same")) {
        contentType(ContentType.Application.Json)
        setBody(buildJsonObject { put("game_id", gameId) })
      }
    )
  }

  suspend fun unlinkStore(gameId: Int): GameDetail = send<GameDetail, JsonObject>("DELETE", "/api/games/$gameId/store-link", null)

  suspend fun trophies(gameId: Int): List<TrophySet> = getJson("/api/games/$gameId/trophies")

  /** Un logro con su descripción (la de WoW y FF14 se pide la primera vez). */
  suspend fun trophy(setId: Int, itemId: String): Trophy = getJson("/api/trophies/$setId/items/$itemId")

  suspend fun unlinkTrophies(setId: Int): GameDetail = send<GameDetail, JsonObject>("DELETE", "/api/trophies/$setId/link", null)

  suspend fun trophySummary(): TrophySummary = getJson("/api/trophies/summary")

  suspend fun finishDates(): List<FinishProposal> = getJson("/api/finish-dates")

  suspend fun setFinishDates(body: FinishDatesBody): List<FinishProposal> = send("POST", "/api/finish-dates", body)

  suspend fun version(): VersionOut = getJson("/api/version")

  suspend fun reservaStale(): List<GameCard> = getJson("/api/reserva/stale")

  suspend fun reservaKeep(gameId: Int) {
    check(http.post(url("/api/reserva/$gameId/keep")))
  }

  suspend fun wishlistReleases(days: Int = 30): List<GameCard> = getJson("/api/wishlist/releases") { parameter("days", days) }

  suspend fun integrations(): IntegrationsOut = getJson("/api/integrations")

  suspend fun saveIntegrations(body: IntegrationsBody): IntegrationsOut = send("PUT", "/api/integrations", body)

  /** Lanza la sincronización en el servidor y espera (consultando cada 2 s) a que acabe, hasta 5 minutos. */
  suspend fun syncIntegrations(): IntegrationsOut {
    var out = send<IntegrationsOut, JsonObject>("POST", "/api/integrations/sync", null)
    repeat(150) {
      if (!out.running) return out
      kotlinx.coroutines.delay(2000)
      out = integrations()
    }
    return out
  }

  suspend fun metadataStatus(): MetadataStatus = getJson("/api/metadata/status")

  suspend fun refreshMetadata(force: Boolean = false): JsonObject =
    send<JsonObject, JsonObject>("POST", "/api/metadata/refresh${if (force) "?force=true" else ""}", null)

  suspend fun covers(id: Int): CoversOut = getJson("/api/games/$id/covers")

  suspend fun setCover(id: Int, url: String?): GameDetail = send("PUT", "/api/games/$id/cover", CoverBody(url))

  suspend fun platforms(): PlatformsOut = getJson("/api/platforms")

  suspend fun stats(): StatsOut = getJson("/api/stats")

  suspend fun alerts(): List<AlertOut> = getJson("/api/alerts")

  suspend fun notices(): NoticesOut = getJson("/api/notices")

  suspend fun noticesSeen(): NoticesOut = send<NoticesOut, JsonObject>("POST", "/api/notices/seen", null)

  suspend fun deals(force: Boolean = false): DealsOut = getJson("/api/deals") { if (force) parameter("force", true) }

  suspend fun exportBackup(): ByteArray = check(http.get(url("/api/backup"))).body()

  suspend fun exportGamesCsv(): ByteArray = check(http.get(url("/api/export/games.csv"))).body()

  suspend fun exportRecap(year: Int): ByteArray = check(http.get(url("/api/export/recap/$year"))).body()

  suspend fun restoreBackup(bytes: ByteArray): JsonObject = upload("/api/backup/restore", mapOf("file" to ("copia.json" to bytes)))

  suspend fun tags(): List<TagCount> = getJson("/api/tags")

  suspend fun createSubgenre(family: String, variant: String?): Subgenre =
    send("POST", "/api/subgenres", SubgenreBody(family, variant))

  suspend fun addToList(listId: Int, gameId: Int): JsonObject = send("POST", "/api/lists/$listId/items", ListItemBody(gameId))

  suspend fun removeFromList(listId: Int, gameId: Int): JsonObject =
    send<JsonObject, JsonObject>("DELETE", "/api/lists/$listId/items/$gameId", null)

  suspend fun createList(name: String, role: String?): GameListOut = send("POST", "/api/lists", ListBody(name, role))

  // Relleno y objetivos

  suspend fun relleno(): RellenoOut = getJson("/api/relleno") { parameter("include_archived", true) }

  suspend fun today(): TodayOut = getJson("/api/today")

  suspend fun backdrop(mode: String): Backdrop = getJson("/api/backdrop") { parameter("mode", mode) }

  suspend fun markToday(key: String, done: Boolean): TodayOut = send("PUT", "/api/today/$key", buildJsonObject { put("done", done) })

  suspend fun setActive(gameId: Int, active: Boolean): JsonObject =
    send("PUT", "/api/lanes/active/$gameId", buildJsonObject { put("active", active) })

  suspend fun setRotation(weeks: Int, current: Int?): RellenoOut = send("PUT", "/api/relleno/rotation", RotationBody(weeks, current))

  suspend fun createTracker(gameId: Int, kind: String): Tracker = send("POST", "/api/trackers", NewTrackerBody(gameId, kind))

  suspend fun tracker(id: Int): Tracker = getJson("/api/trackers/$id")

  suspend fun setStepDone(stepId: Int, done: Boolean): Tracker =
    send("PATCH", "/api/plan-steps/$stepId", buildJsonObject { put("done", done) })

  suspend fun patchPlanTarget(targetId: Int, changes: JsonObject): Tracker = send("PATCH", "/api/plan-targets/$targetId", changes)

  suspend fun setPhaseDone(phaseId: Int, done: Boolean): Tracker =
    send("PATCH", "/api/plan-phases/$phaseId", buildJsonObject { put("done", done) })

  suspend fun patchTracker(id: Int, changes: JsonObject): Tracker = send("PATCH", "/api/trackers/$id", changes)

  suspend fun trackerFromIgdb(id: Int): Tracker = send<Tracker, JsonObject>("POST", "/api/trackers/$id/from-igdb", null)

  suspend fun removeIgdbItems(id: Int): Tracker = send<Tracker, JsonObject>("DELETE", "/api/trackers/$id/from-igdb", null)

  suspend fun deleteTracker(id: Int) {
    check(http.delete(url("/api/trackers/$id")))
  }

  suspend fun addTrackerItem(id: Int, body: NewTrackerItemBody): Tracker = send("POST", "/api/trackers/$id/items", body)

  suspend fun patchTrackerItem(itemId: Int, changes: JsonObject): Tracker = send("PATCH", "/api/tracker-items/$itemId", changes)

  suspend fun deleteTrackerItem(itemId: Int): Tracker = send<Tracker, JsonObject>("DELETE", "/api/tracker-items/$itemId", null)

  suspend fun reorderTrackerItems(id: Int, ids: List<Int>): Tracker = send("POST", "/api/trackers/$id/items/reorder", IdsBody(ids))

  suspend fun gameTrackers(gameId: Int): List<Tracker> = getJson("/api/games/$gameId/trackers")

  suspend fun goals(year: Int): GoalsOut = getJson("/api/goals") { parameter("year", year) }

  suspend fun createGoal(body: NewGoalBody): Goal = send("POST", "/api/goals", body)

  suspend fun patchGoal(id: Int, changes: JsonObject): Goal = send("PATCH", "/api/goals/$id", changes)

  suspend fun deleteGoal(id: Int) {
    check(http.delete(url("/api/goals/$id")))
  }

  /** Sube ficheros a una ruta de importación. [files]: nombre del campo -> (nombre de fichero, bytes). */
  suspend fun upload(path: String, files: Map<String, Pair<String, ByteArray>>): ImportReport {
    val resp =
      http.submitFormWithBinaryData(
        url = url(path),
        formData =
          formData {
            files.forEach { (field, file) ->
              append(
                field,
                file.second,
                Headers.build { append(HttpHeaders.ContentDisposition, "filename=\"${file.first}\"") },
              )
            }
          },
      )
    return check(resp).body()
  }

  fun close() = http.close()
}
