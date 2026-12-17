"""Ofertas de la wishlist con IsThereAnyDeal."""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Optional

from sqlmodel import Session, select

from .config import get_settings
from .metadata.itad import ITADClient
from .models import Entry, Game, utcnow

log = logging.getLogger(__name__)
FRESH = timedelta(hours=12)

_client: Optional[ITADClient] = None


def get_client() -> ITADClient:
    global _client
    if _client is None:
        s = get_settings()
        _client = ITADClient(s.itad_api_key, s.itad_country)
    return _client


def set_client(client: Optional[ITADClient]) -> None:
    global _client
    _client = client


def _fresh(game: Game) -> bool:
    when = game.deal_fetched_at
    if when is None:
        return False
    if when.tzinfo is None:
        from datetime import timezone

        when = when.replace(tzinfo=timezone.utc)
    return utcnow() - when < FRESH


async def refresh_deals(session: Session, force: bool = False) -> list[Game]:
    """Actualiza los precios de la wishlist (como mucho cada 12 h salvo force)."""
    client = get_client()
    games = [
        session.get(Game, e.game_id) for e in session.exec(select(Entry).where(Entry.wishlist == True)).all()  # noqa: E712
    ]
    games = [g for g in games if g]
    if not client.configured:
        return games
    stale = [g for g in games if force or not _fresh(g)]
    for g in stale:
        if not g.itad_id:
            try:
                found = await client.lookup(g.name)
            except Exception as exc:
                log.warning("ITAD no encontró %s: %r", g.name, exc)
                found = None
            if found:
                g.itad_id, g.itad_slug = found["id"], found.get("slug")
    ids = [g.itad_id for g in stale if g.itad_id]
    prices = {}
    for i in range(0, len(ids), 100):
        try:
            prices.update(await client.prices(ids[i : i + 100]))
        except Exception as exc:
            log.warning("ITAD falló al pedir precios: %r", exc)
    for g in stale:
        if g.itad_id in prices:
            g.deal = prices[g.itad_id]
        g.deal_fetched_at = utcnow()
        session.add(g)
    session.commit()
    return games


def deal_out(game: Game) -> Optional[dict]:
    if not game.deal:
        return None
    d = dict(game.deal)
    d["at_low"] = d.get("price") is not None and d.get("low") is not None and d["price"] <= d["low"] + 0.001
    d["itad_url"] = f"https://isthereanydeal.com/game/{game.itad_slug}/info/" if game.itad_slug else None
    return d
