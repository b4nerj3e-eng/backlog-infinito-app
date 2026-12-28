"""Operaciones comunes sobre juegos, fichas y subgéneros."""
from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Optional

from sqlmodel import Session, select

from .models import Copy, Entry, Game, GameList, ListItem, Status, Subgenre, utcnow

# Subgéneros que usa el Excel de carriles: nombre -> (familia, variante).
EXCEL_SUBGENRES: dict[str, tuple[str, Optional[str]]] = {
    "JRPG moderno": ("JRPG", None),  # Ardiel (17 dic): todos los JRPG en uno
    "JRPG clásico (retro)": ("JRPG", None),
    "JRPG clásico (PS3/360)": ("JRPG", None),
    "WRPG / CRPG": ("WRPG / CRPG", None),
    "SRPG / Táctico": ("SRPG / Táctico", None),
    "Dungeon crawler (DRPG)": ("Dungeon crawler", None),
    "Acción / Action RPG": ("Acción / Action RPG", None),
    "Acción / Aventura": ("Acción / Aventura", None),
    "Visual novel / Narrativa": ("Visual novel / Narrativa", None),
    "Mundo abierto / AAA": ("Mundo abierto / AAA", None),
}

# Etiquetas de Infinite Backlog que hacen de subgénero.
TAG_SUBGENRES: dict[str, tuple[str, Optional[str]]] = {
    "JRPG": ("JRPG", None),
    "WRPG": ("WRPG / CRPG", None),
    "CRPG": ("WRPG / CRPG", None),
    "SRPG": ("SRPG / Táctico", None),
    "DRPG": ("Dungeon crawler", None),
    "VN": ("Visual novel / Narrativa", None),
    "Otros": ("Otros", None),
}

_ARTICLES = re.compile(r"^(the|a|an)\s+")
_NON_WORD = re.compile(r"[^a-z0-9]+")


_MARKS = re.compile("[™®©℠]")
_EDITION = re.compile(
    r"[\s:,\-–—(]+(?:(?:the|\d+th|complete|definitive|deluxe|ultimate|gold|enhanced|premium|standard|special|legendary|royal|"
    r"extended|digital|launch|day one|anniversary|collector'?s|game of the year|goty)\s+)+edition\)?\s*$"
    r"|[\s:,\-–—(]+director'?s cut\)?\s*$"
    r"|[\s:,\-–—(]+(?:goty|game of the year)\)?\s*$"
    r"|[\s:,\-–—(]+edici[oó]n (?:digital |est[aá]ndar |completa |definitiva |deluxe |especial |premium |oro |ultimate |juego del año )+\)?\s*$",
    re.IGNORECASE,
)
_CONSOLE = re.compile(r"[\s:,\-–—(]+(?:for |para )?PS[45](?:\s*(?:&|and|y|/)\s*PS[45])?\)?\s*$", re.IGNORECASE)


def without_edition(name: str) -> str:
    """«Tomb Raider: Definitive Edition» -> «Tomb Raider». Remakes y remasterizaciones se quedan: son otro juego."""
    name = _MARKS.sub("", name or "").replace("’", "'")
    return _EDITION.sub("", _CONSOLE.sub("", name) + " ").strip()


def loose_name(name: str) -> str:
    """Clave más tolerante que normalize_name: sin edición, consola ni posesivos («Marvel's» = «Marvel»)."""
    return normalize_name(re.sub(r"'s\b", "", without_edition(name), flags=re.IGNORECASE))


def normalize_name(name: str) -> str:
    """Clave para emparejar nombres escritos de forma algo distinta."""
    name = _MARKS.sub("", name or "")  # si no, «War™» acabaría en «wartm»
    text = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    text = text.replace("&", " and ")
    text = _ARTICLES.sub("", text.strip())
    return _NON_WORD.sub(" ", text).strip()


def subgenre_from_label(label: str) -> tuple[str, Optional[str]]:
    label = (label or "").strip()
    if label in EXCEL_SUBGENRES:
        return EXCEL_SUBGENRES[label]
    if " · " in label:
        family, variant = label.split(" · ", 1)
        return family.strip(), variant.strip() or None
    return label, None


def get_or_create_subgenre(session: Session, family: str, variant: Optional[str]) -> Subgenre:
    stmt = select(Subgenre).where(Subgenre.family == family)
    stmt = stmt.where(Subgenre.variant.is_(None)) if variant is None else stmt.where(Subgenre.variant == variant)
    sub = session.exec(stmt).first()
    if sub is None:
        sub = Subgenre(family=family, variant=variant)
        session.add(sub)
        session.flush()
    return sub


def find_game(session: Session, *, igdb_id: Optional[int] = None, name: Optional[str] = None) -> Optional[Game]:
    if igdb_id:
        game = session.exec(select(Game).where(Game.igdb_id == igdb_id)).first()
        if game:
            return game
    if name:
        key = normalize_name(name)
        if not key:
            return None
        for game in session.exec(select(Game)).all():
            if normalize_name(game.name) == key:
                return game
    return None


def get_or_create_game(session: Session, *, name: str, igdb_id: Optional[int] = None, release_date=None) -> Game:
    game = find_game(session, igdb_id=igdb_id, name=None if igdb_id else name)
    if game is None:
        game = Game(name=name, igdb_id=igdb_id, release_date=release_date)
        session.add(game)
        session.flush()
    else:
        if release_date and not game.release_date:
            game.release_date = release_date
    return game


def get_or_create_entry(session: Session, game: Game) -> Entry:
    entry = session.exec(select(Entry).where(Entry.game_id == game.id)).first()
    if entry is None:
        entry = Entry(game_id=game.id)
        session.add(entry)
        session.flush()
    return entry


def only_year_known(day: date) -> bool:
    """Los terminados de los que solo se sabe el año se guardan como 31 de diciembre."""
    return day.month == 12 and day.day == 31


def touch(entry: Entry) -> None:
    entry.updated_at = utcnow()


def estimate_hours(game: Game, entry: Optional[Entry]) -> Optional[float]:
    """Horas totales previstas: las que has escrito tú, las de HowLongToBeat o, si no hay, las importadas."""
    own = own_estimate(game, entry)
    return own if own is not None else hltb_hours(game, entry)


def hltb_hours(game: Game, entry: Optional[Entry]) -> Optional[float]:
    """La duración que has elegido para ese juego (historia por defecto); si falta, la inmediatamente más corta."""
    goal = entry.duration_goal if entry else None
    if goal == "complete":
        return game.hltb_complete or game.hltb_extra or game.hltb_main
    if goal == "extra":
        return game.hltb_extra or game.hltb_main
    return game.hltb_main


def own_estimate(game: Game, entry: Optional[Entry]) -> Optional[float]:
    """La estimación propia, solo si es la que cuenta: escrita en la app, o importada sin dato de HLTB."""
    if entry is None or entry.estimate_hours is None:
        return None
    return entry.estimate_hours if entry.estimate_manual or not hltb_hours(game, entry) else None


DURATION_GAPS = {
    "none": "Sin ninguna duración",
    "imported": "Solo la importada",
    "igdb": "De IGDB, no de HowLongToBeat",
}


def duration_gaps(session: Session, today: Optional[date] = None) -> dict[int, str]:
    """Juegos por jugar sin duración de HowLongToBeat: {game_id: clave de DURATION_GAPS}.

    Cuenta la colección y la wishlist. Fuera quedan los acabados, los que aún no han salido,
    los que no se listan y los de Relleno, que no se terminan.
    """
    today = today or date.today()
    skip = hidden_game_ids(session)
    for gl in session.exec(select(GameList).where(GameList.role.in_(("relleno", "abandonados")))).all():
        skip |= {li.game_id for li in session.exec(select(ListItem).where(ListItem.list_id == gl.id)).all()}
    out: dict[int, str] = {}
    for entry in session.exec(select(Entry)).all():
        if entry.game_id in skip or not (entry.in_collection or entry.wishlist):
            continue
        if entry.status in (Status.terminado, Status.completado, Status.abandonado):
            continue
        game = session.get(Game, entry.game_id)
        if game.release_date and game.release_date > today or entry.estimate_hours is not None and entry.estimate_manual:
            continue
        if game.hltb_main:
            if game.hltb_source == "igdb":
                out[game.id] = "igdb"
        else:
            out[game.id] = "none" if entry.estimate_hours is None else "imported"
    return out


def remaining_hours(game: Game, entry: Optional[Entry]) -> Optional[float]:
    total = estimate_hours(game, entry)
    if total is None:
        return None
    played = entry.hours_played if entry else 0.0
    return max(total - played, 0.0)


def _kinds_by_game(session: Session) -> dict[int, set[str]]:
    entry_game = {e.id: e.game_id for e in session.exec(select(Entry)).all()}
    kinds: dict[int, set[str]] = {}
    for c in session.exec(select(Copy)).all():
        if c.entry_id in entry_game:
            kinds.setdefault(entry_game[c.entry_id], set()).add(c.kind)
    return kinds


def link_bundle_parts(session: Session) -> int:
    """Une los juegos de un pack (y los DLC) con su juego padre.

    Las bases importadas antes de existir part_of_id no guardan la relación, pero
    Infinite Backlog pone cada pack seguido de sus juegos, así que el padre es el
    juego anterior (por id) que no es ni pack ni DLC.
    """
    kinds = _kinds_by_game(session)
    linked = 0
    parent: Optional[Game] = None
    for game in session.exec(select(Game).order_by(Game.id)).all():
        k = kinds.get(game.id, set())
        is_part = bool(k & {"bundled", "dlc"})
        if not is_part:
            parent = game
            continue
        if game.part_of_id is None and parent is not None:
            game.part_of_id = parent.id
            session.add(game)
            linked += 1
    return linked


def hidden_game_ids(session: Session) -> set[int]:
    """Juegos que no se listan en la colección: los DLC y los packs cuyos juegos ya salen sueltos."""
    kinds = _kinds_by_game(session)
    hidden: set[int] = set()
    for game in session.exec(select(Game).where(Game.part_of_id.is_not(None))).all():
        k = kinds.get(game.id, set())
        if "principal" in k or "bundled" in k:
            hidden.add(game.part_of_id)
        if k == {"dlc"}:
            hidden.add(game.id)
    return hidden


def paused_from_tag(session: Session) -> int:
    """Una vez: lo importado como abandonado con la etiqueta Pausa pasa a Pausado."""
    from . import app_settings
    from .models import Status

    if app_settings.get_value(session, "migr_pausa") == "1":
        return 0
    n = 0
    for entry in session.exec(select(Entry).where(Entry.status == Status.abandonado)).all():
        if "Pausa" in (entry.tags or []):
            entry.status = Status.pausado
            session.add(entry)
            n += 1
    app_settings.set_value(session, "migr_pausa", "1")
    return n
