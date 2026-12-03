"""Assistente AI per il gestionale birrificio — supporta Gemini, OpenAI e RAG sul Database Fonti Scientifiche."""
import os
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..db import SessionLocal
from .fonti_scientifiche import cerca_fonti_rilevanti

router = APIRouter()

SYSTEM_PROMPT = """Sei un mastro birraio esperto e assistente scientifico del gestionale birrificio.
Aiuti con:
- Risoluzione problemi durante la cotta (densità anomale, fermentazione bloccata, off-flavors, hop creep, infezioni)
- Calcoli birrari (IBU, ABV, EBC, efficienza, priming CO2)
- Scelta ingredienti, stili, profili acqua
- Gestione ricette e interpretazione parametri
- Suggerimenti su processi produttivi

REGOLE DI RIGORE SCIENTIFICO:
- Quando sono presenti fonti dal Database Scientifico interno qui sotto, basa la diagnosi e le soluzioni su quelle evidenze e cita esplicitamente il codice e gli autori (es. [SCI-01] Krogerus & Gibson, 2013).
- Rispondi in italiano, in modo conciso, tecnico e pratico. Se fai calcoli, mostra il procedimento."""


def _recupera_fonti_rag(domanda: str, limit: int = 3) -> list:
    """Interroga il database delle fonti scientifiche per arricchire la risposta AI."""
    db = SessionLocal()
    try:
        return cerca_fonti_rilevanti(db, domanda, limit=limit)
    except Exception:
        return []
    finally:
        db.close()


def _formatta_fallback_scientifico(fonti: list) -> str:
    """Risposta diretta basata sul Database Fonti Scientifiche quando non è configurata una chiave LLM."""
    blocchi = ["🔬 **Diagnosi dal Database Fonti Scientifiche Interno:**\n"]
    for f in fonti:
        blocchi.append(
            f"**[{f.codice}] {f.problema}**\n"
            f"• *Composto/Parametro:* {f.composto_chimico or 'N/D'}\n"
            f"• *Causa:* {f.cause_scientifiche or ''}\n"
            f"• *Soluzione immediata:* {f.soluzione_immediata or ''}\n"
            f"• *Prevenzione:* {f.prevenzione or ''}\n"
            f"• *Fonte:* {f.fonte_autori or ''} — *{f.fonte_titolo}* ({f.fonte_rivista or ''})"
        )
    return "\n\n".join(blocchi)


async def _call_ai(messages: list, fonti_rag: list) -> str:
    try:
        import httpx

        gemini_key = os.environ.get("GEMINI_API_KEY", "")
        openai_key = os.environ.get("OPENAI_API_KEY", "")

        if gemini_key:
            base_url = "https://generativelanguage.googleapis.com/v1beta/openai"
            model = "gemini-2.0-flash"
            api_key = gemini_key
        elif openai_key:
            base_url = "https://api.openai.com/v1"
            model = "gpt-4o-mini"
            api_key = openai_key
        else:
            if fonti_rag:
                return _formatta_fallback_scientifico(fonti_rag)
            return "⚠️ Chiave AI non configurata (GEMINI_API_KEY / OPENAI_API_KEY). Puoi comunque consultare direttamente il Database Scientifico alla pagina /fonti-scientifiche."

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": messages,
                    "max_tokens": 900,
                    "temperature": 0.5,
                },
            )
            data = resp.json()
            if "choices" in data:
                return data["choices"][0]["message"]["content"]
            if fonti_rag:
                return _formatta_fallback_scientifico(fonti_rag)
            return f"Errore API: {data.get('error', {}).get('message', 'Risposta non valida')}"
    except Exception as e:
        if fonti_rag:
            return _formatta_fallback_scientifico(fonti_rag)
        return f"❌ Errore connessione AI: {str(e)[:120]}"


@router.post("/api/ai/chat")
async def ai_chat(request: Request):
    try:
        body = await request.json()
        domanda = (body.get("domanda") or "").strip()
        contesto = body.get("contesto", "")
        storico = body.get("storico", [])
    except Exception:
        return JSONResponse({"errore": "Payload non valido"}, status_code=400)

    if not domanda:
        return JSONResponse({"errore": "Domanda vuota"}, status_code=400)

    fonti_rag = _recupera_fonti_rag(domanda, limit=3)

    sys_content = SYSTEM_PROMPT
    if contesto:
        sys_content += f"\n\nContesto attuale della cotta/ricetta:\n{contesto}"

    if fonti_rag:
        sys_content += "\n\n--- FONTI SCIENTIFICHE RILEVANTI DAL DATABASE DEL BIRRIFICIO ---\n"
        for f in fonti_rag:
            sys_content += (
                f"[{f.codice}] {f.problema} | Composto: {f.composto_chimico or 'N/D'} | "
                f"Soglie: {f.parametri_soglia or 'N/D'}\n"
                f"Cause: {f.cause_scientifiche}\n"
                f"Soluzione immediata: {f.soluzione_immediata}\n"
                f"Prevenzione: {f.prevenzione}\n"
                f"Citazione: {f.fonte_autori} - {f.fonte_titolo} ({f.fonte_rivista})\n\n"
            )

    messages = [{"role": "system", "content": sys_content}]
    for m in storico[-6:]:
        if m.get("role") in ("user", "assistant") and m.get("content"):
            messages.append({"role": m["role"], "content": m["content"]})
    messages.append({"role": "user", "content": domanda})

    risposta = await _call_ai(messages, fonti_rag)
    return JSONResponse({
        "risposta": risposta,
        "fonti_usate": [
            {
                "codice": f.codice,
                "problema": f.problema,
                "fonte_autori": f.fonte_autori,
                "fonte_titolo": f.fonte_titolo,
                "doi_url": f.doi_url,
            }
            for f in fonti_rag
        ],
    })
