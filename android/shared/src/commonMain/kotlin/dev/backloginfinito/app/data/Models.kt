package dev.backloginfinito.app.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject

@Serializable
data class Subgenre(
  val id: Int,
  val family: String,
  val variant: String? = null,
  val label: String,
  val color: String? = null,
  val games: Int? = null,
)

/** Tarjeta corta de un juego: listas, cuadrículas y huecos de Carriles. */
@Serializable
data class GameCard(
  val id: Int,
  @SerialName("igdb_id") val igdbId: Int? = null,
  val name: String,
  @SerialName("release_date") val releaseDate: String? = null,
  @SerialName("cover_url") val coverUrl: String? = null,
  @SerialName("hltb_main") val hltbMain: Double? = null,
  @SerialName("estimate_hours") val estimateHours: Double? = null,
  @SerialName("completion_date") val completionDate: String? = null,
  @SerialName("remaining_hours") val remainingHours: Double? = null,
  val status: String? = null,
  @SerialName("in_collection") val inCollection: Boolean = false,
  val wishlist: Boolean = false,
  val priority: String? = null,
  val subgenre: Subgenre? = null,
  val tags: List<String> = emptyList(),
  @SerialName("my_rating") val myRating: Int? = null,
  val platform: String? = null,
  val kind: String? = null,
  // Solo en los huecos de Carriles
  @SerialName("background_url") val backgroundUrl: String? = null,
  @SerialName("item_id") val itemId: Int? = null,
  val position: Int? = null,
  val done: Boolean = false,
  val start: String? = null,
  val end: String? = null,
  @SerialName("total_hours") val totalHours: Double? = null,
  @SerialName("hours_played") val hoursPlayed: Double? = null,
  // Repaso de la Reserva y lanzamientos de la wishlist
  @SerialName("idle_days") val idleDays: Int? = null,
  @SerialName("days_left") val daysLeft: Int? = null,
  val notes: String? = null,
  val clashes: List<Clash> = emptyList(),
  val active: Boolean = false,
  // Solo en la Reserva y las sugerencias: de dónde sale, por qué se propone y qué se lo impide
  val source: String? = null,
  val why: List<String> = emptyList(),
  val factors: List<Factor> = emptyList(),
  /** Puesto en «Los siguientes». */
  val pinned: Int? = null,
  /** Su sitio en la lista: los de Pendientes y, detrás, los de la Reserva. */
  val order: Int = 0,
  /** repeated | saga | snoozed | unreleased. */
  val block: String? = null,
  @SerialName("block_text") val blockText: String? = null,
  /** Su puesto en una saga en la que importa el orden. */
  val saga: SagaPlace? = null,
  /** Lo que cuenta el criterio de la lista («4 h, unos 2 días a tu ritmo»). */
  val text: String? = null,
)

/** Un factor de «Ver por qué»: verdict es favor, contra o neutro. */
@Serializable data class Factor(val key: String, val label: String, val verdict: String, val text: String)

@Serializable
data class NextToFinish(
  val code: String,
  val game: String,
  val end: String? = null,
  @SerialName("next_up") val nextUp: NextUp? = null,
)

@Serializable
data class NextUp(
  val game: String,
  @SerialName("game_id") val gameId: Int? = null,
  val subgenre: String? = null,
  val hours: Double? = null,
  /** pendientes o reserva. */
  val source: String? = null,
  val why: String? = null,
)

@Serializable
data class LaneOut(
  val code: String,
  val name: String? = null,
  val color: String? = null,
  val pending: Int = 0,
  @SerialName("remaining_hours") val remainingHours: Double = 0.0,
  @SerialName("empties_on") val emptiesOn: String? = null,
  @SerialName("waiting_until") val waitingUntil: String? = null,
  val current: GameCard? = null,
  val items: List<GameCard> = emptyList(),
  /** Previsión de lo que iría entrando de la Reserva. */
  val upcoming: List<Upcoming> = emptyList(),
)

@Serializable
data class Upcoming(val id: Int, val name: String, val subgenre: String? = null, val start: String? = null, val end: String? = null)

@Serializable
data class LanesOut(
  val today: String,
  @SerialName("hours_per_day") val hoursPerDay: Double,
  val parallel: Int = 0,
  val pending: Int,
  val done: Int,
  /** Huecos sin juego. */
  val free: Int = 0,
  /** Juegos en Pendientes (prioridad alta), sin contar los de los huecos. */
  val waiting: Int = 0,
  /** Juegos en la Reserva (para cuando se acaben los pendientes). */
  val reserve: Int = 0,
  @SerialName("remaining_hours") val remainingHours: Double,
  @SerialName("end_with_full_lanes") val endWithFullLanes: String? = null,
  @SerialName("end_of_last_lane") val endOfLastLane: String? = null,
  @SerialName("next_to_finish") val nextToFinish: NextToFinish? = null,
  val lanes: List<LaneOut> = emptyList(),
)

@Serializable
data class GameGroup(val key: String, val count: Int, val hours: Double, val items: List<GameCard>)

@Serializable data class GamesOut(val count: Int, val hours: Double, val groups: List<GameGroup>)

@Serializable data class Video(@SerialName("youtube_id") val youtubeId: String, val name: String? = null)

@Serializable
data class SimilarGame(
  @SerialName("igdb_id") val igdbId: Int,
  val name: String? = null,
  @SerialName("cover_url") val coverUrl: String? = null,
)

@Serializable
data class Hltb(
  val main: Double? = null,
  val extra: Double? = null,
  val complete: Double? = null,
  val source: String? = null,
)

@Serializable
data class EntryOut(
  @SerialName("hours_played") val hoursPlayed: Double = 0.0,
  @SerialName("estimate_hours") val estimateHours: Double? = null,
  @SerialName("estimate_manual") val estimateManual: Boolean = false,
  /** Qué duración de HowLongToBeat cuenta: main (historia), extra o complete. */
  @SerialName("duration_goal") val durationGoal: String = "main",
  /** Empezado, solo si lo pusiste a mano. */
  @SerialName("started_on") val startedOn: String? = null,
  val favourite: Boolean = false,
  val notes: String? = null,
  @SerialName("completion_date") val completionDate: String? = null,
  val rating: Int? = null,
  val review: String? = null,
  /** "auto" = las horas se sincronizan con la tienda (si está enlazada); "manual" = las pones tú. */
  @SerialName("playtime_source") val playtimeSource: String = "auto",
  @SerialName("store_playtime") val storePlaytime: StorePlaytime? = null,
)

@Serializable data class StorePlaytime(val store: String, val hours: Double = 0.0)

fun storeLabel(store: String): String =
  store.split(',').joinToString(" + ") {
    when (it) {
      "steam" -> "Steam"
      "psn" -> "PlayStation"
      "gw2" -> "Guild Wars 2"
      "retro" -> "RetroAchievements"
      "ff14" -> "Lodestone"
      "wow" -> "World of Warcraft"
      "wow_forever" -> "WoW Forever"
      else -> it.replaceFirstChar { c -> c.uppercase() }
    }
  }

@Serializable
data class CopyOut(
  val id: Int,
  val platform: String? = null,
  @SerialName("play_platform") val playPlatform: String? = null,
  val format: String? = null,
  val service: String? = null,
  val kind: String = "principal",
  val edition: String? = null,
)

@Serializable data class ListRef(val id: Int, val name: String, val role: String? = null, val notes: String? = null)

@Serializable
data class LaneRef(
  val code: String,
  val color: String? = null,
  @SerialName("item_id") val itemId: Int,
  val done: Boolean,
)

@Serializable
data class GameDetail(
  val id: Int,
  @SerialName("romm_url") val rommUrl: String? = null,
  @SerialName("romm_platform") val rommPlatform: String? = null,
  val retro: RetroInfo? = null,
  val history: GameHistory? = null,
  val trophies: List<TrophySet> = emptyList(),
  @SerialName("igdb_id") val igdbId: Int? = null,
  val name: String,
  @SerialName("release_date") val releaseDate: String? = null,
  @SerialName("cover_url") val coverUrl: String? = null,
  @SerialName("background_url") val backgroundUrl: String? = null,
  @SerialName("estimate_hours") val estimateHours: Double? = null,
  @SerialName("remaining_hours") val remainingHours: Double? = null,
  val status: String? = null,
  @SerialName("in_collection") val inCollection: Boolean = false,
  val wishlist: Boolean = false,
  val priority: String? = null,
  val subgenre: Subgenre? = null,
  val tags: List<String> = emptyList(),
  val platform: String? = null,
  val summary: String? = null,
  val storyline: String? = null,
  val genres: List<String> = emptyList(),
  val themes: List<String> = emptyList(),
  val platforms: List<String> = emptyList(),
  /** Las mismas, con los nombres de la app (PS5, Switch, PC…). */
  @SerialName("igdb_platforms") val igdbPlatforms: List<String> = emptyList(),
  val developers: List<String> = emptyList(),
  val screenshots: List<String> = emptyList(),
  val videos: List<Video> = emptyList(),
  val similar: List<SimilarGame> = emptyList(),
  val rating: Double? = null,
  val hltb: Hltb = Hltb(),
  val entry: EntryOut? = null,
  val copies: List<CopyOut> = emptyList(),
  val lists: List<ListRef> = emptyList(),
  /** Dónde está: lane:C2 | list:3 | wishlist | null. */
  val place: String? = null,
  /** Es tuyo aunque no esté en la colección (Relleno, Reserva…): se le puede apuntar tiempo. */
  @SerialName("mine") val listed: Boolean = false,
  val relleno: Boolean = false,
  @SerialName("logged_hours") val loggedHours: Double = 0.0,
  val lane: LaneRef? = null,
  val deal: Deal? = null,
  val saga: SagaOut? = null,
) {
  val mine: Boolean
    get() = inCollection || listed

  /** Relleno fuera de los carriles: no tiene final, así que cuentan las horas jugadas y no las que quedan. */
  val endless: Boolean
    get() = relleno && (lane == null || lane.done)
}

@Serializable
data class SearchResult(
  @SerialName("igdb_id") val igdbId: Int,
  val name: String,
  @SerialName("release_date") val releaseDate: String? = null,
  @SerialName("cover_url") val coverUrl: String? = null,
  val platforms: List<String> = emptyList(),
  @SerialName("game_id") val gameId: Int? = null,
  @SerialName("in_collection") val inCollection: Boolean = false,
  val wishlist: Boolean = false,
  val lane: String? = null,
  @SerialName("hltb_main") val hltbMain: Double? = null,
)

@Serializable data class SearchOut(val results: List<SearchResult>)

@Serializable
data class DiscoverItem(
  @SerialName("igdb_id") val igdbId: Int,
  val name: String,
  @SerialName("release_date") val releaseDate: String? = null,
  @SerialName("cover_url") val coverUrl: String? = null,
  @SerialName("background_url") val backgroundUrl: String? = null,
  val platforms: List<String> = emptyList(),
  val summary: String? = null,
  @SerialName("game_id") val gameId: Int? = null,
  @SerialName("in_collection") val inCollection: Boolean = false,
  val wishlist: Boolean = false,
  @SerialName("hltb_main") val hltbMain: Double? = null,
  val cut: Int? = null,
  val price: Double? = null,
  val currency: String? = null,
  @SerialName("at_low") val atLow: Boolean = false,
) {
  fun asResult() =
    SearchResult(igdbId, name, releaseDate, coverUrl, platforms, gameId, inCollection, wishlist, null, hltbMain)
}

@Serializable
data class DiscoverSection(
  val key: String,
  val title: String,
  val subtitle: String? = null,
  val style: String = "covers",
  val items: List<DiscoverItem> = emptyList(),
)

@Serializable data class DiscoverOut(val igdb: Boolean = false, val sections: List<DiscoverSection> = emptyList())

/** Pendientes y Reserva: «Los siguientes», en tu orden, y el resto por lo que mejor encaja. */
@Serializable
data class ReserveOut(val next: List<GameCard> = emptyList(), val rest: List<GameCard> = emptyList(), val sagas: SagaSummary = SagaSummary())

/** Cuántas sagas tienes y en cuántas falta decir si importa el orden. */
@Serializable data class SagaSummary(val count: Int = 0, val undecided: Int = 0)

@Serializable data class SagaPlace(val id: Int, val name: String, val number: Int, val total: Int)

/** state: done | dropped | playing | next | waits | pending. */
@Serializable
data class SagaGame(
  val id: Int,
  val name: String,
  @SerialName("cover_url") val coverUrl: String? = null,
  @SerialName("release_date") val releaseDate: String? = null,
  val wishlist: Boolean = false,
  val state: String = "pending",
)

/** Una saga con sus juegos en orden. [ordered] null = por decidir si importa. */
@Serializable data class SagaOut(val id: Int, val name: String, val ordered: Boolean? = null, val games: List<SagaGame> = emptyList())

@Serializable
data class SuggestionsOut(
  val free: Int = 0,
  val playing: List<String> = emptyList(),
  @SerialName("frees_on") val freesOn: String? = null,
  val best: GameCard? = null,
  val criteria: List<CriterionOut> = emptyList(),
  val filters: List<CriterionFilter> = emptyList(),
)

@Serializable data class CriterionOut(val key: String, val title: String, val text: String, val game: GameCard)

@Serializable data class CriterionFilter(val key: String, val label: String, val title: String)

@Serializable data class SuggestionList(val count: Int = 0, val results: List<GameCard> = emptyList())

@Serializable data class GameListOut(val id: Int, val name: String, val role: String? = null, val games: Int = 0)

@Serializable
data class SettingsOut(
  @SerialName("hours_per_day") val hoursPerDay: Double,
  @SerialName("pace_mode") val paceMode: String = "fixed",
  @SerialName("real_hours_per_day") val realHoursPerDay: Double? = null,
  @SerialName("parallel_games") val parallelGames: Int = 2,
)

@Serializable
data class MetadataStatus(
  val running: Boolean = false,
  val done: Int = 0,
  val total: Int = 0,
  val failed: Int = 0,
  val current: String? = null,
  @SerialName("last_error") val lastError: String? = null,
  @SerialName("last_run") val lastRun: String? = null,
  val igdb: Boolean = false,
  val steamgriddb: Boolean = false,
  val hltb: Boolean = false,
)

// Peticiones

@Serializable
data class AddGameBody(
  @SerialName("igdb_id") val igdbId: Int? = null,
  val name: String? = null,
  val destination: String = "collection",
  @SerialName("lane_code") val laneCode: String? = null,
  @SerialName("list_id") val listId: Int? = null,
  val platform: String? = null,
  @SerialName("play_platform") val playPlatform: String? = null,
  val format: String? = null,
  val service: String? = null,
  @SerialName("subgenre_id") val subgenreId: Int? = null,
)

/** Lo que propone el servidor al añadir un juego: subgénero según IGDB y si cabe en un hueco de Carriles. */
@Serializable data class AddHints(val subgenre: SubgenreHint? = null, val slot: SlotHint? = null)

@Serializable data class SubgenreHint(val id: Int? = null, val label: String, val source: String = "igdb")

/** [code] es el hueco libre (null = todos ocupados); [warning], si repetiría subgénero con otro. */
@Serializable data class SlotHint(val code: String? = null, val free: Int = 0, val warning: String? = null)

@Serializable
data class FinishBody(
  val status: String = "terminado",
  @SerialName("hours_played") val hoursPlayed: Double? = null,
  val rating: Int? = null,
  val review: String? = null,
  @SerialName("finished_on") val finishedOn: String? = null,
)

@Serializable data class SagaBody(val ordered: Boolean? = null, @SerialName("game_ids") val gameIds: List<Int>? = null)

@Serializable data class NextBody(@SerialName("game_ids") val gameIds: List<Int>)

@Serializable
data class SettingsBody(
  @SerialName("hours_per_day") val hoursPerDay: Double? = null,
  @SerialName("pace_mode") val paceMode: String? = null,
  @SerialName("parallel_games") val parallelGames: Int? = null,
)

typealias ImportReport = JsonObject

@Serializable data class TagCount(val tag: String, val games: Int = 0)

@Serializable data class SubgenreBody(val family: String, val variant: String? = null)

@Serializable data class ListItemBody(@SerialName("game_id") val gameId: Int)

@Serializable data class ListBody(val name: String, val role: String? = null)

@Serializable data class CoverOption(val url: String, val thumb: String? = null, val source: String? = null, val label: String? = null)

@Serializable
data class CoversOut(
  val current: String? = null,
  val custom: Boolean = false,
  val options: List<CoverOption> = emptyList(),
  val error: String? = null,
)

@Serializable data class CoverBody(val url: String?)

@Serializable data class Clash(val lane: String, val game: String, val family: String? = null)

@Serializable
data class Deal(
  val price: Double? = null,
  val regular: Double? = null,
  val cut: Int? = null,
  val currency: String? = null,
  val shop: String? = null,
  val url: String? = null,
  val low: Double? = null,
  @SerialName("at_low") val atLow: Boolean = false,
  @SerialName("itad_url") val itadUrl: String? = null,
)

@Serializable data class DealGame(val id: Int, val name: String, @SerialName("cover_url") val coverUrl: String? = null, val deal: Deal? = null)

@Serializable data class DealsOut(val configured: Boolean = false, val country: String? = null, val games: List<DealGame> = emptyList())

@Serializable data class NameCount(val name: String, val games: Int = 0)

@Serializable data class PlatformsOut(val platforms: List<NameCount> = emptyList(), val services: List<NameCount> = emptyList())

@Serializable
data class StatsTotals(
  val collection: Int = 0,
  val pending: Int = 0,
  val playing: Int = 0,
  val finished: Int = 0,
  val abandoned: Int = 0,
  val paused: Int = 0,
  val wishlist: Int = 0,
  @SerialName("hours_left") val hoursLeft: Double = 0.0,
  @SerialName("hours_played") val hoursPlayed: Double = 0.0,
)

@Serializable
data class SubgenreStat(
  val label: String,
  val id: Int? = null,
  val pending: Int = 0,
  val finished: Int = 0,
  @SerialName("hours_left") val hoursLeft: Double = 0.0,
  @SerialName("hours_played") val hoursPlayed: Double = 0.0,
)

@Serializable data class YearStat(val year: Int, val finished: Int = 0, val hours: Double = 0.0)

@Serializable data class MonthStat(val month: String, val backlog: Int = 0, val finished: Int = 0)

@Serializable
data class StatsOut(
  val totals: StatsTotals = StatsTotals(),
  @SerialName("by_subgenre") val bySubgenre: List<SubgenreStat> = emptyList(),
  @SerialName("by_year") val byYear: List<YearStat> = emptyList(),
  @SerialName("by_platform") val byPlatform: List<NameCount> = emptyList(),
  val evolution: List<MonthStat> = emptyList(),
  /** Juegos por jugar sin duración de HowLongToBeat. */
  val durations: List<DurationGap> = emptyList(),
)

@Serializable data class DurationGap(val key: String, val label: String, val games: Int = 0)

/** [replace]: con los huecos llenos, el juego que vuelve a su lista. */
@Serializable data class EnterBody(@SerialName("game_id") val gameId: Int, val active: Boolean = false, val replace: Int? = null)

@Serializable
data class StoreGame(val id: Int, val store: String, val name: String, val url: String? = null)

@Serializable
data class StoreGamesOut(
  val steam: Boolean = false,
  @SerialName("last_error") val lastError: String? = null,
  val games: List<StoreGame> = emptyList(),
  val new: Int? = null,
)

// --- Fase 2: Relleno y objetivos ---

@Serializable
data class TrackerItem(
  val id: Int,
  val section: String? = null,
  val name: String,
  val note: String? = null,
  val status: String = "pendiente",
  val level: Int? = null,
  val target: Int? = null,
  val position: Int = 0,
  /** Diversión del 1 al 10. */
  val `fun`: Int? = null,
  /** Con nivel máximo (FF14): meta de la fase en curso, o cerrada (al máximo / cerrada en 90). */
  val goal: Int? = null,
  @SerialName("goal_label") val goalLabel: String? = null,
  val closed: Boolean? = null,
  @SerialName("closed_label") val closedLabel: String? = null,
)

@Serializable
data class Tracker(
  val id: Int,
  val title: String,
  val kind: String = "checklist",
  val notes: String? = null,
  @SerialName("rotation_week") val rotationWeek: Int? = null,
  @SerialName("daily_goal") val dailyGoal: String? = null,
  val archived: Boolean = false,
  /** Nivel máximo de la expansión actual (FF14). */
  @SerialName("level_cap") val levelCap: Int? = null,
  /** Al pausarlo sin ningún progreso se quita (vuelve a «Relleno sin seguimiento»). */
  val removed: Boolean = false,
  val game: GameCard? = null,
  val done: Int = 0,
  val total: Int = 0,
  /** Qué cuentan done y total si no son los elementos: «pasos». */
  val unit: String? = null,
  val next: TrackerItem? = null,
  val items: List<TrackerItem> = emptyList(),
  /** Datos de la API del juego (FF14, GW2, WoW), si está conectado. */
  val profile: GameProfile? = null,
  /** Plan por fases y paso a paso, si lo tiene. */
  val plan: Plan? = null,
  val trophies: List<TrophySet> = emptyList(),
)

@Serializable
data class PlanTargetOut(
  val id: Int,
  @SerialName("item_id") val itemId: Int,
  val name: String,
  val section: String? = null,
  val level: Int? = null,
  val `fun`: Int? = null,
  val target: Int? = null,
  val order: Int? = null,
  val done: Boolean = false,
  /** Le toca según el paso a paso (aunque ya haya llegado a la meta de la fase). */
  val next: Boolean = false,
  @SerialName("step_text") val stepText: String? = null,
)

@Serializable
data class PlanPhaseOut(
  val id: Int,
  val number: Int = 0,
  val title: String = "",
  val rule: String? = null,
  val target: Int? = null,
  val done: Boolean = false,
  val progress: List<Int> = listOf(0, 0),
  val targets: List<PlanTargetOut> = emptyList(),
  @SerialName("auto_order") val autoOrder: Boolean = false,
)

@Serializable data class PlanBlock(val name: String? = null, val current: Int? = null, val phases: List<PlanPhaseOut> = emptyList())

@Serializable
data class PlanStepOut(val id: Int, val number: Int = 0, val phase: String? = null, val who: String? = null, val text: String = "", val done: Boolean = false)

@Serializable
data class Plan(
  val blocks: List<PlanBlock> = emptyList(),
  val steps: List<PlanStepOut> = emptyList(),
  @SerialName("next_step") val nextStep: Int? = null,
  @SerialName("steps_done") val stepsDone: Int = 0,
)

@Serializable data class ProfileFact(val label: String, val value: String)

@Serializable
data class ProfileCharacter(
  val name: String? = null,
  val level: Int? = null,
  val line: String? = null,
  val extra: String? = null,
  val image: String? = null,
  /** Página del personaje (armería de WoW), si la hay. */
  val url: String? = null,
  /** Más datos al tocarlo (especialización, oficios, gremio...). */
  val details: List<ProfileFact> = emptyList(),
)

@Serializable data class ProfileBar(val group: String = "", val name: String, val level: Int = 0, val progress: Double? = null)

@Serializable
data class GameProfile(
  val source: String = "",
  val title: String? = null,
  val subtitle: String? = null,
  val image: String? = null,
  val url: String? = null,
  val facts: List<ProfileFact> = emptyList(),
  val characters: List<ProfileCharacter> = emptyList(),
  val bars: List<ProfileBar> = emptyList(),
  @SerialName("updated_at") val updatedAt: String? = null,
)

@Serializable
data class TodayRow(
  val key: String,
  val kind: String,
  val game: String,
  @SerialName("game_id") val gameId: Int? = null,
  @SerialName("tracker_id") val trackerId: Int? = null,
  @SerialName("cover_url") val coverUrl: String? = null,
  val badge: String? = null,
  val goal: String,
  val detail: String? = null,
  val done: Boolean = false,
)

@Serializable data class TodayOut(val today: List<TodayRow> = emptyList(), val rotated: Boolean = false)

@Serializable data class Rotation(val weeks: Int = 0, val current: Int? = null)

@Serializable
data class UntrackedGame(
  val id: Int,
  val name: String,
  val list: String? = null,
  @SerialName("cover_url") val coverUrl: String? = null,
)

@Serializable
data class RellenoOut(
  val rotation: Rotation = Rotation(),
  @SerialName("this_week") val thisWeek: List<Tracker> = emptyList(),
  val daily: List<Tracker> = emptyList(),
  val trackers: List<Tracker> = emptyList(),
  val untracked: List<UntrackedGame> = emptyList(),
  val today: List<TodayRow> = emptyList(),
)

@Serializable data class GoalGame(val id: Int, val name: String, @SerialName("cover_url") val coverUrl: String? = null)

@Serializable
data class Goal(
  val id: Int,
  val year: Int,
  val month: Int? = null,
  val category: String = "Backlog",
  val text: String,
  val done: Boolean = false,
  val game: GoalGame? = null,
)

@Serializable data class GoalMonth(val month: Int, val goals: List<Goal> = emptyList(), val done: Int = 0)

@Serializable
data class GoalsOut(
  val year: Int,
  val years: List<Int> = emptyList(),
  val annual: List<Goal> = emptyList(),
  val months: List<GoalMonth> = emptyList(),
  val categories: List<String> = emptyList(),
)

@Serializable data class RotationBody(val weeks: Int, val current: Int? = null)

@Serializable data class NewTrackerBody(val game_id: Int, val kind: String = "checklist", val title: String? = null)

@Serializable
data class NewTrackerItemBody(
  val name: String,
  val section: String? = null,
  val note: String? = null,
  val level: Int? = null,
  val target: Int? = null,
)

@Serializable
data class NewGoalBody(val year: Int, val month: Int? = null, val category: String, val text: String)

@Serializable data class IdsBody(val ids: List<Int>)

@Serializable
data class IntegrationsOut(
  @SerialName("ff14_lodestone_id") val ff14LodestoneId: String = "",
  @SerialName("wow_realm") val wowRealm: String = "",
  @SerialName("wow_retail_characters") val wowRetailCharacters: String = "",
  @SerialName("warframe_name") val warframeName: String = "",
  @SerialName("hsr_uid") val hsrUid: String = "",
  val gw2: Boolean = false,
  val blizzard: Boolean = false,
  @SerialName("last_sync") val lastSync: String? = null,
  val running: Boolean = false,
  val results: Map<String, JsonObject> = emptyMap(),
  @SerialName("stores_sync") val storesSync: StoresSync? = null,
)

@Serializable
data class StoresSync(
  @SerialName("ago_minutes") val agoMinutes: Int? = null,
  @SerialName("next_in_minutes") val nextInMinutes: Int? = null,
  @SerialName("every_hours") val everyHours: Int = 6,
)

@Serializable
data class IntegrationsBody(
  @SerialName("ff14_lodestone_id") val ff14LodestoneId: String,
  @SerialName("wow_realm") val wowRealm: String,
  @SerialName("wow_retail_characters") val wowRetailCharacters: String,
  @SerialName("warframe_name") val warframeName: String? = null,
  @SerialName("hsr_uid") val hsrUid: String? = null,
)


/** Lista de juegos filtrada que se abre al tocar un subgénero, una plataforma, un año… */
@Serializable
data class GameFilter(
  val title: String,
  val view: String = "collection",
  val subgenreId: Int? = null,
  val platform: String? = null,
  val service: String? = null,
  val genre: String? = null,
  val tag: String? = null,
  val year: Int? = null,
  /** "2026-05": terminados ese mes. */
  val month: String? = null,
  /** «Dónde juegas»: plataforma donde lo juegas. */
  val playedOn: String? = null,
  /** Solo los que tienen una plataforma en la que IGDB dice que no salió. */
  val platformMismatch: Boolean = false,
  /** Por jugar y sin duración de HowLongToBeat: "none", "imported" o "igdb". */
  val duration: String? = null,
)


// ---------------------------------------------------------------- Sesiones y años

@Serializable
data class PlaySessionOut(
  val id: Int,
  @SerialName("game_id") val gameId: Int,
  val game: String,
  val day: String,
  val minutes: Int,
  val note: String? = null,
  val source: String = "manual",
  val confirmed: Boolean = true,
)

@Serializable
data class SessionsOut(
  val sessions: List<PlaySessionOut> = emptyList(),
  @SerialName("total_minutes") val totalMinutes: Int? = null,
  @SerialName("next_step") val nextStep: String? = null,
)

/** Lo jugado esta semana según Steam y PlayStation frente a lo apuntado. */
@Serializable
data class PlayedCheck(
  val steam: Boolean = false,
  val psn: Boolean = false,
  val syncing: Boolean = false,
  val errors: List<String> = emptyList(),
  val games: List<PlayedGame> = emptyList(),
)

@Serializable data class GameRef(val id: Int, val name: String)

@Serializable
data class PlayedGame(
  /** Sin él, es un juego de la tienda sin enlazar con ninguno tuyo. */
  @SerialName("game_id") val gameId: Int? = null,
  @SerialName("store_game_id") val storeGameId: Int? = null,
  val suggested: GameRef? = null,
  val stores: List<String> = emptyList(),
  val name: String,
  @SerialName("last_played") val lastPlayed: String,
  @SerialName("logged_day") val loggedDay: Int = 0,
  val pending: List<PlaySessionOut> = emptyList(),
  /** Minutos de las dos últimas semanas según Steam, los apuntados en ellas y los que faltan. */
  val recent: Int? = null,
  @SerialName("logged_recent") val loggedRecent: Int = 0,
  val missing: Int = 0,
)

@Serializable
data class SessionBody(
  @SerialName("game_id") val gameId: Int,
  val minutes: Int,
  val day: String? = null,
  val note: String? = null,
  @SerialName("plan_step") val planStep: Boolean = false,
)

@Serializable data class WeekHours(val start: String, val hours: Double, val games: List<GameHours> = emptyList())
@Serializable data class MonthHours(val month: String, val hours: Double)
@Serializable data class GameHours(@SerialName("game_id") val gameId: Int, val name: String, val hours: Double)
@Serializable data class Pace(val mode: String = "fixed", val fixed: Double = 2.0, val real: Double? = null)

@Serializable
data class SessionsSummary(
  val weeks: List<WeekHours> = emptyList(),
  val months: List<MonthHours> = emptyList(),
  @SerialName("top_games") val topGames: List<GameHours> = emptyList(),
  val pace: Pace = Pace(),
)

@Serializable data class LabelCount(val label: String, val games: Int)

@Serializable
data class YearSummary(
  val year: Int,
  val finished: Int = 0,
  val completed: Int = 0,
  val hours: Double = 0.0,
  @SerialName("session_hours") val sessionHours: Double = 0.0,
  @SerialName("avg_rating") val avgRating: Double? = null,
  @SerialName("top_subgenres") val topSubgenres: List<LabelCount> = emptyList(),
)

/** Un mes del historial. En [games], hoursPlayed son las horas de ese mes. */
@Serializable
data class MonthDetail(
  val month: String,
  val hours: Double = 0.0,
  val days: Int = 0,
  val games: List<GameCard> = emptyList(),
  val finished: List<GameCard> = emptyList(),
  val sessions: List<PlaySessionOut> = emptyList(),
  val trophies: List<MonthTrophies> = emptyList(),
  /** El mes anterior y el siguiente que tienen algo. */
  val prev: String? = null,
  val next: String? = null,
  @SerialName("year_only") val yearOnly: Int = 0,
)

/** Un juego de Steam o PlayStation con horas, sin enlazar todavía. */
@Serializable data class StoreHours(val id: Int, val store: String, val name: String, val platform: String? = null, val hours: Double = 0.0)

/** «¿Es este?»: un juego tuyo sin horas y el de la tienda que podría ser. */
@Serializable data class StoreProposal(val game: GameCard, val store: StoreHours)

@Serializable data class Longest(val name: String, val hours: Double? = null)

@Serializable
data class YearDetail(
  val year: Int,
  val games: List<GameCard> = emptyList(),
  val best: List<String> = emptyList(),
  val longest: Longest? = null,
)

@Serializable data class Backdrop(val url: String? = null, @SerialName("game_id") val gameId: Int? = null, val name: String? = null)


/** Avisos ya dados, para volver a verlos. */
@Serializable data class NoticesOut(val unseen: Int = 0, val items: List<NoticeOut> = emptyList())

/** [kind]: low (mínimo histórico), release (lanzamiento), alert (fallo del servidor) o store (compra nueva). */
@Serializable
data class NoticeOut(
  val id: Int,
  val kind: String,
  val title: String,
  val text: String = "",
  @SerialName("game_id") val gameId: Int? = null,
  @SerialName("cover_url") val coverUrl: String? = null,
  @SerialName("created_at") val createdAt: String? = null,
  val active: Boolean = true,
  val seen: Boolean = true,
)

/** Aviso que tienes que resolver tú (p. ej. renovar el NPSSO de PlayStation). */
@Serializable
data class AlertOut(
  val key: String,
  val title: String,
  val text: String,
  val since: String? = null,
)


@Serializable
data class RetroInfo(
  val title: String? = null,
  val console: String? = null,
  val achieved: Int = 0,
  val total: Int = 0,
  val percent: Int? = null,
  @SerialName("last_played") val lastPlayed: String? = null,
  val presence: String? = null,
  val url: String? = null,
)

/** Tu historial con un juego: lo que dan las tiendas, los trofeos y tus sesiones. */
@Serializable
data class GameHistory(
  @SerialName("started_on") val startedOn: String? = null,
  /** De dónde sale: PlayStation, Steam, «primer logro», «manual»... */
  @SerialName("started_from") val startedFrom: String? = null,
  @SerialName("last_on") val lastOn: String? = null,
  val plays: Int? = null,
)

/** Trofeos o logros de un juego en un sitio. En counts, conseguidos y totales de cada metal (solo PlayStation). */
@Serializable
data class TrophySet(
  val id: Int,
  val store: String,
  val name: String = "",
  val platform: String? = null,
  val earned: Int = 0,
  val total: Int? = null,
  val counts: Map<String, List<Int>> = emptyMap(),
  val award: String? = null,
  @SerialName("last_on") val lastOn: String? = null,
  val url: String? = null,
  // Solo al pedir la lista completa
  val items: List<Trophy> = emptyList(),
  val error: String? = null,
)

@Serializable
data class Trophy(
  val name: String,
  val detail: String? = null,
  val icon: String? = null,
  /** platinum, gold, silver o bronze. */
  val type: String? = null,
  val hidden: Boolean = false,
  val dlc: Boolean = false,
  /** Porcentaje de jugadores que lo tienen. */
  val rarity: Double? = null,
  val earned: Boolean = false,
  val day: String? = null,
  // Según lo que dé cada sitio
  val id: String? = null,
  val points: Int? = null,
  /** Cuánto llevas y cuánto hace falta. */
  val progress: List<Int>? = null,
  val category: String? = null,
  val reward: String? = null,
  /** Se puede perder si no se consigue en su momento (lo avisa RetroAchievements). */
  val missable: Boolean = false,
  /** La descripción de WoW y FF14 se pide aparte: false = todavía no se ha pedido. */
  val asked: Boolean = false,
)

@Serializable data class MonthTrophies(val game: GameCard, val earned: Int = 0)

@Serializable
data class TrophySummary(
  val stores: List<TrophyStore> = emptyList(),
  val recent: List<RecentTrophy> = emptyList(),
  /** Juegos de los que aún falta bajar la lista. */
  val waiting: Int = 0,
  val error: String? = null,
)

@Serializable
data class TrophyStore(
  val store: String,
  val earned: Int = 0,
  val games: Int = 0,
  val complete: Int = 0,
  val counts: Map<String, Int> = emptyMap(),
)

@Serializable
data class RecentTrophy(
  @SerialName("game_id") val gameId: Int,
  val game: String,
  val name: String,
  val icon: String? = null,
  val type: String? = null,
  val day: String,
  @SerialName("set_id") val setId: Int? = null,
  val store: String = "",
  val url: String? = null,
  val item: Trophy? = null,
)

/** Terminado del que solo se sabe el año, con el día que sale de tus trofeos. */
@Serializable data class FinishProposal(val game: GameCard, val day: String, val why: String)

@Serializable data class FinishDatesBody(val accept: List<Int> = emptyList(), val refuse: List<Int> = emptyList())

@Serializable
data class LatestVersion(
  val code: Int,
  val name: String,
  @SerialName("apk_url") val apkUrl: String? = null,
  @SerialName("page_url") val pageUrl: String? = null,
  val notes: String = "",
)

@Serializable data class VersionOut(val latest: LatestVersion? = null, @SerialName("web_code") val webCode: Int? = null)
