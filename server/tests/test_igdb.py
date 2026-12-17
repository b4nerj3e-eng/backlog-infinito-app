from datetime import date

from app.metadata.igdb import parse_game, parse_search_result


def test_parse_game():
    raw = {
        "id": 1,
        "name": "X",
        "first_release_date": 1700000000,
        "cover": {"image_id": "co1"},
        "artworks": [{"image_id": "ar1"}],
        "screenshots": [{"image_id": "sc1"}],
        "videos": [{"video_id": "yt1", "name": "Tráiler"}],
        "genres": [{"name": "Role-playing (RPG)"}],
        "themes": [{"name": "Fantasy"}],
        "involved_companies": [
            {"developer": True, "company": {"name": "Estudio"}},
            {"developer": False, "company": {"name": "Editora"}},
        ],
        "similar_games": [{"id": 2, "name": "Y", "cover": {"image_id": "co2"}}],
        "platforms": [{"name": "PlayStation 5", "abbreviation": "PS5"}, {"name": "Sin abreviatura"}],
    }
    g = parse_game(raw)
    assert g["release_date"] == date(2023, 11, 14)
    assert g["cover_url"].endswith("/t_cover_big/co1.jpg")
    assert g["background_url"].endswith("/t_1080p/ar1.jpg")  # el arte manda sobre las capturas
    assert g["screenshots"] == ["https://images.igdb.com/igdb/image/upload/t_1080p/sc1.jpg"]
    assert g["videos"] == [{"youtube_id": "yt1", "name": "Tráiler"}]
    assert g["developers"] == ["Estudio"]
    assert g["platforms"] == ["PS5", "Sin abreviatura"]
    assert g["similar"][0]["igdb_id"] == 2


def test_parse_search_result_without_cover():
    r = parse_search_result({"id": 5, "name": "Z"})
    assert r["cover_url"] is None and r["platforms"] == [] and r["release_date"] is None
