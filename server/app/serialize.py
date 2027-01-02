"""Convierte los modelos en el JSON que consume la app."""
from __future__ import annotations

from typing import Optional

from sqlmodel import Session, select

from . import history
from .advisor import because
from .catalog import estimate_hours, own_estimate, remaining_hours
from .deals import deal_out
from .stores import store_playtime
from .lanes import Schedule, ScheduledItem, find_clashes
from .models import Copy, Entry, Game, GameList, Lane, LaneItem, ListItem, PlaySession, Subgenre, Tracker
from .platforms import igdb_platforms
from .sagas import Sagas, chain_out, load as load_sagas, place_out


def subgenre_out(sub: Optional[Subgenre]) -> Optional[dict]:
    if sub is None:
        return None
    return {"id": sub.id, "family": sub.family, "variant": sub.variant, "label": sub.label, "color": sub.color}


def copy_out(c: Copy) -> dict:
    return {
        "id": c.id,
        "platform": c.platform,
        "play_platform": c.play_platform,
        "format": c.format,
        "service": c.service,
        "kind": c.kind,
        "edition": c.edition,
    }


def hltb_out(game: Game) -> dict:
    return {
        "main": game.hltb_main,
        "extra": game.hltb_extra,
        "complete": game.hltb_complete,
        "source": game.hltb_source,
        "hltb_id": game.hltb_id,
    }


def game_art(game: Game) -> Optional[str]:
    """Imagen ancha del juego: la cabecera, la de fondo o la primera captura."""
    return game.hero_url or game.background_url or next(iter(game.screenshots or []), None)


def game_card(session: Session, game: Game, entry: Optional[Entry] = None) -> dict:
    """Versión corta para listas y cuadrículas."""
    if entry is None:
        entry = session.exec(select(Entry).where(Entry.game_id == game.id)).first()
    sub = session.get(Subgenre, entry.subgenre_id) if entry and entry.subgenre_id else None
    copies = session.exec(select(Copy).where(Copy.entry_id == entry.id)).all() if entry else []
    principal = next((c for c in copies if c.kind == "principal"), copies[0] if copies else None)
    return {
        "id": game.id,
        "igdb_id": game.igdb_id,
        "name": game.name,
        "release_date": game.release_date,
        "cover_url": game.custom_cover_url or game.grid_url or game.cover_url,
        "hltb_main": game.hltb_main,
        "estimate_hours": estimate_hours(game, entry),
        "remaining_hours": remaining_hours(game, entry),
        "status": entry.status if entry else None,
        "in_collection": bool(entry and entry.in_collection),
        "wishlist": bool(entry and entry.wishlist),
        "priority": entry.priority if entry else None,
        "subgenre": subgenre_out(sub),
        "tags": entry.tags if entry else [],
        "my_rating": entry.rating if entry else None,
        "platform": (principal.play_platform or principal.platform) if principal else None,
        "kind": principal.kind if principal else None,
        "added_at": entry.added_at if entry else None,
        "completion_date": entry.completion_date if entry else None,
        "price": (game.deal or {}).get("price"),
        "cut": (game.deal or {}).get("cut"),
    }


def game_detail(session: Session, game: Game) -> dict:
    entry = session.exec(select(Entry).where(Entry.game_id == game.id)).first()
    card = game_card(session, game, entry)
    copies = session.exec(select(Copy).where(Copy.entry_id == entry.id)).all() if entry else []
    lists = []
    for li in session.exec(select(ListItem).where(ListItem.game_id == game.id)).all():
        gl = session.get(GameList, li.list_id)
        lists.append({"id": gl.id, "name": gl.name, "role": gl.role, "notes": li.notes})
    lane_info = None
    item = session.exec(select(LaneItem).where(LaneItem.game_id == game.id)).first()
    if item:
        lane = session.get(Lane, item.lane_id)
        lane_info = {"code": lane.code, "color": lane.color, "item_id": item.id, "done": item.done}
    card.update(
        {
            "summary": game.summary,
            "romm_url": _romm_url(game.romm_id),
            "retro": _retro(session, game.id),
            "history": history.game_history(session, game.id, entry),
            "trophies": history.sets_out(session, game.id),
            "romm_platform": game.romm_platform if game.romm_id else None,
            "storyline": game.storyline,
            "background_url": game.hero_url or game.background_url,
            "cover_url_igdb": game.cover_url,
            "genres": game.genres,
            "themes": game.themes,
            "platforms": game.platforms,
            "igdb_platforms": igdb_platforms(game),
            "developers": game.developers,
            "screenshots": game.screenshots,
            "videos": game.videos,
            "similar": game.similar,
            "saga": _saga(session, game.id),
            "rating": game.rating,
            "hltb": hltb_out(game),
            "entry": None
            if entry is None
            else {
                "hours_played": entry.hours_played,
                "estimate_hours": own_estimate(game, entry),
                "estimate_manual": bool(entry.estimate_manual),
                "duration_goal": entry.duration_goal or "main",
                "started_on": entry.started_on,
                "favourite": entry.favourite,
                "preorder": entry.preorder,
                "completion_date": entry.completion_date,
                "notes": entry.notes,
                "rating": entry.rating,
                "review": entry.review,
                "playtime_source": entry.playtime_source or "auto",
                "store_playtime": store_playtime(session, game.id),
            },
            "copies": [copy_out(c) for c in copies],
            "lists": lists,
            "lane": lane_info,
            "place": _place(session, game.id, entry),
            **_mine(session, game.id, entry),
            "deal": deal_out(game),
        }
    )
    return card


def _saga(session: Session, game_id: int) -> Optional[dict]:
    chain = load_sagas(session).by_game.get(game_id)
    return chain_out(session, chain) if chain else None


def _retro(session, game_id):
    from .retro import retro_for

    return retro_for(session, game_id)


def _romm_url(rom_id):
    from .romm import rom_url

    return rom_url(rom_id)


def _place(session: Session, game_id: int, entry) -> Optional[str]:
    from .place import current_place

    return current_place(session, game_id, entry)


def _mine(session: Session, game_id: int, entry) -> dict:
    """`mine`: es tuyo aunque no esté en la colección (Relleno, Reserva…), así que se le puede apuntar tiempo."""
    roles = {gl.role for gl in session.exec(select(GameList).join(ListItem, ListItem.list_id == GameList.id).where(ListItem.game_id == game_id)).all()}
    relleno = "relleno" in roles or session.exec(select(Tracker).where(Tracker.game_id == game_id)).first() is not None
    place = _place(session, game_id, entry)
    # Sin ficha propia (WoW Forever) las horas solo están en las sesiones
    logged = sum(session.exec(select(PlaySession.minutes).where(PlaySession.game_id == game_id, PlaySession.confirmed == True)).all())  # noqa: E712
    return {"logged_hours": round(logged / 60, 1), "relleno": relleno, "mine": relleno or bool(entry and entry.in_collection) or place not in (None, "wishlist")}


def _active(session: Session) -> list[int]:
    from .today import active_games

    return active_games(session)


def scheduled_item_out(session: Session, si: ScheduledItem, clashes: Optional[dict] = None) -> dict:
    out = game_card(session, si.game, si.entry)
    out.update(
        {
            "item_id": si.item.id,
            "position": si.position,
            "order": si.item.position,
            "done": si.item.done,
            "done_at": si.item.done_at,
            "start": si.start,
            "end": si.end,
            "total_hours": si.total_hours,
            "remaining_hours": si.remaining_hours,
            "hours_played": si.entry.hours_played if si.entry else 0,
            "notes": si.item.notes,
            # Para las tarjetas grandes de Carriles
            "background_url": game_art(si.game),
            "clashes": (clashes or {}).get(si.item.id, []),
            "active": si.game.id in _active(session),
        }
    )
    return out


def schedule_out(session: Session, schedule: Schedule) -> dict:
    clashes = find_clashes(schedule)
    lanes = []
    for sl in schedule.lanes:
        lanes.append(
            {
                "code": sl.lane.code,
                "name": sl.lane.name,
                "color": sl.lane.color,
                "pending": len(sl.pending),
                "remaining_hours": round(sl.remaining_hours, 1),
                "empties_on": sl.empties_on,
                # Si espera turno (juegas menos juegos a la vez que huecos): cuándo empieza.
                "waiting_until": sl.current.start
                if sl.current and sl.current.start and sl.current.start > schedule.today
                else None,
                "current": scheduled_item_out(session, sl.current, clashes) if sl.current else None,
                "items": [scheduled_item_out(session, si, clashes) for si in sl.items],
                # Previsión de lo que iría entrando de la Reserva, para la línea de tiempo
                "upcoming": [
                    {
                        "id": si.game.id,
                        "name": si.game.name,
                        "subgenre": si.subgenre.label if si.subgenre else None,
                        "start": si.start,
                        "end": si.end,
                    }
                    for si in sl.upcoming
                    if si.end
                ],
            }
        )
    return {
        "today": schedule.today,
        "hours_per_day": schedule.hours_per_day,
        "hours_per_lane_per_day": round(schedule.speed, 3),
        "parallel": schedule.slots,
        "pending": schedule.pending_count,
        "done": schedule.done_count,
        "free": len(schedule.free),
        "waiting": sum(1 for si in schedule.pool if si.waiting),
        "reserve": sum(1 for si in schedule.pool if not si.waiting),
        "remaining_hours": round(schedule.remaining_hours, 1),
        "end_with_full_lanes": schedule.full_lanes_end,
        "end_of_last_lane": schedule.last_lane_end,
        # El juego en curso que antes se acaba, y el de la Reserva que entraría en su hueco.
        "next_to_finish": _next_to_finish(schedule),
        "lanes": lanes,
    }


def _next_to_finish(schedule: Schedule) -> Optional[dict]:
    sl = schedule.next_to_finish
    if sl is None:
        return None
    si = schedule.next_in
    return {
        "code": sl.lane.code,
        "game": sl.current.game.name,
        "end": sl.current.end,
        "next_up": None
        if si is None
        else {
            "game": si.game.name,
            "game_id": si.game.id,
            "subgenre": si.subgenre.label if si.subgenre else None,
            "hours": round(si.remaining_hours, 1) if si.remaining_hours is not None else None,
            "source": "pendientes" if si.waiting else "reserva",
            "why": because(pick_reasons(si, 2)),
        },
    }


def pick_reasons(si: ScheduledItem, limit: int) -> list[str]:
    """Por qué se propone un juego de la Reserva."""
    mine = [] if si.pinned is None else ["lo tienes en «Los siguientes»"]
    return (mine + si.fit.reasons(limit))[:limit]


def candidate_out(session: Session, si: ScheduledItem, reasons: int = 2, sagas: Optional[Sagas] = None) -> dict:
    """Un juego que podría entrar en un hueco: de la Reserva o de la wishlist."""
    return {
        **game_card(session, si.game, si.entry),
        "source": ("pendientes" if si.waiting else "reserva") if si.owned else "wishlist",
        "hours_played": si.entry.hours_played,
        "why": pick_reasons(si, reasons),
        "factors": si.fit.factors(),
        "pinned": si.pinned,
        "order": si.order,
        "block": si.block,
        "block_text": si.block_text,
        "saga": place_out(sagas, si.game.id) if sagas else None,
    }
