from datetime import date

import pytest
from sqlmodel import Session, select

from app import sagas
from app.db import get_engine
from app.models import Entry, Game, Lane, Status

DR = [{"id": 7, "name": "Danganronpa"}]
TR = [{"id": 8, "name": "Tomb Raider"}]


@pytest.fixture
def shelf(client):
    """Danganronpa 1, 2 y V3, y los dos Tomb Raider, en la Reserva con dos huecos libres."""
    rows = [("Danganronpa", 2010, DR), ("Danganronpa 2", 2012, DR), ("Danganronpa V3", 2017, DR), ("Rise", 2015, TR), ("Shadow", 2018, TR), ("Celeste", 2018, [])]
    ids = {}
    with Session(get_engine()) as s:
        for n in (1, 2):
            if not s.exec(select(Lane).where(Lane.code == f"C{n}")).first():
                s.add(Lane(code=f"C{n}", position=n))
        s.commit()
    for n, (name, year, series) in enumerate(rows, start=100):
        ids[name] = client.post("/api/games", json={"name": name, "igdb_id": n}).json()["id"]
        with Session(get_engine()) as s:
            g = s.get(Game, ids[name])
            g.release_date, g.collections, g.hltb_main = date(year, 1, 1), series, 10
            s.add(g)
            s.commit()
    with Session(get_engine()) as s:
        sagas.sync(s)
        s.commit()
    return ids


def _reserve(client):
    data = client.get("/api/lanes/reserve").json()
    return {g["name"]: g for g in data["next"] + data["rest"]}, data["sagas"]


def _saga(client, name):
    return next(s for s in client.get("/api/sagas").json() if s["name"] == name)


def _states(saga):
    return [(g["name"], g["state"]) for g in saga["games"]]


def _enter(client, gid, **more):
    return client.post("/api/lanes/enter", json={"game_id": gid, **more})


def test_story_saga_blocks_until_the_previous_is_finished(client, shelf):
    games, summary = _reserve(client)
    assert summary == {"count": 2, "undecided": 1}
    assert games["Danganronpa"]["block"] is None
    assert games["Danganronpa"]["saga"]["number"] == 1 and games["Danganronpa"]["saga"]["total"] == 3
    assert games["Danganronpa V3"]["block"] == "saga"
    assert games["Danganronpa V3"]["block_text"] == "Antes van Danganronpa y Danganronpa 2"
    assert _states(_saga(client, "Danganronpa")) == [("Danganronpa", "next"), ("Danganronpa 2", "waits"), ("Danganronpa V3", "waits")]

    # Por ninguna vía entra antes de tiempo
    r = _enter(client, shelf["Danganronpa V3"])
    assert r.status_code == 409 and "Antes van Danganronpa y Danganronpa 2" in r.json()["detail"]
    assert client.put(f"/api/games/{shelf['Danganronpa 2']}/place", json={"place": "lane:C1"}).status_code == 422
    assert _enter(client, shelf["Danganronpa"]).status_code == 201

    # Mientras juegas al anterior, también espera; y cambiarlo por él no lo mueve de su hueco
    assert _enter(client, shelf["Danganronpa 2"]).status_code == 409
    assert _enter(client, shelf["Danganronpa 2"], replace=shelf["Danganronpa"]).status_code == 409
    assert client.get(f"/api/games/{shelf['Danganronpa']}").json()["place"].startswith("lane:")

    lanes = client.get("/api/lanes").json()["lanes"]
    item = next(l["current"]["item_id"] for l in lanes if l["current"])
    client.post(f"/api/lanes/items/{item}/done", json={})
    games, _ = _reserve(client)
    assert games["Danganronpa 2"]["block"] is None and "continúa Danganronpa, que ya terminaste" in games["Danganronpa 2"]["why"]
    assert games["Danganronpa V3"]["block_text"] == "Antes va Danganronpa 2"
    assert _enter(client, shelf["Danganronpa 2"]).status_code == 201


def test_dropped_games_do_not_block_and_suggestions_skip_the_waiting(client, shelf):
    client.patch(f"/api/games/{shelf['Danganronpa']}/entry", json={"status": "abandonado"})
    games, _ = _reserve(client)
    assert games["Danganronpa 2"]["block"] is None and games["Danganronpa V3"]["block"] == "saga"
    names = [g["name"] for g in client.get("/api/lanes/suggestions/list", params={"criteria": "short"}).json()["results"]]
    assert "Danganronpa 2" in names and "Danganronpa V3" not in names


def test_undecided_saga_blocks_only_when_you_say_so(client, shelf):
    saga = _saga(client, "Tomb Raider")
    assert saga["ordered"] is None and _reserve(client)[0]["Shadow"]["block"] is None
    client.patch(f"/api/sagas/{saga['id']}", json={"ordered": True})
    assert _reserve(client)[0]["Shadow"]["block_text"] == "Antes va Rise"
    client.patch(f"/api/sagas/{saga['id']}", json={"ordered": False})
    games, summary = _reserve(client)
    assert games["Shadow"]["block"] is None and summary["undecided"] == 0


def test_order_and_members_can_be_changed_and_survive_a_sync(client, shelf):
    saga = _saga(client, "Danganronpa")
    client.patch(f"/api/sagas/{saga['id']}", json={"game_ids": [shelf["Danganronpa 2"], shelf["Danganronpa"]]})
    with Session(get_engine()) as s:
        sagas.sync(s)
        s.commit()
    assert _states(_saga(client, "Danganronpa")) == [("Danganronpa 2", "next"), ("Danganronpa", "waits")]
    assert client.get(f"/api/games/{shelf['Danganronpa V3']}").json()["saga"] is None


def test_goes_after_joins_an_ordered_saga_or_makes_one(client, shelf):
    client.put(f"/api/games/{shelf['Celeste']}/after", json={"game_id": shelf["Danganronpa"]})
    assert [n for n, _ in _states(_saga(client, "Danganronpa"))] == ["Danganronpa", "Celeste", "Danganronpa 2", "Danganronpa V3"]
    client.put(f"/api/games/{shelf['Shadow']}/after", json={"game_id": shelf["Rise"]})
    assert _states(_saga(client, "Rise")) == [("Rise", "next"), ("Shadow", "waits")]
    assert client.put(f"/api/games/{shelf['Rise']}/after", json={"game_id": shelf["Rise"]}).status_code == 422


def test_forecast_keeps_the_saga_in_order(client, shelf):
    data = client.get("/api/lanes").json()
    starts = {u["name"]: (u["start"], u["end"]) for lane in data["lanes"] for u in lane["upcoming"]}
    assert len(starts) == 6
    assert starts["Danganronpa"][1] <= starts["Danganronpa 2"][0] and starts["Danganronpa 2"][1] <= starts["Danganronpa V3"][0]


def test_guess_and_igdb_collections():
    from app.metadata.igdb import parse_collections

    assert sagas.guess("Danganronpa") is True and sagas.guess("Final Fantasy") is False and sagas.guess("Tomb Raider") is None
    assert sagas.guess("Memorias de Orión") is None and sagas.guess("SaGa Frontier") is False
    assert parse_collections({"collections": [{"id": 7, "name": "Danganronpa"}, {"id": 8}, 9]}) == DR


def test_old_games_get_their_collections_in_the_background(client, fake_metadata):
    import asyncio

    from app.metadata.jobs import enrich_in_background

    igdb, _, _ = fake_metadata
    for n in (1, 2):
        igdb.games[n] = {"name": f"Zero Escape {n}", "collections": [{"id": 5, "name": "Zero Escape"}]}
        client.post("/api/games", json={"name": f"Zero Escape {n}", "igdb_id": n})
    with Session(get_engine()) as s:
        for g in s.exec(select(Game)).all():
            g.collections, g.saga_id = None, None
            s.add(g)
        s.commit()
    asyncio.run(enrich_in_background())
    assert _saga(client, "Zero Escape")["ordered"] is True
