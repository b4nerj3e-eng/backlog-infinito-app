"""Relleno (MMO, gachas y juegos sin fin) y objetivos: lógica común."""
from __future__ import annotations

from datetime import date
from typing import Optional

from sqlmodel import Session, select

from . import app_settings
from .models import Game, GameList, Goal, ListItem, Tracker, TrackerItem

STATUSES = ("pendiente", "en_curso", "hecho", "descartado")


def rotation_weeks(session: Session) -> int:
    """Semanas del ciclo de rotación (0 = sin rotación)."""
    try:
        return max(0, int(app_settings.get_value(session, "rotation_weeks") or 0))
    except ValueError:
        return 0


def current_week(session: Session, today: Optional[date] = None) -> Optional[int]:
    """Semana de la rotación que toca (1..N). No cambia por calendario: avanza cuando cumples
    los objetivos de todos los juegos de esa semana (las semanas que no juegas no cuentan)."""
    n = rotation_weeks(session)
    if n == 0:
        return None
    raw = app_settings.get_value(session, "rotation_current")
    if raw.isdigit():
        return min(max(int(raw), 1), n)
    # Antes iba por calendario: se toma la semana que tocaba y a partir de ahí ya no cambia sola
    today = today or date.today()
    try:
        anchor = date.fromisoformat(app_settings.get_value(session, "rotation_anchor"))
    except ValueError:
        anchor = today
    anchor_monday = anchor.toordinal() - anchor.weekday()
    today_monday = today.toordinal() - today.weekday()
    week = (today_monday - anchor_monday) // 7 % n + 1
    app_settings.set_value(session, "rotation_current", str(week))
    session.commit()
    return week


def set_current_week(session: Session, week: int, today: Optional[date] = None) -> None:
    """Hace que esta semana sea la semana `week` del ciclo (y empieza sin objetivos cumplidos)."""
    app_settings.set_value(session, "rotation_current", str(week))
    app_settings.set_value(session, "rotation_done", "[]")


def week_done_ids(session: Session) -> set[int]:
    import json

    try:
        return set(json.loads(app_settings.get_value(session, "rotation_done") or "[]"))
    except ValueError:
        return set()


def mark_week_goal(session: Session, tracker_id: int, done: bool) -> bool:
    """Marca cumplido el objetivo de la semana de un juego. Si ya están todos los de la semana,
    pasa a la siguiente. Devuelve True si ha rotado."""
    import json

    ids = week_done_ids(session)
    (ids.add if done else ids.discard)(tracker_id)
    app_settings.set_value(session, "rotation_done", json.dumps(sorted(ids)))
    week = current_week(session)
    if week is None:
        return False
    in_week = [
        t.id
        for t in session.exec(select(Tracker).where(Tracker.archived == False, Tracker.rotation_week == week)).all()  # noqa: E712
    ]
    if in_week and all(i in ids for i in in_week):
        set_current_week(session, week % rotation_weeks(session) + 1)
        return True
    return False


def item_out(item: TrackerItem, goals: Optional[dict] = None) -> dict:
    extra = (goals or {}).get(item.id) or {}
    return {
        **extra,
        "id": item.id,
        "section": item.section,
        "name": item.name,
        "note": item.note,
        "status": item.status,
        "level": item.level,
        "target": item.target,
        "position": item.position,
        "fun": item.fun,
    }


def migrate_fun_notes(session) -> int:
    """Antes la diversión iba en la nota («Diversión 7/10»): pasa al campo propio."""
    import re

    n = 0
    for item in session.exec(select(TrackerItem).where(TrackerItem.note.is_not(None))).all():
        m = re.search(r"(?i)diversi[oó]n\s*(\d+)(?:\s*/\s*10)?", item.note or "")
        if not m:
            continue
        if item.fun is None:
            item.fun = max(1, min(int(m.group(1)), 10))
        item.note = (item.note[: m.start()] + item.note[m.end() :]).strip(" ·,-") or None
        session.add(item)
        n += 1
    if n:
        session.commit()
    return n


def tracker_items(session: Session, tracker_id: int) -> list[TrackerItem]:
    return list(
        session.exec(
            select(TrackerItem).where(TrackerItem.tracker_id == tracker_id).order_by(TrackerItem.position, TrackerItem.id)
        ).all()
    )


def _is_done(item: TrackerItem, kind: str, goals: Optional[dict] = None) -> bool:
    if item.status in ("hecho", "descartado"):
        return True
    if goals and item.id in goals:
        return goals[item.id]["closed"]
    return kind == "levels" and item.target is not None and item.level is not None and item.level >= item.target


def next_item(items: list[TrackerItem], kind: str, goals: Optional[dict] = None) -> Optional[TrackerItem]:
    """Lo siguiente que toca: lo que está en curso o, si no hay, lo primero pendiente."""
    active = [i for i in items if not _is_done(i, kind, goals)]
    return next((i for i in active if i.status == "en_curso"), active[0] if active else None)


def tracker_out(session: Session, tracker: Tracker, with_items: bool = False) -> dict:
    from .serialize import game_art, game_card

    game = session.get(Game, tracker.game_id)
    items = tracker_items(session, tracker.id)
    counted = [i for i in items if i.status != "descartado"]
    from .levelcap import item_goals

    goals = item_goals(session, tracker, items)
    done = sum(1 for i in counted if _is_done(i, tracker.kind, goals))
    nxt = next_item(items, tracker.kind, goals)
    # Con plan por fases manda el orden de la fase en curso (p. ej. el Monk antes que el Paladin)
    from .plans import plan_out

    plan = plan_out(session, tracker)
    by_step = next((i for i in items if plan and i.id == plan["next_item"]), None)
    if by_step:
        nxt = by_step  # el paso a paso decide a quién le toca
    elif plan:
        for block in plan["blocks"]:
            phase = next((p for p in block["phases"] if p["id"] == block["current"]), None)
            first = next((t for t in phase["targets"] if not t["done"]), None) if phase else None
            pick = next((i for i in items if first and i.id == first["item_id"]), None)
            if pick:
                nxt = pick
                break
    by_steps = bool(plan and plan["steps"])
    out = {
        "id": tracker.id,
        "title": tracker.title or (game.name if game else ""),
        "kind": tracker.kind,
        "notes": tracker.notes,
        "rotation_week": tracker.rotation_week,
        "daily_goal": tracker.daily_goal,
        "archived": tracker.archived,
        "position": tracker.position,
        "game": game_card(session, game) if game else None,
        # Con paso a paso (WoW Forever) el avance son los pasos: los personajes no tienen meta propia
        "done": plan["steps_done"] if by_steps else done,
        "total": len(plan["steps"]) if by_steps else len(counted),
        "unit": "pasos" if by_steps else None,
        "level_cap": tracker.level_cap,
        "next": item_out(nxt, goals) if nxt else None,
    }
    if with_items:
        if game:
            out["game"]["background_url"] = game_art(game)  # cabecera de la ficha
        out["items"] = [item_out(i, goals) for i in items]
        from .integrations import load_profile, source_for

        src = source_for(out["title"]) or (source_for(game.name) if game else None)
        out["profile"] = load_profile(session, src) if src else None
        out["plan"] = plan
        from .history import sets_out

        out["trophies"] = sets_out(session, tracker.game_id)
    return out


def relleno_games(session: Session) -> list[Game]:
    """Juegos de las listas de Relleno, en el orden de las listas."""
    lists = session.exec(select(GameList).where(GameList.role == "relleno")).all()
    seen: set[int] = set()
    games = []
    for gl in lists:
        for li in session.exec(select(ListItem).where(ListItem.list_id == gl.id).order_by(ListItem.position)).all():
            if li.game_id not in seen:
                seen.add(li.game_id)
                game = session.get(Game, li.game_id)
                if game:
                    games.append((gl.name, game))
    return games


def goal_out(session: Session, goal: Goal) -> dict:
    game = session.get(Game, goal.game_id) if goal.game_id else None
    return {
        "id": goal.id,
        "year": goal.year,
        "month": goal.month,
        "category": goal.category,
        "text": goal.text,
        "done": goal.done,
        "position": goal.position,
        "game": {"id": game.id, "name": game.name, "cover_url": game.custom_cover_url or game.grid_url or game.cover_url}
        if game
        else None,
    }



_STOP = {"the", "of", "a", "an", "and", "dlc", "expansion", "chapter", "pack", "volume", "vol", "edition", "de", "el", "la", "los", "las", "y"}


def item_key(text: str, game_name: str = "") -> str:
    """Nombre comparable: sin el nombre del juego delante, sin signos ni palabras de relleno."""
    import re
    import unicodedata

    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    for prefix in {game_name.lower(), game_name.split(":")[0].lower()} - {""}:
        p = unicodedata.normalize("NFKD", prefix).encode("ascii", "ignore").decode()
        if t.startswith(p):
            t = t[len(p):]
    t = re.sub(r"\b[ivx]+\b(?=\s*[-:])", " ", t)  # «Volume II -»
    words = [w for w in re.split(r"[^a-z0-9]+", t) if w and w not in _STOP]
    return " ".join(words)


def same_item(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    short, long = (a, b) if len(a) <= len(b) else (b, a)
    return len(short) >= 4 and f" {short} " in f" {long} "


def dedupe_igdb_items(session: Session, tracker: Tracker, game_name: str) -> int:
    """Quita las expansiones de IGDB que repiten algo que ya tenías (si siguen pendientes)."""
    items = session.exec(select(TrackerItem).where(TrackerItem.tracker_id == tracker.id)).all()
    mine = [item_key(x, game_name) for i in items if i.section not in ("Expansiones", "DLC") for x in (i.name, i.section) if x]
    n = 0
    for i in items:
        if i.section in ("Expansiones", "DLC") and i.status == "pendiente":
            if any(same_item(item_key(i.name, game_name), m) for m in mine):
                session.delete(i)
                n += 1
    return n


def dedupe_all_igdb_items(session: Session) -> int:
    n = 0
    for t in session.exec(select(Tracker)).all():
        game = session.get(Game, t.game_id)
        n += dedupe_igdb_items(session, t, game.name if game else "")
    if n:
        session.commit()
    return n


def has_progress(session: Session, tracker: Tracker) -> bool:
    """¿Hay algo hecho, en curso o con nivel, o un plan? Si no, pausarlo es lo mismo que no seguirlo."""
    from .models import PlanPhase, PlanStep

    for i in tracker_items(session, tracker.id):
        if i.status in ("hecho", "en_curso"):
            return True
        if tracker.kind == "levels" and (i.level or 0) > 1:
            return True
    if session.exec(select(PlanPhase).where(PlanPhase.tracker_id == tracker.id)).first():
        return True
    return session.exec(select(PlanStep).where(PlanStep.tracker_id == tracker.id)).first() is not None


def drop_tracker(session: Session, tracker: Tracker) -> None:
    for item in tracker_items(session, tracker.id):
        session.delete(item)
    session.delete(tracker)


def drop_empty_paused(session: Session) -> int:
    """Los pausados sin ningún progreso vuelven a «Relleno sin seguimiento»."""
    n = 0
    for t in session.exec(select(Tracker).where(Tracker.archived == True)).all():  # noqa: E712
        if not has_progress(session, t):
            drop_tracker(session, t)
            n += 1
    if n:
        session.commit()
    return n
