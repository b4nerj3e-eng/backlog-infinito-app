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
