"""Conexión a la base de datos (SQLite por defecto)."""
from __future__ import annotations

import os
from collections.abc import Iterator

from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

from .config import get_settings

_engine = None


def get_engine():
    global _engine
    if _engine is None:
        url = get_settings().database_url
        if url.startswith("sqlite:///"):
            path = url.removeprefix("sqlite:///")
            if path and path != ":memory:":
                os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        _engine = make_engine(url)
    return _engine


def make_engine(url: str):
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, connect_args=connect_args)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _pragmas(dbapi_conn, _):  # pragma: no cover - trivial
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.close()

    return engine


def set_engine(engine) -> None:
    """Para las pruebas: usa otro motor."""
    global _engine
    _engine = engine


def init_db() -> None:
    from . import models  # noqa: F401  (registra las tablas)

    engine = get_engine()
    SQLModel.metadata.create_all(engine)
    _add_missing_columns(engine)
    from .catalog import link_bundle_parts, paused_from_tag

    with Session(engine) as session:
        link_bundle_parts(session)
        paused_from_tag(session)
        session.commit()
        from .integrations import remove_auto_wow_entry

        remove_auto_wow_entry(session)
        from .merge import merge_finished_duplicates

        merge_finished_duplicates(session)
        from .goal_history import apply_goal_dates

        apply_goal_dates(session)
        from .subgenre_guess import apply_auto_subgenres

        apply_auto_subgenres(session)
        from .relleno import dedupe_all_igdb_items

        dedupe_all_igdb_items(session)
        from .platforms import normalize_all

        normalize_all(session)
        from .levelcap import init_ff14_cap

        init_ff14_cap(session)
        from .plans import sync_steps_once

        sync_steps_once(session)
        from .relleno import migrate_fun_notes

        migrate_fun_notes(session)
        from .subgenre_guess import prune_subgenres

        prune_subgenres(session)
        from .metadata.hltb import retry_not_found

        retry_not_found(session)
        from .stores import fill_platforms_from_stores

        if fill_platforms_from_stores(session):
            session.commit()
        from .sagas import sync as sync_sagas

        sync_sagas(session)
        session.commit()
        from .pool import flatten_queues, has_queues

        if has_queues(session):
            from .backup import daily_snapshot

            daily_snapshot()  # antes de deshacer las colas, por si acaso
        if flatten_queues(session):
            session.commit()


def _add_missing_columns(engine) -> None:
    """Migración mínima: añade a SQLite las columnas nuevas (todas admiten nulos)."""
    if engine.dialect.name != "sqlite":
        return
    with engine.begin() as conn:
        for table in SQLModel.metadata.sorted_tables:
            existing = {row[1] for row in conn.exec_driver_sql(f'PRAGMA table_info("{table.name}")')}
            for column in table.columns:
                if column.name not in existing and column.nullable:
                    ddl = column.type.compile(dialect=engine.dialect)
                    conn.exec_driver_sql(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {ddl}')
                    if (table.name, column.name) == ("storegame", "seen_minutes"):
                        # Lo leído hasta ahora ya cuenta como visto: solo se propone lo que juegues desde aquí
                        conn.exec_driver_sql("UPDATE storegame SET seen_minutes = playtime_minutes")


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session
