"""Búsqueda en HowLongToBeat, con una web de mentira que exige cada palabra, como la de verdad."""
import asyncio
from types import SimpleNamespace

import pytest
from sqlmodel import select

from app.metadata import hltb
from app.models import Game, utcnow


@pytest.fixture
def web(monkeypatch):
    import howlongtobeatpy

    catalog = []

    class Fake:
        def __init__(self, *_):
            pass

        async def async_search(self, query):
            if catalog is None or Fake.down:
                return None
            words = query.lower().split()
            return [
                SimpleNamespace(game_id=i, game_name=n, release_world=y, main_story=h, main_extra=None, completionist=None, similarity=0.9)
                for i, (n, y, h) in enumerate(catalog, 1)
                if all(w in n.lower() for w in words)
            ]

    Fake.down = False
    monkeypatch.setattr(howlongtobeatpy, "HowLongToBeat", Fake)
    return catalog, Fake


def _main(name, year=None):
    found = asyncio.run(hltb.lookup(name, year))
    return found and found["main"]


def test_punctuation_and_editions_do_not_hide_a_game(web):
    catalog, _ = web
    catalog += [
        ("Tales of Eternia Remastered", 2026, 20.5),
        ("Tales of Eternia", 2000, 30),
        ("The Witcher 3: Wild Hunt", 2015, 51),
        ("Steins;Gate", 2009, 27),
        ("Resident Evil 4", 2005, 16),
        ("Resident Evil 4", 2023, 17),
    ]
    assert _main("Tales of Eternia: Remastered", 2026) == 20.5
    assert _main("The Witcher 3: Wild Hunt - Complete Edition", 2016) == 51
    assert _main("Steins;Gate") == 27
    assert _main("Resident Evil 4", 2023) == 17 and _main("Resident Evil 4", 2005) == 16
    assert _main("No existe") is None


def test_no_answer_is_not_the_same_as_not_found(web, session, fake_metadata):
    catalog, fake = web
    service = fake_metadata[2]
    service.hltb_lookup = hltb.lookup
    game = Game(name="Tales of Eternia: Remastered")
    session.add(game)
    session.commit()
    fake.down = True
    asyncio.run(service.enrich(session, game))
    assert game.hltb_fetched_at is None  # se reintentará
    fake.down = False
    catalog.append(("Tales of Eternia Remastered", 2026, 20.5))
    asyncio.run(service.enrich(session, game))
    assert game.hltb_main == 20.5 and game.hltb_source == "hltb" and game.hltb_fetched_at


def test_games_marked_as_not_found_are_searched_again_once(session):
    session.add(Game(name="Con dato", hltb_main=10, hltb_source="hltb", hltb_fetched_at=utcnow()))
    session.add(Game(name="Sin dato", hltb_fetched_at=utcnow()))
    session.add(Game(name="De IGDB", hltb_main=10, hltb_source="igdb", hltb_fetched_at=utcnow()))
    from app import app_settings

    app_settings.set_value(session, "hltb_retry_1", "")
    session.commit()

    def pending():
        return {g.name for g in session.exec(select(Game)).all() if g.hltb_fetched_at is None}

    hltb.retry_not_found(session)
    assert pending() == {"Sin dato", "De IGDB"}
    for g in session.exec(select(Game)).all():
        g.hltb_fetched_at = utcnow()
    session.commit()
    hltb.retry_not_found(session)
    assert pending() == set()
