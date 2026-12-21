"""Tiendas: compras nuevas en Steam (avisa para que decidas si añadirlas) y horas jugadas de Steam y PlayStation."""
from __future__ import annotations

import logging
import re
from typing import Awaitable, Callable, Optional

import httpx
from sqlmodel import Session, select

from .config import get_settings
from .models import StoreGame, utcnow

log = logging.getLogger(__name__)
STEAM_OWNED = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/"

Fetcher = Callable[[], Awaitable[list[dict]]]
_fetcher: Optional[Fetcher] = None
status: dict = {"last_sync": None, "last_error": None}


def steam_configured() -> bool:
    s = get_settings()
    return bool(s.steam_api_key and s.steam_id)


async def fetch_steam_owned() -> list[dict]:
    """[{"store_id": "570", "name": "Dota 2"}] de la biblioteca de Steam."""
    s = get_settings()
    async with httpx.AsyncClient(timeout=30) as http:
        resp = await http.get(
            STEAM_OWNED,
            params={"key": s.steam_api_key, "steamid": s.steam_id, "include_appinfo": 1, "include_played_free_games": 0},
        )
        resp.raise_for_status()
        games = (resp.json().get("response") or {}).get("games") or []
    return [
        {"store_id": str(g["appid"]), "name": g.get("name") or f"App {g['appid']}", "minutes": g.get("playtime_forever")}
        for g in games
    ]


def set_fetcher(fetcher: Optional[Fetcher]) -> None:
    """Para las pruebas."""
    global _fetcher
    _fetcher = fetcher


# PlayStation: API no oficial (la misma que usa la app de PlayStation), con el token NPSSO de tu sesión.
PSN_AUTH = "https://ca.account.sony.com/api/authz/v3/oauth"
PSN_CLIENT_ID = "09515159-7237-4370-9b40-3806e67c0891"
PSN_BASIC = "MDk1MTUxNTktNzIzNy00MzcwLTliNDAtMzgwNmU2N2MwODkxOnVjUGprYTV0bnRCMktxc1A="
PSN_REDIRECT = "com.scee.psxandroid.scecompcall://redirect"
PSN_TITLES = "https://m.np.playstation.com/api/gamelist/v2/users/me/titles"
_psn_fetcher: Optional[Fetcher] = None


def psn_configured() -> bool:
    return bool(get_settings().psn_npsso)


def set_psn_fetcher(fetcher: Optional[Fetcher]) -> None:
    """Para las pruebas."""
    global _psn_fetcher
    _psn_fetcher = fetcher


def iso_minutes(duration: Optional[str]) -> Optional[int]:
    """"PT228H56M33S" -> 13737 minutos."""
    if not duration:
        return None
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", duration)
    if not m:
        return None
    d, h, mi, sec = (int(x or 0) for x in m.groups())
    return d * 1440 + h * 60 + mi + round(sec / 60)


async def fetch_psn_played() -> list[dict]:
    """[{"store_id": "PPSA01411_00", "name": "...", "minutes": 123}] de tus juegos de PS4/PS5 con tiempo."""
    npsso = get_settings().psn_npsso
    async with httpx.AsyncClient(timeout=30, follow_redirects=False) as http:
        r = await http.get(
            f"{PSN_AUTH}/authorize",
            params={
                "access_type": "offline",
                "client_id": PSN_CLIENT_ID,
                "redirect_uri": PSN_REDIRECT,
                "response_type": "code",
                "scope": "psn:mobile.v2.core psn:clientapp",
            },
            headers={"Cookie": f"npsso={npsso}"},
        )
        code = httpx.URL(r.headers.get("location", "")).params.get("code")
        if not code:
            raise RuntimeError("el NPSSO no vale o ha caducado; saca uno nuevo")
        r = await http.post(
            f"{PSN_AUTH}/token",
            data={"code": code, "redirect_uri": PSN_REDIRECT, "grant_type": "authorization_code", "token_format": "jwt"},
            headers={"Authorization": f"Basic {PSN_BASIC}"},
        )
        r.raise_for_status()
        token = r.json()["access_token"]
        out: list[dict] = []
        offset = 0
        while True:
            r = await http.get(
                PSN_TITLES,
                params={"categories": "ps4_game,ps5_native_game", "limit": 200, "offset": offset},
                headers={"Authorization": f"Bearer {token}"},
            )
            r.raise_for_status()
            body = r.json()
            titles = body.get("titles") or []
            for t in titles:
                cat = (t.get("category") or "").lower()
                plat = "PS5" if cat.startswith("ps5") else "PS4" if cat.startswith("ps4") else None
                out.append({"store_id": t.get("titleId") or t.get("name"), "name": t.get("name") or "", "minutes": iso_minutes(t.get("playDuration")), "platform": plat})
            offset = body.get("nextOffset")
            if not titles or not offset:
                break
    return out


def _remember_psn_error(session: Session, error: Optional[str]) -> None:
    """Guarda el fallo de PSN (con la fecha del primero) para avisar en la app; se borra al volver a funcionar."""
    from . import app_settings

    if error is None:
        if app_settings.get_value(session, "psn_error"):
            app_settings.set_value(session, "psn_error", "")
            app_settings.set_value(session, "psn_error_since", "")
            session.commit()
        return
    app_settings.set_value(session, "psn_error", error[:300])
    if not app_settings.get_value(session, "psn_error_since"):
        app_settings.set_value(session, "psn_error_since", utcnow().isoformat())
    session.commit()


def alerts(session: Session) -> list[dict]:
    """Avisos para la app: cosas que tienes que arreglar tú (p. ej. renovar el NPSSO de PlayStation)."""
    from . import app_settings

    out = []
    err = app_settings.get_value(session, "psn_error")
    if err and psn_configured():
        expired = "npsso" in err.lower() or "caducado" in err.lower()
        out.append(
            {
                "key": "psn",
                "since": app_settings.get_value(session, "psn_error_since") or None,
                "title": "PlayStation: renueva el NPSSO" if expired else "PlayStation no sincroniza",
                "text": (
                    "Con tu sesión iniciada en playstation.com abre ca.account.sony.com/api/v1/ssocookie, "
                    "copia el valor «npsso», ponlo en PSN_NPSSO del .env del servidor y reinícialo."
                    if expired
                    else f"Último error: {err}"
                ),
            }
        )
    return out


async def sync_psn(session: Session) -> int:
    """Guarda las horas de PlayStation. No avisa de compras: solo sirve para las horas."""
    if _psn_fetcher is None and not psn_configured():
        return 0
    try:
        played = await (_psn_fetcher or fetch_psn_played)()
    except Exception as exc:
        status["last_error"] = f"PlayStation: {exc}"
        log.warning("No pude leer las horas de PlayStation: %r", exc)
        _remember_psn_error(session, str(exc))
        return 0
    _remember_psn_error(session, None)
    rows = {g.store_id: g for g in session.exec(select(StoreGame).where(StoreGame.store == "psn")).all()}
    for g in played:
        if not g["store_id"]:
            continue
        row = rows.get(g["store_id"]) or StoreGame(store="psn", store_id=g["store_id"], name=g["name"], baseline=True)
        if g.get("platform"):
            row.platform = g["platform"]
        if g.get("minutes") is not None:
            row.playtime_minutes = int(g["minutes"])
        rows[g["store_id"]] = row
        session.add(row)
    session.flush()
    changed = apply_playtime(session)
    session.commit()
    return changed


async def sync_all(session: Session) -> int:
    """Steam (compras nuevas + horas) y PlayStation (horas). Devuelve las compras nuevas de Steam."""
    new = await sync_steam(session)
    await sync_psn(session)
    from . import app_settings
    from .models import utcnow

    app_settings.set_value(session, "stores_last_sync", utcnow().isoformat())
    session.commit()
    return new


async def sync_steam(session: Session) -> int:
    """Guarda los juegos nuevos. La primera vez todo cuenta como ya visto. Devuelve cuántos nuevos hay."""
    if _fetcher is None and not steam_configured():
        return 0
    try:
        owned = await (_fetcher or fetch_steam_owned)()
    except Exception as exc:
        status["last_error"] = f"Steam: {exc}"
        log.warning("No pude leer la biblioteca de Steam: %r", exc)
        return 0
    rows = {g.store_id: g for g in session.exec(select(StoreGame).where(StoreGame.store == "steam")).all()}
    first_time = not rows
    new = 0
    for g in owned:
        row = rows.get(g["store_id"])
        if row is None:
            row = StoreGame(store="steam", store_id=g["store_id"], name=g["name"], baseline=first_time)
            new += 0 if first_time else 1
        if g.get("minutes") is not None:
            row.playtime_minutes = int(g["minutes"])
        session.add(row)
    session.flush()
    apply_playtime(session)
    session.commit()
    status.update(last_sync=utcnow().isoformat(), last_error=None)
    if first_time and owned:
        log.info("Steam conectado: %s juegos tomados como ya vistos", len(owned))
    return new


def pending(session: Session) -> list[StoreGame]:
    return list(
        session.exec(
            select(StoreGame)
            .where(StoreGame.baseline == False, StoreGame.handled == False)  # noqa: E712
            .order_by(StoreGame.first_seen.desc())
        ).all()
    )


def link_store_games(session: Session) -> None:
    """Enlaza cada juego de la tienda con el de tu colección que se llama igual."""
    from .catalog import find_game

    for sg in session.exec(select(StoreGame).where(StoreGame.game_id == None)).all():  # noqa: E711
        game = find_game(session, name=sg.name)
        if game:
            sg.game_id = game.id
            session.add(sg)


def _playtime_by_game(session: Session) -> dict[int, tuple[list[str], int]]:
    """Horas de tienda por juego, sumando si lo tienes en varias (p. ej. Steam y PlayStation)."""
    out: dict[int, tuple[list[str], int]] = {}
    for sg in session.exec(
        select(StoreGame).where(StoreGame.game_id != None, StoreGame.playtime_minutes != None)  # noqa: E711
    ).all():
        stores_, minutes = out.get(sg.game_id, ([], 0))
        if sg.store not in stores_:
            stores_ = stores_ + [sg.store]
        out[sg.game_id] = (stores_, minutes + sg.playtime_minutes)
    return out


def fill_platforms_from_stores(session: Session) -> int:
    """Pone plataforma a los juegos que no tienen ninguna si están en Steam o PlayStation. No toca los que ya tienen."""
    from .models import Copy, Entry

    changed = 0
    for sg in session.exec(select(StoreGame).where(StoreGame.game_id != None)).all():  # noqa: E711
        entry = session.exec(select(Entry).where(Entry.game_id == sg.game_id)).first()
        if entry is None or entry.id is None:
            continue
        if session.exec(select(Copy).where(Copy.entry_id == entry.id)).first():
            continue
        if sg.store == "steam":
            copy = Copy(entry_id=entry.id, platform="PC", format="Digital", service="Steam")
        elif sg.store == "psn" and sg.platform:
            copy = Copy(entry_id=entry.id, platform=sg.platform, format="Digital", service="PSN")
        else:
            continue
        session.add(copy)
        session.flush()
        changed += 1
    return changed


def apply_playtime(session: Session) -> int:
    """Pone en cada juego las horas de sus tiendas, salvo los que tienes en modo manual. Nunca baja las horas."""
    from .catalog import touch
    from .models import Entry

    from .sessions import record_store_deltas

    link_store_games(session)
    fill_platforms_from_stores(session)
    changed = 0
    by_game = _playtime_by_game(session)
    record_store_deltas(session, {gid: m for gid, (_, m) in by_game.items()})
    for game_id, (_, minutes) in by_game.items():
        entry = session.exec(select(Entry).where(Entry.game_id == game_id)).first()
        if entry is None or entry.playtime_source == "manual":
            continue
        hours = round(minutes / 60, 1)
        if hours > (entry.hours_played or 0) + 0.05:
            entry.hours_played = hours
            touch(entry)
            session.add(entry)
            changed += 1
    return changed


def store_playtime(session: Session, game_id: int) -> Optional[dict]:
    """{"store": "steam" | "psn" | "steam,psn", "hours": 12.5} o None si ninguna tienda tiene horas de ese juego."""
    rows = session.exec(
        select(StoreGame).where(StoreGame.game_id == game_id, StoreGame.playtime_minutes != None)  # noqa: E711
    ).all()
    if not rows:
        return None
    names = []
    for r in rows:
        if r.store not in names:
            names.append(r.store)
    return {"store": ",".join(names), "hours": round(sum(r.playtime_minutes for r in rows) / 60, 1)}
