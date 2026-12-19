"""Ajustes del usuario guardados en la base de datos."""
from __future__ import annotations

from sqlmodel import Session

from .models import AppSetting

DEFAULTS = {"hours_per_day": "2", "parallel_games": "2"}


def get_value(session: Session, key: str) -> str:
    row = session.get(AppSetting, key)
    return row.value if row else DEFAULTS.get(key, "")


def set_value(session: Session, key: str, value: str) -> None:
    row = session.get(AppSetting, key)
    if row:
        row.value = value
    else:
        session.add(AppSetting(key=key, value=value))


def hours_per_day(session: Session) -> float:
    try:
        return float(get_value(session, "hours_per_day").replace(",", "."))
    except ValueError:
        return 2.0


def parallel_games(session: Session) -> int:
    """Juegos de los carriles que llevas a la vez (0 = todos los carriles)."""
    try:
        return max(int(get_value(session, "parallel_games")), 0)
    except ValueError:
        return 2
