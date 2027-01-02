"""Punto de entrada: uvicorn app.main:app"""
from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress

from fastapi import Depends, FastAPI

from . import __doc__ as description
from .auth import require_token
from .db import init_db
from .metadata import jobs
from . import backup, web
from .routers import extras, games, imports, lanes, meta, relleno, sagas, sessions

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    tasks = []
    if os.environ.get("BI_AUTO_REFRESH", "true").lower() not in ("0", "false", "no"):
        tasks.append(asyncio.create_task(jobs.auto_refresh_loop()))
        tasks.append(asyncio.create_task(backup.daily_loop()))
    yield
    for task in tasks:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Backlog Infinito", version="0.1.0", description=description, lifespan=lifespan)


@app.get("/health", tags=["salud"])
def health():
    return {"ok": True}


for module in (games, lanes, meta, imports, extras, relleno, sagas, sessions):
    app.include_router(module.router, dependencies=[Depends(require_token)])


# La web (pública: la propia app pide el token) y el proxy de imágenes que usa.
app.include_router(web.router)
web.mount_web(app)
