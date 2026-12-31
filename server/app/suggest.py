"""«Sugerir»: qué juego entra en un hueco. El que mejor encaja y uno por cada criterio, con la lista completa de cada uno."""
from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date
from types import SimpleNamespace
from typing import Callable, Optional

from sqlmodel import Session, select

from .advisor import _money, genre_text, hours_text, sentence, time_text
from .deals import deal_out
from .lanes import Schedule, ScheduledItem, _scheduled, assess
from .models import Entry, Game, Status
from .pool import snoozed

GENRE_DAYS = 60  # antes de eso, un género aún está reciente


@dataclass
class Found:
    """Un juego que cumple un criterio: `value` lo ordena (menos = antes) y `text` lo explica."""

    value: tuple
    text: str


def _short(si: ScheduledItem, schedule: Schedule) -> Optional[Found]:
    h = si.remaining_hours
    if not h:
        return None
    pace = f", {time_text(h / schedule.speed)} a tu ritmo" if schedule.speed > 0 else ""
    return Found((h,), hours_text(h) + pace)


def _genre(si: ScheduledItem, schedule: Schedule) -> Optional[Found]:
    ctx = schedule.context
    family = si.subgenre.family if si.subgenre else None
    if family is None or family in ctx.busy:
        return None
    seen = ctx.touched.get(family)
    if seen and (ctx.today - seen[0]).days < GENRE_DAYS:
        return None
    # Primero los que consta cuándo jugaste, del más antiguo al más reciente
    return Found((seen is None, seen[0] if seen else date.min, -si.fit.points), sentence(genre_text(family, seen, ctx.today))[:-1])


def _resume(si: ScheduledItem, schedule: Schedule) -> Optional[Found]:
    played = si.entry.hours_played or 0
    if played < 1:
        return None
    left = si.remaining_hours
    done = played / (played + left) if left is not None and played + left > 0 else 0
    return Found((-done,), f"Ya llevas {hours_text(played)}" + (f", te quedan {hours_text(left)}" if left else ""))


def _taste(si: ScheduledItem, schedule: Schedule) -> Optional[Found]:
    points = si.fit.of("taste") + si.fit.of("saga")
    text = si.fit.text_of("taste") or si.fit.text_of("saga")
    return Found((-points,), sentence(text)[:-1]) if text and points > 0 else None


def _rated(si: ScheduledItem, schedule: Schedule) -> Optional[Found]:
    r = si.game.rating
    return Found((-r,), f"{round(r)} de 100 en IGDB") if r and r >= 70 else None


def _deal(si: ScheduledItem, schedule: Schedule) -> Optional[Found]:
    if si.owned:
        return None
    deal = deal_out(si.game) or {}
    if deal.get("price") is None:
        return None
    if deal.get("at_low"):
        return Found((0, -(deal.get("cut") or 0)), f"Mínimo histórico, {_money(deal)}")
    if (deal.get("cut") or 0) >= 20:
        return Found((1, -deal["cut"]), f"Rebajado un {deal['cut']} %, {_money(deal)}")
    return None


@dataclass
class Criterion:
    key: str
    title: str  # el titular del que gana
    label: str  # la etiqueta para combinarlo
    find: Callable[[ScheduledItem, Schedule], Optional[Found]]


CRITERIA = [
    Criterion("short", "El más corto", "Corto", _short),
    Criterion("genre", "Género que hace tiempo no tocas", "Género olvidado", _genre),
    Criterion("resume", "Para retomar", "Empezado", _resume),
    Criterion("taste", "Por lo que te gusta", "Tus gustos", _taste),
    Criterion("rated", "El mejor valorado", "Bien valorado", _rated),
    Criterion("deal", "Buen momento para comprarlo", "De la wishlist", _deal),
]
BY_KEY = {c.key: c for c in CRITERIA}


def wishlist_candidates(session: Session, schedule: Schedule) -> list[ScheduledItem]:
    known = {si.game.id for si in schedule.pool} | {si.game.id for sl in schedule.lanes for si in sl.pending}
    away = snoozed(session, schedule.today)
    out = []
    for entry in session.exec(select(Entry).where(Entry.wishlist == True)).all():  # noqa: E712
        if entry.game_id in known or entry.status in (Status.terminado, Status.completado, Status.abandonado):
            continue
        game = session.get(Game, entry.game_id)
        si = _scheduled(session, SimpleNamespace(id=None, done=False, done_at=None, position=None, notes=None), game, entry)
        assess(si, schedule.context, away, owned=False)
        out.append(si)
    return out


def ranked(session: Session, schedule: Schedule, keys: list[str]) -> list[tuple[ScheduledItem, str]]:
    """Los que cumplen todos los criterios, en orden. Al combinar varios cuenta el puesto que ocupan en cada uno."""
    pool = schedule.pool + (wishlist_candidates(session, schedule) if "deal" in keys else [])
    # Los de «Ahora no» y los que no han salido no se proponen
    pool = [si for si in pool if si.block in (None, "repeated")]
    if not keys:
        return [(si, ". ".join(sentence(r)[:-1] for r in si.fit.reasons(1))) for si in pool]
    total: dict[int, float] = {}
    texts: dict[int, list[str]] = {}
    for key in keys:
        found = [(si, f) for si in pool if (f := BY_KEY[key].find(si, schedule))]
        found.sort(key=lambda sf: (sf[1].value, -sf[0].fit.points))
        for place, (si, f) in enumerate(found):
            total[si.game.id] = total.get(si.game.id, 0) + place / max(len(found) - 1, 1)
            texts.setdefault(si.game.id, []).append(f.text)
    out = [si for si in pool if len(texts.get(si.game.id, [])) == len(keys)]
    # Los que repetirían subgénero con otro hueco, después
    out.sort(key=lambda si: (si.block is not None, total[si.game.id], -si.fit.points))
    return [(si, " · ".join(texts[si.game.id])) for si in out]


def overview(session: Session, schedule: Schedule) -> tuple[Optional[ScheduledItem], list[tuple[Criterion, ScheduledItem, str]]]:
    """El que mejor encaja y uno por criterio, más uno al azar.

    Para que haya donde elegir, un juego ya propuesto deja paso al siguiente de su criterio, y se dice.
    """
    best = schedule.next_in
    shown = {best.game.id} if best else set()
    out = []
    for c in CRITERIA:
        rows = ranked(session, schedule, [c.key])
        if not rows:
            continue
        first = rows[0][0]
        si, text = next(((x, t) for x, t in rows if x.game.id not in shown and x.block is None), rows[0])
        if si is not first and c.key in ("short", "rated"):
            text += f", después de {first.game.name}"
        shown.add(si.game.id)
        out.append((c, si, text))
    free = [si for si in schedule.pool if si.block is None]
    others = [si for si in free if si.game.id not in shown] or [si for si in free if best is None or si.game.id != best.game.id]
    if others:
        out.append((Criterion("random", "Sorpréndeme", "Al azar", lambda *_: None), random.choice(others), "Uno al azar que no repite género"))
    return best, out
