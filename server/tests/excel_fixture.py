"""Construye un Excel de carriles pequeño con la misma forma que el real."""
import io

from openpyxl import Workbook


def build_excel(hours_per_day=2) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Resumen"
    ws.append(["Backlog · Carriles en Playing"])
    ws.append(["6 huecos de Playing"])
    ws.append(["Horas de juego al día", hours_per_day, "← dato tuyo"])

    c = wb.create_sheet("Carriles")
    c.append(["Carriles · cola de juegos"])
    c.append(["Cada carril tiene su cola"])
    c.append(["Carril", "Orden", "Subgénero", "Juego", "Plataforma", "Est. total (h)", "Ya jugado (h)", "Restante (h)", "Hecho", "Estado", "Posición", "Inicio est.", "Fin est.", "Notas"])
    rows = [
        ("C1", 10, "Mundo abierto / AAA", "Star Wars Outlaws", "PS5", 19, 0, 19, "No", "", "", "", "", "C1|1"),
        ("C1", 20, "JRPG moderno", "Tales of Vesperia: Definitive Edition", "Switch", 46, 0, 46, "No", "", "", "", "", "Rejugar"),
        ("C2", 5, "Acción / Action RPG", "Odin Sphere: Leifthrasir", "PS4", 30.4, 30.4, 0, "Sí", "", "", "", "", ""),
        ("C2", 15, "SRPG / Táctico", "Tactics Ogre: Reborn", "PC / Steam Deck", 53, 0, 53, "No", "", "", "", "", ""),
        ("C2", 20, "WRPG / CRPG", "Starfield", "PC", 75, 0.7, 74.3, "No", "", "", "", "", ""),
    ]
    for r in rows:
        c.append(list(r))

    r = wb.create_sheet("Reserva + Wishlist")
    r.append(["Reserva + Wishlist"])
    r.append(["Banquillo"])
    r.append([])
    r.append(["Juego", "Origen", "Lanzamiento", "Subgénero", "Est. (h)", "Prioridad", "¿Lanzado?", "Nota"])
    r.append(["Ys IX: Monstrum Nox", "Lista Reserva", None, "Acción / Action RPG", 45, "Alta", "Sí", "Encaja"])
    r.append(["Anonymous;Code", "Wishlist", None, "Visual novel / Narrativa", 30, "Media", "Sí", ""])
    r.append(["Granblue Fantasy: Relink", "Wishlist", None, "Acción / Action RPG", 30, "Baja", "Sí", ""])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
