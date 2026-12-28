"""Versión web (la misma app compilada para el navegador) y proxy de imágenes para ella."""
from __future__ import annotations

import hashlib
import logging
import mimetypes
from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles

from .config import get_settings

log = logging.getLogger(__name__)
mimetypes.add_type("application/wasm", ".wasm")
mimetypes.add_type("text/javascript", ".mjs")

# Solo se sirven imágenes de estos sitios (no es un proxy abierto).
IMAGE_HOSTS = (
    "images.igdb.com",
    "steamgriddb.com",
    "ytimg.com",
    "steamstatic.com",
    "steampowered.com",
    "isthereanydeal.com",
    "finalfantasyxiv.com",
    "worldofwarcraft.com",
    "blizzard.com",
    "guildwars2.com",
    # Iconos de trofeos y logros
    "playstation.com",
    "playstation.net",
    "steamcdn-a.akamaihd.net",
    "retroachievements.org",
)
router = APIRouter(include_in_schema=False)


def web_dir() -> Path:
    return Path(get_settings().data_dir) / "web"


def _cache_dir() -> Path:
    d = Path(get_settings().data_dir) / "imgcache"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _allowed(url: str) -> bool:
    p = urlparse(url)
    host = (p.hostname or "").lower()
    return p.scheme in ("http", "https") and any(host == h or host.endswith("." + h) for h in IMAGE_HOSTS)


@router.get("/img")
async def image_proxy(u: str = Query(min_length=8, max_length=2000)):
    if not _allowed(u):
        raise HTTPException(400, "Imagen no permitida.")
    key = hashlib.sha1(u.encode()).hexdigest()
    path = _cache_dir() / key
    meta = path.with_suffix(".type")
    headers = {"Cache-Control": "public, max-age=2592000"}
    if path.exists() and meta.exists():
        return FileResponse(path, media_type=meta.read_text() or "image/jpeg", headers=headers)
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as http:
        try:
            resp = await http.get(u)
        except httpx.HTTPError as exc:
            raise HTTPException(502, "No se pudo descargar la imagen.") from exc
    if resp.status_code != 200 or not resp.headers.get("content-type", "").startswith("image/"):
        raise HTTPException(404, "Imagen no encontrada.")
    media = resp.headers["content-type"].split(";")[0]
    path.write_bytes(resp.content)
    meta.write_text(media)
    return Response(resp.content, media_type=media, headers=headers)


@router.get("/web")
def web_redirect():
    # Redirección relativa: así funciona también detrás de un proxy con prefijo (/juegos).
    return HTMLResponse('<!doctype html><meta http-equiv="refresh" content="0; url=web/">')


NO_WEB = (
    '<!doctype html><meta charset="utf-8"><title>Backlog Infinito</title>'
    '<body style="background:#101115;color:#ddd;font-family:sans-serif;padding:2em">'
    "<h2>La versión web aún no está instalada</h2>"
    "<p>En el servidor, guarda tu token de GitHub en <code>~/backlog-infinito/.github-token</code> "
    "y ejecuta <code>./actualizar.sh</code>.</p>"
)


class _WebFiles(StaticFiles):
    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and not (web_dir() / "index.html").is_file():
            await HTMLResponse(NO_WEB, status_code=503)(scope, receive, send)
            return
        await super().__call__(scope, receive, send)

    def file_response(self, full_path, *args, **kwargs):
        # Sin esto el navegador se queda horas con el backlog.js viejo aunque se pulse F5. Con «no-cache»
        # pregunta siempre si ha cambiado; los .wasm llevan su huella en el nombre y no cambian nunca.
        resp = super().file_response(full_path, *args, **kwargs)
        hashed = str(full_path).endswith(".wasm")
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable" if hashed else "no-cache"
        return resp


def mount_web(app) -> None:
    d = web_dir()
    app.mount("/web", _WebFiles(directory=d, html=True, check_dir=False), name="web")
