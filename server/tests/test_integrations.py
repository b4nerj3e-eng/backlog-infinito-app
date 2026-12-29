from pathlib import Path

from app import integrations

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_lodestone():
    jobs = integrations.parse_lodestone((FIXTURES / "lodestone_class_job.html").read_text())
    by = {j["name"]: j for j in jobs}
    assert by["Paladin"]["level"] == 80 and "gladiator" in by["Paladin"]["aliases"]
    assert by["Lancer"]["level"] == 1 and "Viper" not in by  # sin desbloquear
    assert by["Summoner"]["level"] == 98


def _tracker(client, name, kind, items):
    gid = client.post("/api/games", json={"name": name, "in_collection": True}).json()["id"]
    tid = client.post("/api/trackers", json={"game_id": gid, "kind": kind}).json()["id"]
    ids = []
    for it in items:
        ids.append(client.post(f"/api/trackers/{tid}/items", json=it).json()["id"])
    return tid


def test_sync_ff14_gw2_wow(client, monkeypatch):
    tid = _tracker(
        client,
        "Final Fantasy XIV Online",
        "levels",
        [{"name": "Summoner", "level": 96, "target": 100}, {"name": "Dragoon (lancer)", "level": 1, "target": 50},
         {"name": "Paladin", "level": 85}],
    )
    gw = _tracker(client, "Guild Wars 2", "checklist", [{"name": "Personal Story"}, {"name": "Living story season 1"}, {"name": "Path of Fire"}])
    wow = _tracker(client, "World of Warcraft: Forever", "levels", [{"name": "Garrok Puñohierro", "level": 28}, {"name": "Nadie", "level": 1}])

    html = (FIXTURES / "lodestone_class_job.html").read_text()

    async def lodestone(cid):
        assert cid == "1234567"
        return html + "<!--BI-MAIN-->" + (FIXTURES / "lodestone_main.html").read_text()

    async def gw2():
        return {
            "seasons": [{"id": "S1", "name": "My Story"}, {"id": "S2", "name": "Living World Season 1"}, {"id": "S3", "name": "Path of Fire"}],
            "stories": [
                {"id": 1, "season": "S1", "races": ["Charr"]},
                {"id": 2, "season": "S1", "races": None},
                {"id": 3, "season": "S2"},
                {"id": 4, "season": "S2"},
                {"id": 5, "season": "S3"},
            ],
            "quests": [{"id": 10, "story": 1}, {"id": 20, "story": 2}, {"id": 30, "story": 3}, {"id": 40, "story": 4}, {"id": 50, "story": 5}],
            "done": [20, 30],
            "characters": 2,
            "account": {"name": "Jugador.1234", "age": 3600 * 900, "created": "2015-08-28T00:00:00Z"},
            "characters_full": [
                {"name": "Norna", "race": "Norn", "profession": "Guardian", "level": 80, "age": 3600 * 500, "deaths": 42,
                 "crafting": [{"discipline": "Chef", "rating": 400}],
                 "_specs": [{"id": 27, "name": "Firmamento"}, {"id": 62, "name": "Cazador de dragones", "elite": True, "profession_icon_big": "https://render.guildwars2.com/x.png"}]},
                {"name": "Chiqui", "race": "Asura", "profession": "Mesmer", "level": 80, "age": 3600 * 100},
            ],
            "wallet": [{"id": 1, "value": 1234567}, {"id": 2, "value": 50000}],
            "vault_daily": {"objectives": [{"title": "Completa 3 eventos", "progress_current": 1, "progress_complete": 3},
                                           {"title": "Entra en el juego", "progress_current": 1, "progress_complete": 1}]},
        }

    async def wow_fetch(names):
        assert "Garrok Puñohierro" in names
        return {"characters": [{"name": "Garrok Puñohierro", "level": 31, "class": "Brujo", "ruleset": "Normal"}, {"name": "Nadie", "error": "sin apellido"}]}

    monkeypatch.setitem(integrations._fetch, "lodestone", lodestone)
    monkeypatch.setitem(integrations._fetch, "gw2", gw2)
    monkeypatch.setitem(integrations._fetch, "wow", wow_fetch)

    async def retail(chars):
        assert chars == [("Garrok", "Sanguino"), ("Brannok", "Zuljin")]
        return [{"name": "Garrok", "realm": "Sanguino", "level": 80, "class": "Cazador de demonios", "race": "Elfo de la noche", "ilvl": 652},
                {"name": "Brannok", "error": 404}]

    monkeypatch.setitem(integrations._fetch, "wow_retail", retail)
    monkeypatch.setenv("GW2_API_KEY", "x")
    monkeypatch.setenv("BLIZZARD_CLIENT_ID", "x")
    monkeypatch.setenv("BLIZZARD_CLIENT_SECRET", "x")
    from app.config import get_settings

    get_settings.cache_clear()
    try:
        out = client.put("/api/integrations", json={"ff14_lodestone_id": "https://eu.finalfantasyxiv.com/lodestone/character/1234567/", "wow_realm": "Reino PVE", "wow_retail_characters": "Garrok, Brannok-Zuljin"}).json()
        assert out["ff14_lodestone_id"] == "1234567" and out["gw2"] and out["blizzard"]
        gw2_gid = client.get(f"/api/trackers/{gw}").json()["game"]["id"]
        client.post("/api/goals", json={"year": 2026, "month": 12, "category": "GW2", "text": "Hearth of Thorns"})
        client.post("/api/goals", json={"year": 2026, "month": 12, "category": "FF14", "text": "Summoner a 98"})
        client.post("/api/goals", json={"year": 2026, "month": 12, "category": "FF14", "text": "Paladin a 90"})
        client.post(f"/api/trackers/{gw}/items", json={"name": "Heart of Thorns", "status": "hecho"})
        out = client.post("/api/integrations/sync", params={"wait": True}).json()
        assert out["results"]["ff14"]["updated"] == 1, out
        assert out["results"]["wow"] == {"configured": True, "updated": 1, "missing": ["Nadie"]}, out["results"]["wow"]
        items = {i["name"]: i for i in client.get(f"/api/trackers/{tid}").json()["items"]}
        assert items["Summoner"]["level"] == 98 and items["Paladin"]["level"] == 85  # nunca baja
        assert items["Dragoon (lancer)"]["level"] == 1
        g = {i["name"]: i for i in client.get(f"/api/trackers/{gw}").json()["items"]}
        assert g["Personal Story"]["status"] == "hecho"
        assert g["Living story season 1"]["status"] == "en_curso" and g["Living story season 1"]["note"] == "1/2 capítulos"
        assert g["Path of Fire"]["status"] == "pendiente"
        prof = client.get(f"/api/trackers/{tid}").json()["profile"]
        assert prof["title"] == "Aiko Ejemplo" and "Moogle" in prof["subtitle"] and prof["image"].startswith("https://")
        assert any(f["label"] == "Gran Compañía" for f in prof["facts"])
        assert any(b["name"] == "Carpenter" and b["group"] == "DoH/DoL" for b in prof["bars"])
        gprof = client.get(f"/api/trackers/{gw}").json()["profile"]
        assert gprof["characters"][0]["line"] == "Norn Cazador de dragones"
        assert {"label": "Oficios", "value": "Cocinero 400"} in gprof["characters"][0]["details"]
        assert gprof["characters"][1]["line"] == "Asura Hipnotizador" and any(f["value"].startswith("123 o") for f in gprof["facts"])
        assert client.get(f"/api/games/{gw2_gid}").json()["entry"]["hours_played"] == 600
        goals = {g["text"]: g["done"] for m in client.get("/api/goals", params={"year": 2026}).json()["months"] for g in m["goals"]}
        assert goals == {"Hearth of Thorns": True, "Summoner a 98": True, "Paladin a 90": False}, goals
        w = {i["name"]: i for i in client.get(f"/api/trackers/{wow}").json()["items"]}
        assert w["Garrok Puñohierro"]["level"] == 31
        assert client.get(f"/api/trackers/{wow}").json()["profile"]["characters"][0]["line"] == "Brujo"
        assert out["results"]["wow_retail"] == {"configured": True, "updated": 1, "missing": ["Brannok"]}
        retail_tracker = [t for t in client.get("/api/relleno").json()["trackers"] if t["game"]["name"] == "World of Warcraft"]
        assert retail_tracker, client.get("/api/relleno").json()
        r = {i["name"]: i for i in client.get(f"/api/trackers/{retail_tracker[0]['id']}").json()["items"]}
        assert r["Garrok"]["level"] == 80 and "ilvl 652" in r["Garrok"]["note"]
    finally:
        get_settings.cache_clear()


def test_plan_import_and_steps(client):
    import io

    from openpyxl import Workbook

    gid = client.post("/api/games", json={"name": "World of Warcraft: Forever", "in_collection": True}).json()["id"]
    tid = client.post("/api/trackers", json={"game_id": gid, "kind": "levels"}).json()["id"]
    for name, lvl in (("Gruk Tiralejos", 7), ("Garrok Puñohierro", 28)):
        client.post(f"/api/trackers/{tid}/items", json={"name": name, "level": lvl})
    wb = Workbook()
    ws = wb.active
    ws.title = "Fases"
    ws.append(["Fase", "Meta de nivel", "Quién juega", "Sesiones", "Semanas", "Regla", "Estado"])
    ws.append(["1 · Arranque", 10, "Todos", 16, 3, "Hasta la posada", "En curso"])
    ws.append(["2 · Prueba", 20, "Todos", 39, 6, "Decide", "Pendiente"])
    ws = wb.create_sheet("Rotación")
    ws.append(["Orden", "Clase", "Raza", "Facción", "Nivel", "Turno", "Decisión", "Zona", "Posada", "Notas"])
    ws.append([1, "Cazador", "Orco", "Horda", 10, "", "Pendiente", "Durotar", "Cerrotajo", "Gruk Tiralejos"])
    ws = wb.create_sheet("Paso a paso")
    ws.append(["Paso", "Fase", "Personaje", "Facción", "Objetivo de la sesión", "Hecho"])
    ws.append([1, "1 · Arranque", "Cazador orco (Gruk)", "Horda", "Nivel 1 → 6", "Sí"])
    ws.append([2, "1 · Arranque", "Paladín (Garrok)", "Horda", "Nivel 28 → 29", "No"])
    buf = io.BytesIO()
    wb.save(buf)
    r = client.post("/api/import/planes", files={"file": ("p.xlsx", buf.getvalue())})
    assert r.status_code == 200, r.text
    assert r.json()["wow"] == {"levels": 1, "phases": 2, "steps": 2}
    plan = client.get(f"/api/trackers/{tid}").json()["plan"]
    phase1 = plan["blocks"][0]["phases"][0]
    assert phase1["done"] and plan["blocks"][0]["current"] == plan["blocks"][0]["phases"][1]["id"]
    nxt = plan["next_step"]
    plan = client.patch(f"/api/plan-steps/{nxt}", json={"done": True}).json()["plan"]
    assert plan["next_step"] is None and plan["steps_done"] == 2


def test_plan_order_follows_steps(client):
    """Las fases van en el orden del paso a paso, no en el de la lista de personajes."""
    from sqlmodel import Session

    from app import db
    from app.models import PlanPhase, PlanStep, PlanTarget

    gid = client.post("/api/games", json={"name": "World of Warcraft: Forever", "in_collection": True}).json()["id"]
    tid = client.post("/api/trackers", json={"game_id": gid, "kind": "levels"}).json()["id"]
    for name, lvl in (("Cromn Cruach", 28), ("Elfulgencia Birlabolsas", 6), ("SanaSana Culorana", 6), ("Azrik Niflheim", 6)):
        items = client.post(f"/api/trackers/{tid}/items", json={"name": name, "level": lvl}).json()["items"]
    with Session(db.get_engine()) as s:
        ph = PlanPhase(tracker_id=tid, number=1, title="Fase 1", target=10)
        s.add(ph)
        s.commit()
        for n, i in enumerate(items, start=1):
            s.add(PlanTarget(phase_id=ph.id, item_id=i["id"], order=n))
        for n, who in enumerate(("Mago (Azrik)", "Sacerdote (Sanasana)", "Paladín (Cromn)", "Pícara (Elfulgencia)", "Brujo (Azrik)"), start=11):
            s.add(PlanStep(tracker_id=tid, number=n, who=who, text="Un nivel", done=n == 11))
        s.commit()

    def check(first, order):
        t = client.get(f"/api/trackers/{tid}").json()
        rows = t["plan"]["blocks"][0]["phases"][0]["targets"]
        assert [(r["name"].split()[0], r["order"]) for r in rows] == order
        assert t["unit"] == "pasos" and t["total"] == 5 and t["done"] == t["plan"]["steps_done"] > 0
        assert rows[0]["next"] and t["next"]["name"].startswith(first)
        return t["plan"]["next_step"]

    step = check("SanaSana", [("SanaSana", 12), ("Elfulgencia", 14), ("Azrik", 15), ("Cromn", None)])
    client.patch(f"/api/plan-steps/{step}", json={"done": True})
    # Le toca aunque ya haya pasado la meta de la fase
    check("Cromn", [("Cromn", 13), ("Elfulgencia", 14), ("Azrik", 15), ("SanaSana", None)])


def test_sync_warframe(client, monkeypatch):
    tid = _tracker(client, "Warframe", "checklist", [{"name": "Capítulo 2"}])
    seen = {}

    async def wf(name, platform):
        seen["args"] = (name, platform)
        return {
            "Results": [{"DisplayName": "Tenno123", "PlayerLevel": 17, "GuildName": "Clan",
                         "Missions": [{"Tag": "SolNode1", "Completes": 3}, {"Tag": "SolNode2", "Completes": 0}]}],
            "Stats": {"TimePlayedSec": 360000, "MissionsCompleted": 1234},
            "platform": "pc",
        }

    monkeypatch.setitem(integrations._fetch, "warframe", wf)
    out = client.put("/api/integrations", json={"warframe_name": " Tenno123 ", "warframe_platform": "ps"}).json()
    assert out["warframe_name"] == "Tenno123" and out["warframe_platform"] == "ps"
    out = client.post("/api/integrations/sync", params={"wait": True}).json()
    assert out["results"]["warframe"]["mastery"] == 17 and seen["args"] == ("Tenno123", "ps")
    assert client.get("/api/integrations").json()["warframe_platform"] == "pc"  # se recuerda la que funciona
    detail = client.get(f"/api/trackers/{tid}").json()
    facts = {f["label"]: f["value"] for f in detail["profile"]["facts"]}
    assert facts["Rango de maestría"] == "17" and facts["Horas jugadas"] == "100" and facts["Nodos del mapa estelar"] == "1"
    assert client.get(f"/api/games/{detail['game']['id']}").json()["entry"]["hours_played"] == 100


def test_sync_hsr(client, monkeypatch):
    tid = _tracker(client, "Honkai: Star Rail", "checklist", [{"name": "Penacony"}])

    async def hsr(uid):
        assert uid == "700000001"
        return {"uid": uid, "detailInfo": {"nickname": "Trazacaminos", "level": 62, "worldLevel": 6,
                                           "recordInfo": {"avatarCount": 40, "achievementCount": 500}}}

    monkeypatch.setitem(integrations._fetch, "hsr", hsr)
    assert client.put("/api/integrations", json={"hsr_uid": "abc"}).status_code == 422
    client.put("/api/integrations", json={"hsr_uid": "700000001"})
    out = client.post("/api/integrations/sync", params={"wait": True}).json()
    assert out["results"]["hsr"]["level"] == 62
    facts = {f["label"]: f["value"] for f in client.get(f"/api/trackers/{tid}").json()["profile"]["facts"]}
    assert facts["Nivel de trazacaminos"] == "62" and facts["Equilibrio"] == "6" and facts["Personajes"] == "40"


def test_sync_romm(client, monkeypatch):
    from app import romm
    from app.config import get_settings

    gid = client.post("/api/games", json={"name": "Final Fantasy IX", "in_collection": True}).json()["id"]

    async def roms():
        return [{"id": 42, "name": "Final Fantasy IX (Disc 1)", "igdb_id": None, "platform_display_name": "PlayStation"}]

    monkeypatch.setitem(romm._fetch, "roms", roms)
    monkeypatch.setenv("ROMM_URL", "http://romm:8080")
    monkeypatch.setenv("ROMM_PUBLIC_URL", "https://ejemplo.es/romm/")
    monkeypatch.setenv("ROMM_USER", "lector")
    monkeypatch.setenv("ROMM_PASSWORD", "x")
    get_settings.cache_clear()
    try:
        out = client.post("/api/integrations/sync", params={"wait": True}).json()
        assert out["results"]["romm"]["linked"] == 1
        g = client.get(f"/api/games/{gid}").json()
        assert g["romm_url"] == "https://ejemplo.es/romm/rom/42" and g["romm_platform"] == "PlayStation"
    finally:
        get_settings.cache_clear()


def test_sync_retroachievements(client, monkeypatch):
    from app import retro
    from app.config import get_settings

    gid = client.post("/api/games", json={"name": "Fire Emblem: Path of Radiance", "in_collection": True}).json()["id"]

    async def fake():
        return {
            "games": [
                {"GameID": 1234, "Title": "Fire Emblem: Path of Radiance", "ConsoleName": "GameCube",
                 "LastPlayed": "2026-12-21 15:00:00", "NumPossibleAchievements": 60, "NumAchieved": 23},
                {"GameID": 9, "Title": "Juego que no tengo", "NumPossibleAchievements": 10},
            ],
            "summary": {"LastGameID": 1234, "RichPresenceMsg": "Capítulo 12"},
        }

    monkeypatch.setitem(retro._fetch, "retro", fake)
    monkeypatch.setenv("RA_USER", "yo")
    monkeypatch.setenv("RA_API_KEY", "x")
    get_settings.cache_clear()
    try:
        out = client.post("/api/integrations/sync", params={"wait": True}).json()
        assert out["results"]["retro"]["linked"] == 1 and out["results"]["retro"]["missing"] == ["Juego que no tengo"]
        r = client.get(f"/api/games/{gid}").json()["retro"]
        assert (r["achieved"], r["total"], r["percent"], r["presence"]) == (23, 60, 38, "Capítulo 12")
        assert retro.retro_line(r) == "Logros 23/60 · jugado el 21/12 · Capítulo 12"
    finally:
        get_settings.cache_clear()


def _warframe_http(monkeypatch, answers):
    """Simula Warframe: {servidor: (código, json)} y apunta lo que se le pide."""
    import httpx

    asked, real = [], httpx.AsyncClient

    def handler(req):
        asked.append((req.url.host.split(".")[0], dict(req.url.params)))
        code, body = answers.get(asked[-1][0], (409, "Could not find requested account"))
        return httpx.Response(code, text=body) if isinstance(body, str) else httpx.Response(code, json=body)

    monkeypatch.setattr(httpx, "AsyncClient", lambda **k: real(transport=httpx.MockTransport(handler)))
    return asked


def test_warframe_by_account_id_on_any_platform(monkeypatch):
    import asyncio

    asked = _warframe_http(monkeypatch, {"api-ps4": (200, {"Results": [{"PlayerLevel": 9}]})})
    data = asyncio.run(integrations.fetch_warframe("505875FB1A4D80894A000000", "pc"))
    assert data["Results"][0]["PlayerLevel"] == 9 and data["platform"] == "ps"
    assert asked == [(h, {"playerId": "505875fb1a4d80894a000000"}) for h in ("api", "api-ps4")]
    asked.clear()
    asyncio.run(integrations.fetch_warframe("505875fb1a4d80894a000000", "ps"))
    assert [h for h, _ in asked] == ["api-ps4"]


def test_warframe_does_not_insist_when_throttled(monkeypatch):
    import asyncio

    import pytest

    asked = _warframe_http(monkeypatch, {"api": (409, "")})
    with pytest.raises(RuntimeError, match="ahora mismo"):
        asyncio.run(integrations.fetch_warframe("505875fb1a4d80894a000000"))
    assert len(asked) == 1


def test_warframe_says_what_to_put(monkeypatch):
    import asyncio

    import pytest

    asked = _warframe_http(monkeypatch, {})
    with pytest.raises(RuntimeError, match="ID de cuenta"):
        asyncio.run(integrations.fetch_warframe("Tenno123"))
    assert asked == []
    with pytest.raises(RuntimeError, match="copiado entero"):
        asyncio.run(integrations.fetch_warframe("505875fb1a4d80894a000000"))
    assert len(asked) == 4


def test_warframe_id_from_what_is_pasted(client):
    wid = "505875fb1a4d80894a000000"
    for text in (
        f" {wid.upper()} ",
        f'{{"other":"{"a" * 24}","user_id":"{wid}","name":"x"}}',
        f"%7B%22user_id%22%3A%22{wid}%22%2C%22name%22%3A%22x%22%7D",
        f"Sys [Info]: Logged in Tenno123 ({wid})",
    ):
        assert client.put("/api/integrations", json={"warframe_name": text}).json()["warframe_name"] == wid
    assert client.put("/api/integrations", json={"warframe_name": " Tenno123 "}).json()["warframe_name"] == "Tenno123"
    assert client.put("/api/integrations", json={"warframe_name": "session=" + "z" * 60}).status_code == 422
