"""Duraciones de HowLongToBeat mediante howlongtobeatpy (no hay API oficial)."""
from __future__ import annotations

import logging
from typing import Optional

from ..catalog import normalize_name

log = logging.getLogger(__name__)


def _pick(results, name: str, year: Optional[int]):
    if not results:
        return None
    key = normalize_name(name)
    ranked = sorted(results, key=lambda r: r.similarity or 0, reverse=True)
    if year:
        for r in ranked:
            if r.release_world == year and (r.similarity or 0) >= 0.6:
                return r
    exact = [r for r in ranked if normalize_name(r.game_name or "") == key]
    return exact[0] if exact else ranked[0]


async def lookup(name: str, year: Optional[int] = None) -> Optional[dict]:
    """Devuelve {"hltb_id", "main", "extra", "complete"} en horas, o None."""
    try:
        from howlongtobeatpy import HowLongToBeat
    except ImportError:  # pragma: no cover
        log.warning("howlongtobeatpy no está instalado")
        return None
    try:
        results = await HowLongToBeat(0.4).async_search(name)
    except Exception as exc:  # la web de HLTB cambia a menudo
        log.warning("HLTB falló para %s: %s", name, exc)
        return None
    best = _pick(results or [], name, year)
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
