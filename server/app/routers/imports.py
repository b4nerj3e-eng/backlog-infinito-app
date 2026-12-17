"""Importación de Infinite Backlog y del Excel de carriles; relleno de metadatos."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from sqlmodel import Session

from ..db import get_session
from ..importers.carriles_excel import import_carriles_excel
from ..importers.infinite_backlog import import_infinite_backlog
from ..importers.objetivos_excel import import_objetivos_excel
from ..importers.terminados import import_terminados
from ..metadata import jobs

router = APIRouter(prefix="/api", tags=["importación"])


@router.post("/import/infinite-backlog")
async def import_ib(
    background: BackgroundTasks,
    collection: Optional[UploadFile] = File(None),
    wishlist: Optional[UploadFile] = File(None),
    lists: Optional[UploadFile] = File(None),
    session: Session = Depends(get_session),
):
    if not (collection or wishlist or lists):
        raise HTTPException(422, "Sube al menos uno de los CSV (collection, wishlist, lists).")
    report = import_infinite_backlog(
        session,
        collection=await collection.read() if collection else None,
        wishlist=await wishlist.read() if wishlist else None,
        lists=await lists.read() if lists else None,
    )
    background.add_task(jobs.enrich_in_background)
    return report.as_dict()


@router.post("/import/carriles")
async def import_excel(background: BackgroundTasks, file: UploadFile = File(...), session: Session = Depends(get_session)):
    try:
        report = import_carriles_excel(session, await file.read())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    background.add_task(jobs.enrich_in_background)
    return report.as_dict()


@router.post("/metadata/refresh", status_code=202)
async def refresh_metadata(background: BackgroundTasks, force: bool = False):
    """Rellena lo que falte; con force=true vuelve a pedir los datos de todos los juegos."""
    if jobs.status["running"]:
        return {"started": False, **jobs.status}
    background.add_task(jobs.enrich_in_background, None, force)
    return {"started": True}


@router.get("/metadata/status")
def metadata_status():
    service = jobs.get_service()
    return {
        **jobs.status,
        "igdb": service.igdb.configured,
        "steamgriddb": service.sgdb.configured,
        "hltb": service.hltb_enabled,
    }


@router.post("/import/objetivos")
async def import_objetivos(file: UploadFile = File(...), session: Session = Depends(get_session)):
    """Excel de objetivos: checklists de MMO y gachas, objetivos por mes y rotación semanal."""
    try:
        report = import_objetivos_excel(session, await file.read())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    from ..goal_history import apply_goal_dates

    out = report.as_dict()
    out["months_from_history"] = apply_goal_dates(session)["updated"]
    return out


@router.post("/import/terminados")
async def import_finished(background: BackgroundTasks, file: UploadFile = File(...), session: Session = Depends(get_session)):
    """Lista de juegos terminados por año (CSV o .zip exportado de Notion)."""
    try:
        report = import_terminados(session, await file.read())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    from ..goal_history import apply_goal_dates
    from ..merge import merge_finished_duplicates

    merge_finished_duplicates(session)

    out = report.as_dict()
    out["months_from_history"] = apply_goal_dates(session)["updated"]
    background.add_task(jobs.enrich_in_background)
    return out


@router.post("/import/planes")
async def import_plans(file: UploadFile = File(...), session: Session = Depends(get_session)):
    """Fases de FF14 (Excel de objetivos) y/o plan de WoW Forever (fases, paso a paso y niveles)."""
    from ..plans import import_plans_excel

    try:
        return import_plans_excel(session, await file.read())
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
