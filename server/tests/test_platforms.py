from app.models import Copy
from app.platforms import normalize_copy


def test_formato_fuera_del_nombre_y_alias():
    c = Copy(entry_id=1, platform="PlayStation 5", play_platform="PS5 (físico)", format="Físico")
    assert normalize_copy(c)
    assert (c.platform, c.play_platform, c.format, c.service) == ("PS5", None, "Physical", None)


def test_tienda_implica_digital_y_se_mantiene_otra_plataforma():
    c = Copy(entry_id=1, platform="Windows PC", play_platform="Steam Deck", service="Steam")
    normalize_copy(c)
    assert (c.platform, c.play_platform, c.format, c.service) == ("PC", "Steam Deck", "Digital", "Steam")


def test_servicio_fisico_pasa_a_formato():
    c = Copy(entry_id=1, platform="Switch", service="Físico")
    normalize_copy(c)
    assert (c.format, c.service) == ("Physical", None)


def test_plataforma_desde_tiendas_solo_si_no_tiene(client):
    from sqlmodel import Session, select

    from app.db import get_engine
    from app.models import Copy, Entry, Game, StoreGame
    from app.stores import fill_platforms_from_stores

    with Session(get_engine()) as s:
        a, b = Game(name="Juego A"), Game(name="Juego B")
        s.add(a); s.add(b); s.flush()
        ea, eb = Entry(game_id=a.id), Entry(game_id=b.id)
        s.add(ea); s.add(eb); s.flush()
        s.add(Copy(entry_id=eb.id, platform="Switch"))
        s.add(StoreGame(store="psn", store_id="x", name="Juego A", game_id=a.id, platform="PS5"))
        s.add(StoreGame(store="steam", store_id="y", name="Juego B", game_id=b.id))
        s.commit()
        assert fill_platforms_from_stores(s) == 1
        ca = s.exec(select(Copy).where(Copy.entry_id == ea.id)).one()
        assert (ca.platform, ca.format, ca.service) == ("PS5", "Digital", "PSN")
        assert [c.platform for c in s.exec(select(Copy).where(Copy.entry_id == eb.id)).all()] == ["Switch"]


def test_igdb_platforms_and_mismatch():
    from app.models import Game
    from app.platforms import igdb_platforms, platform_mismatch

    g = Game(name="X", platforms=["PC", "PS4", "NSW", "XONE"])
    assert igdb_platforms(g) == ["PC", "PS4", "Switch", "Xbox One"]
    assert not platform_mismatch(g, Copy(entry_id=1, platform="PlayStation 4"))
    assert platform_mismatch(g, Copy(entry_id=1, platform="PS5"))
    assert not platform_mismatch(Game(name="Y", platforms=[]), Copy(entry_id=1, platform="PS5"))


def test_aviso_psn_caducado(client, monkeypatch):
    import asyncio

    from sqlmodel import Session

    from app import stores
    from app.db import get_engine

    async def boom():
        raise RuntimeError("el NPSSO no vale o ha caducado; saca uno nuevo")

    async def ok():
        return []

    monkeypatch.setattr(stores, "psn_configured", lambda: True)
    monkeypatch.setattr(stores, "_psn_fetcher", boom)
    with Session(get_engine()) as s:
        asyncio.run(stores.sync_psn(s))
    alerts = client.get("/api/alerts").json()
    assert alerts and alerts[0]["key"] == "psn" and "NPSSO" in alerts[0]["title"] and alerts[0]["since"]
    monkeypatch.setattr(stores, "_psn_fetcher", ok)
    with Session(get_engine()) as s:
        asyncio.run(stores.sync_psn(s))
    assert client.get("/api/alerts").json() == []
