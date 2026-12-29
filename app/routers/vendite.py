from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from typing import Optional
from datetime import date
import json
from ..db import SessionLocal
from ..models import Vendita, Ricetta, ProdottoFinito

router = APIRouter()
templates = Jinja2Templates(directory="templates")


def _safe_float(val: Optional[str]) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip().replace(",", ".")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _safe_int(val: Optional[str]) -> Optional[int]:
    f = _safe_float(val)
    return int(round(f)) if f is not None else None


def _next_ordine_codice(db: Session, data_str: str) -> str:
    anno = (data_str or date.today().isoformat())[:4]
    prefix = f"VEN-{anno}-"
    existing = (
        db.query(Vendita.ordine_codice)
        .filter(Vendita.ordine_codice.like(f"{prefix}%"))
        .distinct()
        .all()
    )
    max_n = 0
    for (cod,) in existing:
        if not cod:
            continue
        try:
            n = int(cod.split("-")[-1])
            if n > max_n:
                max_n = n
        except ValueError:
            pass
    return f"{prefix}{max_n + 1:03d}"


def _scarica_lotto_finito(db: Session, pf_id: Optional[int], pezzi: int):
    if not pf_id or pezzi <= 0:
        return
    pf = db.query(ProdottoFinito).filter(ProdottoFinito.id == pf_id).first()
    if pf:
        pf.n_pezzi_disponibili = max(0, (pf.n_pezzi_disponibili or 0) - pezzi)
        if pf.n_pezzi_disponibili == 0:
            pf.stato = "esaurito"


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.get("/vendite", response_class=HTMLResponse)
def lista_vendite(request: Request, stato: str = None, db: Session = Depends(get_db)):
    query = db.query(Vendita)
    if stato:
        query = query.filter(Vendita.stato == stato)
    vendite = query.order_by(Vendita.data.desc(), Vendita.id.desc()).all()
    ricette = db.query(Ricetta).order_by(Ricetta.nome).all()
    lotti_finiti = (
        db.query(ProdottoFinito)
        .filter(ProdottoFinito.n_pezzi_disponibili > 0)
        .order_by(ProdottoFinito.data_imbottigliamento.asc(), ProdottoFinito.id.asc())
        .all()
    )

    # Raggruppa le righe per ordine_codice mantenendo l'ordine cronologico
    ordini_map: dict = {}
    ordini_list = []
    for v in vendite:
        key = v.ordine_codice if v.ordine_codice else f"__single_{v.id}"
        if key not in ordini_map:
            grp = {
                "codice": v.ordine_codice,
                "is_gruppo": bool(v.ordine_codice),
                "first_id": v.id,
                "data": v.data,
                "cliente": v.cliente,
                "stato": v.stato or "confermata",
                "righe": [],
                "totale_euro": 0.0,
                "totale_litri": 0.0,
                "totale_bottiglie": 0,
            }
            ordini_map[key] = grp
            ordini_list.append(grp)
        grp = ordini_map[key]
        grp["righe"].append(v)
        grp["totale_euro"] = round(grp["totale_euro"] + (v.prezzo_euro or 0.0), 2)
        grp["totale_litri"] = round(grp["totale_litri"] + (v.quantita_litri or 0.0), 2)
        grp["totale_bottiglie"] += (v.n_bottiglie or 0)
        if (v.stato or "confermata") == "bozza":
            grp["stato"] = "bozza"

    confermate = [v for v in vendite if (v.stato or "confermata") == "confermata"]
    n_bozze = len(set(
        (v.ordine_codice or f"s_{v.id}")
        for v in db.query(Vendita).filter(Vendita.stato == "bozza").all()
    ))

    fatturato = sum(v.prezzo_euro or 0 for v in confermate)
    litri = sum(v.quantita_litri or 0 for v in confermate)
    n_clienti = len(set(v.cliente for v in confermate if v.cliente))

    from collections import defaultdict
    per_mese: dict = defaultdict(float)
    for v in confermate:
        if v.data and len(v.data) >= 7:
            per_mese[v.data[:7]] += v.prezzo_euro or 0
    trend = sorted(per_mese.items())[-6:]

    lotti_json = [
        {
            "id": pf.id,
            "nome": pf.nome,
            "codice": pf.codice_lotto or pf.codice or "",
            "formato_ml": pf.formato_ml or 330,
            "prezzo": pf.prezzo_vendita or 0,
            "ricetta_id": pf.cotta.ricetta_id if (pf.cotta and pf.cotta.ricetta_id) else 0,
            "disp": pf.n_pezzi_disponibili or 0,
        }
        for pf in lotti_finiti
    ]
    ricette_json = [{"id": r.id, "nome": r.nome} for r in ricette]

    return templates.TemplateResponse(request, "vendite.html", {
        "vendite": vendite,
        "ordini": ordini_list,
        "ricette": ricette,
        "lotti_finiti": lotti_finiti,
        "lotti_json": lotti_json,
        "ricette_json": ricette_json,
        "fatturato": round(fatturato, 2),
        "litri": round(litri, 2),
        "n_clienti": n_clienti,
        "trend": trend,
        "oggi": date.today().isoformat(),
        "n_bozze": n_bozze,
        "stato_filtro": stato,
        "session": request.session,
    })


@router.post("/vendite")
def crea_vendita(
    data: str = Form(...),
    cliente: str = Form(""),
    prodotto: Optional[str] = Form(None),
    ricetta_id: int = Form(0),
    prodotto_finito_id: int = Form(0),
    quantita_litri: Optional[str] = Form(None),
    n_bottiglie: Optional[str] = Form(None),
    prezzo_euro: Optional[str] = Form(None),
    note: str = Form(""),
    stato: str = Form("confermata"),
    righe_json: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    stato_eff = stato if stato in ("bozza", "confermata") else "confermata"
    cliente_eff = cliente.strip() or None
    note_ordine = note.strip()

    righe_input = []
    if righe_json and righe_json.strip():
        try:
            parsed = json.loads(righe_json)
            if isinstance(parsed, list):
                righe_input = parsed
        except Exception:
            righe_input = []

    # Fallback compatibile con vecchio invio singola riga
    if not righe_input and (prodotto or prodotto_finito_id):
        righe_input = [{
            "prodotto": prodotto or "",
            "ricetta_id": ricetta_id,
            "prodotto_finito_id": prodotto_finito_id,
            "quantita_litri": quantita_litri,
            "n_bottiglie": n_bottiglie,
            "prezzo_euro": prezzo_euro,
            "note": "",
        }]

    if not righe_input:
        return RedirectResponse("/vendite", status_code=303)

    ordine_codice = _next_ordine_codice(db, data)
    created = 0

    for r in righe_input:
        pf_id = _safe_int(str(r.get("prodotto_finito_id") or 0)) or 0
        ric_id = _safe_int(str(r.get("ricetta_id") or 0)) or 0
        prod_nome = str(r.get("prodotto") or "").strip()
        litri_val = _safe_float(r.get("quantita_litri"))
        bottiglie_val = _safe_int(r.get("n_bottiglie"))
        prezzo_val = _safe_float(r.get("prezzo_euro"))
        nota_riga = str(r.get("note") or "").strip()

        pf = db.query(ProdottoFinito).filter(ProdottoFinito.id == pf_id).first() if pf_id else None
        if pf and not prod_nome:
            prod_nome = pf.nome
        if not prod_nome:
            continue

        note_parts = []
        if pf:
            if not ric_id and pf.cotta and pf.cotta.ricetta_id:
                ric_id = pf.cotta.ricetta_id
            pezzi = bottiglie_val or 1
            if bottiglie_val is None:
                bottiglie_val = pezzi
            if not litri_val and pf.formato_ml:
                litri_val = round((pezzi * pf.formato_ml) / 1000.0, 2)
            if prezzo_val is None and pf.prezzo_vendita:
                prezzo_val = round(pezzi * pf.prezzo_vendita, 2)
            lotto_tag = f"[Lotto {pf.codice_lotto or pf.codice}]"
            note_parts.append(lotto_tag)
            if stato_eff == "confermata":
                _scarica_lotto_finito(db, pf.id, pezzi)

        if nota_riga:
            note_parts.append(nota_riga)
        if note_ordine:
            note_parts.append(note_ordine)

        db.add(Vendita(
            ordine_codice=ordine_codice,
            data=data,
            cliente=cliente_eff,
            prodotto=prod_nome,
            ricetta_id=ric_id if ric_id else None,
            prodotto_finito_id=pf.id if pf else None,
            quantita_litri=litri_val,
            n_bottiglie=bottiglie_val,
            prezzo_euro=prezzo_val,
            note=" · ".join(note_parts) if note_parts else None,
            stato=stato_eff,
        ))
        created += 1

    if created > 0:
        db.commit()
    return RedirectResponse("/vendite", status_code=303)


@router.post("/vendite/ordine/{ordine_codice}/conferma")
def conferma_ordine_vendita(ordine_codice: str, db: Session = Depends(get_db)):
    righe = db.query(Vendita).filter(Vendita.ordine_codice == ordine_codice).all()
    for v in righe:
        if (v.stato or "confermata") == "bozza":
            v.stato = "confermata"
            if v.prodotto_finito_id:
                _scarica_lotto_finito(db, v.prodotto_finito_id, v.n_bottiglie or 1)
    if righe:
        db.commit()
    return RedirectResponse("/vendite", status_code=303)


@router.post("/vendite/ordine/{ordine_codice}/elimina")
def elimina_ordine_vendita(ordine_codice: str, db: Session = Depends(get_db)):
    db.query(Vendita).filter(Vendita.ordine_codice == ordine_codice).delete(synchronize_session=False)
    db.commit()
    return RedirectResponse("/vendite", status_code=303)


@router.post("/vendite/{vid}/conferma")
def conferma_vendita(vid: int, db: Session = Depends(get_db)):
    v = db.query(Vendita).filter(Vendita.id == vid).first()
    if v:
        if (v.stato or "confermata") == "bozza" and v.prodotto_finito_id:
            _scarica_lotto_finito(db, v.prodotto_finito_id, v.n_bottiglie or 1)
        v.stato = "confermata"
        db.commit()
    return RedirectResponse("/vendite", status_code=303)


@router.post("/vendite/{vid}/elimina")
def elimina_vendita(vid: int, db: Session = Depends(get_db)):
    v = db.query(Vendita).filter(Vendita.id == vid).first()
    if v:
        db.delete(v)
        db.commit()
    return RedirectResponse("/vendite", status_code=303)
