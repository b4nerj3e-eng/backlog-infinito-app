"""Copias de seguridad: copia diaria del SQLite y exportar/restaurar en JSON."""
from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlmodel import Session, SQLModel, delete, select

from . import models
from .config import get_settings
from .db import get_engine

log = logging.getLogger(__name__)
FORMAT = "backlog-infinito"
VERSION = 1


def _models() -> list[type[SQLModel]]:
    """Modelos con tabla, en orden de dependencias (padres primero)."""
    by_table = {
        cls.__tablename__: cls
        for cls in vars(models).values()
        if isinstance(cls, type) and issubclass(cls, SQLModel) and getattr(cls, "__table__", None) is not None
    }
    return [by_table[t.name] for t in SQLModel.metadata.sorted_tables if t.name in by_table]


def _plain(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if hasattr(value, "value"):  # Enum
        return value.value
    return value


def export_all(session: Session) -> dict:
    tables = {}
    for model in _models():
        rows = session.exec(select(model)).all()
        tables[model.__tablename__] = [{k: _plain(v) for k, v in row.model_dump().items()} for row in rows]
    return {"format": FORMAT, "version": VERSION, "exported_at": datetime.now().isoformat(timespec="seconds"), "tables": tables}


def restore_all(session: Session, data: dict) -> dict:
    """Sustituye todo por el contenido de la copia. Devuelve cuántas filas hay de cada tabla."""
    if data.get("format") != FORMAT or not isinstance(data.get("tables"), dict):
        raise ValueError("Ese fichero no es una copia de Backlog Infinito.")
    ordered = _models()
    counts = {}
    try:
        for model in reversed(ordered):
            session.exec(delete(model))
        for model in ordered:
            rows = data["tables"].get(model.__tablename__, [])
            for row in rows:
                session.add(model.model_validate(row))
            session.flush()
            counts[model.__tablename__] = len(rows)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return counts


def _db_path() -> Path | None:
    url = get_settings().database_url
    if not url.startswith("sqlite:///"):
        return None
    path = url.removeprefix("sqlite:///")
    return Path(path) if path and path != ":memory:" else None


def backups_dir() -> Path:
    return Path(get_settings().data_dir) / "backups"


def list_backups() -> list[dict]:
    folder = backups_dir()
    if not folder.exists():
        return []
    files = sorted(folder.glob("backlog-*.db"), reverse=True)
    return [{"name": f.name, "size": f.stat().st_size, "date": f.stem.removeprefix("backlog-")} for f in files]


def daily_snapshot(today: date | None = None) -> Path | None:
    """Copia el SQLite a data/backups/backlog-AAAA-MM-DD.db (una por día) y borra las viejas."""
    src = _db_path()
    if src is None or not src.exists():
        return None
    today = today or date.today()
    folder = backups_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"backlog-{today.isoformat()}.db"
    if not target.exists():
        with sqlite3.connect(src) as s, sqlite3.connect(target) as d:
            s.backup(d)
        log.info("Copia de seguridad creada: %s", target.name)
    keep = get_settings().backups_to_keep
    for old in sorted(folder.glob("backlog-*.db"), reverse=True)[keep:]:
        old.unlink(missing_ok=True)
    return target


async def daily_loop() -> None:
    await asyncio.sleep(60)
    while True:
        try:
            await asyncio.to_thread(daily_snapshot)
        except Exception:  # pragma: no cover
            log.exception("No se pudo hacer la copia de seguridad")
        now = datetime.now()
        tomorrow = datetime.combine(now.date() + timedelta(days=1), datetime.min.time()) + timedelta(hours=4)
        await asyncio.sleep((tomorrow - now).total_seconds())


def dumps(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, indent=1).encode()
