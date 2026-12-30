"""Tiempo jugado según las tiendas: qué se propone apuntar y comprobación a mano."""
import asyncio
from datetime import date, timedelta

import pytest
from sqlmodel import Session, create_engine, select

from app import db, integrations, stores
from app.models import Entry, Game, GameList, ListItem, PlaySession, StoreGame

TODAY = date.today()


@pytest.fixture
def steam():
    """Biblioteca de Steam simulada: se cambia en cada prueba."""
    library = []

    async def fake():
        if library and isinstance(library[0], Exception):
            raise library[0]
        return [dict(g) for g in library]

    async def psn():
        return []

    stores.set_fetcher(fake)
    stores.set_psn_fetcher(psn)
    yield library
    stores.set_fetcher(None)
    stores.set_psn_fetcher(None)


def add(client, name):
    return client.post("/api/games", json={"name": name, "in_collection": True}).json()["id"]


def ff14(minutes, name="FINAL FANTASY XIV Online", **more):
    return {"store_id": "39210", "name": name, "minutes": minutes, "last": TODAY, "recent": 0, **more}


def pending(client):
    return [(p["game"], p["minutes"]) for p in client.get("/api/sessions/pending").json()]


def test_short_bits_add_up(client, steam):
    add(client, "Final Fantasy XIV Online")
    for minutes in (1000, 1008, 1016, 1030):
        steam[:] = [ff14(minutes)]
        client.post("/api/stores/sync")
    assert pending(client) == [("Final Fantasy XIV Online", 30)]


def test_check_proposes_even_short_bits(client, steam):
    gid = add(client, "Final Fantasy XIV Online")
    steam[:] = [ff14(1000)]
    client.post("/api/stores/sync")
    steam[:] = [ff14(1007, recent=7)]
    out = client.post("/api/sessions/check").json()
    assert out["errors"] == [] and not out["syncing"]
    row = out["games"][0]
    assert row["game_id"] == gid and row["pending"][0]["minutes"] == 7 and row["missing"] == 0
    client.post("/api/sessions/check")
    assert pending(client) == [("Final Fantasy XIV Online", 7)]  # no se repite


def test_check_finds_time_already_lost(client, steam):
    """Lo que se perdió antes sale de las dos últimas semanas de Steam menos lo apuntado."""
    gid = add(client, "Final Fantasy XIV Online")
    client.post("/api/sessions", json={"game_id": gid, "minutes": 60})
    steam[:] = [ff14(1000, recent=90)]
    row = client.post("/api/sessions/check").json()["games"][0]
    assert row["pending"] == [] and row["recent"] == 90 and row["logged_recent"] == 60 and row["missing"] == 30
    client.post("/api/sessions", json={"game_id": gid, "minutes": 30})
    row = client.get("/api/sessions/check").json()["games"][0]
    assert row["missing"] == 0 and row["logged_day"] == 90


def test_check_shows_unlinked_game_and_links_it(client, steam):
    gid = add(client, "Final Fantasy XIV")
    steam[:] = [ff14(1000, recent=30)]
    row = client.post("/api/sessions/check").json()["games"][0]
    assert row["suggested"] == {"id": gid, "name": "Final Fantasy XIV"}
    client.put(f"/api/stores/{row['store_game_id']}/link", json={"game_id": gid})
    assert pending(client) == []  # las horas de siempre no son una sesión de hoy
    row = client.get("/api/sessions/check").json()["games"][0]
    assert row["game_id"] == gid and row["missing"] == 30
    steam[:] = [ff14(1040, recent=70)]
    client.post("/api/stores/sync")
    assert pending(client) == [("Final Fantasy XIV", 40)]


def test_more_time_after_accepting_asks_again(client, steam):
    add(client, "Final Fantasy XIV Online")
    for minutes in (1000, 1030):
        steam[:] = [ff14(minutes)]
        client.post("/api/stores/sync")
    first = client.get("/api/sessions/pending").json()[0]
    client.post(f"/api/sessions/{first['id']}/confirm", json={})
    steam[:] = [ff14(1050)]
    client.post("/api/stores/sync")
    assert pending(client) == [("Final Fantasy XIV Online", 20)]


def test_game_started_this_week_counts_from_zero(client, steam):
    add(client, "Final Fantasy XIV Online")
    steam[:] = [ff14(30, first=TODAY - timedelta(days=1))]
    client.post("/api/stores/sync")
    assert pending(client) == [("Final Fantasy XIV Online", 30)]


def test_check_reports_steam_failure_and_running_sync(client, steam, monkeypatch):
    steam[:] = [RuntimeError("no responde")]
    assert client.post("/api/sessions/check").json()["errors"] == ["Steam: no responde"]
    monkeypatch.setitem(integrations.status, "running", True)
    assert client.post("/api/sessions/check").json()["syncing"] is True


def test_free_game_is_not_a_purchase(client, steam):
    steam[:] = [ff14(10)]
    client.post("/api/stores/sync")
    steam.append({"store_id": "230410", "name": "Warframe", "minutes": 50, "free": True})
    assert client.post("/api/stores/sync").json()["new"] == 0


def test_warframe_total_is_not_a_session(client, engine, steam, monkeypatch):
    """La primera lectura de la cuenta trae el total de años, que además ya incluye lo de Steam y PS5."""
    gid = add(client, "Warframe")
    secs = {"n": 200 * 3600}

    async def wf(name, platform):
        return {"platform": "pc", "Results": [{"PlayerLevel": 9}], "Stats": {"TimePlayedSec": secs["n"]}}

    monkeypatch.setitem(integrations._fetch, "warframe", wf)
    client.put("/api/integrations", json={"warframe_name": "x"})

    def sync(minutes):
        steam[:] = [{"store_id": "230410", "name": "Warframe", "minutes": minutes, "last": TODAY}]
        client.post("/api/stores/sync")
        with Session(engine) as s:
            asyncio.run(integrations.sync_warframe(s))
            s.commit()

    def hours():
        return client.get(f"/api/games/{gid}").json()["entry"]["hours_played"]

    sync(100 * 60)
    assert pending(client) == [] and hours() == 200
    secs["n"] += 3600
    sync(101 * 60)
    assert pending(client) == [("Warframe", 60)] and hours() == 201
    # Las que ya estaban sumadas dos veces se corrigen; las puestas a mano, no
    for source, expected in ((None, 201), ("manual", 302)):
        with Session(engine) as s:
            e = s.exec(select(Entry).where(Entry.game_id == gid)).one()
            e.hours_played, e.playtime_source = 302, source
            s.add(e)
            s.commit()
        sync(101 * 60)
        assert hours() == expected


def test_removing_the_wrong_session_keeps_the_total(client, engine):
    gid = add(client, "Warframe")
    with Session(engine) as s:
        s.add(StoreGame(store="warframe", store_id="account", name="Warframe", game_id=gid, playtime_minutes=12000, seen_minutes=12000))
        p = PlaySession(game_id=gid, day=TODAY, minutes=12000, source="tiendas", confirmed=False)
        s.add(p)
        stores.apply_playtime(s)
        s.commit()
        sid = p.id
    client.post(f"/api/sessions/{sid}/confirm", json={})
    assert client.delete(f"/api/sessions/{sid}").status_code == 204
    assert client.get(f"/api/games/{gid}").json()["entry"]["hours_played"] == 200
    assert client.get("/api/sessions").json()["sessions"] == []


def test_old_database_takes_readings_as_seen(tmp_path):
    eng = create_engine(f"sqlite:///{tmp_path}/a.db")
    db.set_engine(eng)
    try:
        db.init_db()
        with Session(eng) as s:
            s.add(StoreGame(store="steam", store_id="1", name="X", playtime_minutes=600))
            s.commit()
        with eng.begin() as c:
            c.exec_driver_sql("ALTER TABLE storegame DROP COLUMN seen_minutes")
        db.init_db()
        with Session(eng) as s:
            assert s.exec(select(StoreGame)).one().seen_minutes == 600
    finally:
        db.set_engine(None)


def test_relleno_and_reserva_games_can_log_time(client, engine):
    """Tuyos aunque no estén «en la colección»: en su ficha se apunta tiempo en vez de «Añadir»."""
    ids = {}
    for name in ("Seguido", "Reservado", "Deseado"):
        ids[name] = client.post("/api/games", json={"name": name}).json()["id"]
    client.post("/api/trackers", json={"game_id": ids["Seguido"], "kind": "checklist"})
    client.post("/api/sessions", json={"game_id": ids["Seguido"], "minutes": 90})
    with Session(engine) as s:
        gl = GameList(name="Reserva de prueba", role="reserva")
        other = Game(name="Ajeno")
        s.add_all([gl, other])
        s.flush()
        ids["Ajeno"] = other.id
        s.add(ListItem(list_id=gl.id, game_id=ids["Reservado"]))
        s.commit()
    client.put(f"/api/games/{ids['Deseado']}/place", json={"place": "wishlist"})
    with Session(engine) as s:
        for e in s.exec(select(Entry).where(Entry.game_id != ids["Deseado"])).all():
            e.in_collection = False
            s.add(e)
        s.commit()
    got = {n: client.get(f"/api/games/{i}").json() for n, i in ids.items()}
    assert got["Seguido"]["logged_hours"] == 1.5 and got["Ajeno"]["logged_hours"] == 0
    assert {n: (d["mine"], d["relleno"]) for n, d in got.items()} == {
        "Seguido": (True, True), "Reservado": (True, False), "Deseado": (False, False), "Ajeno": (False, False),
    }
