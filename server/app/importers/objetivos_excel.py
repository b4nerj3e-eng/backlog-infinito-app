"""Importa el Excel de objetivos: checklists de MMO y gachas, objetivos por mes y rotación semanal.

Colores de las celdas: verde = hecho, amarillo = en curso, rojo = descartado.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional

from openpyxl import load_workbook
from sqlmodel import Session, delete, select

from .. import app_settings
from ..catalog import find_game, get_or_create_game
from ..models import Game, Goal, Tracker, TrackerItem
from ..relleno import set_current_week

COLORS = {"C6EFCE": "hecho", "FFEB9C": "en_curso", "FFC7CE": "descartado"}

# Hoja -> (juego, tipo, columnas por cabecera). Las columnas se buscan por el texto de la cabecera.
CHECKLISTS: dict[str, tuple[str, dict[str, str]]] = {
    "GW2": ("Guild Wars 2", {"name": "Expansión", "note": "Observaciones"}),
    "TESO": ("The Elder Scrolls Online", {"name": "Expansión", "note": "Por qu"}),
    "SWTOR": ("Star Wars: The Old Republic", {"section": "Capítulo", "name": "Planeta", "note": "Notas"}),
    "Warframe": ("Warframe", {"name": "Aventura", "section": "Capítulo"}),
    "AOE2": ("Age of Empires II: Definitive Edition", {"name": "Campaña", "section": "Expansion"}),
    "Lost Ark": ("Lost Ark", {"name": "Campaña", "note": "LVL"}),
    "LOTRO": ("The Lord of the Rings Online", {"section": "Volumen", "chapter": "Capítulo", "name": "Libro", "note": "Nivel"}),
    "GW1": ("Guild Wars Trilogy", {"section": "Expansión", "name": "Zonas"}),
    "Dune": ("Dune: Awakening", {"name": "Campaña"}),
    "Neverwinter": ("Neverwinter", {"name": "Campaña"}),
    "BDO": ("Black Desert", {"name": "Campaña"}),
}

# Abreviaturas que usas en las hojas de objetivos.
ALIASES = {
    "wow": "World of Warcraft: Forever",
    "ff14": "Final Fantasy XIV Online",
    "teso": "The Elder Scrolls Online",
    "gw2": "Guild Wars 2",
    "gw1": "Guild Wars Trilogy",
    "hsr": "Honkai: Star Rail",
    "swtor": "Star Wars: The Old Republic",
    "lotro": "The Lord of the Rings Online",
    "bdo": "Black Desert",
    "pso2": "Phantasy Star Online 2",
    "aoe2": "Age of Empires II: Definitive Edition",
    "dune": "Dune: Awakening",
    "conan": "Conan Exiles",
}

MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
SKIP_GOALS = {"n/a", "relleno", "ver objetivos mmo", "lista objetivos mmo", "-"}
CATEGORY_NAMES = {"vaciar backlog": "Backlog", "con ganas de jugarlo": "Con ganas", "backlog": "Backlog", "relleno": "Relleno"}


@dataclass
class ObjetivosReport:
    trackers: dict[str, int] = field(default_factory=dict)
    goals: int = 0
    rotation_weeks: int = 0
    daily: list[str] = field(default_factory=list)
    new_games: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _color(cell) -> Optional[str]:
    try:
        if not cell.fill or not cell.fill.fill_type:
            return None
        fg = cell.fill.fgColor
        if fg.type != "rgb" or not isinstance(fg.rgb, str):
            return None
        return COLORS.get(fg.rgb[-6:].upper())
    except AttributeError:
        return None


def _game(session: Session, name: str, report: ObjetivosReport) -> Game:
    name = ALIASES.get(name.strip().lower(), name.strip())
    game = find_game(session, name=name)
    if game is None:
        game = get_or_create_game(session, name=name)
        report.new_games.append(name)
    return game


def _fresh_tracker(session: Session, game: Game, kind: str, title: Optional[str] = None) -> Tracker:
    """El seguimiento del juego, vacío (al reimportar se rehace)."""
    tracker = session.exec(select(Tracker).where(Tracker.game_id == game.id)).first()
    if tracker is None:
        last = session.exec(select(Tracker).order_by(Tracker.position.desc())).first()
        tracker = Tracker(game_id=game.id, position=(last.position + 1) if last else 0)
    tracker.kind = kind
    tracker.title = title
    session.add(tracker)
    session.flush()
    session.exec(delete(TrackerItem).where(TrackerItem.tracker_id == tracker.id))
    return tracker


def _find_header(ws, labels: dict[str, str]) -> tuple[int, dict[str, int]]:
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 15)):
        cols: dict[str, int] = {}
        for cell in row:
            text = _text(cell.value).lower()
            if not text:
                continue
            for key, label in labels.items():
                if key not in cols and text.startswith(label.lower()):
                    cols[key] = cell.column - 1
        if "name" in cols:
            return row[0].row, cols
    raise ValueError("sin cabecera")


def _import_checklist(session: Session, ws, game_name: str, labels: dict[str, str], report: ObjetivosReport) -> None:
    header, cols = _find_header(ws, labels)
    game = _game(session, game_name, report)
    tracker = _fresh_tracker(session, game, "checklist")
    section = chapter = None
    pos = 0
    for row in ws.iter_rows(min_row=header + 1):
        def cell(key):
            idx = cols.get(key)
            return row[idx] if idx is not None and idx < len(row) else None

        name_cell, section_cell, chapter_cell, note_cell = cell("name"), cell("section"), cell("chapter"), cell("note")
        name = _text(name_cell.value) if name_cell else ""
        new_section = _text(section_cell.value) if section_cell else ""
        new_chapter = _text(chapter_cell.value) if chapter_cell else ""
        if new_section:
            section = new_section
        if new_chapter:
            chapter = new_chapter
        if not name and new_section and "zonas" in labels.get("name", "").lower():
            name, section = new_section, None  # expansión sin zonas detalladas (GW1)
        if not name:
            continue
        if section and section.isdigit():
            section = f"Capítulo {section}"
        if "chapter" in cols:  # LOTRO: libro dentro de capítulo
            name = f"{chapter} · " + (f"Libro {name}" if name.isdigit() else name)
        status = _color(name_cell) or (_color(section_cell) if new_section else None) or "pendiente"
        session.add(
            TrackerItem(
                tracker_id=tracker.id,
                position=pos,
                section=section,
                name=name,
                note=_text(note_cell.value) or None if note_cell else None,
                status=status,
            )
        )
        pos += 1
    report.trackers[game.name] = pos


def _import_gachas(session: Session, ws, report: ObjetivosReport) -> None:
    header = None
    for row in ws.iter_rows(max_row=10):
        names = [(c.column - 1, _text(c.value)) for c in row if _text(c.value)]
        if any(n.lower() == "arknights" for _, n in names):
            header = (row[0].row, names)
            break
    if not header:
        return
    row_no, names = header
    for idx, label in names:
        if label.lower().startswith("cap"):
            continue
        game = _game(session, label, report)
        tracker = _fresh_tracker(session, game, "checklist")
        pos = 0
        for row in ws.iter_rows(min_row=row_no + 1):
            c = row[idx] if idx < len(row) else None
            name = _text(c.value) if c is not None else ""
            if not name:
                continue
            parts = _text(row[idx + 1].value) if idx + 1 < len(row) else ""
            session.add(
                TrackerItem(
                    tracker_id=tracker.id,
                    position=pos,
                    name=f"Capítulo {name}" if name[:1].isdigit() else name,
                    note=f"{parts} partes" if parts else None,
                    status=_color(c) or "pendiente",
                )
            )
            pos += 1
        report.trackers[game.name] = pos


def _int(value: Any) -> Optional[int]:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _import_wow(session: Session, ws, report: ObjetivosReport) -> None:
    header, cols = _find_header(ws, {"name": "Personaje", "note": "Clase", "level": "Nivel"})
    game = _game(session, "WoW", report)
    tracker = _fresh_tracker(session, game, "levels")
    pos = 0
    for row in ws.iter_rows(min_row=header + 1, values_only=True):
        name = _text(row[cols["name"]]) if cols["name"] < len(row) else ""
        if not name:
            continue
        session.add(
            TrackerItem(
                tracker_id=tracker.id,
                position=pos,
                name=name,
                note=_text(row[cols["note"]]) or None if "note" in cols else None,
                level=_int(row[cols["level"]]) if "level" in cols else None,
            )
        )
        pos += 1
    report.trackers[game.name] = pos


def _import_ff14(session: Session, ws, report: ObjetivosReport) -> None:
    game = _game(session, "FF14", report)
    tracker = _fresh_tracker(session, game, "levels")
    cols: dict[str, Any] = {}
    role = None
    pos = 0
    for row in ws.iter_rows(values_only=True):
        texts = [_text(v) for v in row]
        lower = [t.lower() for t in texts]
        if "clase" in lower and "nivel actual" in lower:
            cols = {
                "class": lower.index("clase"),
                "level": lower.index("nivel actual"),
                "fun": lower.index("diversión") if "diversión" in lower else None,
                "goals": [i for i, t in enumerate(lower) if t == "objetivo"],
            }
            continue
        if not cols:
            continue
        name = texts[cols["class"]] if cols["class"] < len(texts) else ""
        if cols["fun"] is not None and cols["fun"] > 0 and texts[cols["fun"] - 1] and not texts[cols["fun"] - 1].isdigit():
            role = texts[cols["fun"] - 1]
        if not name or name.startswith("??") or name.lower().startswith("marcar"):
            continue
        # Meta: el primer objetivo de fase sin cumplir; si están todos, el último (ya alcanzado).
        target = None
        reached = []
        for g in cols["goals"]:
            goal, order = (texts[g] if g < len(texts) else ""), (texts[g + 1].upper() if g + 1 < len(texts) else "")
            if not goal.isdigit():
                continue
            if order not in ("OK", "N/A"):
                target = int(goal)
                break
            reached.append(int(goal))
        if target is None and reached:
            target = max(reached)
        fun = texts[cols["fun"]] if cols["fun"] is not None and cols["fun"] < len(texts) else ""
        session.add(
            TrackerItem(
                tracker_id=tracker.id,
                position=pos,
                section=role,
                name=name,
                note=f"Diversión {fun}/10" if fun.isdigit() else None,
                level=_int(texts[cols["level"]]),
                target=target,
            )
        )
        pos += 1
    report.trackers[game.name] = pos


def _split_goals(value: str) -> list[str]:
    parts = re.split(r"\s*\n\s*", value)
    return [p.strip() for p in parts if p.strip() and p.strip().lower() not in SKIP_GOALS and not p.lower().startswith("hoja ")]


def _import_goals(session: Session, ws, year: int, touched: set, report: ObjetivosReport) -> None:
    header = None
    for row in ws.iter_rows(max_row=10):
        months = {c.column - 1: MONTHS.index(_text(c.value).lower()) + 1 for c in row if _text(c.value).lower() in MONTHS}
        if months:
            header = (row[0].row, months, min(months) - 1)
            break
    if not header:
        return
    row_no, months, label_col = header
    for row in ws.iter_rows(min_row=row_no + 1):
        if label_col >= len(row):
            continue
        raw_cat = _text(row[label_col].value)
        if not raw_cat:
            continue
        category = CATEGORY_NAMES.get(raw_cat.lower(), raw_cat)
        for col, month in months.items():
            if col >= len(row):
                continue
            cell = row[col]
            texts = [t for t in _split_goals(_text(cell.value)) if t.lower() != raw_cat.lower()]
            if not texts:
                continue
            if (year, month) not in touched:
                # Una hoja posterior (p. ej. "v2") manda sobre la anterior para ese mes.
                session.exec(delete(Goal).where(Goal.year == year, Goal.month == month))
                touched.add((year, month))
            done = _color(cell) == "hecho"
            for pos, text in enumerate(texts):
                clean = re.sub(r"\s*\([^)]*\)\s*$", "", text)
                game = find_game(session, name=ALIASES.get(clean.lower(), clean))
                session.add(Goal(year=year, month=month, category=category, text=text, game_id=game.id if game else None, done=done, position=pos))
                report.goals += 1


def _import_rotation(session: Session, ws, report: ObjetivosReport) -> None:
    week = None
    cols = None
    daily_cols = None
    max_week = 0
    for row in ws.iter_rows(values_only=True):
        texts = [_text(v) for v in row]
        lower = [t.lower() for t in texts]
        if cols is None and "semana" in lower and "mmo" in lower:
            cols = (lower.index("semana"), lower.index("mmo"))
            continue
        if "juego" in lower and "objetivo" in lower:
            daily_cols = (lower.index("juego"), lower.index("objetivo"))
            cols = None
            week = -1
            continue
        if daily_cols and week == -1:
            name, goal = texts[daily_cols[0]], texts[daily_cols[1]]
            if name and goal:
                game = find_game(session, name=ALIASES.get(name.lower(), name))
                tracker = session.exec(select(Tracker).where(Tracker.game_id == game.id)).first() if game else None
                if tracker:
                    tracker.daily_goal = goal
                    session.add(tracker)
                    report.daily.append(f"{name}: {goal}")
                else:
                    report.warnings.append(f"Objetivo diario de {name} sin seguimiento: {goal}")
            continue
        if cols:
            w = _int(texts[cols[0]])
            if w:
                week = w
            name = texts[cols[1]]
            if week and name:
                game = find_game(session, name=ALIASES.get(name.lower(), name))
                tracker = session.exec(select(Tracker).where(Tracker.game_id == game.id)).first() if game else None
                if tracker:
                    tracker.rotation_week = week
                    session.add(tracker)
                    max_week = max(max_week, week)
                else:
                    report.warnings.append(f"Rotación: {name} no tiene seguimiento")
    if max_week:
        app_settings.set_value(session, "rotation_weeks", str(max_week))
        set_current_week(session, 1)
        report.rotation_weeks = max_week


def import_objetivos_excel(session: Session, data: bytes) -> ObjetivosReport:
    report = ObjetivosReport()
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise ValueError("No se pudo leer el Excel.") from exc
    for sheet, (game_name, labels) in CHECKLISTS.items():
        if sheet in wb.sheetnames:
            try:
                _import_checklist(session, wb[sheet], game_name, labels, report)
            except ValueError:
                report.warnings.append(f"Hoja {sheet}: no encuentro la cabecera")
    if "Gachas" in wb.sheetnames:
        _import_gachas(session, wb["Gachas"], report)
    if "WOW" in wb.sheetnames:
        try:
            _import_wow(session, wb["WOW"], report)
        except ValueError:
            report.warnings.append("Hoja WOW: no encuentro la cabecera")
    if "FF14" in wb.sheetnames:
        _import_ff14(session, wb["FF14"], report)
    touched: set = set()
    for sheet in wb.sheetnames:
        m = re.fullmatch(r"Objetivos (\d{4})(?: v\d+)?", sheet.strip())
        if m:
            _import_goals(session, wb[sheet], int(m.group(1)), touched, report)
    if "Objetivos globales" in wb.sheetnames:
        session.flush()
        _import_rotation(session, wb["Objetivos globales"], report)
    session.commit()
    return report
