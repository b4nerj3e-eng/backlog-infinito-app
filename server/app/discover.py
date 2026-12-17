"""Portada «Descubrir» del buscador: secciones de IGDB y de tu propia colección."""
from __future__ import annotations

import logging
import time
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from sqlmodel import Session, select

from .catalog import hidden_game_ids
from .metadata.igdb import SEARCH_FIELDS, image, parse_search_result
from .models import Entry, Game, Status

log = logging.getLogger(__name__)

CACHE_SECONDS = 6 * 3600
_cache: dict[str, tuple[float, list[dict]]] = {}

DISCOVER_FIELDS = SEARCH_FIELDS + ",artworks.image_id,screenshots.image_id,hypes,total_rating_count,summary"
# Juego principal, remake, remaster, expansión independiente (sin DLC, ports ni ediciones).
MAIN_TYPES = "game_type = (0,4,8,9,10)"


def _ts(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())


def _parse(raw: dict) -> dict:
    out = parse_search_result(raw)
    art = [a.get("image_id") for a in raw.get("artworks") or [] if a.get("image_id")]
    shots = [s.get("image_id") for s in raw.get("screenshots") or [] if s.get("image_id")]
    bg = art[0] if art else (shots[0] if shots else None)
    out["background_url"] = image(bg, "screenshot_big") if bg else None
    out["summary"] = raw.get("summary")
    out["hypes"] = raw.get("hypes")
    return out


async def _igdb_section(igdb, key: str, where: str, sort: str, limit: int = 20) -> list[dict]:
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_SECONDS:
        return hit[1]
    rows: list[dict] = []
    for extra in (f" & {MAIN_TYPES}", ""):  # si IGDB no acepta game_type, se prueba sin él
        try:
            body = f"fields {DISCOVER_FIELDS}; where {where}{extra}; sort {sort}; limit {int(limit)};"
            rows = [_parse(r) for r in await igdb.query("games", body)]
            break
        except Exception as e:  # noqa: BLE001
            log.warning("Descubrir %s: %s", key, e)
    if rows:
        _cache[key] = (time.monotonic(), rows)
    return rows


def _mark(session: Session, items: list[dict]) -> list[dict]:
    """Añade game_id / in_collection / wishlist a resultados de IGDB."""
    ids = [i["igdb_id"] for i in items if i.get("igdb_id")]
    games = {g.igdb_id: g for g in session.exec(select(Game).where(Game.igdb_id.in_(ids))).all()} if ids else {}
    out = []
    for i in items:
        g = games.get(i.get("igdb_id"))
        e = session.exec(select(Entry).where(Entry.game_id == g.id)).first() if g else None
        out.append(
            {
                **i,
                "game_id": g.id if g else None,
                "in_collection": bool(e and e.in_collection),
                "wishlist": bool(e and e.wishlist),
                "hltb_main": g.hltb_main if g else None,
            }
        )
    return out


def _card(game: Game, entry: Optional[Entry], **extra) -> dict:
    return {
        "igdb_id": game.igdb_id or -game.id,
        "name": game.name,
        "release_date": game.release_date,
        "cover_url": game.custom_cover_url or game.grid_url or game.cover_url,
        "background_url": game.background_url,
        "platforms": [],
        "rating": game.rating,
        "game_id": game.id,
        "in_collection": bool(entry and entry.in_collection),
        "wishlist": bool(entry and entry.wishlist),
        "hltb_main": game.hltb_main,
        **extra,
    }


def local_sections(session: Session, today: Optional[date] = None) -> list[dict]:
    today = today or date.today()
    hidden = hidden_game_ids(session)
    pairs = [
        (g, e)
        for e, g in session.exec(select(Entry, Game).where(Entry.game_id == Game.id)).all()
        if g.id not in hidden
    ]
    known_igdb = {g.igdb_id for g, e in pairs if g.igdb_id and (e.in_collection or e.wishlist)}
    sections: list[dict] = []

    # Ofertas de la wishlist
    deals = [
        (g, e)
        for g, e in pairs
        if e.wishlist and g.deal and (g.deal.get("cut") or 0) > 0
    ]
    deals.sort(key=lambda p: -(p[0].deal.get("cut") or 0))
    if deals:
        sections.append(
            {
                "key": "deals",
                "title": "Rebajas de tu wishlist",
                "subtitle": "Lo más rebajado ahora mismo",
                "style": "covers",
                "items": [
                    _card(
                        g,
                        e,
                        cut=g.deal.get("cut"),
                        price=g.deal.get("price"),
                        currency=g.deal.get("currency"),
                        at_low=g.deal.get("price") is not None
                        and g.deal.get("low") is not None
                        and g.deal["price"] <= g.deal["low"] + 0.001,
                    )
                    for g, e in deals[:20]
                ],
            }
        )

    # Wishlist que sale pronto
    soon = [(g, e) for g, e in pairs if e.wishlist and g.release_date and g.release_date >= today]
    soon.sort(key=lambda p: p[0].release_date)
    if soon:
        sections.append(
            {
                "key": "wishlist_soon",
                "title": "De tu wishlist, sale pronto",
                "subtitle": None,
                "style": "covers",
                "items": [_card(g, e) for g, e in soon[:20]],
            }
        )

    # «Porque te gustó X»: los mejor valorados con juegos parecidos que no tienes
    liked = [
        (g, e)
        for g, e in pairs
        if e.rating and e.rating >= 8 and g.similar and e.status in (Status.terminado, Status.completado, Status.jugando)
    ]
    liked.sort(key=lambda p: (-(p[1].rating or 0), -(p[1].completion_date or date.min).toordinal()))
    used: set[int] = set(known_igdb)
    for g, e in liked:
        items = []
        for s in g.similar or []:
            sid = s.get("igdb_id")
            if not sid or sid in used or not s.get("cover_url"):
                continue
            used.add(sid)
            items.append({"igdb_id": sid, "name": s.get("name"), "cover_url": s.get("cover_url"), "platforms": []})
        if len(items) >= 3:
            sections.append(
                {
                    "key": f"similar_{g.id}",
                    "title": f"Porque te gustó {g.name}",
                    "subtitle": f"Le diste un {e.rating}",
                    "style": "covers",
                    "items": _mark(session, items),
                }
            )
        if sum(1 for s in sections if s["key"].startswith("similar_")) >= 3:
            break
    return sections


async def discover(session: Session, igdb, today: Optional[date] = None) -> dict:
    today = today or date.today()
    sections: list[dict] = []
    if igdb is not None and igdb.configured:
        now = _ts(today)
        upcoming = await _igdb_section(
            igdb,
            f"upcoming:{today}",
            f"first_release_date > {now} & first_release_date < {_ts(today + timedelta(days=150))} & hypes > 3 & cover != null",
            "hypes desc",
        )
        recent = await _igdb_section(
            igdb,
            f"recent:{today}",
            f"first_release_date > {_ts(today - timedelta(days=75))} & first_release_date <= {now} & cover != null"
            " & total_rating_count > 2",
            "total_rating_count desc",
        )
        acclaimed = await _igdb_section(
            igdb,
            f"acclaimed:{today.year}",
            f"first_release_date >= {_ts(date(today.year - 1, 1, 1))} & first_release_date <= {now}"
            " & total_rating > 84 & total_rating_count > 15 & cover != null",
            "total_rating desc",
        )
        featured = [i for i in upcoming if i.get("background_url")][:6]
        if featured:
            sections.append({"key": "featured", "title": "Lo más esperado", "subtitle": None, "style": "hero", "items": _mark(session, featured)})
        if recent:
            sections.append({"key": "recent", "title": "Novedades", "subtitle": "Salidos en las últimas semanas", "style": "covers", "items": _mark(session, recent)})
        rest = [i for i in upcoming if i not in featured] or upcoming
        if rest:
            sections.append({"key": "upcoming", "title": "Próximos lanzamientos", "subtitle": None, "style": "dates", "items": _mark(session, rest)})
        local = local_sections(session, today)
        # Las ofertas primero si las hay; el resto de lo tuyo tras las novedades
        sections = [s for s in local if s["key"] == "deals"] + sections[:1] + sections[1:] + [s for s in local if s["key"] != "deals"]
        if acclaimed:
            sections.append({"key": "acclaimed", "title": "Lo mejor valorado del año", "subtitle": f"{today.year - 1}–{today.year}", "style": "covers", "items": _mark(session, acclaimed)})
    else:
        sections = local_sections(session, today)
    return {"igdb": bool(igdb is not None and igdb.configured), "sections": sections}
