from sqlmodel import Session

from app.db import get_engine
from app.levelcap import item_goals, set_level_cap
from app.models import Game, PlanPhase, PlanTarget, Tracker, TrackerItem


def test_fases_hasta_el_maximo_y_subida_de_expansion(client):
    with Session(get_engine()) as s:
        g = Game(name="Final Fantasy XIV Online")
        s.add(g); s.flush()
        t = Tracker(game_id=g.id, kind="levels", level_cap=100)
        s.add(t); s.flush()
        pld = TrackerItem(tracker_id=t.id, name="Paladin", level=80)
        sam = TrackerItem(tracker_id=t.id, name="Samurai", level=90)
        war = TrackerItem(tracker_id=t.id, name="Warrior", level=100)
        for i in (pld, sam, war):
            s.add(i)
        s.flush()
        p5, p6 = PlanPhase(tracker_id=t.id, number=5), PlanPhase(tracker_id=t.id, number=6)
        s.add(p5); s.add(p6); s.flush()
        s.add(PlanTarget(phase_id=p5.id, item_id=pld.id, target=90))
        s.add(PlanTarget(phase_id=p6.id, item_id=pld.id, target=100))
        s.add(PlanTarget(phase_id=p5.id, item_id=sam.id, skip=True))
        s.add(PlanTarget(phase_id=p6.id, item_id=sam.id, skip=True))
        s.commit()
        goals = item_goals(s, t, [pld, sam, war])
        assert goals[pld.id]["goal_label"] == "Fase 5 → 90" and not goals[pld.id]["closed"]
        assert goals[sam.id]["closed_label"] == "Cerrada en 90"
        assert goals[war.id]["closed_label"] == "Al máximo"
        # Nueva expansión: el Warrior se queda cerrado en 100; el Paladin sigue su plan
        set_level_cap(s, t, 110)
        s.commit()
        goals = item_goals(s, t, [pld, sam, war])
        assert goals[war.id]["closed"] and goals[war.id]["closed_label"] == "Cerrada en 100"
        assert goals[pld.id]["goal"] == 90


def test_fun_moves_out_of_note(session):
    from app.models import Game, Tracker, TrackerItem
    from app.relleno import item_out, migrate_fun_notes

    g = Game(name="Final Fantasy XIV")
    session.add(g)
    session.flush()
    t = Tracker(game_id=g.id, title="FF14", kind="levels")
    session.add(t)
    session.flush()
    it = TrackerItem(tracker_id=t.id, name="Monk", note="Diversión 9/10")
    session.add(it)
    session.commit()
    assert migrate_fun_notes(session) == 1
    session.refresh(it)
    assert it.fun == 9 and it.note is None and item_out(it)["fun"] == 9
