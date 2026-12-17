"""Uso desde la terminal del servidor (dentro del contenedor):

    python -m app.cli importar --ib /import --excel /import/Backlog_Carriles.xlsx
    python -m app.cli rellenar
"""
from __future__ import annotations

import argparse
import asyncio
import glob
import json
import os

from sqlmodel import Session

from .db import get_engine, init_db
from .importers.carriles_excel import import_carriles_excel
from .importers.infinite_backlog import import_infinite_backlog
from .metadata.jobs import get_service


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def _find(folder: str, word: str):
    hits = sorted(glob.glob(os.path.join(folder, f"*{word}*.csv")))
    return hits[-1] if hits else None


def main() -> None:
    parser = argparse.ArgumentParser(prog="backlog-infinito")
    sub = parser.add_subparsers(dest="cmd", required=True)
    imp = sub.add_parser("importar", help="Importa los CSV de Infinite Backlog y el Excel de carriles")
    imp.add_argument("--ib", help="Carpeta con los CSV exportados de Infinite Backlog")
    imp.add_argument("--excel", help="Ruta del Excel de carriles")
    rel = sub.add_parser("rellenar", help="Rellena datos de IGDB, HLTB y SteamGridDB")
    rel.add_argument("--max", type=int, default=None, help="Máximo de juegos en esta pasada")
    args = parser.parse_args()

    init_db()
    with Session(get_engine()) as session:
        if args.cmd == "importar":
            if args.ib:
                files = {k: _find(args.ib, w) for k, w in (("collection", "GameCollection"), ("wishlist", "Wishlist"), ("lists", "Lists"))}
                report = import_infinite_backlog(session, **{k: _read(v) for k, v in files.items() if v})
                print("Infinite Backlog:", json.dumps(report.as_dict(), ensure_ascii=False))
            if args.excel:
                report = import_carriles_excel(session, _read(args.excel))
                print("Excel de carriles:", json.dumps(report.as_dict(), ensure_ascii=False, default=str))
        elif args.cmd == "rellenar":

            async def run():
                service = get_service()
                try:
                    return await service.enrich_missing(session, args.max)
                finally:
                    await service.aclose()

            print("Juegos actualizados:", asyncio.run(run()))


if __name__ == "__main__":
    main()
