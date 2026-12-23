"""Subgénero propuesto a partir de los datos de IGDB (géneros, temas, desarrolladora y año).

Se usa para los juegos sin subgénero (sobre todo los terminados importados por años). Es una aproximación:
lo que se ponga se puede cambiar a mano en la ficha.
"""
from __future__ import annotations

from typing import Optional

from sqlmodel import Session, select

from .models import Entry, Game, Status, Subgenre

# Desarrolladoras japonesas habituales en RPG (para separar JRPG de WRPG).
JAPANESE_DEVS = (
    "square", "enix", "atlus", "nippon ichi", "falcom", "bandai", "namco", "sega", "tri-ace", "tri-crescendo", "gust",
    "koei", "tecmo", "nintendo", "game freak", "level-5", "level 5", "spike chunsoft", "chunsoft", "compile heart",
    "idea factory", "capcom", "fromsoftware", "from software", "monolith soft", "intelligent systems", "camelot",
    "konami", "media.vision", "acquire", "experience inc", "furyu", "marvelous", "vanillaware", "imageepoch",
    "mistwalker", "artdink", "lancarse", "kadokawa", "aquria", "silicon studio", "cygames", "hal laboratory",
    "grasshopper", "sting", "alfa system", "flight-plan", "cattle call", "taito", "hudson", "sonic team",
    "ryu ga gotoku", "platinumgames", "team ninja", "omega force", "h.a.n.d", "hand inc", "tokyo rpg factory",
    "kemco", "exe create", "hit-point", "dotemu japan", "toylogic", "ganbarion", "jupiter", "matrix software",
    "think & feel", "imagineer", "aquaplus", "5pb", "mages", "kotobuki solution", "opus", "dimps", "ark system works",
    "landho", "acquire corp", "nihon falcom", "brownies", "grezzo", "noise", "monolith", "quintet", "climax",
    "neverland", "red company", "red entertainment", "hudson soft", "polygon magic", "studio saizensen",
)


def _has(values: list[str], *needles: str) -> bool:
    low = [v.lower() for v in values or []]
    return any(n in v for v in low for n in needles)


def guess(game: Game) -> Optional[tuple[str, Optional[str]]]:
    """(familia, variante) o None si IGDB no tiene datos suficientes."""
    genres, themes = game.genres or [], game.themes or []
    if not genres and not themes:
        return None
    year = game.release_date.year if game.release_date else None
    rpg = _has(genres, "role-playing", "rpg")
    japanese = _has(game.developers, *JAPANESE_DEVS)

    if _has(genres, "visual novel"):
        return ("Visual novel / Narrativa", None)
    if _has(genres, "card & board"):
        return ("Deckbuilder", None)
    if _has(genres, "tactical", "turn-based strategy") and (rpg or japanese):
        return ("SRPG / Táctico", None)
    if rpg:
        if any(d.lower().startswith("fromsoftware") or d.lower().startswith("from software") for d in game.developers or []) and _has(themes, "action"):
            return ("Soulslike", None)
        if japanese:
            return ("JRPG", None)
        if _has(genres, "hack and slash") or (_has(themes, "action") and not _has(genres, "turn-based", "tactical")):
            return ("Acción / Action RPG", None)
        return ("WRPG / CRPG", None)
    if _has(genres, "tactical", "turn-based strategy", "strategy", "real time strategy"):
        return ("Estrategia / Puzle", None)
    if _has(genres, "puzzle"):
        return ("Puzle", None)
    if _has(themes, "survival"):
        return ("Aventura / Supervivencia", None)
    if _has(themes, "open world"):
        return ("Mundo abierto / AAA", None)
    if _has(genres, "point-and-click") or (_has(genres, "adventure") and not _has(genres, "shooter", "platform", "hack and slash") and not _has(themes, "action")):
        return ("Visual novel / Narrativa", None)
    if _has(genres, "adventure", "shooter", "platform", "hack and slash", "fighting") or _has(themes, "action"):
        return ("Acción / Aventura", None)
    return ("Otros", None)


def _subgenre(session: Session, family: str, variant: Optional[str]) -> Subgenre:
    s = find_subgenre(session, family, variant)
    if s is not None:
        return s
    s = Subgenre(family=family, variant=variant)
    session.add(s)
    session.flush()
    return s


# Relleno: subgénero más fino para los MMO y gachas conocidos (nombre en minúsculas, empieza por)
KNOWN_RELLENO = {
    "world of warcraft": ("MMORPG", "tab-target"),
    "final fantasy xiv": ("MMORPG", "tab-target"),
    "star wars: the old republic": ("MMORPG", "tab-target"),
    "the lord of the rings online": ("MMORPG", "tab-target"),
    "guild wars": ("MMORPG", "tab-target"),
    "runescape": ("MMORPG", "tab-target"),
    "star trek online": ("MMORPG", "tab-target"),
    "the elder scrolls online": ("MMORPG", "acción"),
    "neverwinter": ("MMORPG", "acción"),
    "black desert": ("MMORPG", "acción"),
    "phantasy star online": ("MMORPG", "acción"),
    "dungeons & dragons online": ("MMORPG", "acción"),
    "where winds meet": ("MMORPG", "acción"),
    "lost ark": ("MMORPG", "ARPG isométrico"),
    "path of exile": ("Acción / Action RPG", None),
    "dune: awakening": ("MMO", "supervivencia"),
    "conan exiles": ("MMO", "supervivencia"),
    "no man's sky": ("MMO", "supervivencia"),
    "warframe": ("Shooter", "looter"),
    "destiny": ("Shooter", "looter"),
    "honkai: star rail": ("Gacha", "por turnos"),
    "reverse: 1999": ("Gacha", "por turnos"),
    "heaven burns red": ("Gacha", "por turnos"),
    "arknights: endfield": ("Gacha", "acción"),
    "arknights": ("Gacha", "estrategia"),
    "genshin impact": ("Gacha", "acción"),
    "zenless zone zero": ("Gacha", "acción"),
    "wuthering waves": ("Gacha", "acción"),
}


def known_relleno(name: str) -> Optional[tuple[str, Optional[str]]]:
    n = (name or "").lower()
    for k in sorted(KNOWN_RELLENO, key=len, reverse=True):
        if n.startswith(k):
            return KNOWN_RELLENO[k]
    return None


def guess_for(game: Game, relleno: bool = False) -> Optional[tuple[str, Optional[str]]]:
    """Subgénero para un juego que se añade, ya con los nombres que se usan en la app."""
    g = (known_relleno(game.name) if relleno else None) or guess(game)
    return MERGE_SUBGENRES.get(g, g) if g else None


def find_subgenre(session: Session, family: str, variant: Optional[str]) -> Optional[Subgenre]:
    found = session.exec(select(Subgenre).where(Subgenre.family == family)).all()
    return next((s for s in found if (s.variant or None) == variant), None)


def fill_subgenre(session: Session, entry: Entry, game: Game, relleno: bool = False) -> bool:
    """Pone el subgénero que sale de IGDB si el juego no tiene ninguno."""
    if entry.subgenre_id is not None:
        return False
    g = guess_for(game, relleno)
    if g is None:
        return False
    entry.subgenre_id = _subgenre(session, *g).id
    session.add(entry)
    return True


def _list_hints(session: Session) -> dict[int, str]:
    """game_id -> nombre de su lista de Relleno o Abandonados (en minúsculas)."""
    from .models import GameList, ListItem

    out = {}
    for gl in session.exec(select(GameList).where(GameList.role.in_(["relleno", "abandonados"]))).all():
        for li in session.exec(select(ListItem).where(ListItem.list_id == gl.id)).all():
            out[li.game_id] = gl.name.lower()
    return out


def apply_auto_subgenres(session: Session, scope: str = "finished") -> dict:
    """Pone subgénero a los juegos que no tienen.

    scope: finished (terminados y los de las listas de Relleno y Abandonados) o all.
    En las listas de MMO y gachas el subgénero es «MMO / Gacha».
    """
    from .catalog import get_or_create_entry

    hints = _list_hints(session)
    # Los juegos que solo están en una lista (importados de Infinite Backlog) aún no tienen ficha
    for game_id in hints:
        game = session.get(Game, game_id)
        if game is not None:
            get_or_create_entry(session, game)
    session.flush()
    # Los que quedaron como «MMO / Gacha» genérico se afinan si se conoce el juego
    generic = {x.id for x in session.exec(select(Subgenre).where(Subgenre.family == "MMO / Gacha")).all()}
    q = select(Entry).where((Entry.subgenre_id == None) | (Entry.subgenre_id.in_(generic)))  # noqa: E711
    set_, no_data = 0, 0
    for entry in session.exec(q).all():
        hint = hints.get(entry.game_id)
        if scope == "finished" and hint is None and entry.status not in (Status.terminado, Status.completado):
            continue
        game = session.get(Game, entry.game_id)
        known = known_relleno(game.name) if game and hint else None
        if entry.subgenre_id in generic and not known:
            continue
        if known:
            g = known
        elif hint and ("mmo" in hint or "gacha" in hint):
            g = ("MMO / Gacha", None)
        else:
            g = guess(game) if game else None
            if g is None and hint and "estrategia" in hint:
                g = ("Estrategia / Puzle", None)
        if not g:
            no_data += 1
            continue
        entry.subgenre_id = _subgenre(session, *g).id
        session.add(entry)
        set_ += 1
    session.commit()
    return {"set": set_, "without_data": no_data}


# Subgéneros que son el mismo con otro nombre: se pasan sus juegos al de la derecha
MERGE_SUBGENRES = {("Puzle", None): ("Estrategia / Puzle", None)}
# Familias sin variantes: todas se juntan en una sola (Ardiel, 17 dic: «unificar todos los JRPG»)
SINGLE_FAMILIES = {"JRPG"}


def prune_subgenres(session: Session) -> int:
    """Une subgéneros repetidos y borra los que no tiene ningún juego. Devuelve cuántos quita."""
    from .models import Entry

    subs = session.exec(select(Subgenre)).all()
    by_key = {(s.family, s.variant): s for s in subs}
    removed = 0
    merges = dict(MERGE_SUBGENRES)
    for fam in SINGLE_FAMILIES:
        variants = [s for s in subs if s.family == fam]
        if not variants:
            continue
        target = next((s for s in variants if s.variant is None), None)
        if target is None:
            target = variants[0]
            target.variant = None
            session.add(target)
            by_key[(fam, None)] = target
        for s in variants:
            if s.id != target.id:
                merges[(fam, s.variant)] = (fam, None)
    for src_key, dst_key in merges.items():
        src, dst = by_key.get(src_key), by_key.get(dst_key)
        if src and dst and src.id != dst.id:
            for e in session.exec(select(Entry).where(Entry.subgenre_id == src.id)).all():
                e.subgenre_id = dst.id
                session.add(e)
    session.flush()
    used = {e.subgenre_id for e in session.exec(select(Entry)).all() if e.subgenre_id}
    for s in session.exec(select(Subgenre)).all():
        if s.id not in used:
            session.delete(s)
            removed += 1
    if removed:
        session.commit()
    return removed
