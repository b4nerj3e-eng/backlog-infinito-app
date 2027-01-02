import os
import sys
from pathlib import Path

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, create_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["BI_API_TOKEN"] = "secreto-de-prueba"
os.environ["BI_AUTO_REFRESH"] = "false"
os.environ["IGDB_CLIENT_ID"] = ""
os.environ["IGDB_CLIENT_SECRET"] = ""
os.environ["STEAMGRIDDB_API_KEY"] = ""

from app import db  # noqa: E402
from app.metadata import jobs  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def engine():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    db.set_engine(eng)
    db.init_db()
    yield eng
    db.set_engine(None)


@pytest.fixture
def session(engine):
    with Session(engine) as s:
        yield s


class FakeIGDB:
    configured = True

    def __init__(self):
        self.games = {}
        self.queries = []

    async def query(self, endpoint, body):
        self.queries.append(body)
        if "hypes desc" in body:
            return [{"id": 9001, "name": "Futuro", "first_release_date": 1893456000, "cover": {"image_id": "c1"},
                     "artworks": [{"image_id": "a1"}], "hypes": 50}]
        if "total_rating_count desc" in body:
            return [{"id": 555, "name": "Ya lo tengo", "cover": {"image_id": "c2"}}]
        return []

    async def search(self, text, limit=20):
        return [
            {"igdb_id": gid, "name": g["name"], "release_date": None, "cover_url": None, "platforms": ["PS5"], "rating": None}
            for gid, g in self.games.items()
            if text.lower() in g["name"].lower()
        ]

    async def best_match(self, name, year=None):
        res = await self.search(name)
        return res[0] if res else None

    async def game(self, igdb_id):
        g = self.games.get(igdb_id)
        if not g:
            return None
        base = {k: [] for k in ("screenshots", "videos", "genres", "themes", "platforms", "developers", "similar", "collections")}
        base.update({"summary": None, "storyline": None, "rating": None, "cover_url": None, "background_url": None, "release_date": None})
        base.update(g)
        base["igdb_id"] = igdb_id
        return base

    async def collections(self, igdb_ids):
        return {i: self.games.get(i, {}).get("collections", []) for i in igdb_ids}

    async def time_to_beat(self, igdb_id):
        return self.games.get(igdb_id, {}).get("_ttb")

    async def aclose(self):
        pass


class FakeSGDB:
    configured = False

    async def art(self, name, igdb_id=None):
        return {}

    async def grids(self, name, limit=60):
        return [
            {"url": f"https://sgdb.example/{i}.png", "thumb": f"https://sgdb.example/t{i}.png", "source": "SteamGridDB", "label": None}
            for i in range(3)
        ]

    async def aclose(self):
        pass


@pytest.fixture
def fake_metadata():
    from app.metadata.service import MetadataService

    igdb = FakeIGDB()
    hltb_times = {}

    async def hltb_lookup(name, year=None):
        return hltb_times.get(name)

    service = MetadataService(igdb=igdb, sgdb=FakeSGDB(), hltb_lookup=hltb_lookup, hltb_enabled=True)
    jobs.set_service(service)
    yield igdb, hltb_times, service
    jobs.set_service(None)


@pytest.fixture
def client(engine, fake_metadata):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        c.headers.update({"Authorization": "Bearer secreto-de-prueba"})
        yield c
