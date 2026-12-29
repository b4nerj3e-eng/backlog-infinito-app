"""Logros de los juegos de Relleno que los dan: WoW, WoW Forever, Guild Wars 2, Warframe y FF14.

Se guardan como un TrophySet por cuenta (juntando todos tus personajes). Las listas llegan con cada
sincronización; la descripción y el icono de WoW y FF14 se piden aparte, poco a poco o al tocar un logro.
"""
from __future__ import annotations

import asyncio
import html
import logging
import re
import time
from datetime import date
from typing import Optional
from urllib.parse import quote

import httpx
from sqlmodel import Session, select

from . import history
from .config import get_settings
from .models import TrophySet
from .stores import day_of

log = logging.getLogger(__name__)

TITLES = {"wow": "World of Warcraft", "wow_forever": "WoW Forever", "gw2": "Guild Wars 2", "warframe": "Warframe"}
# Nombres y descripciones de los logros de Warframe en español (datos públicos del juego)
WARFRAME_DATA = "https://raw.githubusercontent.com/calamity-inc/warframe-public-export-plus/senpai"
DETAILS_PER_RUN = {"wow": 300, "wow_forever": 300, "ff14": 50}


def _today() -> date:
    return day_of(time.time()) or date.today()


def _account_set(session: Session, store: str) -> Optional[TrophySet]:
    return session.exec(select(TrophySet).where(TrophySet.store == store, TrophySet.store_id == "account")).first()


def save_account(session: Session, store: str, game_id: Optional[int], items: list[dict]) -> None:
    """Guarda los logros de la cuenta sin perder lo que ya se sabía de cada uno (cada uno lleva su "id")."""
    if not items:
        return
    ts = _account_set(session, store) or TrophySet(store=store, store_id="account", name=TITLES[store])
    old = {i.get("id"): i for i in ts.items or []}
    first_time = not old
    out = []
    for new in items:
        was = old.pop(new["id"], None)
        if was:
            new = {**was, **{k: v for k, v in new.items() if v is not None}}
            days = [d for d in (was.get("day"), new.get("day")) if d]
            new["day"] = min(days) if days else None
            new["earned"] = new["earned"] or was["earned"]
        # Sin fecha en la API: si aparece conseguido entre dos sincronizaciones, es de estos días
        if store in history.NO_DATES and not first_time and new["earned"] and not (was and was["earned"]):
            new["day"] = _today().isoformat()
        out.append(new)
    out += [i for i in old.values() if i["earned"]]  # un personaje que hoy no responde no quita los suyos
    ts.game_id = game_id
    history._save_items(ts, out)
    session.add(ts)


# ---------------------------------------------------------------- WoW y WoW Forever


def _text(value) -> Optional[str]:
    if isinstance(value, dict):
        value = value.get("es_ES") or value.get("en_US") or next(iter(value.values()), None)
    return value or None


def _suffix(store: str) -> str:
    return "forever-eu" if store == "wow_forever" else "eu"


async def fetch_wow_achievements(store: str, slugs: list[str]) -> dict[str, dict]:
    """{id: {"name", "when"}} de todos tus personajes juntos, con la fecha más antigua de cada logro."""
    from .integrations import BLIZZARD_API, UA, _blizzard_auth

    out: dict[str, dict] = {}
    async with httpx.AsyncClient(timeout=60, headers=UA) as http:
        auth = await _blizzard_auth(http)
        for slug in slugs:
            r = await http.get(
                f"{BLIZZARD_API}/profile/wow/character/{slug}/achievements",
                params={"namespace": f"profile-{_suffix(store)}", "locale": "es_ES"},
                headers=auth,
            )
            if r.status_code != 200:
                log.info("%s: sin logros de un personaje (%s)", TITLES[store], r.status_code)
                continue
            merge_wow(out, r.json())
    return out


def merge_wow(out: dict[str, dict], body: dict) -> None:
    for a in body.get("achievements") or []:
        when = a.get("completed_timestamp")
        if not when:
            continue
        aid = str(a.get("id"))
        name = _text((a.get("achievement") or {}).get("name"))
        was = out.get(aid)
        if was is None or when < was["when"]:
            out[aid] = {"name": name or (was or {}).get("name"), "when": when}


async def sync_wow(session: Session, store: str, slugs: list[str], game_id: Optional[int]) -> None:
    session.commit()  # las peticiones que siguen no deben dejar la base de datos bloqueada
    got = await _fetch["wow_achievements"](store, slugs)
    items = [
        history._item(a["name"] or f"Logro {aid}", None, None, day_of(a["when"] / 1000), earned=True, id=aid) for aid, a in got.items()
    ]
    save_account(session, store, game_id, items)


async def _wow_detail(http: httpx.AsyncClient, auth: dict, store: str, aid: str) -> dict:
    from .integrations import BLIZZARD_API

    params = {"namespace": f"static-{_suffix(store)}", "locale": "es_ES"}
    r = await http.get(f"{BLIZZARD_API}/data/wow/achievement/{aid}", params=params, headers=auth)
    if r.status_code == 404:
        return {}
    r.raise_for_status()
    d = r.json()
    m = await http.get(f"{BLIZZARD_API}/data/wow/media/achievement/{aid}", params=params, headers=auth)
    assets = (m.json().get("assets") or []) if m.status_code == 200 else []
    return {
        "name": _text(d.get("name")),
        "detail": _text(d.get("description")),
        "points": d.get("points") or None,
        "category": _text((d.get("category") or {}).get("name")),
        "reward": _text(d.get("reward_description")),
        "icon": next((a.get("value") for a in assets if a.get("key") == "icon"), None),
    }


# ---------------------------------------------------------------- FF14


def parse_lodestone_detail(page: str) -> dict:
    def find(pattern: str) -> Optional[str]:
        m = re.search(pattern, page, re.S)
        return html.unescape(re.sub(r"<[^>]+>", " ", m.group(1))).strip() or None if m else None

    points = find(r'entry__achievement__number">(.*?)</p>')
    return {
        "detail": find(r'achievement__base--text">(.*?)</p>'),
        "points": int(points) if points and points.isdigit() else None,
    }


async def _ff14_detail(http: httpx.AsyncClient, cid: str, aid: str) -> dict:
    r = await http.get(f"https://eu.finalfantasyxiv.com/lodestone/character/{cid}/achievement/detail/{aid}/")
    if r.status_code == 404:
        return {}
    r.raise_for_status()
    return parse_lodestone_detail(r.text)


# ---------------------------------------------------------------- Descripciones


async def fetch_details(store: str, store_id: str, ids: list[str]) -> dict[str, dict]:
    """Descripción, icono, puntos y recompensa de cada logro. Los que fallan no vienen y se piden otro día."""
    from .integrations import UA, _blizzard_auth

    out: dict[str, dict] = {}
    async with httpx.AsyncClient(timeout=30, headers=UA) as http:
        if store == "ff14":
            for n, aid in enumerate(ids):
                if n:
                    await asyncio.sleep(history.PAUSE)
                out[aid] = await _ff14_detail(http, store_id, aid)
            return out
        auth = await _blizzard_auth(http)
        for i in range(0, len(ids), 10):
            part = ids[i : i + 10]
            got = await asyncio.gather(*(_wow_detail(http, auth, store, a) for a in part), return_exceptions=True)
            out |= {a: d for a, d in zip(part, got) if isinstance(d, dict)}
            if all(isinstance(d, Exception) for d in got):  # la API no va: no insistir
                break
    return out


async def _add_details(session: Session, set_id: int, ids: list[str]) -> None:
    ts = session.get(TrophySet, set_id)
    store, store_id = ts.store, ts.store_id
    session.commit()
    got = await _fetch["details"](store, store_id, ids)
    session.refresh(ts)
    ts.items = [{**i, **{k: v for k, v in got[i["id"]].items() if v is not None}, "asked": True} if i.get("id") in got else i for i in ts.items]
    session.add(ts)
    session.commit()


async def fill_details(session: Session) -> None:
    """Unas cuantas descripciones por sincronización, empezando por los logros más recientes."""
    for store, limit in DETAILS_PER_RUN.items():
        for ts in session.exec(select(TrophySet).where(TrophySet.store == store)).all():
            todo = sorted((i for i in ts.items or [] if i.get("id") and not i.get("asked")), key=lambda i: i.get("day") or "", reverse=True)
            if not todo:
                continue
            try:
                await _add_details(session, ts.id, [i["id"] for i in todo[:limit]])
            except Exception as exc:
                session.rollback()
                log.info("Sin descripciones de los logros de %s (%r)", store, exc)


async def item_detail(session: Session, ts: TrophySet, item_id: str) -> Optional[dict]:
    """Un logro con su descripción, pidiéndola ahora si todavía no se tenía."""
    item = next((i for i in ts.items or [] if i.get("id") == item_id), None)
    if item is None:
        return None
    if ts.store in DETAILS_PER_RUN and not item.get("asked"):
        try:
            await _add_details(session, ts.id, [item_id])
        except Exception as exc:
            session.rollback()
            log.info("Sin la descripción de un logro de %s (%r)", ts.store, exc)
        item = next((i for i in ts.items or [] if i.get("id") == item_id), item)
    return item


# ---------------------------------------------------------------- Guild Wars 2


async def fetch_gw2_achievements(known: set[str]) -> dict:
    """Tu progreso en cada logro y los datos de los que aún no se conocen. Hace falta el permiso «progression»."""
    from .integrations import GW2, UA

    headers = {"Authorization": f"Bearer {get_settings().gw2_api_key}"}
    info: dict[str, dict] = {}
    async with httpx.AsyncClient(timeout=60, headers=UA) as http:
        r = await http.get(f"{GW2}/account/achievements", headers=headers)
        r.raise_for_status()
        mine = [a for a in r.json() if a.get("done") or a.get("current")]
        need = [str(a["id"]) for a in mine if str(a["id"]) not in known]
        if need:
            r = await http.get(f"{GW2}/achievements/categories", params={"ids": "all", "lang": "es"})
            r.raise_for_status()
            category = {str(a): c for c in r.json() for a in c.get("achievements") or []}
            for i in range(0, len(need), 200):  # la API admite 200 de una vez
                r = await http.get(f"{GW2}/achievements", params={"ids": ",".join(need[i : i + 200]), "lang": "es"})
                if r.status_code == 404:  # ninguno de esos existe ya
                    continue
                r.raise_for_status()
                info |= {str(a["id"]): a | {"_category": category.get(str(a["id"])) or {}} for a in r.json()}
    return {"mine": mine, "info": info}


def gw2_items(mine: list[dict], info: dict[str, dict], old: dict[str, dict]) -> list[dict]:
    out = []
    for a in mine:
        aid = str(a["id"])
        d, was = info.get(aid), old.get(aid)
        if d is None and was is None:
            continue
        if d and {"Daily", "Weekly", "Monthly"} & set(d.get("flags") or []):  # se repiten: no son logros de verdad
            continue
        top = a.get("max") or 0
        extra = {"id": aid, "progress": [min(a.get("current") or 0, top), top] if top > 1 else None}
        if d is None:
            out.append({**was, **extra, "earned": bool(a.get("done"))})
            continue
        tiers = d.get("tiers") or []
        goal = tiers[-1].get("count") if tiers else None
        # La API deja el hueco del número: «Mata a  centauros»
        text = re.sub(r"(?<=\S)  (?=\S)", f" {goal} ", d.get("requirement") or "") if goal else d.get("requirement")
        cat = d["_category"]
        out.append(
            history._item(
                d.get("name"),
                text or d.get("description"),
                d.get("icon") or cat.get("icon"),
                None,
                earned=bool(a.get("done")),
                points=sum(t.get("points") or 0 for t in tiers) or None,
                category=cat.get("name"),
                **extra,
            )
        )
    return out


async def sync_gw2(session: Session, game_id: Optional[int]) -> None:
    ts = _account_set(session, "gw2")
    old = {i["id"]: i for i in (ts.items if ts else [])}
    session.commit()
    got = await _fetch["gw2_achievements"](set(old))
    save_account(session, "gw2", game_id, gw2_items(got["mine"], got["info"], old))


# ---------------------------------------------------------------- Warframe


async def fetch_warframe_names() -> list[dict]:
    """[{"id", "name", "detail", "need", "hidden"}] de todos los logros del juego."""
    async with httpx.AsyncClient(timeout=60) as http:
        r = await http.get(f"{WARFRAME_DATA}/ExportAchievements.json")
        r.raise_for_status()
        rows = r.json()
        r = await http.get(f"{WARFRAME_DATA}/dict.es.json")
        r.raise_for_status()
        words = r.json()
    return [
        {"id": k, "name": words[v["name"]], "detail": words.get(v.get("description")), "need": v.get("requiredCount") or 1, "hidden": bool(v.get("hidden"))}
        for k, v in rows.items()
        if v.get("name") in words  # los demás son pasos de otro logro
    ]


async def sync_warframe(session: Session, game_id: Optional[int], progress: list[dict]) -> None:
    done = {p.get("Name"): p.get("Progress") or 0 for p in progress}
    if not (done and game_id):
        return
    session.commit()
    items = []
    for a in await _fetch["warframe_names"]():
        now = min(done.get(a["id"], 0), a["need"])
        items.append(
            history._item(
                a["name"],
                a["detail"],
                None,
                None,
                earned=now >= a["need"],
                hidden=a["hidden"],
                id=a["id"],
                progress=[now, a["need"]] if a["need"] > 1 else None,
            )
        )
    save_account(session, "warframe", game_id, items)


def character_slug(realm_slug: str, name: str) -> str:
    return f"{realm_slug}/{quote(name.lower())}"


_fetch = {
    "wow_achievements": fetch_wow_achievements,
    "details": fetch_details,
    "gw2_achievements": fetch_gw2_achievements,
    "warframe_names": fetch_warframe_names,
}
