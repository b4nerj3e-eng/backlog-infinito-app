"""Tu historial con cada juego: cuándo empezaste, última vez, trofeos y logros con su fecha.

Fuentes: PlayStation (trofeos de PS3, PS4, PS5 y Vita), Steam (logros), RetroAchievements y FF14 (Lodestone).
Va en dos tiempos: `sync_sets` lee los resúmenes con pocas peticiones y `fill_lists` baja después, sin prisa, la
lista de cada juego que haya cambiado. Nada de esto toca lo que hayas puesto a mano: las fechas de fin solo se proponen.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
from collections import Counter
from datetime import date
from typing import Optional

import httpx
from sqlmodel import Session, select

from . import app_settings
from .catalog import hidden_game_ids, loose_name, normalize_name, only_year_known
from .config import get_settings
from .models import Entry, Game, PlaySession, Status, StoreGame, TrophySet
from .stores import day_of, psn_configured, psn_token, steam_configured

log = logging.getLogger(__name__)

PSN_TROPHIES = "https://m.np.playstation.com/api/trophy/v1"
STEAM_STATS = "https://api.steampowered.com/ISteamUserStats"
STEAM_ICONS = "https://steamcdn-a.akamaihd.net/steamcommunity/public/images/apps"
RETRO_MEDIA = "https://media.retroachievements.org"
GRADES = ("platinum", "gold", "silver", "bronze")
FINISHED = (Status.terminado, Status.completado)

# PlayStation pide no pasar de unas 300 peticiones cada 15 minutos
PAUSE = 1.0
LISTS_PER_RUN = 100  # de cada sitio
# Los de los MMO los trae su propia sincronización (mmo_trophies.py) y se guardan juntando todos los personajes
MMO = ("ff14", "wow", "wow_forever", "gw2", "warframe")
NO_DATES = ("gw2", "warframe")  # su API no dice cuándo: vale el día en que se vieron conseguidos
status: dict = {"error": None}
_filling = threading.Lock()


# ---------------------------------------------------------------- PlayStation


async def _psn_get(http: httpx.AsyncClient, path: str, params: dict) -> dict:
    token = await psn_token(http)
    headers = {"Authorization": f"Bearer {token}", "Accept-Language": "es-ES"}
    r = await http.get(f"{PSN_TROPHIES}{path}", params=params, headers=headers)
    r.raise_for_status()
    return r.json()


async def fetch_psn_sets() -> list[dict]:
    """Todas tus listas de trofeos (de PS3 en adelante), con cuántos llevas de cada."""
    out: list[dict] = []
    async with httpx.AsyncClient(timeout=30) as http:
        offset = 0
        while True:
            body = await _psn_get(http, "/users/me/trophyTitles", {"limit": 200, "offset": offset})
            titles = body.get("trophyTitles") or []
            out.extend(titles)
            offset = body.get("nextOffset") or 0
            if not titles or not offset:
                return out


async def fetch_psn_title_sets(title_ids: list[str]) -> dict[str, str]:
    """{"CUSA00419_00": "NPWR05818_00"}: qué lista de trofeos es la de cada juego (vacía si no tiene)."""
    out: dict[str, str] = {}
    async with httpx.AsyncClient(timeout=30) as http:
        for i in range(0, len(title_ids), 5):  # la API admite cinco de una vez
            body = await _psn_get(http, "/users/me/titles/trophyTitles", {"npTitleIds": ",".join(title_ids[i : i + 5])})
            for t in body.get("titles") or []:
                sets = t.get("trophyTitles") or []
                out[t.get("npTitleId")] = (sets[0].get("npCommunicationId") or "") if sets else ""
    return out


async def fetch_psn_list(set_id: str, service: Optional[str]) -> list[dict]:
    params = {"npServiceName": service or "trophy", "limit": 500}
    async with httpx.AsyncClient(timeout=30) as http:
        names = await _psn_get(http, f"/npCommunicationIds/{set_id}/trophyGroups/all/trophies", params)
        mine = await _psn_get(http, f"/users/me/npCommunicationIds/{set_id}/trophyGroups/all/trophies", params)
    return psn_items(names, mine)


def _progress(now, goal) -> Optional[list[int]]:
    try:
        return [int(now or 0), int(goal)] if goal and int(goal) > 1 else None
    except (TypeError, ValueError):
        return None


def psn_items(names: dict, mine: dict) -> list[dict]:
    earned = {t.get("trophyId"): t for t in mine.get("trophies") or []}
    out = []
    for t in names.get("trophies") or []:
        me = earned.get(t.get("trophyId")) or {}
        day = day_of(me.get("earnedDateTime")) if me.get("earned") else None
        out.append(
            _item(
                t.get("trophyName"),
                t.get("trophyDetail"),
                t.get("trophyIconUrl"),
                day,
                earned=bool(me.get("earned")),
                type=t.get("trophyType"),
                hidden=t.get("trophyHidden"),
                dlc=t.get("trophyGroupId") not in (None, "default"),
                rarity=me.get("trophyEarnedRate"),
                progress=_progress(me.get("progress"), t.get("trophyProgressTargetValue")),  # solo en PS5
                reward=t.get("trophyRewardName"),
            )
        )
    return out


# ---------------------------------------------------------------- Steam


class SteamPrivate(RuntimeError):
    pass


async def fetch_steam_list(appid: str) -> list[dict]:
    s = get_settings()
    async with httpx.AsyncClient(timeout=30) as http:
        r = await http.get(
            f"{STEAM_STATS}/GetPlayerAchievements/v1/",
            params={"key": s.steam_api_key, "steamid": s.steam_id, "appid": appid, "l": "spanish"},
        )
        if r.status_code == 403:
            if "public" in r.text.lower():
                raise SteamPrivate("Steam no deja ver tus logros: pon «Detalles de los juegos» en público en la privacidad de tu perfil de Steam.")
            raise RuntimeError("Steam rechaza la clave al pedir los logros: revisa STEAM_API_KEY y STEAM_ID en el .env del servidor.")
        if r.status_code == 400:  # el juego no tiene logros
            return []
        r.raise_for_status()
        mine = (r.json().get("playerstats") or {}).get("achievements") or []
        if not mine:
            return []
        schema, rates = [], {}
        r = await http.get(f"{STEAM_STATS}/GetSchemaForGame/v2/", params={"key": s.steam_api_key, "appid": appid, "l": "spanish"})
        if r.status_code == 200:
            schema = ((r.json().get("game") or {}).get("availableGameStats") or {}).get("achievements") or []
        r = await http.get(f"{STEAM_STATS}/GetGlobalAchievementPercentagesForApp/v2/", params={"gameid": appid})
        if r.status_code == 200:
            rows = (r.json().get("achievementpercentages") or {}).get("achievements") or []
            rates = {a.get("name"): a.get("percent") for a in rows}
    return steam_items(appid, mine, schema, rates)


def steam_items(appid: str, mine: list[dict], schema: list[dict], rates: dict) -> list[dict]:
    info = {a.get("name"): a for a in schema}
    out = []
    for a in mine:
        key = a.get("apiname")
        d = info.get(key) or {}
        done = bool(a.get("achieved"))
        icon = d.get("icon") if done else d.get("icongray") or d.get("icon")
        if icon and not icon.startswith("http"):
            icon = f"{STEAM_ICONS}/{appid}/{icon}"
        out.append(
            _item(
                d.get("displayName") or a.get("name") or key,
                a.get("description") or d.get("description"),
                icon,
                day_of(a.get("unlocktime")) if done else None,
                earned=done,
                hidden=bool(d.get("hidden")),
                rarity=rates.get(key),
            )
        )
    return out


# ---------------------------------------------------------------- RetroAchievements


async def fetch_retro_list(ra_id: str) -> dict:
    s = get_settings()
    async with httpx.AsyncClient(timeout=30, headers={"User-Agent": "BacklogInfinito/1.0"}) as http:
        r = await http.get(
            "https://retroachievements.org/API/API_GetGameInfoAndUserProgress.php",
            params={"u": s.ra_user, "y": s.ra_api_key, "g": ra_id, "a": 1},
        )
        r.raise_for_status()
        return r.json()


def retro_items(data: dict) -> list[dict]:
    raw = data.get("Achievements") or {}
    rows = list(raw.values()) if isinstance(raw, dict) else raw
    rows.sort(key=lambda a: (a.get("DisplayOrder") or 0, a.get("ID") or 0))
    players = data.get("NumDistinctPlayers") or 0
    out = []
    for a in rows:
        when = a.get("DateEarned") or a.get("DateEarnedHardcore")
        badge = a.get("BadgeName")
        out.append(
            _item(
                a.get("Title"),
                a.get("Description"),
                f"{RETRO_MEDIA}/Badge/{badge}{'' if when else '_lock'}.png" if badge else None,
                day_of(when),
                earned=bool(when),
                # El que marca el final del juego lo dice la propia web
                type="win" if a.get("type") == "win_condition" else None,
                rarity=round(100 * (a.get("NumAwarded") or 0) / players, 1) if players else None,
                points=a.get("Points") or None,
                missable=True if a.get("type") == "missable" else None,
            )
        )
    return out


# ---------------------------------------------------------------- Guardar


def _item(name, detail, icon, day: Optional[date], *, earned: bool, type=None, hidden=False, dlc=False, rarity=None, **extra) -> dict:
    """`extra`: id, points, progress [llevas, hacen falta], category, reward o missable, si el sitio los da."""
    try:
        rarity = round(float(rarity), 1) if rarity not in (None, "") else None
    except (TypeError, ValueError):
        rarity = None
    return {
        "name": name or "?",
        "detail": detail or None,
        "icon": icon,
        "type": type,
        "hidden": bool(hidden),
        "dlc": bool(dlc),
        "rarity": rarity,
        "earned": earned,
        "day": day.isoformat() if day else None,
        **{k: v for k, v in extra.items() if v is not None},
    }


def _save_items(ts: TrophySet, items: list[dict]) -> None:
    ts.items = items
    ts.earned = sum(1 for i in items if i["earned"])
    if ts.store not in MMO or ts.store == "warframe":  # de los demás MMO solo llegan los conseguidos
        ts.total = len(items)
    ts.days = dict(sorted(Counter(i["day"] for i in items if i["day"]).items()))
    if ts.days:
        ts.first_on = date.fromisoformat(min(ts.days))
        ts.last_on = date.fromisoformat(max(ts.days))
    ts.fetched = ts.signature


def _sets(session: Session, store: str) -> dict[str, TrophySet]:
    return {t.store_id: t for t in session.exec(select(TrophySet).where(TrophySet.store == store)).all()}


async def sync_sets(session: Session) -> None:
    """Resumen de trofeos de PlayStation y qué juegos de Steam hay que mirar. Un fallo aquí no afecta a las horas."""
    status["error"] = None
    try:
        await _sync_psn_sets(session)
        session.commit()
    except Exception as exc:
        session.rollback()
        log.warning("No pude leer los trofeos de PlayStation: %r", exc)
        status["error"] = f"Trofeos de PlayStation: {exc or type(exc).__name__}"[:200]
    _steam_sets(session)
    link_sets(session)
    session.commit()


async def _sync_psn_sets(session: Session) -> None:
    if not psn_configured():
        return
    rows = _sets(session, "psn")
    for t in await _fetch["psn_sets"]():
        sid = t.get("npCommunicationId")
        if not sid:
            continue
        ts = rows.get(sid) or TrophySet(store="psn", store_id=sid, name="")
        ts.name = (t.get("trophyTitleName") or "").strip() or sid
        ts.service = t.get("npServiceName")
        ts.platform = (t.get("trophyTitlePlatform") or "").replace("PSVITA", "PS Vita").replace(",", ", ")
        got, defined = t.get("earnedTrophies") or {}, t.get("definedTrophies") or {}
        ts.counts = {g: [got.get(g) or 0, defined.get(g) or 0] for g in GRADES}
        ts.earned = sum(v[0] for v in ts.counts.values())
        ts.total = sum(v[1] for v in ts.counts.values())
        ts.last_on = day_of(t.get("lastUpdatedDateTime")) if ts.earned else None
        ts.signature = f"{t.get('trophySetVersion')}|{t.get('lastUpdatedDateTime')}|{ts.earned}"
        rows[sid] = ts
        session.add(ts)
    session.commit()  # sin dejar la base de datos bloqueada durante las peticiones que siguen
    # A qué lista corresponde cada juego de PS4 y PS5 que ya está enlazado con tu colección
    ask = [
        g
        for g in session.exec(select(StoreGame).where(StoreGame.store == "psn", StoreGame.game_id != None)).all()  # noqa: E711
        if g.trophy_set is None or (g.trophy_set == "" and g.last_played and (date.today() - g.last_played).days <= 7)
    ]
    if ask:
        found = await _fetch["psn_title_sets"]([g.store_id for g in ask])
        for g in ask:
            if g.store_id in found:
                g.trophy_set = found[g.store_id]
                session.add(g)
    session.flush()


def _steam_sets(session: Session) -> None:
    if not steam_configured():
        return
    rows = _sets(session, "steam")
    for g in session.exec(select(StoreGame).where(StoreGame.store == "steam", StoreGame.game_id != None)).all():  # noqa: E711
        if not g.playtime_minutes:
            continue
        ts = rows.get(g.store_id) or TrophySet(store="steam", store_id=g.store_id, name=g.name, platform="PC")
        ts.signature = f"{g.playtime_minutes}|{g.last_played or ''}"
        session.add(ts)
    session.flush()


def _refused(session: Session) -> set[str]:
    raw = app_settings.get_value(session, "trophies_not_same")
    return set(json.loads(raw)) if raw else set()


_FAMILIES = {"PS3": "ps3", "PS4": "ps4/5", "PS5": "ps4/5", "PS Vita": "vita", "PSPC": "pc"}


def _families(platforms) -> set[str]:
    out = set()
    for p in platforms:
        p = (p or "").lower()
        if "vita" in p:
            out.add("vita")
        elif p in ("ps3", "playstation 3"):
            out.add("ps3")
        elif p in ("ps4", "ps5", "playstation 4", "playstation 5"):
            out.add("ps4/5")
        elif p.startswith(("pc", "steam", "windows")):
            out.add("pc")
        elif p:
            out.add("otra")
    return out


def link_sets(session: Session) -> None:
    """Une cada lista de trofeos con su juego: por la tienda si está enlazado y, si no, por nombre y plataforma."""
    from .stores import _platforms

    refused = _refused(session)
    by_set: dict[tuple[str, str], int] = {}
    for g in session.exec(select(StoreGame).where(StoreGame.game_id != None)).all():  # noqa: E711
        key = g.trophy_set if g.store == "psn" else g.store_id
        if key:
            by_set.setdefault((g.store, key), g.game_id)
    loose_sets = []
    for ts in session.exec(select(TrophySet).where(TrophySet.store.in_(("psn", "steam")))).all():
        gid = by_set.get((ts.store, ts.store_id))
        if gid and f"{ts.id}:{gid}" not in refused:
            if ts.game_id != gid:
                ts.game_id = gid
                session.add(ts)
        elif ts.game_id is None and ts.store == "psn":
            loose_sets.append(ts)
    if loose_sets:
        # PS3 y Vita no dan horas: solo se pueden reconocer por el nombre
        names: dict[str, set[int]] = {}
        exact: dict[str, set[int]] = {}
        rows = session.exec(select(Game).join(Entry, Entry.game_id == Game.id).where(Entry.in_collection == True)).all()  # noqa: E712
        for game in rows:
            exact.setdefault(normalize_name(game.name), set()).add(game.id)
            names.setdefault(loose_name(game.name), set()).add(game.id)
        platforms = _platforms(session)
        for ts in loose_sets:
            title = re.sub(r"\s*(trophies|trofeos|trophy set|conjunto de trofeos)\s*$", "", ts.name, flags=re.I)
            hits = exact.get(normalize_name(title)) or names.get(loose_name(title)) or set()
            mine = {_FAMILIES.get(p.strip(), "otra") for p in (ts.platform or "").split(",")}
            good = [
                gid
                for gid in hits
                if f"{ts.id}:{gid}" not in refused and (not platforms.get(gid) or _families(platforms[gid]) & mine)
            ]
            if len(good) == 1:
                ts.game_id = good[0]
                session.add(ts)
    session.flush()


def unlink_set(session: Session, ts: TrophySet) -> None:
    """«No son de este juego»: no se vuelven a enlazar solos."""
    app_settings.set_value(session, "trophies_not_same", json.dumps(sorted(_refused(session) | {f"{ts.id}:{ts.game_id}"})))
    ts.game_id = None
    session.add(ts)


def upsert_retro(session: Session, rows: list[dict], by_name: dict[str, Game], norm) -> None:
    """Juegos de RetroAchievements (API_GetUserCompletionProgress) que están en tu colección."""
    sets = _sets(session, "retro")
    refused = _refused(session)
    for r in rows:
        sid = str(r.get("GameID") or "")
        if not sid:
            continue
        ts = sets.get(sid)
        game = by_name.get(norm(r.get("Title") or ""))
        if ts is None:
            if game is None:
                continue
            ts = TrophySet(store="retro", store_id=sid, name=r.get("Title") or sid)
        ts.platform = r.get("ConsoleName")
        ts.earned = max(int(r.get("NumAwarded") or 0), int(r.get("NumAwardedHardcore") or 0))
        ts.total = int(r.get("MaxPossible") or 0)
        ts.award = r.get("HighestAwardKind") or None
        ts.award_on = day_of(r.get("HighestAwardDate"))
        ts.last_on = day_of(r.get("MostRecentAwardedDate")) or ts.last_on
        ts.signature = f"{ts.earned}/{ts.total}|{r.get('MostRecentAwardedDate')}|{r.get('LastPlayed') or ''}"
        if ts.game_id is None and game is not None and (ts.id is None or f"{ts.id}:{game.id}" not in refused):
            ts.game_id = game.id
        session.add(ts)
    session.flush()


# ---------------------------------------------------------------- Listas


async def fill_list(session: Session, ts: TrophySet) -> None:
    """Baja la lista de trofeos o logros de un juego."""
    if ts.store == "psn":
        _save_items(ts, await _fetch["psn_list"](ts.store_id, ts.service))
    elif ts.store == "steam":
        _save_items(ts, await _fetch["steam_list"](ts.store_id))
    elif ts.store == "retro":
        data = await _fetch["retro_list"](ts.store_id)
        _save_items(ts, retro_items(data))
        _retro_hours(session, ts, data)
    session.add(ts)
    session.commit()


def _retro_hours(session: Session, ts: TrophySet, data: dict) -> None:
    """El tiempo que cuenta RetroAchievements (en segundos), como una tienda más."""
    from .stores import apply_playtime

    seconds = data.get("UserTotalPlaytime") or 0
    if seconds < 60 or not ts.game_id:
        return
    row = session.exec(select(StoreGame).where(StoreGame.store == "retro", StoreGame.store_id == ts.store_id)).first()
    if row is None:
        row = StoreGame(store="retro", store_id=ts.store_id, name=ts.name, platform=ts.platform, baseline=True)
    row.game_id = ts.game_id
    row.playtime_minutes = round(seconds / 60)
    row.first_played, row.last_played = ts.first_on, ts.last_on
    session.add(row)
    session.flush()
    apply_playtime(session)


def _needs_list(ts: TrophySet) -> bool:
    return ts.game_id is not None and ts.store not in MMO and ts.total != 0 and ts.fetched != (ts.signature or "")


def _todo(session: Session, limit: int) -> list[int]:
    """Listas por bajar, primero las de lo jugado hace menos y alternando sitios, para que ninguno espere a que acabe otro."""
    played = {
        (g.store, g.store_id): g.last_played
        for g in session.exec(select(StoreGame).where(StoreGame.store == "steam", StoreGame.last_played != None)).all()  # noqa: E711
    }
    by_store: dict[str, list[TrophySet]] = {}
    for t in session.exec(select(TrophySet).where(TrophySet.game_id != None)).all():  # noqa: E711
        if _needs_list(t):
            by_store.setdefault(t.store, []).append(t)
    turns = []
    for rows in by_store.values():
        # De Steam no se sabe el último logro hasta bajar la lista: vale la última partida
        rows.sort(key=lambda t: t.last_on or played.get((t.store, t.store_id)) or date.min, reverse=True)
        turns += [(i, t.store, t.id) for i, t in enumerate(rows[:limit])]
    return [tid for _, _, tid in sorted(turns)]


async def fill_lists(session: Session, limit: int = LISTS_PER_RUN) -> int:
    """Baja las listas que faltan o han cambiado, primero las de lo que has jugado hace menos."""
    if not _filling.acquire(blocking=False):
        return 0
    done = 0
    try:
        ids, skip = _todo(session, limit), set()
        for tid in ids:
            ts = session.get(TrophySet, tid)
            if ts is None or ts.store in skip:
                continue
            store, name = ts.store, ts.name
            try:
                await fill_list(session, ts)
                done += 1
            except Exception as exc:
                session.rollback()
                log.warning("No pude leer los logros de %s: %r", name, exc)
                code = getattr(getattr(exc, "response", None), "status_code", None)
                if isinstance(exc, RuntimeError) or code in (401, 403, 429):  # va a fallar igual con los demás
                    skip.add(store)
                elif code in (400, 404):  # no hay lista: no se vuelve a pedir hasta que cambie algo
                    ts = session.get(TrophySet, tid)
                    ts.fetched = ts.signature or ""
                    session.add(ts)
                    session.commit()
                if store in skip:
                    status["error"] = str(exc)[:200] if isinstance(exc, RuntimeError) else f"Logros de {store}: error {code}"
            await asyncio.sleep(PAUSE)
    finally:
        _filling.release()
    return done


def fill_lists_blocking() -> None:
    """En un hilo aparte, con su propio bucle, para no parar la API."""
    from .db import get_engine

    try:
        with Session(get_engine()) as session:
            asyncio.run(fill_lists(session))
        from . import mmo_trophies

        with Session(get_engine()) as session:
            asyncio.run(mmo_trophies.fill_details(session))
    except Exception:  # pragma: no cover
        log.exception("Fallo bajando las listas de trofeos")


async def lists_for(session: Session, game_id: int) -> list[dict]:
    """Trofeos y logros de un juego uno a uno. Si aún no se han bajado, se piden ahora."""
    out = []
    for ts in _by_game(session, game_id):
        error = None
        if _needs_list(ts):
            tid = ts.id
            try:
                await fill_list(session, ts)
            except Exception as exc:
                session.rollback()
                ts = session.get(TrophySet, tid)
                error = str(exc) if isinstance(exc, RuntimeError) else "No se pudo leer la lista ahora mismo."
        if ts.total == 0 and not error:  # resulta que ese juego no tiene logros
            continue
        # Los conseguidos primero, del más nuevo al más viejo; el resto, en el orden del juego
        items = sorted(ts.items or [], key=lambda i: (not i["earned"], -date.fromisoformat(i["day"]).toordinal() if i["day"] else 0))
        out.append({**set_out(ts), "items": items, "error": error})
    return out


# ---------------------------------------------------------------- Para la app


def _by_game(session: Session, game_id: int) -> list[TrophySet]:
    rows = session.exec(select(TrophySet).where(TrophySet.game_id == game_id)).all()
    return sorted((t for t in rows if t.total != 0 or t.earned), key=lambda t: (-(t.last_on or date.min).toordinal(), t.id))


def set_out(ts: TrophySet) -> dict:
    url = None
    if ts.store == "retro":
        url = f"https://retroachievements.org/game/{ts.store_id}"
    elif ts.store == "steam":
        url = f"https://steamcommunity.com/stats/{ts.store_id}/achievements"
    elif ts.store == "ff14":
        url = f"https://eu.finalfantasyxiv.com/lodestone/character/{ts.store_id}/achievement/"
    return {
        "id": ts.id,
        "store": ts.store,
        "name": ts.name,
        "platform": ts.platform,
        "earned": ts.earned,
        "total": ts.total,
        "counts": ts.counts or {},
        "award": ts.award,
        "first_on": ts.first_on,
        "last_on": ts.last_on,
        "url": url,
    }


def sets_out(session: Session, game_id: int) -> list[dict]:
    # Los de Steam no se saben hasta bajar la lista: van sin total y la ficha la pide al abrirse
    return [set_out(t) for t in _by_game(session, game_id)]


SOURCES = {"psn": "PlayStation", "steam": "Steam", "gw2": "Guild Wars 2", "warframe": "Warframe", "wow": "World of Warcraft", "wow_forever": "WoW Forever", "retro": "RetroAchievements", "ff14": "Lodestone"}


def game_history(session: Session, game_id: int, entry: Optional[Entry] = None) -> dict:
    """Cuándo empezaste, la última vez y cuántas partidas, con de dónde sale cada dato."""
    first: list[tuple[date, str]] = []
    last: list[date] = []
    plays = 0
    for g in session.exec(select(StoreGame).where(StoreGame.game_id == game_id)).all():
        if g.first_played and g.store != "retro":  # la de RetroAchievements es la del primer logro
            first.append((g.first_played, SOURCES.get(g.store, g.store)))
        if g.last_played:
            last.append(g.last_played)
        plays += g.play_count or 0
    for ts in session.exec(select(TrophySet).where(TrophySet.game_id == game_id)).all():
        if ts.first_on and ts.store not in NO_DATES:
            first.append((ts.first_on, "primer trofeo" if ts.store == "psn" else "primer logro"))
        if ts.last_on:
            last.append(ts.last_on)
    days = session.exec(select(PlaySession.day).where(PlaySession.game_id == game_id, PlaySession.confirmed == True)).all()  # noqa: E712
    if days:
        first.append((min(days), "primera sesión"))
        last.append(max(days))
    started = min(first, key=lambda f: f[0], default=None)
    if entry is not None and entry.started_on:
        started = (entry.started_on, "manual")
    return {
        "started_on": started[0] if started else None,
        "started_from": started[1] if started else None,
        "last_on": max(last, default=None),
        "plays": plays or None,
    }


# ---------------------------------------------------------------- Fechas de fin propuestas

# «Completa la historia», «Termina el juego», «Beat the game»... pero no un capítulo ni una misión suelta
_STORY = re.compile(
    r"\b(complet|termin|acab|finali[zc]|super|pas)\w*\s+((el|la|tu|toda|modo|principal)\s+){0,3}(historia|juego|aventura|campaña|trama)\b"
    r"|\b(complet|finish|beat|clear)\w*\s+((the|your|main|entire|whole)\s+){0,3}(game|story|campaign|main quest|adventure)\b"
    r"|\b(cr[eé]ditos finales|roll credits|watch\w* the (credits|ending)|reach\w* the (credits|ending)|final verdadero|true ending|"
    r"(derrota|vence)\w* al? jefe final|(defeat|beat)\w* the final boss)\b",
    re.I,
)
_NOT_STORY = re.compile(
    r"cap[ií]tulo|chapter|pr[oó]logo|prologue|secundari|\bside\b|misi[oó]n|mission|\bacto\b|\bact\b|mitad|\bhalf|tutorial|"
    r"\bpart(e)?\s+\d|%|\d+\s+(veces|times)|todas las historias|all stories|\bmini",
    re.I,
)


def is_story_end(item: dict) -> bool:
    if item.get("type") == "win":
        return True
    if item.get("dlc") or item.get("type") == "platinum":
        return False
    text = f"{item.get('name') or ''}. {item.get('detail') or ''}"
    return bool(_STORY.search(text)) and not _NOT_STORY.search(text)


def finish_guess(sets: list[TrophySet], last_played: Optional[date], year: Optional[int]) -> Optional[tuple[date, str]]:
    """El día en que seguramente lo terminaste, y por qué. Con `year`, solo valen fechas de ese año."""

    def fits(day: Optional[date]) -> bool:
        return day is not None and (year is None or day.year == year)

    story = [(date.fromisoformat(i["day"]), i["name"]) for t in sets for i in t.items or [] if i.get("day") and is_story_end(i)]
    story = [s for s in story if fits(s[0])]
    if story:
        day, name = min(story)
        return day, f"Ese día sacaste «{name}»"
    awards = [t.award_on for t in sets if t.award and fits(t.award_on)]
    if awards:
        return min(awards), "RetroAchievements lo da por terminado ese día"
    days = [(date.fromisoformat(d)) for t in sets if t.store not in MMO for d in t.days or {}]
    days = [d for d in days if fits(d)]
    if days:
        return max(days), "Último trofeo o logro" + (f" de {year}" if year else "")
    if fits(last_played):
        return last_played, "Última vez que lo abriste"
    return None


def _finish_refused(session: Session) -> set[int]:
    raw = app_settings.get_value(session, "finish_refused")
    return set(json.loads(raw)) if raw else set()


def refuse_finish(session: Session, game_id: int) -> None:
    app_settings.set_value(session, "finish_refused", json.dumps(sorted(_finish_refused(session) | {game_id})))


def finish_proposals(session: Session) -> list[tuple[Game, Entry, date, str]]:
    """Terminados sin fecha, o de los que solo se sabe el año, con el día que sale de tus trofeos y tiendas."""
    skip = _finish_refused(session) | hidden_game_ids(session)
    rows = [
        (g, e)
        for g, e in session.exec(select(Game, Entry).where(Entry.game_id == Game.id, Entry.status.in_(FINISHED))).all()
        if g.id not in skip and (e.completion_date is None or only_year_known(e.completion_date))
    ]
    if not rows:
        return []
    ids = [g.id for g, _ in rows]
    sets: dict[int, list[TrophySet]] = {}
    for ts in session.exec(select(TrophySet).where(TrophySet.game_id.in_(ids))).all():
        sets.setdefault(ts.game_id, []).append(ts)
    last: dict[int, date] = {}
    for sg in session.exec(select(StoreGame).where(StoreGame.game_id.in_(ids), StoreGame.last_played != None)).all():  # noqa: E711
        last[sg.game_id] = max(sg.last_played, last.get(sg.game_id, sg.last_played))
    out = []
    for g, e in rows:
        mine = sets.get(g.id, [])
        if not status["error"] and any(_needs_list(t) for t in mine):  # aún falta su lista: mejor esperar que proponer un día peor
            continue
        guess = finish_guess(mine, last.get(g.id), e.completion_date.year if e.completion_date else None)
        if guess and guess[0] != e.completion_date:
            out.append((g, e, *guess))
    out.sort(key=lambda r: r[2], reverse=True)
    return out


# ---------------------------------------------------------------- Resumen


def trophies_by_day(session: Session) -> list[tuple[int, dict]]:
    """[(game_id, {"2024-05-03": 2})] de lo enlazado con tu colección."""
    rows = session.exec(select(TrophySet.game_id, TrophySet.days).where(TrophySet.game_id != None)).all()  # noqa: E711
    return [(gid, days) for gid, days in rows if days]


def summary(session: Session, recent: int = 8) -> dict:
    """Totales por sitio y lo último que has conseguido."""
    sets = session.exec(select(TrophySet).where(TrophySet.earned > 0)).all()
    stores = []
    for key in ("psn", "steam", "retro", *MMO):
        mine = [t for t in sets if t.store == key]
        if mine:
            stores.append(
                {
                    "store": key,
                    "earned": sum(t.earned for t in mine),
                    "games": len(mine),
                    "complete": sum(1 for t in mine if t.total and t.earned >= t.total),
                    "counts": {g: sum((t.counts or {}).get(g, [0])[0] for t in mine) for g in GRADES} if key == "psn" else {},
                }
            )
    newest = sorted((t for t in sets if t.game_id and t.last_on and t.items), key=lambda t: t.last_on, reverse=True)[:recent]
    items = [(i["day"], t, i) for t in newest for i in t.items if i.get("day")]
    items.sort(key=lambda r: r[0], reverse=True)
    games = {t.game_id: session.get(Game, t.game_id) for t in newest}
    waiting = sum(1 for t in session.exec(select(TrophySet).where(TrophySet.game_id != None)).all() if _needs_list(t))  # noqa: E711
    return {
        "stores": stores,
        "recent": [
            {
                "game_id": t.game_id,
                "game": games[t.game_id].name,
                "store": t.store,
                "set_id": t.id,
                "url": set_out(t)["url"],
                "name": i["name"],
                "icon": i["icon"],
                "type": i["type"],
                "day": d,
                "item": i,
            }
            for d, t, i in items[:recent]
            if games.get(t.game_id)
        ],
        "waiting": waiting,
        "error": status["error"],
    }


_fetch = {
    "psn_sets": fetch_psn_sets,
    "psn_title_sets": fetch_psn_title_sets,
    "psn_list": fetch_psn_list,
    "steam_list": fetch_steam_list,
    "retro_list": fetch_retro_list,
}
