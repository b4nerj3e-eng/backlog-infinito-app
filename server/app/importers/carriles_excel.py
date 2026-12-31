"""Importa el Excel de carriles (Backlog_Carriles).

Lee la hoja Carriles (colas por carril), la hoja Reserva + Wishlist
(subgénero, horas y prioridad sugeridas) y las horas al día de la hoja Resumen.
Los juegos se emparejan por nombre con los que ya trajo Infinite Backlog.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from typing import Any, Optional

from openpyxl import load_workbook
from sqlmodel import Session, select

from .. import app_settings
from ..catalog import (
    find_game,
    get_or_create_entry,
    get_or_create_game,
    get_or_create_subgenre,
    subgenre_from_label,
    touch,
)
from ..models import Copy, GameList, Lane, LaneItem, ListItem, Status

LANE_COLORS = ["#8EA6FF", "#F2A65A", "#5CC8A8", "#E98AB0", "#B79CFF", "#E3CF6A", "#7FD3E8", "#F28B82"]


@dataclass
class ExcelReport:
    lanes: int = 0
    lane_items: int = 0
    reserve_rows: int = 0
    new_games: list[str] = field(default_factory=list)
    hours_per_day: Optional[float] = None

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def _find_header(ws, required: tuple[str, ...], max_rows: int = 15) -> tuple[int, dict[str, int]]:
    for r, row in enumerate(ws.iter_rows(min_row=1, max_row=max_rows, values_only=True), start=1):
        cells = [str(c).strip() if c is not None else "" for c in row]
        if all(req in cells for req in required):
            return r, {name: idx for idx, name in enumerate(cells) if name}
    raise ValueError(f"No encuentro la cabecera {required} en la hoja {ws.title}.")


def _num(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None


def _resolve_game(session: Session, name: str, report: ExcelReport):
    game = find_game(session, name=name)
    if game is None:
        game = get_or_create_game(session, name=name)
        report.new_games.append(name)
    return game


def _set_play_platform(session: Session, entry_id: int, platform: Optional[str]) -> None:
    platform = (platform or "").strip()
    if not platform:
        return
    copies = session.exec(select(Copy).where(Copy.entry_id == entry_id)).all()
    principal = next((c for c in copies if c.kind == "principal"), None)
    if principal is None:
        session.add(Copy(entry_id=entry_id, platform=platform, play_platform=platform))
    elif (principal.platform or "") != platform:
        principal.play_platform = platform


def import_lanes(session: Session, wb, report: ExcelReport) -> None:
    if "Carriles" not in wb.sheetnames:
        raise ValueError("El Excel no tiene la hoja Carriles.")
    ws = wb["Carriles"]
    header_row, cols = _find_header(ws, ("Carril", "Juego"))

    def col(row, name):
        idx = cols.get(name)
        return row[idx] if idx is not None and idx < len(row) else None

    lanes: dict[str, Lane] = {}
    cleared: set[int] = set()
    for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
        code = str(col(row, "Carril") or "").strip()
        name = str(col(row, "Juego") or "").strip()
        if not code or not name:
            continue
        lane = lanes.get(code) or session.exec(select(Lane).where(Lane.code == code)).first()
        if lane is None:
            n = len(session.exec(select(Lane)).all())
            lane = Lane(code=code, position=n + 1, color=LANE_COLORS[n % len(LANE_COLORS)])
            session.add(lane)
            session.flush()
            report.lanes += 1
        lanes[code] = lane
        if lane.id not in cleared:
            for old in session.exec(select(LaneItem).where(LaneItem.lane_id == lane.id)).all():
                session.delete(old)
            cleared.add(lane.id)

        game = _resolve_game(session, name, report)
        entry = get_or_create_entry(session, game)
        entry.in_collection = True
        entry.wishlist = False
        if sub_label := str(col(row, "Subgénero") or "").strip():
            family, variant = subgenre_from_label(sub_label)
            entry.subgenre_id = get_or_create_subgenre(session, family, variant).id
        if (est := _num(col(row, "Est. total (h)"))) is not None and not entry.estimate_manual:
            entry.estimate_hours = est
        if (played := _num(col(row, "Ya jugado (h)"))) is not None:
            entry.hours_played = played
        done = str(col(row, "Hecho") or "").strip().lower() in ("sí", "si", "yes")
        if done and entry.status not in (Status.terminado, Status.completado):
            entry.status = Status.terminado
        _set_play_platform(session, entry.id, col(row, "Plataforma"))
        touch(entry)

        order = _num(col(row, "Orden"))
        session.add(
            LaneItem(
                lane_id=lane.id,
                game_id=game.id,
                position=int(order) if order is not None else 9999,
                done=done,
                notes=_clean_note(col(row, "Notas")),
            )
        )
        report.lane_items += 1

    # El primer pendiente de cada carril es lo que se está jugando.
    session.flush()
    for lane in lanes.values():
        items = session.exec(
            select(LaneItem).where(LaneItem.lane_id == lane.id).order_by(LaneItem.position, LaneItem.id)
        ).all()
        first = next((i for i in items if not i.done), None)
        if first:
            entry = get_or_create_entry(session, _game(session, first.game_id))
            if entry.status == Status.pendiente:
                entry.status = Status.jugando


def _game(session: Session, game_id: int):
    from ..models import Game

    return session.get(Game, game_id)


def _clean_note(value: Any) -> Optional[str]:
    text = str(value or "").strip()
    # El Excel rellena notas vacías con "C1|3" (carril|posición): no aporta nada.
    if not text or (len(text) <= 6 and "|" in text):
        return None
    return text


def import_reserve(session: Session, wb, report: ExcelReport) -> None:
    sheet = next((s for s in wb.sheetnames if s.lower().startswith("reserva")), None)
    if not sheet:
        return
    ws = wb[sheet]
    header_row, cols = _find_header(ws, ("Juego", "Origen"))

    def col(row, name):
        idx = cols.get(name)
        return row[idx] if idx is not None and idx < len(row) else None

    reserve = session.exec(select(GameList).where(GameList.role == "reserva")).first()
    for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
        name = str(col(row, "Juego") or "").strip()
        if not name:
            continue
        game = _resolve_game(session, name, report)
        entry = get_or_create_entry(session, game)
        origin = str(col(row, "Origen") or "").strip().lower()
        if "wishlist" in origin and not entry.in_collection:
            entry.wishlist = True
        if sub_label := str(col(row, "Subgénero") or "").strip():
            family, variant = subgenre_from_label(sub_label)
            entry.subgenre_id = get_or_create_subgenre(session, family, variant).id
        if (est := _num(col(row, "Est. (h)"))) is not None and entry.estimate_hours is None:
            entry.estimate_hours = est
        if prio := str(col(row, "Prioridad") or "").strip():
            entry.priority = prio
        if note := str(col(row, "Nota") or "").strip():
            entry.notes = entry.notes or note
        touch(entry)
        if "reserva" in origin:
            if reserve is None:
                reserve = GameList(name="Reserva", role="reserva")
                session.add(reserve)
                session.flush()
            exists = session.exec(
                select(ListItem).where(ListItem.list_id == reserve.id, ListItem.game_id == game.id)
            ).first()
            if not exists:
                n = len(session.exec(select(ListItem).where(ListItem.list_id == reserve.id)).all())
                session.add(ListItem(list_id=reserve.id, game_id=game.id, position=n + 1))
        report.reserve_rows += 1


def import_hours_per_day(session: Session, wb, report: ExcelReport) -> None:
    if "Resumen" not in wb.sheetnames:
        return
    for row in wb["Resumen"].iter_rows(min_row=1, max_row=10, values_only=True):
        cells = list(row or ())
        for i, cell in enumerate(cells):
            if isinstance(cell, str) and cell.strip().lower().startswith("horas de juego al d"):
                value = next((_num(c) for c in cells[i + 1 :] if _num(c)), None)
                if value:
                    app_settings.set_value(session, "hours_per_day", str(value))
                    report.hours_per_day = value
                return


def import_carriles_excel(session: Session, data: bytes) -> ExcelReport:
    wb = load_workbook(io.BytesIO(data), data_only=True, read_only=False)
    report = ExcelReport()
    import_hours_per_day(session, wb, report)
    import_lanes(session, wb, report)
    import_reserve(session, wb, report)
    session.flush()
    # En el Excel cada carril tiene su cola; aquí cada hueco lleva un juego y el resto va a la Reserva
    from ..pool import flatten_queues

    flatten_queues(session)
    session.commit()
    return report
