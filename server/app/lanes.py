"""Cálculo de los carriles: qué se juega ahora, colas y fechas de fin.

Regla (la misma que el Excel de carriles): cada carril avanza a
horas_al_día / número_de_carriles. Cada juego de la cola empieza cuando acaba el
anterior y dura sus horas restantes a esa velocidad, redondeado al día.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Optional

from sqlmodel import Session, select

from .catalog import estimate_hours, remaining_hours
from .models import Entry, Game, Lane, LaneItem, Subgenre


@dataclass
class ScheduledItem:
    item: LaneItem
    game: Game
    entry: Optional[Entry]
    subgenre: Optional[Subgenre]
    total_hours: Optional[float]
    remaining_hours: Optional[float]
    position: Optional[int] = None  # 1 = jugando ahora
    start: Optional[date] = None
    end: Optional[date] = None


@dataclass
class ScheduledLane:
    lane: Lane
    items: list[ScheduledItem] = field(default_factory=list)

    @property
    def pending(self) -> list[ScheduledItem]:
        return [i for i in self.items if not i.item.done]

    @property
    def current(self) -> Optional[ScheduledItem]:
        return self.pending[0] if self.pending else None

    @property
    def empties_on(self) -> Optional[date]:
        ends = [i.end for i in self.pending if i.end]
        return ends[-1] if ends else None

    @property
    def remaining_hours(self) -> float:
        return sum(i.remaining_hours or 0 for i in self.pending)


@dataclass
class Schedule:
    lanes: list[ScheduledLane]
    hours_per_day: float
    today: date

    @property
    def speed(self) -> float:
        return self.hours_per_day / max(len(self.lanes), 1)

    @property
    def pending_count(self) -> int:
        return sum(len(l.pending) for l in self.lanes)

    @property
    def done_count(self) -> int:
        return sum(1 for l in self.lanes for i in l.items if i.item.done)

    @property
    def remaining_hours(self) -> float:
        return sum(l.remaining_hours for l in self.lanes)

    @property
    def last_lane_end(self) -> Optional[date]:
        ends = [l.empties_on for l in self.lanes if l.empties_on]
        return max(ends) if ends else None

    @property
    def first_to_empty(self) -> Optional[ScheduledLane]:
        candidates = [l for l in self.lanes if l.empties_on]
        return min(candidates, key=lambda l: l.empties_on) if candidates else None

    @property
    def full_lanes_end(self) -> Optional[date]:
        """Fin si los carriles que se vacían se rellenan: reparto ideal de las horas."""
        if not self.lanes or self.hours_per_day <= 0:
            return None
        days = self.remaining_hours / self.hours_per_day
        return self.today + timedelta(days=math.ceil(days))


def _round_days(days: float) -> int:
    return int(math.floor(days + 0.5))


def build_schedule(session: Session, hours_per_day: float, today: Optional[date] = None) -> Schedule:
    today = today or date.today()
    lanes = session.exec(select(Lane).order_by(Lane.position, Lane.code)).all()
    schedule = Schedule(lanes=[], hours_per_day=hours_per_day, today=today)
    speed = hours_per_day / max(len(lanes), 1)

    for lane in lanes:
        sl = ScheduledLane(lane=lane)
        items = session.exec(
            select(LaneItem).where(LaneItem.lane_id == lane.id).order_by(LaneItem.position, LaneItem.id)
        ).all()
        elapsed = 0.0  # días desde hoy, sin redondear, como en el Excel
        pos = 0
        for item in items:
            game = session.get(Game, item.game_id)
            entry = session.exec(select(Entry).where(Entry.game_id == item.game_id)).first()
            sub = session.get(Subgenre, entry.subgenre_id) if entry and entry.subgenre_id else None
            si = ScheduledItem(
                item=item,
                game=game,
                entry=entry,
                subgenre=sub,
                total_hours=estimate_hours(game, entry),
                remaining_hours=remaining_hours(game, entry),
            )
            if not item.done:
                pos += 1
                si.position = pos
                si.start = today + timedelta(days=_round_days(elapsed))
                if si.remaining_hours is not None and speed > 0:
                    elapsed += si.remaining_hours / speed
                    si.end = today + timedelta(days=_round_days(elapsed))
            sl.items.append(si)
        schedule.lanes.append(sl)
    return schedule


def suggestions_for_lane(
    session: Session, schedule: Schedule, lane_code: str, candidates: list[tuple[Game, Entry]], limit: int = 10
) -> list[tuple[Game, Entry, Optional[Subgenre]]]:
    """Juegos de Reserva y Wishlist que no repiten subgénero con lo que se juega en los otros carriles."""
    busy_families = set()
    queued_ids = set()
    for sl in schedule.lanes:
        for si in sl.items:
            queued_ids.add(si.game.id)
        if sl.lane.code == lane_code:
            continue
        if sl.current and sl.current.subgenre:
            busy_families.add(sl.current.subgenre.family)

    priority_rank = {"Alta": 0, "Media": 1, "Baja": 2}
    out = []
    for game, entry in candidates:
        if game.id in queued_ids:
            continue
        sub = session.get(Subgenre, entry.subgenre_id) if entry.subgenre_id else None
        if sub and sub.family in busy_families:
            continue
        out.append((game, entry, sub))
    out.sort(
        key=lambda t: (
            priority_rank.get(t[1].priority or "", 3),
            estimate_hours(t[0], t[1]) if estimate_hours(t[0], t[1]) is not None else 9999,
            t[0].name.lower(),
        )
    )
    return out[:limit]


def _overlap(a: ScheduledItem, b: ScheduledItem) -> bool:
    if not (a.start and a.end and b.start and b.end):
        return False
    return a.start < b.end and b.start < a.end


def find_clashes(schedule: Schedule) -> dict[int, list[dict]]:
    """Juegos pendientes que coinciden en el tiempo con otro del mismo subgénero en otro carril.

    Devuelve {id del elemento de carril: [{"lane": "C3", "game": "...", "family": "JRPG"}]}.
    """
    pending = [(sl.lane.code, si) for sl in schedule.lanes for si in sl.pending if si.subgenre]
    out: dict[int, list[dict]] = {}
    for i, (code_a, a) in enumerate(pending):
        for code_b, b in pending[i + 1 :]:
            if code_a == code_b or a.subgenre.family != b.subgenre.family or not _overlap(a, b):
                continue
            out.setdefault(a.item.id, []).append({"lane": code_b, "game": b.game.name, "family": b.subgenre.family})
            out.setdefault(b.item.id, []).append({"lane": code_a, "game": a.game.name, "family": a.subgenre.family})
    return out
