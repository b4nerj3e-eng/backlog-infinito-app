"""Estadísticas de la colección."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date

from sqlmodel import Session, select

from .catalog import DURATION_GAPS, duration_gaps, hidden_game_ids, only_year_known, remaining_hours
from .models import Copy, Entry, Game, Status, Subgenre

FINISHED = {Status.terminado, Status.completado}


def _month_end(year: int, month: int) -> date:
    return date(year + (month == 12), month % 12 + 1, 1)


def build_stats(session: Session, today: date | None = None, months: int = 24) -> dict:
    today = today or date.today()
    entries = session.exec(select(Entry)).all()
    games = {g.id: g for g in session.exec(select(Game)).all()}
    subs = {s.id: s for s in session.exec(select(Subgenre)).all()}
    copies = defaultdict(list)
    for c in session.exec(select(Copy)).all():
        copies[c.entry_id].append(c)

    # Mismos criterios que las vistas de Colección, para que los números cuadren al tocarlos.
    hidden = hidden_game_ids(session)
    owned = [e for e in entries if e.in_collection and e.game_id not in hidden]
    pending = [e for e in owned if e.status in (Status.pendiente, Status.jugando, Status.pausado)]
    finished = [e for e in owned if e.status in FINISHED]
    abandoned = [e for e in owned if e.status == Status.abandonado]

    def rem(e: Entry) -> float:
        return remaining_hours(games[e.game_id], e) or 0.0

    # Pendientes por subgénero = los de la vista Pendientes (cola de los carriles), para que al tocar cuadre
    from .models import LaneItem as _LaneItem
    from .routers.games import _matches_view as _mv

    _open = session.exec(select(_LaneItem).where(_LaneItem.done == False).order_by(_LaneItem.position, _LaneItem.id)).all()  # noqa: E712
    _queued = frozenset(li.game_id for li in _open)
    _firsts: dict[int, int] = {}
    for li in _open:
        _firsts.setdefault(li.lane_id, li.game_id)
    _current = frozenset(_firsts.values())
    queue_pending = [e for e in entries if e.game_id not in hidden and _mv(e, "pending", frozenset(), _queued, _current)]
    pending_ids = {e.id for e in queue_pending}

    by_sub: dict[str, dict] = {}
    for e in owned + [e for e in queue_pending if e not in owned]:
        label = subs[e.subgenre_id].label if e.subgenre_id in subs else "Sin subgénero"
        row = by_sub.setdefault(
            label, {"label": label, "id": e.subgenre_id if e.subgenre_id in subs else 0, "pending": 0, "finished": 0, "hours_left": 0.0, "hours_played": 0.0, "_ratings": []}
        )
        if e.rating:
            row["_ratings"].append(e.rating)
        if e.id in pending_ids:
            row["pending"] += 1
            row["hours_left"] += rem(e)
        if e.status in FINISHED:
            row["finished"] += 1
        row["hours_played"] += e.hours_played or 0
    for row in by_sub.values():
        ratings = row.pop("_ratings")
        row["rating"] = round(sum(ratings) / len(ratings), 1) if ratings else None
        row["hours_left"] = round(row["hours_left"], 1)
        row["hours_played"] = round(row["hours_played"], 1)

    by_year: dict[int, dict] = {}
    for e in finished:
        if e.completion_date:
            row = by_year.setdefault(e.completion_date.year, {"year": e.completion_date.year, "finished": 0, "hours": 0.0})
            row["finished"] += 1
            row["hours"] = round(row["hours"] + (e.hours_played or 0), 1)


    # Evolución del backlog: juegos añadidos menos terminados o abandonados al final de cada mes.
    evolution = []
    y, m = today.year, today.month
    points = []
    for _ in range(months):
        points.append((y, m))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    for y, m in reversed(points):
        end = _month_end(y, m)
        added = sum(1 for e in owned if e.added_at and e.added_at.date() < end)
        closed = sum(
            1 for e in owned if e.status in FINISHED | {Status.abandonado} and e.completion_date and e.completion_date < end
        )
        finished_month = sum(
            1
            for e in finished
            if e.completion_date and (e.completion_date.year, e.completion_date.month) == (y, m) and not only_year_known(e.completion_date)
        )
        evolution.append({"month": f"{y}-{m:02d}", "backlog": max(added - closed, 0), "finished": finished_month})

    # Los totales cuentan igual que las vistas de Colección (para que cuadren al tocarlos).
    from .models import LaneItem, ListItem
    from .routers.games import _matches_view

    open_items = session.exec(select(LaneItem).where(LaneItem.done == False).order_by(LaneItem.position, LaneItem.id)).all()  # noqa: E712
    queued = frozenset(li.game_id for li in open_items)
    firsts: dict[int, int] = {}
    for li in open_items:
        firsts.setdefault(li.lane_id, li.game_id)
    current = frozenset(firsts.values())
    listed = frozenset(li.game_id for li in session.exec(select(ListItem)).all())
    visible = [e for e in entries if e.game_id not in hidden]

    def count(view: str) -> int:
        return sum(1 for e in visible if _matches_view(e, view, listed, queued, current))

    # Dónde juegas: todo lo que tienes (carriles, Reserva y demás listas, terminados), como la vista «Todo»
    from .models import GameList

    streaming = {
        li.game_id
        for gl in session.exec(select(GameList).where(GameList.role == "abandonados")).all()
        for li in session.exec(select(ListItem).where(ListItem.list_id == gl.id)).all()
    }
    platforms = Counter()
    for e in visible:
        # Los de «Streaming - Abandonados» son para ver, no los juegas: fuera
        if e.game_id in streaming or not _matches_view(e, "all", listed, queued, current):
            continue
        main = next((c for c in copies.get(e.id, []) if c.kind == "principal"), None) or next(iter(copies.get(e.id, [])), None)
        name = (main.play_platform or main.platform) if main else None
        platforms[name or "Sin plataforma"] += 1

    gaps = Counter(duration_gaps(session, today).values())
    return {
        "totals": {
            "collection": count("all"),
            "pending": count("pending"),
            "paused": count("paused"),
            "playing": count("playing"),
            "finished": len(finished),
            "abandoned": len(abandoned),
            "wishlist": sum(1 for e in entries if e.wishlist and e.game_id not in hidden),
            "hours_left": round(sum(rem(e) for e in pending), 1),
            "hours_played": round(sum(e.hours_played or 0 for e in entries), 1),
            "rating": round(sum(e.rating for e in entries if e.rating) / max(1, sum(1 for e in entries if e.rating)), 1)
            if any(e.rating for e in entries)
            else None,
        },
        "by_subgenre": sorted(by_sub.values(), key=lambda r: (-r["pending"], r["label"].lower())),
        "by_year": [by_year[k] for k in sorted(by_year, reverse=True)],
        # «Sin plataforma» al final: tócalo para ir poniéndosela
        "by_platform": sorted(
            ({"name": n, "games": c} for n, c in platforms.items()), key=lambda r: (r["name"] == "Sin plataforma", -r["games"], r["name"].lower())
        ),
        # Los que no tienen duración de HowLongToBeat, para completarla
        "durations": [
            {"key": key, "label": label, "games": gaps[key]} for key, label in DURATION_GAPS.items() if gaps[key]
        ],
        "evolution": evolution,
    }
