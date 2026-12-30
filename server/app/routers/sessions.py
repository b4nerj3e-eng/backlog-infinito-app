"""Sesiones de juego, resumen por años, repaso de la Reserva y lanzamientos de la wishlist."""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .. import app_settings, history, stores
from .. import sessions as ps
from ..catalog import only_year_known
from ..db import get_session
from ..models import Entry, Game, GameList, ListItem, PlaySession, Status, Subgenre
from ..serialize import game_card

router = APIRouter(prefix="/api", tags=["sesiones"])

FINISHED = (Status.terminado, Status.completado)


class SessionBody(BaseModel):
    game_id: int
    minutes: int = Field(ge=1, le=24 * 60)
    day: Optional[date] = None
    note: Optional[str] = None
    # WoW Forever y planes paso a paso: marca hecho el siguiente paso
    plan_step: bool = False


class ConfirmBody(BaseModel):
    minutes: Optional[int] = Field(default=None, ge=1, le=24 * 60)
    note: Optional[str] = None


@router.get("/sessions")
def list_sessions(game_id: Optional[int] = None, limit: int = 50, session: Session = Depends(get_session)):
    q = select(PlaySession).where(PlaySession.confirmed == True)  # noqa: E712
    if game_id is not None:
        q = q.where(PlaySession.game_id == game_id)
    rows = session.exec(q.order_by(PlaySession.day.desc(), PlaySession.id.desc()).limit(limit)).all()
    total = None
    if game_id is not None:
        total = sum(r.minutes for r in session.exec(select(PlaySession).where(PlaySession.game_id == game_id, PlaySession.confirmed == True)).all())  # noqa: E712
    return {
        "sessions": [ps.session_out(session, r) for r in rows],
        "total_minutes": total,
        "next_step": ps.next_step_text(session, game_id) if game_id is not None else None,
    }


@router.get("/sessions/pending")
def pending_sessions(session: Session = Depends(get_session)):
    rows = session.exec(
        select(PlaySession).where(PlaySession.confirmed == False).order_by(PlaySession.day.desc())  # noqa: E712
    ).all()
    return [ps.session_out(session, r) for r in rows]


def _check_out(session: Session, errors: list[str], syncing: bool = False) -> dict:
    return {
        "steam": stores.steam_configured(),
        "psn": stores.psn_configured(),
        "syncing": syncing,
        "errors": errors,
        "games": ps.check_played(session),
    }


@router.get("/sessions/check")
def played_check(session: Session = Depends(get_session)):
    """Lo jugado esta semana según las tiendas frente a lo apuntado, sin volver a preguntarles."""
    return _check_out(session, [])


@router.post("/sessions/check")
async def check_now(session: Session = Depends(get_session)):
    """Pregunta ahora a Steam y PlayStation y compara con lo apuntado."""
    from .. import integrations

    if integrations.status.get("running"):  # dos a la vez propondrían lo mismo dos veces
        return _check_out(session, [], syncing=True)
    return _check_out(session, await stores.sync_hours(session))


@router.post("/sessions", status_code=201)
def create_session(body: SessionBody, session: Session = Depends(get_session)):
    if not session.get(Game, body.game_id):
        raise HTTPException(404, "No existe ese juego.")
    s = ps.add_session(session, body.game_id, body.minutes, body.day, (body.note or "").strip() or None, body.plan_step)
    return ps.session_out(session, s)


def _get(session: Session, session_id: int) -> PlaySession:
    s = session.get(PlaySession, session_id)
    if not s:
        raise HTTPException(404, "No existe esa sesión.")
    return s


@router.post("/sessions/{session_id}/confirm")
def confirm(session_id: int, body: ConfirmBody, session: Session = Depends(get_session)):
    return ps.session_out(session, ps.confirm_session(session, _get(session, session_id), body.minutes, body.note))


@router.delete("/sessions/{session_id}", status_code=204)
def delete(session_id: int, session: Session = Depends(get_session)):
    ps.delete_session(session, _get(session, session_id))


@router.get("/sessions/summary")
def sessions_summary(today: Optional[date] = None, session: Session = Depends(get_session)):
    return ps.summary(session, today)


# --- Resumen por años ---


def _finished(session: Session) -> list[tuple[Game, Entry]]:
    return session.exec(
        select(Game, Entry)
        .where(Entry.game_id == Game.id)
        .where(Entry.status.in_(FINISHED))
        .where(Entry.completion_date.is_not(None))
    ).all()


@router.get("/years")
def years(session: Session = Depends(get_session)):
    """Un resumen por año de lo terminado, para compararlos."""
    by_year: dict[int, list[tuple[Game, Entry]]] = defaultdict(list)
    for g, e in _finished(session):
        by_year[e.completion_date.year].append((g, e))
    session_hours = defaultdict(int)
    for s in session.exec(select(PlaySession).where(PlaySession.confirmed == True)).all():  # noqa: E712
        session_hours[s.day.year] += s.minutes
    subs = {s.id: s.label for s in session.exec(select(Subgenre)).all()}
    out = []
    for year in sorted(set(by_year) | set(session_hours), reverse=True):
        rows = by_year.get(year, [])
        ratings = [e.rating for _, e in rows if e.rating]
        sub = Counter(subs.get(e.subgenre_id) for _, e in rows if e.subgenre_id)
        out.append(
            {
                "year": year,
                "finished": len(rows),
                "completed": sum(1 for _, e in rows if e.status == Status.completado),
                "hours": round(sum(e.hours_played or 0 for _, e in rows), 1),
                "session_hours": round(session_hours.get(year, 0) / 60, 1),
                "avg_rating": round(sum(ratings) / len(ratings), 1) if ratings else None,
                "top_subgenres": [{"label": k, "games": v} for k, v in sub.most_common(3)],
            }
        )
    return out


@router.get("/years/{year}")
def year_detail(year: int, session: Session = Depends(get_session)):
    rows = [(g, e) for g, e in _finished(session) if e.completion_date.year == year]
    rows.sort(key=lambda ge: (ge[1].completion_date, ge[0].name.lower()))
    best = max((e.rating or 0 for _, e in rows), default=0)
    longest = max(rows, key=lambda ge: ge[1].hours_played or 0, default=None)
    return {
        "year": year,
        "games": [game_card(session, g, e) for g, e in rows],
        "best": [g.name for g, e in rows if best and e.rating == best],
        "longest": {"name": longest[0].name, "hours": longest[1].hours_played} if longest and longest[1].hours_played else None,
    }


# --- Mes a mes ---


@router.get("/months/{month}")
def month_detail(month: str, session: Session = Depends(get_session)):
    """Lo jugado y lo terminado en un mes ("2026-12"), sin límite hacia atrás, y los meses con algo a cada lado."""
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise HTTPException(422, "El mes va como 2026-12.")
    played = session.exec(select(PlaySession).where(PlaySession.confirmed == True)).all()  # noqa: E712
    finished = _finished(session)
    trophies: dict[int, int] = defaultdict(int)
    known = {s.day.isoformat()[:7] for s in played}
    for gid, days in history.trophies_by_day(session):
        for day, n in days.items():
            known.add(day[:7])
            if day[:7] == month:
                trophies[gid] += n
    known |= {e.completion_date.isoformat()[:7] for _, e in finished if not only_year_known(e.completion_date)}
    rows = sorted((s for s in played if s.day.isoformat()[:7] == month), key=lambda s: (s.day, s.id), reverse=True)
    minutes = defaultdict(int)
    for s in rows:
        minutes[s.game_id] += s.minutes
    done = [(g, e) for g, e in finished if e.completion_date.isoformat()[:7] == month and not only_year_known(e.completion_date)]
    done.sort(key=lambda ge: (ge[1].completion_date, ge[0].name.lower()))
    year = int(month[:4])
    games = []
    for gid, mins in sorted(minutes.items(), key=lambda kv: -kv[1]):
        game = session.get(Game, gid)
        if game:
            games.append({**game_card(session, game), "hours_played": round(mins / 60, 1)})
    return {
        "month": month,
        "hours": round(sum(minutes.values()) / 60, 1),
        "days": len({s.day for s in rows}),
        "games": games,
        "finished": [game_card(session, g, e) for g, e in done],
        "sessions": [ps.session_out(session, s) for s in rows],
        # Con trofeos o logros ese mes: se jugó aunque no haya sesiones apuntadas
        "trophies": [
            {"game": game_card(session, g), "earned": n}
            for g, n in ((session.get(Game, gid), n) for gid, n in sorted(trophies.items(), key=lambda kv: -kv[1]))
            if g
        ],
        "prev": max((m for m in known if m < month), default=None),
        "next": min((m for m in known if m > month), default=None),
        # En diciembre: terminados ese año de los que no se sabe el mes
        "year_only": sum(1 for _, e in finished if month[5:] == "12" and e.completion_date.year == year and only_year_known(e.completion_date)),
    }


# --- Repaso de la Reserva ---

STALE_DAYS = 180


def _kept(session: Session) -> dict[str, str]:
    raw = app_settings.get_value(session, "reserva_kept")
    return json.loads(raw) if raw else {}


@router.get("/reserva/stale")
def reserva_stale(today: Optional[date] = None, session: Session = Depends(get_session)):
    """Juegos de la Reserva que llevan medio año sin moverse (sin sesiones ni cambios)."""
    today = today or date.today()
    limit = today - timedelta(days=STALE_DAYS)
    kept = _kept(session)
    lists = session.exec(select(GameList).where(GameList.role == "reserva")).all()
    out = []
    for gl in lists:
        for li in session.exec(select(ListItem).where(ListItem.list_id == gl.id).order_by(ListItem.position)).all():
            game = session.get(Game, li.game_id)
            entry = session.exec(select(Entry).where(Entry.game_id == li.game_id)).first()
            if not game or not entry:
                continue
            k = kept.get(str(game.id))
            if k and date.fromisoformat(k) > limit:
                continue
            last = entry.updated_at.date() if entry.updated_at else None
            played = session.exec(
                select(PlaySession).where(PlaySession.game_id == game.id).order_by(PlaySession.day.desc())
            ).first()
            if played and played.day > limit:
                continue
            if last and last > limit:
                continue
            card = game_card(session, game, entry)
            card["idle_days"] = (today - last).days if last else None
            out.append(card)
    out.sort(key=lambda c: -(c.get("idle_days") or 0))
    return out


@router.post("/reserva/{game_id}/keep", status_code=204)
def reserva_keep(game_id: int, session: Session = Depends(get_session)):
    """«Sigue en la Reserva»: no vuelve a salir en el repaso hasta dentro de medio año."""
    kept = _kept(session)
    kept[str(game_id)] = date.today().isoformat()
    app_settings.set_value(session, "reserva_kept", json.dumps(kept))
    session.commit()


# --- Lanzamientos de la wishlist ---


@router.get("/wishlist/releases")
def wishlist_releases(days: int = 30, today: Optional[date] = None, session: Session = Depends(get_session)):
    """Juegos de la wishlist que salen pronto o acaban de salir (desde ayer)."""
    today = today or date.today()
    rows = session.exec(
        select(Game, Entry)
        .where(Entry.game_id == Game.id)
        .where(Entry.wishlist == True)  # noqa: E712
        .where(Game.release_date.is_not(None))
        .where(Game.release_date >= today - timedelta(days=1))
        .where(Game.release_date <= today + timedelta(days=days))
    ).all()
    rows.sort(key=lambda ge: ge[0].release_date)
    out = []
    for g, e in rows:
        card = game_card(session, g, e)
        card["days_left"] = (g.release_date - today).days
        out.append(card)
    return out
