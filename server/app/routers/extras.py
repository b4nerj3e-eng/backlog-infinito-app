"""Plataformas, estadísticas y copias de seguridad."""
from __future__ import annotations

import json
from collections import Counter
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlmodel import Session, select

from .. import backup, deals, history, mmo_trophies, notices, stores, version
from ..db import get_session
from ..models import Copy, Entry, Game, StoreGame, TrophySet
from ..serialize import game_card, game_detail
from ..stats import build_stats

router = APIRouter(prefix="/api", tags=["extras"])

COMMON_PLATFORMS = [
    "PC", "Steam Deck", "PS5", "PS4", "PS3", "PS2", "PS1", "PS Vita", "PSP",
    "Switch 2", "Switch", "Wii U", "Wii", "GameCube", "3DS", "DS", "Game Boy Advance",
    "Xbox Series", "Xbox One", "Xbox 360", "Retroid", "Dolphin", "Android", "iOS",
]
COMMON_SERVICES = ["Steam", "GOG", "Epic", "PSN", "PS Plus", "Nintendo eShop", "Xbox", "Game Pass"]


def _merge(used: Counter, common: list[str]) -> list[dict]:
    names = {n.lower(): n for n in common}
    for n in used:
        names.setdefault(n.lower(), n)
    out = [{"name": n, "games": sum(c for u, c in used.items() if u.lower() == k)} for k, n in names.items()]
    return sorted(out, key=lambda r: (-r["games"], r["name"].lower()))


@router.get("/platforms")
def platforms(session: Session = Depends(get_session)):
    """Plataformas y tiendas para los desplegables: primero las que ya usas."""
    copies = session.exec(select(Copy)).all()
    owned = Counter(c.platform for c in copies if c.platform)
    played = Counter(c.play_platform for c in copies if c.play_platform)
    services = Counter(c.service for c in copies if c.service)
    return {
        "platforms": _merge(owned + played, COMMON_PLATFORMS),
        "services": _merge(services, COMMON_SERVICES),
    }


@router.get("/stats")
def stats(today: date | None = None, session: Session = Depends(get_session)):
    return build_stats(session, today)


@router.get("/backup")
def export_backup(session: Session = Depends(get_session)):
    data = backup.export_all(session)
    name = f"backlog-infinito-{date.today().isoformat()}.json"
    return Response(
        backup.dumps(data),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/export/games.csv")
def export_games_csv(session: Session = Depends(get_session)):
    from ..export import games_csv

    name = f"backlog-infinito-juegos-{date.today().isoformat()}.csv"
    return Response(
        games_csv(session),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/export/recap/{year}")
async def export_recap(year: int, session: Session = Depends(get_session)):
    """Resumen del año para compartir: HTML con las portadas dentro (se abre sin conexión e imprime a PDF)."""
    from ..export import recap_html

    page = await recap_html(session, year)
    return Response(
        page.encode("utf-8"),
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="mi-{year}-en-juegos.html"'},
    )


@router.post("/backup/restore")
async def restore_backup(file: UploadFile = File(...), session: Session = Depends(get_session)):
    try:
        data = json.loads(await file.read())
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(422, "El fichero no es un JSON válido.") from exc
    backup.daily_snapshot()  # por si acaso, guarda cómo estaba antes
    try:
        counts = backup.restore_all(session, data)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    from ..pool import flatten_queues

    if flatten_queues(session):  # copias de cuando cada carril tenía su cola
        session.commit()
    return {"restored": counts}


@router.get("/backups")
def server_backups():
    return {"folder": str(backup.backups_dir()), "backups": backup.list_backups()}


@router.get("/deals")
async def wishlist_deals(force: bool = False, session: Session = Depends(get_session)):
    """Precios de la wishlist, primero los que están más rebajados."""
    client = deals.get_client()
    games = await deals.refresh_deals(session, force)
    notices.collect(session)  # el móvil pide esto cada 6 h: así queda apuntado lo mismo que avisa
    rows = [{**game_card(session, g), "deal": deals.deal_out(g)} for g in games]
    rows.sort(key=lambda r: (r["deal"] is None, -((r["deal"] or {}).get("cut") or 0), r["name"].lower()))
    return {"configured": client.configured, "country": client.country, "games": rows}


def _store_out(g: StoreGame) -> dict:
    url = f"https://store.steampowered.com/app/{g.store_id}/" if g.store == "steam" else None
    return {"id": g.id, "store": g.store, "store_id": g.store_id, "name": g.name, "first_seen": g.first_seen, "url": url}


@router.get("/stores/new")
def new_store_games(session: Session = Depends(get_session)):
    """Juegos comprados desde que conectaste la tienda y que aún no has añadido ni ignorado."""
    return {
        "steam": stores.steam_configured(),
        "psn": stores.psn_configured(),
        "last_sync": stores.status["last_sync"],
        "last_error": stores.status["last_error"],
        "games": [_store_out(g) for g in stores.pending(session)],
    }


@router.get("/alerts")
def get_alerts(session: Session = Depends(get_session)):
    """Avisos que tienes que resolver tú (token de PlayStation caducado…)."""
    return stores.alerts(session)


@router.get("/notices")
def get_notices(session: Session = Depends(get_session)):
    """Historial de avisos, del más nuevo al más viejo."""
    notices.collect(session)
    return notices.history(session)


@router.post("/notices/seen")
def notices_seen(session: Session = Depends(get_session)):
    notices.mark_seen(session)
    return notices.history(session)


@router.post("/stores/sync")
async def sync_stores(tasks: BackgroundTasks, session: Session = Depends(get_session)):
    new = await stores.sync_all(session)
    tasks.add_task(history.fill_lists_blocking)  # las listas de trofeos siguen solas después de responder
    return {"new": new, **new_store_games(session)}


@router.post("/stores/{store_game_id}/handled")
def handle_store_game(store_game_id: int, session: Session = Depends(get_session)):
    g = session.get(StoreGame, store_game_id)
    if not g:
        raise HTTPException(404, "No existe.")
    g.handled = True
    session.add(g)
    session.commit()
    return new_store_games(session)


def _playtime_out(g: StoreGame) -> dict:
    return {"id": g.id, "store": g.store, "name": g.name, "platform": g.platform, "hours": round((g.playtime_minutes or 0) / 60, 1)}


@router.get("/stores/proposals")
def store_proposals(session: Session = Depends(get_session)):
    """Juegos de tu colección sin horas que podrían ser uno de Steam o PlayStation, para que lo confirmes."""
    return [{"game": game_card(session, g, e), "store": _playtime_out(sg)} for g, e, sg in stores.proposals(session)]


@router.get("/games/{game_id}/store-options")
def store_options(game_id: int, session: Session = Depends(get_session)):
    """Los juegos de tus tiendas con horas y sin enlazar, primero los que más se parecen a este."""
    return [_playtime_out(sg) for sg in stores.options_for(session, _game_or_404(session, game_id).name)]


class StoreLink(BaseModel):
    game_id: int


def _game_or_404(session: Session, game_id: int) -> Game:
    game = session.get(Game, game_id)
    if not game:
        raise HTTPException(404, "No existe ese juego.")
    return game


def _store_game_or_404(session: Session, store_game_id: int) -> StoreGame:
    g = session.get(StoreGame, store_game_id)
    if not g:
        raise HTTPException(404, "No existe.")
    return g


@router.put("/stores/{store_game_id}/link")
def link_store_game(store_game_id: int, body: StoreLink, session: Session = Depends(get_session)):
    game = _game_or_404(session, body.game_id)
    stores.link(session, _store_game_or_404(session, store_game_id), game.id)
    session.commit()
    return game_detail(session, game)


@router.post("/stores/{store_game_id}/not-same", status_code=204)
def not_same_store_game(store_game_id: int, body: StoreLink, session: Session = Depends(get_session)):
    stores.mark_not_same(session, _store_game_or_404(session, store_game_id).id, body.game_id)
    session.commit()


@router.delete("/games/{game_id}/store-link")
def unlink_store_game(game_id: int, session: Session = Depends(get_session)):
    game = _game_or_404(session, game_id)
    stores.unlink(session, game_id)
    session.commit()
    return game_detail(session, game)


@router.get("/games/{game_id}/trophies")
async def game_trophies(game_id: int, session: Session = Depends(get_session)):
    """Trofeos y logros uno a uno, por sitio."""
    _game_or_404(session, game_id)
    return await history.lists_for(session, game_id)


@router.get("/trophies/{set_id}/items/{item_id}")
async def trophy_item(set_id: int, item_id: str, session: Session = Depends(get_session)):
    """Un logro de WoW o FF14 con su descripción, que se pide la primera vez."""
    ts = session.get(TrophySet, set_id)
    item = await mmo_trophies.item_detail(session, ts, item_id) if ts else None
    if not item:
        raise HTTPException(404, "No existe.")
    return item


@router.delete("/trophies/{set_id}/link")
def unlink_trophies(set_id: int, session: Session = Depends(get_session)):
    """«Estos trofeos no son de este juego»."""
    ts = session.get(TrophySet, set_id)
    if not ts or not ts.game_id:
        raise HTTPException(404, "No existe.")
    game = _game_or_404(session, ts.game_id)
    history.unlink_set(session, ts)
    session.commit()
    return game_detail(session, game)


@router.get("/trophies/summary")
def trophies_summary(session: Session = Depends(get_session)):
    return history.summary(session)


@router.get("/finish-dates")
def finish_dates(session: Session = Depends(get_session)):
    """Terminados de los que solo se sabe el año (o nada), con el día que sale de tus trofeos y tiendas."""
    return [
        {"game": game_card(session, g, e), "day": day, "why": why} for g, e, day, why in history.finish_proposals(session)
    ]


class FinishDates(BaseModel):
    accept: list[int] = []
    refuse: list[int] = []


@router.post("/finish-dates")
def set_finish_dates(body: FinishDates, session: Session = Depends(get_session)):
    """Pone las fechas propuestas de los juegos aceptados; los rechazados no se vuelven a proponer."""
    for g, e, day, _ in history.finish_proposals(session):
        if g.id in body.accept:
            e.completion_date = day
            session.add(e)
    for game_id in body.refuse:
        history.refuse_finish(session, game_id)
    session.commit()
    return finish_dates(session)


@router.get("/version")
async def app_version():
    """Última versión publicada en GitHub y la de la web que sirve este servidor."""
    return await version.current()


@router.get("/backdrop")
def backdrop(mode: str = "playing", session: Session = Depends(get_session)):
    """Imagen de fondo para la app: del juego que estás jugando o de uno de tu colección (cambia cada día)."""
    import random

    from ..models import LaneItem
    from ..today import active_games

    from ..serialize import game_art

    def art(g: Game | None) -> str | None:
        return game_art(g) if g else None

    if mode == "playing":
        ids = list(active_games(session))
        ids += [li.game_id for li in session.exec(select(LaneItem).where(LaneItem.done == False).order_by(LaneItem.position)).all()]  # noqa: E712
        for gid in ids:
            url = art(session.get(Game, gid))
            if url:
                g = session.get(Game, gid)
                return {"url": url, "game_id": gid, "name": g.name}
    rows = session.exec(select(Game).join(Entry, Entry.game_id == Game.id).where(Entry.in_collection == True)).all()  # noqa: E712
    rows = [g for g in rows if art(g)]
    if not rows:
        return {"url": None}
    g = random.Random(date.today().toordinal()).choice(sorted(rows, key=lambda x: x.id))
    return {"url": art(g), "game_id": g.id, "name": g.name}
