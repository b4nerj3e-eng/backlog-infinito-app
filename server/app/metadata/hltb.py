"""Duraciones de HowLongToBeat mediante howlongtobeatpy (no hay API oficial)."""
from __future__ import annotations

import logging
import re
from typing import Optional

from ..catalog import normalize_name, without_edition

log = logging.getLogger(__name__)


class HltbUnavailable(Exception):
    """HowLongToBeat no ha contestado: no significa que no tenga el juego."""


def search_names(name: str) -> list[str]:
    """Cómo buscarlo: HLTB exige que aparezca cada palabra tal cual, así que «Eternia:» no encuentra «Eternia».

    Primero sin dos puntos y demás signos sueltos; luego solo letras y números; y, si acaba en «… Edition», sin la edición.
    """
    names = []
    name = name.replace("’", "'")
    for candidate, signs in ((name, "'.&+/-"), (name, ""), (without_edition(name), "'.&+/-")):
        clean = re.sub(rf"[^\w\s{signs}]|_", " ", candidate)
        clean = " ".join(w for w in clean.split() if w not in ("-", "/"))
        if clean and clean not in names:
            names.append(clean)
    return names or [name]


def _pick(results, name: str, year: Optional[int]):
    """El mejor resultado: mismo nombre y año, mismo nombre, mismo año con nombre parecido o el más parecido."""
    if not results:
        return None
    key = normalize_name(name)
    ranked = sorted(results, key=lambda r: r.similarity or 0, reverse=True)
    exact = [r for r in ranked if normalize_name(r.game_name or "") == key]
    if exact:
        return next((r for r in exact if year and r.release_world == year), exact[0])
    if year:
        for r in ranked:
            if r.release_world == year and (r.similarity or 0) >= 0.6:
                return r
    return ranked[0]


async def lookup(name: str, year: Optional[int] = None) -> Optional[dict]:
    """Devuelve {"hltb_id", "main", "extra", "complete"} en horas, o None si no lo tiene.

    Lanza HltbUnavailable si la web no contesta.
    """
    try:
        from howlongtobeatpy import HowLongToBeat
    except ImportError:  # pragma: no cover
        log.warning("howlongtobeatpy no está instalado")
        return None
    best = None
    for query in search_names(name):
        try:
            results = await HowLongToBeat(0.4).async_search(query)
        except Exception as exc:  # la web de HLTB cambia a menudo
            raise HltbUnavailable(f"{name}: {exc!r}") from exc
        if results is None:
            raise HltbUnavailable(name)
        best = _pick(results, query, year)
        if best is not None:
            break
    if best is None:
        return None

    def h(v):
        return round(float(v), 1) if v else None

    return {
        "hltb_id": best.game_id,
        "main": h(best.main_story),
        "extra": h(best.main_extra),
        "complete": h(best.completionist),
    }


def retry_not_found(session) -> None:
    """Una sola vez: vuelve a buscar los que HLTB «no tenía», porque antes se buscaban con los signos puestos."""
    from sqlmodel import select

    from .. import app_settings
    from ..models import Game

    if app_settings.get_value(session, "hltb_retry_1"):
        return
    for game in session.exec(select(Game)).all():
        if game.hltb_source != "hltb":
            game.hltb_fetched_at = None
            session.add(game)
    app_settings.set_value(session, "hltb_retry_1", "1")
    session.commit()
