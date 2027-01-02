"""Carriles: los huecos con lo que juegas, la Reserva de la que se rellenan y las sugerencias."""
from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .. import app_settings
from ..catalog import get_or_create_entry, touch
from ..db import get_session
from ..importers.carriles_excel import LANE_COLORS
from ..lanes import build_schedule
from ..models import Game, Lane, LaneItem, Status
from ..place import free_lane, home_place, pendientes_place, set_place
from ..pool import next_ids, set_next, snooze
from ..sagas import check_turn
from ..serialize import candidate_out, schedule_out
from ..sessions import effective_hours_per_day

router = APIRouter(prefix="/api/lanes", tags=["carriles"])


def _schedule(session: Session, today: Optional[date] = None):
    from ..today import active_games

    return build_schedule(
        session,
        effective_hours_per_day(session, today),
        today,
        parallel=app_settings.parallel_games(session),
        active_ids=active_games(session),
    )


def _item(session: Session, item_id: int) -> LaneItem:
    item = session.get(LaneItem, item_id)
    if item is None:
        raise HTTPException(404, "No existe ese elemento de carril.")
    return item


def _renumber(session: Session, lane_id: int) -> None:
    items = session.exec(select(LaneItem).where(LaneItem.lane_id == lane_id).order_by(LaneItem.position, LaneItem.id)).all()
    for i, it in enumerate(items, start=1):
        it.position = i * 10


def _mark_current_playing(session: Session, lane_id: int) -> None:
    items = session.exec(select(LaneItem).where(LaneItem.lane_id == lane_id).order_by(LaneItem.position, LaneItem.id)).all()
    first = next((i for i in items if not i.done), None)
    if first:
        entry = get_or_create_entry(session, session.get(Game, first.game_id))
        if entry.status == Status.pendiente:
            entry.status = Status.jugando
            touch(entry)


@router.get("")
def get_lanes(today: Optional[date] = None, session: Session = Depends(get_session)):
    return schedule_out(session, _schedule(session, today))


class NewLane(BaseModel):
    code: str
    name: Optional[str] = None
    color: Optional[str] = None


@router.post("", status_code=201)
def create_lane(body: NewLane, session: Session = Depends(get_session)):
    if session.exec(select(Lane).where(Lane.code == body.code)).first():
        raise HTTPException(409, "Ya existe un carril con ese código.")
    n = len(session.exec(select(Lane)).all())
    session.add(Lane(code=body.code, name=body.name, position=n + 1, color=body.color or LANE_COLORS[n % len(LANE_COLORS)]))
    session.commit()
    return schedule_out(session, _schedule(session))


class Enter(BaseModel):
    game_id: int
    active: bool = False  # «Jugar ya»: además queda marcado «Jugando ahora»
    replace: Optional[int] = None  # con los huecos llenos: el juego que vuelve a su lista


@router.post("/enter", status_code=201)
def enter(body: Enter, session: Session = Depends(get_session)):
    """Mete un juego en un hueco libre o en el de otro, que vuelve a la lista de la que salió."""
    from ..today import set_active

    game = session.get(Game, body.game_id)
    if not game:
        raise HTTPException(404, "No existe ese juego.")
    if session.exec(select(LaneItem).where(LaneItem.game_id == game.id, LaneItem.done == False)).first():  # noqa: E712
        raise HTTPException(409, "Ese juego ya está en un hueco.")
    try:
        check_turn(session, game)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    code = ""
    if body.replace is not None:
        out = session.exec(select(LaneItem).where(LaneItem.game_id == body.replace, LaneItem.done == False)).first()  # noqa: E712
        if out is None:
            raise HTTPException(404, "El juego que quieres cambiar ya no está en un hueco.")
        code = session.get(Lane, out.lane_id).code
        set_place(session, session.get(Game, body.replace), home_place(session, body.replace))
    was_wishlist = get_or_create_entry(session, game).wishlist
    try:
        set_place(session, game, f"lane:{code}")
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    if was_wishlist:
        from ..subgenre_guess import fill_subgenre

        fill_subgenre(session, get_or_create_entry(session, game), game)
    if body.active:
        set_active(session, game.id, True)
    session.commit()
    return schedule_out(session, _schedule(session))


class Finish(BaseModel):
    status: Status = Status.terminado
    hours_played: Optional[float] = None
    finished_on: Optional[date] = None
    rating: Optional[int] = Field(default=None, ge=1, le=10)
    review: Optional[str] = None


@router.post("/items/{item_id}/done")
def finish_item(item_id: int, body: Finish = Finish(), session: Session = Depends(get_session)):
    """Marca un juego como acabado. Su hueco se queda libre: el siguiente lo eliges tú."""
    item = _item(session, item_id)
    item.done = True
    item.done_at = body.finished_on or date.today()
    entry = get_or_create_entry(session, session.get(Game, item.game_id))
    entry.status = body.status
    entry.completion_date = item.done_at if body.status != Status.abandonado else entry.completion_date
    if body.hours_played is not None:
        entry.hours_played = body.hours_played
        entry.playtime_source = "manual"
    if body.rating is not None:
        entry.rating = body.rating
    if body.review is not None:
        entry.review = body.review.strip() or None
    touch(entry)
    from ..today import set_active

    set_active(session, item.game_id, False)
    session.commit()
    return schedule_out(session, _schedule(session))


class Active(BaseModel):
    active: bool = True


@router.put("/active/{game_id}")
def set_active_game(game_id: int, body: Active = Active(), session: Session = Depends(get_session)):
    """Marca un juego de los carriles como «jugando ahora» (sale en Hoy). Puede haber varios."""
    from ..today import set_active

    if not session.get(Game, game_id):
        raise HTTPException(404, "Ese juego no existe.")
    ids = set_active(session, game_id, body.active)
    session.commit()
    return {"active": ids}


@router.post("/items/{item_id}/undo")
def undo_item(item_id: int, session: Session = Depends(get_session)):
    """Deshace un «Terminado»: el juego vuelve a un hueco libre o, si no hay, a su lista."""
    item = _item(session, item_id)
    game = session.get(Game, item.game_id)
    entry = get_or_create_entry(session, game)
    entry.status = Status.pendiente
    entry.completion_date = None
    touch(entry)
    try:
        item.lane_id = free_lane(session, session.get(Lane, item.lane_id).code).id
        item.done, item.done_at = False, None
        session.flush()
        _mark_current_playing(session, item.lane_id)
    except ValueError:
        home = home_place(session, game.id)
        session.delete(item)
        session.flush()
        set_place(session, game, home)
    session.commit()
    return schedule_out(session, _schedule(session))


@router.delete("/items/{item_id}")
def delete_item(item_id: int, session: Session = Depends(get_session)):
    """Saca un juego de su hueco. Vuelve a la lista de la que salió (Pendientes o Reserva)."""
    item = _item(session, item_id)
    if not item.done:
        set_place(session, session.get(Game, item.game_id), home_place(session, item.game_id))
    else:
        session.delete(item)
        session.commit()
    return schedule_out(session, _schedule(session))


# ---------------------------------------------------------------- Reserva


def _pool_out(session: Session) -> dict:
    schedule = _schedule(session)
    cards = [candidate_out(session, si, sagas=schedule.sagas) for si in schedule.pool]
    chains = schedule.sagas.chains
    return {
        "sagas": {"count": len(chains), "undecided": sum(1 for c in chains if c.ordered is None)},
        "next": [c for c in cards if c["pinned"] is not None],
        "rest": [c for c in cards if c["pinned"] is None],
    }


@router.get("/reserve")
def get_reserve(session: Session = Depends(get_session)):
    """Pendientes y Reserva: «Los siguientes», en tu orden, y el resto por lo que mejor encaja (Pendientes, antes)."""
    return _pool_out(session)


class NextOnes(BaseModel):
    game_ids: list[int]


@router.put("/next")
def put_next(body: NextOnes, session: Session = Depends(get_session)):
    """Qué juegos están en «Los siguientes» y en qué orden."""
    set_next(session, body.game_ids)
    session.commit()
    return _pool_out(session)


@router.post("/next/{game_id}")
def pin_next(game_id: int, session: Session = Depends(get_session)):
    """Pone un juego el primero de «Los siguientes». Si es de la wishlist, pasa a Pendientes."""
    game = session.get(Game, game_id)
    if not game:
        raise HTTPException(404, "No existe ese juego.")
    from ..pool import reserve_ids

    if game_id not in reserve_ids(session):
        set_place(session, game, pendientes_place(session))
    set_next(session, [game_id, *next_ids(session)])
    session.commit()
    return _pool_out(session)


# ---------------------------------------------------------------- Sugerencias


class Snooze(BaseModel):
    on: bool = True


@router.put("/snooze/{game_id}")
def put_snooze(game_id: int, body: Snooze = Snooze(), session: Session = Depends(get_session)):
    """«Ahora no»: deja de proponerse durante un mes (o vuelve a salir)."""
    if not session.get(Game, game_id):
        raise HTTPException(404, "No existe ese juego.")
    snooze(session, game_id, body.on)
    if body.on:
        set_next(session, [gid for gid in next_ids(session) if gid != game_id])
    session.commit()
    return _pool_out(session)


@router.get("/suggestions")
def suggestions(session: Session = Depends(get_session)):
    """El que mejor encaja y uno por cada criterio."""
    from ..suggest import CRITERIA, overview

    schedule = _schedule(session)
    best, rows = overview(session, schedule)
    leaving = schedule.next_to_finish
    return {
        "free": len(schedule.free),
        # Lo que sigues jugando, para cuando acabas uno
        "playing": [
            sl.current.game.name for sl in schedule.lanes if sl.current and sl.current.start and sl.current.start <= schedule.today
        ],
        "frees_on": leaving.current.end if leaving and not schedule.free else None,
        "best": candidate_out(session, best, 4) if best else None,
        "criteria": [
            {"key": c.key, "title": c.title, "text": text, "game": candidate_out(session, si)} for c, si, text in rows
        ],
        "filters": [{"key": c.key, "label": c.label, "title": c.title} for c in CRITERIA],
    }


@router.get("/suggestions/list")
def suggestion_list(criteria: str = "", limit: int = 40, session: Session = Depends(get_session)):
    """La lista de un criterio, o de varios combinados («short,rated»)."""
    from ..suggest import BY_KEY, ranked

    keys = list(dict.fromkeys(k for k in criteria.split(",") if k))
    if any(k not in BY_KEY for k in keys):
        raise HTTPException(422, "No conozco ese criterio.")
    rows = ranked(session, _schedule(session), keys)
    return {"count": len(rows), "results": [{**candidate_out(session, si), "text": text} for si, text in rows[:limit]]}
