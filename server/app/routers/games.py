"""Colección, ficha de juego, alta de juegos y búsqueda en IGDB."""
from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..catalog import duration_gaps, estimate_hours, find_game, get_or_create_entry, get_or_create_game, hidden_game_ids, only_year_known, remaining_hours, touch
from ..db import get_session
from ..metadata.jobs import enrich_in_background, get_service
from ..models import Copy, Entry, Game, GameList, Lane, LaneItem, ListItem, Status, Subgenre
from ..serialize import game_card, game_detail

router = APIRouter(prefix="/api", tags=["juegos"])

View = Literal["all", "collection", "pending", "playing", "paused", "done", "abandoned", "wishlist"]
Sort = Literal["hltb", "remaining", "name", "release", "added", "price", "cut", "completed", "rating"]
Group = Literal["none", "subgenre", "family", "platform", "status", "tag", "year", "rating"]


def _matches_view(entry: Entry, view: str, listed: frozenset = frozenset(), queued: frozenset = frozenset(), current: frozenset = frozenset()) -> bool:
    """Vistas de Colección. Pendientes = cola de los carriles; Jugando = el que toca en cada carril."""
    finished = entry.status in (Status.terminado, Status.completado)
    if view == "all":  # todo lo que tienes (carriles, listas, terminados…), menos la wishlist
        return (entry.in_collection or entry.game_id in listed or entry.game_id in queued) and not (entry.wishlist and not entry.in_collection)
    if view == "collection":
        return entry.in_collection
    if view == "wishlist":
        return entry.wishlist
    if view == "playing":
        return entry.game_id in current or (entry.in_collection and entry.status == Status.jugando)
    if view == "done":
        return finished
    if view == "abandoned":
        return entry.status == Status.abandonado
    if view == "paused":
        return entry.status == Status.pausado
    # pending: en la cola de un carril, sin ser el que toca ahora
    return entry.game_id in queued and entry.game_id not in current and not finished


def _plain(text: str) -> str:
    """Sin acentos, mayúsculas ni signos: «God of War: Ragnarök» -> «god of war ragnarok»."""
    t = unicodedata.normalize("NFKD", text).casefold()
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w]+", " ", t.replace("'", "").replace("’", "")).split())


def _name_matches(name: str, q: str) -> bool:
    """Todas las palabras buscadas están en el nombre, en cualquier orden y aunque estén a medias."""
    plain = _plain(name)
    return all(w in plain for w in _plain(q).split())


def _sort_key(sort: str):
    def key(card: dict):
        if sort == "name":
            return (0, card["name"].lower())
        if sort == "release":
            d = card["release_date"]
            return (0 if d else 1, d or date.max)
        if sort in ("price", "cut"):
            # Sin precio conocido, al final (en cualquier sentido de orden se quedan juntos)
            value = card.get(sort)
            return (0 if value is not None else 1, value if value is not None else 0)
        if sort == "rating":
            r = card.get("my_rating")
            return (0 if r else 1, r or 0)
        if sort == "completed":
            d = card.get("completion_date")
            return (0 if d else 1, d or date.max)
        if sort == "added":
            return (0, str(card["added_at"] or ""))
        value = card["remaining_hours"] if sort == "remaining" else card["estimate_hours"]
        return (0 if value is not None else 1, value if value is not None else 0)

    return key


def _group_keys(card: dict, group: str) -> list[str]:
    if group == "subgenre":
        return [card["subgenre"]["label"] if card["subgenre"] else "Sin subgénero"]
    if group == "family":
        return [card["subgenre"]["family"] if card["subgenre"] else "Sin subgénero"]
    if group == "platform":
        return [card["platform"] or "Sin plataforma"]
    if group == "status":
        return [card["status"].value if card["status"] else "sin estado"]
    if group == "tag":
        return card["tags"] or ["Sin etiqueta"]
    if group == "year":
        d = card.get("completion_date")
        return [str(d.year) if d else "Sin fecha"]
    if group == "rating":
        r = card.get("my_rating")
        return [f"{r}/10" if r else "Sin nota"]
    return ["Todos"]


def _group_order(key: str, group: str):
    if group == "year":  # años del más reciente al más antiguo; sin fecha al final
        return (key.startswith("Sin "), -int(key) if key.isdigit() else 0)
    if group == "rating":  # de 10 a 1; sin nota al final
        return (key.startswith("Sin "), -int(key.split("/")[0]) if key[0].isdigit() else 0)
    return (key.startswith("Sin "), key.lower())


@router.get("/games")
def list_games(
    view: View = "pending",
    list_id: Optional[int] = None,
    subgenre_id: Optional[int] = None,
    family: Optional[str] = None,
    tag: Optional[str] = None,
    platform: Optional[str] = None,
    service: Optional[str] = None,
    genre: Optional[str] = None,
    year: Optional[int] = None,
    month: Optional[str] = None,  # "2026-05": terminados ese mes
    played_on: Optional[str] = None,
    platform_mismatch: bool = False,  # solo los que tienen una plataforma en la que IGDB dice que no salió  # «Dónde juegas»: dónde lo juegas (o lo tienes, si no dice otra)
    duration: Optional[Literal["none", "imported", "igdb"]] = None,  # por jugar y sin duración de HowLongToBeat
    hide_done: bool = False,
    q: Optional[str] = None,
    include_dlc: bool = False,
    sort: Sort = "hltb",
    desc: bool = False,
    group: Group = "subgenre",
    session: Session = Depends(get_session),
):
    if list_id is not None:
        items = session.exec(select(ListItem).where(ListItem.list_id == list_id).order_by(ListItem.position)).all()
        pairs = []
        for li in items:
            game = session.get(Game, li.game_id)
            entry = session.exec(select(Entry).where(Entry.game_id == game.id)).first()
            pairs.append((game, entry))
    elif duration:
        gaps = duration_gaps(session)
        entries = session.exec(select(Entry)).all()
        pairs = [(session.get(Game, e.game_id), e) for e in entries if gaps.get(e.game_id) == duration]
    else:
        pairs = []
        hidden = set() if include_dlc else hidden_game_ids(session)
        listed = frozenset(li.game_id for li in session.exec(select(ListItem)).all()) if view == "all" else frozenset()
        open_items = session.exec(select(LaneItem).where(LaneItem.done == False).order_by(LaneItem.position, LaneItem.id)).all()  # noqa: E712
        queued = frozenset(li.game_id for li in open_items)
        firsts: dict[int, int] = {}
        for li in open_items:
            firsts.setdefault(li.lane_id, li.game_id)
        current = frozenset(firsts.values())
        for entry in session.exec(select(Entry)).all():
            if hide_done and entry.status in (Status.terminado, Status.completado):
                continue
            # Al buscar en todo entra también la wishlist, que «Todo» deja fuera
            wished = bool(q) and view == "all" and entry.wishlist
            if entry.game_id not in hidden and (wished or _matches_view(entry, view, listed, queued, current)):
                pairs.append((session.get(Game, entry.game_id), entry))

    cards = []
    streaming_ids = None
    for game, entry in pairs:
        card = game_card(session, game, entry)
        if not include_dlc and card["kind"] == "dlc":
            continue
        if subgenre_id == 0 and card["subgenre"]:
            continue
        if subgenre_id and (not card["subgenre"] or card["subgenre"]["id"] != subgenre_id):
            continue
        if family and (not card["subgenre"] or card["subgenre"]["family"] != family):
            continue
        if tag and tag not in card["tags"]:
            continue
        if platform or service:
            copies = session.exec(select(Copy).where(Copy.entry_id == entry.id)).all() if entry else []
            if platform:
                names = {(c.platform or "").lower() for c in copies} | {(c.play_platform or "").lower() for c in copies}
                wanted = "" if platform == "Sin plataforma" else platform.lower()
                if wanted not in names and (wanted or copies):
                    continue
            if service and service.lower() not in {(c.service or "").lower() for c in copies}:
                continue
        if genre and genre.lower() not in {x.lower() for x in (game.genres or []) + (game.themes or [])}:
            continue
        if year is not None and not (entry and entry.completion_date and entry.completion_date.year == year):
            continue
        if played_on:
            if streaming_ids is None:
                streaming_ids = {
                    li.game_id
                    for gl in session.exec(select(GameList).where(GameList.role == "abandonados")).all()
                    for li in session.exec(select(ListItem).where(ListItem.list_id == gl.id)).all()
                }
            if game.id in streaming_ids:
                continue
            copies = session.exec(select(Copy).where(Copy.entry_id == entry.id)).all() if entry else []
            main = next((c for c in copies if c.kind == "principal"), None) or (copies[0] if copies else None)
            where = ((main.play_platform or main.platform) if main else None) or "Sin plataforma"
            if where.lower() != played_on.lower():
                continue
        if platform_mismatch:
            from ..platforms import platform_mismatch as _mismatch

            copies = session.exec(select(Copy).where(Copy.entry_id == entry.id)).all() if entry else []
            main = next((c for c in copies if c.kind == "principal"), None) or (copies[0] if copies else None)
            if not _mismatch(game, main):
                continue
        done_on = entry.completion_date if entry else None
        if month and not (done_on and done_on.isoformat()[:7] == month and not only_year_known(done_on)):
            continue
        if q and not _name_matches(card["name"], q):
            continue
        cards.append(card)

    if sort in ("price", "cut", "rating"):
        # Los que no tienen precio (o nota) van siempre al final, ordenes como ordenes.
        sign = -1 if desc else 1
        field = "my_rating" if sort == "rating" else sort
        cards.sort(key=lambda c: (c.get(field) is None, sign * (c.get(field) or 0)))
    else:
        cards.sort(key=_sort_key(sort), reverse=desc)
    groups: dict[str, list[dict]] = {}
    for card in cards:
        for key in _group_keys(card, group):
            groups.setdefault(key, []).append(card)
    return {
        "count": len(cards),
        "hours": round(sum(c["remaining_hours"] or 0 for c in cards), 1),
        "groups": [
            {
                "key": key,
                "count": len(items),
                "hours": round(sum(c["remaining_hours"] or 0 for c in items), 1),
                "items": items,
            }
            for key, items in sorted(groups.items(), key=lambda kv: _group_order(kv[0], group))
        ],
    }


class Preview(BaseModel):
    igdb_id: int


@router.post("/games/preview")
async def preview_game(body: Preview, background: BackgroundTasks, session: Session = Depends(get_session)):
    """Ficha de un juego de IGDB que aún no tienes, para verla antes de añadirlo (no entra en tu colección)."""
    game = find_game(session, igdb_id=body.igdb_id)
    if game is None:
        service = get_service()
        if not service.igdb.configured:
            raise HTTPException(503, "IGDB no está configurado (IGDB_CLIENT_ID / IGDB_CLIENT_SECRET).")
        data = await service.igdb.game(body.igdb_id)
        if not data:
            raise HTTPException(404, "IGDB no conoce ese juego.")
        game = get_or_create_game(session, name=data["name"], igdb_id=body.igdb_id, release_date=data["release_date"])
        session.commit()
        try:
            await service.enrich(session, game)
            session.commit()
        except Exception:  # la ficha se ve igual; HLTB y demás llegan luego
            background.add_task(enrich_in_background, [game.id])
    return game_detail(session, game)


@router.get("/games/{game_id}")
def get_game(game_id: int, session: Session = Depends(get_session)):
    game = session.get(Game, game_id)
    if not game:
        raise HTTPException(404, "No existe ese juego.")
    return game_detail(session, game)


def _with_igdb(game: Game, data: dict) -> Game:
    """Copia suelta del juego (no se guarda) con los datos de IGDB que hacen falta para el subgénero."""
    return Game(
        name=game.name,
        release_date=game.release_date or data.get("release_date"),
        genres=data.get("genres") or [],
        themes=data.get("themes") or [],
        developers=data.get("developers") or [],
    )


def _lane_advice(fits: list, family: Optional[str]) -> Optional[dict]:
    """El carril recomendado y por qué, en una frase."""
    if not fits:
        return None

    def number(fit) -> str:
        return fit.lane.code.removeprefix("C")

    best = fits[0]
    lighter = [f for f in fits[1:] if round(f.hours, 1) < round(best.hours, 1)]
    if lighter:
        f = min(lighter, key=lambda f: f.hours)
        reason = f"El {number(f)} tiene menos horas, pero ahí coincidiría con otro {family} o tendría que esperarlo."
    elif best.hours <= 0:
        reason = "Está vacío."
    elif len(fits) > 1 and all(round(f.hours, 1) > round(best.hours, 1) for f in fits[1:]):
        reason = "Es el que menos horas tiene por jugar de todos."
    else:
        reason = "Es de los que menos horas tienen por jugar."
    return {"code": best.lane.code, "color": best.lane.color, "hours": round(best.hours, 1), "reason": reason}


@router.get("/add-hints")
async def add_hints(
    igdb_id: Optional[int] = None,
    game_id: Optional[int] = None,
    subgenre_id: Optional[int] = None,
    session: Session = Depends(get_session),
):
    """Para la hoja de añadir: el subgénero que sale de IGDB y el carril que mejor le viene al juego."""
    from ..lanes import lane_fits
    from ..subgenre_guess import find_subgenre, guess_for
    from .lanes import _schedule

    game = session.get(Game, game_id) if game_id else None
    if game is None and igdb_id:
        game = session.exec(select(Game).where(Game.igdb_id == igdb_id)).first()
    entry = session.exec(select(Entry).where(Entry.game_id == game.id)).first() if game else None

    own = session.get(Subgenre, subgenre_id) if subgenre_id else None
    if own is None and entry and entry.subgenre_id:
        own = session.get(Subgenre, entry.subgenre_id)
    if own is not None:
        family, subgenre = own.family, {"id": own.id, "label": own.label, "source": "tuyo"}
    else:
        source = game
        igdb = igdb_id or (game.igdb_id if game else None)
        if igdb and (source is None or not (source.genres or source.themes)) and get_service().igdb.configured:
            try:
                data = await get_service().igdb.game(igdb)
                if data:
                    source = _with_igdb(game or Game(name=data["name"]), data)
            except Exception:  # sin IGDB se recomienda carril igualmente
                pass
        found = guess_for(source) if source else None
        family, subgenre = None, None
        if found:
            family = found[0]
            row = find_subgenre(session, *found) or Subgenre(family=found[0], variant=found[1])
            subgenre = {"id": row.id, "label": row.label, "source": "igdb"}

    hours = remaining_hours(game, entry) if game else None
    fits = lane_fits(_schedule(session), family, hours, game.id if game else None)
    return {"subgenre": subgenre, "lane": _lane_advice(fits, family)}


class AddGame(BaseModel):
    igdb_id: Optional[int] = None
    name: Optional[str] = None
    destination: Literal["collection", "wishlist", "reserva", "lane"] = "collection"
    lane_code: Optional[str] = None
    list_id: Optional[int] = None
    platform: Optional[str] = None
    play_platform: Optional[str] = None
    format: Optional[str] = None
    service: Optional[str] = None
    subgenre_id: Optional[int] = None
    tags: Optional[list[str]] = None
    estimate_hours: Optional[float] = None


@router.post("/games", status_code=201)
async def add_game(body: AddGame, background: BackgroundTasks, session: Session = Depends(get_session)):
    if not body.igdb_id and not body.name:
        raise HTTPException(422, "Hace falta igdb_id o name.")
    name = body.name
    release = None
    data = None
    if body.igdb_id and not name:
        service = get_service()
        if not service.igdb.configured:
            raise HTTPException(503, "IGDB no está configurado (IGDB_CLIENT_ID / IGDB_CLIENT_SECRET).")
        data = await service.igdb.game(body.igdb_id)
        if not data:
            raise HTTPException(404, "IGDB no conoce ese juego.")
        name, release = data["name"], data["release_date"]
    game = get_or_create_game(session, name=name, igdb_id=body.igdb_id, release_date=release)
    entry = get_or_create_entry(session, game)

    if body.destination == "wishlist":
        if not entry.in_collection:
            entry.wishlist = True
    else:
        entry.in_collection = True
        entry.wishlist = False
    if body.subgenre_id is not None:
        if not session.get(Subgenre, body.subgenre_id):
            raise HTTPException(422, "Ese subgénero no existe.")
        entry.subgenre_id = body.subgenre_id
    else:
        from ..subgenre_guess import fill_subgenre

        target = session.get(GameList, body.list_id) if body.list_id else None
        fill_subgenre(session, entry, _with_igdb(game, data) if data else game, bool(target and target.role == "relleno"))
    if body.tags is not None:
        entry.tags = body.tags
    if body.estimate_hours is not None:
        entry.estimate_hours = body.estimate_hours
        entry.estimate_manual = True
    if body.platform or body.play_platform:
        from ..platforms import normalize_copy

        new_copy = Copy(
            entry_id=entry.id,
            platform=body.platform,
            play_platform=body.play_platform,
            format=body.format,
            service=body.service,
        )
        normalize_copy(new_copy)
        session.add(new_copy)
    touch(entry)

    # Un solo sitio: el carril, la lista elegida (Reserva por defecto) o la wishlist
    from ..place import set_place

    if body.destination == "lane":
        if not session.exec(select(Lane).where(Lane.code == body.lane_code)).first():
            raise HTTPException(422, "Ese carril no existe.")
        place = f"lane:{body.lane_code}"
    elif body.destination == "wishlist":
        place = None if entry.in_collection else "wishlist"
    else:
        from ..place import reserva_place

        gl = session.get(GameList, body.list_id) if body.list_id else None
        place = f"list:{gl.id}" if gl else reserva_place(session)
    if place:
        session.flush()
        set_place(session, game, place)
    session.commit()
    background.add_task(enrich_in_background, [game.id])
    return game_detail(session, game)


class EntryPatch(BaseModel):
    status: Optional[Status] = None
    in_collection: Optional[bool] = None
    wishlist: Optional[bool] = None
    favourite: Optional[bool] = None
    subgenre_id: Optional[int] = None
    clear_subgenre: bool = False
    tags: Optional[list[str]] = None
    priority: Optional[str] = None
    hours_played: Optional[float] = None
    add_hours: Optional[float] = None
    estimate_hours: Optional[float] = None
    clear_estimate: bool = False
    # Qué duración cuenta: historia, historia + extras o completarlo todo
    duration_goal: Optional[Literal["main", "extra", "complete"]] = None
    started_on: Optional[date] = None  # null = la que salga de las tiendas
    completion_date: Optional[date] = None
    notes: Optional[str] = None
    rating: Optional[int] = Field(default=None, ge=1, le=10)
    review: Optional[str] = None
    clear_rating: bool = False
    playtime_source: Optional[Literal["auto", "manual"]] = None
    # Copia principal: dónde lo tienes y dónde lo juegas. Cadena vacía = quitarlo.
    platform: Optional[str] = None
    play_platform: Optional[str] = None
    format: Optional[str] = None
    service: Optional[str] = None


@router.patch("/games/{game_id}/entry")
def patch_entry(game_id: int, body: EntryPatch, session: Session = Depends(get_session)):
    game = session.get(Game, game_id)
    if not game:
        raise HTTPException(404, "No existe ese juego.")
    entry = get_or_create_entry(session, game)
    data = body.model_dump(exclude_unset=True)
    if body.subgenre_id is not None and not session.get(Subgenre, body.subgenre_id):
        raise HTTPException(422, "Ese subgénero no existe.")
    for key in (
        "status",
        "in_collection",
        "wishlist",
        "favourite",
        "subgenre_id",
        "tags",
        "priority",
        "hours_played",
        "estimate_hours",
        "started_on",
        "completion_date",
        "notes",
        "rating",
        "review",
    ):
        if key in data:
            setattr(entry, key, data[key])
    if data.get("status") in (Status.terminado, Status.completado) and "completion_date" not in data:
        entry.completion_date = entry.completion_date or date.today()
    if body.add_hours:
        entry.hours_played = round((entry.hours_played or 0) + body.add_hours, 2)
    if body.clear_subgenre:
        entry.subgenre_id = None
    if "estimate_hours" in data:
        entry.estimate_manual = body.estimate_hours is not None
    if body.duration_goal:
        entry.duration_goal = None if body.duration_goal == "main" else body.duration_goal
        if "estimate_hours" not in data:
            # Elegir una de HowLongToBeat sustituye a la que hubieras escrito
            entry.estimate_hours = None if entry.estimate_manual else entry.estimate_hours
            entry.estimate_manual = None
    if body.clear_estimate:
        entry.estimate_hours = None
        entry.estimate_manual = None
    if body.clear_rating:
        entry.rating = None
    if body.playtime_source:
        entry.playtime_source = None if body.playtime_source == "auto" else "manual"
    elif "hours_played" in data or body.add_hours:
        # Si escribes las horas a mano, dejan de sincronizarse.
        entry.playtime_source = "manual"
    copy_fields = {k: (data[k] or "").strip() or None for k in ("platform", "play_platform", "format", "service") if k in data}
    if copy_fields:
        if entry.id is None:
            session.add(entry)
            session.flush()
        copy = session.exec(
            select(Copy).where(Copy.entry_id == entry.id).order_by(Copy.kind != "principal", Copy.id)
        ).first()
        if copy is None:
            copy = Copy(entry_id=entry.id)
        for key, value in copy_fields.items():
            setattr(copy, key, value)
        from ..platforms import normalize_copy

        normalize_copy(copy)
        session.add(copy)
    if "tags" in data and data["tags"] is not None:
        entry.tags = sorted({t.strip() for t in data["tags"] if t and t.strip()}, key=str.lower)
    touch(entry)
    session.add(entry)
    if body.playtime_source == "auto":
        # Al volver a automático manda la tienda, aunque tenga menos horas.
        session.flush()
        from ..stores import store_playtime

        synced = store_playtime(session, game.id)
        if synced:
            entry.hours_played = synced["hours"]
    session.commit()
    return game_detail(session, game)


@router.post("/games/{game_id}/refresh")
async def refresh_game(game_id: int, session: Session = Depends(get_session)):
    game = session.get(Game, game_id)
    if not game:
        raise HTTPException(404, "No existe ese juego.")
    await get_service().enrich(session, game, force=True)
    return game_detail(session, game)


@router.delete("/games/{game_id}", status_code=204)
def delete_game(game_id: int, session: Session = Depends(get_session)):
    """Borra el juego del todo: tu ficha, copias, carriles, listas y seguimientos de Relleno."""
    from ..merge import purge_game

    if not session.get(Game, game_id):
        raise HTTPException(404, "No existe ese juego.")
    purge_game(session, game_id)
    session.commit()


class Place(BaseModel):
    place: Optional[str] = None  # lane:C2 | list:3 | wishlist | null


@router.put("/games/{game_id}/place")
def move_game(game_id: int, body: Place, session: Session = Depends(get_session)):
    """Mueve el juego a un solo sitio: la cola de un carril, una lista o la wishlist (se quita de los demás)."""
    from ..place import current_place, set_place

    game = session.get(Game, game_id)
    if not game:
        raise HTTPException(404, "No existe ese juego.")
    was = current_place(session, game_id)
    try:
        set_place(session, game, body.place)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if was == "wishlist" and body.place != "wishlist":
        from ..subgenre_guess import fill_subgenre

        if fill_subgenre(session, get_or_create_entry(session, game), game):
            session.commit()
    return game_detail(session, game)


class BulkEdit(BaseModel):
    """Cambiar varios juegos a la vez. Solo se tocan los campos que vienen."""

    ids: list[int]
    changes: EntryPatch = EntryPatch()
    place: Optional[str] = None
    move: bool = False  # True: mover todos a «place» (null = fuera de todo)
    add_tags: list[str] = []
    remove_tags: list[str] = []


@router.post("/games/bulk")
def bulk_edit(body: BulkEdit, session: Session = Depends(get_session)):
    from ..place import set_place

    changes = body.changes.model_dump(exclude_unset=True)
    done = 0
    for game_id in dict.fromkeys(body.ids):
        game = session.get(Game, game_id)
        if not game:
            continue
        patch = dict(changes)
        if body.add_tags or body.remove_tags:
            entry = session.exec(select(Entry).where(Entry.game_id == game_id)).first()
            tags = set(entry.tags or []) if entry else set()
            tags |= {t.strip() for t in body.add_tags if t.strip()}
            tags -= set(body.remove_tags)
            patch["tags"] = sorted(tags, key=str.lower)
        if patch:
            patch_entry(game_id, EntryPatch(**patch), session)
        if body.move:
            try:
                set_place(session, game, body.place)
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
        done += 1
    session.commit()
    return {"updated": done}


class Rematch(BaseModel):
    igdb_id: int


@router.put("/games/{game_id}/igdb")
async def rematch_igdb(game_id: int, body: Rematch, session: Session = Depends(get_session)):
    """Corrige con qué juego de IGDB está emparejado: se rehacen nombre, fecha, datos, portadas y duración."""
    game = session.get(Game, game_id)
    if not game:
        raise HTTPException(404, "No existe ese juego.")
    other = session.exec(select(Game).where(Game.igdb_id == body.igdb_id, Game.id != game_id)).first()
    if other:
        raise HTTPException(409, f"Ese juego de IGDB ya está en tu colección como «{other.name}».")
    service = get_service()
    if not service.igdb.configured:
        raise HTTPException(503, "IGDB no está configurado.")
    data = await service.igdb.game(body.igdb_id)
    if not data:
        raise HTTPException(404, "IGDB no tiene ese juego.")
    game.igdb_id = body.igdb_id
    game.name = data.get("name") or game.name
    rel = data.get("release_date")
    game.release_date = date.fromisoformat(rel) if isinstance(rel, str) else rel
    game.custom_cover_url = None
    game.grid_url = None
    game.hero_url = None
    session.add(game)
    session.commit()
    await service.enrich(session, game, force=True)
    return game_detail(session, game)


@router.get("/games/{game_id}/covers")
async def cover_options(game_id: int, session: Session = Depends(get_session)):
    """Portadas entre las que elegir: la de IGDB, la automática de SteamGridDB y sus alternativas."""
    game = session.get(Game, game_id)
    if not game:
        raise HTTPException(404, "No existe ese juego.")
    options: list[dict] = []
    if game.cover_url:
        options.append({"url": game.cover_url, "thumb": game.cover_url, "source": "IGDB", "label": None})
    service = get_service()
    error = None
    if service.sgdb.configured:
        try:
            options += await service.sgdb.grids(game.name)
        except Exception as exc:
            error = f"SteamGridDB no respondió: {exc}"
    elif not options:
        error = "Configura STEAMGRIDDB_API_KEY para ver portadas alternativas."
    seen: set[str] = set()
    unique = [o for o in options if not (o["url"] in seen or seen.add(o["url"]))]
    current = game.custom_cover_url or game.grid_url or game.cover_url
    return {"current": current, "custom": game.custom_cover_url is not None, "options": unique, "error": error}


class CoverBody(BaseModel):
    url: Optional[str] = None  # None = volver a la automática


@router.put("/games/{game_id}/cover")
def set_cover(game_id: int, body: CoverBody, session: Session = Depends(get_session)):
    game = session.get(Game, game_id)
    if not game:
        raise HTTPException(404, "No existe ese juego.")
    url = (body.url or "").strip() or None
    if url and not url.startswith(("https://", "http://")):
        raise HTTPException(422, "La portada tiene que ser una dirección web.")
    game.custom_cover_url = url
    session.add(game)
    session.commit()
    return game_detail(session, game)


@router.get("/discover")
async def discover_page(session: Session = Depends(get_session)):
    """Portada del buscador: novedades, próximos, parecidos a lo que te gustó y rebajas."""
    from ..discover import discover

    service = get_service()
    return await discover(session, service.igdb)


@router.get("/search")
async def search(q: str = Query(min_length=2), session: Session = Depends(get_session)):
    service = get_service()
    if not service.igdb.configured:
        raise HTTPException(503, "IGDB no está configurado (IGDB_CLIENT_ID / IGDB_CLIENT_SECRET).")
    results = await service.igdb.search(q)
    out = []
    for r in results:
        game = session.exec(select(Game).where(Game.igdb_id == r["igdb_id"])).first()
        entry = session.exec(select(Entry).where(Entry.game_id == game.id)).first() if game else None
        lane = None
        if game:
            item = session.exec(select(LaneItem).where(LaneItem.game_id == game.id, LaneItem.done == False)).first()  # noqa: E712
            if item:
                lane = session.get(Lane, item.lane_id).code
        r.update(
            {
                "game_id": game.id if game else None,
                "in_collection": bool(entry and entry.in_collection),
                "wishlist": bool(entry and entry.wishlist),
                "lane": lane,
                "hltb_main": game.hltb_main if game else None,
                "estimate_hours": estimate_hours(game, entry) if game else None,
                "remaining_hours": remaining_hours(game, entry) if game else None,
            }
        )
        out.append(r)
    return {"results": out}
