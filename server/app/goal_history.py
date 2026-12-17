"""Los antiguos «Objetivos» por mes son en realidad el histórico de lo que jugaste cada mes.

Se usan para poner el mes real de fin a los juegos terminados que solo tenían el año
(la lista de terminados se importa con fecha 31 de diciembre).
"""
from __future__ import annotations

import calendar
import re
from datetime import date
from difflib import SequenceMatcher
from typing import Optional

from sqlmodel import Session, select

from .integrations import _norm
from .models import Entry, Game, Goal, Status, Tracker

_ROMAN = {str(i): r for i, r in enumerate("i ii iii iv v vi vii viii ix x xi xii xiii xiv xv xvi".split(), start=1)}
_NUMERALS = set(_ROMAN.values()) | {"0"}


def match_key(text: str) -> str:
    t = re.sub(r"\([^)]*\)", " ", text or "")
    t = re.sub(r"\b(ch|chapter|temp|season|dlc)\s*\d*\b", " ", t, flags=re.I)
    n = _norm(t)
    n = re.sub(r"\bff\s*(\d+|[ivx]+)\b", lambda m: "final fantasy " + _ROMAN.get(m.group(1), m.group(1)), n)
    n = re.sub(r"\bff(\d+)\b", lambda m: "final fantasy " + _ROMAN.get(m.group(1), m.group(1)), n)
    n = re.sub(r"\b(\d{1,2})\b", lambda m: _ROMAN.get(m.group(1), m.group(1)), n)
    n = re.sub(r"\b(the|and|of|a|el|la|los|las|y|de)\b", " ", n)
    return re.sub(r"\s+", " ", n).strip()


def _score(k: str, gk: str) -> float:
    if not k or not gk:
        return 0.0
    if k == gk:
        return 1.0
    # Un "2" que no está en el otro nombre es otro juego (Darkside Detective 2)
    if {w for w in k.split() if w in _NUMERALS} != {w for w in gk.split() if w in _NUMERALS}:
        return 0.0
    s = SequenceMatcher(None, k, gk).ratio()
    if len(k) > 4 and (set(k.split()) <= set(gk.split())):
        s = max(s, 0.9)
    return s


def best_game(text: str, candidates: list[tuple[str, Game, Entry]]) -> Optional[tuple[Game, Entry]]:
    k = match_key(text)
    best, score = None, 0.0
    for gk, g, e in candidates:
        s = _score(k, gk)
        if s > score:
            best, score = (g, e), s
    return best if score >= 0.84 else None


def _mmo_categories(session: Session) -> set[str]:
    names = {_norm(t.title or "") for t in session.exec(select(Tracker)).all()}
    return names | {"wow", "teso", "ff14", "gw2", "mmo", "relleno"}


def apply_goal_dates(session: Session) -> dict:
    """Pone a cada juego terminado el último mes en que aparece en el histórico.

    Solo toca fechas vacías o el 31 de diciembre del mismo año (la que pone la importación por años).
    """
    goals = session.exec(select(Goal).where(Goal.month != None)).all()  # noqa: E711
    if not goals:
        return {"updated": 0, "unmatched": []}
    mmo = _mmo_categories(session)
    finished = [
        (match_key(g.name), g, e)
        for e, g in session.exec(
            select(Entry, Game).where(Entry.game_id == Game.id, Entry.status.in_([Status.terminado, Status.completado]))
        ).all()
    ]
    last: dict[str, Goal] = {}
    for goal in sorted(goals, key=lambda x: (x.year, x.month or 0)):
        if _norm(goal.category) in mmo:
            continue
        last[match_key(goal.text)] = goal
    updated, unmatched = 0, []
    for goal in last.values():
        hit = best_game(goal.text, finished)
        if not hit:
            unmatched.append(f"{goal.year}-{goal.month:02d} {goal.text}")
            continue
        game, entry = hit
        when = date(goal.year, goal.month, calendar.monthrange(goal.year, goal.month)[1])
        cd = entry.completion_date
        placeholder = cd is not None and cd.month == 12 and cd.day == 31 and cd.year == goal.year
        if (cd is None or placeholder) and cd != when:
            entry.completion_date = when
            session.add(entry)
            updated += 1
    if updated:
        session.commit()
    return {"updated": updated, "unmatched": unmatched}
