"""Tareas de fondo para rellenar metadatos sin bloquear la app."""
from __future__ import annotations

import asyncio
import logging
from typing import Optional

from sqlmodel import Session, select

from ..db import get_engine
from ..models import Game, utcnow
from .service import MetadataService

log = logging.getLogger(__name__)

# Cada cuánto se revisan solos los juegos sin datos o con datos caducados.
AUTO_INTERVAL_SECONDS = 6 * 3600
# Tiempo máximo por juego, para que una web colgada no pare la cola.
PER_GAME_TIMEOUT = 90

_service: Optional[MetadataService] = None
_lock = asyncio.Lock()
status: dict = {
    "running": False,
    "done": 0,
    "total": 0,
    "failed": 0,
    "current": None,
    "last_error": None,
    "last_run": None,
}


def get_service() -> MetadataService:
    global _service
    if _service is None:
        _service = MetadataService()
    return _service


def set_service(service: Optional[MetadataService]) -> None:
    """Para las pruebas."""
    global _service
    _service = service


async def enrich_in_background(game_ids: Optional[list[int]] = None, force: bool = False) -> None:
    """Rellena los juegos indicados, o todos los que lo necesiten. Un fallo en un juego no para los demás."""
    async with _lock:
        status.update(running=True, done=0, total=0, failed=0, current=None, last_error=None)
        try:
            with Session(get_engine()) as session:
                service = get_service()
                if game_ids:
                    ids = list(game_ids)
                elif force:
                    ids = list(session.exec(select(Game.id).order_by(Game.id)).all())
                else:
                    ids = [g.id for g in session.exec(select(Game).order_by(Game.id)).all() if service.needs_refresh(g)]
                status["total"] = len(ids)
                for gid in ids:
                    game = session.get(Game, gid)
                    if game is None:
                        continue
                    status["current"] = game.name
                    try:
                        await asyncio.wait_for(service.enrich(session, game, force=force), PER_GAME_TIMEOUT)
                    except Exception as exc:  # que un juego raro no tumbe la cola
                        session.rollback()
                        status["failed"] += 1
                        status["last_error"] = f"{game.name}: {exc or type(exc).__name__}"
                        log.warning("No pude actualizar %s: %r", game.name, exc)
                    status["done"] += 1
                # Con las series al día se montan las sagas
                from .. import sagas

                await service.fill_collections(session)
                sagas.sync(session)
                session.commit()
                # Los terminados sin subgénero lo toman de IGDB ahora que tienen datos.
                from ..subgenre_guess import apply_auto_subgenres

                apply_auto_subgenres(session, "finished")
        except Exception as exc:
            log.exception("Fallo rellenando metadatos")
            status["last_error"] = str(exc)
        finally:
            status.update(running=False, current=None, last_run=utcnow().isoformat())
            if status["total"]:
                log.info("Metadatos: %s juegos revisados, %s con fallos", status["done"], status["failed"])


def _sync_stores_and_mmos() -> None:
    """En un hilo con su propio bucle, para no bloquear la API mientras dura."""
    from .. import integrations, stores

    async def run():
        try:
            with Session(get_engine()) as session:
                await stores.sync_all(session)
        except Exception:  # pragma: no cover
            log.exception("Fallo revisando Steam/PSN")
        try:
            with Session(get_engine()) as session:
                await integrations.sync_all(session)
        except Exception:  # pragma: no cover
            log.exception("Fallo sincronizando MMOs")
        try:
            from .. import deals, notices

            with Session(get_engine()) as session:
                await deals.refresh_deals(session)
                notices.collect(session)
        except Exception:  # pragma: no cover
            log.exception("Fallo apuntando los avisos")

    asyncio.run(run())


async def auto_refresh_loop(first_delay: float = 20) -> None:
    """Al arrancar y después cada pocas horas, rellena lo que falte."""
    await asyncio.sleep(first_delay)
    while True:
        try:
            await enrich_in_background()
        except Exception:  # pragma: no cover
            log.exception("Fallo en el refresco automático")
        try:
            with Session(get_engine()) as session:
                from .. import app_settings
                from ..models import utcnow

                app_settings.set_value(session, "auto_sync_at", utcnow().isoformat())
                session.commit()
            await asyncio.to_thread(_sync_stores_and_mmos)
            from .. import history

            await asyncio.to_thread(history.fill_lists_blocking)
        except Exception:  # pragma: no cover
            log.exception("Fallo sincronizando Steam/PSN o MMOs")
        await asyncio.sleep(AUTO_INTERVAL_SECONDS)
