"""Cálculo de los carriles: qué se juega ahora, qué espera en los huecos, qué entra de la Reserva y fechas de fin.

Hay 6 huecos con un juego cada uno. De ellos juegas a la vez N (ajuste «juegos a la vez», 2 por defecto) y las
horas del día se reparten entre los que estén en marcha: los marcados «Jugando ahora» o, si no hay, los primeros.
Cuando acabas uno sigues con otro de los huecos (sin repetir el subgénero de lo que está en marcha) y el hueco
libre se rellena con el primero de la Reserva: antes «Los siguientes», que ordenas tú, y luego el que mejor encaja
(advisor.py). Eso último solo es la previsión: de verdad, el que entra lo eliges tú.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Optional

from sqlmodel import Session, select

from . import advisor
from .catalog import estimate_hours, remaining_hours
from .deals import deal_out
from .models import Entry, Game, Goal, Lane, LaneItem, Subgenre, Status
from .sagas import Sagas, load as load_sagas, wait_text

# Duración supuesta de los juegos sin horas todavía, solo para el reparto de los días
UNKNOWN_HOURS = 30.0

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
    turn: Optional[int] = None  # orden en que el cálculo lo ha puesto a jugar
    # Solo los de la Reserva
    pinned: Optional[int] = None  # puesto en «Los siguientes»
    waiting: bool = False  # está en Pendientes (prioridad alta); si no, en la Reserva
    order: int = 0  # su sitio en la lista (Pendientes y, detrás, la Reserva)
    fit: Optional[advisor.Score] = None  # cómo encaja en el hueco que queda libre antes
    owned: bool = True  # False = de la wishlist
    block: Optional[str] = None  # por qué no puede entrar todavía: «repeated» | «saga» | «unreleased» | «snoozed»
    block_text: Optional[str] = None
    after: set[int] = field(default_factory=set)  # los de su saga que hay que terminar antes


@dataclass
class ScheduledLane:
    lane: Lane
    items: list[ScheduledItem] = field(default_factory=list)
    upcoming: list[ScheduledItem] = field(default_factory=list)  # los de la Reserva que irían entrando en este hueco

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
    pool: list[ScheduledItem] = field(default_factory=list)  # Pendientes y Reserva, en el orden en que entrarían
    context: Optional[advisor.Context] = None  # con qué se ha puntuado la Reserva
    sagas: Sagas = field(default_factory=Sagas)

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
        """Lo que te queda de los huecos y Pendientes. La Reserva es para después."""
        return sum(l.remaining_hours for l in self.lanes) + sum(si.remaining_hours or 0 for si in self.pool if si.waiting)

    @property
    def last_lane_end(self) -> Optional[date]:
        ends = [si.end for l in self.lanes for si in l.pending + l.upcoming if si.end]
        return max(ends) if ends else None

    @property
    def free(self) -> list[ScheduledLane]:
        """Los huecos sin juego."""
        return [l for l in self.lanes if not l.pending]

    @property
    def next_to_finish(self) -> Optional[ScheduledLane]:
        """El hueco con el juego en marcha que antes se acaba."""
        current = [l for l in self.lanes if l.current and l.current.end]
        playing = [l for l in current if l.current.start and l.current.start <= self.today] or current
        return min(playing, key=lambda l: l.current.end) if playing else None

    @property
    def next_in(self) -> Optional[ScheduledItem]:
        """El que entraría ahora mismo en un hueco: de Pendientes o, si ninguno puede, de la Reserva."""
        ready = [si for si in self.pool if si.block in (None, "repeated")]
        return next((si for si in ready if si.block is None), None) or next(iter(ready), None)

    @property
    def first_to_empty(self) -> Optional[ScheduledLane]:
        candidates = [l for l in self.lanes if l.empties_on]
        return min(candidates, key=lambda l: l.empties_on) if candidates else None

    @property
    def full_lanes_end(self) -> Optional[date]:
        """Fin de los huecos y Pendientes con las horas del día bien repartidas."""
        if not self.lanes or self.hours_per_day <= 0:
            return None
        days = self.remaining_hours / self.hours_per_day
        return self.today + timedelta(days=math.ceil(days))


def _round_days(days: float) -> int:
    return int(math.floor(days + 0.5))


def player_profile(session: Session, today: date, sagas: Sagas) -> advisor.Profile:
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
    profile = advisor.profile_from(((g, e, s.family if s else None) for g, e, s in rows), goals)
    for game_id, chain in sagas.by_game.items():
        before = chain.previous(game_id) if chain.ordered else None
        if before:
            profile.previous[game_id] = (before.game.name, before.finished)
        elif chain.ordered is not None:
            profile.loose.add(game_id)
    return profile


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
) -> Schedule:
    today = today or date.today()
    lanes = session.exec(select(Lane).order_by(Lane.position, Lane.code)).all()
    sagas = load_sagas(session)
    schedule = Schedule(
        lanes=[],
        hours_per_day=hours_per_day,
        today=today,
        parallel=parallel,
        active_ids=set(active_ids or []),
        profile=player_profile(session, today, sagas),
        sagas=sagas,
    )

    for lane in lanes:
        sl = ScheduledLane(lane=lane)
        items = session.exec(
            select(LaneItem).where(LaneItem.lane_id == lane.id).order_by(LaneItem.position, LaneItem.id)
        ).all()
        pos = 0
        for item in items:
            game = session.get(Game, item.game_id)
            entry = session.exec(select(Entry).where(Entry.game_id == item.game_id)).first()
            si = _scheduled(session, item, game, entry)
            if not item.done:
                si.after = {m.game.id for m in sagas.before(game.id)}
                pos += 1
                si.position = pos
            sl.items.append(si)
        schedule.lanes.append(sl)

    # Primero sin la Reserva, para saber qué hueco queda libre antes; con eso se ordena y se rellenan los demás
    _simulate(schedule, schedule.active_ids)
    _rank_pool(session, schedule)
    _simulate(schedule, schedule.active_ids)
    return schedule


def _scheduled(session: Session, item, game: Game, entry: Optional[Entry]) -> ScheduledItem:
    return ScheduledItem(
        item=item,
        game=game,
        entry=entry,
        subgenre=session.get(Subgenre, entry.subgenre_id) if entry and entry.subgenre_id else None,
        total_hours=estimate_hours(game, entry),
        remaining_hours=remaining_hours(game, entry),
    )


def _family(si: Optional[ScheduledItem]) -> Optional[str]:
    return si.subgenre.family if si and si.subgenre else None


def _rank_pool(session: Session, schedule: Schedule) -> None:
    """Pone en orden lo que puede entrar: «Los siguientes», Pendientes y Reserva, cada uno por puntos y con los que esperan detrás."""
    from .pool import families_touched, reserve_items, snoozed, waiting_ids

    # Con un hueco vacío, entra ahí; si no, en el del juego que antes se acaba
    leaving = None if schedule.free else schedule.next_to_finish
    finished = last_finished(schedule)
    schedule.context = ctx = advisor.Context(
        today=schedule.today,
        hours_per_day=schedule.speed,
        last=_as_last(leaving.current) if leaving else (finished[0] if finished else None),
        busy={_family(l.current): l.current.game.name for l in schedule.lanes if l is not leaving and _family(l.current)},
        profile=schedule.profile,
        touched=families_touched(session, schedule.today),
        sagas=schedule.sagas,
    )
    away = snoozed(session, schedule.today)
    in_lanes = {si.game.id for l in schedule.lanes for si in l.pending}
    pool = []
    high = waiting_ids(session)
    for order, li in enumerate(reserve_items(session)):
        game = session.get(Game, li.game_id)
        entry = session.exec(select(Entry).where(Entry.game_id == li.game_id)).first()
        if game is None or entry is None or game.id in in_lanes:
            continue
        if entry.status in (Status.terminado, Status.completado, Status.abandonado):
            continue
        si = _scheduled(session, SimpleNamespace(id=None, done=False, done_at=None, position=None, notes=li.notes), game, entry)
        si.pinned, si.waiting, si.order = li.pinned, li.game_id in high, order
        assess(si, ctx, away, owned=True)
        pool.append(si)
        in_lanes.add(game.id)
    # Un Pendiente va antes que cualquiera de la Reserva, aunque le toque esperar; los que no se pueden proponer, al final
    waits = {None: 0, "repeated": 1, "saga": 2, "snoozed": 3, "unreleased": 4}
    pool.sort(
        key=lambda si: (
            si.pinned is None,
            si.pinned or 0,
            si.block in ("snoozed", "unreleased"),
            not si.waiting,
            waits[si.block],
            -round(si.fit.points, 3),
            si.game.id,
        )
    )
    schedule.pool = pool


def assess(si: ScheduledItem, ctx: advisor.Context, away: dict[int, date], owned: bool) -> None:
    """Puntúa un juego que podría entrar en un hueco y dice si algo se lo impide."""
    family = _family(si)
    si.owned = owned
    si.fit = advisor.score_candidate(si.game, si.entry, family, si.remaining_hours, deal_out(si.game), owned, ctx)
    if si.waiting:
        si.fit.add(18, "lo tienes en Pendientes", "wish", shown=0.3)
    before = ctx.sagas.before(si.game.id)
    si.after = {m.game.id for m in before}
    released = si.game.release_date
    if released and released > ctx.today:
        si.block, si.block_text = "unreleased", "Aún no ha salido"
    elif si.game.id in away and si.pinned is None:
        until = away[si.game.id]
        si.block, si.block_text = "snoozed", f"No se propone hasta el {until.day} de {MONTHS[until.month - 1]}"
    elif before:
        si.block, si.block_text = "saga", wait_text(before)
    elif family in ctx.busy:
        si.block, si.block_text = "repeated", f"Espera: ya tienes {ctx.busy[family]}, también {family}"


def _simulate(schedule: Schedule, active_ids: set[int]) -> None:
    """Pone fechas de inicio y fin jugando `slots` juegos a la vez (días sin redondear, como en el Excel)."""
    for sl in schedule.lanes:
        sl.upcoming = []
        for si in sl.pending:
            si.start = si.end = si.turn = None
    for si in schedule.pool:
        si.start = si.end = si.turn = None
    hpd = schedule.hours_per_day
    if hpd <= 0:
        return
    today = schedule.today
    slots = schedule.slots
    queues = {i: list(sl.pending) for i, sl in enumerate(schedule.lanes) if sl.pending}
    pool = list(schedule.pool)
    # Desde cuándo espera el hueco (días respecto a hoy; nunca ha tenido turno = muy atrás), para turnarse.
    last_turn: dict[int, float] = {}
    for i, sl in enumerate(schedule.lanes):
        dones = [si.item.done_at for si in sl.items if si.item.done and si.item.done_at]
        last_turn[i] = float((max(dones) - today).days) if dones else -1e9
    finished_before = last_finished(schedule)
    turns_given = 0
    running: dict[int, float] = {}  # hueco -> horas que le quedan al juego en curso
    now = 0.0

    def day(t: float) -> date:
        return today + timedelta(days=_round_days(t))

    def waits(si: ScheduledItem) -> bool:
        """Si antes va otro de su saga que aún está en un hueco o en la Reserva."""
        return bool(si.after & ({q[0].game.id for q in queues.values() if q} | {c.game.id for c in pool}))

    def start(i: int) -> None:
        nonlocal turns_given
        si = queues[i][0]
        si.start = day(now)
        turns_given += 1
        si.turn = turns_given
        running[i] = UNKNOWN_HOURS if si.remaining_hours is None else si.remaining_hours

    def refill(i: int) -> None:
        """El hueco se ha quedado sin juego: entra el siguiente de la Reserva que no repita subgénero."""
        queues.pop(i, None)
        if not pool:
            return
        busy = {_family(q[0]) for q in queues.values()} - {None}
        ready = [c for c in pool if not waits(c)] or pool
        si = next((c for c in ready if _family(c) not in busy), ready[0])
        pool.remove(si)
        queues[i] = [si]
        schedule.lanes[i].upcoming.append(si)

    def choose(waiting: list[int]) -> int:
        if schedule.parallel <= 0 or not finished_before:
            return min(waiting, key=lambda i: (last_turn[i], i))

        def points(i: int) -> float:
            si = queues[i][0]
            waited = now - last_turn[i] if last_turn[i] > -1e8 else None
            turn = advisor.Turn(_family(si), si.game, si.entry, si.remaining_hours, waited)
            return round(advisor.score_turn(turn, finished_before, schedule.profile).points, 3)

        return max(waiting, key=lambda i: (points(i), -i))

    def fill() -> None:
        while len(running) < slots:
            waiting = [i for i in queues if i not in running]
            if not waiting:
                return
            # Primero lo que va antes en su saga; si solo queda eso por delante, espera a que acabe
            ready = [i for i in waiting if not waits(queues[i][0])]
            if not ready and running:
                return
            waiting = ready or waiting
            if schedule.parallel > 0:
                # No empieza un juego del mismo subgénero que otro en marcha: entra antes otro.
                # Si todos chocan, espera (sus horas van a los que están en marcha).
                busy = {_family(queues[i][0]) for i in running} - {None}
                free = [i for i in waiting if _family(queues[i][0]) not in busy]
                if not free and running:
                    return
                waiting = free or waiting
            start(choose(waiting))

    # Primero los marcados «Jugando ahora».
    for i, q in list(queues.items()):
        if q[0].game.id in active_ids:
            start(i)
    # Si has marcado alguno, hoy juegas solo esos (todas las horas para ellos); si no, se empieza ya.
    if not running:
        fill()
    # Los huecos que están vacíos se rellenan después, para no adelantar a lo que ya tienes dentro
    for i in range(len(schedule.lanes)):
        if i not in queues:
            refill(i)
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
            si.end = None if si.remaining_hours is None else day(now)
            last_turn[i] = now
            finished_before.insert(0, _as_last(si))
            if not queues[i]:
                refill(i)
        fill()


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
