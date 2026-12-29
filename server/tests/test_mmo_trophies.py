"""Logros de WoW, WoW Forever, Guild Wars 2 y Warframe, y la descripción de cada uno."""
import asyncio
from datetime import date

import pytest
from sqlmodel import Session, select

from app import history, mmo_trophies as mt
from app.models import TrophySet


@pytest.fixture
def gid(client):
    return client.post("/api/games", json={"name": "Juego", "in_collection": True}).json()["id"]


def run(engine, work):
    with Session(engine) as s:
        out = asyncio.run(work(s))
        s.commit()
        return out


def test_wow_joins_characters_and_keeps_the_oldest_day():
    out = {}
    a = lambda i, when, name="Logro": {"id": i, "achievement": {"id": i, "name": name}, "completed_timestamp": when}  # noqa: E731
    mt.merge_wow(out, {"achievements": [a(6, 1700000000000), {"id": 7, "achievement": {"name": "A medias"}, "criteria": {"is_completed": False}}]})
    mt.merge_wow(out, {"achievements": [a(6, 1600000000000, {"es_ES": "Nivel 10"}), a(8, 1650000000000)]})
    assert out == {"6": {"name": "Nivel 10", "when": 1600000000000}, "8": {"name": "Logro", "when": 1650000000000}}


def test_wow_sync_and_details(client, engine, gid, monkeypatch):
    lists = [{"6": {"name": "Nivel 10", "when": 1600000000000}}, {"9": {"name": "Nivel 20", "when": 1700000000000}}]
    asked = []

    async def achievements(store, slugs):
        assert store == "wow" and slugs == ["sanguino/garrok"]
        return lists.pop(0)

    async def details(store, store_id, ids):
        asked.append(ids)
        return {i: {"detail": f"Texto {i}", "points": 10, "icon": None} for i in ids}

    monkeypatch.setitem(mt._fetch, "wow_achievements", achievements)
    monkeypatch.setitem(mt._fetch, "details", details)
    run(engine, lambda s: mt.sync_wow(s, "wow", ["sanguino/garrok"], gid))
    t = client.get(f"/api/games/{gid}").json()["trophies"][0]
    assert (t["store"], t["earned"], t["total"]) == ("wow", 1, None)
    # Al tocarlo se pide la descripción, una sola vez
    for _ in range(2):
        assert client.get(f"/api/trophies/{t['id']}/items/6").json()["detail"] == "Texto 6"
    assert asked == [["6"]] and client.get(f"/api/trophies/{t['id']}/items/99").status_code == 404
    # Si un personaje no responde no se pierde lo suyo, ni la descripción
    run(engine, lambda s: mt.sync_wow(s, "wow", ["sanguino/garrok"], gid))
    run(engine, mt.fill_details)
    items = client.get(f"/api/games/{gid}/trophies").json()[0]["items"]
    assert [(i["name"], i["detail"]) for i in items] == [("Nivel 20", "Texto 9"), ("Nivel 10", "Texto 6")]
    assert asked == [["6"], ["9"]]
    assert client.get("/api/trophies/summary").json()["stores"][0]["store"] == "wow"


def test_wow_detail_failure_is_asked_again(client, engine, gid, monkeypatch):
    async def achievements(store, slugs):
        return {"6": {"name": "Nivel 10", "when": 1600000000000}}

    async def details(store, store_id, ids):
        return {}

    monkeypatch.setitem(mt._fetch, "wow_achievements", achievements)
    monkeypatch.setitem(mt._fetch, "details", details)
    run(engine, lambda s: mt.sync_wow(s, "wow_forever", ["garrok-puño"], gid))
    t = client.get(f"/api/games/{gid}").json()["trophies"][0]
    assert client.get(f"/api/trophies/{t['id']}/items/6").json()["detail"] is None
    with Session(engine) as s:
        assert "asked" not in s.exec(select(TrophySet)).one().items[0]


def test_gw2(client, engine, gid, monkeypatch):
    info = {
        "1": {"id": 1, "name": "Asesino", "requirement": "Mata a  centauros.", "tiers": [{"count": 10, "points": 1}, {"count": 1000, "points": 5}],
              "_category": {"name": "Asesino", "icon": "https://render.guildwars2.com/a.png"}},
        "2": {"id": 2, "name": "Diario", "flags": ["Daily"], "tiers": [], "_category": {}},
    }
    rounds = [
        {"mine": [{"id": 1, "current": 400, "max": 1000, "done": False}, {"id": 2, "done": True}], "info": info},
        {"mine": [{"id": 1, "current": 1000, "max": 1000, "done": True}], "info": {}},
    ]
    known = []

    async def fake(seen):
        known.append(seen)
        return rounds.pop(0)

    monkeypatch.setitem(mt._fetch, "gw2_achievements", fake)
    run(engine, lambda s: mt.sync_gw2(s, gid))
    [item] = client.get(f"/api/games/{gid}/trophies").json()[0]["items"]
    assert item["detail"] == "Mata a 1000 centauros." and item["progress"] == [400, 1000] and item["points"] == 6 and not item["earned"]
    run(engine, lambda s: mt.sync_gw2(s, gid))
    d = client.get(f"/api/games/{gid}").json()
    [item] = client.get(f"/api/games/{gid}/trophies").json()[0]["items"]
    # La API no da fechas: el día en que se vio conseguido, que no cuenta como «empezado»
    assert known == [set(), {"1"}] and item["earned"] and item["day"] == mt._today().isoformat() and item["name"] == "Asesino"
    assert d["trophies"][0]["total"] is None and d["history"]["started_on"] is None


def test_warframe(client, engine, gid, monkeypatch):
    async def names():
        return [
            {"id": "Own1", "name": "Un ojo vigilante", "detail": "Obtén un centinela.", "need": 1, "hidden": False},
            {"id": "Own5", "name": "Cinco", "detail": "Obtén cinco.", "need": 5, "hidden": False},
        ]

    monkeypatch.setitem(mt._fetch, "warframe_names", names)
    run(engine, lambda s: mt.sync_warframe(s, gid, [{"Name": "Own1", "Progress": 1}, {"Name": "Own5", "Progress": 2}, {"Name": "Otro", "Progress": 9}]))
    t = client.get(f"/api/games/{gid}/trophies").json()[0]
    assert (t["earned"], t["total"]) == (1, 2)
    assert t["items"][0]["day"] is None and t["items"][1]["progress"] == [2, 5]


def test_lodestone_detail():
    page = '<p class="entry__achievement__number">5</p><div class="achievement__base"><p class="achievement__base--text">Achieve &quot;pugilist&quot; level 90.</p>'
    assert mt.parse_lodestone_detail(page) == {"detail": 'Achieve "pugilist" level 90.', "points": 5}
    assert mt.parse_lodestone_detail("") == {"detail": None, "points": None}


def test_tracker_shows_achievements(client, engine):
    gid = client.post("/api/games", json={"name": "Guild Wars 2", "in_collection": True}).json()["id"]
    t = client.post("/api/trackers", json={"game_id": gid, "kind": "checklist"}).json()
    with Session(engine) as s:
        ts = TrophySet(store="gw2", store_id="account", name="Guild Wars 2", game_id=gid)
        history._save_items(ts, [history._item("A", None, None, date(2026, 1, 1), earned=True)])
        s.add(ts)
        s.commit()
    assert client.get(f"/api/trackers/{t['id']}").json()["trophies"][0]["earned"] == 1
    recent = client.get("/api/trophies/summary").json()["recent"][0]
    assert recent["item"]["name"] == "A" and recent["set_id"]
