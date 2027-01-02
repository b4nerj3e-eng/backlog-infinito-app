"""Sagas: verlas, decir si importa el orden y cambiarlo."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

from .. import sagas
from ..db import get_session
from ..models import Game, Saga

router = APIRouter(prefix="/api", tags=["sagas"])


def _all(session: Session) -> list[dict]:
    return [sagas.chain_out(session, c) for c in sagas.load(session).chains]


@router.get("/sagas")
def get_sagas(session: Session = Depends(get_session)):
    """Las sagas de las que tienes dos juegos o más. «ordered» null = por decidir."""
    return _all(session)


class SagaPatch(BaseModel):
    ordered: Optional[bool] = None
    game_ids: Optional[list[int]] = None  # los que la forman, en orden


@router.patch("/sagas/{saga_id}")
def patch_saga(saga_id: int, body: SagaPatch, session: Session = Depends(get_session)):
    saga = session.get(Saga, saga_id)
    if saga is None:
        raise HTTPException(404, "No existe esa saga.")
    if body.ordered is not None:
        saga.ordered = body.ordered
        session.add(saga)
    if body.game_ids is not None:
        sagas.set_members(session, saga, body.game_ids)
    session.commit()
    return _all(session)


class After(BaseModel):
    game_id: int


@router.put("/games/{game_id}/after")
def put_after(game_id: int, body: After, session: Session = Depends(get_session)):
    """«Va después de…»: no entra en un hueco hasta que termines el otro."""
    game, previous = session.get(Game, game_id), session.get(Game, body.game_id)
    if game is None or previous is None:
        raise HTTPException(404, "No existe ese juego.")
    if game.id == previous.id:
        raise HTTPException(422, "Un juego no puede ir después de sí mismo.")
    sagas.put_after(session, game, previous)
    session.commit()
    return _all(session)
