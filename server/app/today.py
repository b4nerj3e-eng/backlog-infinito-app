"""Panel «Hoy»: lo que juegas ahora de los carriles, el relleno de la semana y los MMO con plan, cada uno con su objetivo del día."""
from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Optional

from sqlmodel import Session, select

from . import app_settings
from .catalog import remaining_hours
from .models import Entry, Game, LaneItem, Status, Tracker, TrackerItem

ACTIVE_KEY = "active_games"
DONE_KEY = "today_done"

# Objetivo del día por defecto según el juego (si el seguimiento no tiene uno propio).
DEFAULT_GOALS = {
    "warframe": "Una misión o un mapa",
    "honkai star rail": "Gasta el poder trazacaminos (un par de emisiones)",
    "genshin": "Gasta la resina",
    "zenless": "Gasta la batería",
    "wuthering": "Gasta la onda",
    "arknights": "Gasta la cordura",
    "guild wars 2": "Una misión de historia",
    "elder scrolls online": "Una misión de zona o una mazmorra",
    "old republic": "Una misión de clase",
    "lord of the rings online": "Una misión de la épica",
    "lost ark": "Las diarias (Caos y Guardián)",
    "black desert": "Una misión principal",
    "neverwinter": "Una misión de campaña",
    "dune": "Una misión o un rato de exploración",
}


def _norm(text: str) -> str:
    from .integrations import _norm as n

    return n(text)


# ---------------------------------------------------------------- Activos de los carriles


def active_games(session: Session) -> list[int]:
    try:
        return [int(x) for x in json.loads(app_settings.get_value(session, ACTIVE_KEY) or "[]")]
    except (ValueError, TypeError):
        return []


def set_active(session: Session, game_id: int, active: bool) -> list[int]:
    ids = [i for i in active_games(session) if i != game_id]
    if active:
        ids.append(game_id)
    app_settings.set_value(session, ACTIVE_KEY, json.dumps(ids))
    return ids


# ---------------------------------------------------------------- Niveles subidos hoy

LEVELS_KEY = "today_level_ups"


def record_level_change(session: Session, item: TrackerItem, old: Optional[int], new: Optional[int], today: Optional[date] = None) -> None:
    """Apunta el nivel con el que empezó el día cada clase/personaje y el último al que llegó.

    Sirve para que el objetivo diario («sube 1 nivel») se marque solo al subir en la lista o al sincronizar.
    """
    if new is None or old == new or item.id is None:
        return
    today = today or date.today()
    try:
        data = json.loads(app_settings.get_value(session, LEVELS_KEY) or "{}")
    except ValueError:
        data = {}
    if data.get("date") != today.isoformat():
        data = {"date": today.isoformat(), "items": {}}
    entry = data["items"].get(str(item.id)) or {"from": old or 0}
    entry["to"] = new
    entry["at"] = len(data["items"]) + 1 if str(item.id) not in data["items"] else entry.get("at", 1)
    data["items"][str(item.id)] = entry
    # El más reciente, el último: para mostrar «85 → 86» del último que subiste
    data["last"] = str(item.id)
    app_settings.set_value(session, LEVELS_KEY, json.dumps(data))


def _level_up_today(session: Session, tracker_id: int, today: date) -> Optional[tuple[TrackerItem, int]]:
    try:
        data = json.loads(app_settings.get_value(session, LEVELS_KEY) or "{}")
    except ValueError:
        return None
    if data.get("date") != today.isoformat():
        return None
    ups = {int(k): v for k, v in (data.get("items") or {}).items() if (v.get("to") or 0) > (v.get("from") or 0)}
    if not ups:
        return None
    items = {i.id: i for i in _items(session, tracker_id) if i.id in ups}
    if not items:
        return None
    last = int(data.get("last") or 0)
    item_id = last if last in items else next(iter(items))
    return items[item_id], ups[item_id]["to"]


# ---------------------------------------------------------------- Hecho hoy


def _done_data(session: Session, today: date) -> dict:
    try:
        data = json.loads(app_settings.get_value(session, DONE_KEY) or "{}")
    except ValueError:
        return {}
    return data if data.get("date") == today.isoformat() else {}


def _done_today(session: Session, today: date) -> set[str]:
    return set(_done_data(session, today).get("keys", []))


def set_done(session: Session, key: str, done: bool, today: Optional[date] = None) -> bool:
    """Devuelve True si al marcar un objetivo semanal la rotación pasa a la semana siguiente."""
    if key.startswith("week:"):
        from .relleno import mark_week_goal

        return mark_week_goal(session, int(key[5:]), done)
    today = today or date.today()
    data = _done_data(session, today)
    keys = set(data.get("keys", []))
    goals = dict(data.get("goals", {}))
    # Se guarda el objetivo tal como estaba al marcarlo: si luego subes más niveles
    # (p. ej. FF14 del 81 al 83), sigue saliendo «81 → 82» como hecho y no el siguiente.
    if done and key not in keys:
        row = next((r for r in today_panel(session, today) if r["key"] == key), None)
        if row and row.get("goal"):
            goals[key] = row["goal"]
        # En WoW Forever el objetivo es el siguiente paso: marcarlo aquí también lo da por hecho en el plan
        if row and not row["done"] and key.startswith("tracker:"):
            from .plans import today_step

            today_step(session, int(key[8:]), True)
    if not done:
        goals.pop(key, None)
        if key in keys and key.startswith("tracker:"):
            from .plans import today_step

            today_step(session, int(key[8:]), False)
    (keys.add if done else keys.discard)(key)
    app_settings.set_value(
        session, DONE_KEY, json.dumps({"date": today.isoformat(), "keys": sorted(keys), "goals": goals})
    )
    return False


# ---------------------------------------------------------------- Objetivos


def _fmt_h(h: float) -> str:
    if h < 1:
        return f"{round(h * 60)} min"
    whole = int(h)
    mins = round((h - whole) * 60)
    return f"{whole} h" + (f" {mins} min" if mins else "")


def _backlog_rows(session: Session, today: date) -> list[dict]:
    from .models import Lane, PlaySession

    # Objetivo del día: tus horas/día (las de Ajustes, no el ritmo real, que cuenta los días
    # sin jugar) repartidas entre los juegos que llevas ahora. La fecha de fin, la de Carriles.
    ids = []
    for gid in active_games(session):
        game = session.get(Game, gid)
        entry = session.exec(select(Entry).where(Entry.game_id == gid)).first()
        if game and not (entry and entry.status in (Status.terminado, Status.completado, Status.abandonado)):
            ids.append((gid, game, entry))
    if not ids:
        return []
    share = app_settings.hours_per_day(session) / len(ids)
    ends = {}
    try:
        from .routers.lanes import _schedule

        for sl in _schedule(session, today).lanes:
            for si in sl.pending:
                ends[si.game.id] = si.end
    except Exception:  # pragma: no cover
        pass
    rows = []
    for gid, game, entry in ids:
        left = remaining_hours(game, entry)
        lane_item = session.exec(select(LaneItem).where(LaneItem.game_id == gid, LaneItem.done == False)).first()  # noqa: E712
        lane = session.get(Lane, lane_item.lane_id) if lane_item else None
        played = sum(
            r.minutes
            for r in session.exec(
                select(PlaySession).where(PlaySession.game_id == gid, PlaySession.day == today, PlaySession.confirmed == True)  # noqa: E712
            ).all()
        ) / 60
        parts = []
        if left:
            parts.append(f"Te quedan {_fmt_h(left)}")
        end = ends.get(gid)
        if end:
            parts.append(f"acabas hacia el {end.day}/{end.month}")
        if played:
            parts.insert(0, f"Hoy llevas {_fmt_h(played)}")
        from .retro import retro_for, retro_line

        retro = retro_for(session, gid)
        if retro and retro_line(retro):
            parts.append(retro_line(retro))
        target = min(share, left) if left else share
        rows.append(
            {
                "key": f"game:{gid}",
                "kind": "backlog",
                "game": game.name,
                "game_id": gid,
                "tracker_id": None,
                "cover_url": game.custom_cover_url or game.grid_url or game.cover_url,
                "badge": lane.code if lane else None,
                "color": lane.color if lane else None,
                "goal": f"Juega {_fmt_h(target)}",
                "detail": " · ".join(parts) or None,
                "played_today": played >= target - 1e-6,
            }
        )
    return rows


def _items(session: Session, tracker_id: int) -> list[TrackerItem]:
    return list(session.exec(select(TrackerItem).where(TrackerItem.tracker_id == tracker_id).order_by(TrackerItem.position)).all())


def _plan_goal(session: Session, tracker: Tracker) -> tuple[Optional[str], Optional[str]]:
    from .integrations import load_profile, source_for
    from .plans import plan_out

    plan = plan_out(session, tracker)
    if not plan:
        return None, None
    # Paso a paso (WoW Forever)
    if plan.get("next_step"):
        step = next(s for s in plan["steps"] if s["id"] == plan["next_step"])
        who = f"{step['who']}: " if step.get("who") else ""
        return f"Paso {step['number']} · {who}{step['text']}", f"{plan['steps_done']} de {len(plan['steps'])} pasos hechos"
    # Fases (FF14): el primer objetivo pendiente de la fase en curso
    for block in plan["blocks"]:
        phase = next((p for p in block["phases"] if p["id"] == block["current"]), None)
        if not phase:
            continue
        target = next((t for t in phase["targets"] if not t["done"]), None)
        if not target:
            continue
        lvl = target.get("level")
        goal = f"Sube 1 nivel a {target['name']}" + (f" ({lvl} → {lvl + 1})" if lvl else "")
        detail = f"Fase {phase['number']} · {phase['progress'][0]}/{phase['progress'][1]}"
        if target.get("target"):
            detail += f" · objetivo nivel {target['target']}"
        if source_for(tracker.title or "") == "ff14":
            bars = {(_norm(b.get("name", ""))): b for b in (load_profile(session, "ff14") or {}).get("bars") or []}
            bar = bars.get(_norm(target["name"]))
            if bar and bar.get("progress"):
                detail += f" · llevas el {round(bar['progress'] * 100)} %"
        return goal, detail
    return None, None


def _tracker_goal(session: Session, tracker: Tracker, name: str) -> tuple[str, Optional[str]]:
    goal, detail = _plan_goal(session, tracker)
    if goal:
        return goal, detail
    items = _items(session, tracker.id)
    if tracker.kind == "levels":
        active = [i for i in items if i.status not in ("hecho", "descartado") and i.level is not None]
        if active:
            low = min(active, key=lambda i: i.level or 0)
            return f"Sube 1 nivel a {low.name} ({low.level} → {low.level + 1})", None
    own = (tracker.daily_goal or "").strip()
    key = _norm(name)
    default = next((g for k, g in DEFAULT_GOALS.items() if k in key), None)
    goal = own or default or "Un rato"
    nxt = next((i for i in items if i.status == "en_curso"), None) or next((i for i in items if i.status == "pendiente"), None)
    if nxt:
        detail = "Sigue con " + (f"{nxt.section} · " if nxt.section else "") + nxt.name
    else:
        detail = None
    return goal, detail


def today_panel(session: Session, today: Optional[date] = None) -> list[dict]:
    from .relleno import current_week

    today = today or date.today()
    rows = _backlog_rows(session, today)
    week = current_week(session, today)
    from .place import parked_relleno_game_ids

    parked = parked_relleno_game_ids(session)
    trackers = session.exec(select(Tracker).where(Tracker.archived == False).order_by(Tracker.position)).all()  # noqa: E712
    for t in trackers:
        if t.game_id in parked:
            continue
        in_rotation = week is not None and t.rotation_week == week
        # Fuera de la rotación pero con objetivo diario (FF14 «1 Nivel», WoW «Planning WoW»): todos los días.
        always = t.rotation_week is None and bool((t.daily_goal or "").strip())
        if not (in_rotation or always):
            continue
        game = session.get(Game, t.game_id)
        name = t.title or (game.name if game else "")
        goal, detail = _tracker_goal(session, t, name)
        leveled = _level_up_today(session, t.id, today) if not in_rotation else None
        if leveled:
            # Has subido nivel hoy (en la lista o al sincronizar): objetivo cumplido con el último nivel subido
            item, to = leveled
            goal = f"Sube 1 nivel a {item.name} ({to - 1} → {to})"
        rows.append(
            {
                # En la rotación el check es «objetivo de la semana cumplido»; al cumplir todos, rota
                "key": f"week:{t.id}" if in_rotation else f"tracker:{t.id}",
                "kind": "relleno",
                "game": name,
                "game_id": t.game_id,
                "tracker_id": t.id,
                "cover_url": (game.custom_cover_url or game.grid_url or game.cover_url) if game else None,
                "badge": f"Semana {week}" if in_rotation else "Diario",
                "goal": goal,
                "detail": detail,
                "leveled_today": bool(leveled),
            }
        )
    done_data = _done_data(session, today)
    done = set(done_data.get("keys", []))
    done_goals = done_data.get("goals", {})
    from .relleno import week_done_ids

    week_done = week_done_ids(session)
    for r in rows:
        if r["key"].startswith("week:"):
            r["done"] = int(r["key"][5:]) in week_done
        else:
            leveled = bool(r.pop("leveled_today", False))
            r["done"] = r["key"] in done or bool(r.pop("played_today", False)) or leveled
            if r["done"] and not leveled and done_goals.get(r["key"]):
                r["goal"] = done_goals[r["key"]]
    return rows
