"""Tiendas: compras nuevas en Steam (avisa para que decidas si añadirlas) y horas jugadas de Steam y PlayStation."""
from __future__ import annotations

import json
import logging
import re
import time
from datetime import date, datetime, timezone
from typing import Awaitable, Callable, Optional, Union
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from sqlmodel import Session, select

from .config import get_settings
from .models import StoreGame, TrophySet, utcnow

log = logging.getLogger(__name__)
STEAM_OWNED = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/"
STEAM_LAST_PLAYED = "https://api.steampowered.com/IPlayerService/ClientGetLastPlayedTimes/v1/"
# Totales de toda la cuenta del juego, se juegue donde se juegue: ya incluyen lo de Steam y PlayStation
ACCOUNT_STORES = ("warframe", "gw2")
# Steam devuelve a veces fechas de 1970 (o casi) cuando no sabe cuándo jugaste
_STORES_EPOCH = date(2003, 9, 1)



def day_of(value: Union[int, float, str, None]) -> Optional[date]:
    """Día en tu zona horaria de una fecha UTC de las tiendas (segundos o texto ISO). None si falta o no tiene sentido."""
    if not value:
        return None
    try:
        if isinstance(value, str):
            when = datetime.fromisoformat(value.strip().replace(" ", "T"))
            when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
        else:
            when = datetime.fromtimestamp(value, timezone.utc)
        day = when.astimezone(ZoneInfo(get_settings().timezone)).date()
    except (ValueError, OverflowError, OSError, ZoneInfoNotFoundError):
        return None
    return day if day >= _STORES_EPOCH else None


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
        free = await _steam_free_games(http, {g["appid"] for g in games})
        first = await _steam_first_played(http, s.steam_api_key)
    return [
        {
            "store_id": str(g["appid"]),
            "name": g.get("name") or f"App {g['appid']}",
            "minutes": g.get("playtime_forever"),
            "recent": g.get("playtime_2weeks") or 0,
            "free": g in free,
            "first": day_of(first.get(g["appid"])),
            "last": day_of(g.get("rtime_last_played")),
        }
        for g in games + free
    ]


async def _steam_free_games(http: httpx.AsyncClient, owned: set[int]) -> list[dict]:
    """Los gratuitos a los que has jugado, que no salen con los comprados. Si falla, se sigue sin ellos."""
    s = get_settings()
    try:
        resp = await http.get(
            STEAM_OWNED,
            params={"key": s.steam_api_key, "steamid": s.steam_id, "include_appinfo": 1, "include_played_free_games": 1},
        )
        resp.raise_for_status()
        games = (resp.json().get("response") or {}).get("games") or []
        return [g for g in games if g["appid"] not in owned and g.get("playtime_forever")]
    except Exception as exc:
        log.info("Steam no da los juegos gratuitos: %r", type(exc).__name__)
        return []


async def _steam_first_played(http: httpx.AsyncClient, key: str) -> dict[int, int]:
    """{appid: primera partida} de la cuenta de la clave. Función sin documentar: si falla, se sigue sin ella."""
    try:
        resp = await http.get(STEAM_LAST_PLAYED, params={"key": key, "min_last_played": 0})
        resp.raise_for_status()
        games = (resp.json().get("response") or {}).get("games") or []
        return {g["appid"]: g["first_playtime"] for g in games if g.get("appid") and g.get("first_playtime")}
    except Exception as exc:
        log.info("Steam no da la primera partida: %r", type(exc).__name__)
        return {}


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
_psn_session: dict = {"npsso": None, "token": "", "until": 0.0}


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


async def psn_token(http: httpx.AsyncClient) -> str:
    """Token de la API de PlayStation a partir del NPSSO; se reutiliza mientras no caduque (una hora)."""
    npsso = get_settings().psn_npsso
    if _psn_session["npsso"] == npsso and _psn_session["until"] > time.time() + 300:
        return _psn_session["token"]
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
    body = r.json()
    _psn_session.update(npsso=npsso, token=body["access_token"], until=time.time() + float(body.get("expires_in") or 0))
    return body["access_token"]


async def fetch_psn_played() -> list[dict]:
    """[{"store_id": "PPSA01411_00", "name": "...", "minutes": 123}] de tus juegos de PS4/PS5 con tiempo."""
    async with httpx.AsyncClient(timeout=30, follow_redirects=False) as http:
        token = await psn_token(http)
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
                out.append(
                    {
                        "store_id": t.get("titleId") or t.get("name"),
                        "name": t.get("name") or "",
                        "minutes": iso_minutes(t.get("playDuration")),
                        "platform": plat,
                        "first": day_of(t.get("firstPlayedDateTime")),
                        "last": day_of(t.get("lastPlayedDateTime")),
                        "plays": t.get("playCount"),
                    }
                )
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


def _set_dates(row: StoreGame, g: dict) -> None:
    """Primera y última vez y número de partidas, si la tienda las da. No borra lo que ya se sabía."""
    if g.get("first"):
        row.first_played = g["first"]
    if g.get("last"):
        row.last_played = g["last"]
    if g.get("plays") is not None:
        row.play_count = int(g["plays"])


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
        _set_dates(row, g)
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
    from . import app_settings, history

    await history.sync_sets(session)
    from .models import utcnow

    app_settings.set_value(session, "stores_last_sync", utcnow().isoformat())
    session.commit()
    return new


async def sync_hours(session: Session) -> list[str]:
    """Solo las horas de Steam y PlayStation, al momento. Propone también los ratos cortos. Devuelve los fallos."""
    from .sessions import record_store_deltas

    errors = []
    for sync in (sync_steam, sync_psn):
        status["last_error"] = None
        await sync(session)
        if status["last_error"]:
            errors.append(status["last_error"])
    status["last_error"] = errors[0] if errors else None
    record_store_deltas(session, min_minutes=1)
    session.commit()
    return errors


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
            row = StoreGame(store="steam", store_id=g["store_id"], name=g["name"], baseline=first_time or bool(g.get("free")))
            new += 0 if row.baseline else 1
        if g.get("minutes") is not None:
            row.playtime_minutes = int(g["minutes"])
        row.recent_minutes = g.get("recent")
        _set_dates(row, g)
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


def _not_same(session: Session) -> set[str]:
    """Parejas "tienda:juego" que has dicho que no son el mismo."""
    from . import app_settings

    raw = app_settings.get_value(session, "stores_not_same")
    return set(json.loads(raw)) if raw else set()


def mark_not_same(session: Session, store_game_id: int, game_id: int) -> None:
    from . import app_settings

    app_settings.set_value(session, "stores_not_same", json.dumps(sorted(_not_same(session) | {f"{store_game_id}:{game_id}"})))


def _same_platform(sg: StoreGame, platforms: set[str]) -> bool:
    """Si ya dijiste dónde lo tienes, un nombre solo parecido vale únicamente en esa familia de plataformas."""
    if not platforms:
        return True
    family = ("pc", "steam") if sg.store == "steam" else ("ps4", "ps5", "playstation 4", "playstation 5")
    return any(p.startswith(family) or p == "windows pc" and sg.store == "steam" for p in platforms)


def _platforms(session: Session) -> dict[int, set[str]]:
    from .models import Copy, Entry

    out: dict[int, set[str]] = {}
    for copy, entry in session.exec(select(Copy, Entry).where(Copy.entry_id == Entry.id)).all():
        out.setdefault(entry.game_id, set()).update(p.lower() for p in (copy.platform, copy.play_platform) if p)
    return out


def link_store_games(session: Session) -> None:
    """Enlaza cada juego de la tienda con el de tu colección que se llama igual.

    Si no hay ninguno, vale el que solo cambia en la edición, el posesivo o los símbolos, siempre que sea uno solo.
    """
    from .catalog import loose_name, normalize_name
    from .models import Entry, Game

    loose_rows = session.exec(select(StoreGame).where(StoreGame.game_id == None)).all()  # noqa: E711
    if not loose_rows:
        return
    exact: dict[str, int] = {}
    loose: dict[str, set[int]] = {}
    owned = set(session.exec(select(Entry.game_id).where(Entry.in_collection == True)).all())  # noqa: E712
    for game in session.exec(select(Game).order_by(Game.id)).all():
        exact.setdefault(normalize_name(game.name), game.id)
        if game.id in owned:
            loose.setdefault(loose_name(game.name), set()).add(game.id)
    platforms = _platforms(session)
    refused = _not_same(session)
    for sg in loose_rows:
        gid = exact.get(normalize_name(sg.name)) if normalize_name(sg.name) else None
        if gid is None:
            similar = loose.get(loose_name(sg.name), set()) if loose_name(sg.name) else set()
            gid = next(iter(similar)) if len(similar) == 1 else None
            if gid is not None and not _same_platform(sg, platforms.get(gid, set())):
                gid = None
        if gid is None or f"{sg.id}:{gid}" in refused:
            continue
        sg.game_id = gid
        session.add(sg)
    session.flush()


# Palabras que no ayudan a saber si dos nombres son el mismo juego
_FILLER = {"the", "of", "and", "a", "an", "de", "la", "el", "los", "las", "y", "edition", "remastered", "remaster", "remake", "hd"}


def _likeness(a: str, b: str) -> float:
    """Parecido entre dos nombres (0..1) por las palabras que comparten."""
    x, y = set(a.split()) - _FILLER, set(b.split()) - _FILLER
    return len(x & y) / len(x | y) if x and y else 0.0


def _unlinked(session: Session) -> list[StoreGame]:
    return list(
        session.exec(select(StoreGame).where(StoreGame.game_id == None, StoreGame.playtime_minutes > 0)).all()  # noqa: E711
    )


def proposals(session: Session) -> list[tuple]:
    """Juegos de tu colección sin horas y el de Steam o PlayStation que podría ser: [(Game, Entry, StoreGame)]."""
    from .catalog import hidden_game_ids, loose_name
    from .models import Entry, Game, Status

    free = [(sg, loose_name(sg.name)) for sg in _unlinked(session)]
    if not free:
        return []
    refused = _not_same(session)
    skip = hidden_game_ids(session) | {
        gid for gid in session.exec(select(StoreGame.game_id).where(StoreGame.game_id != None)).all()  # noqa: E711
    }
    out = []
    rows = session.exec(select(Game, Entry).where(Entry.game_id == Game.id, Entry.in_collection == True)).all()  # noqa: E712
    for game, entry in rows:
        if game.id in skip or entry.hours_played:
            continue
        key = loose_name(game.name)
        best = max(
            ((_likeness(key, name), sg.playtime_minutes, sg) for sg, name in free if f"{sg.id}:{game.id}" not in refused),
            key=lambda t: t[:2],
            default=None,
        )
        if best and best[0] >= 0.6:
            out.append((game, entry, best[2]))
    done = (Status.terminado, Status.completado)
    out.sort(key=lambda t: (t[1].status not in done, t[0].name.lower()))
    return out


def options_for(session: Session, name: str) -> list[StoreGame]:
    """Los de las tiendas con horas y sin enlazar, primero los que más se parecen."""
    from .catalog import loose_name

    key = loose_name(name)
    return sorted(_unlinked(session), key=lambda sg: (-_likeness(key, loose_name(sg.name)), sg.name.lower()))


def link(session: Session, sg: StoreGame, game_id: int) -> None:
    """Lo has elegido tú: ese juego de la tienda es este, y sus horas valen."""
    from . import app_settings
    from .catalog import get_or_create_entry
    from .models import Game

    pair = f"{sg.id}:{game_id}"
    app_settings.set_value(session, "stores_not_same", json.dumps(sorted(_not_same(session) - {pair})))
    sg.game_id = game_id
    session.add(sg)
    entry = get_or_create_entry(session, session.get(Game, game_id))
    entry.playtime_source = None
    session.add(entry)
    sg.seen_minutes = sg.playtime_minutes  # las horas antiguas no son una sesión de hoy
    session.flush()
    apply_playtime(session)
    from . import history

    history.link_sets(session)


def unlink(session: Session, game_id: int) -> None:
    """Quita el enlace con las tiendas y, si las horas venían de ahí, también las horas."""
    from .models import Entry

    before = store_playtime(session, game_id)
    for sg in session.exec(select(StoreGame).where(StoreGame.game_id == game_id)).all():
        mark_not_same(session, sg.id, game_id)
        for ts in session.exec(select(TrophySet).where(TrophySet.game_id == game_id, TrophySet.store == sg.store)).all():
            if ts.store_id in (sg.store_id, sg.trophy_set):
                ts.game_id = None
                session.add(ts)
        sg.game_id = None
        session.add(sg)
    entry = session.exec(select(Entry).where(Entry.game_id == game_id)).first()
    if before and entry and entry.playtime_source != "manual" and abs((entry.hours_played or 0) - before["hours"]) < 0.06:
        entry.hours_played = 0
        session.add(entry)
    session.flush()


def suggest_game(session: Session, sg: StoreGame):
    """El juego de tu colección que más se parece a uno de la tienda sin enlazar, o None."""
    from .catalog import hidden_game_ids, loose_name
    from .models import Entry, Game

    refused = _not_same(session)
    skip = hidden_game_ids(session)
    key = loose_name(sg.name)
    rows = session.exec(select(Game).join(Entry, Entry.game_id == Game.id).where(Entry.wishlist == False)).all()  # noqa: E712
    scored = [(_likeness(key, loose_name(g.name)), -g.id, g) for g in rows if g.id not in skip and f"{sg.id}:{g.id}" not in refused]
    best = max(scored, key=lambda t: t[:2], default=None)
    return best[2] if best and best[0] >= 0.6 else None


def _total(rows: list[StoreGame], minutes: Callable[[StoreGame], int]) -> int:
    """Minutos de un juego: se suman las tiendas, salvo que haya un total de la cuenta, que ya las incluye."""
    account = sum(minutes(r) for r in rows if r.store in ACCOUNT_STORES)
    return max(account, sum(minutes(r) for r in rows if r.store not in ACCOUNT_STORES))


def _playtime_by_game(session: Session) -> dict[int, list[StoreGame]]:
    """Lo que tiene cada juego en las tiendas, con sus horas."""
    out: dict[int, list[StoreGame]] = {}
    for sg in session.exec(
        select(StoreGame).where(StoreGame.game_id != None, StoreGame.playtime_minutes != None)  # noqa: E711
    ).all():
        out.setdefault(sg.game_id, []).append(sg)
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
    """Pone en cada juego las horas de sus tiendas, salvo los que tienes en modo manual.

    No baja las horas, salvo las que salieron de contar dos veces lo mismo.
    """
    from .catalog import touch
    from .models import Entry

    from .sessions import record_store_deltas

    link_store_games(session)
    fill_platforms_from_stores(session)
    changed = 0
    by_game = _playtime_by_game(session)
    # Lo que se sumaba antes en juegos con total de cuenta: contaba dos veces lo de Steam y PlayStation
    doubled = {
        gid: round(sum(r.seen_minutes or 0 for r in rows) / 60, 1)
        for gid, rows in by_game.items()
        if len(rows) > 1 and any(r.store in ACCOUNT_STORES for r in rows)
    }
    record_store_deltas(session)
    for game_id, rows in by_game.items():
        minutes = _total(rows, lambda r: r.playtime_minutes)
        entry = session.exec(select(Entry).where(Entry.game_id == game_id)).first()
        if entry is None or entry.playtime_source == "manual":
            continue
        hours = round(minutes / 60, 1)
        was = entry.hours_played or 0
        if hours > was + 0.05 or hours < was and abs(was - doubled.get(game_id, -1)) < 0.06:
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
    return {"store": ",".join(names), "hours": round(_total(rows, lambda r: r.playtime_minutes) / 60, 1)}
