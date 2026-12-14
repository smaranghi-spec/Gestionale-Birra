"""
Router per il Risolutore Problemi & Audit Scientifico Automatico di Ricette e Cotte.
"""
from typing import Optional
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import Ricetta, Cotta
from ..diagnostica import analizza_birrificio, analizza_ricetta, analizza_cotta, _carica_fonti_map

router = APIRouter()
templates = Jinja2Templates(directory="templates")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/diagnostica", response_class=HTMLResponse)
def pagina_diagnostica(
    request: Request,
    tab: str = "overview",
    ricetta_id: Optional[int] = None,
    cotta_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    audit = analizza_birrificio(db)

    focus_item = None
    if cotta_id:
        focus_item = next((c for c in audit["report_cotte"] if c["id"] == cotta_id), None)
        tab = "focus"
    elif ricetta_id:
        focus_item = next((r for r in audit["report_ricette"] if r["id"] == ricetta_id), None)
        tab = "focus"

    return templates.TemplateResponse(
        request,
        "diagnostica.html",
        {
            "audit": audit,
            "tab_attiva": tab,
            "focus_item": focus_item,
            "selected_cotta_id": cotta_id,
            "selected_ricetta_id": ricetta_id,
            "session": request.session,
        },
    )


@router.get("/api/diagnostica/birrificio")
def api_diagnostica_birrificio(db: Session = Depends(get_db)):
    return JSONResponse(analizza_birrificio(db))


@router.get("/api/diagnostica/ricetta/{ricetta_id}")
def api_diagnostica_ricetta(ricetta_id: int, db: Session = Depends(get_db)):
    ric = db.query(Ricetta).filter(Ricetta.id == ricetta_id).first()
    if not ric:
        return JSONResponse({"errore": "Ricetta non trovata"}, status_code=404)
    fonti_map = _carica_fonti_map(db)
    return JSONResponse(analizza_ricetta(ric, fonti_map))


@router.get("/api/diagnostica/cotta/{cotta_id}")
def api_diagnostica_cotta(cotta_id: int, db: Session = Depends(get_db)):
    cot = db.query(Cotta).filter(Cotta.id == cotta_id).first()
    if not cot:
        return JSONResponse({"errore": "Cotta non trovata"}, status_code=404)
    fonti_map = _carica_fonti_map(db)
    return JSONResponse(analizza_cotta(cot, fonti_map))
