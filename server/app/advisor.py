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
from .sagas import Sagas

LONG = 40.0  # horas a partir de las que un juego es largo
SHORT = 15.0
LIKED = 8  # nota (de 10) a partir de la que un juego te gustó


# Los factores de «Ver por qué», en el orden en que se enseñan
FACTORS = {
    "variety": "Variedad",
    "taste": "Tus gustos",
    "wish": "Tus ganas",
    "saga": "La saga",
    "started": "Lo que llevas",
    "rated": "Valoración",
    "length": "Duración",
    "price": "Precio",
    "waiting": "Tiempo esperando",
    "dropped": "Lo que sueles dejar",
}


@dataclass
class Score:
    points: float = 0.0
    _reasons: list[tuple[float, str]] = field(default_factory=list)
    parts: dict[str, list[tuple[float, Optional[str]]]] = field(default_factory=dict)  # factor -> (puntos, texto)

    def add(self, points: float, reason: Optional[str] = None, factor: Optional[str] = None, shown: float = 1.0, note: Optional[str] = None) -> None:
        """`shown`: cuánto cuenta el motivo a la hora de enseñarlo (los que se repiten en todos dicen poco).

        `note`: lo que se cuenta en «Ver por qué» cuando no es un motivo a favor.
        """
        self.points += points
        if factor:
            self.parts.setdefault(factor, []).append((points, reason or note))
        if reason and points > 0:
            self._reasons.append((points * shown, reason))

    def reasons(self, limit: int = 3) -> list[str]:
        """Los motivos que más han pesado, de más a menos."""
        return [r for _, r in sorted(self._reasons, key=lambda pr: -pr[0])[:limit]]

    def of(self, factor: str) -> float:
        return sum(p for p, _ in self.parts.get(factor, []))

    def text_of(self, factor: str) -> Optional[str]:
        """El motivo a favor que más pesa de un factor."""
        best = max(((p, t) for p, t in self.parts.get(factor, []) if t and p > 0), default=None, key=lambda pt: pt[0])
        return best[1] if best else None

    def factors(self) -> list[dict]:
        """Lo que juega a favor y en contra, factor a factor, para «Ver por qué»."""
        out = []
        for key, label in FACTORS.items():
            texts = [t for _, t in sorted(self.parts.get(key, []), key=lambda pt: -abs(pt[0])) if t]
            if not texts:
                continue
            total = self.of(key)
            verdict = "favor" if total > 1 else "contra" if total < -1 else "neutro"
            out.append({"key": key, "label": label, "verdict": verdict, "text": " ".join(sentence(t) for t in texts)})
        return out


def sentence(text: str) -> str:
    return text[:1].upper() + text[1:] + "."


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
    previous: dict[int, tuple[str, bool]] = field(default_factory=dict)  # juego -> (el que va antes en su saga, si lo terminaste)
    loose: set[int] = field(default_factory=set)  # los de sagas en las que da igual el orden, o los primeros de la suya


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
        score.add(-8, None, "taste", note=f"sueles puntuar bajo los {family} ({stars_text(avg)} de media)")
    dropped = profile.dropped.get(family or "", 0)
    if dropped >= 0.4:
        score.add(-12, None, "dropped", note=f"abandonas el {round(dropped * 100)} % de los {family} que empiezas")


def _alike(score: Score, game: Game, profile: Profile) -> None:
    """Relación con los juegos que te gustaron: parecido según IGDB, mismo estudio o mismos géneros y temas."""
    others = [(g, r) for g, r in profile.games if g.id != game.id]
    mine = traits_of(game)
    if mine and profile.traits:
        score.add(max(min(6 * sum(profile.traits.get(t, 0) for t in mine) / len(mine), 8), -8), factor="taste")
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
        score.add(24, "le pusiste prioridad alta", "wish")
    elif entry.priority == "Media":
        score.add(8, "le pusiste prioridad media", "wish")
    elif entry.priority == "Baja":
        score.add(-10, None, "wish", note="le pusiste prioridad baja")
    if entry.favourite:
        score.add(8, "lo tienes en favoritos", "wish")


def _plans(score: Score, game: Game, profile: Profile) -> None:
    """Tus objetivos y el orden de las sagas."""
    goal = profile.goals.get(game.id)
    if goal:
        score.add(22, f"es uno de tus objetivos de {goal}", "wish")
    if game.id in profile.previous:
        name, finished = profile.previous[game.id]
        if finished:
            score.add(10, f"continúa {name}, que ya terminaste", "saga")
        else:
            score.add(-14, None, "saga", note=f"antes va {name}, que aún no has terminado")
        return
    if game.id in profile.loose:
        return
    # Sin saga conocida, lo que diga el número del nombre
    base, n = saga(game.name)
    if n > 1:
        previous = (base, n - 1)
        if previous in profile.finished:
            score.add(10, f"continúa {profile.finished[previous]}, que ya terminaste", "saga")
        elif previous in profile.waiting:
            score.add(-14, None, "saga", note=f"antes va {profile.waiting[previous]}, que aún no has terminado")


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


# ---------------------------------------------------------------- A cuál de los huecos le toca


@dataclass
class Turn:
    """Un juego de los huecos que espera, visto cuando acabas otro."""

    family: Optional[str]
    game: Game
    entry: Optional[Entry]
    remaining: Optional[float]
    waited: Optional[float]  # días que lleva esperando; None = desde siempre


def score_turn(turn: Turn, last: list[Last], profile: Profile) -> Score:
    """Puntos de jugar ahora a este. `last`: lo terminado, de lo más nuevo a lo más viejo."""
    s = Score()
    recent = last[0] if last else None
    if recent and recent.family and turn.family:
        s.add(26 if turn.family != recent.family else -26)
    if len(last) > 1 and turn.family and turn.family == last[1].family:
        s.add(-8)  # tampoco volver enseguida al género de hace dos juegos
    # Que ninguno se quede olvidado
    waited = 120.0 if turn.waited is None else turn.waited
    s.add(20 * min(waited / 120.0, 3.0))
    _priority(s, turn.entry)
    _plans(s, turn.game, profile)
    played = turn.entry.hours_played if turn.entry else 0
    if played and played >= 1:
        s.add(16)
    if turn.remaining is not None and recent and recent.hours and recent.hours >= LONG and turn.remaining <= SHORT:
        s.add(10)
    _taste(s, turn.family, profile)
    return s


# ---------------------------------------------------------------- Qué entra en un hueco (Reserva y wishlist)


@dataclass
class Context:
    today: date
    hours_per_day: float
    last: Optional[Last]  # el que deja el hueco o lo último que has terminado
    busy: dict[str, str]  # género -> juego que lo ocupa en los demás huecos
    profile: Profile
    touched: dict[str, tuple[date, bool]] = field(default_factory=dict)  # género -> (última vez, si solo se sabe el año)
    sagas: Sagas = field(default_factory=Sagas)


STALE_GENRE = 120  # días sin tocar un género a partir de los que apetece volver
MONTHS_ES = 30.4


def genre_text(family: str, touched: Optional[tuple[date, bool]], today: date) -> str:
    """«lo último de Soulslike fue hace unos 9 meses»."""
    if touched is None:
        return f"no consta que hayas jugado a ninguno de {family}"
    day, only_year = touched
    if only_year:
        return f"lo último de {family} que consta es de {day.year}"
    return f"lo último de {family} fue hace {time_text((today - day).days)}"


def _money(deal: dict) -> str:
    price = f"{deal['price']:.2f}".replace(".", ",")
    currency = deal.get("currency")
    return f"{price} €" if currency in (None, "EUR") else f"{price} {currency}"


def score_candidate(
    game: Game, entry: Entry, family: Optional[str], hours: Optional[float], deal: Optional[dict], owned: bool, ctx: Context
) -> Score:
    s = Score()
    busy_with = ctx.busy.get(family) if family else None
    if busy_with:
        s.add(-18, None, "variety", note=f"ya tienes otro {family} en los huecos: {busy_with}")
    elif family and ctx.busy:
        s.add(16, f"no tienes nada de {family} en los demás huecos", "variety", shown=0.5)
    if ctx.last and ctx.last.family and family:
        if ctx.last.family != family:
            s.add(18, f"cambias de {ctx.last.family} a {family}", "variety", shown=0.5)
        else:
            s.add(-18, None, "variety", note=f"repite género con {ctx.last.name}")
    touched = ctx.touched.get(family) if family else None
    if touched and (ctx.today - touched[0]).days >= STALE_GENRE:
        s.add(12, genre_text(family, touched, ctx.today), "variety")
    _priority(s, entry)
    _plans(s, game, ctx.profile)

    if hours is not None and hours > 0:
        pace = f", a tu ritmo {time_text(hours / ctx.hours_per_day)}" if ctx.hours_per_day > 0 else ""
        size = f"{hours_text(hours)}{pace}"
        if ctx.last and (ctx.last.hours or 0) >= LONG and hours <= SHORT:
            s.add(16, f"es corto después de {ctx.last.name} ({size})", "length")
        elif hours <= SHORT:
            s.add(12, f"es corto ({size})", "length")
        elif hours <= 30:
            s.add(5, f"no es muy largo ({size})", "length")
        elif hours > 70:
            s.add(-10, None, "length", note=f"es largo ({size})")
        else:
            s.add(0, None, "length", note=size)
    else:
        s.add(0, None, "length", note="no se sabe cuánto dura")

    if entry.hours_played and entry.hours_played >= 1:
        s.add(14, f"ya llevas {hours_text(entry.hours_played)}", "started")
    if entry.status == Status.pausado:
        s.add(-20, None, "started", note="lo tienes en pausa")

    if owned:
        s.add(10)
        months = (ctx.today - entry.added_at.date()).days / MONTHS_ES
        if months >= 6:
            s.add(5, f"lleva {round(months)} meses en la Reserva", "waiting")
    elif deal and deal.get("at_low"):
        s.add(15, f"está en su mínimo histórico ({_money(deal)})", "price")
    elif deal and (deal.get("cut") or 0) >= 50:
        s.add(9, f"está rebajado un {deal['cut']} % ({_money(deal)})", "price")
    elif deal and deal.get("price") is not None:
        s.add(0, None, "price", note=f"cuesta {_money(deal)}")

    _alike(s, game, ctx.profile)
    _taste(s, family, ctx.profile)

    if game.rating is not None:
        good = max(min((game.rating - 70) / 20, 1.0), -0.5)
        text = f"{round(game.rating)} de 100 en IGDB"
        if game.rating >= 85:
            s.add(9 * good, f"está muy bien valorado ({text})", "rated")
        else:
            s.add(9 * good, None, "rated", note=text)
    return s
