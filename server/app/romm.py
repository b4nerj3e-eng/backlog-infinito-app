"""RoMM: qué juegos de la colección tienes como ROM, con enlace para abrirlos en RoMM.

Se empareja por IGDB (RoMM también usa IGDB) y, si no, por nombre. Solo lee de RoMM.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from typing import Optional

import httpx
from sqlmodel import Session, select

from .config import get_settings
from .models import Game

log = logging.getLogger(__name__)


def configured() -> bool:
    s = get_settings()
    return bool(s.romm_url and s.romm_user and s.romm_password)


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    t = re.sub(r"\(.*?\)|\[.*?\]", " ", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


async def fetch_roms() -> list[dict]:
    s = get_settings()
    out: list[dict] = []
    async with httpx.AsyncClient(timeout=60, auth=(s.romm_user, s.romm_password), follow_redirects=True) as http:
        offset = 0
        while True:
            r = await http.get(f"{s.romm_url}/api/roms", params={"limit": 500, "offset": offset})
            if r.status_code in (401, 403):
                raise RuntimeError("RoMM no acepta el usuario o la contraseña del .env.")
            r.raise_for_status()
            body = r.json()
            items = body.get("items", []) if isinstance(body, dict) else body
            out.extend(items)
            total = body.get("total") if isinstance(body, dict) else None
            offset += len(items)
            if not items or total is None or offset >= total:
                break
    return out


_fetch = {"roms": fetch_roms}


def rom_url(rom_id: Optional[int]) -> Optional[str]:
    s = get_settings()
    base = s.romm_public_url or s.romm_url
    return f"{base}/rom/{rom_id}" if base and rom_id else None


async def sync_romm(session: Session) -> dict:
    if not configured():
        return {"configured": False}
    roms = await _fetch["roms"]()
    by_igdb: dict[int, dict] = {}
    by_name: dict[str, dict] = {}
    for rom in roms:
        if rom.get("igdb_id"):
            by_igdb.setdefault(int(rom["igdb_id"]), rom)
        name = rom.get("name") or rom.get("fs_name_no_ext") or ""
        if name:
            by_name.setdefault(_norm(name), rom)
    linked = 0
    for g in session.exec(select(Game)).all():
        rom = (by_igdb.get(g.igdb_id) if g.igdb_id else None) or by_name.get(_norm(g.name))
        rid = rom.get("id") if rom else None
        platform = (rom.get("platform_display_name") or rom.get("platform_name") or rom.get("platform_slug")) if rom else None
        if (g.romm_id, g.romm_platform) != (rid, platform):
            g.romm_id, g.romm_platform = rid, platform
            session.add(g)
        linked += 1 if rid else 0
    session.commit()
    return {"configured": True, "updated": 0, "roms": len(roms), "linked": linked}
