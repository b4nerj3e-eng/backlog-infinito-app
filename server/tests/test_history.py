"""Fechas, trofeos y logros de las tiendas, duración que cuenta y aviso de versión."""
import asyncio
from datetime import date

import httpx
import pytest
from sqlmodel import Session, select

from app import history, stores, version
from app.models import Entry, Game, PlaySession, StoreGame, TrophySet

LODESTONE = """
<div class="parts__total">2 Total</div><li class="btn__pager__current">Page 1 of 1</li>
<li class="entry"><a href="/lodestone/character/1/achievement/detail/2893/" class="entry__achievement">
<img src="https://lds-img.finalfantasyxiv.com/a.png?n7" width="40"><script>
document.getElementById('x').innerHTML = ldst_strftime(1798238271, 'YMD');</script>
<p class="entry__activity__txt">Character achievement "The Sweet Science IX" earned!</p></a></li>
<li class="entry"><a href="/lodestone/character/1/achievement/detail/12/" class="entry__achievement">
<img src="https://lds-img.finalfantasyxiv.com/b.png?n7" width="40"><script>
document.getElementById('y').innerHTML = ldst_strftime(1577880000, 'YMD');</script>
<p class="entry__activity__txt">Character achievement &quot;To Crush Your Enemies I&quot; earned!</p></a></li>
"""


def psn_title(sid, name, platform="PS4", earned=(0, 0, 1, 1), last="2023-05-20T22:30:00Z", service="trophy"):
    grades = ("platinum", "gold", "silver", "bronze")
    return {
        "npCommunicationId": sid,
        "npServiceName": service,
        "trophyTitleName": name,
        "trophyTitlePlatform": platform,
        "trophySetVersion": "01.00",
        "earnedTrophies": dict(zip(grades, earned)),
        "definedTrophies": dict(zip(grades, (1, 1, 1, 1))),
        "lastUpdatedDateTime": last,
    }


NAMES = {
    "trophies": [
        {"trophyId": 0, "trophyType": "platinum", "trophyName": "Leyenda", "trophyDetail": "Consigue todos los trofeos", "trophyGroupId": "default"},
        {"trophyId": 1, "trophyType": "silver", "trophyName": "El final", "trophyDetail": "Completa la historia", "trophyGroupId": "default"},
        {"trophyId": 2, "trophyType": "bronze", "trophyName": "Primeros pasos", "trophyDetail": "Completa el capítulo 1 de la historia", "trophyGroupId": "default"},
        {"trophyId": 3, "trophyType": "gold", "trophyName": "Extra", "trophyDetail": "Secreto", "trophyHidden": True, "trophyGroupId": "001"},
    ]
}
MINE = {
    "trophies": [
        {"trophyId": 0, "earned": False, "trophyEarnedRate": "2.1"},
        # Las 23:30 UTC ya son del día siguiente en España
        {"trophyId": 1, "earned": True, "earnedDateTime": "2023-05-10T23:30:00Z", "trophyEarnedRate": "40.5"},
        {"trophyId": 2, "earned": True, "earnedDateTime": "2023-05-01T10:00:00Z", "trophyEarnedRate": "90"},
        {"trophyId": 3, "earned": False},
    ]
}


@pytest.fixture
def psn(monkeypatch):
    """PlayStation simulada: `sets` y `titles` se cambian en cada prueba; `asked` apunta las listas pedidas."""
    state = {"sets": [], "titles": {}, "asked": [], "played": []}

    async def sets():
        return state["sets"]

    async def titles(ids):
        return {i: state["titles"].get(i, "") for i in ids}

    async def trophies(sid, service):
        state["asked"].append((sid, service))
        return history.psn_items(NAMES, MINE)

    async def played():
        return state["played"]

    monkeypatch.setattr(history, "PAUSE", 0)
    monkeypatch.setattr(history, "psn_configured", lambda: True)
    monkeypatch.setitem(history._fetch, "psn_sets", sets)
    monkeypatch.setitem(history._fetch, "psn_title_sets", titles)
    monkeypatch.setitem(history._fetch, "psn_list", trophies)
    monkeypatch.setattr(stores, "_psn_fetcher", played)
    return state


def add(client, name, **entry):
    gid = client.post("/api/games", json={"name": name}).json()["id"]
    if entry:
        assert client.patch(f"/api/games/{gid}/entry", json=entry).status_code == 200
    return gid


def sync(engine):
    with Session(engine) as s:
        asyncio.run(stores.sync_all(s))
        asyncio.run(history.fill_lists(s))


def test_day_of():
    assert stores.day_of("2023-05-10T23:30:00Z") == date(2023, 5, 11)
    assert stores.day_of("2024-01-05 23:30:00") == date(2024, 1, 6)
    assert stores.day_of(1700000000) == date(2023, 11, 14)
    assert stores.day_of(86400) is None and stores.day_of(0) is None and stores.day_of(None) is None and stores.day_of("ayer") is None


def test_psn_dates_and_trophies(client, engine, psn):
    gid = add(client, "God of War", platform="PS4")
    psn["played"] = [
        {"store_id": "CUSA1", "name": "God of War", "minutes": 1200, "platform": "PS4", "first": date(2023, 4, 28), "last": date(2023, 5, 21), "plays": 14}
    ]
    psn["sets"] = [psn_title("NPWR1", "God of War 2018")]  # otro nombre: manda el enlace de la tienda
    psn["titles"] = {"CUSA1": "NPWR1"}
    sync(engine)
    d = client.get(f"/api/games/{gid}").json()
    assert d["history"] == {"started_on": "2023-04-28", "started_from": "PlayStation", "last_on": "2023-05-21", "plays": 14}
    (t,) = d["trophies"]
    assert (t["earned"], t["total"], t["counts"]["silver"]) == (2, 4, [1, 1])
    (full,) = client.get(f"/api/games/{gid}/trophies").json()
    assert [i["name"] for i in full["items"]][:2] == ["El final", "Primeros pasos"]
    assert full["items"][0]["day"] == "2023-05-11" and full["items"][0]["rarity"] == 40.5
    assert psn["asked"] == [("NPWR1", "trophy")]
    sync(engine)  # sin cambios no se vuelve a pedir
    assert len(psn["asked"]) == 1
    psn["sets"] = [psn_title("NPWR1", "God of War 2018", last="2023-06-01T10:00:00Z")]
    sync(engine)
    assert len(psn["asked"]) == 2
    m = client.get("/api/months/2023-05").json()
    assert m["trophies"][0]["game"]["id"] == gid and m["trophies"][0]["earned"] == 2
    s = client.get("/api/trophies/summary").json()
    assert s["stores"][0]["earned"] == 2 and s["recent"][0]["name"] == "El final"


def test_started_by_hand_wins(client, engine, psn):
    gid = add(client, "Bloodborne", platform="PS4")
    psn["played"] = [{"store_id": "C", "name": "Bloodborne", "minutes": 60, "platform": "PS4", "first": date(2022, 1, 2), "last": date(2022, 2, 2)}]
    sync(engine)
    client.patch(f"/api/games/{gid}/entry", json={"started_on": "2021-12-25"})
    sync(engine)
    h = client.get(f"/api/games/{gid}").json()["history"]
    assert h["started_on"] == "2021-12-25" and h["started_from"] == "manual"
    client.patch(f"/api/games/{gid}/entry", json={"started_on": None})
    assert client.get(f"/api/games/{gid}").json()["history"]["started_on"] == "2022-01-02"


def test_ps3_sets_by_name_and_platform(client, engine, psn):
    ps3 = add(client, "Folklore", platform="PS3")
    ps5 = add(client, "Demon's Souls", platform="PS5")
    psn["sets"] = [
        psn_title("NPWR3", "Folklore Trophies", platform="PS3"),
        psn_title("NPWR9", "Demon's Souls", platform="PS3"),  # el de PS3 no es el remake de PS5
    ]
    sync(engine)
    (t,) = client.get(f"/api/games/{ps3}").json()["trophies"]
    assert not client.get(f"/api/games/{ps5}").json()["trophies"]
    # «No son de este juego» se respeta en las siguientes sincronizaciones
    assert client.delete(f"/api/trophies/{t['id']}/link").json()["trophies"] == []
    sync(engine)
    assert client.get(f"/api/games/{ps3}").json()["trophies"] == []


def test_trophy_error_does_not_stop_hours(client, engine, psn, monkeypatch):
    gid = add(client, "Ico", platform="PS4")
    psn["played"] = [{"store_id": "C", "name": "Ico", "minutes": 600, "platform": "PS4"}]

    async def boom():
        raise RuntimeError("caído")

    monkeypatch.setitem(history._fetch, "psn_sets", boom)
    sync(engine)
    assert client.get(f"/api/games/{gid}").json()["entry"]["hours_played"] == 10
    assert "caído" in client.get("/api/trophies/summary").json()["error"]
    assert client.get("/api/alerts").json() == []


def test_steam_achievements(client, engine, monkeypatch):
    gid = add(client, "Hades")
    asked = []

    async def owned():
        return [
            {"store_id": "1145360", "name": "Hades", "minutes": 300, "first": None, "last": date(2024, 2, 10)},
            {"store_id": "9", "name": "Otro", "minutes": 300},
        ]

    async def steam_list(appid):
        asked.append(appid)
        return history.steam_items(
            appid,
            [{"apiname": "A", "achieved": 1, "unlocktime": 1706000000, "name": "Huida", "description": "Escapa"}, {"apiname": "B", "achieved": 0, "unlocktime": 0}],
            [{"name": "A", "displayName": "Huida", "icon": "https://x/a.jpg"}, {"name": "B", "displayName": "Oculto", "hidden": 1, "icongray": "b.jpg"}],
            {"A": "33.33", "B": 1},
        )

    monkeypatch.setattr(history, "PAUSE", 0)
    monkeypatch.setattr(history, "steam_configured", lambda: True)
    monkeypatch.setattr(stores, "_fetcher", owned)
    monkeypatch.setitem(history._fetch, "steam_list", steam_list)
    sync(engine)
    assert asked == ["1145360"]  # solo los de tu colección
    d = client.get(f"/api/games/{gid}").json()
    assert d["trophies"][0]["earned"] == 1 and d["trophies"][0]["total"] == 2
    # Steam no dio la primera partida: vale el primer logro, y se dice
    assert d["history"]["started_on"] == "2024-01-23" and d["history"]["started_from"] == "primer logro"
    items = client.get(f"/api/games/{gid}/trophies").json()[0]["items"]
    assert items[0]["rarity"] == 33.3 and items[1]["hidden"] and items[1]["icon"].endswith("/1145360/b.jpg")


def test_steam_private_stops_and_tells(client, engine, monkeypatch):
    add(client, "Uno"), add(client, "Dos")
    asked = []

    async def owned():
        return [{"store_id": str(i), "name": n, "minutes": 60} for i, n in ((1, "Uno"), (2, "Dos"))]

    async def private(appid):
        asked.append(appid)
        raise history.SteamPrivate("en privado")

    monkeypatch.setattr(history, "PAUSE", 0)
    monkeypatch.setattr(history, "steam_configured", lambda: True)
    monkeypatch.setattr(stores, "_fetcher", owned)
    monkeypatch.setitem(history._fetch, "steam_list", private)
    sync(engine)
    assert len(asked) == 1 and client.get("/api/trophies/summary").json()["error"] == "en privado"


def test_steam_does_not_wait_for_psn(client, engine, psn, monkeypatch):
    names = ["Uno", "Dos", "Tres", "Hades"]
    ids = {n: add(client, n, platform="PC" if n == "Hades" else "PS4") for n in names}
    psn["sets"] = [psn_title(n, n) for n in names[:3]]

    async def owned():
        return [{"store_id": "7", "name": "Hades", "minutes": 60}]

    async def steam_list(appid):
        return [history._item("A", None, None, date(2024, 1, 1), earned=True)]

    monkeypatch.setattr(history, "PAUSE", 0)
    monkeypatch.setattr(history, "steam_configured", lambda: True)
    monkeypatch.setattr(stores, "_fetcher", owned)
    monkeypatch.setitem(history._fetch, "steam_list", steam_list)
    with Session(engine) as s:
        asyncio.run(stores.sync_all(s))
        # Antes de bajar nada, la ficha ya dice que hay logros por pedir
        assert client.get(f"/api/games/{ids['Hades']}").json()["trophies"][0]["total"] is None
        turns = [s.get(TrophySet, i).store for i in history._todo(s, 100)]
        assert sorted(turns[:2]) == ["psn", "steam"] and len(turns) == 4
    assert client.get(f"/api/games/{ids['Hades']}/trophies").json()[0]["earned"] == 1


def test_steam_game_without_achievements_shows_nothing(client, engine, monkeypatch):
    gid = add(client, "Hades")

    async def owned():
        return [{"store_id": "7", "name": "Hades", "minutes": 60}]

    async def steam_list(appid):
        return []

    monkeypatch.setattr(history, "steam_configured", lambda: True)
    monkeypatch.setattr(stores, "_fetcher", owned)
    monkeypatch.setitem(history._fetch, "steam_list", steam_list)
    with Session(engine) as s:
        asyncio.run(stores.sync_all(s))
    assert client.get(f"/api/games/{gid}/trophies").json() == []
    assert client.get(f"/api/games/{gid}").json()["trophies"] == []


@pytest.mark.parametrize("text,kind", [("Profile is not public", "público"), ("Forbidden", "STEAM_API_KEY")])
def test_steam_403_says_why(monkeypatch, text, kind):
    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **k: real(transport=httpx.MockTransport(lambda req: httpx.Response(403, text=text))))
    with pytest.raises(RuntimeError, match=kind):
        asyncio.run(history.fetch_steam_list("1"))


def test_list_that_does_not_exist_is_not_asked_again(client, engine, psn, monkeypatch):
    add(client, "Ico", platform="PS4")
    psn["sets"] = [psn_title("N", "Ico")]
    asked = []

    async def missing(sid, service):
        asked.append(sid)
        req = httpx.Request("GET", "https://x")
        raise httpx.HTTPStatusError("404", request=req, response=httpx.Response(404, request=req))

    monkeypatch.setitem(history._fetch, "psn_list", missing)
    sync(engine)
    sync(engine)
    assert asked == ["N"]


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Completa la historia", True),
        ("Termina el juego en cualquier dificultad", True),
        ("Completa el modo historia", True),
        ("Finish the main story", True),
        ("Beat the game", True),
        ("Completa el capítulo 3 de la historia", False),
        ("Completa 10 partidas del juego", False),
        ("Completa una misión secundaria", False),
        ("Complete the side story", False),
        ("Juega durante 10 horas", False),
    ],
)
def test_story_end(text, expected):
    assert history.is_story_end({"name": "X", "detail": text}) is expected


def test_finish_dates_are_proposed_not_imposed(client, engine, psn):
    only_year = add(client, "Uno", platform="PS4", status="terminado", completion_date="2023-12-31")
    exact = add(client, "Dos", platform="PS4", status="terminado", completion_date="2023-03-03")
    other_year = add(client, "Tres", platform="PS4", status="terminado", completion_date="2019-12-31")
    psn["sets"] = [psn_title(f"N{i}", n) for i, n in enumerate(("Uno", "Dos", "Tres"))]
    sync(engine)
    rows = client.get("/api/finish-dates").json()
    # Dos ya tiene día y los trofeos de Tres son de otro año
    assert [(r["game"]["id"], r["day"]) for r in rows] == [(only_year, "2023-05-11")] and "El final" in rows[0]["why"]
    assert client.get(f"/api/games/{only_year}").json()["entry"]["completion_date"] == "2023-12-31"
    assert client.post("/api/finish-dates", json={"accept": [only_year]}).json() == []
    assert client.get(f"/api/games/{only_year}").json()["entry"]["completion_date"] == "2023-05-11"
    assert client.get(f"/api/games/{exact}").json()["entry"]["completion_date"] == "2023-03-03"
    client.patch(f"/api/games/{other_year}/entry", json={"completion_date": "2023-12-31"})
    assert client.get("/api/finish-dates").json()
    assert client.post("/api/finish-dates", json={"refuse": [other_year]}).json() == []


def test_retro_awards_and_hours(client, engine, monkeypatch):
    from app import retro

    gid = add(client, "Fire Emblem: Path of Radiance", status="terminado", completion_date="2025-12-31")

    async def fake():
        return {
            "games": [],
            "progress": [
                {"GameID": 77, "Title": "Fire Emblem: Path of Radiance", "ConsoleName": "GameCube", "MaxPossible": 2, "NumAwarded": 1,
                 "HighestAwardKind": "beaten-softcore", "HighestAwardDate": "2025-08-09T18:00:00+00:00", "MostRecentAwardedDate": "2025-08-20T18:00:00+00:00"},
                {"GameID": 78, "Title": "No lo tengo"},
            ],
            "summary": {},
        }

    async def detail(ra_id):
        return {"UserTotalPlaytime": 7200, "NumDistinctPlayers": 50, "Achievements": {"1": {"ID": 1, "Title": "Prólogo", "DateEarned": "2025-08-20 18:00:00", "NumAwarded": 5, "BadgeName": "9"}, "2": {"ID": 2, "Title": "Fin"}}}

    monkeypatch.setattr(history, "PAUSE", 0)
    monkeypatch.setattr(retro, "configured", lambda: True)
    monkeypatch.setitem(retro._fetch, "retro", fake)
    monkeypatch.setitem(history._fetch, "retro_list", detail)
    with Session(engine) as s:
        asyncio.run(retro.sync_retro(s))
        asyncio.run(history.fill_lists(s))
    d = client.get(f"/api/games/{gid}").json()
    assert d["trophies"][0]["award"] == "beaten-softcore" and d["entry"]["hours_played"] == 2
    assert client.get("/api/finish-dates").json()[0]["day"] == "2025-08-09"
    with Session(engine) as s:
        assert len(s.exec(select(TrophySet)).all()) == 1


def test_ff14_achievements(client, engine, monkeypatch):
    from app import integrations

    got = integrations.parse_lodestone_achievements(LODESTONE)
    assert got["total"] == 2 and [i["name"] for i in got["items"]] == ["The Sweet Science IX", "To Crush Your Enemies I"]
    gid = add(client, "Final Fantasy XIV Online")
    known = []

    async def fake(cid, seen):
        known.append(seen)
        return got

    monkeypatch.setitem(integrations._fetch, "lodestone_achievements", fake)
    for _ in range(2):
        with Session(engine) as s:
            asyncio.run(integrations._ff14_achievements(s, "1", gid))
            s.commit()
    assert known == [set(), {"2893", "12"}]
    d = client.get(f"/api/games/{gid}").json()
    assert d["trophies"][0]["earned"] == 2 and d["trophies"][0]["total"] is None
    assert d["history"]["started_on"] == "2020-01-01"
    assert len(client.get(f"/api/games/{gid}/trophies").json()[0]["items"]) == 2


def test_store_session_goes_to_the_day_played(client, engine):
    from app.sessions import record_store_deltas

    gid = add(client, "Celeste")
    with Session(engine) as s:
        sg = StoreGame(store="steam", store_id="1", name="Celeste", game_id=gid)
        s.add(sg)
        # La última es una fecha rara: va a hoy
        for minutes, today, last in ((60, 20, None), (120, 21, date(2026, 12, 20)), (180, 22, date(2026, 1, 1))):
            sg.playtime_minutes, sg.last_played = minutes, last
            record_store_deltas(s, date(2026, 12, today))
        assert [p.day for p in s.exec(select(PlaySession).order_by(PlaySession.id)).all()] == [date(2026, 12, 20), date(2026, 12, 22)]


def test_unlink_store_takes_its_trophies(client, engine, psn):
    gid = add(client, "Ico", platform="PS4")
    psn["played"] = [{"store_id": "C", "name": "Ico", "minutes": 600, "platform": "PS4"}]
    psn["sets"], psn["titles"] = [psn_title("N", "Ico PS4")], {"C": "N"}
    sync(engine)
    assert client.get(f"/api/games/{gid}").json()["trophies"]
    assert client.delete(f"/api/games/{gid}/store-link").json()["trophies"] == []


def test_duration_goal(client, engine):
    gid = add(client, "Oblivion")
    with Session(engine) as s:
        g = s.get(Game, gid)
        g.hltb_main, g.hltb_extra, g.hltb_complete = 28, 100, None
        s.add(g)
        s.commit()

    def patch(**body):
        d = client.patch(f"/api/games/{gid}/entry", json=body).json()
        return d["estimate_hours"], d["entry"]["duration_goal"]

    assert client.get(f"/api/games/{gid}").json()["estimate_hours"] == 28  # por defecto, historia
    assert patch(duration_goal="extra") == (100, "extra")
    assert patch(duration_goal="complete") == (100, "complete")  # sin dato: la más larga que haya
    assert patch(estimate_hours=60) == (60, "complete")  # lo escrito a mano manda
    assert patch(duration_goal="main") == (28, "main")  # y al elegir otra se quita


def test_imported_estimate_stays_as_backup(client, engine):
    gid = add(client, "Raro")
    with Session(engine) as s:
        e = s.exec(select(Entry).where(Entry.game_id == gid)).one()
        e.estimate_hours = 12
        s.add(e)
        s.commit()
    assert client.patch(f"/api/games/{gid}/entry", json={"duration_goal": "extra"}).json()["estimate_hours"] == 12


def test_version(client, monkeypatch, tmp_path):
    async def latest():
        return {"tag_name": "v0.1.70", "html_url": "https://p", "body": "Novedades", "assets": [{"name": "a.apk", "browser_download_url": "https://a.apk"}]}

    monkeypatch.setitem(version._fetch, "latest", latest)
    monkeypatch.setitem(version._cache, "at", 0.0)
    monkeypatch.setattr(version, "web_dir", lambda: tmp_path)
    (tmp_path / "version.txt").write_text("69\n")
    v = client.get("/api/version").json()
    assert v["latest"]["code"] == 70 and v["latest"]["apk_url"] == "https://a.apk" and v["web_code"] == 69

    async def offline():
        raise httpx.ConnectError("x")

    monkeypatch.setitem(version._fetch, "latest", offline)
    monkeypatch.setitem(version._cache, "at", 0.0)
    assert client.get("/api/version").json()["latest"]["code"] == 70  # se queda con lo último que supo


def test_backup_keeps_trophies(client, engine, psn):
    add(client, "Ico", platform="PS4")
    psn["sets"] = [psn_title("N", "Ico")]
    sync(engine)
    data = client.get("/api/backup").content
    assert client.post("/api/backup/restore", files={"file": ("c.json", data)}).status_code == 200
    with Session(engine) as s:
        ts = s.exec(select(TrophySet)).one()
        assert ts.first_on == date(2023, 5, 1) and len(ts.items) == 4
        assert s.exec(select(StoreGame)).all() == []
