"""Modelo de datos.

Un juego (Game) guarda los datos públicos (IGDB, HLTB, SteamGridDB) y lo que el
usuario sabe de él (Entry). Las copias (Copy) dicen dónde lo tiene y dónde lo
juega. Los carriles (Lane) son los huecos de "jugando", con un juego cada uno (LaneItem); se rellenan desde la Reserva.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum
from typing import Optional

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


class Status(str, Enum):
    pendiente = "pendiente"
    jugando = "jugando"
    pausado = "pausado"
    terminado = "terminado"
    completado = "completado"
    abandonado = "abandonado"


class Game(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    igdb_id: Optional[int] = Field(default=None, index=True, unique=True)
    name: str = Field(index=True)
    release_date: Optional[date] = None
    # Si este juego viene dentro de un pack o es un DLC: el juego "padre".
    part_of_id: Optional[int] = Field(default=None, index=True)

    # Datos de IGDB (caché).
    summary: Optional[str] = None
    storyline: Optional[str] = None
    cover_url: Optional[str] = None
    # Portada elegida a mano; manda sobre las automáticas y no se pisa al refrescar.
    custom_cover_url: Optional[str] = None
    background_url: Optional[str] = None
    genres: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    themes: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    platforms: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    developers: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    screenshots: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    # [{"youtube_id": "...", "name": "..."}]
    videos: list[dict] = Field(default_factory=list, sa_column=Column(JSON))
    # [{"igdb_id": 1, "name": "...", "cover_url": "..."}]
    similar: list[dict] = Field(default_factory=list, sa_column=Column(JSON))
    rating: Optional[float] = None
    igdb_fetched_at: Optional[datetime] = None
    # Series de IGDB a las que pertenece: [{"id": 1, "name": "Danganronpa"}]. None = sin preguntar
    collections: Optional[list[dict]] = Field(default=None, sa_column=Column(JSON))
    # Su saga en la app (sagas.py), el puesto si lo has puesto tú y si la has elegido a mano
    saga_id: Optional[int] = Field(default=None, index=True)
    saga_order: Optional[int] = None
    saga_fixed: Optional[bool] = None

    # Duraciones en horas (HLTB, o IGDB como respaldo).
    hltb_id: Optional[int] = None
    hltb_main: Optional[float] = None
    hltb_extra: Optional[float] = None
    hltb_complete: Optional[float] = None
    hltb_source: Optional[str] = None  # "hltb" | "igdb"
    hltb_fetched_at: Optional[datetime] = None

    # Arte de SteamGridDB, si hay clave.
    grid_url: Optional[str] = None
    hero_url: Optional[str] = None
    sgdb_fetched_at: Optional[datetime] = None
    # RoMM: la ROM que tienes de este juego (id y plataforma en RoMM)
    romm_id: Optional[int] = None
    romm_platform: Optional[str] = None

    # Precio en IsThereAnyDeal (solo wishlist): {"price", "regular", "cut", "currency", "shop", "url", "low", "low_shop"}
    itad_id: Optional[str] = None
    itad_slug: Optional[str] = None
    deal: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    deal_fetched_at: Optional[datetime] = None


class Saga(SQLModel, table=True):
    """Juegos que van juntos. `ordered`: si hay que jugarlos en orden (None = por decidir)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    igdb_id: Optional[int] = Field(default=None, index=True, unique=True)
    ordered: Optional[bool] = None


class Subgenre(SQLModel, table=True):
    """Subgénero en dos niveles: familia (JRPG) y variante opcional (moderno)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    family: str = Field(index=True)
    variant: Optional[str] = None
    color: Optional[str] = None

    @property
    def label(self) -> str:
        return f"{self.family} · {self.variant}" if self.variant else self.family


class Entry(SQLModel, table=True):
    """Lo que el usuario sabe de un juego. Uno por juego."""

    id: Optional[int] = Field(default=None, primary_key=True)
    game_id: int = Field(foreign_key="game.id", unique=True, index=True)
    in_collection: bool = False
    wishlist: bool = False
    favourite: bool = False
    preorder: bool = False
    status: Status = Status.pendiente
    subgenre_id: Optional[int] = Field(default=None, foreign_key="subgenre.id")
    tags: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    priority: Optional[str] = None  # Alta, Media, Baja
    hours_played: float = 0.0
    # Estimación en horas. Escrita en la app (estimate_manual) manda; la importada solo cubre lo que HLTB no tiene.
    estimate_hours: Optional[float] = None
    estimate_manual: Optional[bool] = None
    # Qué duración de HowLongToBeat cuenta: None = historia | "extra" (historia + extras) | "complete" (todo)
    duration_goal: Optional[str] = None
    # Empezado: puesto a mano; si no, sale de las tiendas, los logros o las sesiones (history.py)
    started_on: Optional[date] = None
    completion_date: Optional[date] = None
    # Tu nota en medias estrellas: 1..10 (10 = cinco estrellas) y un comentario opcional.
    rating: Optional[int] = None
    review: Optional[str] = None
    notes: Optional[str] = None
    added_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    # De dónde salen las horas jugadas: None = automático (de la tienda si está enlazado), "manual".
    playtime_source: Optional[str] = None



class Copy(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    entry_id: int = Field(foreign_key="entry.id", index=True)
    platform: Optional[str] = None  # donde lo tienes (PS5, Steam...)
    play_platform: Optional[str] = None  # donde lo juegas (Steam Deck, Retroid...)
    format: Optional[str] = None  # Digital | Physical
    service: Optional[str] = None  # PSN, Steam, Nintendo eShop...
    kind: str = "principal"  # principal | dlc | bundled
    edition: Optional[str] = None


class GameList(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)
    # Algunas tienen un papel especial. Los huecos de Carriles se rellenan de Pendientes (lo prioritario) y Reserva (para después).
    role: Optional[str] = None  # pendientes | reserva | relleno | abandonados
    external_id: Optional[str] = None


class ListItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    list_id: int = Field(foreign_key="gamelist.id", index=True)
    game_id: int = Field(foreign_key="game.id", index=True)
    position: int = 0
    notes: Optional[str] = None
    # Solo en Pendientes y Reserva: puesto en «Los siguientes» (1 = el primero). Vacío = lo ordena la app
    pinned: Optional[int] = None
    # Venía de la cola de un carril (cuando cada uno tenía la suya): en qué orden te iba a tocar
    queued: Optional[int] = None


class Lane(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)  # C1..C6
    name: Optional[str] = None
    position: int = 0
    color: Optional[str] = None


class LaneItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    lane_id: int = Field(foreign_key="lane.id", index=True)
    game_id: int = Field(foreign_key="game.id", index=True)
    position: int = 0
    done: bool = False
    done_at: Optional[date] = None
    notes: Optional[str] = None
    # De qué lista salió (Pendientes o Reserva), para devolverlo ahí. Vacío = Pendientes
    from_list: Optional[int] = None


class PlaySession(SQLModel, table=True):
    """Una sesión de juego: qué día, cuánto y una nota opcional («capítulo 4»)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    game_id: int = Field(foreign_key="game.id", index=True)
    day: date = Field(index=True)
    minutes: int = 0
    note: Optional[str] = None
    # manual | tiendas (propuesta a partir de las horas de Steam/PSN)
    source: str = "manual"
    # Las propuestas de tiendas esperan a que digas sí o no
    confirmed: bool = True
    # Si al apuntarla se sumaron las horas al juego (para restarlas al borrarla)
    added_hours: bool = False
    created_at: datetime = Field(default_factory=utcnow)


class AppSetting(SQLModel, table=True):
    key: str = Field(primary_key=True)
    value: str


class StoreGame(SQLModel, table=True):
    """Juegos de tus tiendas (Steam), para avisarte de las compras nuevas."""

    id: Optional[int] = Field(default=None, primary_key=True)
    store: str = Field(index=True)  # steam
    store_id: str = Field(index=True)
    name: str
    first_seen: datetime = Field(default_factory=utcnow)
    # baseline: ya estaba al conectar la tienda; no se avisa.
    baseline: bool = False
    # handled: ya decidiste (añadido o ignorado).
    handled: bool = False
    # Plataforma según la tienda (PC para Steam; PS4 o PS5 para PlayStation).
    platform: Optional[str] = None
    # Horas jugadas según la tienda y juego de la colección al que corresponde.
    playtime_minutes: Optional[int] = None
    # Hasta qué minuto de `playtime_minutes` ya se ha tenido en cuenta para proponer sesiones.
    seen_minutes: Optional[int] = None
    # Minutos de las dos últimas semanas (solo Steam)
    recent_minutes: Optional[int] = None
    game_id: Optional[int] = Field(default=None, index=True)
    # Primer y último día que jugaste y cuántas veces lo abriste, según la tienda (Steam no da las veces)
    first_played: Optional[date] = None
    last_played: Optional[date] = None
    play_count: Optional[int] = None
    # Lista de trofeos de PlayStation de este juego (NPWR...); vacío = ya preguntado y no tiene
    trophy_set: Optional[str] = None


class TrophySet(SQLModel, table=True):
    """Trofeos o logros de un juego en un sitio: PlayStation, Steam, RetroAchievements o un MMO."""

    id: Optional[int] = Field(default=None, primary_key=True)
    store: str = Field(index=True)  # psn | steam | retro | ff14 | wow | wow_forever | gw2 | warframe
    store_id: str = Field(index=True)  # NPWR..., appid, id de RetroAchievements, personaje de FF14 o «account»
    service: Optional[str] = None  # PSN: «trophy» (PS3, PS4, Vita) o «trophy2» (PS5), hace falta al pedir la lista
    name: str
    platform: Optional[str] = None
    game_id: Optional[int] = Field(default=None, index=True)
    earned: int = 0
    total: Optional[int] = None  # None = no se sabe cuántos hay (MMO); 0 = no tiene logros
    # Solo PlayStation: {"platinum": [0, 1], "gold": [2, 3]...} = conseguidos y totales
    counts: dict = Field(default_factory=dict, sa_column=Column(JSON))
    # RetroAchievements: beaten-softcore | beaten-hardcore | completed | mastered, y desde cuándo
    award: Optional[str] = None
    award_on: Optional[date] = None
    first_on: Optional[date] = None
    last_on: Optional[date] = None
    # {"2024-05-03": 2}: cuántos cada día
    days: dict = Field(default_factory=dict, sa_column=Column(JSON))
    # [{"name", "detail", "icon", "type", "hidden", "dlc", "rarity", "earned", "day"}] y lo que dé cada sitio (ver history._item)
    items: list[dict] = Field(default_factory=list, sa_column=Column(JSON))
    # Cambia cuando hay algo nuevo; la lista se vuelve a pedir si no coincide con la última pedida
    signature: Optional[str] = None
    fetched: Optional[str] = None


class Notice(SQLModel, table=True):
    """Aviso ya dado (mínimo histórico, lanzamiento, fallo del servidor, compra nueva), para verlo después."""

    id: Optional[int] = Field(default=None, primary_key=True)
    kind: str  # low | release | alert | store
    key: str = Field(index=True)  # identifica el aviso para no repetirlo
    title: str
    text: str = ""
    game_id: Optional[int] = None
    created_at: datetime = Field(default_factory=utcnow)
    active: bool = True  # sigue siendo verdad (el precio sigue en mínimo, el fallo sin arreglar…)
    seen: bool = False


# --- Fase 2: Relleno (checklists de MMO y gachas) y objetivos ---


class Tracker(SQLModel, table=True):
    """Progreso de un juego de Relleno: expansiones, zonas, capítulos o personajes con nivel."""

    id: Optional[int] = Field(default=None, primary_key=True)
    game_id: int = Field(foreign_key="game.id", index=True)
    title: Optional[str] = None  # por defecto, el nombre del juego
    kind: str = "checklist"  # checklist | levels
    notes: Optional[str] = None
    # Rotación semanal: en qué semana del ciclo le toca (1..N). None = fuera de la rotación.
    rotation_week: Optional[int] = None
    # Objetivo diario (p. ej. "1 nivel", "Planning WoW").
    daily_goal: Optional[str] = None
    position: int = 0
    archived: bool = False
    # Nivel máximo de la expansión actual (FF14: 100). Cada clase sube hasta ahí y se da por cerrada.
    level_cap: Optional[int] = None
    created_at: datetime = Field(default_factory=utcnow)


class TrackerItem(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    tracker_id: int = Field(foreign_key="tracker.id", index=True)
    position: int = 0
    section: Optional[str] = None  # expansión, volumen, rol...
    name: str
    note: Optional[str] = None
    status: str = "pendiente"  # pendiente | en_curso | hecho | descartado
    level: Optional[int] = None  # nivel actual (personajes, clases)
    target: Optional[int] = None  # nivel meta
    # Cerrada al llegar al máximo de su momento (p. ej. 90): no se retoma al subir el máximo
    capped_at: Optional[int] = None
    # Diversión del 1 al 10 (como en el Excel), con color de rojo a verde
    fun: Optional[int] = None
    updated_at: datetime = Field(default_factory=utcnow)


class Goal(SQLModel, table=True):
    """Objetivo de un mes (month 1-12) o del año entero (month None)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    year: int = Field(index=True)
    month: Optional[int] = Field(default=None, index=True)
    category: str = "Backlog"  # Backlog | Relleno | Con ganas | lo que quieras
    text: str
    game_id: Optional[int] = Field(default=None, foreign_key="game.id")
    done: bool = False
    position: int = 0
    created_at: datetime = Field(default_factory=utcnow)


class PlanPhase(SQLModel, table=True):
    """Fase de un plan (FF14 por clases, WoW Forever por personajes). Las fases de un mismo bloque van en orden."""

    id: Optional[int] = Field(default=None, primary_key=True)
    tracker_id: int = Field(foreign_key="tracker.id", index=True)
    block: Optional[str] = None  # FF14: "Fases 1-6" / "Fases 7-12"; None = un solo bloque
    number: int = 0
    title: str = ""
    rule: Optional[str] = None  # cómo se juega esta fase
    target: Optional[int] = None  # meta común (WoW: todos a 20)
    done: bool = False  # marcada a mano como cumplida


class PlanTarget(SQLModel, table=True):
    """Objetivo de un elemento del seguimiento en una fase: nivel y orden."""

    id: Optional[int] = Field(default=None, primary_key=True)
    phase_id: int = Field(foreign_key="planphase.id", index=True)
    item_id: int = Field(foreign_key="trackeritem.id", index=True)
    target: Optional[int] = None
    order: Optional[int] = None
    done: bool = False  # marcado como OK aunque el nivel no llegue (o N/A)
    skip: bool = False  # N/A: esta clase no juega esta fase
    prev_level: Optional[int] = None  # nivel que tenía si marcarlo se lo subió (para deshacer)


class PlanStep(SQLModel, table=True):
    """Paso a paso: qué hacer en cada sesión."""

    id: Optional[int] = Field(default=None, primary_key=True)
    tracker_id: int = Field(foreign_key="tracker.id", index=True)
    number: int = 0
    phase: Optional[str] = None
    who: Optional[str] = None
    text: str = ""
    done: bool = False
    done_at: Optional[datetime] = None
    # Qué lo cerró si no fue a mano ("nivel", "fase:objetivo"): al deshacer eso, se reabre
    closed_by: Optional[str] = None
    prev_level: Optional[int] = None  # nivel que tenía el personaje si completarlo se lo subió (para deshacer)
