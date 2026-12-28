"""RetroAchievements: logros conseguidos, última sesión y qué haces ahora en los juegos de emulador.

Los emuladores (Dolphin, RetroArch…) registran tus partidas en RetroAchievements al iniciar
sesión en ellos; aquí solo se leen con la Web API Key y se emparejan con la colección por nombre.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime
from typing import Optional

import httpx
from sqlmodel import Session, select

from . import app_settings, history
from .config import get_settings
from .models import Game

API = "https://retroachievements.org/API"
KEY = "retro_games"


def configured() -> bool:
    s = get_settings()
    return bool(s.ra_user and s.ra_api_key)


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    t = re.sub(r"\(.*?\)|\[.*?\]|~.*?~", " ", t)
    t = t.replace("&", " and ")
    t = re.sub(r"^the\s+|\s*,\s*the\b", " ", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


async def fetch_retro() -> dict:
    s = get_settings()
    params = {"u": s.ra_user, "y": s.ra_api_key}
    async with httpx.AsyncClient(timeout=30, headers={"User-Agent": "BacklogInfinito/1.0"}) as http:
        games: list[dict] = []
        for offset in (0, 50):
            r = await http.get(f"{API}/API_GetUserRecentlyPlayedGames.php", params={**params, "c": 50, "o": offset})
            if r.status_code in (401, 403):
                raise RuntimeError("RetroAchievements no acepta el usuario o la clave del .env.")
            r.raise_for_status()
            page = r.json() or []
            games.extend(page)
            if len(page) < 50:
                break
        progress: list[dict] = []
        while True:  # todos los juegos en los que tienes logros, con el premio y su fecha
            r = await http.get(f"{API}/API_GetUserCompletionProgress.php", params={**params, "c": 500, "o": len(progress)})
            if r.status_code != 200:
                break
            body = r.json() or {}
            page = body.get("Results") or []
            progress.extend(page)
            if not page or len(progress) >= _int(body.get("Total")):
                break
        summary = {}
        r = await http.get(f"{API}/API_GetUserSummary.php", params={**params, "g": 0, "a": 0})
        if r.status_code == 200:
            summary = r.json() or {}
    return {"games": games, "progress": progress, "summary": summary}


_fetch = {"retro": fetch_retro}


def _int(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


async def sync_retro(session: Session) -> dict:
    if not configured():
        return {"configured": False}
    data = await _fetch["retro"]()
    by_name: dict[str, Game] = {}
    for g in session.exec(select(Game)).all():
        by_name.setdefault(_norm(g.name), g)
    summary = data.get("summary") or {}
    presence_game = str(summary.get("LastGameID") or "")
    out: dict[str, dict] = {}
    missing = []
    for rg in data.get("games") or []:
        title = rg.get("Title") or ""
        game = by_name.get(_norm(title))
        if game is None:
            missing.append(title)
            continue
        total = _int(rg.get("NumPossibleAchievements") or rg.get("AchievementsTotal"))
        info = {
            "ra_id": _int(rg.get("GameID")),
            "title": title,
            "console": rg.get("ConsoleName"),
            "achieved": max(_int(rg.get("NumAchieved")), _int(rg.get("NumAchievedHardcore"))),
            "total": total,
            "last_played": rg.get("LastPlayed"),
            "url": f"https://retroachievements.org/game/{_int(rg.get('GameID'))}",
        }
        if presence_game and presence_game == str(rg.get("GameID")) and summary.get("RichPresenceMsg"):
            info["presence"] = summary["RichPresenceMsg"]
        key = str(game.id)
        if key not in out:  # el primero es el más reciente
            out[key] = info
    app_settings.set_value(session, KEY, json.dumps(out))
    played = {str(rg.get("GameID")): rg.get("LastPlayed") for rg in data.get("games") or []}
    history.upsert_retro(
        session, [{**r, "LastPlayed": played.get(str(r.get("GameID")))} for r in data.get("progress") or []], by_name, _norm
    )
    session.commit()
    return {"configured": True, "updated": 0, "linked": len(out), "missing": missing[:10]}


def retro_for(session: Session, game_id: int) -> Optional[dict]:
    try:
        data = json.loads(app_settings.get_value(session, KEY) or "{}")
    except ValueError:
        return None
    info = data.get(str(game_id))
    if not info:
        return None
    total, done = info.get("total") or 0, info.get("achieved") or 0
    info = dict(info)
    info["percent"] = round(done * 100 / total) if total else None
    return info


def retro_line(info: dict) -> str:
    """«Logros 23/60 · jugado el 21/12 · Capítulo 12» para Hoy."""
    parts = []
    if info.get("total"):
        parts.append(f"Logros {info.get('achieved', 0)}/{info['total']}")
    lp = info.get("last_played")
    if lp:
        try:
            d = datetime.fromisoformat(str(lp).replace(" ", "T"))
            parts.append(f"jugado el {d.day}/{d.month}")
        except ValueError:
            pass
    if info.get("presence"):
        parts.append(info["presence"])
    return " · ".join(parts)
