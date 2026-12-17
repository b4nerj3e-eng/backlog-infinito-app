"""Precios de IsThereAnyDeal (necesita clave gratuita: isthereanydeal.com/apps/my)."""
from __future__ import annotations

import logging
from typing import Optional

import httpx

log = logging.getLogger(__name__)
API = "https://api.isthereanydeal.com"


def _amount(price: Optional[dict]) -> Optional[float]:
    return None if not price else price.get("amount")


class ITADClient:
    def __init__(self, api_key: str, country: str = "ES", http: Optional[httpx.AsyncClient] = None):
        self.api_key = api_key
        self.country = country
        self._http = http or httpx.AsyncClient(timeout=20)

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    async def lookup(self, title: str) -> Optional[dict]:
        """Devuelve {"id", "slug", "title"} del juego en ITAD, o None."""
        resp = await self._http.get(f"{API}/games/lookup/v1", params={"key": self.api_key, "title": title})
        resp.raise_for_status()
        data = resp.json()
        game = data.get("game") if data.get("found") else None
        return {"id": game["id"], "slug": game.get("slug"), "title": game.get("title")} if game else None

    async def prices(self, ids: list[str]) -> dict[str, dict]:
        """Mejor precio actual y mínimo histórico de cada juego."""
        if not ids:
            return {}
        resp = await self._http.post(
            f"{API}/games/prices/v3",
            params={"key": self.api_key, "country": self.country, "capacity": 1},
            json=ids,
        )
        resp.raise_for_status()
        out = {}
        for item in resp.json():
            deals = sorted(item.get("deals") or [], key=lambda d: _amount(d.get("price")) or 1e9)
            best = deals[0] if deals else None
            low = (item.get("historyLow") or {}).get("all")
            out[item["id"]] = {
                "price": _amount(best.get("price")) if best else None,
                "regular": _amount(best.get("regular")) if best else None,
                "cut": best.get("cut") if best else None,
                "currency": ((best or {}).get("price") or low or {}).get("currency"),
                "shop": ((best or {}).get("shop") or {}).get("name"),
                "url": (best or {}).get("url"),
                "low": _amount(low),
            }
        return out

    async def aclose(self) -> None:
        await self._http.aclose()
