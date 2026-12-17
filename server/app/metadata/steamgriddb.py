"""Portadas verticales y fondos de SteamGridDB (opcional, necesita clave)."""
from __future__ import annotations

import logging
from typing import Optional
from urllib.parse import quote

import httpx

log = logging.getLogger(__name__)
API = "https://www.steamgriddb.com/api/v2"


class SteamGridDBClient:
    def __init__(self, api_key: str, http: Optional[httpx.AsyncClient] = None):
        self.api_key = api_key
        self._http = http or httpx.AsyncClient(timeout=20)

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    async def _get(self, path: str, params: Optional[dict] = None):
        resp = await self._http.get(f"{API}{path}", params=params, headers={"Authorization": f"Bearer {self.api_key}"})
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        data = resp.json()
        return data.get("data") if data.get("success") else None

    async def art(self, name: str, igdb_id: Optional[int] = None) -> dict:
        """Busca el juego y devuelve {"grid_url", "hero_url"} (pueden ser None)."""
        try:
            found = await self._get(f"/search/autocomplete/{quote(name, safe='')}")
            if not found:
                return {}
            sgdb_id = found[0]["id"]
            grids = await self._get(f"/grids/game/{sgdb_id}", {"dimensions": "600x900", "types": "static"})
            heroes = await self._get(f"/heroes/game/{sgdb_id}", {"types": "static"})
            return {
                "grid_url": grids[0]["url"] if grids else None,
                "hero_url": heroes[0]["url"] if heroes else None,
            }
        except httpx.HTTPError as exc:
            log.warning("SteamGridDB falló para %s: %s", name, exc)
            return {}

    async def grids(self, name: str, limit: int = 60) -> list[dict]:
        """Portadas verticales alternativas del juego, para elegir a mano."""
        found = await self._get(f"/search/autocomplete/{quote(name, safe='')}")
        if not found:
            return []
        sgdb_id = found[0]["id"]
        grids = await self._get(
            f"/grids/game/{sgdb_id}", {"dimensions": "600x900,342x482,660x930", "types": "static", "nsfw": "false"}
        )
        out = []
        for g in (grids or [])[:limit]:
            author = (g.get("author") or {}).get("name")
            out.append(
                {
                    "url": g["url"],
                    "thumb": g.get("thumb") or g["url"],
                    "source": "SteamGridDB",
                    "label": " · ".join(x for x in (g.get("style"), author) if x) or None,
                }
            )
        return out

    async def aclose(self) -> None:
        await self._http.aclose()
