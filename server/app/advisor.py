"""El criterio de las sugerencias: puntúa cada opción y explica por qué.

Son reglas sencillas sobre tus propios datos (géneros, horas, prioridades, objetivos, sagas,
notas, abandonos, precios…). Cada regla suma o resta
puntos y deja un motivo; se enseñan los que más han pesado.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, Optional

from .models import Entry, Game, Status

LONG = 40.0  # horas a partir de las que un juego es largo
SHORT = 15.0
LIKED = 8  # nota (de 10) a partir de la que un juego te gustó


@dataclass
class Score:
    points: float = 0.0
    _reasons: list[tuple[float, str]] = field(default_factory=list)
    angles: dict[str, float] = field(default_factory=dict)  # enfoque (corto, oferta…) -> puntos que aporta

    def add(self, points: float, reason: Optional[str] = None, angle: Optional[str] = None, shown: float = 1.0) -> None:
        """`shown`: cuánto cuenta el motivo a la hora de enseñarlo (los que se repiten en todos dicen poco)."""
        self.points += points
        if angle and points > 0:
            self.angles[angle] = points
        if reason and points > 0:
            self._reasons.append((points * shown, reason))

    def reasons(self, limit: int = 3) -> list[str]:
        """Los motivos que más han pesado, de más a menos."""
        return [r for _, r in sorted(self._reasons, key=lambda pr: -pr[0])[:limit]]


def because(reasons: list[str]) -> Optional[str]:
    """«Porque a, b y c.»"""
    if not reasons:
        return None
    head, last = reasons[:-1], reasons[-1]
    return "Porque " + (", ".join(head) + " y " + last if head else last) + "."


def hours_text(h: float) -> str:
    text = f"{round(h, 1):g}".replace(".", ",") if h < 10 else str(round(h))
    return f"{text} h"


def stars_text(rating: float) -> str:
    return f"{round(rating / 2, 1):g}".replace(".", ",") + " de 5"


def time_text(days: float) -> str:
    """Una duración a ojo: «unas 2 semanas»."""
    if days < 11:
        n = max(round(days), 1)
        return "1 día" if n == 1 else f"unos {n} días"
    if days < 45:
        return f"unas {round(days / 7)} semanas"
    if days < 700:
        return f"unos {max(round(days / 30.4), 2)} meses"
    return f"unos {round(days / 365)} años"


@dataclass
class Profile:
    """Lo que dicen tus notas y lo que dejas a medias."""

    by_family: dict[str, tuple[float, int]] = field(default_factory=dict)  # género -> (nota media, cuántos)
    games: list[tuple[Game, int]] = field(default_factory=list)  # nota LIKED o más, de mejor a peor
    traits: dict[str, float] = field(default_factory=dict)  # género o tema de IGDB -> cuánto sube o baja tu nota
    dropped: dict[str, float] = field(default_factory=dict)  # género -> parte de los que empiezas y abandonas
    goals: dict[int, str] = field(default_factory=dict)  # juego -> «diciembre» o «este año» (objetivos sin cumplir)
    finished: dict[tuple[str, int], str] = field(default_factory=dict)  # (saga, número) -> nombre
    waiting: dict[tuple[str, int], str] = field(default_factory=dict)  # lo mismo, de lo que tienes sin terminar


_ROMAN = {"ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10, "xi": 11, "xii": 12, "xiii": 13}
_NUMBERED = re.compile(r"^(.*?[a-z].*?)\s+(\d{1,2}|[ivx]+)\b")


def saga(name: str) -> tuple[str, int]:
    """Saga y número: «Hades II» -> (hades, 2); sin número cuenta como el primero."""
    low = name.lower().strip()
    m = _NUMBERED.match(low)
    if m:
        n = int(m[2]) if m[2].isdigit() else _ROMAN.get(m[2])
        if n:
            return m[1].rstrip(" :-"), n
    return low, 1


def traits_of(game: Game) -> set[str]:
    return {*(game.genres or []), *(game.themes or [])}


def profile_from(rows: Iterable[tuple[Game, Entry, Optional[str]]], goals: Optional[dict[int, str]] = None) -> Profile:
    """rows: (juego, ficha, familia de subgénero) de toda la colección."""
    ratings: dict[str, list[int]] = {}
    ended: dict[str, list[bool]] = {}
    rated: list[tuple[Game, int]] = []
    finished, waiting = {}, {}
    for game, entry, family in rows:
        if entry.status in (Status.terminado, Status.completado):
            finished[saga(game.name)] = game.name
        elif entry.in_collection and entry.status != Status.abandonado:
            waiting[saga(game.name)] = game.name
        if family and entry.status in (Status.terminado, Status.completado, Status.abandonado):
            ended.setdefault(family, []).append(entry.status == Status.abandonado)
        if entry.rating is None:
            continue
        rated.append((game, entry.rating))
        if family:
            ratings.setdefault(family, []).append(entry.rating)
    traits: dict[str, list[float]] = {}
    if rated:
        mean = sum(r for _, r in rated) / len(rated)
        for game, r in rated:
            for t in traits_of(game):
                traits.setdefault(t, []).append(r - mean)
    return Profile(
        by_family={f: (sum(r) / len(r), len(r)) for f, r in ratings.items()},
        games=sorted((gr for gr in rated if gr[1] >= LIKED), key=lambda gr: (-gr[1], gr[0].name)),
        # Con pocos juegos la media se acerca a cero, para no sacar conclusiones de uno solo
        traits={t: sum(d) / (len(d) + 3) for t, d in traits.items()},
        dropped={f: sum(d) / len(d) for f, d in ended.items() if len(d) >= 3},
        goals=goals or {},
        finished=finished,
        waiting=waiting,
    )


def _taste(score: Score, family: Optional[str], profile: Profile) -> None:
    avg, n = profile.by_family.get(family or "", (0, 0))
    if n >= 2 and avg >= LIKED:
        score.add(8, f"sueles puntuar alto los {family} ({stars_text(avg)} de media)", "taste")
    elif n >= 2 and avg <= 5:
        score.add(-8)
    if profile.dropped.get(family or "", 0) >= 0.4:
        score.add(-12)  # de los que sueles dejar a medias


def _alike(score: Score, game: Game, profile: Profile) -> None:
    """Relación con los juegos que te gustaron: parecido según IGDB, mismo estudio o mismos géneros y temas."""
    others = [(g, r) for g, r in profile.games if g.id != game.id]
    mine = traits_of(game)
    if mine and profile.traits:
        score.add(max(min(6 * sum(profile.traits.get(t, 0) for t in mine) / len(mine), 8), -8))
    for other, rating in others:
        if game.igdb_id and any(x.get("igdb_id") == game.igdb_id for x in other.similar or []):
            score.add(13, f"se parece a {other.name}, que puntuaste con {stars_text(rating)}", "taste")
            return
    studios = {d.lower(): d for d in game.developers or []}
    for other, rating in others:
        studio = next((studios[d.lower()] for d in other.developers or [] if d.lower() in studios), None)
        if studio:
            score.add(10, f"es de {studio}, como {other.name}, que puntuaste con {stars_text(rating)}", "taste")
            return
    best, match = None, 0.0
    for other, rating in others:
        theirs = traits_of(other)
        common = len(mine & theirs) / len(mine | theirs) if len(mine & theirs) >= 3 else 0
        if common > match:
            best, match = (other, rating), common
    if best and match >= 0.6:
        score.add(8, f"es del estilo de {best[0].name}, que puntuaste con {stars_text(best[1])}", "taste")


def _priority(score: Score, entry: Optional[Entry]) -> None:
    if entry is None:
        return
    if entry.priority == "Alta":
        score.add(24, "le pusiste prioridad alta")
    elif entry.priority == "Media":
        score.add(8, "le pusiste prioridad media")
    elif entry.priority == "Baja":
        score.add(-10)
    if entry.favourite:
        score.add(8, "lo tienes en favoritos")


def _plans(score: Score, game: Game, profile: Profile) -> None:
    """Tus objetivos y el orden de las sagas."""
    goal = profile.goals.get(game.id)
    if goal:
        score.add(22, f"es uno de tus objetivos de {goal}")
    base, n = saga(game.name)
    if n > 1:
        previous = (base, n - 1)
        if previous in profile.finished:
            score.add(10, f"continúa {profile.finished[previous]}, que ya terminaste", "taste")
        elif previous in profile.waiting:
            score.add(-14)  # antes va el anterior


@dataclass
class Last:
    """Un juego que acabas (o vas a acabar) antes de elegir."""

    name: str
    family: Optional[str]
    hours: Optional[float]


def _change(score: Score, family: Optional[str], last: Optional[Last], points: float) -> None:
    if last and last.family and family:
        if family != last.family:
            score.add(points, f"cambias de {last.family} a {family}")
        else:
            score.add(-points)


# ---------------------------------------------------------------- Qué carril juega después


@dataclass
class Turn:
    """Un carril que espera, visto cuando queda un hueco libre."""

    code: str
    family: Optional[str]
    game: Game
    entry: Optional[Entry]
    remaining: Optional[float]  # del juego que entraría
    games: int  # pendientes en el carril
    load: float  # horas pendientes en el carril
    waited: Optional[float]  # días desde su último turno; None = aún no ha tenido ninguno


def score_turn(turn: Turn, others: list[Turn], last: list[Last], playing: list[Last], profile: Profile) -> Score:
    """Puntos de que le toque ahora a este carril. `last`: lo terminado, de lo más nuevo a lo más viejo."""
    s = Score()
    recent = last[0] if last else None
    _change(s, turn.family, recent, 26)
    if len(last) > 1 and turn.family and turn.family == last[1].family:
        s.add(-8)  # tampoco volver enseguida al género de hace dos juegos

    # Que los carriles bajen a la vez: antes el que más tiene por delante
    top = max((o.load for o in others), default=0.0)
    if turn.load > 0 and top > 0:
        most = turn.load >= top and len(others) > 1
        games = f"{turn.games} juego" + ("" if turn.games == 1 else "s")
        s.add(25 * turn.load / top, f"de los carriles que esperan, {turn.code} es al que más le queda ({games}, {hours_text(turn.load)})" if most else None)

    # Y que ninguno se quede olvidado
    if turn.waited == 0:
        s.add(-12)  # acaba de tener su turno: mejor que roten
    waited = 120.0 if turn.waited is None else turn.waited
    known = [o.waited for o in others if o.waited is not None]
    reason = None
    if turn.waited is None and known:
        reason = f"{turn.code} aún no ha tenido turno"
    elif turn.waited is not None and turn.waited >= 21 and turn.waited >= max(known) and len(known) == len(others) > 1:
        reason = f"{turn.code} es el que más tiempo lleva sin turno ({time_text(turn.waited)})"
    s.add(20 * min(waited / 120.0, 3.0), reason)

    _priority(s, turn.entry)
    _plans(s, turn.game, profile)
    played = turn.entry.hours_played if turn.entry else 0
    if played and played >= 1:
        s.add(16, f"ya llevas {hours_text(played)}")
    if turn.remaining is not None and recent and recent.hours and recent.hours >= LONG and turn.remaining <= SHORT:
        s.add(10, f"es corto ({hours_text(turn.remaining)}) y vienes de uno largo")
    if playing and turn.family and all(p.family for p in playing):
        s.add(4, f"no repite género con {playing[0].name}, que sigues jugando")
    _taste(s, turn.family, profile)
    return s


# ---------------------------------------------------------------- Sugerir (Reserva y wishlist)


@dataclass
class Context:
    today: date
    hours_per_day: float
    last: Optional[Last]  # lo que juegas en ese carril o lo último que has terminado
    queued: dict[str, float]  # horas en los carriles por género
    profile: Profile


def _money(deal: dict) -> str:
    price = f"{deal['price']:.2f}".replace(".", ",")
    currency = deal.get("currency")
    return f"{price} €" if currency in (None, "EUR") else f"{price} {currency}"


def score_candidate(
    game: Game, entry: Entry, family: Optional[str], hours: Optional[float], deal: Optional[dict], owned: bool, ctx: Context
) -> Score:
    s = Score()
    new = bool(family and ctx.queued and family not in ctx.queued)
    changes = bool(family and ctx.last and ctx.last.family and ctx.last.family != family)
    if changes:
        s.add(18, None if new else f"cambias de {ctx.last.family} a {family}", shown=0.5)
    elif family and ctx.last and ctx.last.family == family:
        s.add(-18)
    if new:
        s.add(16, f"cambias a {family}, que no tienes en ningún carril" if changes else f"no tienes nada de {family} en los carriles", "new")
    elif family and ctx.queued:
        total = sum(ctx.queued.values())
        share = ctx.queued[family] / total if total else 0
        if share > 0.3:
            s.add(-14 * min(share / 0.6, 1.0))  # de ese género ya vas servido
    _priority(s, entry)
    _plans(s, game, ctx.profile)

    if hours is not None and hours > 0:
        pace = f", a tu ritmo {time_text(hours / ctx.hours_per_day)}" if ctx.hours_per_day > 0 else ""
        if ctx.last and (ctx.last.hours or 0) >= LONG and hours <= SHORT:
            s.add(16, f"es corto después de {ctx.last.name} ({hours_text(hours)}{pace})", "short")
        elif hours <= SHORT:
            s.add(12, f"es corto ({hours_text(hours)}{pace})", "short")
        elif hours <= 30:
            s.add(5, f"no es muy largo ({hours_text(hours)}{pace})")
        elif hours > 70:
            s.add(-10)

    if entry.hours_played and entry.hours_played >= 1:
        s.add(14, f"ya llevas {hours_text(entry.hours_played)}", "started")
    if entry.status == Status.pausado:
        s.add(-20)

    if owned:
        s.add(10)
        months = (ctx.today - entry.added_at.date()).days / 30.4
        if months >= 6:
            s.add(5, f"lleva {round(months)} meses en la Reserva")
    elif deal:
        if deal.get("at_low"):
            s.add(15, f"está en su mínimo histórico ({_money(deal)})", "deal")
        elif (deal.get("cut") or 0) >= 50:
            s.add(9, f"está rebajado un {deal['cut']} % ({_money(deal)})", "deal")

    _alike(s, game, ctx.profile)
    _taste(s, family, ctx.profile)

    if game.rating is not None:
        good = max(min((game.rating - 70) / 20, 1.0), -0.5)
        s.add(9 * good, f"está muy bien valorado ({round(game.rating)} de 100 en IGDB)" if game.rating >= 85 else None)
    return s


BEST = "El que mejor te encaja"
ANGLES = {
    "started": "Para retomarlo",
    "short": "Para acabar pronto",
    "deal": "Buen momento para comprarlo",
    "taste": "Por lo que te gusta",
    "new": "Para variar",
}


def headlines(scores: list[Score]) -> list[Optional[str]]:
    """Un titular para cada propuesta: la primera es la mejor; las demás, por lo que destacan (sin repetir)."""
    out: list[Optional[str]] = [BEST] if scores else []
    used: set[str] = set()
    for s in scores[1:]:
        free = {a: p for a, p in s.angles.items() if a not in used}
        angle = max(free, key=lambda a: free[a]) if free else None
        if angle:
            used.add(angle)
        out.append(ANGLES[angle] if angle else None)
    return out
