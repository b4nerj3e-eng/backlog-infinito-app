"""Progreso de MMOs desde sus APIs: FF14 (Lodestone), Guild Wars 2 y WoW (Blizzard).

Cada sincronización actualiza el seguimiento (Tracker) del juego en Relleno:
- FF14: nivel de cada clase/trabajo de tu personaje.
- GW2: temporadas y expansiones de la historia que has completado con alguno de tus personajes.
- WoW Forever: nivel de cada personaje del seguimiento (por reino y nombre).
- WoW actual: nivel, clase y nivel de objeto de los personajes que indiques.
Nunca baja un nivel ni desmarca algo que tú hayas marcado como hecho o descartado.
"""
from __future__ import annotations

import html
import logging
import re
import unicodedata
from typing import Optional
from urllib.parse import quote, unquote

import httpx
from sqlmodel import Session, select

from . import app_settings
from .config import get_settings
from .models import Game, Tracker, TrackerItem, utcnow

log = logging.getLogger(__name__)
UA = {"User-Agent": "Mozilla/5.0 (BacklogInfinito; uso personal)"}

# Ajustes editables desde la app (con valor por defecto del .env).
SETTING_KEYS = {
    "ff14_lodestone_id": "FF14_LODESTONE_ID",
    "wow_realm": "WOW_REALM",
    "wow_retail_characters": "WOW_RETAIL_CHARACTERS",
    "warframe_name": "WARFRAME_NAME",
    "warframe_platform": "WARFRAME_PLATFORM",
    "hsr_uid": "HSR_UID",
}


def setting(session: Session, key: str) -> str:
    import os

    return (app_settings.get_value(session, key) or os.environ.get(SETTING_KEYS[key], "")).strip()


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _tracker(session: Session, *names: str, kind: Optional[str] = None) -> Optional[Tracker]:
    wanted = [_norm(n) for n in names]
    for t in session.exec(select(Tracker).where(Tracker.archived == False)).all():  # noqa: E712
        game = session.get(Game, t.game_id)
        title = _norm(t.title or (game.name if game else ""))
        if any(w in title for w in wanted) and (kind is None or t.kind == kind):
            return t
    return None


def _items(session: Session, tracker: Tracker) -> list[TrackerItem]:
    return list(session.exec(select(TrackerItem).where(TrackerItem.tracker_id == tracker.id)).all())


def _set_level(session: Session, item: TrackerItem, level: int) -> bool:
    if item.level is not None and level <= item.level:
        return False
    from .today import record_level_change

    from .plans import level_steps

    record_level_change(session, item, item.level, level)
    level_steps(session, item, item.level, level)
    item.level = level
    if item.target and level >= item.target and item.status not in ("hecho", "descartado"):
        item.status = "hecho"
    item.updated_at = utcnow()
    session.add(item)
    return True


# ---------------------------------------------------------------- FF14 (Lodestone)

LODESTONE = "https://eu.finalfantasyxiv.com/lodestone/character/{id}/class_job/"
_JOB_RE = re.compile(
    r'character__job__level">([^<]*)<.*?data-tooltip="([^"]*)".*?>([^<]*)</div>',
    re.S,
)


def parse_lodestone(page: str) -> list[dict]:
    """[{"name": "Paladin", "aliases": ["paladin", "gladiator"], "level": 80}] (sin las clases no desbloqueadas)."""
    out = []
    for level, tooltip, name in _JOB_RE.findall(page):
        level = level.strip()
        if not level.isdigit():
            continue
        tooltip = html.unescape(tooltip).replace("(Limited Job)", "")
        aliases = {_norm(name)} | {_norm(p) for p in tooltip.split("/") if p.strip()}
        out.append({"name": html.unescape(name).strip(), "aliases": sorted(aliases), "level": int(level)})
    return out


async def fetch_lodestone(character_id: str) -> str:
    """Página de clases y, detrás, la ficha principal (separadas por un comentario)."""
    async with httpx.AsyncClient(timeout=30, headers=UA) as http:
        r = await http.get(LODESTONE.format(id=character_id))
        r.raise_for_status()
        jobs = r.text
        main = ""
        try:
            m = await http.get(LODESTONE.format(id=character_id).replace("class_job/", ""))
            if m.status_code == 200:
                main = m.text
        except httpx.HTTPError:
            pass
        return jobs + "\n<!--BI-MAIN-->\n" + main


def _num(text: str) -> Optional[int]:
    digits = re.sub(r"[^0-9]", "", text or "")
    return int(digits) if digits else None


def parse_lodestone_jobs_full(page: str) -> list[dict]:
    """Todas las clases con su grupo (DoW/DoM, DoH/DoL) y la barra de experiencia."""
    out = []
    for block in re.split(r'<h3 class="heading--md">', page)[1:]:
        group = html.unescape(block.split("<", 1)[0]).strip()
        for level, tooltip, name, exp in re.findall(
            r'character__job__level">([^<]*)<.*?data-tooltip="([^"]*)".*?>([^<]*)</div>\s*<div class="character__job__exp">([^<]*)<',
            block,
            re.S,
        ):
            level = level.strip()
            if not level.isdigit():
                continue
            cur, _, nxt = exp.partition("/")
            cur, nxt = _num(cur), _num(nxt)
            out.append(
                {
                    "group": group,
                    "name": html.unescape(name).strip(),
                    "level": int(level),
                    "progress": round(cur / nxt, 3) if cur is not None and nxt else None,
                }
            )
    return out


def parse_lodestone_profile(main: str) -> dict:
    def grab(pattern: str) -> Optional[str]:
        m = re.search(pattern, main, re.S)
        return html.unescape(re.sub(r"<br ?/?>", " · ", m.group(1))).strip() if m else None

    labels = {"Race/Clan/Gender": "Raza", "Nameday": "Día del nombre", "Guardian": "Deidad", "City-state": "Ciudad", "Grand Company": "Gran Compañía"}
    facts = []
    for label, value in re.findall(r'character-block__title">([^<]*)</p><p class="character-block__(?:name|birth)">(.*?)</p>', main):
        facts.append({"label": labels.get(html.unescape(label), html.unescape(label)), "value": html.unescape(re.sub(r"<br ?/?>", " · ", value)).strip()})
    fc = grab(r'character__freecompany__name">.*?<a [^>]*>([^<]*)</a>')
    if fc:
        facts.append({"label": "Free Company", "value": fc})
    return {
        "title": grab(r'frame__chara__name">([^<]*)<'),
        "subtitle": " · ".join(x for x in (grab(r'frame__chara__title">([^<]*)<'), grab(r'frame__chara__world">(?:<i[^>]*></i>)?([^<]*)<')) if x),
        "image": grab(r'character__detail__image"><a href="([^"]+)"'),
        "facts": facts,
    }


def _item_aliases(name: str) -> list[str]:
    """"Bard (archer)" -> ["bard", "archer"]; "Warrior (DT)" -> ["warrior", "dt"]."""
    base, _, rest = name.partition("(")
    return [a for a in (_norm(base), _norm(rest.rstrip(")"))) if a]


async def sync_ff14(session: Session) -> dict:
    cid = setting(session, "ff14_lodestone_id")
    if not cid:
        return {"configured": False}
    tracker = _tracker(session, "final fantasy xiv", "ff14", "ffxiv", kind="levels")
    if tracker is None:
        return {"configured": True, "error": "No tienes un seguimiento de niveles de FF14 en Relleno."}
    page = await _fetch["lodestone"](cid)
    jobs_page, _, main = page.partition("<!--BI-MAIN-->")
    jobs = parse_lodestone(jobs_page)
    full = parse_lodestone_jobs_full(jobs_page)
    profile = parse_lodestone_profile(main) if main.strip() else {}
    save_profile(session, "ff14", {**profile, "bars": full, "url": LODESTONE.format(id=cid).replace("class_job/", "")})
    await _try_achievements("FF14", _ff14_achievements(session, cid, tracker.game_id))
    if not jobs:
        return {"configured": True, "error": "Lodestone no devolvió clases (¿perfil privado?)."}
    by_alias: dict[str, dict] = {}
    for job in jobs:
        for a in job["aliases"]:
            by_alias.setdefault(a, job)
    updated = 0
    for item in _items(session, tracker):
        job = next((by_alias[a] for a in _item_aliases(item.name) if a in by_alias), None)
        if job and _set_level(session, item, job["level"]):
            updated += 1
    return {"configured": True, "updated": updated, "jobs": len(jobs)}


_ACHIEVEMENT_RE = re.compile(
    r'achievement/detail/(\d+)/".*?<img src="([^"]+)".*?ldst_strftime\((\d+),.*?entry__activity__txt">(.*?)</p>', re.S
)


def parse_lodestone_achievements(page: str) -> dict:
    """Logros conseguidos (del más nuevo al más viejo) de una página de Lodestone, el total y cuántas páginas hay."""
    total = re.search(r'parts__total">\s*([\d.,]+)', page)
    pages = re.search(r"Page \d+ of (\d+)", page)
    items = []
    for aid, icon, when, text in _ACHIEVEMENT_RE.findall(page):
        text = html.unescape(re.sub(r"<[^>]+>", "", text)).strip()
        name = re.search(r'"(.+)"', text)
        items.append({"id": aid, "name": name.group(1) if name else text, "icon": icon, "when": int(when)})
    return {"total": _num(total.group(1)) if total else None, "pages": int(pages.group(1)) if pages else 1, "items": items}


async def fetch_lodestone_achievements(character_id: str, known: set[str]) -> dict:
    """Página a página hasta encontrar algo que ya estaba guardado."""
    base = LODESTONE.format(id=character_id).replace("class_job/", "achievement/")
    out: dict = {"total": None, "items": []}
    async with httpx.AsyncClient(timeout=30, headers=UA) as http:
        page, pages = 1, 1
        while page <= min(pages, 100):
            r = await http.get(base, params={"page": page})
            r.raise_for_status()
            got = parse_lodestone_achievements(r.text)
            pages = got["pages"]
            out["total"] = got["total"]
            out["items"] += got["items"]
            if not got["items"] or any(i["id"] in known for i in got["items"]):
                break
            page += 1
    return out


async def _ff14_achievements(session: Session, cid: str, game_id: int) -> None:
    from . import history
    from .models import TrophySet
    from .stores import day_of

    session.commit()  # las peticiones que siguen no deben dejar la base de datos bloqueada
    ts = session.exec(select(TrophySet).where(TrophySet.store == "ff14", TrophySet.store_id == cid)).first()
    old = {i["id"]: i for i in (ts.items if ts else [])}
    got = await _fetch["lodestone_achievements"](cid, set(old))
    if not got["items"]:  # perfil con los logros en privado
        return
    if ts is None:
        ts = TrophySet(store="ff14", store_id=cid, name="Final Fantasy XIV", platform="Lodestone")
    new = [
        {**history._item(i["name"], None, i["icon"], day_of(i["when"]), earned=True), "id": i["id"]}
        for i in got["items"]
        if i["id"] not in old
    ]
    ts.game_id = game_id
    history._save_items(ts, new + list(old.values()))
    ts.earned = got["total"] or ts.earned
    session.add(ts)


async def _try_achievements(what: str, work) -> None:
    """Lo demás vale aunque fallen los logros."""
    try:
        await work
    except Exception as exc:
        log.info("%s: sin logros (%r)", what, exc)


# ---------------------------------------------------------------- Guild Wars 2

GW2 = "https://api.guildwars2.com/v2"


async def fetch_gw2() -> dict:
    """Temporadas, historias, misiones y las misiones hechas por cada personaje."""
    api_key = get_settings().gw2_api_key
    async with httpx.AsyncClient(timeout=30, headers=UA) as http:

        async def get(path: str, auth: bool = False):
            headers = {"Authorization": f"Bearer {api_key}"} if auth else None
            r = await http.get(f"{GW2}{path}", headers=headers)
            r.raise_for_status()
            return r.json()

        seasons = await get("/stories/seasons?ids=all")
        stories = await get("/stories?ids=all")
        quests = await get("/quests?ids=all")
        names = await get("/characters", auth=True)
        extra: dict = {}
        problems: list[str] = []
        for field, path in (
            ("account", "/account?v=2019-02-21T00:00:00Z"),  # desde esa versión trae last_modified
            ("characters_full", "/characters?ids=all"),
            ("wallet", "/account/wallet"),
            ("vault_daily", "/account/wizardsvault/daily"),
            ("vault_weekly", "/account/wizardsvault/weekly"),
        ):
            try:
                extra[field] = await get(path, auth=True)
            except httpx.HTTPError as exc:
                log.info("GW2: no pude leer %s (%r)", path, exc)
                code = getattr(getattr(exc, "response", None), "status_code", "?")
                problems.append(f"{path.partition('?')[0]} ({code})")
        # Nombres de especializaciones, títulos y gremios para la ficha de cada personaje.
        chars = extra.get("characters_full") or []

        def spec_ids(c: dict) -> list[int]:
            tabs = c.get("build_tabs") or []
            active = next((t for t in tabs if t.get("is_active")), tabs[0] if tabs else None)
            specs = ((active or {}).get("build") or {}).get("specializations") or (c.get("specializations") or {}).get("pve") or []
            return [sp["id"] for sp in specs if sp and sp.get("id")]

        lookups: dict = {"specs": {}, "titles": {}, "guilds": {}}
        try:
            ids = sorted({i for c in chars for i in spec_ids(c)})
            if ids:
                for sp in await get(f"/specializations?ids={','.join(map(str, ids))}&lang=es"):
                    lookups["specs"][sp["id"]] = sp
            tids = sorted({c["title"] for c in chars if c.get("title")})
            if tids:
                for t in await get(f"/titles?ids={','.join(map(str, tids))}&lang=es"):
                    lookups["titles"][t["id"]] = t.get("name")
            for gid in sorted({c["guild"] for c in chars if c.get("guild")}):
                try:
                    g = await get(f"/guild/{gid}")
                    lookups["guilds"][gid] = f"{g.get('name')} [{g.get('tag')}]"
                except httpx.HTTPError:
                    pass
        except httpx.HTTPError as exc:
            log.info("GW2: sin datos extra (%r)", exc)
        for c in chars:
            c["_specs"] = [lookups["specs"].get(i) for i in spec_ids(c) if lookups["specs"].get(i)]
            c["_title"] = lookups["titles"].get(c.get("title"))
            c["_guild"] = lookups["guilds"].get(c.get("guild"))
        done: set[int] = set()

        async def quests_of(name: str) -> list[int]:
            try:
                return await get(f"/characters/{quote(name)}/quests", auth=True)
            except httpx.HTTPError as exc:
                log.info("GW2: sin misiones de %s (%r)", name, exc)
                return []

        import asyncio

        for got in await asyncio.gather(*(quests_of(n) for n in names)):
            done |= set(got or [])
        return {"seasons": seasons, "stories": stories, "quests": quests, "done": sorted(done), "characters": len(names), "problems": problems, **extra}


def _coins(copper: int) -> str:
    g, rest = divmod(int(copper or 0), 10000)
    sv, c = divmod(rest, 100)
    return f"{g} o {sv} p {c} c" if g else f"{sv} p {c} c"


_GW2_RACES = {"Asura": "Asura", "Charr": "Charr", "Human": "Humano", "Norn": "Norn", "Sylvari": "Sylvari"}
_GW2_PROFS = {
    "Guardian": "Guardián", "Warrior": "Guerrero", "Revenant": "Retornado", "Ranger": "Guardabosques", "Thief": "Ladrón",
    "Engineer": "Ingeniero", "Elementalist": "Elementalista", "Mesmer": "Hipnotizador", "Necromancer": "Nigromante",
}


def gw2_profile(data: dict) -> dict:
    acc = data.get("account") or {}
    chars = sorted(data.get("characters_full") or [], key=lambda c: -(c.get("age") or 0))
    wallet = {w["id"]: w["value"] for w in data.get("wallet") or [] if isinstance(w, dict)}
    facts = []
    if acc.get("age"):
        facts.append({"label": "Horas de cuenta", "value": f"{round(acc['age'] / 3600):,}".replace(",", ".")})
    if acc.get("created"):
        facts.append({"label": "Cuenta creada", "value": acc["created"][:10]})
    if 1 in wallet:
        facts.append({"label": "Oro", "value": _coins(wallet[1])})
    if 2 in wallet:
        facts.append({"label": "Karma", "value": f"{wallet[2]:,}".replace(",", ".")})
    if acc.get("fractal_level"):
        facts.append({"label": "Nivel de fractales", "value": str(acc["fractal_level"])})
    _CRAFTS = {
        "Armorsmith": "Forjador de armaduras", "Artificer": "Artífice", "Chef": "Cocinero", "Huntsman": "Cazador",
        "Jeweler": "Joyero", "Leatherworker": "Peletero", "Scribe": "Escriba", "Tailor": "Sastre", "Weaponsmith": "Armero",
    }

    def details(c: dict) -> list[dict]:
        out = []
        specs = c.get("_specs") or []
        if specs:
            out.append({"label": "Especializaciones", "value": " · ".join(sp["name"] for sp in specs)})
        if c.get("_title"):
            out.append({"label": "Título", "value": c["_title"]})
        if c.get("_guild"):
            out.append({"label": "Gremio", "value": c["_guild"]})
        crafts = [f"{_CRAFTS.get(cr['discipline'], cr['discipline'])} {cr['rating']}" for cr in c.get("crafting") or [] if cr.get("rating")]
        if crafts:
            out.append({"label": "Oficios", "value": ", ".join(crafts)})
        if c.get("created"):
            out.append({"label": "Creado", "value": c["created"][:10]})
        out.append({"label": "Horas", "value": str(round((c.get("age") or 0) / 3600))})
        if c.get("deaths") is not None:
            out.append({"label": "Muertes", "value": str(c["deaths"])})
        if c.get("gender"):
            out.append({"label": "Sexo", "value": {"Male": "Masculino", "Female": "Femenino"}.get(c["gender"], c["gender"])})
        return out

    characters = []
    for c in chars:
        elite = next((sp for sp in c.get("_specs") or [] if sp.get("elite")), None)
        prof = _GW2_PROFS.get(c.get("profession"), c.get("profession"))
        characters.append(
            {
                "name": c.get("name"),
                "level": c.get("level"),
                "image": (elite or {}).get("profession_icon_big") or (elite or {}).get("icon"),
                "line": " ".join(x for x in (_GW2_RACES.get(c.get("race"), c.get("race")), elite["name"] if elite else prof) if x),
                "extra": f"{round((c.get('age') or 0) / 3600)} h",
                "details": details(c),
            }
        )
    today = []
    for key, label in (("vault_daily", "Diaria"), ("vault_weekly", "Semanal")):
        v = data.get(key) or {}
        objs = v.get("objectives") or []
        if objs:
            left = [o for o in objs if not o.get("claimed") and (o.get("progress_current", 0) < o.get("progress_complete", 1))]
            done_n = len(objs) - len(left)
            today.append({"label": f"{label}: {done_n}/{len(objs)}", "items": [o.get("title", "") for o in left]})
    if data.get("problems"):
        facts.append({"label": "Sin permiso", "value": ", ".join(data["problems"])})
    return {"title": acc.get("name"), "subtitle": f"{len(chars)} personajes", "facts": facts, "characters": characters, "today": today}


_GW2_ALIASES = {"personal story": "my story", "historia personal": "my story", "living story": "living world"}


def _gw2_key(name: str) -> str:
    n = _norm(name)
    n = re.sub(r"^the ", "", n)
    for a, b in _GW2_ALIASES.items():
        n = n.replace(a, b)
    return n


def gw2_season_progress(data: dict) -> dict[str, tuple[int, int]]:
    """{nombre normalizado de temporada: (historias hechas, historias necesarias)}."""
    done_quests = set(data["done"])
    quests_by_story: dict[int, set[int]] = {}
    for q in data["quests"]:
        quests_by_story.setdefault(q["story"], set()).add(q["id"])
    out = {}
    for season in data["seasons"]:
        stories = [s for s in data["stories"] if s["season"] == season["id"]]
        required = [s for s in stories if not s.get("races")] or stories
        required = [s for s in required if quests_by_story.get(s["id"])]
        if not required:
            continue
        finished = sum(1 for s in required if quests_by_story[s["id"]] <= done_quests)
        started = finished or any(quests_by_story.get(s["id"], set()) & done_quests for s in stories)
        out[_gw2_key(season["name"])] = (finished, len(required), bool(started))
    return out


async def sync_gw2(session: Session) -> dict:
    if not get_settings().gw2_api_key:
        return {"configured": False}
    tracker = _tracker(session, "guild wars 2", kind="checklist")
    if tracker is None:
        return {"configured": True, "error": "No tienes un seguimiento de Guild Wars 2 en Relleno."}
    data = await _fetch["gw2"]()
    save_profile(session, "gw2", gw2_profile(data))
    _gw2_hours(session, tracker, data)
    from . import mmo_trophies

    await _try_achievements("GW2", mmo_trophies.sync_gw2(session, tracker.game_id))
    progress = gw2_season_progress(data)
    updated = 0
    for item in _items(session, tracker):
        p = progress.get(_gw2_key(item.name))
        if not p or item.status in ("hecho", "descartado"):
            continue
        finished, total, started = p
        status = "hecho" if finished >= total else "en_curso" if started else None
        if status and status != item.status:
            item.status = status
            item.note = item.note if status == "hecho" else f"{finished}/{total} capítulos"
            item.updated_at = utcnow()
            session.add(item)
            updated += 1
    return {"configured": True, "updated": updated, "characters": data.get("characters", 0)}


# ---------------------------------------------------------------- WoW (Blizzard)

BLIZZARD_TOKEN = "https://oauth.battle.net/token"
BLIZZARD_API = "https://eu.api.blizzard.com"
# Variantes del juego en la API: Classic Era, Classic progresión, retail.
WOW_FLAVOURS = ["classic1x", "classic", "", "classicann"]


def _ns(kind: str, flavour: str) -> str:
    return f"{kind}-{flavour}-eu" if flavour else f"{kind}-eu"


def slugify(realm: str) -> str:
    n = unicodedata.normalize("NFKD", realm).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", n.replace("'", "")).strip("-")


async def _blizzard_auth(http: httpx.AsyncClient) -> dict:
    s = get_settings()
    r = await http.post(BLIZZARD_TOKEN, data={"grant_type": "client_credentials"}, auth=(s.blizzard_client_id, s.blizzard_client_secret))
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _find_realms(http: httpx.AsyncClient, auth: dict, realm: str, hint: str) -> tuple[list[tuple[str, str]], list[str]]:
    """Versiones del juego donde existe un reino con ese nombre: ([(variante, slug)], nombres de reinos Classic vistos)."""
    slug = slugify(realm)
    flavours = [hint] + [f for f in WOW_FLAVOURS if f != hint] if hint else WOW_FLAVOURS
    found, seen = [], []
    for flavour in flavours:
        r = await http.get(f"{BLIZZARD_API}/data/wow/realm/index", params={"namespace": _ns("dynamic", flavour), "locale": "es_ES"}, headers=auth)
        if r.status_code != 200:
            continue
        for rl in r.json().get("realms", []):
            rname = rl.get("name")
            rname = (rname.get("es_ES") or next(iter(rname.values()), "")) if isinstance(rname, dict) else (rname or "")
            if flavour:
                seen.append(rname)
            if rl.get("slug") == slug or _norm(rname) == _norm(realm):
                found.append((flavour, rl["slug"]))
                break
    return found, sorted(set(seen))


def _login_day(d: dict) -> Optional[str]:
    from .stores import day_of

    ms = d.get("last_login_timestamp")
    day = day_of(ms / 1000) if ms else None
    return f"{day.day}/{day.month}/{day.year}" if day else None


async def _character(http: httpx.AsyncClient, auth: dict, flavour: str, slug: str, name: str) -> dict:
    r = await http.get(
        f"{BLIZZARD_API}/profile/wow/character/{slug}/{quote(name.lower())}",
        params={"namespace": _ns("profile", flavour), "locale": "es_ES"},
        headers=auth,
    )
    if r.status_code != 200:
        return {"name": name, "error": r.status_code}
    d = r.json()
    out = {
        "name": d.get("name") or name,
        "level": d.get("level"),
        "class": (d.get("character_class") or {}).get("name"),
        "race": (d.get("race") or {}).get("name"),
        "spec": (d.get("active_spec") or {}).get("name"),
        "faction": (d.get("faction") or {}).get("name"),
        "ilvl": d.get("equipped_item_level"),
        "achievements": d.get("achievement_points"),
        "last_login": _login_day(d),
    }
    if not flavour:  # imagen y M+ solo en WoW actual
        base = f"{BLIZZARD_API}/profile/wow/character/{slug}/{quote(name.lower())}"
        params = {"namespace": _ns("profile", flavour), "locale": "es_ES"}
        try:
            m = await http.get(f"{base}/character-media", params=params, headers=auth)
            if m.status_code == 200:
                assets = {a.get("key"): a.get("value") for a in m.json().get("assets") or []}
                out["image"] = assets.get("avatar") or assets.get("inset")
            k = await http.get(f"{base}/mythic-keystone-profile", params=params, headers=auth)
            if k.status_code == 200:
                rating = (k.json().get("current_mythic_rating") or {}).get("rating")
                out["mplus"] = round(rating) if rating else None
        except httpx.HTTPError:
            pass
    return out


def _name_variants(name: str) -> list[str]:
    """"Garrok Puñohierro" -> ["Garrok Puñohierro", "Garrok"]: en el juego el nombre es una sola palabra."""
    first = name.split()[0] if name.split() else name
    return [name] if first == name else [first, name]


async def fetch_wow(realm: str, names: list[str], flavour_hint: str = "") -> dict:
    """Personajes de un reino cuya versión del juego no sabemos (WoW Forever): prueba cada versión donde exista."""
    async with httpx.AsyncClient(timeout=30, headers=UA) as http:
        auth = await _blizzard_auth(http)
        found, seen = await _find_realms(http, auth, realm, flavour_hint)
        if not found:
            hint = f" Reinos Classic que ve la API: {', '.join(seen[:40])}." if seen else ""
            return {"error": f"No encuentro el reino «{realm}» en la API de Blizzard (EU).{hint}"}
        chars, used = [], found[0][0]
        for name in names:
            got = None
            for flavour, slug in found:
                for variant in _name_variants(name):
                    c = await _character(http, auth, flavour, slug, variant)
                    if not c.get("error"):
                        got, used = c | {"name": name}, flavour
                        break
                if got:
                    break
            chars.append(got or {"name": name, "error": 404})
        return {"flavour": used, "realm": found[0][1], "characters": chars}


async def fetch_wow_retail(chars: list[tuple[str, str]]) -> list[dict]:
    """[(nombre, reino)] de WoW actual."""
    async with httpx.AsyncClient(timeout=30, headers=UA) as http:
        auth = await _blizzard_auth(http)
        return [await _character(http, auth, "", slugify(realm), name) | {"realm": realm} for name, realm in chars]


def _blizzard_ready() -> bool:
    s = get_settings()
    return bool(s.blizzard_client_id and s.blizzard_client_secret)


def remove_auto_wow_entry(session: Session) -> None:
    """Una vez: la sincronización de WoW metía «World of Warcraft» en la colección como pendiente sin que lo pidieras."""
    from .models import Copy, Entry

    if app_settings.get_value(session, "migr_wow_entry"):
        return
    for game in session.exec(select(Game).where(Game.name == "World of Warcraft")).all():
        if not session.exec(select(Tracker).where(Tracker.game_id == game.id)).first():
            continue
        for entry in session.exec(select(Entry).where(Entry.game_id == game.id)).all():
            copies = session.exec(select(Copy).where(Copy.entry_id == entry.id)).all()
            if entry.status == "pendiente" and not copies and not entry.hours_played and not entry.rating:
                session.delete(entry)
    app_settings.set_value(session, "migr_wow_entry", "1")
    session.commit()


async def fetch_wow_forever(names: list[str]) -> dict:
    """WoW Forever no tiene reinos: cada personaje es «Nombre Apellido» y se pide como nombre-apellido.

    Namespace profile-forever-eu (sin documentar; visto en github.com/Pinta365/blizzard_api). Solo devuelve
    personajes de nivel 10 o más, y con lo que tenían la última vez que cerraste sesión.
    """
    async with httpx.AsyncClient(timeout=30, headers=UA) as http:
        auth = await _blizzard_auth(http)
        chars = []
        for name in names:
            parts = name.split()
            if len(parts) < 2:
                chars.append({"name": name, "error": "sin apellido"})
                continue
            slug = quote("-".join(parts[:2]).lower())
            base = f"{BLIZZARD_API}/profile/wow/character/{slug}"
            params = {"namespace": "profile-forever-eu", "locale": "es_ES"}
            r = await http.get(base, params=params, headers=auth)
            if r.status_code != 200:
                chars.append({"name": name, "error": r.status_code})
                continue
            d = r.json()
            c = {
                "name": name,
                "level": d.get("level"),
                "class": (d.get("character_class") or {}).get("name"),
                "race": (d.get("race") or {}).get("name"),
                "spec": (d.get("active_spec") or {}).get("name"),
                "faction": (d.get("faction") or {}).get("name"),
                "ruleset": (d.get("ruleset") or {}).get("name"),
                "guild": ((d.get("guild") or {}).get("name") or None),
                "achievements": d.get("achievement_points"),
                "ilvl": d.get("equipped_item_level"),
                "last_login": _login_day(d),
            }
            if isinstance(c["guild"], dict):
                c["guild"] = c["guild"].get("es_ES") or next(iter(c["guild"].values()), None)
            try:
                m = await http.get(f"{base}/character-media", params=params, headers=auth)
                if m.status_code == 200:
                    assets = {x.get("key"): x.get("value") for x in m.json().get("assets") or []}
                    c["image"] = assets.get("avatar") or assets.get("inset")
            except httpx.HTTPError:
                pass
            chars.append(c)
        return {"characters": chars}


async def sync_wow(session: Session) -> dict:
    """WoW Forever: niveles de los personajes del seguimiento («Garrok Puñohierro» = nombre y apellido)."""
    if not _blizzard_ready():
        return {"configured": False}
    tracker = _tracker(session, "world of warcraft forever", "wow forever", kind="levels")
    if tracker is None:
        return {"configured": True, "error": "No tienes un seguimiento de niveles de WoW Forever en Relleno."}
    items = [i for i in _items(session, tracker) if i.status != "descartado"]
    data = await _fetch["wow"]([i.name for i in items])
    by_name = {_norm(c["name"]): c for c in data.get("characters", [])}
    ok = sorted((c for c in by_name.values() if not c.get("error")), key=lambda c: -(c.get("level") or 0))
    save_profile(
        session,
        "wow_forever",
        {
            "title": "WoW Forever",
            "subtitle": f"{len(ok)} de {len(items)} personajes en la API",
            "facts": [{"label": "Nota", "value": "La API solo ve personajes de nivel 10 o más, tras cerrar sesión"}],
            "characters": [
                {
                    "name": c["name"],
                    "level": c.get("level"),
                    "image": c.get("image"),
                    "line": " ".join(x for x in (c.get("race"), c.get("spec"), c.get("class")) if x),
                    "extra": " · ".join(x for x in (c.get("ruleset"), c.get("guild"), f"ilvl {c['ilvl']}" if c.get("ilvl") else None) if x),
                    "details": [
                        d
                        for d in (
                            {"label": "Facción", "value": c.get("faction")} if c.get("faction") else None,
                            {"label": "Ruleset", "value": c.get("ruleset")} if c.get("ruleset") else None,
                            {"label": "Hermandad", "value": c.get("guild")} if c.get("guild") else None,
                            {"label": "Logros", "value": str(c["achievements"])} if c.get("achievements") else None,
                            {"label": "Última conexión", "value": c["last_login"]} if c.get("last_login") else None,
                        )
                        if d
                    ],
                }
                for c in ok
            ],
        },
    )
    from . import mmo_trophies

    slugs = [quote("-".join(c["name"].split()[:2]).lower()) for c in ok]
    await _try_achievements("WoW Forever", mmo_trophies.sync_wow(session, "wow_forever", slugs, tracker.game_id))
    updated, missing = 0, []
    for item in items:
        c = by_name.get(_norm(item.name))
        if not c or c.get("error"):
            missing.append(item.name)
            continue
        if c.get("level") and _set_level(session, item, int(c["level"])):  # nunca baja lo que pongas a mano
            updated += 1
    out = {"configured": True, "updated": updated}
    if missing:
        out["missing"] = missing
    return out


def parse_characters(text: str, default_realm: str = "Sanguino") -> list[tuple[str, str]]:
    """"Garrok, Brannok-Zuljin" -> [("Garrok", "Sanguino"), ("Brannok", "Zuljin")]."""
    out = []
    for part in re.split(r"[,;\n]+", text or ""):
        part = part.strip()
        if not part:
            continue
        name, _, realm = part.partition("-")
        out.append((name.strip(), realm.strip() or default_realm))
    return out


async def sync_wow_retail(session: Session) -> dict:
    """Personajes de WoW actual: crea (o actualiza) un seguimiento de niveles «World of Warcraft»."""
    chars = parse_characters(setting(session, "wow_retail_characters"))
    if not (_blizzard_ready() and chars):
        return {"configured": False}
    from .catalog import get_or_create_game

    tracker = None
    for t in session.exec(select(Tracker).where(Tracker.kind == "levels", Tracker.archived == False)).all():  # noqa: E712
        game = session.get(Game, t.game_id)
        name = _norm(t.title or (game.name if game else ""))
        if "world of warcraft" in name and "forever" not in name:
            tracker = t
            break
    if tracker is None:
        # Como los demás juegos de Relleno: solo el seguimiento, sin ficha en la colección (si no, sale en Pendientes).
        game = get_or_create_game(session, name="World of Warcraft")
        session.flush()
        last = session.exec(select(Tracker).order_by(Tracker.position.desc())).first()
        tracker = Tracker(game_id=game.id, kind="levels", position=(last.position + 1) if last else 0)
        session.add(tracker)
        session.flush()
    items = {_norm(i.name): i for i in _items(session, tracker)}
    data = await _fetch["wow_retail"](chars)
    ok = sorted((c for c in data if not c.get("error")), key=lambda c: -(c.get("level") or 0))
    save_profile(
        session,
        "wow",
        {
            "title": "World of Warcraft",
            "subtitle": f"{len(ok)} personajes",
            "facts": [{"label": "Logros", "value": str(max((c.get("achievements") or 0) for c in ok))}] if ok else [],
            "characters": [
                {
                    "name": c["name"],
                    "details": [
                        d
                        for d in (
                            {"label": "Facción", "value": c.get("faction")} if c.get("faction") else None,
                            {"label": "Logros", "value": str(c["achievements"])} if c.get("achievements") else None,
                            {"label": "Última conexión", "value": c["last_login"]} if c.get("last_login") else None,
                        )
                        if d
                    ],
                    "url": f"https://worldofwarcraft.blizzard.com/es-es/character/eu/{slugify(c.get('realm') or 'sanguino')}/{c['name'].lower()}",
                    "level": c.get("level"),
                    "image": c.get("image"),
                    "line": " ".join(x for x in (c.get("race"), c.get("spec"), c.get("class")) if x),
                    "extra": " · ".join(
                        x for x in (c.get("realm"), f"ilvl {c['ilvl']}" if c.get("ilvl") else None, f"M+ {c['mplus']}" if c.get("mplus") else None) if x
                    ),
                }
                for c in ok
            ],
        },
    )
    from . import mmo_trophies

    slugs = [mmo_trophies.character_slug(slugify(c.get("realm") or "sanguino"), c["name"]) for c in ok]
    await _try_achievements("WoW", mmo_trophies.sync_wow(session, "wow", slugs, tracker.game_id))
    updated, missing = 0, []
    for c in data:
        if c.get("error"):
            missing.append(c["name"])
            continue
        item = items.get(_norm(c["name"]))
        if item is None:
            item = TrackerItem(tracker_id=tracker.id, name=c["name"], position=len(items))
            items[_norm(c["name"])] = item
        bits = [b for b in (c.get("race"), c.get("class")) if b]
        if c.get("ilvl"):
            bits.append(f"ilvl {c['ilvl']}")
        if bits and not item.section:
            item.section = c.get("realm")
        if bits:
            item.note = " ".join(bits[:2]) + (f" · {bits[2]}" if len(bits) > 2 else "")
        if c.get("level") and _set_level(session, item, int(c["level"])):
            updated += 1
        session.add(item)
    out = {"configured": True, "updated": updated}
    if missing:
        out["missing"] = missing
    return out


# ---------------------------------------------------------------- Warframe (perfil público, sin clave)

WARFRAME_HOSTS = {"pc": "api", "ps": "api-ps4", "switch": "api-swi", "xbox": "api-xb1"}
WARFRAME_ID = re.compile(r"(?<![0-9a-f])[0-9a-f]{24}(?![0-9a-f])", re.I)


def warframe_id(text: str) -> str:
    """El ID de cuenta suelto o dentro de lo que se pegue: la cookie «user-info» (a veces codificada) o el EE.log."""
    text = unquote(text or "").strip()
    m = re.search(r'user_id\W+([0-9a-f]{24})\b', text, re.I)
    found = m.group(1) if m else next(iter(WARFRAME_ID.findall(text)), None)
    return found.lower() if found else text


async def fetch_warframe(account: str, platform: str = "pc") -> dict:
    """Perfil público de Warframe (el mismo que ves en el juego). Se actualiza al cerrar sesión en el juego.

    Ya no se puede pedir por nombre: hace falta el ID de la cuenta (24 cifras y letras). La plataforma se busca sola,
    empezando por la que funcionó la última vez; con progreso compartido suele valer una sola.
    """
    if not WARFRAME_ID.fullmatch(account):
        raise RuntimeError("Warframe ya no busca por nombre: pon tu ID de cuenta. En Ajustes te digo dónde está.")
    order = sorted(WARFRAME_HOSTS, key=lambda p: p != platform)
    busy = "Warframe no deja leer el perfil ahora mismo. Se volverá a intentar en la próxima sincronización."
    down = False
    async with httpx.AsyncClient(timeout=30, headers={"User-Agent": "BacklogInfinito/1.0"}) as http:
        for key in order:
            try:
                r = await http.get(f"https://{WARFRAME_HOSTS[key]}.warframe.com/cdn/getProfileViewingData.php", params={"playerId": account.lower()})
            except httpx.TransportError:  # ese servidor no contesta: quizá otro sí
                down = True
                continue
            # Un 409 sin texto es que pide ir más despacio: no se insiste, que podría bloquear la conexión un rato
            if r.status_code in (403, 429) or (r.status_code == 409 and not r.text.strip()):
                raise RuntimeError(busy)
            if r.status_code == 409:  # «Could not find requested account»: no es de esta plataforma, se prueba la siguiente
                continue
            r.raise_for_status()
            try:
                data = r.json()
            except ValueError:
                raise RuntimeError("Warframe no ha devuelto el perfil. Se volverá a intentar en la próxima sincronización.") from None
            if data.get("Results"):
                return {**data, "platform": key}
    if down:
        raise RuntimeError("Warframe no contesta ahora mismo. Se volverá a intentar en la próxima sincronización.")
    raise RuntimeError("Warframe no encuentra ese ID de cuenta. Revisa que esté copiado entero.")


def warframe_profile(data: dict) -> dict:
    info = (data.get("Results") or [{}])[0]
    stats = data.get("Stats") or {}
    name = info.get("DisplayName")
    if isinstance(name, dict):
        name = name.get("Name") or name.get("name")
    facts = []
    if info.get("PlayerLevel") is not None:
        facts.append({"label": "Rango de maestría", "value": str(info["PlayerLevel"])})
    secs = stats.get("TimePlayedSec")
    if secs:
        facts.append({"label": "Horas jugadas", "value": f"{round(secs / 3600):,}".replace(",", ".")})
    if stats.get("MissionsCompleted") is not None:
        facts.append({"label": "Misiones completadas", "value": f"{stats['MissionsCompleted']:,}".replace(",", ".")})
    nodes = [m for m in info.get("Missions") or [] if (m.get("Completes") or 0) > 0]
    if nodes:
        facts.append({"label": "Nodos del mapa estelar", "value": str(len(nodes))})
    if info.get("GuildName"):
        facts.append({"label": "Clan", "value": str(info["GuildName"])})
    return {"title": name, "subtitle": f"Rango de maestría {info.get('PlayerLevel', '?')}", "facts": facts}


async def sync_warframe(session: Session) -> dict:
    name = setting(session, "warframe_name")
    if not name:
        return {"configured": False}
    data = await _fetch["warframe"](name, setting(session, "warframe_platform") or "pc")
    if data.get("platform"):
        app_settings.set_value(session, "warframe_platform", data["platform"])
    save_profile(session, "warframe", warframe_profile(data))
    secs = (data.get("Stats") or {}).get("TimePlayedSec")
    tracker = _tracker(session, "warframe")
    game_id = tracker.game_id if tracker else None
    if game_id is None:
        from .models import Game

        g = session.exec(select(Game).where(Game.name.ilike("warframe"))).first()
        game_id = g.id if g else None
    if secs and game_id:
        # Horas como una tienda más: suben las del juego y salen sesiones propuestas.
        from .models import StoreGame
        from .stores import apply_playtime, day_of

        row = session.exec(select(StoreGame).where(StoreGame.store == "warframe", StoreGame.store_id == "account")).first()
        if row is None:
            row = StoreGame(store="warframe", store_id="account", name="Warframe", baseline=True)
        created = ((((data.get("Results") or [{}])[0].get("Created") or {}).get("$date") or {}).get("$numberLong")) if data else None
        row.first_played = day_of(int(created) / 1000 if str(created or "").isdigit() else None) or row.first_played
        row.game_id = game_id
        row.playtime_minutes = round(secs / 60)
        session.add(row)
        session.flush()
        apply_playtime(session)
    info = (data.get("Results") or [{}])[0]
    from . import mmo_trophies

    await _try_achievements("Warframe", mmo_trophies.sync_warframe(session, game_id, info.get("ChallengeProgress") or []))
    return {"configured": True, "updated": 0, "mastery": info.get("PlayerLevel")}


# ---------------------------------------------------------------- Honkai: Star Rail (Enka.Network, por UID)


async def fetch_hsr(uid: str) -> dict:
    """Escaparate público de Star Rail vía Enka.Network: nivel, equilibrio, personajes y logros."""
    async with httpx.AsyncClient(timeout=30, headers={"User-Agent": "BacklogInfinito/1.0"}) as http:
        r = await http.get(f"https://enka.network/api/hsr/uid/{uid}")
        if r.status_code == 400:
            raise RuntimeError(f"«{uid}» no es un UID de Star Rail. Es el número de 9 cifras que sale dentro del juego, no el ID de tu cuenta de HoYoverse.")
        if r.status_code == 404:
            raise RuntimeError("Enka no encuentra ese UID de Star Rail.")
        if r.status_code == 429:
            raise RuntimeError("Enka pide esperar un poco antes de volver a consultar.")
        r.raise_for_status()
        return r.json()


def hsr_profile(data: dict) -> dict:
    d = data.get("detailInfo") or {}
    rec = d.get("recordInfo") or {}
    facts = []
    for label, value in (
        ("Nivel de trazacaminos", d.get("level")),
        ("Equilibrio", d.get("worldLevel")),
        ("Personajes", rec.get("avatarCount")),
        ("Logros", rec.get("achievementCount")),
        ("Conos de luz", rec.get("equipmentCount")),
    ):
        if value is not None:
            facts.append({"label": label, "value": str(value)})
    return {
        "title": d.get("nickname"),
        "subtitle": f"Nivel {d.get('level', '?')} · Equilibrio {d.get('worldLevel', '?')}",
        "facts": facts,
        "url": f"https://enka.network/hsr/{data.get('uid') or ''}",
    }


async def sync_hsr(session: Session) -> dict:
    uid = setting(session, "hsr_uid")
    if not uid:
        return {"configured": False}
    data = await _fetch["hsr"](uid)
    save_profile(session, "hsr", hsr_profile(data))
    return {"configured": True, "updated": 0, "level": (data.get("detailInfo") or {}).get("level")}


# ---------------------------------------------------------------- Perfiles, horas, objetivos y "Hoy"


def save_profile(session: Session, source: str, profile: dict) -> None:
    import json

    app_settings.set_value(session, f"profile_{source}", json.dumps({**profile, "source": source, "updated_at": utcnow().isoformat()}))


def load_profile(session: Session, source: str) -> Optional[dict]:
    import json

    raw = app_settings.get_value(session, f"profile_{source}")
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


def source_for(title: str) -> Optional[str]:
    n = _norm(title)
    if "final fantasy xiv" in n or "ff14" in n or "ffxiv" in n:
        return "ff14"
    if "guild wars 2" in n:
        return "gw2"
    if "world of warcraft" in n and "forever" in n:
        return "wow_forever"
    if "world of warcraft" in n:
        return "wow"
    if "warframe" in n:
        return "warframe"
    if "star rail" in n:
        return "hsr"
    return None


def _gw2_hours(session: Session, tracker: Tracker, data: dict) -> None:
    """Horas de GW2 (suma de tus personajes) como si fuera una tienda más: así entran en Resumen."""
    from .models import StoreGame
    from .stores import day_of

    seconds = sum((c.get("age") or 0) for c in data.get("characters_full") or [])
    if not seconds:
        return
    row = session.exec(select(StoreGame).where(StoreGame.store == "gw2", StoreGame.store_id == "account")).first()
    if row is None:
        row = StoreGame(store="gw2", store_id="account", name="Guild Wars 2", baseline=True)
    row.game_id = tracker.game_id
    acc = data.get("account") or {}
    row.first_played = day_of(acc.get("created")) or row.first_played
    row.last_played = day_of(acc.get("last_modified")) or row.last_played
    row.playtime_minutes = round(seconds / 60)
    session.add(row)
    session.flush()
    from .stores import apply_playtime

    apply_playtime(session)


_CATEGORY_GAMES = {
    "ff14": "final fantasy xiv", "ffxiv": "final fantasy xiv", "wow": "world of warcraft", "gw2": "guild wars 2",
    "teso": "elder scrolls online", "eso": "elder scrolls online", "swtor": "old republic", "lotro": "lord of the rings online",
    "bdo": "black desert",
}
_LEVEL_GOAL = re.compile(r"^(.*?)\s*(?:a|al|hasta|nivel|nv|lvl|lv|level)\.?\s*(?:nivel\s*)?(\d{1,3})$", re.I)


def _similar(a: str, b: str) -> bool:
    from difflib import SequenceMatcher

    a, b = _norm(a), _norm(b)
    if not a or not b:
        return False
    if a == b or (len(a) > 4 and (a in b or b in a)):
        return True
    return SequenceMatcher(None, a, b).ratio() >= 0.86


def auto_goals(session: Session) -> int:
    """Marca los objetivos que ya has cumplido según tus seguimientos: "Heart of Thorns" (GW2) o "Summoner a 100"."""
    from .models import Goal

    trackers = [t for t in session.exec(select(Tracker)).all()]
    if not trackers:
        return 0
    info = []
    for t in trackers:
        game = session.get(Game, t.game_id)
        info.append((t, _norm(t.title or (game.name if game else "")), _items(session, t)))
    marked = 0
    for goal in session.exec(select(Goal).where(Goal.done == False)).all():  # noqa: E712
        cat = _norm(goal.category or "")
        wanted = _CATEGORY_GAMES.get(cat.replace(" ", ""), cat)
        pool = [x for x in info if (goal.game_id and x[0].game_id == goal.game_id) or (wanted and wanted in x[1])]
        if not pool:
            continue
        text = goal.text.strip()
        m = _LEVEL_GOAL.match(text)
        reached = False
        for t, _, items in pool:
            for item in items:
                if m and t.kind == "levels" and _similar(m.group(1), item.name):
                    reached = (item.level or 0) >= int(m.group(2))
                elif not m and _similar(text, item.name):
                    reached = item.status == "hecho" or (t.kind == "levels" and item.target and (item.level or 0) >= item.target)
                if reached:
                    break
            if reached:
                break
        if reached:
            goal.done = True
            session.add(goal)
            marked += 1
    return marked


# ---------------------------------------------------------------- Todo junto

_fetch = {
    "lodestone": fetch_lodestone,
    "lodestone_achievements": fetch_lodestone_achievements,
    "gw2": fetch_gw2,
    "wow": fetch_wow_forever,
    "wow_retail": fetch_wow_retail,
    "warframe": fetch_warframe,
    "hsr": fetch_hsr,
}
status: dict = {"last_sync": None, "results": {}, "running": False}
_task = None


def start_background_sync() -> bool:
    """Lanza la sincronización sin esperar (puede tardar más de lo que aguanta el móvil). False si ya hay una."""
    import asyncio

    global _task
    if status.get("running"):
        return False

    def run_blocking():
        # En un hilo aparte con su propio bucle: así el resto de la API sigue respondiendo
        # mientras se procesan Steam/PSN y los MMO (antes el móvil se quedaba esperando).
        from .db import get_engine

        async def both():
            # El botón de sincronizar de Relleno también mira Steam y PSN (horas nuevas → sesión propuesta).
            try:
                from . import stores

                with Session(get_engine()) as session:
                    await stores.sync_all(session)
            except Exception:  # pragma: no cover
                log.exception("Fallo revisando Steam/PSN")
            with Session(get_engine()) as session:
                await sync_all(session)

        asyncio.run(both())

    async def run():
        try:
            await asyncio.to_thread(run_blocking)
        finally:
            status["running"] = False
        # Las listas de trofeos tardan (van despacio a propósito): siguen solas cuando ya está lo demás
        from . import history

        await asyncio.to_thread(history.fill_lists_blocking)

    status["running"] = True
    _task = asyncio.get_running_loop().create_task(run())
    return True


async def _sync_retro(session: Session) -> dict:
    from .retro import sync_retro

    return await sync_retro(session)


async def _sync_romm(session: Session) -> dict:
    from .romm import sync_romm

    return await sync_romm(session)


async def sync_all(session: Session) -> dict:
    results = {}
    for name, fn in (
        ("ff14", sync_ff14),
        ("gw2", sync_gw2),
        ("wow", sync_wow),
        ("wow_retail", sync_wow_retail),
        ("warframe", sync_warframe),
        ("hsr", sync_hsr),
        ("romm", _sync_romm),
        ("retro", _sync_retro),
    ):
        try:
            results[name] = await fn(session)
            session.commit()
        except Exception as exc:  # una API caída no para las demás
            session.rollback()
            log.warning("No pude sincronizar %s: %r", name, exc)
            text = str(exc) if isinstance(exc, RuntimeError) else f"{type(exc).__name__}: {exc}"  # los nuestros ya se entienden solos
            results[name] = {"configured": True, "error": text[:200]}
    try:
        results["goals"] = {"configured": True, "updated": auto_goals(session)}
        session.commit()
    except Exception as exc:  # pragma: no cover
        session.rollback()
        log.warning("No pude revisar los objetivos: %r", exc)
    status.update(last_sync=utcnow().isoformat(), results=results)
    return results
