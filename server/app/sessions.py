"""Registro de sesiones de juego, ritmo real y propuestas a partir de las horas de Steam/PSN."""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlmodel import Session, select

from . import app_settings
from .models import Entry, Game, PlanStep, PlaySession, Tracker

PACE_DAYS = 28
MIN_STORE_DELTA = 10  # minutos


def _store_hours(session: Session, game_id: int) -> bool:
    from .stores import store_playtime

    return store_playtime(session, game_id) is not None


def session_out(session: Session, s: PlaySession) -> dict:
    game = session.get(Game, s.game_id)
    return {
        "id": s.id,
        "game_id": s.game_id,
        "game": game.name if game else "?",
        "day": s.day.isoformat(),
        "minutes": s.minutes,
        "note": s.note,
        "source": s.source,
        "confirmed": s.confirmed,
    }


def _next_step(session: Session, game_id: int) -> Optional[PlanStep]:
    for t in session.exec(select(Tracker).where(Tracker.game_id == game_id)).all():
        step = session.exec(
            select(PlanStep).where(PlanStep.tracker_id == t.id, PlanStep.done == False).order_by(PlanStep.number)  # noqa: E712
        ).first()
        if step:
            return step
    return None


def next_step_text(session: Session, game_id: int) -> Optional[str]:
    step = _next_step(session, game_id)
    if not step:
        return None
    return " · ".join(x for x in (step.who, step.text) if x)


def add_session(
    session: Session,
    game_id: int,
    minutes: int,
    day: Optional[date] = None,
    note: Optional[str] = None,
    plan_step: bool = False,
) -> PlaySession:
    """Apunta una sesión. Suma las horas al juego si sus horas no vienen de Steam/PSN."""
    entry = session.exec(select(Entry).where(Entry.game_id == game_id)).first()
    add = entry is not None and (entry.playtime_source == "manual" or not _store_hours(session, game_id))
    if plan_step:
        step = _next_step(session, game_id)
        if step:
            step.done = True
            step.done_at = datetime.now(timezone.utc).replace(microsecond=0)
            session.add(step)
            if not note:
                note = " · ".join(x for x in (f"Paso {step.number}", step.who, step.text) if x)
    s = PlaySession(game_id=game_id, day=day or date.today(), minutes=max(minutes, 0), note=note, added_hours=add)
    if add and entry is not None:
        entry.hours_played = round((entry.hours_played or 0) + s.minutes / 60, 2)
        session.add(entry)
    session.add(s)
    session.commit()
    session.refresh(s)
    return s


def delete_session(session: Session, s: PlaySession) -> None:
    if s.added_hours:
        entry = session.exec(select(Entry).where(Entry.game_id == s.game_id)).first()
        if entry is not None:
            entry.hours_played = max(round((entry.hours_played or 0) - s.minutes / 60, 2), 0)
            session.add(entry)
    session.delete(s)
    session.commit()


def confirm_session(session: Session, s: PlaySession, minutes: Optional[int] = None, note: Optional[str] = None) -> PlaySession:
    """Acepta una propuesta de tiendas (las horas ya las puso la tienda: no se suman)."""
    if minutes is not None:
        s.minutes = max(minutes, 0)
    if note is not None:
        s.note = note or None
    s.confirmed = True
    session.add(s)
    session.commit()
    session.refresh(s)
    return s


def record_store_deltas(
    session: Session, minutes_by_game: dict[int, int], today: Optional[date] = None, played_on: Optional[dict[int, date]] = None
) -> int:
    """Compara las horas de tienda con la última vez: si subieron, propone una sesión.

    Va al último día que jugaste según la tienda (`played_on`), si es de esta semana; si no se sabe, a hoy.
    """
    today = today or date.today()
    raw = app_settings.get_value(session, "playtime_snapshot")
    snap = {int(k): v for k, v in json.loads(raw).items()} if raw else None
    made = 0
    if snap is not None:
        for game_id, minutes in minutes_by_game.items():
            prev = snap.get(game_id)
            if prev is None:
                continue
            delta = minutes - prev
            if delta < MIN_STORE_DELTA:
                continue
            day = (played_on or {}).get(game_id) or today
            if not today - timedelta(days=7) <= day <= today:
                day = today
            row = session.exec(
                select(PlaySession).where(
                    PlaySession.game_id == game_id, PlaySession.day == day, PlaySession.source == "tiendas"
                )
            ).first()
            if row:
                row.minutes += delta
            else:
                row = PlaySession(game_id=game_id, day=day, minutes=delta, source="tiendas", confirmed=False)
                made += 1
            session.add(row)
    app_settings.set_value(session, "playtime_snapshot", json.dumps({str(k): v for k, v in minutes_by_game.items()}))
    return made


def real_pace(session: Session, today: Optional[date] = None) -> Optional[float]:
    """Horas al día de media en las últimas 4 semanas (los días sin jugar cuentan como 0). None si apenas hay datos."""
    today = today or date.today()
    since = today - timedelta(days=PACE_DAYS - 1)
    rows = session.exec(
        select(PlaySession).where(PlaySession.confirmed == True, PlaySession.day >= since, PlaySession.day <= today)  # noqa: E712
    ).all()
    if len({r.day for r in rows}) < 3:
        return None
    return round(sum(r.minutes for r in rows) / 60 / PACE_DAYS, 2)


def pace_mode(session: Session) -> str:
    return app_settings.get_value(session, "pace_mode") or "fixed"


def effective_hours_per_day(session: Session, today: Optional[date] = None) -> float:
    if pace_mode(session) == "real":
        real = real_pace(session, today)
        if real:
            return real
    return app_settings.hours_per_day(session)


def summary(session: Session, today: Optional[date] = None) -> dict:
    """Horas por semana (12) y por mes (12), juegos de los últimos 30 días y ritmo."""
    today = today or date.today()
    week0 = today - timedelta(days=today.weekday())
    first_week = week0 - timedelta(weeks=11)
    first_month = date(today.year - (1 if today.month < 12 else 0), (today.month % 12) + 1, 1)
    rows = session.exec(
        select(PlaySession).where(PlaySession.confirmed == True, PlaySession.day >= min(first_week, first_month))  # noqa: E712
    ).all()
    weeks = defaultdict(int)
    week_games = defaultdict(lambda: defaultdict(int))
    months = defaultdict(int)
    games = defaultdict(int)
    for r in rows:
        if r.day >= first_week:
            monday = (r.day - timedelta(days=r.day.weekday())).isoformat()
            weeks[monday] += r.minutes
            week_games[monday][r.game_id] += r.minutes
        if r.day >= first_month:
            months[r.day.strftime("%Y-%m")] += r.minutes
        if r.day > today - timedelta(days=30):
            games[r.game_id] += r.minutes

    def ranking(minutes: dict[int, int]) -> list[dict]:
        out = []
        for gid, mins in sorted(minutes.items(), key=lambda kv: -kv[1]):
            g = session.get(Game, gid)
            out.append({"game_id": gid, "name": g.name if g else "?", "hours": round(mins / 60, 1)})
        return out

    week_list = []
    for i in range(12):
        d = first_week + timedelta(weeks=i)
        week_list.append({"start": d.isoformat(), "hours": round(weeks[d.isoformat()] / 60, 1), "games": ranking(week_games[d.isoformat()])})
    month_list = []
    y, m = first_month.year, first_month.month
    for _ in range(12):
        k = f"{y}-{m:02d}"
        month_list.append({"month": k, "hours": round(months[k] / 60, 1)})
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return {
        "weeks": week_list,
        "months": month_list,
        "top_games": ranking(games)[:8],
        "pace": {
            "mode": pace_mode(session),
            "fixed": app_settings.hours_per_day(session),
            "real": real_pace(session, today),
        },
    }
