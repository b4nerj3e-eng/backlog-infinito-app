from datetime import date

from sqlmodel import select

from app import app_settings
from app.importers.carriles_excel import import_carriles_excel
from app.importers.infinite_backlog import import_infinite_backlog
from app.lanes import build_schedule
from app.models import Copy, Entry, Game, GameList, Lane, LaneItem, ListItem, Status, Subgenre

from .conftest import FIXTURES
from .excel_fixture import build_excel


def _import_ib(session):
    return import_infinite_backlog(
        session,
        collection=(FIXTURES / "GameCollection.csv").read_bytes(),
        wishlist=(FIXTURES / "Wishlist.csv").read_bytes(),
        lists=(FIXTURES / "Lists.csv").read_bytes(),
    )


def _entry(session, name):
    game = session.exec(select(Game).where(Game.name == name)).one()
    return game, session.exec(select(Entry).where(Entry.game_id == game.id)).one()


def test_infinite_backlog_import(session):
    report = _import_ib(session)
    assert report.games == 6
    assert report.wishlist == 2
    assert report.lists == 3

    game, entry = _entry(session, "Starfield")
    assert game.igdb_id == 96437
    assert entry.in_collection and not entry.wishlist
    assert entry.hours_played == 0.7  # Playtime viene en minutos
    assert session.get(Subgenre, entry.subgenre_id).family == "WRPG / CRPG"
    copy = session.exec(select(Copy).where(Copy.entry_id == entry.id)).one()
    assert (copy.platform, copy.format, copy.service) == ("Windows PC", "Digital", "Steam")

    _, outlaws = _entry(session, "Star Wars Outlaws")
    assert outlaws.status == Status.jugando
    _, gta = _entry(session, "Grand Theft Auto V")
    assert gta.status == Status.terminado and gta.completion_date == date(2025, 1, 2)
    _, ogre = _entry(session, "Tactics Ogre: Reborn")
    assert ogre.tags == ["SRPG", "SteamDeck"]

    _, dlc = _entry(session, "Some DLC")
    assert session.exec(select(Copy).where(Copy.entry_id == dlc.id)).one().kind == "dlc"

    _, anon = _entry(session, "Anonymous;Code")
    assert anon.wishlist and not anon.in_collection
    _, granblue = _entry(session, "Granblue Fantasy: Relink")
    assert granblue.favourite

    roles = {gl.name: gl.role for gl in session.exec(select(GameList)).all()}
    assert roles == {"Reserva": "reserva", "Streaming - Abandonados": "abandonados", "Relleno - Estrategia y Otros": "relleno"}


def test_reimport_does_not_duplicate(session):
    _import_ib(session)
    _import_ib(session)
    assert len(session.exec(select(Game)).all()) == 11
    assert len(session.exec(select(Copy)).all()) == 6
    assert len(session.exec(select(ListItem)).all()) == 4


def test_excel_import_and_schedule(session):
    _import_ib(session)
    report = import_carriles_excel(session, build_excel())
    assert report.hours_per_day == 2
    assert report.lanes == 2 and report.lane_items == 5
    assert report.new_games == ["Odin Sphere: Leifthrasir"]  # no estaba en Infinite Backlog

    _, ogre = _entry(session, "Tactics Ogre: Reborn")
    sub = session.get(Subgenre, ogre.subgenre_id)
    assert (sub.family, sub.variant) == ("SRPG / Táctico", None)
    assert ogre.estimate_hours == 53
    assert ogre.status == Status.jugando  # primer pendiente del carril C2
    copy = session.exec(select(Copy).where(Copy.entry_id == ogre.id)).one()
    assert copy.play_platform == "PC / Steam Deck"

    _, vesperia = _entry(session, "Tales of Vesperia: Definitive Edition")
    sub = session.get(Subgenre, vesperia.subgenre_id)
    assert (sub.family, sub.variant) == ("JRPG", None)

    notes = [i.notes for i in session.exec(select(LaneItem)).all()]
    assert "C1|1" not in notes and "Rejugar" in notes

    _, ys = _entry(session, "Ys IX: Monstrum Nox")
    assert ys.priority == "Alta" and ys.estimate_hours == 45

    # 2 h/día entre 2 carriles = 1 h/día por carril.
    schedule = build_schedule(session, app_settings.hours_per_day(session), today=date(2026, 12, 12))
    c1, c2 = schedule.lanes
    assert c1.current.game.name == "Star Wars Outlaws"
    assert c1.current.end == date(2026, 12, 31)  # 19 días
    assert c1.empties_on == date(2027, 2, 15)  # +46 días
    assert c2.current.game.name == "Tactics Ogre: Reborn"
    assert c2.empties_on == date(2026, 12, 12).fromordinal(date(2026, 12, 12).toordinal() + 127)  # 53 + 74,3
    assert schedule.done_count == 1
    assert schedule.pending_count == 4
    assert schedule.first_to_empty.lane.code == "C1"


def test_excel_reimport_replaces_queues(session):
    _import_ib(session)
    import_carriles_excel(session, build_excel())
    import_carriles_excel(session, build_excel(hours_per_day=3))
    assert len(session.exec(select(LaneItem)).all()) == 5
    assert len(session.exec(select(Lane)).all()) == 2
    assert app_settings.hours_per_day(session) == 3


def test_schedule_playing_fewer_games_than_lanes(session):
    _import_ib(session)
    import_carriles_excel(session, build_excel())
    today = date(2026, 12, 12)
    # Un juego a la vez: las 2 h/día van enteras al juego en curso y los carriles se turnan.
    s = build_schedule(session, 2, today=today, parallel=1)
    c1, c2 = s.lanes
    assert c1.current.start == today and c1.current.end == date(2026, 12, 22)  # 19 h / 2 = 9,5 días
    assert c2.current.start == date(2026, 12, 22)  # espera su turno
    assert c2.current.end == date(2027, 1, 17)  # 9,5 + 53 / 2 = 36 días
    assert c1.pending[1].start == date(2027, 1, 17)  # vuelve a C1, que lleva más esperando
    # El marcado «Jugando ahora» va primero.
    tactics = c2.current.game.id
    s = build_schedule(session, 2, today=today, parallel=1, active_ids=[tactics])
    c1, c2 = s.lanes
    assert c2.current.start == today and c1.current.start == date(2027, 1, 8)  # 26,5 días, redondeado
    # Dos a la vez con dos carriles: 1 h/día cada uno mientras ambos tengan juegos.
    s = build_schedule(session, 2, today=today, parallel=2)
    assert s.lanes[0].current.end == date(2026, 12, 31)


def test_schedule_avoids_same_subgenre_at_once(session):
    _import_ib(session)
    import_carriles_excel(session, build_excel())
    today = date(2026, 12, 12)
    s = build_schedule(session, 2, today=today, parallel=2)
    c1, c2 = s.lanes
    # Ponemos el juego en curso de C2 con el mismo subgénero que el de C1.
    c2.current.entry.subgenre_id = c1.current.entry.subgenre_id or c2.current.entry.subgenre_id
    c1.current.entry.subgenre_id = c2.current.entry.subgenre_id
    session.commit()
    s = build_schedule(session, 2, today=today, parallel=2)
    c1, c2 = s.lanes
    assert c1.current.start == today
    assert c2.current.start == date(2026, 12, 22)  # espera a que acabe el de C1 (19 h a 2 h/día)


def test_schedule_only_marked_games_run_today(session):
    _import_ib(session)
    import_carriles_excel(session, build_excel())
    today = date(2026, 12, 12)
    tactics = build_schedule(session, 2, today=today).lanes[1].current.game.id
    # Dos a la vez, pero solo uno marcado: hoy le van las 2 h enteras.
    s = build_schedule(session, 2, today=today, parallel=2, active_ids=[tactics])
    c1, c2 = s.lanes
    assert c2.current.end == date(2027, 1, 8)  # 53 h / 2 = 26,5 días
    assert c1.current.start == date(2027, 1, 8)


def _toy_schedule(*queues, parallel=2):
    """Carriles de mentira: cada cola es una lista de (familia, horas)."""
    from types import SimpleNamespace as NS

    from app.lanes import Schedule, ScheduledItem, ScheduledLane

    n = 0
    lanes = []
    for i, queue in enumerate(queues, start=1):
        items = []
        for family, hours in queue:
            n += 1
            items.append(
                ScheduledItem(
                    item=NS(id=n, done=False, done_at=None),
                    game=NS(id=n, name=f"Juego {n}"),
                    entry=None,
                    subgenre=NS(family=family) if family else None,
                    total_hours=hours,
                    remaining_hours=hours,
                )
            )
        lanes.append(ScheduledLane(lane=NS(code=f"C{i}", position=i, color=None), items=items))
    return Schedule(lanes=lanes, hours_per_day=2, today=date(2026, 12, 23), parallel=parallel)


def test_recommended_lane_counts_every_lane():
    from app.lanes import lane_fits

    # C1 es donde antes acaba el juego en curso (5 h), pero su cola es la más larga; C3 es el que menos tiene en total
    s = _toy_schedule([("JRPG", 5), ("WRPG", 100)], [("SRPG", 60)], [("Acción", 40)])
    assert [f.lane.code for f in lane_fits(s, "Puzle", 20)] == ["C3", "C2", "C1"]
    assert all(si.start is None for sl in s.lanes for si in sl.items)  # no toca los carriles de verdad


def test_recommended_lane_avoids_repeating_subgenre():
    from app.lanes import lane_fits

    # C1 tiene algo menos, pero ahí coincidiría con el JRPG largo de C2: mejor detrás de él
    s = _toy_schedule([("Acción", 40)], [("JRPG", 60)])
    assert lane_fits(s, "Puzle", 20)[0].lane.code == "C1"
    fits = lane_fits(s, "JRPG", 20)
    assert fits[0].lane.code == "C2" and next(f for f in fits if f.lane.code == "C1").clash_hours > 0


def test_recommended_lane_does_not_count_the_game_itself():
    from app.lanes import lane_fits

    s = _toy_schedule([("Acción", 50)], [("SRPG", 40)])
    assert lane_fits(s, "Acción", 50, game_id=1)[0].lane.code == "C1"
    assert lane_fits(s, None)[0].lane.code == "C2"


def _finish_first(schedule, lane=0):
    """Da por jugado el primer juego del carril y vuelve a calcular."""
    from app.lanes import _simulate

    item = schedule.lanes[lane].items[0].item
    item.done, item.done_at = True, schedule.today
    _simulate(schedule, set())
    return next(sl.current for sl in schedule.lanes if sl.current and sl.current.start == schedule.today)


def test_next_game_is_chosen_with_reasons_not_by_lane_order():
    from app.advisor import because
    from app.lanes import _simulate

    # Todos esperan lo mismo: no gana C1 por orden, sino el que cambia de género y tiene más por delante
    s = _toy_schedule([("SRPG", 30)], [("SRPG", 200)], [("JRPG", 30), ("JRPG", 90)], [("SRPG", 20), ("SRPG", 50)], parallel=1)
    active = s.lanes[3].items[0].game.id
    _simulate(s, {active})
    nxt = s.lanes[2].current
    assert nxt.start == s.lanes[3].current.end  # tras el de C4 entra C3
    assert nxt.why[0] == "cambias de SRPG a JRPG"
    assert because(nxt.why).startswith("Porque cambias de SRPG a JRPG")
    # Al acabarlo de verdad, entra el mismo que se anunciaba
    assert _finish_first(s, 3).game.id == nxt.game.id


def test_next_game_explains_the_heaviest_lane_and_priority():
    from types import SimpleNamespace as NS

    from app.lanes import _simulate

    s = _toy_schedule([("JRPG", 30)], [("WRPG", 40), ("WRPG", 60)], [("SRPG", 20)], parallel=1)
    _simulate(s, {4})
    assert s.lanes[1].current.why[1] == "de los carriles que esperan, C2 es al que más le queda (2 juegos, 100 h)"
    s.lanes[0].items[0].entry = NS(priority="Alta", favourite=False, hours_played=0)
    _simulate(s, {4})
    assert s.lanes[0].current.start == s.lanes[2].current.end
    assert "le pusiste prioridad alta" in s.lanes[0].current.why


def test_free_slots_go_first_to_the_best_lane():
    from app.lanes import _simulate

    # Con dos huecos y un solo juego en marcha, al acabar entran dos: el primero es el que mejor encaja
    s = _toy_schedule([("SRPG", 30)], [("JRPG", 90)], [("SRPG", 20)], parallel=2)
    _simulate(s, {3})
    assert s.lanes[1].current.turn < s.lanes[0].current.turn
    # Con otro en marcha, el hueco se puede llenar hoy mismo
    s = _toy_schedule([("Puzle", 30)], [("JRPG", 90)], [("SRPG", 20)], parallel=2)
    _simulate(s, {3}, fill_today=True)
    assert sum(sl.current.start == s.today for sl in s.lanes) == 2
