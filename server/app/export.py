"""Exportar la colección a CSV y un resumen del año bonito (HTML para compartir o imprimir en PDF)."""
from __future__ import annotations

import asyncio
import base64
import csv
import html
import io
from collections import Counter
from datetime import date
from typing import Optional

from sqlmodel import Session, select

from .catalog import estimate_hours
from .models import Copy, Entry, Game, GameList, Status, Subgenre
from .place import current_place

STATUS_ES = {
    "pendiente": "Pendiente",
    "jugando": "Jugando",
    "pausado": "Pausado",
    "terminado": "Terminado",
    "completado": "Completado 100 %",
    "abandonado": "Abandonado",
}

CSV_COLUMNS = [
    "Nombre",
    "Dónde está",
    "Estado",
    "Subgénero",
    "Plataforma",
    "Juego en",
    "Formato",
    "Servicio",
    "Horas jugadas",
    "Duración HLTB",
    "Horas estimadas",
    "Nota",
    "Terminado el",
    "Lanzamiento",
    "Géneros",
    "Desarrolladora",
    "Etiquetas",
    "Prioridad",
    "Reseña",
    "Notas",
    "Añadido el",
    "IGDB",
]


def _num(v: Optional[float]) -> str:
    if v is None:
        return ""
    return f"{v:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _status(entry: Optional[Entry]) -> str:
    if not entry:
        return ""
    s = entry.status.value if hasattr(entry.status, "value") else str(entry.status)
    return STATUS_ES.get(s, s)


def _place_label(session: Session, game_id: int, entry: Optional[Entry]) -> str:
    place = current_place(session, game_id, entry)
    if not place:
        return ""
    if place.startswith("lane:"):
        return "Carril " + place[5:]
    if place.startswith("list:"):
        gl = session.get(GameList, int(place[5:]))
        return gl.name if gl else ""
    return "Wishlist" if place == "wishlist" else place


def games_csv(session: Session) -> bytes:
    """Toda la colección (menos los juegos dentro de packs), una fila por juego. Separador «;» para Excel en español."""
    subs = {s.id: s.label for s in session.exec(select(Subgenre)).all()}
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(CSV_COLUMNS)
    games = session.exec(select(Game).order_by(Game.name)).all()
    for g in games:
        entry = session.exec(select(Entry).where(Entry.game_id == g.id)).first()
        if entry is None:
            continue
        copies = session.exec(select(Copy).where(Copy.entry_id == entry.id)).all()
        principal = next((c for c in copies if c.kind == "principal"), copies[0] if copies else None)
        w.writerow(
            [
                g.name,
                _place_label(session, g.id, entry),
                _status(entry),
                subs.get(entry.subgenre_id, "") if entry.subgenre_id else "",
                (principal.platform or "") if principal else "",
                (principal.play_platform or "") if principal else "",
                {"Digital": "Digital", "Physical": "Físico"}.get(principal.format or "", principal.format or "") if principal else "",
                (principal.service or "") if principal else "",
                _num(entry.hours_played or None),
                _num(g.hltb_main),
                _num(estimate_hours(g, entry)),
                entry.rating or "",
                entry.completion_date.isoformat() if entry.completion_date else "",
                g.release_date.isoformat() if g.release_date else "",
                ", ".join(g.genres or []),
                ", ".join(g.developers or []),
                ", ".join(entry.tags or []),
                entry.priority or "",
                (entry.review or "").replace("\r", " ").replace("\n", " "),
                (entry.notes or "").replace("\r", " ").replace("\n", " "),
                entry.added_at.date().isoformat() if entry.added_at else "",
                g.igdb_id or "",
            ]
        )
    # BOM para que Excel lo abra con tildes bien
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


# ---------------------------------------------------------------- Resumen del año (HTML)

MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


async def _fetch_images(urls: list[str]) -> dict[str, str]:
    """Baja las portadas y las mete en el HTML (data:) para que el fichero se vea sin conexión."""
    import httpx

    out: dict[str, str] = {}
    sem = asyncio.Semaphore(6)

    async def one(client, url):
        async with sem:
            try:
                r = await client.get(url)
                if r.status_code == 200 and r.content:
                    ctype = r.headers.get("content-type", "image/jpeg").split(";")[0]
                    out[url] = f"data:{ctype};base64," + base64.b64encode(r.content).decode()
            except Exception:  # pragma: no cover - sin red, la tarjeta sale sin portada
                pass

    async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
        await asyncio.gather(*(one(client, u) for u in dict.fromkeys(urls) if u))
    return out


def _finished_in(session: Session, year: int) -> list[tuple[Game, Entry]]:
    rows = session.exec(
        select(Game, Entry)
        .where(Entry.game_id == Game.id)
        .where(Entry.completion_date.is_not(None))
        .where(Entry.status.in_([Status.terminado, Status.completado, Status.abandonado]))
    ).all()
    out = [(g, e) for g, e in rows if e.completion_date.year == year]
    out.sort(key=lambda ge: (ge[1].completion_date, ge[0].name.lower()))
    return out


async def recap_html(session: Session, year: int, fetch_images: bool = True) -> str:
    rows = _finished_in(session, year)
    finished = [(g, e) for g, e in rows if e.status != Status.abandonado]
    subs = {s.id: s.label for s in session.exec(select(Subgenre)).all()}
    hours = sum(e.hours_played or 0 for _, e in finished)
    ratings = [e.rating for _, e in finished if e.rating]
    top_sub = Counter(subs.get(e.subgenre_id) for _, e in finished if e.subgenre_id).most_common(3)
    best = sorted([ge for ge in finished if ge[1].rating], key=lambda ge: -ge[1].rating)[:3]
    longest = max(finished, key=lambda ge: ge[1].hours_played or 0, default=None)
    # Solo tenemos el año (Notion pone 31 dic): si casi todos caen el 31/12, no se agrupa por mes.
    real_months = [e.completion_date.month for _, e in finished if not (e.completion_date.month == 12 and e.completion_date.day == 31)]
    by_month = Counter(real_months)

    def cover(g: Game) -> str:
        return g.custom_cover_url or g.grid_url or g.cover_url or ""

    images = await _fetch_images([cover(g) for g, _ in finished]) if fetch_images else {}

    def esc(t) -> str:
        return html.escape(str(t))

    def card(g: Game, e: Entry) -> str:
        src = images.get(cover(g)) or cover(g)
        img = f'<img src="{esc(src)}" alt="">' if src else f'<div class="noimg">{esc(g.name)}</div>'
        meta = []
        if e.rating:
            meta.append(f"★ {e.rating}")
        if e.hours_played:
            meta.append(f"{_num(e.hours_played)} h")
        badge = '<span class="badge">100 %</span>' if e.status == Status.completado else ""
        return (
            f'<div class="card">{img}{badge}<div class="name">{esc(g.name)}</div>'
            f'<div class="meta">{esc(" · ".join(meta))}</div></div>'
        )

    stats = [
        (str(len(finished)), "juegos terminados"),
        (_num(hours) or "0", "horas jugadas"),
        (_num(sum(ratings) / len(ratings)) if ratings else "—", "nota media"),
        (str(sum(1 for _, e in finished if e.status == Status.completado)), "al 100 %"),
    ]
    stats = [stats[0]] + [st for st in stats[1:] if st[0] not in ("0", "—")]
    stat_html = "".join(f'<div class="stat"><b>{esc(v)}</b><span>{esc(l)}</span></div>' for v, l in stats)
    highlights = []
    if best:
        highlights.append(
            '<div class="hl"><h3>Lo mejor del año</h3>'
            + "".join(f"<p>{esc(g.name)} <em>★ {e.rating}</em></p>" for g, e in best)
            + "</div>"
        )
    if longest and longest[1].hours_played:
        highlights.append(
            f'<div class="hl"><h3>El más largo</h3><p>{esc(longest[0].name)} <em>{_num(longest[1].hours_played)} h</em></p></div>'
        )
    if top_sub:
        highlights.append(
            '<div class="hl"><h3>Lo que más has jugado</h3>'
            + "".join(f"<p>{esc(k)} <em>{v}</em></p>" for k, v in top_sub)
            + "</div>"
        )
    months_html = ""
    if len(real_months) >= max(3, len(finished) // 2):
        peak = max(by_month.values())
        bars = "".join(
            f'<div class="m"><div class="bar" style="height:{round(by_month.get(i, 0) / peak * 100)}%"></div>'
            f"<span>{MONTHS[i - 1][:3]}</span></div>"
            for i in range(1, 13)
        )
        months_html = f'<section><h2>Mes a mes</h2><div class="months">{bars}</div></section>'
    cards = "".join(card(g, e) for g, e in finished)
    dropped = [g.name for g, e in rows if e.status == Status.abandonado]
    dropped_html = (
        f'<p class="dropped">Abandonados: {esc(", ".join(dropped))}</p>' if dropped else ""
    )
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mi {year} en juegos</title>
<style>
@page {{ size: A4; margin: 12mm; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: #12141a; color: #eceef3; font: 15px/1.45 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
.wrap {{ max-width: 980px; margin: 0 auto; padding: 36px 22px 48px; }}
header {{ padding: 34px 30px; border-radius: 24px; background: linear-gradient(135deg, #5b4bdb 0%, #b44fd6 55%, #f08a5d 100%); }}
header small {{ letter-spacing: .18em; text-transform: uppercase; opacity: .85; font-weight: 600; }}
header h1 {{ margin: 6px 0 0; font-size: 46px; line-height: 1.05; font-weight: 800; }}
.stats {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-top: 22px; }}
.stat {{ background: rgba(0,0,0,.22); border-radius: 16px; padding: 14px 16px; }}
.stat b {{ display: block; font-size: 30px; font-weight: 800; }}
.stat span {{ opacity: .85; font-size: 13px; }}
.hls {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; margin: 22px 0 6px; }}
.hl {{ background: #1c1f28; border-radius: 16px; padding: 14px 18px; }}
.hl h3 {{ margin: 0 0 6px; font-size: 12px; letter-spacing: .12em; text-transform: uppercase; color: #a9a3ff; }}
.hl p {{ margin: 3px 0; font-weight: 600; }}
.hl em {{ font-style: normal; color: #f2c14e; margin-left: 6px; }}
h2 {{ font-size: 13px; letter-spacing: .14em; text-transform: uppercase; color: #8b90a0; margin: 28px 0 12px; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: 14px; }}
.card {{ position: relative; break-inside: avoid; }}
.card img, .noimg {{ width: 100%; aspect-ratio: 3/4; object-fit: cover; border-radius: 12px; display: block; background: #262a35; }}
.noimg {{ display: flex; align-items: center; justify-content: center; text-align: center; padding: 10px; font-weight: 700; color: #8b90a0; }}
.badge {{ position: absolute; top: 8px; right: 8px; background: #f2c14e; color: #15171c; font-weight: 800; font-size: 11px; padding: 2px 7px; border-radius: 8px; }}
.name {{ margin-top: 7px; font-weight: 650; font-size: 13.5px; line-height: 1.25; }}
.meta {{ color: #9aa0ae; font-size: 12.5px; }}
.months {{ display: flex; align-items: flex-end; gap: 8px; height: 140px; background: #1c1f28; border-radius: 16px; padding: 16px; }}
.m {{ flex: 1; height: 100%; display: flex; flex-direction: column; justify-content: flex-end; align-items: center; gap: 6px; }}
.bar {{ width: 100%; min-height: 3px; border-radius: 6px 6px 2px 2px; background: linear-gradient(#b44fd6, #5b4bdb); }}
.m span {{ font-size: 11px; color: #8b90a0; }}
.dropped {{ color: #8b90a0; font-size: 13px; margin-top: 20px; }}
footer {{ margin-top: 30px; color: #6c7181; font-size: 12px; text-align: center; }}
@media (max-width: 640px) {{ .stats {{ grid-template-columns: repeat(2, 1fr); }} header h1 {{ font-size: 36px; }} .grid {{ grid-template-columns: repeat(3, 1fr); gap: 10px; }} }}
</style></head>
<body><div class="wrap">
<header><small>Backlog Infinito</small><h1>Mi {year} en juegos</h1><div class="stats">{stat_html}</div></header>
<div class="hls">{"".join(highlights)}</div>
{months_html}
<section><h2>Todo lo que terminé</h2><div class="grid">{cards}</div></section>
{dropped_html}
<footer>Generado el {date.today().strftime("%d/%m/%Y")}</footer>
</div></body></html>"""
