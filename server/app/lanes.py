"""Cálculo de los carriles: qué se juega ahora, colas y fechas de fin.

Regla: juegas a la vez N juegos (ajuste «juegos a la vez», 2 por defecto) y las
horas del día se reparten entre los que estén en marcha. Si hay marcados «Jugando
ahora», solo esos están en marcha hoy; si no, los carriles en orden. Cuando acabas uno, el hueco pasa al carril
que mejor encaja (advisor.py: cambiar de género, lo que le queda a cada carril, lo que lleva esperando, tu
prioridad…), sin repetir el subgénero de lo que está en marcha. Los demás carriles hacen cola. Con N = número de
carriles sale la regla del Excel: cada carril avanza a horas_al_día / carriles.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Optional

from sqlmodel import Session, select

from . import advisor
from .catalog import estimate_hours, remaining_hours
from .deals import deal_out
from .models import Entry, Game, Goal, Lane, LaneItem, Subgenre

MONTHS = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()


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
    why: list[str] = field(default_factory=list)  # por qué le toca a este y no a otro carril
    turn: Optional[int] = None  # orden en que el cálculo lo ha puesto a jugar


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
    profile: advisor.Profile = field(default_factory=advisor.Profile)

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


def player_profile(session: Session, today: date) -> advisor.Profile:
    """Lo que el consejero sabe de ti: notas, abandonos, objetivos de este mes y de este año, y sagas."""
    rows = session.exec(
        select(Game, Entry, Subgenre)
        .join(Entry, Entry.game_id == Game.id)
        .join(Subgenre, Subgenre.id == Entry.subgenre_id, isouter=True)
    ).all()
    goals = {}
    for goal in session.exec(select(Goal).where(Goal.year == today.year, Goal.done == False)).all():  # noqa: E712
        if goal.game_id and goal.month in (None, today.month):
            if goal.month or goal.game_id not in goals:
                goals[goal.game_id] = MONTHS[goal.month - 1] if goal.month else "este año"
    return advisor.profile_from(((g, e, s.family if s else None) for g, e, s in rows), goals)


def last_finished(schedule: Schedule) -> list[advisor.Last]:
    """Lo terminado en los carriles, de lo más nuevo a lo más viejo."""
    done = [si for sl in schedule.lanes for si in sl.items if si.item.done and si.item.done_at]
    done.sort(key=lambda si: (si.item.done_at, si.item.id or 0), reverse=True)
    return [_as_last(si) for si in done]


def _as_last(si: ScheduledItem) -> advisor.Last:
    return advisor.Last(si.game.name, si.subgenre.family if si.subgenre else None, si.total_hours)


def build_schedule(
    session: Session,
    hours_per_day: float,
    today: Optional[date] = None,
    parallel: int = 0,
    active_ids: Optional[list[int]] = None,
    fill_today: bool = False,
) -> Schedule:
    today = today or date.today()
    lanes = session.exec(select(Lane).order_by(Lane.position, Lane.code)).all()
    schedule = Schedule(lanes=[], hours_per_day=hours_per_day, today=today, parallel=parallel, active_ids=set(active_ids or []), profile=player_profile(session, today))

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

    _simulate(schedule, schedule.active_ids, fill_today=fill_today)
    return schedule


def _simulate(schedule: Schedule, active_ids: set[int], advised: bool = True, fill_today: bool = False) -> None:
    """Pone fechas de inicio y fin jugando `slots` juegos a la vez (días sin redondear, como en el Excel).

    `advised`: al acabar un juego, el hueco es para el carril que mejor encaja; si no, para el que más espera.
    `fill_today`: hoy también se llenan los huecos libres, aunque haya juegos marcados.
    """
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
    finished_before = last_finished(schedule)
    turns_given = 0
    running: dict[int, float] = {}  # carril -> horas que le quedan al juego en curso
    now = 0.0

    def day(t: float) -> date:
        return today + timedelta(days=_round_days(t))

    def start(i: int) -> None:
        nonlocal turns_given
        # Arranca el siguiente juego del carril; los de duración desconocida no ocupan tiempo.
        while queues.get(i):
            si = queues[i][0]
            si.start = day(now)
            turns_given += 1
            si.turn = turns_given
            if si.remaining_hours is None:
                queues[i].pop(0)
                continue
            running[i] = si.remaining_hours
            return
        queues.pop(i, None)

    def family(i: int) -> Optional[str]:
        sub = queues[i][0].subgenre if queues.get(i) else None
        return sub.family if sub else None

    def choose(waiting: list[int]) -> int:
        if not advised or schedule.parallel <= 0 or not finished_before:
            return min(waiting, key=lambda i: (last_turn[i], i))
        turns = {
            i: advisor.Turn(
                code=schedule.lanes[i].lane.code,
                family=family(i),
                game=queues[i][0].game,
                entry=queues[i][0].entry,
                remaining=queues[i][0].remaining_hours,
                games=len(queues[i]),
                load=sum(si.remaining_hours or 0 for si in queues[i]),
                waited=now - last_turn[i] if last_turn[i] > -1e8 else None,
            )
            for i in waiting
        }
        playing = [_as_last(queues[i][0]) for i in running]
        others = list(turns.values())
        scores = {i: advisor.score_turn(t, others, finished_before, playing, schedule.profile) for i, t in turns.items()}
        best = max(waiting, key=lambda i: (round(scores[i].points, 3), -i))
        queues[best][0].why = scores[best].reasons()
        return best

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
            start(choose(waiting))

    # Primero los carriles cuyo juego en curso está marcado «Jugando ahora».
    for i, q in list(queues.items()):
        if q[0].game.id in active_ids:
            start(i)
    # Si has marcado alguno, hoy juegas solo esos (todas las horas para ellos);
    # los huecos libres se llenan cuando acabe uno. Sin marcados, se llenan ya.
    if not running or fill_today:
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
            finished_before.insert(0, _as_last(si))
            if not queues[i]:
                queues.pop(i)
        fill()


@dataclass
class Suggestion:
    game: Game
    entry: Entry
    family: Optional[str]
    score: advisor.Score


def playing_now(schedule: Schedule) -> list[tuple[str, ScheduledItem]]:
    """Los juegos en marcha hoy, con su carril."""
    return [
        (sl.lane.code, sl.current)
        for sl in schedule.lanes
        if sl.current and sl.current.start and sl.current.start <= schedule.today
    ]


def suggestions_for_lane(
    session: Session, schedule: Schedule, lane_code: str, candidates: list[tuple[Game, Entry, bool]], limit: int = 10
) -> list[Suggestion]:
    """Juegos de la Reserva y la wishlist para un carril, del que mejor encaja al que peor y con sus motivos.

    candidates: (juego, ficha, si ya lo tienes). No salen los que repiten subgénero con lo que juegas ahora en otro
    carril ni los que aún no se han publicado.
    """
    playing = playing_now(schedule)
    busy = {si.subgenre.family for code, si in playing if code != lane_code and si.subgenre}
    here = next((si for code, si in playing if code == lane_code), None)
    finished = last_finished(schedule)
    in_lanes = set()
    queued: dict[str, float] = {}
    for sl in schedule.lanes:
        for si in sl.items:
            in_lanes.add(si.game.id)
            if not si.item.done and si.subgenre:
                queued[si.subgenre.family] = queued.get(si.subgenre.family, 0) + (si.remaining_hours or 0)
    ctx = advisor.Context(
        today=schedule.today,
        hours_per_day=schedule.speed if schedule.parallel > 0 else schedule.hours_per_day,
        last=_as_last(here) if here else (finished[0] if finished else None),
        queued=queued,
        profile=schedule.profile,
    )
    out = []
    for game, entry, owned in candidates:
        if game.id in in_lanes or (game.release_date and game.release_date > schedule.today):
            continue
        sub = session.get(Subgenre, entry.subgenre_id) if entry.subgenre_id else None
        family = sub.family if sub else None
        if family in busy:
            continue
        score = advisor.score_candidate(game, entry, family, remaining_hours(game, entry), deal_out(game), owned, ctx)
        out.append(Suggestion(game, entry, family, score))
    # Variedad también en la lista: cada juego del mismo género que otro ya propuesto pierde algo de peso
    picked: list[Suggestion] = []
    seen: dict[Optional[str], int] = {}
    while out and len(picked) < limit:
        best = max(out, key=lambda c: (round(c.score.points - (7 * seen.get(c.family, 0) if c.family else 0), 3), -c.game.id))
        out.remove(best)
        picked.append(best)
        seen[best.family] = seen.get(best.family, 0) + 1
    return picked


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
        _simulate(sim, schedule.active_ids, advised=False)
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
