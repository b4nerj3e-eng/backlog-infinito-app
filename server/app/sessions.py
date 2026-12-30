"""Registro de sesiones de juego, ritmo real y propuestas a partir de las horas de Steam/PSN."""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, timedelta
from typing import Optional

from sqlmodel import Session, select

from . import app_settings
from .models import Entry, Game, PlanStep, PlaySession, StoreGame, Tracker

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
            from .plans import complete_step

            complete_step(session, step, True)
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


def _new_minutes(sg: StoreGame, today: date) -> int:
    """Minutos de una tienda que aún no se han tenido en cuenta.

    La primera vez que se lee un juego trae el total de años: eso no es tiempo nuevo, salvo que lo hayas empezado esta semana.
    """
    seen = sg.seen_minutes
    if seen is None:
        fresh = sg.first_played is not None and today - timedelta(days=7) <= sg.first_played <= today
        seen = 0 if fresh else sg.playtime_minutes
    return sg.playtime_minutes - seen


def record_store_deltas(session: Session, today: Optional[date] = None, min_minutes: int = MIN_STORE_DELTA) -> int:
    """Si las horas de una tienda subieron desde la última vez, propone una sesión.

    Va al último día que jugaste según la tienda, si es de esta semana; si no se sabe, a hoy.
    Lo que no llega a `min_minutes` se guarda para la próxima vez, en vez de perderse.
    """
    from .stores import ACCOUNT_STORES

    today = today or date.today()
    by_game: dict[int, list[StoreGame]] = defaultdict(list)
    for sg in session.exec(select(StoreGame).where(StoreGame.playtime_minutes != None)).all():  # noqa: E711
        if sg.game_id is None:
            sg.seen_minutes = sg.playtime_minutes
            session.add(sg)
        else:
            by_game[sg.game_id].append(sg)
    made = 0
    for game_id, rows in by_game.items():
        # El total de la cuenta (Warframe, GW2) ya incluye lo jugado en Steam o PlayStation: si está, solo cuenta ese
        account = [sg for sg in rows if sg.store in ACCOUNT_STORES]
        delta = sum(max(_new_minutes(sg, today), 0) for sg in account or rows)
        small = 0 < delta < min_minutes
        for sg in rows:
            if small and sg in (account or rows) and _new_minutes(sg, today) > 0:
                sg.seen_minutes = sg.playtime_minutes - _new_minutes(sg, today)
            else:
                sg.seen_minutes = sg.playtime_minutes
            session.add(sg)
        if delta <= 0 or small:
            continue
        day = max((sg.last_played for sg in rows if sg.last_played), default=today)
        if not today - timedelta(days=7) <= day <= today:
            day = today
        # Lo que ya aceptaste no se toca: lo nuevo se vuelve a preguntar
        row = session.exec(
            select(PlaySession).where(
                PlaySession.game_id == game_id,
                PlaySession.day == day,
                PlaySession.source == "tiendas",
                PlaySession.confirmed == False,  # noqa: E712
            )
        ).first()
        if row:
            row.minutes += delta
        else:
            row = PlaySession(game_id=game_id, day=day, minutes=delta, source="tiendas", confirmed=False)
            made += 1
        session.add(row)
    return made


def check_played(session: Session, today: Optional[date] = None) -> list[dict]:
    """Lo que has jugado esta semana según las tiendas y lo que tienes apuntado, para ver qué falta."""
    from .stores import suggest_game

    today = today or date.today()
    since = today - timedelta(days=7)
    rows = session.exec(
        select(StoreGame).where(StoreGame.last_played != None, StoreGame.last_played >= since)  # noqa: E711
    ).all()
    linked: dict[int, list[StoreGame]] = defaultdict(list)
    out = []
    for sg in rows:
        if sg.game_id is not None:
            linked[sg.game_id].append(sg)
            continue
        if not sg.playtime_minutes:
            continue
        game = suggest_game(session, sg)
        out.append(
            {
                "store_game_id": sg.id,
                "stores": [sg.store],
                "name": sg.name,
                "last_played": sg.last_played.isoformat(),
                "suggested": {"id": game.id, "name": game.name} if game else None,
            }
        )
    pending = {
        p.game_id: p for p in session.exec(select(PlaySession).where(PlaySession.confirmed == False)).all()  # noqa: E712
    }
    for game_id in set(linked) | set(pending):
        game = session.get(Game, game_id)
        if game is None:
            continue
        sgs = linked.get(game_id, [])
        wait = session.exec(
            select(PlaySession).where(PlaySession.game_id == game_id, PlaySession.confirmed == False)  # noqa: E712
        ).all()
        last = max([sg.last_played for sg in sgs] or [p.day for p in wait])
        logged = session.exec(select(PlaySession).where(PlaySession.game_id == game_id, PlaySession.confirmed == True)).all()  # noqa: E712
        recent = [sg.recent_minutes for sg in sgs if sg.recent_minutes]
        # Steam cuenta los últimos 14 días: lo que no esté apuntado ni propuesto en ellos es lo que puede faltar
        two_weeks = today - timedelta(days=14)
        counted = sum(p.minutes for p in [*logged, *wait] if p.day >= two_weeks)
        out.append(
            {
                "game_id": game_id,
                "stores": sorted({sg.store for sg in sgs}),
                "name": game.name,
                "last_played": last.isoformat(),
                "logged_day": sum(p.minutes for p in logged if p.day == last),
                "pending": [session_out(session, p) for p in sorted(wait, key=lambda p: p.day, reverse=True)],
                "recent": sum(recent) if recent else None,
                "logged_recent": sum(p.minutes for p in logged if p.day >= two_weeks),
                "missing": max(sum(recent) - counted, 0),
            }
        )
    out.sort(key=lambda r: r["name"].lower())
    out.sort(key=lambda r: r["last_played"], reverse=True)
    return out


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
