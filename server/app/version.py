"""Versión nueva de la app: mira la última publicada en GitHub y la de la web instalada en este servidor."""
from __future__ import annotations

import logging
import re
import time
from typing import Optional

import httpx

from .web import web_dir

log = logging.getLogger(__name__)
LATEST = "https://api.github.com/repos/b4nerj3e-eng/backlog-infinito-app/releases/latest"
TTL = 3600
_cache: dict = {"at": 0.0, "latest": None}


async def fetch_latest() -> dict:
    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as http:
        r = await http.get(LATEST, headers={"Accept": "application/vnd.github+json"})
        r.raise_for_status()
        return r.json()


_fetch = {"latest": fetch_latest}


def _notes(body: str | None) -> str:
    """Qué trae la versión; las antiguas solo decían de qué commit salían."""
    text = (body or "").strip()
    return "" if text.startswith("APK compilada desde") else text


def _code(tag: str) -> Optional[int]:
    """«v0.1.25» -> 25, que es el número con el que se compila la app."""
    m = re.fullmatch(r"v?\d+(?:\.\d+)*\.(\d+)", (tag or "").strip())
    return int(m.group(1)) if m else None


def web_code() -> Optional[int]:
    """La versión de la web la deja el compilador en version.txt; actualizar.sh la trae junto con el servidor."""
    try:
        return int((web_dir() / "version.txt").read_text().strip())
    except (OSError, ValueError):
        return None


async def current() -> dict:
    if time.time() - _cache["at"] > TTL:
        try:
            rel = await _fetch["latest"]()
            apk = next((a["browser_download_url"] for a in rel.get("assets") or [] if a["name"].endswith(".apk")), None)
            code = _code(rel.get("tag_name") or "")
            _cache["latest"] = (
                {"code": code, "name": rel["tag_name"].lstrip("v"), "apk_url": apk, "page_url": rel.get("html_url"), "notes": _notes(rel.get("body"))}
                if code
                else None
            )
            _cache["at"] = time.time()
        except Exception as exc:  # sin internet se queda con lo último que supo y lo reintenta en 10 minutos
            log.info("No pude mirar si hay versión nueva: %r", exc)
            _cache["at"] = time.time() - TTL + 600
    return {"latest": _cache["latest"], "web_code": web_code()}
