"""Lista de juegos terminados (CSV de Notion u hoja parecida): Juego, Año, Género, Plataforma.

Cada fila marca el juego como terminado ese año (el 31 de diciembre, porque solo hay año) y lo añade a la
colección si no estaba. No toca los que ya tienes como terminados o completados con su fecha.
El género y el resto de datos los rellena IGDB después, como con cualquier juego nuevo.
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date

from sqlmodel import Session, select

from ..catalog import find_game, get_or_create_entry, get_or_create_game, touch
from ..models import Copy, Status

_PLATFORMS = {
    "steamdeck": ("PC", "Steam Deck"),
    "pc": ("PC", None),
    "playstation": ("PlayStation", None),
    "playstation 4": ("PS4", None),
    "playstation 5": ("PS5", None),
    "nintendo switch": ("Switch", None),
    "nintendo switch 2": ("Switch 2", None),
}


@dataclass
class TerminadosReport:
    games: int = 0
    created: int = 0
    skipped: int = 0
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def _text(data: bytes) -> str:
    """Acepta el CSV o el .zip que exporta Notion (con el CSV dentro)."""
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            name = next((n for n in z.namelist() if n.lower().endswith(".csv")), None)
            if not name:
                raise ValueError("El .zip no trae ningún CSV.")
            data = z.read(name)
    return data.decode("utf-8-sig", errors="replace")


def _col(row: dict, *names: str) -> str:
    for key, value in row.items():
        k = (key or "").strip().lower()
        if any(k == n or k.startswith(n) for n in names):
            return (value or "").strip()
    return ""


def import_terminados(session: Session, data: bytes) -> TerminadosReport:
    report = TerminadosReport()
    rows = list(csv.DictReader(io.StringIO(_text(data))))
    if rows and not _col(rows[0], "juego", "nombre", "name", "título", "titulo"):
        raise ValueError("No encuentro la columna «Juego».")
    for row in rows:
        name = _col(row, "juego", "nombre", "name", "título", "titulo")
        if not name:
            continue
        year_txt = _col(row, "año", "ano", "year")
        m = re.search(r"(19|20)\d\d", year_txt)
        year = int(m.group(0)) if m else None
        from ..merge import find_undated_twin

        twin = find_undated_twin(session, name) if find_game(session, name=name) is None else None
        created = twin is None and find_game(session, name=name) is None
        game = twin[0] if twin else get_or_create_game(session, name=name)
        entry = get_or_create_entry(session, game)
        report.games += 1
        report.created += 1 if created else 0
        if entry.status in (Status.terminado, Status.completado) and entry.completion_date:
            report.skipped += 1
            continue
        entry.status = Status.terminado
        entry.in_collection = True
        entry.wishlist = False
        if year:
            entry.completion_date = date(year, 12, 31)
        else:
            report.warnings.append(f"{name}: sin año")
        touch(entry)
        session.add(entry)
        session.flush()
        platform = _col(row, "plataforma", "platform")
        if platform:
            has_copy = session.exec(select(Copy).where(Copy.entry_id == entry.id)).first()
            if not has_copy:
                plat, play = _PLATFORMS.get(platform.lower(), (platform, None))
                session.add(Copy(entry_id=entry.id, platform=plat, play_platform=play))
    session.commit()
    return report
