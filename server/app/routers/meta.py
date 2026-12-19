"""Ajustes, subgéneros, etiquetas y listas."""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .. import app_settings
from ..catalog import get_or_create_subgenre
from ..db import get_session
from ..models import Entry, Game, GameList, ListItem, Subgenre
from ..serialize import game_card, subgenre_out

router = APIRouter(prefix="/api", tags=["ajustes y listas"])


class SettingsBody(BaseModel):
    hours_per_day: Optional[float] = Field(default=None, gt=0, le=24)
    # fixed: las horas/día que pones; real: tu media de las últimas 4 semanas según las sesiones
    pace_mode: Optional[Literal["fixed", "real"]] = None
    # Juegos de los carriles que llevas a la vez; 0 = todos los carriles a la vez
    parallel_games: Optional[int] = Field(default=None, ge=0, le=20)


def _settings_out(session: Session) -> dict:
    from ..sessions import pace_mode, real_pace

    return {
        "hours_per_day": app_settings.hours_per_day(session),
        "pace_mode": pace_mode(session),
        "parallel_games": app_settings.parallel_games(session),
        "real_hours_per_day": real_pace(session),
    }


@router.get("/settings")
def get_settings_(session: Session = Depends(get_session)):
    return _settings_out(session)


@router.put("/settings")
def put_settings(body: SettingsBody, session: Session = Depends(get_session)):
    if body.hours_per_day is not None:
        app_settings.set_value(session, "hours_per_day", str(body.hours_per_day))
    if body.parallel_games is not None:
        app_settings.set_value(session, "parallel_games", str(body.parallel_games))
    if body.pace_mode is not None:
        app_settings.set_value(session, "pace_mode", body.pace_mode)
    session.commit()
    return _settings_out(session)


@router.post("/subgenres/auto")
def auto_subgenres(scope: str = "finished", session: Session = Depends(get_session)):
    """Pone subgénero (según IGDB) a los juegos que no tienen: terminados (finished) o todos (all)."""
    from ..subgenre_guess import apply_auto_subgenres

    return apply_auto_subgenres(session, "all" if scope == "all" else "finished")


@router.get("/subgenres")
def list_subgenres(session: Session = Depends(get_session)):
    subs = session.exec(select(Subgenre).order_by(Subgenre.family, Subgenre.variant)).all()
    counts: dict[int, int] = {}
    for e in session.exec(select(Entry)).all():
        if e.subgenre_id:
            counts[e.subgenre_id] = counts.get(e.subgenre_id, 0) + 1
    return [{**subgenre_out(s), "games": counts.get(s.id, 0)} for s in subs]


class SubgenreBody(BaseModel):
    family: str = Field(min_length=1)
    variant: Optional[str] = None
    color: Optional[str] = None


@router.post("/subgenres", status_code=201)
def create_subgenre(body: SubgenreBody, session: Session = Depends(get_session)):
    sub = get_or_create_subgenre(session, body.family.strip(), (body.variant or "").strip() or None)
    if body.color:
        sub.color = body.color
    session.commit()
    return subgenre_out(sub)


@router.patch("/subgenres/{sub_id}")
def update_subgenre(sub_id: int, body: SubgenreBody, session: Session = Depends(get_session)):
    sub = session.get(Subgenre, sub_id)
    if not sub:
        raise HTTPException(404, "No existe ese subgénero.")
    sub.family = body.family.strip()
    sub.variant = (body.variant or "").strip() or None
    sub.color = body.color
    session.commit()
    return subgenre_out(sub)


@router.get("/tags")
def list_tags(session: Session = Depends(get_session)):
    counts: dict[str, int] = {}
    for e in session.exec(select(Entry)).all():
        for t in e.tags or []:
            counts[t] = counts.get(t, 0) + 1
    return [{"tag": t, "games": n} for t, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))]


@router.get("/lists")
def list_lists(session: Session = Depends(get_session)):
    out = []
    for gl in session.exec(select(GameList).order_by(GameList.name)).all():
        n = len(session.exec(select(ListItem).where(ListItem.list_id == gl.id)).all())
        out.append({"id": gl.id, "name": gl.name, "role": gl.role, "games": n})
    return out


class ListBody(BaseModel):
    name: str = Field(min_length=1)
    role: Optional[str] = None


@router.post("/lists", status_code=201)
def create_list(body: ListBody, session: Session = Depends(get_session)):
    if session.exec(select(GameList).where(GameList.name == body.name)).first():
        raise HTTPException(409, "Ya hay una lista con ese nombre.")
    gl = GameList(name=body.name, role=body.role)
    session.add(gl)
    session.commit()
    return {"id": gl.id, "name": gl.name, "role": gl.role, "games": 0}


@router.get("/lists/{list_id}")
def get_list(list_id: int, session: Session = Depends(get_session)):
    gl = session.get(GameList, list_id)
    if not gl:
        raise HTTPException(404, "No existe esa lista.")
    items = session.exec(select(ListItem).where(ListItem.list_id == gl.id).order_by(ListItem.position)).all()
    return {
        "id": gl.id,
        "name": gl.name,
        "role": gl.role,
        "items": [{**game_card(session, session.get(Game, li.game_id)), "list_item_id": li.id, "notes": li.notes} for li in items],
    }


class ListItemBody(BaseModel):
    game_id: int
    notes: Optional[str] = None


@router.post("/lists/{list_id}/items", status_code=201)
def add_to_list(list_id: int, body: ListItemBody, session: Session = Depends(get_session)):
    gl = session.get(GameList, list_id)
    if not gl or not session.get(Game, body.game_id):
        raise HTTPException(404, "No existe esa lista o ese juego.")
    if not session.exec(select(ListItem).where(ListItem.list_id == gl.id, ListItem.game_id == body.game_id)).first():
        n = len(session.exec(select(ListItem).where(ListItem.list_id == gl.id)).all())
        session.add(ListItem(list_id=gl.id, game_id=body.game_id, position=n + 1, notes=body.notes))
        session.commit()
    return get_list(list_id, session)


@router.delete("/lists/{list_id}/items/{game_id}")
def remove_from_list(list_id: int, game_id: int, session: Session = Depends(get_session)):
    item = session.exec(select(ListItem).where(ListItem.list_id == list_id, ListItem.game_id == game_id)).first()
    if not item:
        raise HTTPException(404, "Ese juego no está en la lista.")
    session.delete(item)
    session.commit()
    return get_list(list_id, session)
