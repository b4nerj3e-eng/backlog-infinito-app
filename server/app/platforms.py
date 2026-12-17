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


# IGDB guarda abreviaturas («NSW», «XONE»…): se pasan a los mismos nombres cortos que usa la app
IGDB_ALIASES = {
    "pc": "PC", "win": "PC", "pc (microsoft windows)": "PC",
    "ps": "PS1", "psx": "PS1", "ps1": "PS1",
    "vita": "PS Vita", "psvita": "PS Vita", "ps vita": "PS Vita",
    "nsw": "Switch", "switch": "Switch", "ns2": "Switch 2", "switch 2": "Switch 2", "nsw2": "Switch 2",
    "nds": "DS", "ds": "DS", "3ds": "3DS", "n3ds": "3DS", "new 3ds": "3DS",
    "gba": "Game Boy Advance", "ngc": "GameCube", "gcn": "GameCube", "gc": "GameCube",
    "wiiu": "Wii U", "wii u": "Wii U",
    "xone": "Xbox One", "x360": "Xbox 360", "xbox": "Xbox",
    "series x|s": "Xbox Series", "xbsx": "Xbox Series", "xsx": "Xbox Series", "xbox series x|s": "Xbox Series",
}


def canonical_igdb(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    return IGDB_ALIASES.get(name.strip().lower()) or canonical(name)


def igdb_platforms(game) -> list[str]:
    """Plataformas en las que salió el juego según IGDB, con los nombres de la app (sin repetir)."""
    return list(dict.fromkeys(p for p in (canonical_igdb(x) for x in (game.platforms or [])) if p))


# Se dan por buenas aunque IGDB no las nombre
ALWAYS_OK = {"streaming", "sin plataforma"}


def platform_mismatch(game, copy: Optional[Copy]) -> bool:
    """True si la plataforma que tienes puesta no está entre las de IGDB (solo si IGDB dice alguna)."""
    if copy is None or not copy.platform:
        return False
    allowed = {p.lower() for p in igdb_platforms(game)}
    if not allowed:
        return False
    plat = canonical(copy.platform).lower()
    return plat not in allowed and plat not in ALWAYS_OK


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
