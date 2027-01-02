"""Cliente de IGDB (API v4, credenciales de una app de Twitch)."""
from __future__ import annotations

import asyncio
import time
from datetime import date, datetime, timezone
from typing import Any, Optional

import httpx

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
API_URL = "https://api.igdb.com/v4"
IMAGE_URL = "https://images.igdb.com/igdb/image/upload/t_{size}/{image_id}.jpg"

GAME_FIELDS = (
    "name,first_release_date,summary,storyline,total_rating,"
    "cover.image_id,artworks.image_id,screenshots.image_id,"
    "videos.video_id,videos.name,genres.name,themes.name,"
    "platforms.name,platforms.abbreviation,"
    "involved_companies.developer,involved_companies.company.name,"
    "similar_games.name,similar_games.cover.image_id,"
    "collections.name"
)
SEARCH_FIELDS = "name,first_release_date,cover.image_id,platforms.abbreviation,platforms.name,total_rating"


def image(image_id: Optional[str], size: str = "cover_big") -> Optional[str]:
    return IMAGE_URL.format(size=size, image_id=image_id) if image_id else None


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _release(ts: Optional[int]) -> Optional[date]:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).date()


def _platforms(raw: list[dict] | None) -> list[str]:
    return [p.get("abbreviation") or p.get("name") for p in (raw or []) if p.get("abbreviation") or p.get("name")]


def parse_search_result(raw: dict) -> dict:
    from ..platforms import canonical_igdb

    return {
        "igdb_id": raw["id"],
        "name": raw.get("name"),
        "release_date": _release(raw.get("first_release_date")),
        "cover_url": image((raw.get("cover") or {}).get("image_id")),
        "platforms": list(dict.fromkeys(p for p in (canonical_igdb(x) for x in _platforms(raw.get("platforms"))) if p)),
        "rating": raw.get("total_rating"),
    }


def parse_collections(raw: dict) -> list[dict]:
    """Las series del juego («Danganronpa»)."""
    return [{"id": c["id"], "name": c["name"]} for c in raw.get("collections") or [] if isinstance(c, dict) and c.get("name")]


def parse_game(raw: dict) -> dict:
    """Convierte la respuesta de IGDB en los campos del modelo Game."""
    artworks = [a.get("image_id") for a in raw.get("artworks") or [] if a.get("image_id")]
    shots = [s.get("image_id") for s in raw.get("screenshots") or [] if s.get("image_id")]
    background = artworks[0] if artworks else (shots[0] if shots else None)
    return {
        "igdb_id": raw["id"],
        "name": raw.get("name"),
        "release_date": _release(raw.get("first_release_date")),
        "summary": raw.get("summary"),
        "storyline": raw.get("storyline"),
        "rating": raw.get("total_rating"),
        "cover_url": image((raw.get("cover") or {}).get("image_id")),
        "background_url": image(background, "1080p"),
        "screenshots": [image(i, "1080p") for i in shots],
        "videos": [
            {"youtube_id": v["video_id"], "name": v.get("name")} for v in raw.get("videos") or [] if v.get("video_id")
        ],
        "genres": [g["name"] for g in raw.get("genres") or [] if g.get("name")],
        "themes": [t["name"] for t in raw.get("themes") or [] if t.get("name")],
        "platforms": _platforms(raw.get("platforms")),
        "developers": [
            c["company"]["name"]
            for c in raw.get("involved_companies") or []
            if c.get("developer") and (c.get("company") or {}).get("name")
        ],
        "similar": [
            {
                "igdb_id": s["id"],
                "name": s.get("name"),
                "cover_url": image((s.get("cover") or {}).get("image_id")),
            }
            for s in raw.get("similar_games") or []
            if isinstance(s, dict) and s.get("id")
        ],
        "collections": parse_collections(raw),
    }


class IGDBClient:
    def __init__(self, client_id: str, client_secret: str, http: Optional[httpx.AsyncClient] = None):
        self.client_id = client_id
        self.client_secret = client_secret
        self._http = http or httpx.AsyncClient(timeout=20)
        self._token: Optional[str] = None
        self._token_expires = 0.0
        # IGDB admite 4 peticiones por segundo.
        self._lock = asyncio.Lock()
        self._last_call = 0.0

    @property
    def configured(self) -> bool:
        return bool(self.client_id and self.client_secret)

    async def _get_token(self) -> str:
        if self._token and time.monotonic() < self._token_expires - 60:
            return self._token
        resp = await self._http.post(
            TOKEN_URL,
            params={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "grant_type": "client_credentials",
            },
        )
        resp.raise_for_status()
        data = resp.json()
        self._token = data["access_token"]
        self._token_expires = time.monotonic() + float(data.get("expires_in", 3600))
        return self._token

    async def query(self, endpoint: str, body: str) -> list[dict[str, Any]]:
        token = await self._get_token()
        async with self._lock:
            wait = 0.26 - (time.monotonic() - self._last_call)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_call = time.monotonic()
        resp = await self._http.post(
            f"{API_URL}/{endpoint}",
            content=body,
            headers={"Client-ID": self.client_id, "Authorization": f"Bearer {token}"},
        )
        if resp.status_code == 401:
            self._token = None
        resp.raise_for_status()
        return resp.json()

    async def search(self, text: str, limit: int = 20) -> list[dict]:
        body = f'search "{_escape(text)}"; fields {SEARCH_FIELDS}; limit {int(limit)};'
        return [parse_search_result(r) for r in await self.query("games", body)]

    async def game(self, igdb_id: int) -> Optional[dict]:
        rows = await self.query("games", f"fields {GAME_FIELDS}; where id = {int(igdb_id)};")
        return parse_game(rows[0]) if rows else None

    async def collections(self, igdb_ids: list[int]) -> dict[int, list[dict]]:
        """Las series de muchos juegos de una vez (hasta 500 por petición)."""
        out: dict[int, list[dict]] = {}
        for i in range(0, len(igdb_ids), 500):
            part = igdb_ids[i : i + 500]
            rows = await self.query("games", f"fields collections.name; where id = ({','.join(str(int(n)) for n in part)}); limit 500;")
            found = {r["id"]: parse_collections(r) for r in rows}
            out.update({n: found.get(n, []) for n in part})
        return out

    async def best_match(self, name: str, year: Optional[int] = None) -> Optional[dict]:
        results = await self.search(name, limit=10)
        if not results:
            return None
        if year:
            for r in results:
                if r["release_date"] and r["release_date"].year == year:
                    return r
        return results[0]

    async def time_to_beat(self, igdb_id: int) -> Optional[dict]:
        """Duraciones propias de IGDB, en horas. Respaldo si HLTB falla."""
        rows = await self.query(
            "game_time_to_beats", f"fields hastily,normally,completely; where game_id = {int(igdb_id)};"
        )
        if not rows:
            return None
        row = rows[0]

        def hours(key):
            secs = row.get(key)
            return round(secs / 3600, 1) if secs else None

        main = hours("hastily")
        if main is None and hours("normally") is None:
            return None
        return {"main": main, "extra": hours("normally"), "complete": hours("completely")}

    async def aclose(self) -> None:
        await self._http.aclose()
