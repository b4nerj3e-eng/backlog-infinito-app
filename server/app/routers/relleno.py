"""Relleno (checklists de MMO y gachas, rotación semanal) y objetivos del mes y del año."""
from __future__ import annotations

import re
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .. import app_settings
from ..catalog import find_game
from ..integrations import auto_goals, warframe_id
from ..today import today_panel
from ..db import get_session
from ..models import Game, Goal, Tracker, TrackerItem, utcnow
from ..relleno import (
    current_week,
    goal_out,
    item_out,
    relleno_games,
    rotation_weeks,
    set_current_week,
    tracker_items,
    tracker_out,
)
from ..serialize import game_card

router = APIRouter(prefix="/api", tags=["relleno"])

ItemStatus = Literal["pendiente", "en_curso", "hecho", "descartado"]


def _tracker(session: Session, tracker_id: int) -> Tracker:
    t = session.get(Tracker, tracker_id)
    if not t:
        raise HTTPException(404, "No existe ese seguimiento.")
    return t


class TodayDone(BaseModel):
    done: bool = True


@router.get("/today")
def get_today(session: Session = Depends(get_session)):
    """Lo de hoy (para el widget)."""
    return {"today": today_panel(session)}


@router.put("/today/{key}")
def mark_today(key: str, body: TodayDone = TodayDone(), session: Session = Depends(get_session)):
    """Marca como hecho hoy el objetivo diario de un juego (key = game:ID o tracker:ID)."""
    from ..today import set_done, today_panel as panel

    rotated = set_done(session, key, body.done)
    session.commit()
    return {"today": panel(session), "rotated": rotated}


@router.get("/relleno")
def relleno(include_archived: bool = False, session: Session = Depends(get_session)):
    from ..place import parked_relleno_game_ids
    from ..relleno import drop_empty_paused

    drop_empty_paused(session)
    parked = parked_relleno_game_ids(session)  # en «MMO & Gachas - Reserva»: no salen en Relleno
    trackers = [t for t in session.exec(select(Tracker).order_by(Tracker.position, Tracker.id)).all() if t.game_id not in parked]
    tracked = {t.game_id for t in trackers} | parked
    out = [tracker_out(session, t) for t in trackers if include_archived or not t.archived]
    active = [t for t in out if not t["archived"]]
    week = current_week(session)
    return {
        "rotation": {"weeks": rotation_weeks(session), "current": week},
        "this_week": [t for t in active if week is not None and t["rotation_week"] == week],
        "daily": [t for t in active if t["daily_goal"]],
        "trackers": out,
        "today": today_panel(session),
        # Juegos de las listas de Relleno que aún no tienen seguimiento.
        "untracked": [
            {"list": list_name, **game_card(session, g)} for list_name, g in relleno_games(session) if g.id not in tracked
        ],
    }


class RotationBody(BaseModel):
    weeks: int = Field(ge=0, le=52)
    current: Optional[int] = Field(default=None, ge=1, le=52)


@router.put("/relleno/rotation")
def set_rotation(body: RotationBody, session: Session = Depends(get_session)):
    app_settings.set_value(session, "rotation_weeks", str(body.weeks))
    if body.weeks and body.current:
        set_current_week(session, min(body.current, body.weeks))
    session.commit()
    return relleno(session=session)


class NewTracker(BaseModel):
    game_id: int
    title: Optional[str] = None
    kind: Literal["checklist", "levels"] = "checklist"


@router.post("/trackers", status_code=201)
def create_tracker(body: NewTracker, session: Session = Depends(get_session)):
    if not session.get(Game, body.game_id):
        raise HTTPException(404, "No existe ese juego.")
    last = session.exec(select(Tracker).order_by(Tracker.position.desc())).first()
    t = Tracker(game_id=body.game_id, title=(body.title or "").strip() or None, kind=body.kind, position=(last.position + 1) if last else 0)
    session.add(t)
    session.commit()
    return tracker_out(session, t, with_items=True)


@router.get("/trackers/{tracker_id}")
def get_tracker(tracker_id: int, session: Session = Depends(get_session)):
    return tracker_out(session, _tracker(session, tracker_id), with_items=True)


@router.get("/games/{game_id}/trackers")
def game_trackers(game_id: int, session: Session = Depends(get_session)):
    ts = session.exec(select(Tracker).where(Tracker.game_id == game_id).order_by(Tracker.position)).all()
    return [tracker_out(session, t) for t in ts]


class TrackerPatch(BaseModel):
    title: Optional[str] = None
    kind: Optional[Literal["checklist", "levels"]] = None
    notes: Optional[str] = None
    rotation_week: Optional[int] = Field(default=None, ge=0, le=52)  # 0 = fuera de la rotación
    daily_goal: Optional[str] = None
    archived: Optional[bool] = None
    level_cap: Optional[int] = Field(default=None, ge=0, le=999)  # 0 = sin máximo


@router.patch("/trackers/{tracker_id}")
def patch_tracker(tracker_id: int, body: TrackerPatch, session: Session = Depends(get_session)):
    t = _tracker(session, tracker_id)
    data = body.model_dump(exclude_unset=True)
    for key in ("title", "notes", "daily_goal"):
        if key in data:
            setattr(t, key, (data[key] or "").strip() or None)
    if "kind" in data and data["kind"]:
        t.kind = data["kind"]
    if "rotation_week" in data:
        t.rotation_week = data["rotation_week"] or None
    if "level_cap" in data:
        from ..levelcap import set_level_cap

        set_level_cap(session, t, data["level_cap"] or None)
    if "archived" in data and data["archived"] is not None:
        t.archived = data["archived"]
        if t.archived:
            # Dejar de seguir: sale de la rotación y de Hoy, pero se queda todo el progreso
            t.rotation_week = None
            from ..relleno import drop_tracker, has_progress

            if not has_progress(session, t):
                # Sin progreso no hay nada que guardar: vuelve a «Relleno sin seguimiento»
                out = tracker_out(session, t, with_items=True)
                drop_tracker(session, t)
                session.commit()
                out["removed"] = True
                return out
    session.add(t)
    session.commit()
    return tracker_out(session, t, with_items=True)


IGDB_NOTE = "Añadido desde IGDB"


@router.delete("/trackers/{tracker_id}/from-igdb")
def remove_igdb_items(tracker_id: int, session: Session = Depends(get_session)):
    """Quita lo que se añadió desde IGDB y sigue pendiente (lo que hayas marcado se queda)."""
    t = _tracker(session, tracker_id)
    for i in tracker_items(session, t.id):
        if i.status == "pendiente" and (i.note == IGDB_NOTE or (i.note is None and i.section in ("Expansiones", "DLC"))):
            session.delete(i)
    session.commit()
    return tracker_out(session, t, with_items=True)


@router.post("/trackers/{tracker_id}/from-igdb")
async def tracker_from_igdb(tracker_id: int, session: Session = Depends(get_session)):
    """Añade a la lista las expansiones y DLC que tiene IGDB (las que ya estén no se repiten)."""
    from ..metadata.jobs import get_service

    t = _tracker(session, tracker_id)
    game = session.get(Game, t.game_id)
    if game is None or not game.igdb_id:
        raise HTTPException(422, "Ese juego no está enlazado con IGDB.")
    service = get_service()
    if not service.igdb.configured:
        raise HTTPException(503, "IGDB no está configurado.")
    rows = await service.igdb.query(
        "games",
        "fields name,first_release_date,game_type; "
        f"where parent_game = {int(game.igdb_id)} & game_type = (1,2,4); "
        "sort first_release_date asc; limit 100;",
    )
    if not rows:
        rows = await service.igdb.query(
            "games",
            "fields name,first_release_date,category; "
            f"where parent_game = {int(game.igdb_id)} & category = (1,2,4); sort first_release_date asc; limit 100;",
        )
    from ..relleno import dedupe_igdb_items, item_key, same_item

    dedupe_igdb_items(session, t, game.name)
    items = tracker_items(session, t.id)
    # Lo que ya tienes, por nombre y por sección («Volume II - The Mines of Moria» = «Mines of Moria»)
    have = [item_key(x, game.name) for i in items for x in (i.name, i.section) if x]
    added = 0
    pos = len(items)
    for r in rows:
        name = (r.get("name") or "").strip()
        k = item_key(name, game.name)
        if not name or not k or any(same_item(k, h) for h in have):
            continue
        kind = r.get("game_type", r.get("category"))
        session.add(
            TrackerItem(tracker_id=t.id, name=name, section="Expansiones" if kind in (2, 4) else "DLC", note=IGDB_NOTE, position=pos)
        )
        have.append(k)
        pos += 1
        added += 1
    session.commit()
    out = tracker_out(session, t, with_items=True)
    out["added"] = added
    return out


@router.delete("/trackers/{tracker_id}", status_code=204)
def delete_tracker(tracker_id: int, session: Session = Depends(get_session)):
    t = _tracker(session, tracker_id)
    for item in tracker_items(session, t.id):
        session.delete(item)
    session.delete(t)
    session.commit()


class Reorder(BaseModel):
    ids: list[int]


@router.post("/trackers/reorder")
def reorder_trackers(body: Reorder, session: Session = Depends(get_session)):
    for pos, tid in enumerate(body.ids):
        t = session.get(Tracker, tid)
        if t:
            t.position = pos
            session.add(t)
    session.commit()
    return relleno(session=session)


class NewItem(BaseModel):
    name: str = Field(min_length=1)
    section: Optional[str] = None
    note: Optional[str] = None
    status: ItemStatus = "pendiente"
    level: Optional[int] = None
    target: Optional[int] = None
    after_id: Optional[int] = None  # insertar detrás de este; si no, al final


@router.post("/trackers/{tracker_id}/items", status_code=201)
def add_item(tracker_id: int, body: NewItem, session: Session = Depends(get_session)):
    t = _tracker(session, tracker_id)
    items = tracker_items(session, t.id)
    item = TrackerItem(
        tracker_id=t.id,
        name=body.name.strip(),
        section=(body.section or "").strip() or None,
        note=(body.note or "").strip() or None,
        status=body.status,
        level=body.level,
        target=body.target,
    )
    idx = next((n + 1 for n, i in enumerate(items) if i.id == body.after_id), len(items))
    items.insert(idx, item)
    for pos, i in enumerate(items):
        i.position = pos
        session.add(i)
    session.commit()
    return tracker_out(session, t, with_items=True)


class ItemPatch(BaseModel):
    name: Optional[str] = None
    section: Optional[str] = None
    note: Optional[str] = None
    status: Optional[ItemStatus] = None
    level: Optional[int] = None
    target: Optional[int] = None
    add_levels: Optional[int] = None
    clear_target: bool = False
    fun: Optional[int] = Field(default=None, ge=0, le=10)  # 0 = sin valorar


@router.patch("/tracker-items/{item_id}")
def patch_item(item_id: int, body: ItemPatch, session: Session = Depends(get_session)):
    item = session.get(TrackerItem, item_id)
    if not item:
        raise HTTPException(404, "No existe ese elemento.")
    data = body.model_dump(exclude_unset=True)
    old_level = item.level
    if data.get("name"):
        item.name = data["name"].strip()
    for key in ("section", "note"):
        if key in data:
            setattr(item, key, (data[key] or "").strip() or None)
    if data.get("status"):
        item.status = data["status"]
    if "level" in data:
        item.level = data["level"]
    if "target" in data:
        item.target = data["target"]
    if body.clear_target:
        item.target = None
    if body.add_levels:
        new_level = (item.level or 0) + body.add_levels
        # Con el +, no se pasa de la meta puesta (la sincronización con el juego sí puede)
        if body.add_levels > 0 and item.target and (item.level or 0) < item.target:
            new_level = min(new_level, item.target)
        elif body.add_levels > 0 and item.target and (item.level or 0) >= item.target:
            new_level = item.level or 0
        item.level = new_level
    if item.level != old_level:
        from ..today import record_level_change

        record_level_change(session, item, old_level, item.level)
        from ..plans import level_steps

        level_steps(session, item, old_level, item.level)
    if "fun" in data:
        item.fun = data["fun"] or None
    item.updated_at = utcnow()
    session.add(item)
    session.flush()
    auto_goals(session)
    session.commit()
    return tracker_out(session, _tracker(session, item.tracker_id), with_items=True)


@router.delete("/tracker-items/{item_id}")
def delete_item(item_id: int, session: Session = Depends(get_session)):
    item = session.get(TrackerItem, item_id)
    if not item:
        raise HTTPException(404, "No existe ese elemento.")
    tid = item.tracker_id
    session.delete(item)
    session.commit()
    return tracker_out(session, _tracker(session, tid), with_items=True)


@router.post("/trackers/{tracker_id}/items/reorder")
def reorder_items(tracker_id: int, body: Reorder, session: Session = Depends(get_session)):
    t = _tracker(session, tracker_id)
    for pos, iid in enumerate(body.ids):
        item = session.get(TrackerItem, iid)
        if item and item.tracker_id == t.id:
            item.position = pos
            session.add(item)
    session.commit()
    return tracker_out(session, t, with_items=True)


# --- Objetivos ---


@router.get("/goals")
def goals(year: Optional[int] = None, session: Session = Depends(get_session)):
    year = year or date.today().year
    rows = session.exec(select(Goal).where(Goal.year == year).order_by(Goal.position, Goal.id)).all()
    years = sorted({g.year for g in session.exec(select(Goal)).all()} | {year, date.today().year})
    months = []
    for m in range(1, 13):
        items = [goal_out(session, g) for g in rows if g.month == m]
        months.append({"month": m, "goals": items, "done": sum(1 for g in items if g["done"])})
    annual = [goal_out(session, g) for g in rows if g.month is None]
    cats = sorted({g.category for g in session.exec(select(Goal)).all()} | {"Backlog", "Relleno", "Con ganas"})
    return {"year": year, "years": years, "annual": annual, "months": months, "categories": cats}


class NewGoal(BaseModel):
    year: int
    month: Optional[int] = Field(default=None, ge=1, le=12)
    category: str = "Backlog"
    text: Optional[str] = None
    game_id: Optional[int] = None


@router.post("/goals", status_code=201)
def create_goal(body: NewGoal, session: Session = Depends(get_session)):
    game = session.get(Game, body.game_id) if body.game_id else None
    text = (body.text or "").strip() or (game.name if game else "")
    if game is None and text:
        # Si el texto es el nombre de un juego que ya tienes, se enlaza.
        game = find_game(session, name=re.sub(r"\s*\([^)]*\)\s*$", "", text))
    if not text:
        raise HTTPException(422, "Escribe el objetivo o elige un juego.")
    last = session.exec(
        select(Goal).where(Goal.year == body.year, Goal.month == body.month).order_by(Goal.position.desc())
    ).first()
    g = Goal(
        year=body.year,
        month=body.month,
        category=body.category.strip() or "Backlog",
        text=text,
        game_id=game.id if game else None,
        position=(last.position + 1) if last else 0,
    )
    session.add(g)
    session.commit()
    return goal_out(session, g)


class GoalPatch(BaseModel):
    text: Optional[str] = None
    category: Optional[str] = None
    done: Optional[bool] = None
    month: Optional[int] = Field(default=None, ge=0, le=12)  # 0 = objetivo del año
    year: Optional[int] = None
    game_id: Optional[int] = None  # 0 = quitar el juego


@router.patch("/goals/{goal_id}")
def patch_goal(goal_id: int, body: GoalPatch, session: Session = Depends(get_session)):
    g = session.get(Goal, goal_id)
    if not g:
        raise HTTPException(404, "No existe ese objetivo.")
    data = body.model_dump(exclude_unset=True)
    if data.get("text"):
        g.text = data["text"].strip()
    if data.get("category"):
        g.category = data["category"].strip()
    if data.get("done") is not None:
        g.done = data["done"]
    if "month" in data and data["month"] is not None:
        g.month = data["month"] or None
    if data.get("year"):
        g.year = data["year"]
    if "game_id" in data and data["game_id"] is not None:
        g.game_id = data["game_id"] or None
    session.add(g)
    session.commit()
    return goal_out(session, g)


@router.delete("/goals/{goal_id}", status_code=204)
def delete_goal(goal_id: int, session: Session = Depends(get_session)):
    g = session.get(Goal, goal_id)
    if g:
        session.delete(g)
        session.commit()


# ---------------------------------------------------------------- APIs de MMOs


def _integrations_out(session: Session) -> dict:
    from .. import integrations
    from ..config import get_settings

    s = get_settings()
    return {
        "ff14_lodestone_id": integrations.setting(session, "ff14_lodestone_id"),
        "wow_realm": integrations.setting(session, "wow_realm"),
        "wow_retail_characters": integrations.setting(session, "wow_retail_characters"),
        "warframe_name": integrations.setting(session, "warframe_name"),
        "warframe_platform": integrations.setting(session, "warframe_platform") or "pc",
        "hsr_uid": integrations.setting(session, "hsr_uid"),
        "gw2": bool(s.gw2_api_key),
        "blizzard": bool(s.blizzard_client_id and s.blizzard_client_secret),
        "last_sync": integrations.status["last_sync"],
        "running": bool(integrations.status.get("running")),
        "results": integrations.status["results"],
        "stores_sync": _stores_sync(session),
    }


def _stores_sync(session: Session) -> dict:
    """Cuándo se miraron Steam/PSN por última vez y cuándo toca la próxima revisión automática (en minutos)."""
    from datetime import datetime

    from .. import app_settings
    from ..metadata.jobs import AUTO_INTERVAL_SECONDS
    from ..models import utcnow

    now = utcnow()

    def parse(key):
        try:
            v = datetime.fromisoformat(app_settings.get_value(session, key))
            return v if v.tzinfo else v.replace(tzinfo=now.tzinfo)
        except (ValueError, TypeError):
            return None

    last, auto = parse("stores_last_sync"), parse("auto_sync_at")
    out = {"ago_minutes": None, "next_in_minutes": None, "every_hours": AUTO_INTERVAL_SECONDS // 3600}
    if last:
        out["ago_minutes"] = max(int((now - last).total_seconds() // 60), 0)
    if auto:
        out["next_in_minutes"] = max(int((AUTO_INTERVAL_SECONDS - (now - auto).total_seconds()) // 60), 0)
    return out


class IntegrationsBody(BaseModel):
    ff14_lodestone_id: Optional[str] = None
    wow_realm: Optional[str] = None
    wow_retail_characters: Optional[str] = None
    warframe_name: Optional[str] = None
    warframe_platform: Optional[Literal["pc", "ps", "xbox", "switch"]] = None
    hsr_uid: Optional[str] = None


@router.get("/integrations")
def get_integrations(session: Session = Depends(get_session)):
    return _integrations_out(session)


@router.put("/integrations")
def put_integrations(body: IntegrationsBody, session: Session = Depends(get_session)):
    if body.ff14_lodestone_id is not None:
        value = body.ff14_lodestone_id.strip()
        m = re.search(r"character/(\d+)", value)
        value = m.group(1) if m else value
        if value and not value.isdigit():
            raise HTTPException(422, "El ID de Lodestone es un número (o pega la URL de tu personaje).")
        app_settings.set_value(session, "ff14_lodestone_id", value)
    if body.wow_realm is not None:
        app_settings.set_value(session, "wow_realm", body.wow_realm.strip())
        app_settings.set_value(session, "wow_flavour", "")
    if body.wow_retail_characters is not None:
        app_settings.set_value(session, "wow_retail_characters", body.wow_retail_characters.strip())
    if body.warframe_name is not None:
        account = warframe_id(body.warframe_name)
        if len(account) > 40:  # otra cookie o media página: mejor no guardarla
            raise HTTPException(422, "Ahí no encuentro el ID de cuenta de Warframe: son 24 letras y cifras, tras «user_id».")
        app_settings.set_value(session, "warframe_name", account)
    if body.hsr_uid is not None:
        uid = body.hsr_uid.strip()
        if uid and not uid.isdigit():
            raise HTTPException(422, "El UID de Star Rail es un número (lo ves abajo a la izquierda en el juego).")
        app_settings.set_value(session, "hsr_uid", uid)
    if body.warframe_platform is not None:
        app_settings.set_value(session, "warframe_platform", body.warframe_platform)
    session.commit()
    return _integrations_out(session)


@router.post("/integrations/sync")
async def sync_integrations(wait: bool = False, session: Session = Depends(get_session)):
    """Por defecto la lanza en segundo plano y responde al momento (la app consulta luego "running")."""
    from .. import integrations

    if wait:
        await integrations.sync_all(session)
    else:
        integrations.start_background_sync()
    return _integrations_out(session)


# ---------------------------------------------------------------- Planes por fases y pasos


class StepPatch(BaseModel):
    done: bool


@router.patch("/plan-steps/{step_id}")
def patch_step(step_id: int, body: StepPatch, session: Session = Depends(get_session)):
    from ..models import PlanStep

    step = session.get(PlanStep, step_id)
    if not step:
        raise HTTPException(404, "No existe ese paso.")
    from ..plans import complete_step

    complete_step(session, step, body.done)
    session.flush()
    auto_goals(session)
    session.commit()
    return tracker_out(session, _tracker(session, step.tracker_id), with_items=True)


class TargetPatch(BaseModel):
    done: Optional[bool] = None
    order: Optional[int] = None
    target: Optional[int] = None


@router.patch("/plan-targets/{target_id}")
def patch_target(target_id: int, body: TargetPatch, session: Session = Depends(get_session)):
    from ..models import PlanPhase, PlanTarget

    t = session.get(PlanTarget, target_id)
    if not t:
        raise HTTPException(404, "No existe.")
    data = body.model_dump(exclude_unset=True)
    for key in ("order", "target"):
        if key in data:
            setattr(t, key, data[key])
    session.add(t)
    if data.get("done") is not None:
        from ..plans import complete_target

        complete_target(session, t, data["done"])
    session.flush()
    auto_goals(session)
    session.commit()
    phase = session.get(PlanPhase, t.phase_id)
    return tracker_out(session, _tracker(session, phase.tracker_id), with_items=True)


class PhasePatch(BaseModel):
    done: bool


@router.patch("/plan-phases/{phase_id}")
def patch_phase(phase_id: int, body: PhasePatch, session: Session = Depends(get_session)):
    from ..models import PlanPhase

    ph = session.get(PlanPhase, phase_id)
    if not ph:
        raise HTTPException(404, "No existe esa fase.")
    ph.done = body.done
    session.add(ph)
    session.commit()
    return tracker_out(session, _tracker(session, ph.tracker_id), with_items=True)
