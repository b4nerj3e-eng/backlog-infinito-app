"""Carriles: lo que se juega ahora, las colas y las previsiones."""
from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .. import app_settings
from ..advisor import BEST, because, headlines
from ..catalog import get_or_create_entry, touch
from ..db import get_session
from ..lanes import build_schedule, find_clashes, playing_now, suggestions_for_lane
from ..models import Entry, Game, GameList, Lane, LaneItem, ListItem, Status
from ..sessions import effective_hours_per_day
from ..serialize import game_card, schedule_out, scheduled_item_out
from ..importers.carriles_excel import LANE_COLORS

router = APIRouter(prefix="/api/lanes", tags=["carriles"])


def _schedule(session: Session, today: Optional[date] = None, fill_today: bool = False):
    from .. import app_settings
    from ..today import active_games

    return build_schedule(
        session,
        effective_hours_per_day(session, today),
        today,
        parallel=app_settings.parallel_games(session),
        active_ids=active_games(session),
        fill_today=fill_today,
    )


def _lane(session: Session, code: str) -> Lane:
    lane = session.exec(select(Lane).where(Lane.code == code)).first()
    if lane is None:
        raise HTTPException(404, "No existe ese carril.")
    return lane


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


class NewItem(BaseModel):
    game_id: int
    position: Optional[int] = None  # posición en la cola, 1 = primero
    now: bool = False  # pasa a jugarse ya, por delante del que tocaba


@router.post("/{code}/items", status_code=201)
def add_item(code: str, body: NewItem, session: Session = Depends(get_session)):
    lane = _lane(session, code)
    game = session.get(Game, body.game_id)
    if not game:
        raise HTTPException(404, "No existe ese juego.")
    if session.exec(select(LaneItem).where(LaneItem.game_id == game.id, LaneItem.done == False)).first():  # noqa: E712
        raise HTTPException(409, "Ese juego ya está en la cola de un carril.")
    _renumber(session, lane.id)
    items = session.exec(select(LaneItem).where(LaneItem.lane_id == lane.id)).all()
    first_pending = next((i for i in sorted(items, key=lambda i: i.position) if not i.done), None)
    if body.now and first_pending:
        pos = first_pending.position - 5
        bumped = get_or_create_entry(session, session.get(Game, first_pending.game_id))
        if bumped.status == Status.jugando and not bumped.hours_played:
            bumped.status = Status.pendiente
            touch(bumped)
    elif body.position:
        pos = body.position * 10 - 5
    else:
        pos = max((i.position for i in items), default=0) + 10
    session.add(LaneItem(lane_id=lane.id, game_id=game.id, position=pos))
    entry = get_or_create_entry(session, game)
    entry.in_collection = True
    entry.wishlist = False
    session.flush()
    _renumber(session, lane.id)
    _mark_current_playing(session, lane.id)
    session.commit()
    return schedule_out(session, _schedule(session))


class Reorder(BaseModel):
    item_ids: list[int]


@router.put("/{code}/order")
def reorder(code: str, body: Reorder, session: Session = Depends(get_session)):
    lane = _lane(session, code)
    for i, item_id in enumerate(body.item_ids, start=1):
        item = _item(session, item_id)
        item.lane_id = lane.id
        item.position = i * 10
    _mark_current_playing(session, lane.id)
    session.commit()
    return schedule_out(session, _schedule(session))


class ItemPatch(BaseModel):
    lane_code: Optional[str] = None
    position: Optional[int] = None
    notes: Optional[str] = None


@router.patch("/items/{item_id}")
def patch_item(item_id: int, body: ItemPatch, session: Session = Depends(get_session)):
    item = _item(session, item_id)
    old_lane = item.lane_id
    if body.lane_code:
        item.lane_id = _lane(session, body.lane_code).id
    if body.position is not None:
        item.position = body.position * 10 - 5
    if body.notes is not None:
        item.notes = body.notes or None
    session.flush()
    for lane_id in {old_lane, item.lane_id}:
        _renumber(session, lane_id)
        _mark_current_playing(session, lane_id)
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
    """Marca un juego del carril como acabado: entra el siguiente de la cola."""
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
    _mark_current_playing(session, item.lane_id)
    from .. import app_settings
    from ..today import active_games, set_active

    was_active = item.game_id in active_games(session)
    set_active(session, item.game_id, False)
    session.flush()
    schedule = _schedule(session)
    entered = None
    if was_active and app_settings.parallel_games(session) > 0:
        # Ocupa su hueco el juego que el cálculo pone a empezar hoy: pasa a «Jugando ahora».
        active = set(active_games(session))
        planned = _schedule(session, fill_today=True)
        ready = [
            (sl.lane.code, sl.current)
            for sl in planned.lanes
            if sl.current and sl.current.start == planned.today and sl.current.game.id not in active
        ]
        if ready:
            code, c = min(ready, key=lambda cs: cs[1].turn or 0)
            set_active(session, c.game.id, True)
            entered = {"code": code, "game": c.game.name, "game_id": c.game.id, "why": because(c.why[:2])}
            schedule = _schedule(session)
    session.commit()
    return {**schedule_out(session, schedule), "entered": entered}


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
    item = _item(session, item_id)
    item.done = False
    item.done_at = None
    entry = get_or_create_entry(session, session.get(Game, item.game_id))
    entry.status = Status.pendiente
    entry.completion_date = None
    touch(entry)
    _mark_current_playing(session, item.lane_id)
    session.commit()
    return schedule_out(session, _schedule(session))


@router.delete("/items/{item_id}")
def delete_item(item_id: int, session: Session = Depends(get_session)):
    """Saca un juego del carril. Vuelve a la Reserva, para que no se quede sin sitio."""
    from ..place import reserva_place, set_place

    item = _item(session, item_id)
    if not item.done:
        set_place(session, session.get(Game, item.game_id), reserva_place(session))
        return schedule_out(session, _schedule(session))
    lane_id = item.lane_id
    session.delete(item)
    session.flush()
    _renumber(session, lane_id)
    _mark_current_playing(session, lane_id)
    session.commit()
    return schedule_out(session, _schedule(session))


@router.get("/{code}/suggestions")
def suggestions(code: str, limit: int = 10, session: Session = Depends(get_session)):
    _lane(session, code)
    schedule = _schedule(session)
    reserve_ids = {
        li.game_id
        for gl in session.exec(select(GameList).where(GameList.role == "reserva")).all()
        for li in session.exec(select(ListItem).where(ListItem.list_id == gl.id)).all()
    }
    candidates = []
    for entry in session.exec(select(Entry)).all():
        if entry.game_id in reserve_ids or entry.wishlist:
            if entry.status in (Status.terminado, Status.completado, Status.abandonado):
                continue
            candidates.append((session.get(Game, entry.game_id), entry, entry.game_id in reserve_ids or entry.in_collection))
    picked = suggestions_for_lane(session, schedule, code, candidates, limit)
    lane_s = next(sl for sl in schedule.lanes if sl.lane.code == code)
    clashes = find_clashes(schedule)
    playing = playing_now(schedule)
    busy = sorted({si.subgenre.label for c, si in playing if c != code and si.subgenre})
    return {
        "lane": code,
        "current": scheduled_item_out(session, lane_s.current, clashes) if lane_s.current else None,
        "playing": any(c == code for c, _ in playing),
        "busy": busy,
        "results": [
            {
                **game_card(session, s.game, s.entry),
                "source": "reserva" if s.game.id in reserve_ids else "wishlist",
                "why": s.score.reasons(4 if title == BEST else 2),
                "headline": title,
            }
            for s, title in zip(picked, headlines([p.score for p in picked]))
        ],
    }
