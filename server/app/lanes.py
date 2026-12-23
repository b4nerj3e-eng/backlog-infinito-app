"""Cálculo de los carriles: qué se juega ahora, colas y fechas de fin.

Regla: juegas a la vez N juegos (ajuste «juegos a la vez», 2 por defecto) y las
horas del día se reparten entre los que estén en marcha. Si hay marcados «Jugando
ahora», solo esos están en marcha hoy; si no, los carriles en orden. Cuando acabas uno, el hueco pasa al carril
que lleva más tiempo esperando sin repetir el subgénero de lo que está en marcha
(los demás carriles hacen cola). Con N = número de
carriles sale la regla del Excel: cada carril avanza a horas_al_día / carriles.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from types import SimpleNamespace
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
    parallel: int = 0  # juegos a la vez; 0 = todos los carriles
    active_ids: set[int] = field(default_factory=set)  # marcados «Jugando ahora»

    @property
    def slots(self) -> int:
        n = len(self.lanes)
        return max(min(self.parallel, n) if self.parallel > 0 else n, 1)

    @property
    def speed(self) -> float:
        return self.hours_per_day / self.slots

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


def build_schedule(
    session: Session,
    hours_per_day: float,
    today: Optional[date] = None,
    parallel: int = 0,
    active_ids: Optional[list[int]] = None,
) -> Schedule:
    today = today or date.today()
    lanes = session.exec(select(Lane).order_by(Lane.position, Lane.code)).all()
    schedule = Schedule(lanes=[], hours_per_day=hours_per_day, today=today, parallel=parallel, active_ids=set(active_ids or []))

    for lane in lanes:
        sl = ScheduledLane(lane=lane)
        items = session.exec(
            select(LaneItem).where(LaneItem.lane_id == lane.id).order_by(LaneItem.position, LaneItem.id)
        ).all()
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
            sl.items.append(si)
        schedule.lanes.append(sl)

    _simulate(schedule, schedule.active_ids)
    return schedule


def _simulate(schedule: Schedule, active_ids: set[int]) -> None:
    """Pone fechas de inicio y fin jugando `slots` juegos a la vez (días sin redondear, como en el Excel)."""
    hpd = schedule.hours_per_day
    if hpd <= 0:
        return
    today = schedule.today
    slots = schedule.slots
    queues = {i: list(sl.pending) for i, sl in enumerate(schedule.lanes)}
    queues = {i: q for i, q in queues.items() if q}
    # Cuándo terminó el carril su último juego (días respecto a hoy; nunca = muy atrás), para turnarse.
    last_turn: dict[int, float] = {}
    for i in queues:
        dones = [si.item.done_at for si in schedule.lanes[i].items if si.item.done and si.item.done_at]
        last_turn[i] = float((max(dones) - today).days) if dones else -1e9
    running: dict[int, float] = {}  # carril -> horas que le quedan al juego en curso
    now = 0.0

    def day(t: float) -> date:
        return today + timedelta(days=_round_days(t))

    def start(i: int) -> None:
        # Arranca el siguiente juego del carril; los de duración desconocida no ocupan tiempo.
        while queues.get(i):
            si = queues[i][0]
            si.start = day(now)
            if si.remaining_hours is None:
                queues[i].pop(0)
                continue
            running[i] = si.remaining_hours
            return
        queues.pop(i, None)

    def family(i: int) -> Optional[str]:
        sub = queues[i][0].subgenre if queues.get(i) else None
        return sub.family if sub else None

    def fill() -> None:
        while len(running) < slots:
            waiting = [i for i in queues if i not in running]
            if not waiting:
                return
            if schedule.parallel > 0:
                # No empieza un juego del mismo subgénero que otro en marcha: entra antes otro carril.
                # Si todos chocan, el hueco espera (sus horas van a los que están en marcha).
                busy = {family(i) for i in running} - {None}
                free = [i for i in waiting if family(i) not in busy]
                if not free and running:
                    return
                waiting = free or waiting
            start(min(waiting, key=lambda i: (last_turn[i], i)))

    # Primero los carriles cuyo juego en curso está marcado «Jugando ahora».
    for i, q in list(queues.items()):
        if q[0].game.id in active_ids:
            start(i)
    # Si has marcado alguno, hoy juegas solo esos (todas las horas para ellos);
    # los huecos libres se llenan cuando acabe uno. Sin marcados, se llenan ya.
    if not running:
        fill()

    while running:
        # Con «todos los carriles» cada uno va siempre a horas/carriles (regla del Excel);
        # si juegas N a la vez, las horas se reparten entre los que estén en marcha.
        speed = hpd / (slots if schedule.parallel <= 0 else len(running))
        step = min(running.values()) / speed
        now += step
        finished = []
        for i in running:
            running[i] -= step * speed
            if running[i] <= 1e-9:
                finished.append(i)
        for i in finished:
            del running[i]
            si = queues[i].pop(0)
            si.end = day(now)
            last_turn[i] = now
            if not queues[i]:
                queues.pop(i)
        fill()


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


@dataclass
class LaneFit:
    """Cómo encajaría un juego nuevo al final de la cola de un carril."""

    lane: Lane
    hours: float  # lo que queda por jugar en el carril antes de que le toque
    clash_hours: float = 0.0  # lo que esperaría (o coincidiría) por repetir subgénero con otro carril

    @property
    def cost(self) -> float:
        return self.hours + self.clash_hours


# Duración supuesta de los juegos sin horas todavía, solo para comparar carriles
UNKNOWN_HOURS = 30.0


def lane_fits(
    schedule: Schedule, family: Optional[str], hours: Optional[float] = None, game_id: Optional[int] = None
) -> list[LaneFit]:
    """Todos los carriles, del que mejor le viene a un juego nuevo al que peor.

    Cuentan las horas pendientes de cada carril y, simulando la cola con el juego puesto al final, lo que tendría
    que esperar (o lo que coincidiría) por haber otro del mismo subgénero en marcha en otro carril.
    `game_id`: si el juego ya está en un carril, no se cuenta a sí mismo.
    """
    lanes = [replace(sl, items=[si for si in sl.items if si.item.done or si.game.id != game_id]) for sl in schedule.lanes]

    def trial(target: int, fam: Optional[str]) -> tuple[ScheduledItem, Schedule]:
        new = ScheduledItem(
            item=SimpleNamespace(id=None, done=False, done_at=None),
            game=SimpleNamespace(id=None, name=""),
            entry=None,
            subgenre=SimpleNamespace(family=fam) if fam else None,
            total_hours=hours or UNKNOWN_HOURS,
            remaining_hours=hours or UNKNOWN_HOURS,
        )
        copies = [replace(sl, items=[replace(si, start=None, end=None) for si in sl.items]) for sl in lanes]
        copies[target].items.append(new)
        sim = replace(schedule, lanes=copies)
        _simulate(sim, schedule.active_ids)
        return new, sim

    fits = []
    for i, sl in enumerate(lanes):
        load = sum(UNKNOWN_HOURS if si.remaining_hours is None else si.remaining_hours for si in sl.pending)
        fit = LaneFit(lane=sl.lane, hours=load)
        if family and schedule.hours_per_day > 0:
            new, sim = trial(i, family)
            free, _ = trial(i, None)
            wait = (new.start - free.start).days if new.start and free.start else 0
            shared = max(
                (
                    (min(new.end, si.end) - max(new.start, si.start)).days
                    for j, other in enumerate(sim.lanes)
                    if j != i
                    for si in other.pending
                    if si.subgenre and si.subgenre.family == family and _overlap(new, si)
                ),
                default=0,
            )
            # Mientras espera, todas las horas del día van a los otros juegos; si coinciden, solo su parte
            fit.clash_hours = max(wait, 0) * schedule.hours_per_day + shared * schedule.speed
        fits.append(fit)
    return sorted(fits, key=lambda f: (round(f.cost, 1), f.clash_hours, f.lane.position, f.lane.code))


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
