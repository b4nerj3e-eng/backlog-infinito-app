"""Sagas: qué juegos van juntos, en qué orden y si importa jugarlos así.

Las sagas salen de IGDB (su serie) entre los juegos que tienes, y se ordenan por fecha de salida. Si el orden importa
lo decides tú; en las más conocidas ya viene puesto. Cuando importa, un juego no entra en un hueco hasta que termines
el anterior. Los abandonados no cuentan: no vas a volver a ellos.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Optional

from sqlmodel import Session, select

from .models import Entry, Game, GameList, LaneItem, ListItem, Saga, Status, Tracker

FINISHED = (Status.terminado, Status.completado)

# Sagas con historia seguida y sagas de juegos sueltos. El resto se pregunta.
STORY = (
    "danganronpa", "somnium files", "zero escape", "steins;gate", "ace attorney", "mass effect", "the last of us",
    "god of war", "horizon", "uncharted", "the witcher", "dragon age", "kingdom hearts", "metal gear solid", "alan wake",
    "shenmue", "trails", "banner saga", "life is strange: before", "a plague tale", "star wars jedi", "hellblade", "ori",
    "xenosaga", ".hack", "utawarerumono", "golden sun", "baten kaitos", "blue reflection", "the walking dead",
)
APART = (
    "final fantasy", "dragon quest", "tales of", "fire emblem", "persona", "shin megami tensei", "pokémon", "pokemon", "mario",
    "zelda", "saga frontier", "romancing saga", "civilization", "far cry", "monster hunter", "dark souls", "grandia",
    "star ocean", "mana", "octopath", "bravely", "atelier", "wild arms", "breath of fire", "disgaea", "forza", "grand theft auto",
    "xcom", "elder scrolls", "fallout", "borderlands", "diablo", "tactics ogre", "monkey ball", "kirby", "donkey kong", "metroid",
)


def _mentions(name: str, words: Iterable[str]) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", name.lower()) for w in words)


def guess(name: str) -> Optional[bool]:
    """Si importa el orden en una saga conocida; None = no se sabe."""
    if _mentions(name, APART):
        return False
    return True if _mentions(name, STORY) else None


@dataclass
class Member:
    game: Game
    entry: Entry

    @property
    def finished(self) -> bool:
        return self.entry.status in FINISHED

    @property
    def dropped(self) -> bool:
        return self.entry.status == Status.abandonado


@dataclass
class Chain:
    saga: Saga
    members: list[Member] = field(default_factory=list)

    @property
    def ordered(self) -> Optional[bool]:
        return guess(self.saga.name) if self.saga.ordered is None else self.saga.ordered

    def index(self, game_id: int) -> int:
        return next(i for i, m in enumerate(self.members) if m.game.id == game_id)

    def previous(self, game_id: int) -> Optional[Member]:
        """El que va justo antes, sin contar los abandonados."""
        return next((m for m in reversed(self.members[: self.index(game_id)]) if not m.dropped), None)

    def before(self, game_id: int) -> list[Member]:
        """Los que hay que terminar antes, en orden. Si ya terminaste el anterior, los de más atrás dan igual."""
        out: list[Member] = []
        for m in reversed(self.members[: self.index(game_id)]):
            if m.finished:
                break
            if not m.dropped:
                out.append(m)
        return out[::-1]


@dataclass
class Sagas:
    chains: list[Chain] = field(default_factory=list)
    by_game: dict[int, Chain] = field(default_factory=dict)

    def before(self, game_id: int) -> list[Member]:
        chain = self.by_game.get(game_id)
        return chain.before(game_id) if chain and chain.ordered else []


def wait_text(before: list[Member]) -> str:
    """«Antes van Danganronpa y Danganronpa 2»."""
    names = [m.game.name + (" (en la wishlist)" if m.entry.wishlist else "") for m in before]
    if len(names) == 1:
        return f"Antes va {names[0]}"
    if len(names) == 2:
        return f"Antes van {names[0]} y {names[1]}"
    return f"Antes van {names[0]} y {len(names) - 1} más"


# ---------------------------------------------------------------- Leerlas


def _mine(session: Session) -> dict[int, Member]:
    """Los juegos que pueden ir en una saga: tuyos o de la wishlist, sin Relleno, DLC ni packs."""
    from .catalog import hidden_game_ids

    skip = hidden_game_ids(session) | set(session.exec(select(Tracker.game_id)).all())
    skip |= set(session.exec(select(ListItem.game_id).join(GameList, GameList.id == ListItem.list_id).where(GameList.role == "relleno")).all())
    return {
        g.id: Member(g, e)
        for g, e in session.exec(select(Game, Entry).join(Entry, Entry.game_id == Game.id)).all()
        if g.id not in skip and (e.in_collection or e.wishlist or e.status in (*FINISHED, Status.abandonado))
    }


def _sorted(members: list[Member]) -> list[Member]:
    """El orden que hayas puesto; los que llegaron después se meten por su fecha de salida."""

    def out_on(m: Member) -> tuple:
        return (m.game.release_date or date.max, m.game.id)

    placed = sorted((m for m in members if m.game.saga_order is not None), key=lambda m: m.game.saga_order)
    for m in sorted((m for m in members if m.game.saga_order is None), key=out_on):
        at = max((i + 1 for i, x in enumerate(placed) if out_on(x) <= out_on(m)), default=0)
        placed.insert(at, m)
    return placed


def load(session: Session) -> Sagas:
    """Las sagas de las que tienes dos juegos o más."""
    groups: dict[int, list[Member]] = {}
    for m in _mine(session).values():
        if m.game.saga_id is not None:
            groups.setdefault(m.game.saga_id, []).append(m)
    out = Sagas()
    for saga in session.exec(select(Saga)).all():
        members = groups.get(saga.id, [])
        if len(members) < 2:
            continue
        chain = Chain(saga, _sorted(members))
        out.chains.append(chain)
        out.by_game.update({m.game.id: chain for m in members})
    out.chains.sort(key=lambda c: c.saga.name.lower())
    return out


def check_turn(session: Session, game: Game) -> None:
    """Falla si en su saga importa el orden y queda alguno por terminar antes."""
    sagas = load(session)
    chain = sagas.by_game.get(game.id)
    if chain and chain.members[chain.index(game.id)].finished:
        return  # volver a jugar uno terminado siempre se puede
    before = sagas.before(game.id)
    if before:
        raise ValueError(f"{wait_text(before)}. Si en {chain.saga.name} da igual el orden, cámbialo en «Sagas».")


# ---------------------------------------------------------------- Montarlas


def sync(session: Session) -> None:
    """Junta tus juegos por la serie de IGDB. Lo que hayas puesto o quitado a mano no se toca (sin commit)."""
    mine = [m.game for m in _mine(session).values()]
    names: dict[int, str] = {}
    groups: dict[int, int] = {}
    for g in mine:
        for c in g.collections or []:
            names[c["id"]] = c["name"]
            groups[c["id"]] = groups.get(c["id"], 0) + 1
    known = {s.igdb_id: s for s in session.exec(select(Saga).where(Saga.igdb_id.is_not(None))).all()}
    for g in mine:
        if g.saga_fixed:
            continue
        options = [c["id"] for c in g.collections or [] if groups[c["id"]] >= 2]
        # Si está en varias series, la que ya hayas decidido y, si no, la más completa
        best = max(options, key=lambda c: (c in known and known[c].ordered is not None, groups[c], -c), default=None)
        if best is not None and best not in known:
            known[best] = Saga(name=names[best], igdb_id=best)
            session.add(known[best])
            session.flush()
        wanted = known[best].id if best is not None else None
        if g.saga_id != wanted:
            g.saga_id, g.saga_order = wanted, None
            session.add(g)
    session.flush()


def set_members(session: Session, saga: Saga, game_ids: list[int]) -> None:
    """Deja la saga con estos juegos y en este orden."""
    ids = list(dict.fromkeys(game_ids))
    for g in session.exec(select(Game).where(Game.saga_id == saga.id)).all():
        if g.id not in ids:
            g.saga_id, g.saga_order, g.saga_fixed = None, None, True
            session.add(g)
    for n, gid in enumerate(ids, start=1):
        g = session.get(Game, gid)
        if g:
            g.saga_id, g.saga_order, g.saga_fixed = saga.id, n, True
            session.add(g)
    session.flush()


def put_after(session: Session, game: Game, previous: Game) -> Saga:
    """«Va después de…»: lo pone detrás del otro en su saga, o hace una nueva con los dos si la suya no sigue un orden."""
    chain = load(session).by_game.get(previous.id)
    if chain and chain.ordered:
        ids = [m.game.id for m in chain.members if m.game.id != game.id]
        ids.insert(ids.index(previous.id) + 1, game.id)
        set_members(session, chain.saga, ids)
        return chain.saga
    saga = Saga(name=previous.name, ordered=True)
    session.add(saga)
    session.flush()
    set_members(session, saga, [previous.id, game.id])
    return saga


# ---------------------------------------------------------------- Para la app


def chain_out(session: Session, chain: Chain) -> dict:
    in_slots = set(session.exec(select(LaneItem.game_id).where(LaneItem.done == False)).all())  # noqa: E712
    games = []
    for m in chain.members:
        if m.finished:
            state = "done"
        elif m.dropped:
            state = "dropped"
        elif m.game.id in in_slots:
            state = "playing"
        elif not chain.ordered:
            state = "pending"
        else:
            state = "waits" if chain.before(m.game.id) else "next"
        games.append(
            {
                "id": m.game.id,
                "name": m.game.name,
                "cover_url": m.game.custom_cover_url or m.game.grid_url or m.game.cover_url,
                "release_date": m.game.release_date,
                "wishlist": m.entry.wishlist,
                "state": state,
            }
        )
    return {"id": chain.saga.id, "name": chain.saga.name, "ordered": chain.ordered, "games": games}


def place_out(sagas: Sagas, game_id: int) -> Optional[dict]:
    """El puesto de un juego en su saga, si importa el orden."""
    chain = sagas.by_game.get(game_id)
    if chain is None or not chain.ordered:
        return None
    return {"id": chain.saga.id, "name": chain.saga.name, "number": chain.index(game_id) + 1, "total": len(chain.members)}
