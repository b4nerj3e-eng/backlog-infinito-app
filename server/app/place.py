"""Dónde está cada juego: un solo sitio a la vez (un hueco de Carriles, una lista como Pendientes, Reserva o Relleno, o la wishlist)."""
from __future__ import annotations

from typing import Optional

from sqlmodel import Session, select

from .catalog import get_or_create_entry, touch
from .models import Entry, Game, GameList, Lane, LaneItem, ListItem, Status


def current_place(session: Session, game_id: int, entry: Optional[Entry] = None) -> Optional[str]:
    li = session.exec(select(LaneItem).where(LaneItem.game_id == game_id, LaneItem.done == False)).first()  # noqa: E712
    if li:
        return f"lane:{session.get(Lane, li.lane_id).code}"
    item = session.exec(select(ListItem).where(ListItem.game_id == game_id).order_by(ListItem.id)).first()
    if item:
        return f"list:{item.list_id}"
    if entry is None:
        entry = session.exec(select(Entry).where(Entry.game_id == game_id)).first()
    if entry and entry.wishlist:
        return "wishlist"
    return None


def relleno_hidden_list_ids(session: Session) -> set[int]:
    """Listas de Relleno «de reserva»: sus juegos no salen en la pestaña Relleno."""
    return {gl.id for gl in session.exec(select(GameList).where(GameList.role == "relleno")).all() if "reserva" in gl.name.lower()}


def reserva_place(session: Session) -> str:
    """La lista Reserva (la crea si no existe)."""
    gl = session.exec(select(GameList).where(GameList.role == "reserva")).first()
    if gl is None:
        gl = GameList(name="Reserva", role="reserva")
        session.add(gl)
        session.flush()
    return f"list:{gl.id}"


def pendientes_place(session: Session) -> str:
    """La lista Pendientes, lo que quieres jugar antes que la Reserva (la crea si no existe)."""
    gl = session.exec(select(GameList).where(GameList.role == "pendientes")).first()
    if gl is None:
        gl = session.exec(select(GameList).where(GameList.name == "Pendientes")).first() or GameList(name="Pendientes")
        gl.role = "pendientes"
        session.add(gl)
        session.flush()
    return f"list:{gl.id}"


def home_place(session: Session, game_id: int) -> str:
    """Adónde vuelve un juego al salir de su hueco: a la lista de la que salió o, si no consta, a Pendientes."""
    item = session.exec(select(LaneItem).where(LaneItem.game_id == game_id).order_by(LaneItem.done, LaneItem.id.desc())).first()
    gl = session.get(GameList, item.from_list) if item and item.from_list else None
    return f"list:{gl.id}" if gl else pendientes_place(session)


def free_lane(session: Session, wanted: Optional[str] = None) -> Lane:
    """Un hueco sin juego: el pedido si está vacío o, si no, el primero que lo esté."""
    lanes = session.exec(select(Lane).order_by(Lane.position, Lane.code)).all()
    taken = {li.lane_id for li in session.exec(select(LaneItem).where(LaneItem.done == False)).all()}  # noqa: E712
    free = [lane for lane in lanes if lane.id not in taken]
    if not free:
        raise ValueError(f"Los {len(lanes)} huecos están ocupados: saca antes un juego.")
    return next((lane for lane in free if lane.code == wanted), free[0])


def set_place(session: Session, game: Game, place: Optional[str]) -> None:
    """place: lane:C2 | list:3 | wishlist | None (fuera de todo, p. ej. terminado)."""
    from .routers.lanes import _mark_current_playing, _renumber

    entry = get_or_create_entry(session, game)
    was = current_place(session, game.id, entry)
    if place == was or (place or "").startswith("lane:") and (was or "").startswith("lane:"):
        return
    if place and place.startswith("lane:"):
        from .sagas import check_turn

        check_turn(session, game)  # si en su saga va otro antes, no entra
        free_lane(session)  # si no cabe, que se quede donde está
    # Sacarlo de donde estuviera
    touched_lanes = set()
    for li in session.exec(select(LaneItem).where(LaneItem.game_id == game.id, LaneItem.done == False)).all():  # noqa: E712
        touched_lanes.add(li.lane_id)
        session.delete(li)
    from_list = None
    for item in session.exec(select(ListItem).where(ListItem.game_id == game.id)).all():
        if session.get(GameList, item.list_id).role in ("pendientes", "reserva"):
            from_list = item.list_id
        session.delete(item)
    session.flush()
    entry.wishlist = place == "wishlist"
    entry.in_collection = place != "wishlist"
    if entry.status == Status.jugando and not (place or "").startswith("lane:"):
        entry.status = Status.pendiente
    if place and place.startswith("lane:"):
        lane = free_lane(session, place.split(":", 1)[1])
        last = max((i.position for i in session.exec(select(LaneItem).where(LaneItem.lane_id == lane.id)).all()), default=0)
        session.add(LaneItem(lane_id=lane.id, game_id=game.id, position=last + 10, from_list=from_list))
        touched_lanes.add(lane.id)
    elif place and place.startswith("list:"):
        gl = session.get(GameList, int(place.split(":", 1)[1]))
        if gl is None:
            raise ValueError("Esa lista no existe.")
        n = len(session.exec(select(ListItem).where(ListItem.list_id == gl.id)).all())
        session.add(ListItem(list_id=gl.id, game_id=game.id, position=n + 1))
    if touched_lanes and not (place or "").startswith("lane:"):
        from .today import set_active

        set_active(session, game.id, False)  # fuera de los carriles ya no es lo que juegas ahora
    touch(entry)
    session.flush()
    for lane_id in touched_lanes:
        _renumber(session, lane_id)
        _mark_current_playing(session, lane_id)
    session.commit()


def parked_relleno_game_ids(session: Session) -> set[int]:
    ids = relleno_hidden_list_ids(session)
    if not ids:
        return set()
    return {li.game_id for li in session.exec(select(ListItem).where(ListItem.list_id.in_(ids))).all()}
