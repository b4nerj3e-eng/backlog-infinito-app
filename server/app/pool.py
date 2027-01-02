"""De dónde se rellenan los huecos de Carriles: Pendientes (prioridad alta) y Reserva (baja, para cuando se acaben)."""
from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Optional

from sqlmodel import Session, select

from . import app_settings
from .catalog import only_year_known
from .models import Entry, GameList, Lane, LaneItem, ListItem, PlaySession, Status, StoreGame, Subgenre, TrophySet

SNOOZE_KEY = "suggest_snoozed"
SNOOZE_DAYS = 30


def pool_lists(session: Session) -> list[GameList]:
    """Pendientes y Reserva, en ese orden."""
    lists = session.exec(select(GameList).where(GameList.role.in_(("pendientes", "reserva")))).all()
    return sorted(lists, key=lambda gl: (gl.role != "pendientes", gl.id))


def reserve_items(session: Session) -> list[ListItem]:
    """Lo que puede entrar en un hueco: los de Pendientes y, detrás, los de la Reserva."""
    rank = {gl.id: n for n, gl in enumerate(pool_lists(session))}
    items = session.exec(select(ListItem).where(ListItem.list_id.in_(list(rank)))).all()
    return sorted(items, key=lambda li: (rank[li.list_id], li.position, li.id))


def waiting_ids(session: Session) -> set[int]:
    """Los juegos de Pendientes."""
    lists = [gl.id for gl in pool_lists(session) if gl.role == "pendientes"]
    return set(session.exec(select(ListItem.game_id).where(ListItem.list_id.in_(lists))).all())


def reserve_ids(session: Session) -> set[int]:
    return {li.game_id for li in reserve_items(session)}


def set_next(session: Session, game_ids: list[int]) -> None:
    """«Los siguientes», en este orden. El que no esté en la lista vuelve a ordenarlo la app."""
    order = {gid: n for n, gid in enumerate(dict.fromkeys(game_ids), start=1)}
    for li in reserve_items(session):
        li.pinned = order.get(li.game_id)
        session.add(li)


def next_ids(session: Session) -> list[int]:
    return [li.game_id for li in sorted((li for li in reserve_items(session) if li.pinned), key=lambda li: li.pinned)]


# ---------------------------------------------------------------- «Ahora no»


def _saved(session: Session) -> dict[str, str]:
    try:
        return json.loads(app_settings.get_value(session, SNOOZE_KEY) or "{}")
    except ValueError:
        return {}


def snoozed(session: Session, today: date) -> dict[int, date]:
    """Los que has dicho «Ahora no» y hasta cuándo no se proponen."""
    out = {int(k): date.fromisoformat(v) for k, v in _saved(session).items()}
    return {gid: until for gid, until in out.items() if until > today}


def snooze(session: Session, game_id: int, on: bool, today: Optional[date] = None) -> None:
    today = today or date.today()
    away = snoozed(session, today)
    away.pop(game_id, None)
    if on:
        away[game_id] = today + timedelta(days=SNOOZE_DAYS)
    app_settings.set_value(session, SNOOZE_KEY, json.dumps({str(k): v.isoformat() for k, v in away.items()}))


# ---------------------------------------------------------------- Hace cuánto no tocas un género


def families_touched(session: Session, today: date) -> dict[str, tuple[date, bool]]:
    """Género -> (último día que consta que jugaste a uno, si de ese solo se sabe el año). Sin contar el Relleno."""
    skip = {
        li.game_id
        for gl in session.exec(select(GameList).where(GameList.role.in_(("relleno", "abandonados")))).all()
        for li in session.exec(select(ListItem).where(ListItem.list_id == gl.id)).all()
    }
    families = {s.id: s.family for s in session.exec(select(Subgenre)).all()}
    family_of = {}
    out: dict[str, tuple[date, bool]] = {}

    def saw(game_id: Optional[int], day: Optional[date], only_year: bool = False) -> None:
        family = family_of.get(game_id)
        if not family or not day:
            return
        day = min(day, today)
        known = out.get(family)
        # Con la misma fecha manda la que se sabe con exactitud
        if known is None or (day, not only_year) > (known[0], not known[1]):
            out[family] = (day, only_year)

    for entry in session.exec(select(Entry)).all():
        if entry.subgenre_id in families and entry.game_id not in skip and not entry.wishlist:
            family_of[entry.game_id] = families[entry.subgenre_id]
            if entry.completion_date:
                saw(entry.game_id, entry.completion_date, only_year_known(entry.completion_date))
    for game_id, day in session.exec(select(PlaySession.game_id, PlaySession.day).where(PlaySession.confirmed == True)).all():  # noqa: E712
        saw(game_id, day)
    for game_id, day in session.exec(select(StoreGame.game_id, StoreGame.last_played)).all():
        saw(game_id, day)
    for game_id, day in session.exec(select(TrophySet.game_id, TrophySet.last_on)).all():
        saw(game_id, day)
    return out


# ---------------------------------------------------------------- De las colas a Pendientes


def has_queues(session: Session) -> bool:
    open_items = session.exec(select(LaneItem.lane_id).where(LaneItem.done == False)).all()  # noqa: E712
    return len(open_items) != len(set(open_items)) or bool(_mixed(session))


def _mixed(session: Session) -> list[ListItem]:
    """Los que venían de una cola y la 0.1.84 dejó en la Reserva, mezclados con los demás."""
    reserva = [gl.id for gl in pool_lists(session) if gl.role == "reserva"]
    return list(session.exec(select(ListItem).where(ListItem.list_id.in_(reserva), ListItem.queued.is_not(None))).all())


def split_pending(session: Session) -> int:
    """Devuelve a Pendientes lo que estaba en las colas de los carriles, en el mismo orden."""
    from .place import pendientes_place

    mixed = _mixed(session)
    if mixed:
        list_id = int(pendientes_place(session).split(":", 1)[1])
        for li in mixed:
            li.list_id = list_id
            session.add(li)
        session.flush()
    return len(mixed)


def flatten_queues(session: Session, today: Optional[date] = None) -> int:
    """Cada hueco se queda con un juego y el resto de su cola pasa a Pendientes, en el orden en que tocaban.

    Hace falta una vez (antes cada carril tenía su cola), y al importar el Excel o restaurar una copia de entonces.
    """
    from .lanes import build_schedule
    from .place import pendientes_place
    from .today import active_games

    moved = split_pending(session)
    active = active_games(session)
    rest: set[int] = set()
    for lane in session.exec(select(Lane)).all():
        items = session.exec(
            select(LaneItem).where(LaneItem.lane_id == lane.id, LaneItem.done == False).order_by(LaneItem.position, LaneItem.id)  # noqa: E712
        ).all()
        if len(items) > 1:
            stays = next((i for i in items if i.game_id in active), items[0])
            rest |= {i.id for i in items if i is not stays}
    if not rest:
        return moved

    # Lo que se queda en un hueco no está además en una lista
    kept = set(session.exec(select(LaneItem.game_id).where(LaneItem.done == False, LaneItem.id.not_in(rest))).all())  # noqa: E712
    for li in reserve_items(session):
        if li.game_id in kept:
            session.delete(li)
    session.flush()
    schedule = build_schedule(session, app_settings.hours_per_day(session), today, app_settings.parallel_games(session), active)
    queued = [(sl.lane.position, n, si) for sl in schedule.lanes for n, si in enumerate(sl.pending) if si.item.id in rest]
    queued.sort(key=lambda q: (q[2].start or date.max, q[2].turn or 0, q[1], q[0]))

    list_id = int(pendientes_place(session).split(":", 1)[1])
    already = {li.game_id: li for li in reserve_items(session)}
    first = min((li.position for li in already.values()), default=1) - len(queued)
    for n, (_, _, si) in enumerate(queued):
        li = already.get(si.game.id) or ListItem(list_id=list_id, game_id=si.game.id)
        li.list_id, li.position = list_id, first + n
        li.queued = n + 1
        li.notes = li.notes or si.item.notes
        session.add(li)
        if si.entry and si.entry.status == Status.jugando:
            si.entry.status = Status.pendiente
            session.add(si.entry)
        session.delete(si.item)
    session.flush()
    return moved + len(queued)
