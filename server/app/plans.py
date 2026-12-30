"""Planes por fases y paso a paso dentro de un seguimiento de Relleno.

- FF14: en cada fase, cada clase tiene un nivel objetivo y un orden; cuando todas llegan, pasa a la siguiente.
- WoW Forever: fases con meta común ("todos a 20") y una lista de pasos, uno por sesión.
"""
from __future__ import annotations

import io
import re
from datetime import datetime
from typing import Optional

from openpyxl import load_workbook
from sqlmodel import Session, delete, select

from .models import PlanPhase, PlanStep, PlanTarget, Tracker, TrackerItem, utcnow


def _items(session: Session, tracker_id: int) -> dict[int, TrackerItem]:
    return {i.id: i for i in session.exec(select(TrackerItem).where(TrackerItem.tracker_id == tracker_id)).all()}


def _target_done(t: PlanTarget, item: Optional[TrackerItem], phase: PlanPhase) -> bool:
    if t.skip or t.done or phase.done:
        return True
    goal = t.target if t.target is not None else phase.target
    return bool(item and goal is not None and (item.level or 0) >= goal)


# Rol de cada grupo de clases de FF14 (las secciones del seguimiento)
ROLES = {
    "fending": "tanque", "healing": "healer", "casting": "mago", "aiming": "rango",
    "striking": "melé", "maiming": "melé", "scouting": "melé", "slaying": "melé",
}


def _role(row: dict) -> str:
    return ROLES.get((row.get("section") or "").strip().lower(), (row.get("section") or "").lower())


def _band(row: dict) -> int:
    return (row.get("level") or 0) // 10


def suggest_order(rows: list[dict]) -> list[dict]:
    """Orden propuesto: empieza por el de menos nivel y luego, sin repetir rol seguido
    (dos tanques, dos healers...) y a ser posible en otro tramo de nivel (60-70, luego 70-80...)."""
    base = sorted(rows, key=lambda r: (r.get("level") or 0, r["name"]))
    budget = [20000]

    def search(seq: list[dict], left: list[dict], strict_band: bool) -> Optional[list[dict]]:
        if not left:
            return seq
        budget[0] -= 1
        if budget[0] <= 0:
            return None
        prev = seq[-1] if seq else None
        options = [
            r for r in left
            if prev is None or (_role(r) != _role(prev) and (not strict_band or _band(r) != _band(prev)))
        ]
        # Primero los de otro tramo y menos nivel
        options.sort(key=lambda r: (prev is not None and _band(r) == _band(prev), r.get("level") or 0, r["name"]))
        for r in options:
            rest = [x for x in left if x is not r]
            found = search(seq + [r], rest, strict_band)
            if found:
                return found
        return None

    for strict in (True, False):
        budget[0] = 20000
        found = search([], base, strict)
        if found:
            return found
    # Sin solución perfecta: el de menos nivel que no repita rol, si se puede
    left, out = list(base), []
    while left:
        prev = out[-1] if out else None
        pick = next((r for r in left if prev is None or _role(r) != _role(prev)), left[0])
        out.append(pick)
        left.remove(pick)
    return out


def _item_named(items: list[TrackerItem], text: Optional[str]) -> Optional[TrackerItem]:
    """El personaje que nombra un texto: «Sacerdote humano (Sanasana)» -> «SanaSana Culorana»."""
    n = _norm(text)
    for i in items:
        first = _norm(i.name).split(" ")[0]
        if first and re.search(rf"\b{re.escape(first)}\b", n):
            return i
    return None


# ---------------------------------------------------------------- Pasos que se cierran solos

STEPS_SYNCED_KEY = "plan_steps_synced"


def step_level(step: PlanStep) -> Optional[int]:
    """Nivel al que lleva un paso que es solo subir: «Nivel ~6 → 10» -> 10. Si pide algo más, None."""
    m = re.fullmatch(r"\s*nivel\s*~?\s*\d+\s*(?:→|->)\s*~?\s*(\d+)\s*\.?\s*", step.text or "", re.IGNORECASE)
    return int(m.group(1)) if m else None


def _steps(session: Session, tracker_id: int) -> list[PlanStep]:
    return list(
        session.exec(select(PlanStep).where(PlanStep.tracker_id == tracker_id).order_by(PlanStep.number, PlanStep.id)).all()
    )


def set_step(session: Session, step: PlanStep, done: bool, by: Optional[str] = None, at: Optional[datetime] = None) -> None:
    step.done = done
    step.done_at = (at or utcnow()) if done else None
    step.closed_by = by if done else None
    session.add(step)


def level_steps(session: Session, item: TrackerItem, old: Optional[int], new: Optional[int]) -> None:
    """Al llegar un personaje al nivel de un paso, el paso queda hecho; si se corrige a la baja, se reabre."""
    steps = _steps(session, item.tracker_id)
    if not steps:
        return
    items = list(_items(session, item.tracker_id).values())
    old, new = old or 0, new or 0
    for s in steps:
        goal = step_level(s)
        if goal is None:
            continue
        who = _item_named(items, s.who)
        if not who or who.id != item.id:
            continue
        if not s.done and old < goal <= new:
            set_step(session, s, True, "nivel")
        elif s.done and s.closed_by == "nivel" and goal > new:
            set_step(session, s, False)


def close_reached_steps(session: Session, tracker_id: int) -> None:
    """Cierra los pasos cuyo nivel ya estaba alcanzado (al importar el plan y una vez al actualizar)."""
    items = _items(session, tracker_id)
    for s in _steps(session, tracker_id):
        goal = step_level(s)
        who = _item_named(list(items.values()), s.who) if goal is not None and not s.done else None
        if who and (who.level or 0) >= goal:
            set_step(session, s, True, "nivel", at=who.updated_at)


def sync_steps_once(session: Session) -> None:
    from . import app_settings

    if app_settings.get_value(session, STEPS_SYNCED_KEY):
        return
    for tid in set(session.exec(select(PlanStep.tracker_id)).all()):
        close_reached_steps(session, tid)
    app_settings.set_value(session, STEPS_SYNCED_KEY, "1")
    session.commit()


def set_item_level(session: Session, item: TrackerItem, level: Optional[int]) -> None:
    from .today import record_level_change

    old, item.level = item.level, level
    item.updated_at = utcnow()
    session.add(item)
    record_level_change(session, item, old, level)
    level_steps(session, item, old, level)


def _raise_to(session: Session, row: PlanStep | PlanTarget, item: Optional[TrackerItem], goal: Optional[int]) -> None:
    """Completar un objetivo de nivel pone al personaje en ese nivel (nunca lo baja)."""
    if item is None or goal is None or (item.level or 0) >= goal:
        return
    row.prev_level = item.level or 0
    session.add(row)
    set_item_level(session, item, goal)


def _restore(session: Session, row: PlanStep | PlanTarget, item: Optional[TrackerItem], goal: Optional[int]) -> None:
    """Al deshacerlo vuelve el nivel de antes, salvo que desde entonces haya cambiado."""
    prev, row.prev_level = row.prev_level, None
    session.add(row)
    if item is not None and prev is not None and item.level == goal:
        set_item_level(session, item, prev)


def complete_step(session: Session, step: PlanStep, done: bool) -> None:
    """Marca (o desmarca) un paso a mano y deja al personaje en el nivel que toca."""
    if step.done == done:
        return
    set_step(session, step, done)
    item = _item_named(list(_items(session, step.tracker_id).values()), step.who)
    (_raise_to if done else _restore)(session, step, item, step_level(step))


def complete_target(session: Session, target: PlanTarget, done: bool) -> None:
    """Marcar un personaje como hecho en una fase cierra sus pasos de esa fase y lo pone en su nivel."""
    if target.done == done:
        return
    target.done = done
    session.add(target)
    phase = session.get(PlanPhase, target.phase_id)
    items = _items(session, phase.tracker_id)
    by = f"fase:{target.id}"
    for s in _steps(session, phase.tracker_id):
        if not done:
            if s.done and s.closed_by == by:
                set_step(session, s, False)
            continue
        number = re.search(r"\d+", s.phase or "")
        if s.done or not number or int(number.group()) != phase.number:
            continue
        who = _item_named(list(items.values()), s.who)
        if who and who.id == target.item_id:
            set_step(session, s, True, by)
    goal = target.target if target.target is not None else phase.target
    (_raise_to if done else _restore)(session, target, items.get(target.item_id), goal)


def plan_out(session: Session, tracker: Tracker) -> Optional[dict]:
    phases = session.exec(
        select(PlanPhase).where(PlanPhase.tracker_id == tracker.id).order_by(PlanPhase.number, PlanPhase.id)
    ).all()
    steps = session.exec(select(PlanStep).where(PlanStep.tracker_id == tracker.id).order_by(PlanStep.number)).all()
    if not phases and not steps:
        return None
    items = _items(session, tracker.id)
    # Con paso a paso manda su orden: cada personaje va por su primer paso sin hacer
    nxt = next((s for s in steps if not s.done), None)
    next_item = _item_named(list(items.values()), nxt.who) if nxt else None
    first_step: dict[int, PlanStep] = {}
    for s in steps:
        who = _item_named(list(items.values()), s.who) if not s.done else None
        if who:
            first_step.setdefault(who.id, s)
    blocks: dict[str, list[dict]] = {}
    for ph in phases:
        targets = session.exec(select(PlanTarget).where(PlanTarget.phase_id == ph.id)).all()
        rows = []
        for t in targets:
            item = items.get(t.item_id)
            if not item or t.skip:
                continue
            rows.append(
                {
                    "id": t.id,
                    "item_id": t.item_id,
                    "name": item.name,
                    "section": item.section,
                    "level": item.level,
                    "fun": item.fun,
                    "target": t.target if t.target is not None else ph.target,
                    "order": t.order,
                    "done": _target_done(t, item, ph),
                }
            )
        auto = False
        pending = [r for r in rows if not r["done"]]
        if pending and all(r["order"] is None for r in pending):
            # Fase aún sin orden: se propone uno sin repetir rol seguido y alternando tramos de nivel
            for n, r in enumerate(suggest_order(pending), start=1):
                r["order"] = n
            auto = True
        rows.sort(key=lambda r: (r["done"], r["order"] is None, r["order"] or 0, r["level"] or 0, r["name"]))
        done = ph.done or all(r["done"] for r in rows)
        if first_step and not done:
            for r in rows:
                step = first_step.get(r["item_id"])
                r["next"] = next_item is not None and r["item_id"] == next_item.id
                # El número que se ve es el del paso, igual que en la lista de pasos
                r["order"] = step.number if step and (r["next"] or not r["done"]) else None
                r["step_text"] = step.text if step and r["next"] else None
            # Orden estable: los que no tienen paso conservan el suyo
            rows.sort(key=lambda r: (not r["next"], r["done"], r["order"] is None, r["order"] or 0))
        # Las fases van seguidas (1, 2… 12) aunque en el Excel estén en bloques de 6 lado a lado
        blocks.setdefault("", []).append(
            {
                "id": ph.id,
                "number": ph.number,
                "title": ph.title,
                "rule": ph.rule,
                "target": ph.target,
                "done": done,
                "progress": [sum(1 for r in rows if r["done"]), len(rows)],
                "auto_order": auto,
                "targets": rows,
            }
        )
    out_blocks = []
    for name, phs in blocks.items():
        current = next((p for p in phs if not p["done"]), None)
        out_blocks.append({"name": name or None, "current": current["id"] if current else None, "phases": phs})
    return {
        "blocks": out_blocks,
        "steps": [
            {"id": s.id, "number": s.number, "phase": s.phase, "who": s.who, "text": s.text, "done": s.done} for s in steps
        ],
        "next_step": nxt.id if nxt else None,
        "next_item": next_item.id if next_item else None,
        "steps_done": sum(1 for s in steps if s.done),
    }


def clear_plan(session: Session, tracker_id: int) -> None:
    ids = [p.id for p in session.exec(select(PlanPhase).where(PlanPhase.tracker_id == tracker_id)).all()]
    if ids:
        session.exec(delete(PlanTarget).where(PlanTarget.phase_id.in_(ids)))
    session.exec(delete(PlanPhase).where(PlanPhase.tracker_id == tracker_id))
    session.exec(delete(PlanStep).where(PlanStep.tracker_id == tracker_id))


def _norm(text) -> str:
    import unicodedata

    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _find_tracker(session: Session, *names: str) -> Optional[Tracker]:
    from .models import Game

    wanted = [_norm(n) for n in names]
    for t in session.exec(select(Tracker).where(Tracker.kind == "levels")).all():
        game = session.get(Game, t.game_id)
        title = _norm(t.title or (game.name if game else ""))
        if any(w in title for w in wanted):
            return t
    return None


def _text(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def import_ff14_phases(session: Session, ws) -> dict:
    """Hoja FF14 del Excel de objetivos: bloques de 6 fases con Objetivo/Orden por clase."""
    tracker = _find_tracker(session, "final fantasy xiv", "ff14")
    if tracker is None:
        raise ValueError("No tienes el seguimiento de FF14 en Relleno (importa antes el Excel de objetivos).")
    items = list(_items(session, tracker.id).values())

    def item_for(name: str) -> Optional[TrackerItem]:
        n = _norm(name)
        return next((i for i in items if _norm(i.name) == n), None) or next(
            (i for i in items if _norm(i.name).split(" ")[0] == n.split(" ")[0]), None
        )

    clear_plan(session, tracker.id)
    rows = [[c for c in r] for r in ws.iter_rows()]
    phases: dict[int, PlanPhase] = {}
    phase_cols: dict[int, int] = {}  # columna del Objetivo -> número de fase
    block = None
    class_col = 3
    count = 0
    for row in rows:
        texts = [_text(c.value) for c in row]
        heads = {i: int(m.group(1)) for i, t in enumerate(texts) if (m := re.fullmatch(r"Fase (\d+)", t))}
        if heads:
            phase_cols = heads
            nums = sorted(heads.values())
            block = f"Fases {nums[0]}–{nums[-1]}"
            for col, num in heads.items():
                ph = PlanPhase(tracker_id=tracker.id, block=block, number=num, title=f"Fase {num}")
                ph.done = (row[col].fill is not None and row[col].fill.fill_type and str(row[col].fill.fgColor.rgb).upper().endswith("C6EFCE"))
                session.add(ph)
                session.flush()
                phases[num] = ph
            continue
        lower = [t.lower() for t in texts]
        if "clase" in lower:
            class_col = lower.index("clase")
            continue
        if not phase_cols:
            continue
        name = texts[class_col] if class_col < len(texts) else ""
        item = item_for(name) if name and not name.startswith("??") else None
        if item is None:
            continue
        for col, num in phase_cols.items():
            goal = texts[col] if col < len(texts) else ""
            order = (texts[col + 1] if col + 1 < len(texts) else "").upper()
            if not goal:
                continue
            t = PlanTarget(phase_id=phases[num].id, item_id=item.id)
            if goal.upper() == "N/A":
                t.skip = True
            elif goal.isdigit():
                t.target = int(goal)
            t.done = order == "OK"
            t.skip = t.skip or order == "N/A"
            t.order = int(order) if order.isdigit() else None
            session.add(t)
            count += 1
    session.commit()
    return {"tracker": tracker.id, "phases": len(phases), "targets": count}


def import_wow_plan(session: Session, wb) -> dict:
    """Excel «Planning WoW Forever»: Rotación (niveles), Fases (metas y reglas) y Paso a paso."""
    tracker = _find_tracker(session, "world of warcraft forever", "wow forever")
    if tracker is None:
        raise ValueError("No tienes el seguimiento de WoW Forever en Relleno (importa antes el Excel de objetivos).")
    items = list(_items(session, tracker.id).values())

    report = {"levels": 0, "phases": 0, "steps": 0}
    if "Rotación" in wb.sheetnames:
        ws = wb["Rotación"]
        for row in ws.iter_rows(values_only=True):
            texts = [_text(v) for v in row]
            if len(texts) > 9 and texts[0].isdigit() and texts[4].isdigit():
                item = _item_named(items, texts[9])
                if item:
                    lvl = int(texts[4])
                    if lvl > (item.level or 0):
                        item.level = lvl
                        item.updated_at = utcnow()
                        session.add(item)
                        report["levels"] += 1
                    if texts[6].lower() == "aparcada":
                        item.status = "descartado"
                        session.add(item)
    clear_plan(session, tracker.id)
    if "Fases" in wb.sheetnames:
        for row in wb["Fases"].iter_rows(min_row=2, values_only=True):
            texts = [_text(v) for v in row]
            m = re.match(r"(\d+)\s*·\s*(.+)", texts[0]) if texts else None
            if not m:
                continue
            ph = PlanPhase(
                tracker_id=tracker.id,
                number=int(m.group(1)),
                title=f"Fase {m.group(1)} · {m.group(2)}",
                target=int(texts[1]) if texts[1].isdigit() else None,
                rule=" ".join(x for x in (texts[2], texts[5]) if x) or None,
                done=texts[6].lower() in ("hecho", "hecha", "completada", "ok") if len(texts) > 6 else False,
            )
            session.add(ph)
            session.flush()
            for i in items:
                if i.status != "descartado":
                    session.add(PlanTarget(phase_id=ph.id, item_id=i.id, order=i.position + 1))
            report["phases"] += 1
    if "Paso a paso" in wb.sheetnames:
        started = False
        for row in wb["Paso a paso"].iter_rows(values_only=True):
            texts = [_text(v) for v in row]
            if texts and texts[0].lower() == "paso":
                started = True
                continue
            if not started or not texts or not texts[0].isdigit():
                continue
            done = len(texts) > 5 and texts[5].lower() in ("sí", "si", "x", "ok")
            session.add(
                PlanStep(
                    tracker_id=tracker.id,
                    number=int(texts[0]),
                    phase=texts[1] or None,
                    who=texts[2] or None,
                    text=texts[4],
                    done=done,
                    done_at=utcnow() if done else None,
                )
            )
            report["steps"] += 1
    session.flush()
    close_reached_steps(session, tracker.id)
    session.commit()
    return report


def import_plans_excel(session: Session, data: bytes) -> dict:
    wb = load_workbook(io.BytesIO(data))
    out = {}
    if "Paso a paso" in wb.sheetnames or "Fases" in wb.sheetnames:
        out["wow"] = import_wow_plan(session, wb)
    if "FF14" in wb.sheetnames:
        out["ff14"] = import_ff14_phases(session, wb["FF14"])
    if not out:
        raise ValueError("Este Excel no tiene hoja FF14 ni «Paso a paso»/«Fases» de WoW.")
    return out
