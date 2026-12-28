"""Une los terminados duplicados que dejó la importación de Notion.

Notion usa nombres cortos («Final Fantasy X», «Odin Sphere») y la colección el de IGDB
(«Final Fantasy X HD Remaster», «Odin Sphere: Leifthrasir»). La importación creó entonces
un juego aparte con el año, y el de la colección se quedaba terminado pero sin fecha.
"""

from typing import Optional

from sqlmodel import Session, select

from .models import Copy, Entry, Game, Goal, LaneItem, ListItem, PlaySession, Status, StoreGame, Tracker, TrackerItem, TrophySet

FINISHED = (Status.terminado, Status.completado)


def purge_game(session: Session, game_id: int) -> None:
    """Borra el juego del todo: ficha, copias, carriles, listas y seguimientos (sin commit)."""
    from .plans import clear_plan
    from .today import set_active

    game = session.get(Game, game_id)
    if not game:
        return
    for entry in session.exec(select(Entry).where(Entry.game_id == game_id)).all():
        for c in session.exec(select(Copy).where(Copy.entry_id == entry.id)).all():
            session.delete(c)
        session.delete(entry)
    for li in session.exec(select(LaneItem).where(LaneItem.game_id == game_id)).all():
        session.delete(li)
    for li in session.exec(select(ListItem).where(ListItem.game_id == game_id)).all():
        session.delete(li)
    for ps in session.exec(select(PlaySession).where(PlaySession.game_id == game_id)).all():
        session.delete(ps)
    for t in session.exec(select(Tracker).where(Tracker.game_id == game_id)).all():
        clear_plan(session, t.id)
        for it in session.exec(select(TrackerItem).where(TrackerItem.tracker_id == t.id)).all():
            session.delete(it)
        session.delete(t)
    for g in session.exec(select(Goal).where(Goal.game_id == game_id)).all():
        g.game_id = None
        session.add(g)
    for sg in session.exec(select(StoreGame).where(StoreGame.game_id == game_id)).all():
        sg.game_id = None
        session.add(sg)
    for ts in session.exec(select(TrophySet).where(TrophySet.game_id == game_id)).all():
        ts.game_id = None
        session.add(ts)
    for part in session.exec(select(Game).where(Game.part_of_id == game_id)).all():
        part.part_of_id = None
        session.add(part)
    set_active(session, game_id, False)
    session.flush()
    session.delete(game)


def _contains(short: str, long: str) -> bool:
    """«final fantasy x» está dentro de «final fantasy x hd remaster» (mismos números)."""
    from .goal_history import _NUMERALS

    a, b = short.split(), long.split()
    if not a or len(short) < 5 or a == b:
        return False
    if {w for w in a if w in _NUMERALS} != {w for w in b if w in _NUMERALS}:
        return False
    return b[: len(a)] == a


def find_undated_twin(session: Session, name: str, exclude_game_id: Optional[int] = None) -> Optional[tuple[Game, Entry]]:
    """El juego terminado y sin fecha de la colección cuyo nombre empieza por `name`, si solo hay uno."""
    from .goal_history import match_key

    k = match_key(name)
    hits = []
    rows = session.exec(
        select(Game, Entry).where(Entry.game_id == Game.id).where(Entry.status.in_(FINISHED)).where(Entry.completion_date.is_(None))
    ).all()
    for g, e in rows:
        if g.id == exclude_game_id:
            continue
        gk = match_key(g.name)
        if gk == k or _contains(k, gk):
            hits.append((g, e))
    return hits[0] if len(hits) == 1 else None


def merge_finished_duplicates(session: Session) -> list[str]:
    """Pasa el año (y nota/horas si faltan) del duplicado de Notion al juego de la colección y borra el duplicado."""
    merged = []
    dupes = session.exec(
        select(Game, Entry)
        .where(Entry.game_id == Game.id)
        .where(Entry.status.in_(FINISHED))
        .where(Entry.completion_date.is_not(None))
        .where(Game.igdb_id.is_(None))
    ).all()
    for g, e in dupes:
        if session.exec(select(LaneItem).where(LaneItem.game_id == g.id)).first():
            continue
        if session.exec(select(ListItem).where(ListItem.game_id == g.id)).first():
            continue
        twin = find_undated_twin(session, g.name, exclude_game_id=g.id)
        if twin is None:
            continue
        tg, te = twin
        te.completion_date = e.completion_date
        if not te.rating and e.rating:
            te.rating, te.review = e.rating, te.review or e.review
        if not te.hours_played and e.hours_played:
            te.hours_played = e.hours_played
        if not te.subgenre_id and e.subgenre_id:
            te.subgenre_id = e.subgenre_id
        session.add(te)
        for ps in session.exec(select(PlaySession).where(PlaySession.game_id == g.id)).all():
            ps.game_id = tg.id
            session.add(ps)
        for goal in session.exec(select(Goal).where(Goal.game_id == g.id)).all():
            goal.game_id = tg.id
            session.add(goal)
        merged.append(f"{g.name} → {tg.name}")
        purge_game(session, g.id)
        session.flush()
    if merged:
        session.commit()
    return merged
