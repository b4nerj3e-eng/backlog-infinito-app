"""Nombres de plataforma limpios: uno corto por consola y el formato aparte.

Los datos importados traían la misma consola con varios nombres («PlayStation 5» y «PS5»,
«Windows PC» y «PC») y el formato metido en el nombre («PS5 (físico)»). Aquí se deja un
solo nombre por consola y «físico/digital» va en el campo de formato.
"""

import re
from typing import Optional

from sqlmodel import Session, select

from .models import Copy

ALIASES = {
    "playstation 5": "PS5",
    "playstation 4": "PS4",
    "playstation 3": "PS3",
    "playstation 2": "PS2",
    "playstation": "PS1",
    "playstation vita": "PS Vita",
    "windows pc": "PC",
    "pc (steam)": "PC",
    "nintendo switch": "Switch",
    "nintendo switch 2": "Switch 2",
    "nintendo 3ds": "3DS",
    "nintendo ds": "DS",
    "nintendo gamecube": "GameCube",
    "gba": "Game Boy Advance",
    "xbox series x|s": "Xbox Series",
}

_FORMAT_IN_NAME = re.compile(r"\s*\((f[ií]sico|digital)\)\s*$", re.IGNORECASE)


def canonical(name: Optional[str]) -> Optional[str]:
    if not name or not name.strip():
        return None
    n = name.strip()
    return ALIASES.get(n.lower(), n)


def canonical_format(fmt: Optional[str]) -> Optional[str]:
    if not fmt:
        return None
    f = fmt.strip().lower()
    if f in ("físico", "fisico", "physical"):
        return "Physical"
    if f == "digital":
        return "Digital"
    return fmt.strip()


def normalize_copy(copy: Copy) -> bool:
    """Limpia una copia. Devuelve True si ha cambiado algo."""
    before = (copy.platform, copy.play_platform, copy.format, copy.service)
    fmt = canonical_format(copy.format)
    play = copy.play_platform
    if play:
        m = _FORMAT_IN_NAME.search(play)
        if m:
            fmt = fmt or canonical_format(m.group(1))
            play = _FORMAT_IN_NAME.sub("", play)
    platform = canonical(copy.platform)
    play = canonical(play)
    if play and platform and play.lower() == platform.lower():
        play = None  # «lo juegas en» igual a «lo tienes en» sobra
    if not platform and play:
        platform, play = play, None
    service = (copy.service or "").strip() or None
    if service and service.lower() in ("físico", "fisico"):
        fmt, service = "Physical", None
    if service and not fmt:
        fmt = "Digital"
    copy.platform, copy.play_platform, copy.format, copy.service = platform, play, fmt, service
    return before != (platform, play, fmt, service)


def normalize_all(session: Session) -> int:
    changed = 0
    for copy in session.exec(select(Copy)).all():
        if normalize_copy(copy):
            session.add(copy)
            changed += 1
    if changed:
        session.commit()
    return changed
