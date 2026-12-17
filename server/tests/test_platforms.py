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
