"""Importa los CSV que exporta Infinite Backlog.

- GameCollection: una fila por copia (incluye DLC y juegos incluidos en packs).
- Wishlist: una fila por juego.
- Lists: una fila por juego y lista.

Todo trae IGDB ID, así que los juegos se emparejan por él. Importar dos veces
no duplica nada: actualiza lo que ya existe.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Optional

from sqlmodel import Session, select

from ..catalog import (
    TAG_SUBGENRES,
    get_or_create_entry,
    get_or_create_game,
    get_or_create_subgenre,
    touch,
)
from ..models import Copy, Entry, GameList, ListItem, Status

LIST_ROLES = {
    "reserva": "reserva",
    "relleno": "relleno",
    "abandonados": "abandonados",
}


@dataclass
class ImportReport:
    games: int = 0
    copies: int = 0
    wishlist: int = 0
    lists: int = 0
    list_items: int = 0
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def _rows(data: bytes | str) -> list[dict]:
    text = data.decode("utf-8-sig") if isinstance(data, bytes) else data.lstrip("﻿")
    return list(csv.DictReader(io.StringIO(text)))


def _int(value: str | None) -> Optional[int]:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def _date(value: str | None) -> Optional[date]:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _datetime(value: str | None) -> Optional[datetime]:
    value = (value or "").strip()
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _tags(value: str | None) -> list[str]:
    return [t.strip() for t in (value or "").split(";") if t.strip()]


def _yes(value: str | None) -> bool:
    return (value or "").strip().lower() in ("yes", "true", "1", "sí", "si")


def _status(status: str, completion: str) -> Status:
    completion = (completion or "").strip().lower()
    if completion == "completed":
        return Status.completado
    if completion == "beaten":
        return Status.terminado
    if completion == "dropped":
        return Status.abandonado
    if (status or "").strip().lower() == "playing":
        return Status.jugando
    return Status.pendiente


def _merge_tags(entry: Entry, tags: list[str]) -> None:
    merged = list(entry.tags or [])
    for t in tags:
        if t not in merged:
            merged.append(t)
    entry.tags = merged


def _subgenre_from_tags(session: Session, entry: Entry, tags: list[str]) -> None:
    if entry.subgenre_id:
        return
    for t in tags:
        if t in TAG_SUBGENRES:
            family, variant = TAG_SUBGENRES[t]
            entry.subgenre_id = get_or_create_subgenre(session, family, variant).id
            return


def import_collection(session: Session, data: bytes | str, report: ImportReport) -> None:
    seen_entries: set[int] = set()
    parent = None
    for row in _rows(data):
        igdb_id = _int(row.get("IGDB ID"))
        name = (row.get("Game name") or "").strip()
        if not name:
            continue
        game = get_or_create_game(session, name=name, igdb_id=igdb_id, release_date=_date(row.get("Game release date")))
        entry = get_or_create_entry(session, game)
        kind_raw = (row.get("Type") or "").strip().lower()
        kind = "dlc" if kind_raw.startswith("dlc") else "bundled" if kind_raw.startswith("bundled") else "principal"
        if kind == "principal":
            parent = game
        elif parent is not None and parent.id != game.id:
            game.part_of_id = parent.id

        if entry.id not in seen_entries:
            report.games += 1
            seen_entries.add(entry.id)
            # Las copias se rehacen desde el CSV en cada importación.
            for old in session.exec(select(Copy).where(Copy.entry_id == entry.id)).all():
                session.delete(old)

        entry.in_collection = True
        entry.wishlist = False
        st = _status(row.get("Status", ""), row.get("Completion", ""))
        if st == Status.abandonado and "Pausa" in _tags(row.get("Tags")):
            st = Status.pausado  # "Dropped" + etiqueta Pausa = en pausa
        if st != Status.pendiente or entry.status == Status.pendiente:
            entry.status = st
        minutes = _int(row.get("Playtime")) or 0
        entry.hours_played = max(entry.hours_played or 0.0, round(minutes / 60, 1))
        if (cd := _date(row.get("Completion date"))) is not None:
            entry.completion_date = cd
        tags = _tags(row.get("Tags"))
        _merge_tags(entry, tags)
        _subgenre_from_tags(session, entry, tags)
        if note := (row.get("Collection notes") or "").strip():
            entry.notes = note
        if added := _datetime(row.get("Date added")):
            entry.added_at = added
        touch(entry)

        if row.get("Platform") or kind != "principal":
            session.add(
                Copy(
                    entry_id=entry.id,
                    platform=(row.get("Platform") or "").strip() or None,
                    format={"digital": "Digital", "physical": "Físico"}.get(
                        (row.get("Format") or "").strip().lower(), (row.get("Format") or "").strip() or None
                    ),
                    service=(row.get("Digital service") or "").strip() or None,
                    kind=kind,
                    edition=(row.get("Game Edition name") or "").strip() or None,
                )
            )
            report.copies += 1


def import_wishlist(session: Session, data: bytes | str, report: ImportReport) -> None:
    for row in _rows(data):
        name = (row.get("Game name") or "").strip()
        if not name:
            continue
        game = get_or_create_game(
            session, name=name, igdb_id=_int(row.get("IGDB ID")), release_date=_date(row.get("Game release date"))
        )
        entry = get_or_create_entry(session, game)
        if not entry.in_collection:
            entry.wishlist = True
        entry.favourite = _yes(row.get("Favourite"))
        entry.preorder = _yes(row.get("Pre-order"))
        tags = _tags(row.get("Tags"))
        _merge_tags(entry, tags)
        _subgenre_from_tags(session, entry, tags)
        if added := _datetime(row.get("Date added")):
            entry.added_at = added
        touch(entry)
        report.wishlist += 1


def _list_role(title: str) -> Optional[str]:
    low = title.lower()
    if low.startswith("reserva"):
        return "reserva"
    if low.startswith("relleno"):
        return "relleno"
    if "abandonad" in low:
        return "abandonados"
    return None


def import_lists(session: Session, data: bytes | str, report: ImportReport) -> None:
    positions: dict[int, int] = {}
    cleared: set[int] = set()
    for row in _rows(data):
        title = (row.get("List title") or "").strip()
        name = (row.get("Game name") or "").strip()
        if not title or not name:
            continue
        gl = session.exec(select(GameList).where(GameList.name == title)).first()
        if gl is None:
            gl = GameList(name=title, role=_list_role(title), external_id=(row.get("List ID") or "").strip() or None)
            session.add(gl)
            session.flush()
            report.lists += 1
        if gl.id not in cleared:
            for old in session.exec(select(ListItem).where(ListItem.list_id == gl.id)).all():
                session.delete(old)
            cleared.add(gl.id)
        game = get_or_create_game(
            session, name=name, igdb_id=_int(row.get("IGDB ID")), release_date=_date(row.get("Game release date"))
        )
        positions[gl.id] = positions.get(gl.id, 0) + 1
        session.add(
            ListItem(list_id=gl.id, game_id=game.id, position=positions[gl.id], notes=(row.get("Notes") or "").strip() or None)
        )
        report.list_items += 1


def import_infinite_backlog(
    session: Session,
    *,
    collection: bytes | str | None = None,
    wishlist: bytes | str | None = None,
    lists: bytes | str | None = None,
) -> ImportReport:
    report = ImportReport()
    if collection:
        import_collection(session, collection, report)
    if wishlist:
        import_wishlist(session, wishlist, report)
    if lists:
        import_lists(session, lists, report)
    session.commit()
    return report
