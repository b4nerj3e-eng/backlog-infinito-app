"""Rellena y refresca los datos públicos de cada juego (IGDB, HLTB, SteamGridDB)."""
from __future__ import annotations

import logging
from datetime import timedelta
from typing import Optional

import httpx
from sqlmodel import Session, select

from ..config import get_settings
from ..models import Game, utcnow
from . import hltb
from .igdb import IGDBClient
from .steamgriddb import SteamGridDBClient

log = logging.getLogger(__name__)

IGDB_FIELDS = (
    "summary",
    "storyline",
    "rating",
    "cover_url",
    "background_url",
    "screenshots",
    "videos",
    "genres",
    "themes",
    "platforms",
    "developers",
    "similar",
    "collections",
)


class MetadataService:
    def __init__(
        self,
        igdb: Optional[IGDBClient] = None,
        sgdb: Optional[SteamGridDBClient] = None,
        hltb_lookup=hltb.lookup,
        hltb_enabled: Optional[bool] = None,
    ):
        settings = get_settings()
        self.igdb = igdb or IGDBClient(settings.igdb_client_id, settings.igdb_client_secret)
        self.sgdb = sgdb or SteamGridDBClient(settings.steamgriddb_key)
        self.hltb_lookup = hltb_lookup
        self.hltb_enabled = settings.hltb_enabled if hltb_enabled is None else hltb_enabled
        self.ttl = timedelta(days=settings.metadata_ttl_days)

    def _stale(self, when) -> bool:
        if when is None:
            return True
        if when.tzinfo is None:
            from datetime import timezone

            when = when.replace(tzinfo=timezone.utc)
        return utcnow() - when > self.ttl

    async def enrich(self, session: Session, game: Game, force: bool = False) -> Game:
        year = game.release_date.year if game.release_date else None

        if self.igdb.configured and (force or self._stale(game.igdb_fetched_at)):
            try:
                if not game.igdb_id:
                    match = await self.igdb.best_match(game.name, year)
                    if match and not session.exec(select(Game).where(Game.igdb_id == match["igdb_id"])).first():
                        game.igdb_id = match["igdb_id"]
                if game.igdb_id:
                    data = await self.igdb.game(game.igdb_id)
                    if data:
                        for key in IGDB_FIELDS:
                            setattr(game, key, data[key])
                        game.release_date = game.release_date or data["release_date"]
                        year = game.release_date.year if game.release_date else year
                game.igdb_fetched_at = utcnow()
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                log.warning("IGDB falló para %s: %r", game.name, exc)

        if force or self._stale(game.hltb_fetched_at):
            answered = True
            try:
                times = await self.hltb_lookup(game.name, year) if self.hltb_enabled else None
            except hltb.HltbUnavailable as exc:
                log.warning("HLTB no contesta: %s", exc)
                times, answered = None, False
            if times and (times.get("main") or times.get("extra")):
                game.hltb_id = times.get("hltb_id")
                game.hltb_main, game.hltb_extra, game.hltb_complete = times["main"], times["extra"], times["complete"]
                game.hltb_source = "hltb"
            elif game.hltb_source != "hltb" and self.igdb.configured and game.igdb_id:
                try:
                    ttb = await self.igdb.time_to_beat(game.igdb_id)
                except Exception:
                    ttb = None
                if ttb:
                    game.hltb_main, game.hltb_extra, game.hltb_complete = ttb["main"], ttb["extra"], ttb["complete"]
                    game.hltb_source = "igdb"
            if answered:  # si no, se reintenta en la próxima revisión
                game.hltb_fetched_at = utcnow()

        if self.sgdb.configured and (force or self._stale(game.sgdb_fetched_at)):
            try:
                art = await self.sgdb.art(game.name, game.igdb_id)
                game.grid_url = art.get("grid_url") or game.grid_url
                game.hero_url = art.get("hero_url") or game.hero_url
            except Exception as exc:
                log.warning("SteamGridDB falló para %s: %r", game.name, exc)
            game.sgdb_fetched_at = utcnow()

        session.add(game)
        session.commit()
        session.refresh(game)
        return game

    async def fill_collections(self, session: Session) -> None:
        """Las series de los juegos que se guardaron antes de que la app las pidiera, todas de una vez."""
        if not self.igdb.configured:
            return
        games = [g for g in session.exec(select(Game).where(Game.igdb_id.is_not(None))).all() if g.collections is None]
        if not games:
            return
        try:
            found = await self.igdb.collections([g.igdb_id for g in games])
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            log.warning("IGDB no dio las sagas: %r", exc)
            return
        for g in games:
            g.collections = found.get(g.igdb_id, [])
            session.add(g)
        session.commit()

    def needs_refresh(self, game: Game) -> bool:
        return bool(
            (self.igdb.configured and self._stale(game.igdb_fetched_at))
            or (self.hltb_enabled and self._stale(game.hltb_fetched_at))
            or (self.sgdb.configured and self._stale(game.sgdb_fetched_at))
        )

    async def enrich_missing(self, session: Session, limit: Optional[int] = None) -> int:
        """Rellena los juegos sin datos o con datos caducados. Devuelve cuántos tocó."""
        games = session.exec(select(Game).order_by(Game.id)).all()
        count = 0
        for game in games:
            if not self.needs_refresh(game):
                continue
            try:
                await self.enrich(session, game)
            except Exception as exc:  # un juego raro no para el resto
                session.rollback()
                log.warning("No pude actualizar %s: %r", game.name, exc)
            count += 1
            if limit and count >= limit:
                break
        return count

    async def aclose(self) -> None:
        await self.igdb.aclose()
        await self.sgdb.aclose()
