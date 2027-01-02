from datetime import date

from .conftest import FIXTURES
from .excel_fixture import build_excel


def _load(client):
    files = {
        "collection": ("c.csv", (FIXTURES / "GameCollection.csv").read_bytes(), "text/csv"),
        "wishlist": ("w.csv", (FIXTURES / "Wishlist.csv").read_bytes(), "text/csv"),
        "lists": ("l.csv", (FIXTURES / "Lists.csv").read_bytes(), "text/csv"),
    }
    r = client.post("/api/import/infinite-backlog", files=files)
    assert r.status_code == 200, r.text
    r = client.post("/api/import/carriles", files={"file": ("x.xlsx", build_excel(), "application/octet-stream")})
    assert r.status_code == 200, r.text


def test_health_is_public(client):
    client.headers.pop("Authorization")
    assert client.get("/health").json() == {"ok": True}


def test_token_required(client):
    client.headers.pop("Authorization")
    assert client.get("/api/lanes").status_code == 401
    assert client.get("/api/lanes", headers={"Authorization": "Bearer otro"}).status_code == 401


def test_lanes_and_finishing_a_game(client):
    _load(client)
    data = client.get("/api/lanes", params={"today": "2026-12-12"}).json()
    assert data["hours_per_day"] == 2
    # Cada hueco, un juego; el resto de las colas del Excel está en Pendientes, aparte de la Reserva
    assert (data["pending"], data["free"], data["waiting"], data["reserve"]) == (2, 0, 2, 2)
    c1 = data["lanes"][0]
    assert c1["code"] == "C1"
    assert c1["current"]["name"] == "Star Wars Outlaws"
    assert c1["current"]["end"] == "2026-12-31"
    assert data["next_to_finish"]["code"] == "C1"

    item_id = c1["current"]["item_id"]
    data = client.post(f"/api/lanes/items/{item_id}/done", json={"finished_on": "2026-12-20"}).json()
    # El hueco se queda libre hasta que elijas
    assert data["lanes"][0]["current"] is None and data["free"] == 1 and (data["waiting"], data["reserve"]) == (2, 2)
    game = client.get(f"/api/games/{c1['current']['id']}").json()
    assert game["status"] == "terminado"
    assert game["lane"]["done"] is True

    data = client.post(f"/api/lanes/items/{item_id}/undo").json()
    assert data["lanes"][0]["current"]["name"] == "Star Wars Outlaws"


def test_lanes_bring_wide_art(client, session):
    from app.models import Game

    _load(client)
    url = lambda: client.get("/api/lanes").json()["lanes"][0]["current"]["background_url"]  # noqa: E731
    game = session.get(Game, client.get("/api/lanes").json()["lanes"][0]["current"]["id"])
    game.hero_url = game.background_url = None
    game.screenshots = []
    session.add(game)
    session.commit()
    assert url() is None
    game.screenshots = ["https://images.igdb.com/captura.jpg"]
    session.add(game)
    session.commit()
    assert url() == "https://images.igdb.com/captura.jpg"
    game.hero_url = "https://images.igdb.com/cabecera.jpg"
    session.add(game)
    session.commit()
    assert url() == "https://images.igdb.com/cabecera.jpg"


def test_today_row_says_the_subgenre(client):
    _load(client)
    lane = client.get("/api/lanes").json()["lanes"][0]
    client.put(f"/api/lanes/active/{lane['current']['id']}", json={"active": True})
    row = next(r for r in client.get("/api/relleno").json()["today"] if r["kind"] == "backlog")
    assert row["badge"] == lane["current"]["subgenre"]["label"]


def _reserve(client):
    data = client.get("/api/lanes/reserve").json()
    return [g["name"] for g in data["next"]], [g["name"] for g in data["rest"]], {g["name"]: g for g in data["next"] + data["rest"]}


def test_next_ones_go_first_unless_they_repeat_subgenre(client):
    _load(client)
    pinned, rest, games = _reserve(client)
    assert pinned == [] and set(rest) == {"Tales of Vesperia: Definitive Edition", "Starfield", "Ys IX: Monstrum Nox", "Anonymous;Code"}
    # Los que venían de las colas conservan el orden en que tocaban
    queued = sorted((g for g in games.values() if g["name"] in ("Tales of Vesperia: Definitive Edition", "Starfield")), key=lambda g: g["order"])
    assert [g["name"] for g in queued] == ["Tales of Vesperia: Definitive Edition", "Starfield"]
    assert "Lo tienes en Pendientes" in " ".join(f["text"] for f in games["Starfield"]["factors"])

    ids = [games["Starfield"]["id"], games["Ys IX: Monstrum Nox"]["id"]]
    out = client.put("/api/lanes/next", json={"game_ids": ids}).json()
    assert [g["id"] for g in out["next"]] == ids
    up = client.get("/api/lanes").json()["next_to_finish"]["next_up"]
    assert up["game"] == "Starfield" and up["why"].startswith("Porque lo tienes en «Los siguientes»")

    # Si repite subgénero con otro hueco (Tactics Ogre), espera y pasa el siguiente
    subs = client.get("/api/subgenres").json()
    srpg = next(s for s in subs if s["family"] == "SRPG / Táctico")
    client.patch(f"/api/games/{ids[0]}/entry", json={"subgenre_id": srpg["id"]})
    assert client.get("/api/lanes").json()["next_to_finish"]["next_up"]["game"] == "Ys IX: Monstrum Nox"
    waiting = _reserve(client)[2]["Starfield"]
    assert waiting["block"] == "repeated" and "Tactics Ogre: Reborn" in waiting["block_text"]


def test_entering_a_slot(client):
    _load(client)
    games = _reserve(client)[2]
    pick, other = games["Starfield"]["id"], games["Ys IX: Monstrum Nox"]["id"]
    # Con los huecos llenos no cabe nada más
    assert client.post("/api/lanes/enter", json={"game_id": pick}).status_code == 409
    r = client.put(f"/api/games/{pick}/place", json={"place": "lane:C1"})
    assert r.status_code == 422 and "ocupados" in r.json()["detail"]
    assert client.get(f"/api/games/{pick}").json()["place"].startswith("list:")  # sigue donde estaba

    # Cambiarlo por otro: el que sale vuelve a Pendientes
    c1 = client.get("/api/lanes").json()["lanes"][0]["current"]
    data = client.post("/api/lanes/enter", json={"game_id": pick, "replace": c1["id"], "active": True}).json()
    current = data["lanes"][0]["current"]
    assert current["id"] == pick and current["active"] and current["status"] == "jugando"
    assert "Star Wars Outlaws" in _reserve(client)[2]
    assert client.post("/api/lanes/enter", json={"game_id": pick}).status_code == 409

    # Al quedar uno libre, entra ahí
    data = client.delete(f"/api/lanes/items/{current['item_id']}").json()
    assert data["free"] == 1
    data = client.post("/api/lanes/enter", json={"game_id": other}).json()
    assert data["free"] == 0 and data["lanes"][0]["current"]["id"] == other


def test_old_queues_move_to_the_reserve_once(client, session):
    """Al actualizar: cada carril se queda con lo que juegas y su cola pasa a Pendientes sin perder nada."""
    from sqlmodel import select

    from app.models import Game, Lane, LaneItem
    from app.pool import flatten_queues, reserve_ids

    _load(client)
    names = {g.name: g.id for g in session.exec(select(Game)).all()}
    c2 = session.exec(select(Lane).where(Lane.code == "C2")).one()
    # Una base de antes: C2 con cola, y lo que juegas de verdad no es el primero
    for n, name in enumerate(("GTA de prueba", "Otro de prueba")):
        gid = client.post("/api/games", json={"name": name}).json()["id"]
        client.put(f"/api/games/{gid}/place", json={"place": "wishlist"})
        session.add(LaneItem(lane_id=c2.id, game_id=gid, position=900 + n, notes=f"nota {n}"))
        names[name] = gid
    session.commit()
    client.put(f"/api/lanes/active/{names['Otro de prueba']}", json={"active": True})
    before = {li.game_id for li in session.exec(select(LaneItem).where(LaneItem.done == False)).all()} | reserve_ids(session)  # noqa: E712
    assert flatten_queues(session) == 2
    session.commit()
    assert flatten_queues(session) == 0
    lanes = client.get("/api/lanes").json()["lanes"]
    assert lanes[1]["current"]["name"] == "Otro de prueba"
    after = {li.game_id for li in session.exec(select(LaneItem).where(LaneItem.done == False)).all()} | reserve_ids(session)  # noqa: E712
    assert after == before
    assert client.get(f"/api/games/{names['Tactics Ogre: Reborn']}").json()["status"] == "pendiente"


def test_pendientes_and_reserva_are_separate(client, session):
    """Pendientes es lo prioritario y la Reserva, para después: no se mezclan en Colección."""
    from sqlmodel import select

    from app.models import GameList, ListItem
    from app.pool import flatten_queues, has_queues

    _load(client)

    def lists():
        return {l["role"]: l for l in client.get("/api/lists").json()}

    def names(**params):
        out = client.get("/api/games", params={"group": "none", **params}).json()
        return {i["name"] for g in out["groups"] for i in g["items"]}

    waiting = {"Tales of Vesperia: Definitive Edition", "Starfield"}
    reserve = {"Ys IX: Monstrum Nox", "Anonymous;Code"}
    assert names(view="pending") == waiting and names(list_id=lists()["reserva"]["id"]) == reserve

    # La 0.1.84 los dejó juntos en la Reserva: al actualizar, cada uno vuelve a su sitio
    for li in session.exec(select(ListItem).where(ListItem.list_id == lists()["pendientes"]["id"])).all():
        li.list_id = lists()["reserva"]["id"]
        session.add(li)
    session.delete(session.get(GameList, lists()["pendientes"]["id"]))
    session.commit()
    assert names(view="pending") == set()
    assert has_queues(session) and flatten_queues(session) == 2 and not has_queues(session)
    session.commit()
    assert names(view="pending") == waiting and names(list_id=lists()["reserva"]["id"]) == reserve

    # En Carriles se rellenan los huecos de las dos, pero Pendientes va antes
    rest = client.get("/api/lanes/reserve").json()["rest"]
    assert [g["source"] for g in rest] == ["pendientes"] * 2 + ["reserva"] * 2
    up = client.get("/api/lanes").json()["next_to_finish"]["next_up"]
    assert up["game"] in waiting and up["source"] == "pendientes"

    # Al salir de un hueco, cada uno vuelve a la lista de la que salió
    gid = next(g["id"] for g in rest if g["source"] == "reserva")
    c1 = client.get("/api/lanes").json()["lanes"][0]["current"]
    data = client.post("/api/lanes/enter", json={"game_id": gid, "replace": c1["id"]}).json()
    assert client.get(f"/api/games/{c1['id']}").json()["place"] == f"list:{lists()['pendientes']['id']}"
    client.delete(f"/api/lanes/items/{data['lanes'][0]['current']['item_id']}")
    assert client.get(f"/api/games/{gid}").json()["place"] == f"list:{lists()['reserva']['id']}"


def test_suggestions_skip_busy_subgenres(client):
    _load(client)
    # Se libera el de Outlaws; en el otro hueco sigue Tactics Ogre (SRPG).
    subs = client.get("/api/subgenres").json()
    srpg = next(s for s in subs if s["family"] == "SRPG / Táctico")
    ys = _reserve(client)[2]["Ys IX: Monstrum Nox"]["id"]
    client.patch(f"/api/games/{ys}/entry", json={"subgenre_id": srpg["id"]})
    out = client.get("/api/lanes/suggestions").json()
    assert out["best"]["id"] != ys and all(c["game"]["id"] != ys for c in out["criteria"])
    rows = client.get("/api/lanes/suggestions/list").json()["results"]
    assert rows[-1]["id"] == ys and rows[-1]["block"] == "repeated"  # en la lista sí, al final


def test_collection_grouping_and_sorting(client):
    _load(client)
    data = client.get("/api/games", params={"view": "pending", "group": "family", "sort": "hltb"}).json()
    keys = [g["key"] for g in data["groups"]]
    assert "JRPG" in keys
    names = {i["name"] for g in data["groups"] for i in g["items"]}
    # Lo que se está jugando en un carril no sale en Pendientes, sino en Jugando.
    assert "Tactics Ogre: Reborn" not in names
    playing = client.get("/api/games", params={"view": "playing", "group": "none"}).json()
    assert "Tactics Ogre: Reborn" in {i["name"] for i in playing["groups"][0]["items"]}
    assert all(item["kind"] != "dlc" for g in data["groups"] for item in g["items"])

    data = client.get("/api/games", params={"view": "pending", "group": "none", "sort": "hltb"}).json()
    hours = [i["estimate_hours"] for i in data["groups"][0]["items"] if i["estimate_hours"] is not None]
    assert hours == sorted(hours)

    data = client.get("/api/games", params={"view": "wishlist", "group": "none"}).json()
    assert {i["name"] for i in data["groups"][0]["items"]} == {"Anonymous;Code", "Granblue Fantasy: Relink"}

    data = client.get("/api/games", params={"view": "all", "tag": "SteamDeck", "group": "none"}).json()
    assert data["count"] == 1

    lists = client.get("/api/lists").json()
    reserva = next(l for l in lists if l["role"] == "reserva")
    data = client.get("/api/games", params={"list_id": reserva["id"], "group": "none", "sort": "name"}).json()
    assert data["count"] == 2  # los de las colas están en Pendientes


def test_add_game_from_search_into_a_lane(client, fake_metadata):
    igdb, hltb_times, _ = fake_metadata
    igdb.games[999] = {"name": "Tales of Arise", "genres": ["Role-playing (RPG)"], "summary": "Dos mundos."}
    hltb_times["Tales of Arise"] = {"hltb_id": 1, "main": 34.5, "extra": 51.0, "complete": 90.0}
    _load(client)
    c2 = client.get("/api/lanes").json()["lanes"][1]["current"]
    body = {"igdb_id": 999, "destination": "lane"}
    assert client.post("/api/games", json=body).status_code == 409  # no queda hueco
    client.delete(f"/api/games/{client.get('/api/search', params={'q': 'arise'}).json()['results'][0]['game_id'] or 0}")
    client.delete(f"/api/lanes/items/{c2['item_id']}")

    found = client.get("/api/search", params={"q": "arise"}).json()["results"]
    assert found[0]["igdb_id"] == 999 and found[0]["in_collection"] is False

    subs = client.get("/api/subgenres").json()
    jrpg = next(s for s in subs if s["label"] == "JRPG")
    r = client.post(
        "/api/games",
        json={"igdb_id": 999, "destination": "lane", "lane_code": "C2", "platform": "PS5", "format": "Digital", "service": "PSN", "subgenre_id": jrpg["id"]},
    )
    assert r.status_code == 201, r.text
    game_id = r.json()["id"]

    game = client.get(f"/api/games/{game_id}").json()
    assert game["summary"] == "Dos mundos."  # relleno en segundo plano
    assert game["hltb"]["main"] == 34.5 and game["hltb"]["source"] == "hltb"
    assert game["lane"]["code"] == "C2"
    assert game["copies"][0]["service"] == "PSN"

    found = client.get("/api/search", params={"q": "arise"}).json()["results"]
    assert found[0]["in_collection"] is True and found[0]["lane"] == "C2"


def test_hltb_falls_back_to_igdb_time_to_beat(client, fake_metadata):
    igdb, _, _ = fake_metadata
    igdb.games[777] = {"name": "Juego raro", "_ttb": {"main": 12.0, "extra": 15.0, "complete": 20.0}}
    r = client.post("/api/games", json={"igdb_id": 777, "destination": "wishlist"})
    game = client.get(f"/api/games/{r.json()['id']}").json()
    assert game["hltb"]["main"] == 12.0 and game["hltb"]["source"] == "igdb"
    assert game["wishlist"] is True and game["in_collection"] is False


def test_patch_entry_and_settings(client):
    _load(client)
    lanes = client.get("/api/lanes", params={"today": "2026-12-12"}).json()
    outlaws = lanes["lanes"][0]["current"]
    game = client.patch(f"/api/games/{outlaws['id']}/entry", json={"add_hours": 9.5}).json()
    assert game["entry"]["hours_played"] == 9.5
    assert game["remaining_hours"] == 9.5

    lanes = client.get("/api/lanes", params={"today": "2026-12-12"}).json()
    assert lanes["lanes"][0]["current"]["end"] == "2026-12-22"  # quedan 9,5 h a 1 h/día

    assert client.put("/api/settings", json={"hours_per_day": 4}).json()["hours_per_day"] == 4
    lanes = client.get("/api/lanes", params={"today": "2026-12-12"}).json()
    assert lanes["lanes"][0]["current"]["end"] == "2026-12-17"  # 9,5 h a 2 h/día = 4,75 días

    r = client.patch(f"/api/games/{outlaws['id']}/entry", json={"subgenre_id": 9999})
    assert r.status_code == 422


def test_edit_any_game_from_a_list(client):
    _load(client)
    lists = client.get("/api/lists").json()
    reserva = next(gl for gl in lists if gl["role"] == "reserva")
    item = client.get(f"/api/lists/{reserva['id']}").json()["items"][0]
    sub = client.post("/api/subgenres", json={"family": "Roguelike", "variant": "deckbuilder"}).json()

    game = client.patch(
        f"/api/games/{item['id']}/entry",
        json={"subgenre_id": sub["id"], "tags": [" Deck ", "deck", "PSPlus"], "platform": "PS5", "play_platform": "Steam Deck", "priority": "Alta"},
    ).json()
    assert game["subgenre"]["label"] == "Roguelike · deckbuilder"
    assert game["priority"] == "Alta"
    assert set(game["tags"]) >= {"Deck", "PSPlus"} and " Deck " not in game["tags"]
    main = game["copies"][0]
    assert main["platform"] == "PS5" and main["play_platform"] == "Steam Deck"

    game = client.patch(f"/api/games/{item['id']}/entry", json={"play_platform": ""}).json()
    assert game["copies"][0]["play_platform"] is None


def test_metadata_job_keeps_going_after_a_failure(client, fake_metadata):
    from app.metadata import jobs

    _, hltb_times, service = fake_metadata
    calls = []

    async def flaky(name, year=None):
        calls.append(name)
        if len(calls) == 1:
            raise RuntimeError("HLTB caído")
        return {"hltb_id": 1, "main": 10.0, "extra": 12.0, "complete": 15.0}

    service.hltb_lookup = flaky
    _load(client)
    assert len(calls) > 1  # siguió con el resto tras el fallo
    games = [g for grp in client.get("/api/games", params={"view": "all"}).json()["groups"] for g in grp["items"]]
    assert any(g["hltb_main"] == 10.0 for g in games)

    calls.clear()
    jobs.status["failed"] = 0
    import asyncio

    asyncio.run(jobs.enrich_in_background([games[0]["id"], games[1]["id"]], force=True))
    assert jobs.status["failed"] == 1 and "HLTB caído" in jobs.status["last_error"]
    assert jobs.status["done"] == 2

    r = client.post("/api/metadata/refresh", params={"force": "true"})
    assert r.status_code == 202
    st = client.get("/api/metadata/status").json()
    assert st["running"] is False and st["total"] == st["done"] and st["total"] > 1


def test_choose_alternative_cover(client, fake_metadata):
    igdb, _, service = fake_metadata
    service.sgdb.configured = True
    igdb.games[555] = {"name": "Persona 3 Reload", "cover_url": "https://igdb.example/p3.jpg"}
    gid = client.post("/api/games", json={"igdb_id": 555, "destination": "collection"}).json()["id"]

    covers = client.get(f"/api/games/{gid}/covers").json()
    urls = [o["url"] for o in covers["options"]]
    assert urls[0] == "https://igdb.example/p3.jpg" and "https://sgdb.example/2.png" in urls
    assert covers["custom"] is False

    game = client.put(f"/api/games/{gid}/cover", json={"url": "https://sgdb.example/2.png"}).json()
    assert game["cover_url"] == "https://sgdb.example/2.png"
    client.post(f"/api/games/{gid}/refresh")  # refrescar no pisa la elegida
    assert client.get(f"/api/games/{gid}").json()["cover_url"] == "https://sgdb.example/2.png"

    game = client.put(f"/api/games/{gid}/cover", json={"url": None}).json()
    assert game["cover_url"] == "https://igdb.example/p3.jpg"
    assert client.put(f"/api/games/{gid}/cover", json={"url": "file:///etc/passwd"}).status_code == 422


def test_old_database_gets_new_columns():
    from sqlalchemy import inspect
    from sqlalchemy.pool import StaticPool
    from sqlmodel import create_engine

    from app import db

    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with eng.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE game (id INTEGER PRIMARY KEY, name VARCHAR NOT NULL)")
    db.set_engine(eng)
    try:
        db.init_db()
        cols = {c["name"] for c in inspect(eng).get_columns("game")}
        assert "custom_cover_url" in cols and "hltb_main" in cols
    finally:
        db.set_engine(None)


def test_platforms_stats_and_backup_roundtrip(client, tmp_path):
    _load(client)
    plats = client.get("/api/platforms").json()
    names = [p["name"] for p in plats["platforms"]]
    assert "Steam Deck" in names and "PS5" in names
    assert plats["platforms"][0]["games"] >= plats["platforms"][-1]["games"]

    st = client.get("/api/stats", params={"today": "2026-12-12"}).json()
    assert st["totals"]["collection"] > 0 and st["totals"]["pending"] > 0
    assert len(st["evolution"]) == 24 and st["evolution"][-1]["month"] == "2026-12"
    assert any(r["label"].startswith("JRPG") for r in st["by_subgenre"])

    r = client.get("/api/backup")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    dump = r.json()
    n_games = len(dump["tables"]["game"])
    before = client.get("/api/lanes", params={"today": "2026-12-12"}).json()

    some = dump["tables"]["game"][0]["id"]
    client.patch(f"/api/games/{some}/entry", json={"notes": "cambio que se perderá"})
    r = client.post("/api/backup/restore", files={"file": ("b.json", r.content, "application/json")})
    assert r.status_code == 200, r.text
    assert r.json()["restored"]["game"] == n_games
    after = client.get("/api/lanes", params={"today": "2026-12-12"}).json()
    assert after["remaining_hours"] == before["remaining_hours"]
    assert client.get(f"/api/games/{some}").json()["entry"]["notes"] != "cambio que se perderá"

    bad = client.post("/api/backup/restore", files={"file": ("b.json", b'{"x": 1}', "application/json")})
    assert bad.status_code == 422


def test_clashes_are_listed(client):
    _load(client)
    lanes = client.get("/api/lanes", params={"today": "2026-12-12"}).json()
    for lane in lanes["lanes"]:
        for it in lane["items"]:
            assert isinstance(it["clashes"], list)


def test_wishlist_deals(client):
    from app import deals

    class FakeITAD:
        configured = True
        country = "ES"

        async def lookup(self, title):
            return {"id": f"id-{title}", "slug": title.lower().replace(" ", "-"), "title": title}

        async def prices(self, ids):
            return {
                i: {"price": 9.99, "regular": 39.99, "cut": 75, "currency": "EUR", "shop": "Steam", "url": "https://x", "low": 9.99}
                for i in ids[:1]
            }

    deals.set_client(FakeITAD())
    try:
        _load(client)
        out = client.get("/api/deals").json()
        assert out["configured"] is True and out["games"]
        first = out["games"][0]
        assert first["deal"]["cut"] == 75 and first["deal"]["at_low"] is True
        assert first["deal"]["itad_url"].startswith("https://isthereanydeal.com/game/")
        detail = client.get(f"/api/games/{first['id']}").json()
        assert detail["deal"]["shop"] == "Steam"
    finally:
        deals.set_client(None)


def test_rating_review_on_finish(client):
    _load(client)
    lanes = client.get("/api/lanes", params={"today": "2026-12-12"}).json()
    cur = lanes["lanes"][0]["current"]
    r = client.post(f"/api/lanes/items/{cur['item_id']}/done", json={"rating": 9, "review": "  Muy bueno  "})
    assert r.status_code == 200, r.text
    game = client.get(f"/api/games/{cur['id']}").json()
    assert game["entry"]["rating"] == 9 and game["entry"]["review"] == "Muy bueno"
    assert client.post(f"/api/lanes/items/{cur['item_id']}/done", json={"rating": 11}).status_code == 422
    game = client.patch(f"/api/games/{cur['id']}/entry", json={"clear_rating": True}).json()
    assert game["entry"]["rating"] is None
    assert "rating" in client.get("/api/stats").json()["totals"]


def test_new_steam_purchases(client):
    from app import stores

    library = [{"store_id": "1", "name": "Hades"}, {"store_id": "2", "name": "Celeste"}]

    async def fake():
        return list(library)

    stores.set_fetcher(fake)
    try:
        first = client.post("/api/stores/sync").json()
        assert first["new"] == 0 and first["games"] == []  # lo que ya tenías no avisa
        library.append({"store_id": "3", "name": "Hollow Knight: Silksong"})
        out = client.post("/api/stores/sync").json()
        assert out["new"] == 1 and out["games"][0]["name"] == "Hollow Knight: Silksong"
        assert out["games"][0]["url"].endswith("/app/3/")
        gid = out["games"][0]["id"]
        assert client.post(f"/api/stores/{gid}/handled").json()["games"] == []
        assert client.post("/api/stores/sync").json()["new"] == 0
    finally:
        stores.set_fetcher(None)


def test_web_and_image_proxy(client, tmp_path, monkeypatch):
    from app import web

    monkeypatch.setattr(web, "web_dir", lambda: tmp_path)
    assert client.get("/img", params={"u": "https://evil.example/x.png"}).status_code == 400
    r = client.get("/web", follow_redirects=False)
    assert r.status_code == 200 and 'url=web/' in r.text
    r = client.get("/web/")
    assert r.status_code == 503 and "actualizar.sh" in r.text


def test_packs_show_their_games_once_and_stats_match(client):
    header = (FIXTURES / "GameCollection.csv").read_text().splitlines()[0]
    rows = [
        '138763,"Saviors of Sapphire Wings/Stranger of Sword City Revisited",2021-03-16,,,Nintendo Switch,,Playing,Unfinished,Owned,,,Digital,Nintendo eShop',
        '117732,"Saviors of Sapphire Wings",2019-07-11,,,,Bundled Game,,Unfinished',
        '21880,"Stranger of Sword City Revisited",2019-07-11,,,,Bundled Game,,Beaten',
        '1,"Suelto",2020-01-01,,,Windows PC,,No Status,No Status,Owned',
    ]
    csv = header + "\n" + "\n".join(rows) + "\n"
    r = client.post("/api/import/infinite-backlog", files={"collection": ("c.csv", csv.encode(), "text/csv")})
    assert r.status_code == 200, r.text

    def names(view):
        data = client.get("/api/games", params={"view": view, "group": "none"}).json()
        return sorted(i["name"] for g in data["groups"] for i in g["items"])

    assert names("pending") == []  # Pendientes = cola de los carriles (aquí no hay carriles)
    assert names("all") == ["Saviors of Sapphire Wings", "Stranger of Sword City Revisited", "Suelto"]
    assert names("done") == ["Stranger of Sword City Revisited"]
    totals = client.get("/api/stats").json()["totals"]
    assert (totals["pending"], totals["finished"], totals["collection"]) == (0, 1, 3)


def _objetivos_xlsx() -> bytes:
    import io

    from openpyxl import Workbook
    from openpyxl.styles import PatternFill

    green = PatternFill("solid", fgColor="FFC6EFCE")
    yellow = PatternFill("solid", fgColor="FFFFEB9C")
    wb = Workbook()
    ws = wb.active
    ws.title = "GW2"
    ws.append(["Expansión", "Observaciones"])
    ws.append(["Personal Story"])
    ws.append(["Heart of Thorns", "falta un punto"])
    ws.append(["Path of Fire"])
    ws["A2"].fill = green
    ws["A3"].fill = yellow
    ws = wb.create_sheet("Objetivos 2026")
    ws.append(["1", "Enero", "Febrero"])
    ws.append(["Backlog", "Starfield\nTactics Ogre: Reborn", "N/A"])
    ws["B2"].fill = green
    ws = wb.create_sheet("Objetivos globales")
    ws.append(["Semana", "MMO", "Objetivo actual"])
    ws.append([1, "GW2", "HoT"])
    ws.append([None, None, None])
    ws.append(["Check", "Juego", "Objetivo"])
    ws.append([None, "GW2", "1 mapa"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_relleno_trackers_goals_and_import(client):
    _load(client)
    r = client.post("/api/import/objetivos", files={"file": ("o.xlsx", _objetivos_xlsx(), "application/octet-stream")})
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["trackers"] == {"Guild Wars 2": 3} and rep["goals"] == 2 and rep["rotation_weeks"] == 1

    rel = client.get("/api/relleno").json()
    gw2 = rel["trackers"][0]
    assert (gw2["done"], gw2["total"], gw2["next"]["name"]) == (1, 3, "Heart of Thorns")
    assert gw2["daily_goal"] == "1 mapa" and [t["id"] for t in rel["this_week"]] == [gw2["id"]]

    detail = client.get(f"/api/trackers/{gw2['id']}").json()
    hot = detail["items"][1]
    assert hot["status"] == "en_curso" and hot["note"] == "falta un punto"
    detail = client.patch(f"/api/tracker-items/{hot['id']}", json={"status": "hecho"}).json()
    assert detail["done"] == 2 and detail["next"]["name"] == "Path of Fire"

    # Seguimiento por niveles
    game_id = client.get("/api/games", params={"view": "all", "group": "none"}).json()["groups"][0]["items"][0]["id"]
    t = client.post("/api/trackers", json={"game_id": game_id, "kind": "levels"}).json()
    t = client.post(f"/api/trackers/{t['id']}/items", json={"name": "Paladín", "level": 28, "target": 30}).json()
    item = t["items"][0]
    t = client.patch(f"/api/tracker-items/{item['id']}", json={"add_levels": 2}).json()
    assert t["items"][0]["level"] == 30 and t["done"] == 1
    t = client.patch(f"/api/tracker-items/{item['id']}", json={"add_levels": 1}).json()
    assert t["items"][0]["level"] == 30  # el + no pasa de la meta

    goals = client.get("/api/goals", params={"year": 2026}).json()
    jan = goals["months"][0]["goals"]
    assert [g["text"] for g in jan] == ["Starfield", "Tactics Ogre: Reborn"] and all(g["done"] for g in jan)
    assert jan[0]["game"]["name"] == "Starfield"
    g = client.post("/api/goals", json={"year": 2026, "month": None, "category": "Relleno", "text": "Acabar LS4"}).json()
    assert client.get("/api/goals", params={"year": 2026}).json()["annual"][0]["text"] == "Acabar LS4"
    assert client.patch(f"/api/goals/{g['id']}", json={"done": True}).json()["done"] is True


def test_steam_playtime_sync_respects_manual(client):
    from app import stores

    gid = client.post("/api/games", json={"name": "Hades", "in_collection": True}).json()["id"]
    library = [{"store_id": "1145360", "name": "Hades", "minutes": 750}]

    async def fake():
        return list(library)

    stores.set_fetcher(fake)
    try:
        client.post("/api/stores/sync")
        entry = client.get(f"/api/games/{gid}").json()["entry"]
        assert entry["hours_played"] == 12.5 and entry["playtime_source"] == "auto"
        assert entry["store_playtime"] == {"store": "steam", "hours": 12.5}
        # Horas a mano: ya no se pisan al sincronizar.
        client.patch(f"/api/games/{gid}/entry", json={"hours_played": 30})
        library[0]["minutes"] = 900
        client.post("/api/stores/sync")
        entry = client.get(f"/api/games/{gid}").json()["entry"]
        assert entry["hours_played"] == 30 and entry["playtime_source"] == "manual"
        # Volver a automático recoge las de Steam.
        entry = client.patch(f"/api/games/{gid}/entry", json={"playtime_source": "auto"}).json()["entry"]
        assert entry["hours_played"] == 15 and entry["playtime_source"] == "auto"
        # Terminar pone fecha de hoy si no hay otra.
        entry = client.patch(f"/api/games/{gid}/entry", json={"status": "completado", "hours_played": 41}).json()["entry"]
        assert entry["completion_date"] and entry["hours_played"] == 41
    finally:
        stores.set_fetcher(None)


def test_psn_playtime_adds_to_steam(client):
    from app import stores

    assert stores.iso_minutes("PT228H56M33S") == 228 * 60 + 57
    gid = client.post("/api/games", json={"name": "Elden Ring", "in_collection": True}).json()["id"]

    async def steam():
        return [{"store_id": "1245620", "name": "ELDEN RING", "minutes": 600}]

    async def psn():
        return [{"store_id": "PPSA04609_00", "name": "Elden Ring", "minutes": stores.iso_minutes("PT5H")}]

    stores.set_fetcher(steam)
    stores.set_psn_fetcher(psn)
    try:
        out = client.post("/api/stores/sync").json()
        assert out["games"] == []  # PlayStation no avisa de compras
        entry = client.get(f"/api/games/{gid}").json()["entry"]
        assert entry["hours_played"] == 15 and entry["store_playtime"]["store"] in ("steam,psn", "psn,steam")
    finally:
        stores.set_fetcher(None)
        stores.set_psn_fetcher(None)


def test_import_finished_by_year(client):
    csv = "﻿Juego,Año,Género,Plataforma\nChrono Trigger,2021,RPG,Nintendo DS\nControl,2022,RPG,SteamDeck\n"
    r = client.post("/api/import/terminados", files={"file": ("t.csv", csv.encode(), "text/csv")})
    assert r.status_code == 200, r.text
    assert r.json()["games"] == 2 and r.json()["created"] == 2
    years = {y["year"]: y["finished"] for y in client.get("/api/stats").json()["by_year"]}
    assert years[2021] == 1 and years[2022] == 1
    done = client.get("/api/games", params={"view": "done", "group": "none"}).json()
    names = [g["name"] for grp in done["groups"] for g in grp["items"]]
    assert "Control" in names
    by_year = client.get("/api/games", params={"view": "done", "group": "year", "sort": "completed", "desc": True}).json()
    assert [g["key"] for g in by_year["groups"]][:2] == ["2022", "2021"]
    again = client.post("/api/import/terminados", files={"file": ("t.csv", csv.encode(), "text/csv")}).json()
    assert again["created"] == 0 and again["skipped"] == 2


def test_goal_history_sets_month(client):
    csv = "Juego,Año,Género,Plataforma\nThe Darkside Detective,2025,Aventura,PC\nFinal Fantasy VII Rebirth,2025,RPG,PS5\nDiablo IV,2023,ARPG,PS5\n"
    client.post("/api/import/terminados", files={"file": ("t.csv", csv.encode(), "text/csv")})
    for month, cat, text in [(1, "Juego PC", "Darkside Detective"), (12, "Backlog", "Darkside Detective 2 (SD)"),
                             (2, "Juego Consola", "FF7: Rebirth"), (3, "Juego Consola", "FF7: Rebirth"),
                             (9, "Juego PC", "Diablo 4 Temp 10")]:
        assert client.post("/api/goals", json={"year": 2025, "month": month, "category": cat, "text": text}).status_code == 201
    from app.db import get_engine
    from app.goal_history import apply_goal_dates
    from sqlmodel import Session

    with Session(get_engine()) as s:
        out = apply_goal_dates(s)
    assert out["updated"] == 2
    done = client.get("/api/games", params={"view": "done", "group": "none"}).json()
    dates = {g["name"]: g["completion_date"] for grp in done["groups"] for g in grp["items"]}
    assert dates["The Darkside Detective"] == "2025-01-31"  # el «2» es otro juego
    assert dates["Final Fantasy VII Rebirth"] == "2025-03-31"  # el último mes en que aparece
    assert dates["Diablo IV"] == "2023-12-31"  # otro año: no se toca


def test_discover_sections(client, fake_metadata):
    igdb, _, _ = fake_metadata
    igdb.games[555] = {"name": "Ya lo tengo", "similar": [
        {"igdb_id": 1, "name": "Uno", "cover_url": "https://x/1.jpg"},
        {"igdb_id": 2, "name": "Dos", "cover_url": "https://x/2.jpg"},
        {"igdb_id": 3, "name": "Tres", "cover_url": "https://x/3.jpg"}]}
    gid = client.post("/api/games", json={"igdb_id": 555, "destination": "collection"}).json()["id"]
    assert client.patch(f"/api/games/{gid}/entry", json={"status": "terminado", "rating": 9}).status_code == 200
    out = client.get("/api/discover").json()
    keys = [s["key"] for s in out["sections"]]
    assert "featured" in keys and "recent" in keys and f"similar_{gid}" in keys
    recent = next(s for s in out["sections"] if s["key"] == "recent")
    assert recent["items"][0]["in_collection"] and recent["items"][0]["game_id"] == gid
    featured = next(s for s in out["sections"] if s["key"] == "featured")
    assert featured["items"][0]["background_url"].endswith("a1.jpg")


def test_today_panel_active_and_rotation(client, fake_metadata):
    _load(client)
    gid = client.get("/api/lanes").json()["lanes"][0]["current"]["id"]
    assert client.put(f"/api/lanes/active/{gid}", json={"active": True}).json()["active"] == [gid]
    lanes = client.get("/api/lanes").json()
    assert any(l["current"] and l["current"]["active"] for l in lanes["lanes"])
    today = client.get("/api/relleno").json()["today"]
    assert today[0]["key"] == f"game:{gid}" and today[0]["goal"].startswith("Juega")
    out = client.put(f"/api/today/game:{gid}", json={"done": True}).json()
    assert out["today"][0]["done"] is True


def test_filters_for_clickable_summary(client):
    _load(client)
    stats = client.get("/api/stats").json()
    sub = next(r for r in stats["by_subgenre"] if r["pending"])
    out = client.get("/api/games", params={"view": "pending", "subgenre_id": sub["id"], "group": "none"}).json()
    assert out["count"] == sub["pending"]
    plat = stats["by_platform"][0]
    out = client.get("/api/games", params={"view": "all", "played_on": plat["name"], "group": "none"}).json()
    assert out["count"] == plat["games"]


def test_rating_sort_group_and_finish_date(client):
    _load(client)
    games = client.get("/api/games", params={"view": "collection", "group": "none"}).json()["groups"][0]["items"]
    a, b = games[0]["id"], games[1]["id"]
    client.patch(f"/api/games/{a}/entry", json={"rating": 6})
    client.patch(f"/api/games/{b}/entry", json={"rating": 9, "status": "terminado", "completion_date": "2023-12-31"})
    out = client.get("/api/games", params={"view": "collection", "group": "rating", "sort": "rating", "desc": True}).json()
    keys = [g["key"] for g in out["groups"]]
    assert keys[:2] == ["9/10", "6/10"] and keys[-1] == "Sin nota"
    flat = client.get("/api/games", params={"view": "collection", "group": "none", "sort": "rating", "desc": True}).json()
    assert flat["groups"][0]["items"][0]["id"] == b
    assert client.get(f"/api/games/{b}").json()["entry"]["completion_date"] == "2023-12-31"
    client.patch(f"/api/games/{b}/entry", json={"completion_date": None})
    assert client.get(f"/api/games/{b}").json()["entry"]["completion_date"] is None


def test_rematch_igdb(client, fake_metadata):
    igdb, _, _ = fake_metadata
    igdb.games[555] = {"name": "Gumby vs. The Astrobots"}
    igdb.games[556] = {"name": "Astro Bot", "summary": "El bueno"}
    gid = client.post("/api/games", json={"igdb_id": 555, "destination": "collection"}).json()["id"]
    r = client.put(f"/api/games/{gid}/igdb", json={"igdb_id": 556})
    assert r.status_code == 200, r.text
    g = r.json()
    assert g["name"] == "Astro Bot" and g["igdb_id"] == 556 and g["summary"] == "El bueno"
    other = client.post("/api/games", json={"igdb_id": 555, "destination": "wishlist"}).json()["id"]
    assert client.put(f"/api/games/{other}/igdb", json={"igdb_id": 556}).status_code == 409


def test_delete_game(client):
    _load(client)
    lanes = client.get("/api/lanes").json()
    gid = lanes["lanes"][0]["current"]["id"]
    client.put(f"/api/lanes/active/{gid}", json={"active": True})
    assert client.delete(f"/api/games/{gid}").status_code == 204
    assert client.get(f"/api/games/{gid}").status_code == 404
    lanes = client.get("/api/lanes").json()
    assert all(not l["current"] or l["current"]["id"] != gid for l in lanes["lanes"])
    assert all(r["key"] != f"game:{gid}" for r in client.get("/api/relleno").json()["today"])


def test_auto_subgenres(client, session):
    from datetime import date as d

    from app.models import Entry, Game, Status
    from app.subgenre_guess import guess

    def g(**kw):
        return Game(name="x", **kw)

    assert guess(g(genres=["Role-playing (RPG)", "Turn-based strategy (TBS)"], developers=["Atlus"])) == ("SRPG / Táctico", None)
    assert guess(g(genres=["Role-playing (RPG)"], developers=["Square Enix"], release_date=d(1995, 3, 11))) == ("JRPG", None)
    assert guess(g(genres=["Role-playing (RPG)"], developers=["Larian Studios"], themes=["Fantasy"])) == ("WRPG / CRPG", None)
    assert guess(g(genres=["Visual Novel", "Adventure"])) == ("Visual novel / Narrativa", None)
    assert guess(g(genres=[], themes=[])) is None
    game = Game(name="Persona 5", genres=["Role-playing (RPG)"], developers=["Atlus"], release_date=d(2016, 9, 15))
    session.add(game)
    session.flush()
    session.add(Entry(game_id=game.id, in_collection=True, status=Status.terminado))
    session.commit()
    out = client.post("/api/subgenres/auto").json()
    assert out["set"] == 1
    card = client.get("/api/games", params={"view": "done", "group": "none"}).json()["groups"][0]["items"][0]
    assert card["subgenre"]["label"] == "JRPG"



def test_place_is_exclusive(client):
    _load(client)
    lists = {l["name"]: l["id"] for l in client.get("/api/lists").json()} if isinstance(client.get("/api/lists").json(), list) else {}
    gid = _reserve(client)[2]["Starfield"]["id"]
    assert client.get(f"/api/games/{gid}").json()["place"].startswith("list:")
    assert gid in [g["id"] for grp in client.get("/api/games", params={"view": "pending", "group": "none"}).json()["groups"] for g in grp["items"]]
    rid = client.post("/api/lists", json={"name": "Otra lista"}).json()["id"]
    out = client.put(f"/api/games/{gid}/place", json={"place": f"list:{rid}"}).json()
    assert out["place"] == f"list:{rid}"
    assert gid not in [g["id"] for grp in client.get("/api/games", params={"view": "pending", "group": "none"}).json()["groups"] for g in grp["items"]]
    out = client.put(f"/api/games/{gid}/place", json={"place": "wishlist"}).json()
    assert out["place"] == "wishlist" and out["wishlist"] and not out["in_collection"]
    assert gid not in [g["id"] for grp in client.get("/api/games", params={"view": "all", "group": "none"}).json()["groups"] for g in grp["items"]]
    client.delete(f"/api/lanes/items/{client.get('/api/lanes').json()['lanes'][1]['current']['item_id']}")
    out = client.put(f"/api/games/{gid}/place", json={"place": "lane:C1"}).json()
    assert out["place"] == "lane:C2" and out["in_collection"]  # C1 está ocupado: va al que queda libre


def test_merge_notion_duplicates(client, engine):
    from datetime import date

    from sqlmodel import Session

    from app.merge import merge_finished_duplicates
    from app.models import Entry, Game, Status

    with Session(engine) as s:
        real = Game(name="Odin Sphere: Leifthrasir", igdb_id=None)
        other = Game(name="Final Fantasy X HD Remaster", igdb_id=21899)
        sequel = Game(name="Final Fantasy X-2 HD Remaster", igdb_id=21880)
        dupe = Game(name="Odin Sphere")
        dupe2 = Game(name="Final Fantasy X")
        s.add_all([real, other, sequel, dupe, dupe2])
        s.flush()
        s.add(Entry(game_id=real.id, status=Status.terminado, in_collection=True))
        s.add(Entry(game_id=other.id, status=Status.terminado, in_collection=True))
        s.add(Entry(game_id=sequel.id, status=Status.pendiente, in_collection=True))
        s.add(Entry(game_id=dupe.id, status=Status.terminado, in_collection=True, completion_date=date(2026, 11, 30), rating=8))
        s.add(Entry(game_id=dupe2.id, status=Status.terminado, in_collection=True, completion_date=date(2026, 4, 30)))
        s.commit()
        merged = merge_finished_duplicates(s)
        assert len(merged) == 2
        names = {g.name for g in s.exec(__import__("sqlmodel").select(Game)).all()}
        assert "Odin Sphere" not in names and "Final Fantasy X" not in names
        e = s.exec(__import__("sqlmodel").select(Entry).where(Entry.game_id == real.id)).one()
        assert e.completion_date == date(2026, 11, 30) and e.rating == 8
        e2 = s.exec(__import__("sqlmodel").select(Entry).where(Entry.game_id == other.id)).one()
        assert e2.completion_date == date(2026, 4, 30)


def test_sessions_years_reserva_releases(client, engine):
    from datetime import date, timedelta

    from sqlmodel import Session, select

    from app import sessions as ps
    from app.models import Entry, Game, GameList, ListItem, Status

    with Session(engine) as s:
        g = Game(name="Juego Sesiones")
        w = Game(name="Sale Mañana", release_date=date.today() + timedelta(days=1))
        r = Game(name="Parado")
        s.add_all([g, w, r])
        s.flush()
        s.add(Entry(game_id=g.id, in_collection=True, status=Status.terminado, completion_date=date(2025, 5, 1), rating=9, hours_played=10))
        s.add(Entry(game_id=w.id, wishlist=True))
        from datetime import datetime, timezone

        s.add(Entry(game_id=r.id, in_collection=True, updated_at=datetime(2025, 1, 1, tzinfo=timezone.utc)))
        gl = GameList(name="Reserva", role="reserva")
        s.add(gl)
        s.flush()
        s.add(ListItem(list_id=gl.id, game_id=r.id))
        s.commit()
        gid, rid = g.id, r.id

    res = client.post("/api/sessions", json={"game_id": gid, "minutes": 90, "note": "capítulo 4"})
    assert res.status_code == 201, res.text
    sid = res.json()["id"]
    det = client.get(f"/api/games/{gid}").json()
    assert det["entry"]["hours_played"] == 11.5
    assert client.get(f"/api/sessions?game_id={gid}").json()["total_minutes"] == 90
    summ = client.get("/api/sessions/summary").json()
    assert summ["weeks"][-1]["hours"] == 1.5 and summ["top_games"][0]["name"] == "Juego Sesiones"
    client.delete(f"/api/sessions/{sid}")
    assert client.get(f"/api/games/{gid}").json()["entry"]["hours_played"] == 10

    yrs = client.get("/api/years").json()
    y25 = next(y for y in yrs if y["year"] == 2025)
    assert y25["finished"] == 1 and y25["avg_rating"] == 9
    assert client.get("/api/years/2025").json()["games"][0]["name"] == "Juego Sesiones"

    stale = client.get("/api/reserva/stale").json()
    assert [c["name"] for c in stale] == ["Parado"]
    client.post(f"/api/reserva/{rid}/keep")
    assert client.get("/api/reserva/stale").json() == []

    rel = client.get("/api/wishlist/releases?days=7").json()
    assert rel[0]["name"] == "Sale Mañana" and rel[0]["days_left"] == 1

    # Propuesta desde tiendas
    with Session(engine) as s:
        from app.models import StoreGame

        s.add(StoreGame(store="steam", store_id="1", name="X", game_id=gid, playtime_minutes=660, seen_minutes=600))
        ps.record_store_deltas(s)
        s.commit()
    pend = client.get("/api/sessions/pending").json()
    assert pend[0]["minutes"] == 60 and pend[0]["confirmed"] is False
    client.post(f"/api/sessions/{pend[0]['id']}/confirm", json={})
    assert client.get("/api/sessions/pending").json() == []

    st = client.put("/api/settings", json={"pace_mode": "real"}).json()
    assert st["pace_mode"] == "real" and st["hours_per_day"] == 2



def test_rotation_advances_when_week_goals_done(client, engine):
    from sqlmodel import Session

    from app import app_settings
    from app.models import Game, Tracker
    from app.relleno import current_week, set_current_week

    with Session(engine) as s:
        g1, g2, g3 = Game(name="Warframe"), Game(name="HSR"), Game(name="LOTRO")
        s.add_all([g1, g2, g3])
        s.flush()
        a = Tracker(game_id=g1.id, rotation_week=1)
        b = Tracker(game_id=g2.id, rotation_week=1)
        c = Tracker(game_id=g3.id, rotation_week=2)
        s.add_all([a, b, c])
        app_settings.set_value(s, "rotation_weeks", "2")
        set_current_week(s, 1)
        s.commit()
        ida, idb = a.id, b.id
    keys = {r["key"] for r in client.get("/api/today").json()["today"]}
    assert f"week:{ida}" in keys and f"week:{idb}" in keys
    out = client.put(f"/api/today/week:{ida}", json={"done": True}).json()
    assert out["rotated"] is False
    out = client.put(f"/api/today/week:{idb}", json={"done": True}).json()
    assert out["rotated"] is True
    with Session(engine) as s:
        assert current_week(s) == 2
    assert all(not r["key"].startswith(f"week:{ida}") for r in client.get("/api/today").json()["today"])


def test_preview_game_without_adding(client):
    from app.metadata.jobs import get_service

    get_service().igdb.games[4242] = {"name": "Juego Visto"}
    res = client.post("/api/games/preview", json={"igdb_id": 4242})
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["name"] == "Juego Visto" and d["entry"] is None
    all_names = [g["name"] for grp in client.get("/api/games?view=all").json()["groups"] for g in grp["items"]]
    assert "Juego Visto" not in all_names


def test_bulk_edit(client):
    _load(client)
    games = client.get("/api/games", params={"view": "all", "group": "none"}).json()["groups"][0]["items"][:3]
    ids = [g["id"] for g in games]
    subs = client.get("/api/subgenres").json()
    out = client.post(
        "/api/games/bulk",
        json={"ids": ids, "changes": {"platform": "PS5", "format": "Físico", "subgenre_id": subs[0]["id"]}, "add_tags": ["Prueba"]},
    ).json()
    assert out["updated"] == 3
    for gid in ids:
        d = client.get(f"/api/games/{gid}").json()
        main = d["copies"][0]
        assert (main["platform"], main["format"]) == ("PS5", "Physical")
        assert d["subgenre"]["id"] == subs[0]["id"] and "Prueba" in d["tags"]
    client.post("/api/games/bulk", json={"ids": ids, "remove_tags": ["Prueba"]})
    assert "Prueba" not in client.get(f"/api/games/{ids[0]}").json()["tags"]


def test_finishing_a_game_leaves_the_slot_to_you(client):
    _load(client)
    outlaws = client.get("/api/lanes").json()["lanes"][0]["current"]
    client.put(f"/api/lanes/active/{outlaws['id']}", json={"active": True})
    planned = client.get("/api/lanes").json()["next_to_finish"]["next_up"]
    assert planned["why"].startswith("Porque ")
    data = client.post(f"/api/lanes/items/{outlaws['item_id']}/done", json={}).json()
    assert not any(l["current"] and l["current"]["active"] for l in data["lanes"])  # nada entra solo
    out = client.get("/api/lanes/suggestions").json()
    assert out["free"] == 1 and out["playing"] == ["Tactics Ogre: Reborn"]
    # Lo que se propone es lo que se anunciaba
    assert out["best"]["id"] == planned["game_id"]


def test_today_goal_uses_set_hours_and_keeps_marked_goal(client, session):
    from app import app_settings, today as today_mod

    _load(client)
    gid = client.get("/api/lanes").json()["lanes"][0]["current"]["id"]
    client.put(f"/api/lanes/active/{gid}", json={"active": True})
    # Ritmo real bajísimo: el objetivo del día sigue siendo tus 2 h, no 15 min.
    client.put("/api/settings", json={"pace_mode": "real"})
    row = client.get("/api/relleno").json()["today"][0]
    assert row["goal"] == "Juega 2 h"
    # Lo marcado se recuerda tal cual aunque el objetivo cambie después.
    client.put(f"/api/today/game:{gid}", json={"done": True})
    app_settings.set_value(session, "hours_per_day", "3")
    session.commit()
    row = client.get("/api/relleno").json()["today"][0]
    assert row["done"] and row["goal"] == "Juega 2 h"


def test_export_csv_and_recap(client, session):
    import asyncio

    from app.export import recap_html

    _load(client)
    games = client.get("/api/games", params={"view": "collection", "group": "none"}).json()["groups"][0]["items"]
    gid = games[0]["id"]
    client.patch(f"/api/games/{gid}/entry", json={"rating": 9, "status": "terminado", "completion_date": "2026-05-10"})
    r = client.get("/api/export/games.csv")
    assert r.status_code == 200
    text = r.content.decode("utf-8-sig")
    assert text.splitlines()[0].startswith("Nombre;Dónde está;Estado")
    assert games[0]["name"] in text
    page = asyncio.run(recap_html(session, 2026, fetch_images=False))
    assert "Mi 2026 en juegos" in page and games[0]["name"] in page and "★ 9" in page


def test_daily_level_goal_marks_itself(client):
    gid = client.post("/api/games", json={"name": "Final Fantasy XIV Online", "in_collection": True}).json()["id"]
    t = client.post("/api/trackers", json={"game_id": gid, "kind": "levels"}).json()
    client.patch(f"/api/trackers/{t['id']}", json={"daily_goal": "1 nivel"})
    t = client.post(f"/api/trackers/{t['id']}/items", json={"name": "Monk", "level": 84, "target": 90}).json()
    item = t["items"][0]
    row = next(r for r in client.get("/api/relleno").json()["today"] if r["tracker_id"] == t["id"])
    assert not row["done"] and "84 → 85" in row["goal"]
    client.patch(f"/api/tracker-items/{item['id']}", json={"level": 86})
    row = next(r for r in client.get("/api/relleno").json()["today"] if r["tracker_id"] == t["id"])
    assert row["done"] and row["goal"] == "Sube 1 nivel a Monk (85 → 86)"


def test_collection_search_includes_wishlist(client):
    """El buscador de Colección mira también la wishlist, sin fijarse en acentos ni signos."""
    from sqlmodel import Session

    from app import db
    from app.models import Entry, Game

    with Session(db.get_engine()) as s:
        for name, wish in (("Granblue Fantasy: Relink", True), ("God of War Ragnarök", False)):
            g = Game(name=name)
            s.add(g)
            s.commit()
            s.add(Entry(game_id=g.id, wishlist=wish, in_collection=not wish))
        s.commit()

    def names(**params):
        out = client.get("/api/games", params={"view": "all", "group": "none", **params}).json()
        return [c["name"] for g in out["groups"] for c in g["items"]]

    assert names(q="granblue") == ["Granblue Fantasy: Relink"]
    assert names(q="fantasy relink") == ["Granblue Fantasy: Relink"]
    assert names(q="ragnarok") == ["God of War Ragnarök"]
    assert names(q="zelda") == []
    assert "Granblue Fantasy: Relink" not in names()  # «Todo» sigue sin la wishlist


def test_adding_a_game_fills_its_subgenre_and_says_if_it_fits(client, fake_metadata):
    igdb, _, _ = fake_metadata
    igdb.games[901] = {"name": "Granblue Fantasy: Relink", "genres": ["Role-playing (RPG)"], "developers": ["Cygames"]}
    igdb.games[902] = {"name": "Sin datos"}
    _load(client)

    hints = client.get("/api/add-hints", params={"igdb_id": 901}).json()
    assert hints["subgenre"]["label"] == "JRPG" and hints["subgenre"]["source"] == "igdb"
    assert hints["slot"] == {"code": None, "free": 0, "warning": None}
    c1 = client.get("/api/lanes").json()["lanes"][0]["current"]
    client.delete(f"/api/lanes/items/{c1['item_id']}")
    tactics = client.get("/api/lanes").json()["lanes"][1]["current"]
    hints = client.get("/api/add-hints", params={"igdb_id": 901, "subgenre_id": tactics["subgenre"]["id"]}).json()
    assert hints["slot"]["code"] == "C1" and "Tactics Ogre: Reborn" in hints["slot"]["warning"]
    hints = client.get("/api/add-hints", params={"igdb_id": 902}).json()
    assert hints["subgenre"] is None and hints["slot"]["free"] == 1

    # Al añadirlo sin elegir subgénero, se pone solo; si se elige otro, manda el elegido
    game = client.post("/api/games", json={"igdb_id": 901}).json()
    assert game["subgenre"]["label"] == "JRPG"
    other = next(s for s in client.get("/api/subgenres").json() if s["label"] != "JRPG")
    igdb.games[903] = {**igdb.games[901], "name": "Otro JRPG"}
    game = client.post("/api/games", json={"igdb_id": 903, "subgenre_id": other["id"]}).json()
    assert game["subgenre"]["id"] == other["id"]


def test_moving_out_of_the_wishlist_fills_the_subgenre(client, fake_metadata):
    igdb, _, _ = fake_metadata
    igdb.games[901] = {"name": "Granblue Fantasy: Relink", "genres": ["Role-playing (RPG)"], "developers": ["Cygames"]}
    _load(client)
    gid = client.post("/api/games", json={"igdb_id": 901, "destination": "wishlist"}).json()["id"]
    client.patch(f"/api/games/{gid}/entry", json={"clear_subgenre": True})
    client.delete(f"/api/lanes/items/{client.get('/api/lanes').json()['lanes'][0]['current']['item_id']}")
    game = client.put(f"/api/games/{gid}/place", json={"place": "lane:C1"}).json()
    assert game["subgenre"]["label"] == "JRPG" and game["lane"]["code"] == "C1"


def test_removing_from_a_lane_goes_back_to_pendientes(client, session):
    from app.today import active_games

    _load(client)
    c1 = client.get("/api/lanes").json()["lanes"][0]
    current = c1["current"]
    client.put(f"/api/lanes/active/{current['id']}", json={"active": True})
    assert active_games(session) == [current["id"]]
    out = client.delete(f"/api/lanes/items/{current['item_id']}").json()
    assert out["lanes"][0]["current"] is None
    pendientes = next(l for l in client.get("/api/lists").json() if l["role"] == "pendientes")
    game = client.get(f"/api/games/{current['id']}").json()
    assert game["place"] == f"list:{pendientes['id']}" and game["lane"] is None
    assert game["status"] == "pendiente"
    session.expire_all()
    assert active_games(session) == []


def test_notice_history(client, session):
    from datetime import date, timedelta

    from app import stores
    from app.models import Entry, Game

    today = date.today()
    game = Game(name="Hades II", release_date=today, deal={"price": 9.99, "low": 9.99, "cut": 50, "currency": "EUR", "shop": "Steam"})
    old = Game(name="Celeste", release_date=today - timedelta(days=400))
    session.add_all([game, old])
    session.flush()
    session.add_all([Entry(game_id=game.id, wishlist=True), Entry(game_id=old.id, wishlist=True)])
    session.commit()

    def titles():
        return [n["title"] for n in client.get("/api/notices").json()["items"]]

    assert sorted(titles()) == ["Mínimo histórico: Hades II", "Ya ha salido: Hades II"]
    assert len(titles()) == 2  # no se repiten al volver a mirar
    out = client.get("/api/notices").json()
    low = next(n for n in out["items"] if n["kind"] == "low")
    assert out["unseen"] == 2 and low["text"] == "9,99 € en Steam (−50 %)" and low["game_id"] == game.id
    assert client.post("/api/notices/seen").json()["unseen"] == 0

    # Sube de precio: queda en el historial como pasado. Vuelve a bajar: avisa otra vez
    game.deal = {**game.deal, "price": 20}
    session.add(game)
    session.commit()
    assert next(n for n in client.get("/api/notices").json()["items"] if n["kind"] == "low")["active"] is False
    game.deal = {**game.deal, "price": 9.99}
    session.add(game)
    session.commit()
    out = client.get("/api/notices").json()
    assert out["unseen"] == 1 and sum(n["kind"] == "low" for n in out["items"]) == 2

    # Una compra de Steam también queda apuntada
    library = [{"store_id": "1", "name": "Hades"}]

    async def fake():
        return list(library)

    stores.set_fetcher(fake)
    try:
        client.post("/api/stores/sync")
        library.append({"store_id": "2", "name": "Balatro"})
        client.post("/api/stores/sync")
        assert "Compra nueva en Steam: Balatro" in titles()
    finally:
        stores.set_fetcher(None)


def test_suggestions_explain_themselves(client, session):
    from datetime import date, timedelta

    from sqlmodel import select

    from app.models import Entry, Game, GameList, ListItem, Subgenre

    _load(client)
    pendientes = session.exec(select(GameList).where(GameList.role == "pendientes")).first()
    souls = Subgenre(family="Soulslike")
    session.add(souls)
    session.flush()

    def add(name, wishlist=False, **kw):
        entry = {k: kw.pop(k) for k in ("priority", "rating", "status") if k in kw}
        g = Game(name=name, **kw)
        session.add(g)
        session.flush()
        session.add(Entry(game_id=g.id, wishlist=wishlist, in_collection=not wishlist, subgenre_id=souls.id, **entry))
        if not wishlist and "rating" not in entry:
            session.add(ListItem(list_id=pendientes.id, game_id=g.id))
        return g

    low = {"price": 9.99, "low": 9.99, "cut": 60, "currency": "EUR", "shop": "Steam"}
    add("Elden Ring", rating=9, status="terminado", developers=["FromSoftware"])
    add("Sekiro", developers=["FromSoftware"], hltb_main=12, priority="Alta")
    add("Lies of P", wishlist=True, deal=low, hltb_main=30)
    add("Sin publicar", wishlist=True, release_date=date.today() + timedelta(days=90))
    session.commit()

    out = client.get("/api/lanes/suggestions").json()
    best = out["best"]
    assert best["name"] == "Sekiro" and "le pusiste prioridad alta" in best["why"]
    factors = {f["key"]: f for f in best["factors"]}
    assert factors["wish"]["verdict"] == "favor" and factors["taste"]["text"].startswith("Es de FromSoftware, como Elden Ring")
    deal = next(c for c in out["criteria"] if c["key"] == "deal")
    assert deal["game"]["name"] == "Lies of P" and deal["text"] == "Mínimo histórico, 9,99 €" and deal["game"]["source"] == "wishlist"
    listed = [r["name"] for r in client.get("/api/lanes/suggestions/list", params={"criteria": "short,deal"}).json()["results"]]
    assert listed == ["Lies of P"]  # el que no ha salido no se propone


def test_criteria_lists_combining_and_not_now(client, session):
    from sqlmodel import select

    from app.models import Game

    _load(client)
    for name, main, rating in (("Corto y bueno", 5, 90), ("Corto y malo", 4, 71), ("Largo y bueno", 60, 95)):
        gid = client.post("/api/games", json={"name": name}).json()["id"]
        game = session.exec(select(Game).where(Game.id == gid)).one()
        game.hltb_main, game.rating = main, rating
        session.add(game)
    session.commit()

    def names(criteria):
        return [r["name"] for r in client.get("/api/lanes/suggestions/list", params={"criteria": criteria}).json()["results"]]

    assert names("short")[:2] == ["Corto y malo", "Corto y bueno"]
    assert names("rated") == ["Largo y bueno", "Corto y bueno", "Corto y malo"]
    assert names("short,rated")[0] == "Corto y bueno"
    assert client.get("/api/lanes/suggestions/list", params={"criteria": "nada"}).status_code == 422
    # Starfield: 42 h jugadas en Infinite Backlog y 0,7 en el Excel, que se importa después
    assert names("resume") == []

    top = {c["key"]: c for c in client.get("/api/lanes/suggestions").json()["criteria"]}
    assert top["short"]["game"]["name"] == "Corto y malo" and top["short"]["text"].startswith("4 h, ")
    assert "random" in top

    # Uno distinto en cada criterio, para tener donde elegir
    shown = [c["game"]["id"] for c in top.values()]
    assert len(shown) == len(set(shown))
    client.post(f"/api/lanes/next/{top['short']['game']['id']}")
    second = next(c for c in client.get("/api/lanes/suggestions").json()["criteria"] if c["key"] == "short")
    assert second["game"]["name"] == "Corto y bueno" and second["text"].endswith("después de Corto y malo")
    client.put("/api/lanes/next", json={"game_ids": []})

    gid = top["short"]["game"]["id"]
    out = client.put(f"/api/lanes/snooze/{gid}", json={"on": True}).json()
    assert next(g for g in out["rest"] if g["id"] == gid)["block"] == "snoozed"
    assert names("short")[0] == "Corto y bueno"
    client.put(f"/api/lanes/snooze/{gid}", json={"on": False})
    assert names("short")[0] == "Corto y malo"


def test_genre_you_have_not_touched_for_a_while(client, session):
    from datetime import date, timedelta

    from sqlmodel import select

    from app.models import Entry, Game, PlaySession, Subgenre

    _load(client)
    today = date.today()

    def add(name, family, done=None):
        gid = client.post("/api/games", json={"name": name}).json()["id"]
        sub = session.exec(select(Subgenre).where(Subgenre.family == family)).first() or Subgenre(family=family)
        session.add(sub)
        session.flush()
        entry = session.exec(select(Entry).where(Entry.game_id == gid)).one()
        entry.subgenre_id = sub.id
        if done:
            entry.status, entry.completion_date = "terminado", done
        session.add(entry)
        session.commit()
        return gid

    add("Souls viejo", "Soulslike", today - timedelta(days=270))
    add("Souls por jugar", "Soulslike")
    add("Novela vieja", "Visual novel", date(2023, 12, 31))  # de este solo se sabe el año
    add("Novela por jugar", "Visual novel")
    add("Puzle por jugar", "Puzle")
    recent = add("Aventura vieja", "Aventura", date(2022, 5, 5))
    add("Aventura por jugar", "Aventura")
    session.add(PlaySession(game_id=recent, day=today - timedelta(days=5), minutes=60))
    session.commit()

    rows = client.get("/api/lanes/suggestions/list", params={"criteria": "genre"}).json()["results"]
    texts = {r["name"]: r["text"] for r in rows}
    ours = [r["name"] for r in rows if "por jugar" in r["name"]]
    assert ours == ["Novela por jugar", "Souls por jugar", "Puzle por jugar"]  # la aventura la tocaste hace 5 días
    assert texts["Novela por jugar"] == "Lo último de Visual novel que consta es de 2023"
    assert texts["Souls por jugar"] == "Lo último de Soulslike fue hace unos 9 meses"
    assert texts["Puzle por jugar"] == "No consta que hayas jugado a ninguno de Puzle"
    assert session.exec(select(Game).where(Game.name == "Souls viejo")).one().id not in {r["id"] for r in rows}


def test_advisor_learns_from_ratings_and_abandoned_games():
    from datetime import date

    from app import advisor
    from app.models import Entry, Game, Status

    def rated(i, family, rating=None, status=Status.terminado, **kw):
        return Game(id=i, name=f"Juego {i}", **kw), Entry(game_id=i, rating=rating, status=status), family

    style = {"genres": ["Role-playing (RPG)", "Adventure"], "themes": ["Fantasy"]}
    profile = advisor.profile_from(
        [
            rated(1, "JRPG", 10, similar=[{"igdb_id": 77}], developers=["Atlus"], **style),
            rated(2, "JRPG", 9, **style),
            rated(3, "Shooter", 3, genres=["Shooter"], themes=["War"]),
            *[rated(i, "MMO", status=Status.abandonado) for i in (4, 5, 6)],
        ]
    )
    ctx = advisor.Context(today=date(2026, 12, 24), hours_per_day=1, last=None, busy={}, profile=profile)

    def score(family=None, **kw):
        return advisor.score_candidate(Game(id=99, name="Nuevo", **kw), Entry(game_id=99), family, None, None, False, ctx)

    assert "se parece a Juego 1, que puntuaste con 5 de 5" in score(igdb_id=77).reasons()
    assert "es de Atlus, como Juego 1, que puntuaste con 5 de 5" in score(developers=["Atlus"]).reasons()
    assert "es del estilo de Juego 1, que puntuaste con 5 de 5" in score(**style).reasons()
    assert score(genres=["Shooter"], themes=["War"]).points < 0 < score(**style).points
    assert score("MMO").points < score().points < score("JRPG").points


def test_advisor_uses_goals_and_saga_order():
    from datetime import date

    from app import advisor
    from app.models import Entry, Game, Status

    assert advisor.saga("Hades II") == ("hades", 2) and advisor.saga("Ys IX: Monstrum Nox") == ("ys", 9)
    assert advisor.saga("Persona 4 Golden") == ("persona", 4) and advisor.saga("Celeste") == ("celeste", 1)
    rows = [
        (Game(id=1, name="Hades"), Entry(game_id=1, status=Status.terminado), None),
        (Game(id=2, name="Ys VIII: Lacrimosa"), Entry(game_id=2, in_collection=True), None),
    ]
    profile = advisor.profile_from(rows, goals={5: "diciembre"})
    ctx = advisor.Context(today=date(2026, 12, 24), hours_per_day=1, last=None, busy={}, profile=profile)

    def score(i, name):
        return advisor.score_candidate(Game(id=i, name=name), Entry(game_id=i), None, None, None, False, ctx)

    assert score(3, "Hades II").reasons() == ["continúa Hades, que ya terminaste"]
    assert score(4, "Ys IX: Monstrum Nox").points < 0  # antes va el VIII, que está pendiente
    assert score(5, "Celeste").reasons() == ["es uno de tus objetivos de diciembre"]


def test_duration_comes_from_hltb_and_gaps_are_listed(client):
    from app.db import get_engine
    from app.models import Entry, Game
    from sqlmodel import Session, select

    ids = {n: client.post("/api/games", json={"name": n}).json()["id"] for n in ("Con HLTB", "Importado", "Nada", "De IGDB", "Nada pero hecho")}
    with Session(get_engine()) as s:
        for name, main, source, est in (("Con HLTB", 30, "hltb", 45), ("Importado", None, None, 20), ("De IGDB", 12, "igdb", None)):
            game = s.get(Game, ids[name])
            game.hltb_main, game.hltb_source = main, source
            s.exec(select(Entry).where(Entry.game_id == game.id)).one().estimate_hours = est
        s.exec(select(Entry).where(Entry.game_id == ids["Nada pero hecho"])).one().status = "terminado"
        s.commit()

    def hours(name):
        g = client.get(f"/api/games/{ids[name]}").json()
        return g["estimate_hours"], g["entry"]["estimate_hours"], g["entry"]["estimate_manual"]

    # HowLongToBeat manda sobre la importada, que queda de reserva
    assert hours("Con HLTB") == (30, None, False)
    assert hours("Importado") == (20, 20, False)

    def gap(key):
        out = client.get("/api/games", params={"view": "all", "duration": key}).json()
        return [i["name"] for g in out["groups"] for i in g["items"]]

    assert gap("none") == ["Nada"] and gap("imported") == ["Importado"] and gap("igdb") == ["De IGDB"]
    assert {d["key"]: d["games"] for d in client.get("/api/stats").json()["durations"]} == {"none": 1, "imported": 1, "igdb": 1}

    # Lo que escribes en la app sí manda, y vaciarlo vuelve a HowLongToBeat
    for name in ("Con HLTB", "Nada"):
        client.patch(f"/api/games/{ids[name]}/entry", json={"estimate_hours": 50})
        assert hours(name) == (50, 50, True)
    assert gap("none") == []
    client.patch(f"/api/games/{ids['Con HLTB']}/entry", json={"clear_estimate": True})
    assert hours("Con HLTB") == (30, None, False)


def _with_stores(client, psn_games, steam_games=()):
    from app import stores

    async def psn():
        return [{"store_id": n, "name": n, "minutes": m, "platform": p} for n, m, p in psn_games]

    async def steam():
        return [{"store_id": n, "name": n, "minutes": m} for n, m in steam_games]

    stores.set_psn_fetcher(psn)
    stores.set_fetcher(steam)
    try:
        client.post("/api/stores/sync")
    finally:
        stores.set_psn_fetcher(None)
        stores.set_fetcher(None)


def _done(client, name, platform=None, **entry):
    gid = client.post("/api/games", json={"name": name, "platform": platform}).json()["id"]
    client.patch(f"/api/games/{gid}/entry", json={"status": "terminado", **entry})
    return gid


def test_finished_games_take_store_hours_with_almost_the_same_name(client):
    ids = {
        "Tomb Raider": _done(client, "Tomb Raider", "PS4"),
        "Marvel Midnight Suns": _done(client, "Marvel Midnight Suns", "PS5"),
        "God of War": _done(client, "God of War", "PS4"),
        "Dead Space": _done(client, "Dead Space", "Xbox 360"),
        "Final Fantasy VII": _done(client, "Final Fantasy VII", "PS4"),
    }
    _with_stores(
        client,
        [
            ("Tomb Raider: Definitive Edition", 900, "PS4"),
            ("Marvel's Midnight Suns", 3000, "PS5"),
            ("God of War™", 1500, "PS4"),
            ("Dead Space Digital Deluxe Edition", 600, "PS5"),  # lo terminó en otra consola
            ("FINAL FANTASY VII REMAKE", 2400, "PS4"),  # otro juego
        ],
    )

    def hours(name):
        return client.get(f"/api/games/{ids[name]}").json()["entry"]["hours_played"]

    assert [hours(n) for n in ids] == [15, 50, 25, 0, 0]
    # Las dudas no se enlazan solas: se preguntan
    ask = {p["game"]["name"]: p for p in client.get("/api/stores/proposals").json()}
    assert set(ask) == {"Dead Space", "Final Fantasy VII"}
    remake = ask["Final Fantasy VII"]
    client.post(f"/api/stores/{remake['store']['id']}/not-same", json={"game_id": ids["Final Fantasy VII"]})
    assert [p["game"]["name"] for p in client.get("/api/stores/proposals").json()] == ["Dead Space"]
    # Enlazar a mano da las horas sin inventar una sesión de hoy, y se puede deshacer
    sid = client.get(f"/api/games/{ids['Dead Space']}/store-options").json()[0]["id"]
    assert client.put(f"/api/stores/{sid}/link", json={"game_id": ids["Dead Space"]}).json()["entry"]["hours_played"] == 10
    assert client.get("/api/sessions/pending").json() == []
    out = client.delete(f"/api/games/{ids['Dead Space']}/store-link").json()
    assert out["entry"]["hours_played"] == 0 and out["entry"]["store_playtime"] is None


def test_unlinked_games_stay_unlinked_and_manual_hours_are_kept(client):
    gid = _done(client, "Alan Wake 2", hours_played=30)
    games = [("Alan Wake 2 Deluxe Edition", 600, "PS5")]
    _with_stores(client, games)
    assert client.get(f"/api/games/{gid}").json()["entry"]["hours_played"] == 30
    client.delete(f"/api/games/{gid}/store-link")
    _with_stores(client, games)
    entry = client.get(f"/api/games/{gid}").json()["entry"]
    assert entry["store_playtime"] is None and entry["hours_played"] == 30


def test_months_go_back_without_limit(client):
    a, b = _done(client, "A", completion_date="2019-03-10"), _done(client, "B", completion_date="2025-12-31")
    client.post("/api/sessions", json={"game_id": a, "minutes": 90, "day": "2026-11-02"})
    client.post("/api/sessions", json={"game_id": a, "minutes": 30, "day": "2026-11-05"})
    client.post("/api/sessions", json={"game_id": b, "minutes": 60, "day": "2026-11-05"})
    nov = client.get("/api/months/2026-11").json()
    assert nov["hours"] == 3 and nov["days"] == 2 and nov["finished"] == []
    assert [(g["name"], g["hours_played"]) for g in nov["games"]] == [("A", 2), ("B", 1)]
    assert nov["prev"] == "2019-03" and nov["next"] is None
    old = client.get("/api/months/2019-03").json()
    assert [g["name"] for g in old["finished"]] == ["A"] and old["next"] == "2026-11"
    # Si solo se sabe el año, no cuenta como diciembre
    dec = client.get("/api/months/2025-12").json()
    assert dec["finished"] == [] and dec["year_only"] == 1
    assert client.get("/api/games", params={"view": "done", "month": "2025-12"}).json()["count"] == 0
    assert client.get("/api/months/hola").status_code == 422


def test_each_week_says_what_was_played(client):
    a = client.post("/api/games", json={"name": "A"}).json()["id"]
    b = client.post("/api/games", json={"name": "B"}).json()["id"]
    for gid, minutes, day in ((a, 60, "2026-12-14"), (b, 120, "2026-12-20"), (a, 30, "2026-12-21")):
        client.post("/api/sessions", json={"game_id": gid, "minutes": minutes, "day": day})
    weeks = client.get("/api/sessions/summary", params={"today": "2026-12-28"}).json()["weeks"]
    by_start = {w["start"]: [(g["name"], g["hours"]) for g in w["games"]] for w in weeks}
    assert by_start["2026-12-14"] == [("B", 2), ("A", 1)] and by_start["2026-12-21"] == [("A", 0.5)] and by_start["2026-12-28"] == []


def test_web_files_are_revalidated(tmp_path):
    """Con F5 tiene que llegar la web nueva: el navegador pregunta siempre, salvo por los .wasm con huella."""
    from fastapi.testclient import TestClient

    from app import web

    for name in ("index.html", "backlog.js", "abc123.wasm"):
        (tmp_path / name).write_text("x")
    files = web._WebFiles(directory=tmp_path, html=True)
    original, web.web_dir = web.web_dir, lambda: tmp_path
    try:
        c = TestClient(files)
        for path in ("/", "/backlog.js"):
            r = c.get(path)
            assert r.headers["cache-control"] == "no-cache"
            again = c.get(path, headers={"If-None-Match": r.headers["etag"]})
            assert again.status_code == 304
            assert again.headers["cache-control"] == "no-cache"
        assert "immutable" in c.get("/abc123.wasm").headers["cache-control"]
    finally:
        web.web_dir = original
