"""Nivel máximo de la expansión (FF14).

Cada clase sube por fases hasta el nivel máximo actual y entonces se da por cerrada. Cuando sale una
expansión y sube el máximo (100 -> 110), las que ya estaban al máximo se quedan cerradas en el anterior:
solo se suben las que aún no habían llegado. Una clase cuyas fases que faltan son todas N/A (p. ej. el
Samurai, que se dejó en 90) también cuenta como cerrada.
"""

from typing import Optional

from sqlmodel import Session, select

from .models import PlanPhase, PlanTarget, Tracker, TrackerItem


def item_goals(session: Session, tracker: Tracker, items: list[TrackerItem]) -> dict[int, dict]:
    """{item_id: {goal, goal_label, closed, closed_label}} para los seguimientos con nivel máximo."""
    cap = tracker.level_cap
    if not cap:
        return {}
    from .plans import _target_done

    phases = session.exec(
        select(PlanPhase).where(PlanPhase.tracker_id == tracker.id).order_by(PlanPhase.number, PlanPhase.id)
    ).all()
    by_item: dict[int, list[tuple[PlanPhase, PlanTarget]]] = {}
    for ph in phases:
        for t in session.exec(select(PlanTarget).where(PlanTarget.phase_id == ph.id)).all():
            by_item.setdefault(t.item_id, []).append((ph, t))
    out = {}
    for item in items:
        lvl = item.level or 0
        rows = by_item.get(item.id, [])
        if item.capped_at:
            label = "Al máximo" if item.capped_at >= cap else f"Cerrada en {item.capped_at}"
            out[item.id] = {"goal": None, "goal_label": None, "closed": True, "closed_label": label}
            continue
        if lvl >= cap:
            out[item.id] = {"goal": None, "goal_label": None, "closed": True, "closed_label": "Al máximo"}
            continue
        future = [(ph, t) for ph, t in rows if not _target_done(t, item, ph)]
        if future:
            ph, t = future[0]
            goal = t.target if t.target is not None else ph.target
            goal = min(goal, cap) if goal else cap
            out[item.id] = {"goal": goal, "goal_label": f"Fase {ph.number} → {goal}", "closed": False, "closed_label": None}
        elif rows and any(t.skip for _, t in rows):
            # Lo que queda del plan es N/A: la dejaste en su máximo de entonces
            out[item.id] = {"goal": None, "goal_label": None, "closed": True, "closed_label": f"Cerrada en {lvl}"}
        else:
            out[item.id] = {"goal": cap, "goal_label": f"Máximo {cap}", "closed": False, "closed_label": None}
    return out


def set_level_cap(session: Session, tracker: Tracker, cap: Optional[int]) -> None:
    """Cambia el máximo. Al subirlo, las clases que estaban al máximo anterior se quedan cerradas ahí."""
    old = tracker.level_cap
    if old and cap and cap > old:
        for item in session.exec(select(TrackerItem).where(TrackerItem.tracker_id == tracker.id)).all():
            if item.capped_at is None and (item.level or 0) >= old:
                item.capped_at = old
                session.add(item)
    tracker.level_cap = cap
    session.add(tracker)


def init_ff14_cap(session: Session) -> None:
    """El seguimiento de FF14 empieza con el máximo actual (el mayor objetivo de sus fases, 100)."""
    from .plans import _find_tracker

    t = _find_tracker(session, "final fantasy xiv", "ff14", "ffxiv")
    if t is None or t.level_cap:
        return
    targets = [
        x.target
        for ph in session.exec(select(PlanPhase).where(PlanPhase.tracker_id == t.id)).all()
        for x in session.exec(select(PlanTarget).where(PlanTarget.phase_id == ph.id)).all()
        if x.target
    ]
    if targets:
        t.level_cap = max(targets)
        session.add(t)
        session.commit()
