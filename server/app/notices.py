"""Historial de avisos: lo que te avisa el móvil, para poder volver a verlo en la app.

El servidor apunta aquí lo mismo que mira el móvil cada pocas horas (mínimos históricos, lanzamientos de la
wishlist y fallos que tienes que arreglar tú) y las compras nuevas de Steam.
"""
from __future__ import annotations

import threading
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

from sqlmodel import Session, select

from .deals import deal_out
from .models import Entry, Game, Notice, utcnow
from .stores import alerts, pending

KEEP = 200  # avisos que se guardan
_lock = threading.Lock()


def _money(value: float, currency: Optional[str]) -> str:
    text = f"{value:.2f}".replace(".", ",")
    return f"{text} €" if currency in (None, "EUR") else f"{text} {currency}"


def _when(value) -> datetime:
    """Fecha del aviso (nunca en el futuro); si no se sabe, ahora."""
    now = utcnow()
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return now
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime.combine(value, time(12))
    if value is None:
        return now
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return min(value, now)


def _current(session: Session, today: date) -> list[Notice]:
    """Lo que ahora mismo merece aviso."""
    out = []
    wishlist = session.exec(select(Game).join(Entry, Entry.game_id == Game.id).where(Entry.wishlist == True)).all()  # noqa: E712
    for g in wishlist:
        deal = deal_out(g)
        if deal and deal["at_low"]:
            cut = f" (−{deal['cut']} %)" if deal.get("cut") else ""
            out.append(
                Notice(
                    kind="low",
                    key=f"low:{g.id}:{deal['price']}",
                    title=f"Mínimo histórico: {g.name}",
                    text=f"{_money(deal['price'], deal.get('currency'))} en {deal.get('shop') or 'oferta'}{cut}",
                    game_id=g.id,
                )
            )
        if g.release_date and today - timedelta(days=1) <= g.release_date <= today:
            out.append(
                Notice(
                    kind="release",
                    key=f"release:{g.id}",
                    title=f"Ya ha salido: {g.name}",
                    text="Está en tu wishlist",
                    game_id=g.id,
                    created_at=_when(g.release_date),
                )
            )
    for a in alerts(session):
        out.append(Notice(kind="alert", key=f"alert:{a['key']}:{a['since']}", title=a["title"], text=a["text"], created_at=_when(a["since"])))
    for s in pending(session):
        out.append(Notice(kind="store", key=f"store:{s.id}", title=f"Compra nueva en Steam: {s.name}", text="Decide si la añades a tu colección", created_at=_when(s.first_seen)))
    return out


def collect(session: Session, today: Optional[date] = None) -> None:
    """Apunta lo nuevo y marca como pasado lo que ya no se cumple.

    Cada cosa se apunta una vez; un mínimo histórico vuelve a apuntarse si el precio sube y baja otra vez.
    """
    with _lock:
        now = _current(session, today or date.today())
        keys = {n.key for n in now}
        known: dict[str, Notice] = {}
        for n in session.exec(select(Notice).order_by(Notice.id)).all():
            known[n.key] = n
            if n.active and n.key not in keys:
                n.active = False
                session.add(n)
        for n in now:
            old = known.get(n.key)
            if old is None or (not old.active and n.kind == "low"):
                session.add(n)
            elif not old.active:
                old.active = True
                session.add(old)
        session.flush()
        rows = session.exec(select(Notice).order_by(Notice.created_at.desc(), Notice.id.desc())).all()
        for n in rows[KEEP:]:
            if not n.active:
                session.delete(n)
        session.commit()


def history(session: Session) -> dict:
    rows = session.exec(select(Notice).order_by(Notice.created_at.desc(), Notice.id.desc())).all()
    items = []
    for n in rows:
        game = session.get(Game, n.game_id) if n.game_id else None
        items.append(
            {
                "id": n.id,
                "kind": n.kind,
                "title": n.title,
                "text": n.text,
                "game_id": game.id if game else None,
                "cover_url": (game.custom_cover_url or game.grid_url or game.cover_url) if game else None,
                "created_at": n.created_at,
                "active": n.active,
                "seen": n.seen,
            }
        )
    return {"unseen": sum(1 for n in rows if not n.seen), "items": items}


def mark_seen(session: Session) -> None:
    for n in session.exec(select(Notice).where(Notice.seen == False)).all():  # noqa: E712
        n.seen = True
        session.add(n)
    session.commit()
