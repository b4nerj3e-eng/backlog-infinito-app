"""El paso a paso y el nivel del personaje van siempre a la par."""
from datetime import timedelta

import pytest
from sqlmodel import Session, select

from app import app_settings, db, integrations
from app.models import PlanPhase, PlanStep, PlanTarget, TrackerItem, utcnow
from app.plans import STEPS_SYNCED_KEY, step_level


@pytest.fixture
def wow(client):
    gid = client.post("/api/games", json={"name": "World of Warcraft: Forever", "in_collection": True}).json()["id"]
    tid = client.post("/api/trackers", json={"game_id": gid, "kind": "levels"}).json()["id"]
    client.patch(f"/api/trackers/{tid}", json={"daily_goal": "Planning WoW"})
    for name, lvl in (("Cromn Cruach", 28), ("SanaSana Culorana", 6), ("Petrolina Abreportales", 6)):
        items = client.post(f"/api/trackers/{tid}/items", json={"name": name, "level": lvl}).json()["items"]
    ids = {i["name"].split()[0]: i["id"] for i in items}
    with Session(db.get_engine()) as s:
        for n, goal in ((1, 10), (2, 20)):
            ph = PlanPhase(tracker_id=tid, number=n, title=f"Fase {n}", target=goal)
            s.add(ph)
            s.flush()
            for i in items:
                s.add(PlanTarget(phase_id=ph.id, item_id=i["id"]))
        for n, phase, who, text in (
            (12, "1 · Arranque", "Sacerdote (Sanasana)", "Nivel ~6 → 10"),
            (13, "1 · Arranque", "Bruja (Petrolina)", "Nivel ~6 → 10"),
            (17, "2 · Prueba", "Sacerdote (Sanasana)", "Nivel 10 → 13"),
        ):
            s.add(PlanStep(tracker_id=tid, number=n, phase=phase, who=who, text=text))
        s.commit()
    return tid, ids


def _state(client, tid):
    """(pasos hechos, personaje al que le toca, fila de SanaSana en la fase 1)"""
    t = client.get(f"/api/trackers/{tid}").json()
    rows = t["plan"]["blocks"][0]["phases"][0]["targets"]
    row = next(r for r in rows if r["name"].startswith("SanaSana"))
    return [s["number"] for s in t["plan"]["steps"] if s["done"]], t["next"]["name"].split()[0], row


def _today(client, tid, done=True):
    rows = client.put(f"/api/today/tracker:{tid}", json={"done": done}).json()["today"]
    return next(r for r in rows if r["key"] == f"tracker:{tid}")


def _target(client, tid, done=True):
    client.patch(f"/api/plan-targets/{_state(client, tid)[2]['id']}", json={"done": done})


def _step(client, tid, done=True, number=12):
    steps = client.get(f"/api/trackers/{tid}").json()["plan"]["steps"]
    client.patch(f"/api/plan-steps/{next(s['id'] for s in steps if s['number'] == number)}", json={"done": done})


def _session(client, tid):
    from app.sessions import add_session

    with Session(db.get_engine()) as s:
        add_session(s, client.get(f"/api/trackers/{tid}").json()["game"]["id"], 60, plan_step=True)


ACTIONS = {
    "fila": lambda c, tid, ids: _target(c, tid),
    "paso": lambda c, tid, ids: _step(c, tid),
    "sesion": lambda c, tid, ids: _session(c, tid),
    "nivel": lambda c, tid, ids: c.patch(f"/api/tracker-items/{ids['SanaSana']}", json={"level": 10}),
}


@pytest.mark.parametrize("action", list(ACTIONS))
def test_goal_and_level_always_agree(client, wow, action):
    """Completar el objetivo sube el nivel, y subir el nivel completa el objetivo."""
    tid, ids = wow
    ACTIONS[action](client, tid, ids)
    done, nxt, row = _state(client, tid)
    assert done == [12] and nxt == "Petrolina"
    assert row["level"] == 10 and row["done"] and not row["next"] and row["order"] is None
    for other in ("fila", "paso", "nivel"):  # repetirlo desde otro sitio no cierra nada más
        ACTIONS[other](client, tid, ids)
        assert _state(client, tid)[:2] == ([12], "Petrolina"), other
    assert _state(client, tid)[2]["level"] == 10


def test_today_is_only_progress(client, wow):
    """La marca diaria dice «hoy he avanzado»: ni completa el paso ni cambia el nivel."""
    tid, _ = wow
    for done in (True, False):
        assert _today(client, tid, done)["done"] is done
        steps, nxt, row = _state(client, tid)
        assert (steps, nxt, row["level"], row["done"]) == ([], "SanaSana", 6, False)


@pytest.mark.parametrize("mark", [_target, _step])
def test_undo_restores_level(client, wow, mark):
    tid, ids = wow
    mark(client, tid)
    mark(client, tid, False)
    steps, nxt, row = _state(client, tid)
    assert (steps, nxt, row["level"], row["done"]) == ([], "SanaSana", 6, False)
    # Si después ha subido más, deshacer no le quita niveles
    mark(client, tid)
    client.patch(f"/api/tracker-items/{ids['SanaSana']}", json={"level": 11})
    mark(client, tid, False)
    assert _state(client, tid)[2]["level"] == 11


def test_goal_never_lowers_level(client, wow):
    tid, ids = wow
    client.patch(f"/api/tracker-items/{ids['SanaSana']}", json={"level": 12})
    _target(client, tid)
    assert _state(client, tid)[2]["level"] == 12


def test_level_steps(client, wow):
    tid, ids = wow
    url = f"/api/tracker-items/{ids['SanaSana']}"
    client.patch(url, json={"level": 9})
    assert _state(client, tid)[0] == []
    client.patch(url, json={"level": 13})
    assert _state(client, tid)[0] == [12, 17]
    client.patch(url, json={"level": 10})  # corrección a la baja
    assert _state(client, tid)[0] == [12]
    with Session(db.get_engine()) as s:  # y al sincronizar
        integrations._set_level(s, s.get(TrackerItem, ids["Petrolina"]), 11)
        s.commit()
    assert _state(client, tid)[0] == [12, 13]


def test_already_stuck_is_fixed_once_on_start(client, wow):
    """Quien ya tenía el nivel subido y el paso sin cerrar lo ve bien al actualizar."""
    tid, ids = wow
    with Session(db.get_engine()) as s:
        item = s.get(TrackerItem, ids["SanaSana"])
        item.level, item.updated_at = 10, utcnow() - timedelta(days=2)
        s.add(item)
        app_settings.set_value(s, STEPS_SYNCED_KEY, "")
        s.commit()
    assert _state(client, tid)[1] == "SanaSana"
    db.init_db()
    assert _state(client, tid)[:2] == ([12], "Petrolina")
    with Session(db.get_engine()) as s:
        step = s.exec(select(PlanStep).where(PlanStep.number == 12)).one()
    client.patch(f"/api/plan-steps/{step.id}", json={"done": False})
    db.init_db()  # lo que reabras a mano no se vuelve a cerrar al arrancar
    assert _state(client, tid)[0] == []


def test_step_level_only_plain_levels():
    def lvl(text):
        return step_level(PlanStep(tracker_id=1, text=text))

    assert lvl("Nivel ~6 → 10") == 10 and lvl("Nivel 28 -> 29") == 29
    assert lvl("Un nivel") is None and lvl("Nivel 6 → 10 y buscar la posada") is None


def test_daily_goal_is_one_level_and_the_step_is_where_it_leads(client, wow):
    tid, ids = wow

    def row():
        return next(r for r in client.get("/api/today").json()["today"] if r["key"] == f"tracker:{tid}")

    assert row()["goal"] == "Sube 1 nivel a SanaSana Culorana (6 → 7)"
    assert row()["detail"] == "Paso 12 · Nivel ~6 → 10 · 0 de 3 pasos hechos"
    assert not row()["done"]
    # Al subir un nivel, el del día queda hecho y el paso sigue abierto
    client.patch(f"/api/tracker-items/{ids['SanaSana']}", json={"level": 7})
    assert row()["done"] and row()["goal"] == "Sube 1 nivel a SanaSana Culorana (6 → 7)"
    assert row()["detail"].startswith("Paso 12 · ")
