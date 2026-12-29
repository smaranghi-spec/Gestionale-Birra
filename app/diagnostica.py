"""
Motore Diagnostico Scientifico & Risolutore di Problemi per Ricette e Cotte.
Analizza automaticamente i parametri reali e teorici di ogni ricetta e cotta,
individuando anomalie, rischi di processo, difetti sensoriali e spunti di
miglioramento collegati alle fonti scientifiche del database (SCI-01..SCI-18).
"""
import json
from typing import Dict, List, Optional
from sqlalchemy.orm import Session

from .models import Ricetta, Cotta, FonteScientifica
from .stats import calcola_stats
from .routers.fonti_scientifiche import ensure_default_fonti


def _carica_fonti_map(db: Optional[Session]) -> Dict[str, Dict]:
    if not db:
        return {}
    ensure_default_fonti(db)
    fonti = db.query(FonteScientifica).all()
    return {
        f.codice: {
            "codice": f.codice,
            "problema": f.problema,
            "fonte_titolo": f.fonte_titolo,
            "fonte_autori": f.fonte_autori,
            "fonte_rivista": f.fonte_rivista,
            "doi_url": f.doi_url,
            "parametri_soglia": f.parametri_soglia,
        }
        for f in fonti
    }


def _make_item(
    livello: str,
    area: str,
    titolo: str,
    dettaglio: str,
    azione: str,
    sci_codice: Optional[str] = None,
    fonti_map: Optional[Dict[str, Dict]] = None,
) -> Dict:
    fonte = (fonti_map or {}).get(sci_codice) if sci_codice else None
    return {
        "livello": livello,  # "critico" | "avviso" | "spunto"
        "area": area,
        "titolo": titolo,
        "dettaglio": dettaglio,
        "azione": azione,
        "sci_codice": sci_codice,
        "fonte": fonte,
    }


def _calcola_score(items: List[Dict]) -> int:
    score = 100
    for it in items:
        if it["livello"] == "critico":
            score -= 18
        elif it["livello"] == "avviso":
            score -= 9
        elif it["livello"] == "spunto":
            score -= 3
    return max(20, min(100, score))


# ── 1. ANALIZZATORE RICETTE ───────────────────────────────────────────────────

def analizza_ricetta(ricetta: Ricetta, fonti_map: Optional[Dict[str, Dict]] = None) -> Dict:
    """Esegue un audit scientifico completo su una ricetta e restituisce problemi e spunti."""
    items: List[Dict] = []
    ingredienti = list(ricetta.ingredienti or [])
    stats = {}
    try:
        stats = calcola_stats(ricetta, ingredienti)
    except Exception:
        stats = {}

    og = float(stats.get("og") or 1.0)
    fg = float(stats.get("fg") or 1.0)
    abv = float(stats.get("abv") or 0.0)
    ibu = float(stats.get("ibu") or 0.0)
    ebc = float(stats.get("ebc") or 0.0)
    bu_gu = float(stats.get("bu_gu") or 0.0)
    dry_hop_g_l = float(stats.get("dry_hop_g_l") or 0.0)
    vol = float(ricetta.volume_target_litri or 20.0)
    eff = float(ricetta.efficienza or 75.0)
    ph_stimato = (stats.get("ph_mash") or {}).get("ph_stimato")

    # Estrai grani, luppoli, lieviti, misc
    grani = []
    luppoli = []
    lieviti = []
    misc = []
    tot_grani_kg = 0.0
    pilsner_kg = 0.0
    viscous_kg = 0.0
    has_rice_hulls = False
    has_foam_malt = False
    max_boil_min = 60

    for ing in ingredienti:
        cat = (ing.categoria or "").lower()
        nome_l = (ing.nome or "").lower()
        q = float(ing.quantita or 0.0)
        u = (ing.unita or "kg").lower()

        if "lolla" in nome_l or "rice hull" in nome_l or "pula di riso" in nome_l:
            has_rice_hulls = True

        if cat in ("grain", "fermentabile", "malto"):
            q_kg = q * 0.001 if u in ("g", "gr") else q
            tot_grani_kg += q_kg
            grani.append((ing, q_kg))
            if "pils" in nome_l:
                pilsner_kg += q_kg
            if any(k in nome_l for k in ("wheat", "frumento", "avena", "oat", "segale", "rye", "fiocchi", "flaked", "farro", "spelt")):
                viscous_kg += q_kg
            if any(k in nome_l for k in ("carapils", "carafoam", "dextrin", "wheat", "frumento", "avena", "oat", "orzo in fiocchi", "flaked barley")):
                has_foam_malt = True
        elif cat in ("hop", "luppolo"):
            luppoli.append(ing)
            if (ing.hop_use or "Boil").lower() == "boil" and ing.time_min:
                max_boil_min = max(max_boil_min, int(ing.time_min))
        elif cat in ("yeast", "lievito"):
            lieviti.append(ing)
        else:
            misc.append(ing)

    # Check 0: Completezza minima ricetta
    if tot_grani_kg <= 0:
        items.append(_make_item(
            "critico", "Composizione", "Nessun fermentabile/malto inserito",
            "La ricetta non contiene ancora malti o fermentabili: impossibile calcolare OG, colore ed efficienza.",
            "Aggiungi i malti base e speciali nella scheda ricetta.",
            None, fonti_map
        ))
    if not lieviti:
        items.append(_make_item(
            "avviso", "Fermentazione", "Lievito non specificato in ricetta",
            "Senza un ceppo di lievito, FG e ABV vengono stimati su un'attenuazione generica (76%).",
            "Aggiungi il lievito previsto (con relativa attenuazione) per stimare correttamente FG, ABV e Pitch Rate.",
            "SCI-03", fonti_map
        ))

    # Check 1: Rischio Stuck Sparge (β-glucani > 20% senza lolla di riso)
    if tot_grani_kg > 0:
        visc_pct = (viscous_kg / tot_grani_kg) * 100.0
        if visc_pct >= 20.0 and not has_rice_hulls:
            items.append(_make_item(
                "critico" if visc_pct >= 35.0 else "avviso",
                "Ammostamento",
                f"Rischio Letto Filtrante Bloccato ({visc_pct:.0f}% cereali viscosi/senza glumelle)",
                f"Il grist contiene {viscous_kg:.2f} kg ({visc_pct:.1f}%) di frumento/avena/segale/fiocchi ricchi di β-glucani e pentosani senza lolla di riso.",
                f"Aggiungi {round(tot_grani_kg * 40)}–{round(tot_grani_kg * 50)} g (4–5%) di lolla di riso (rice hulls) bagnata, strozza la pompa di ricircolo e valuta uno step β-glucanasi a 45°C × 15 min.",
                "SCI-17", fonti_map
            ))

    # Check 2: Rischio DMS su alto Malto Pilsner
    if tot_grani_kg > 0:
        pils_pct = (pilsner_kg / tot_grani_kg) * 100.0
        if pils_pct >= 45.0 and max_boil_min <= 60:
            items.append(_make_item(
                "avviso", "Sala Cotta",
                f"Rischio DMS (mais cotto) con {pils_pct:.0f}% malto Pilsner",
                f"I malti Pilsner contengono livelli elevati del precursore SMM; una bollitura di soli {max_boil_min} min può lasciare DMS residuo.",
                "Estendi la bollitura vigorosa e SCOPERTA a 75–90 minuti (boil-off 6–10%/h) e raffredda rapidamente sotto i 60°C.",
                "SCI-05", fonti_map
            ))

    # Check 3: Rischio Hop Creep & Ossidazione in Dry Hopping
    if dry_hop_g_l >= 6.0:
        items.append(_make_item(
            "critico", "Luppolatura",
            f"Alto Rischio Hop Creep & Ossidazione (Dry Hop {dry_hop_g_l:.1f} g/L)",
            f"Carico elevato di luppolo a freddo ({dry_hop_g_l:.1f} g/L): gli enzimi amilolitici del luppolo possono causare una ri-fermentazione (-2/-6 punti SG) e rigenerare diacetile.",
            "Esegui il dry hop a freddo (12–14°C per 24–48h) dopo spurgo lievito sotto copertura CO₂, verifica la stabilità della FG per 72h ed esegui il Test Forzato VDK (60°C × 20 min) prima di confezionare.",
            "SCI-02", fonti_map
        ))
    elif dry_hop_g_l >= 3.0:
        items.append(_make_item(
            "spunto", "Luppolatura",
            f"Ottimizzazione Dry Hopping ({dry_hop_g_l:.1f} g/L) anti-ossidazione",
            "Il dry hopping medio-alto espone gli oli essenziali del luppolo a rapida ossidazione (TPO) e leggero hop creep.",
            "Limita il contatto a 48–72h sotto flusso di CO₂ ed evita il suck-back di aria durante il Cold Crash mantenendo 0.2–0.4 bar di CO₂.",
            "SCI-04", fonti_map
        ))

    # Check 4: Ceppi Lievito Diastatici (STA1+)
    diastatic_keys = ("saison", "belle saison", "3711", "wlp565", "be-134", "m29", "diastaticus", "french saison")
    for y in lieviti:
        y_l = (y.nome or "").lower()
        if any(k in y_l for k in diastatic_keys):
            items.append(_make_item(
                "avviso", "Microbiologia",
                f"Lievito Diastatico (STA1+) rilevato: {y.nome}",
                "I ceppi Saison/Diastaticus secernono glucoamilasi extracellulare capace di scindere destrine in bottiglia e contaminare i lotti successivi.",
                "Attendi una FG bassissima e perfettamente stabile per 4–5 giorni prima di imbottigliare; pianifica un ciclo CIP termico ≥ 85°C × 20 min su fermentatore, guarnizioni e scambiatore dopo la cotta.",
                "SCI-13", fonti_map
            ))
            break

    # Check 5: pH Mash stimato & Profilo Acqua
    if ph_stimato is not None:
        if ph_stimato > 5.55:
            items.append(_make_item(
                "avviso", "Acqua & pH",
                f"pH Mash stimato alto ({ph_stimato:.2f} > 5.55)",
                "Un pH di ammostamento superiore a 5.55 riduce l'attività della β-amilasi (calo efficienza) e aumenta l'estrazione di polifenoli/tannini astringenti.",
                f"Riduci il pH a 5.35 dosando {(stats.get('acidi') or {}).get('lattico_polvere_mash_g', '2–4')} g di Acido Lattico in Polvere Puro 100% (oppure {(stats.get('acidi') or {}).get('lattico_mash_ml', '2–4')} mL liquido 80%) o sali di Calcio.",
                "SCI-09", fonti_map
            ))
        elif ph_stimato < 5.15:
            items.append(_make_item(
                "avviso", "Acqua & pH",
                f"pH Mash stimato basso ({ph_stimato:.2f} < 5.15)",
                "L'eccesso di malti tostati/acidi su acqua poco tamponata può portare il pH sotto 5.15 compromettendo la morbidezza e l'attenuazione.",
                "Aggiungi Bicarbonato di Sodio (NaHCO₃) / Idrossido di Calcio nel mash oppure aggiungi i malti tostati scuri solo durante il Mash-Out.",
                "SCI-09", fonti_map
            ))

    if not ricetta.profilo_acqua:
        items.append(_make_item(
            "spunto", "Acqua & pH",
            "Profilo chimico acqua non impostato",
            "Senza profilo acqua non è calibrato il rapporto Solfati/Cloruri né il calcio minimo (≥50 ppm) per la flocculazione e limpidezza.",
            "Assegna un profilo acqua alla ricetta e assicurati di declorare sempre l'acqua di rete (carbone attivo o 0.5g/100L metabisolfito K) contro i clorofenoli.",
            "SCI-06", fonti_map
        ))

    # Check 6: Alta Densità (OG >= 1.065) -> Pitch Rate & Alcoli Superiori
    if og >= 1.065:
        pitch = stats.get("pitch_rate") or {}
        cell = pitch.get("cellule_miliardi") or round(0.75 * vol * ((og - 1.0) * 250))
        items.append(_make_item(
            "spunto", "Fermentazione",
            f"Birra ad Alta Densità (OG {og:.3f}): attenzione a Pitch Rate e Temperatura",
            f"Con OG ≥ 1.065 lo stress osmotico del lievito aumenta il rischio di fermentazione bloccata e alcoli superiori/fusel (calore alcolico).",
            f"Inocula almeno {cell} miliardi di cellule vitali (starter o doppia bustina), ossigena a 10–12 ppm O₂ puro, aggiungi nutriente con Zinco e mantieni la T° ≤ 19°C nelle prime 72h.",
            "SCI-15", fonti_map
        ))

    # Check 7: Tenuta Schiuma & Protein Rest
    if abv >= 7.5 and not has_foam_malt:
        items.append(_make_item(
            "spunto", "Stabilità & Schiuma",
            f"Tenuta schiuma su alta gradazione ({abv:.1f}% ABV)",
            "L'etanolo sopra il 7.5% abbatte la tensione superficiale e destabilizza la corona di schiuma.",
            "Valuta l'inserimento del 3–5% di malto CaraPils/Dextrin o frumento (Wheat) per rafforzare le proteine schiumogene LTP1.",
            "SCI-12", fonti_map
        ))

    if ricetta.profilo_mash and ricetta.profilo_mash.steps_json:
        try:
            steps = json.loads(ricetta.profilo_mash.steps_json)
            for st in steps if isinstance(steps, list) else []:
                t_st = float(st.get("temp_gradi") or st.get("temp") or 0)
                d_st = float(st.get("durata_min") or st.get("durata") or 0)
                if 48 <= t_st <= 55 and d_st >= 15 and tot_grani_kg > 0 and (viscous_kg / tot_grani_kg) < 0.25:
                    items.append(_make_item(
                        "spunto", "Stabilità & Schiuma",
                        f"Protein Rest prolungato ({t_st:.0f}°C × {d_st:.0f}m) su malti ben modificati",
                        "Sui malti moderni ben modificati una sosta proteica a 50–55°C degrada i polipeptidi responsabili di corpo e schiuma.",
                        "Riduci la durata a ≤ 10 min o passa direttamente alla saccarificazione (65–68°C) se non usi grandi quote di cereali non maltati.",
                        "SCI-12", fonti_map
                    ))
                    break
        except Exception:
            pass

    # Check 8: Conformità Stile BJCP (se stile collegato)
    stile = ricetta.stile
    if stile and og > 1.0:
        out_msgs = []
        if stile.og_min and og < stile.og_min - 0.002:
            out_msgs.append(f"OG {og:.3f} sotto minimo stile ({stile.og_min:.3f})")
        elif stile.og_max and og > stile.og_max + 0.002:
            out_msgs.append(f"OG {og:.3f} sopra massimo stile ({stile.og_max:.3f})")

        if stile.ibu_min is not None and ibu < stile.ibu_min - 2:
            out_msgs.append(f"IBU {ibu:.0f} sotto minimo stile ({stile.ibu_min:.0f})")
        elif stile.ibu_max is not None and ibu > stile.ibu_max + 3:
            out_msgs.append(f"IBU {ibu:.0f} sopra massimo stile ({stile.ibu_max:.0f})")

        if stile.abv_min is not None and abv < stile.abv_min - 0.3:
            out_msgs.append(f"ABV {abv:.1f}% sotto minimo stile ({stile.abv_min:.1f}%)")
        elif stile.abv_max is not None and abv > stile.abv_max + 0.3:
            out_msgs.append(f"ABV {abv:.1f}% sopra massimo stile ({stile.abv_max:.1f}%)")

        if stile.ebc_min is not None and ebc < stile.ebc_min - 2:
            out_msgs.append(f"Colore {ebc:.0f} EBC più chiaro dello stile ({stile.ebc_min:.0f}–{stile.ebc_max or '?'} EBC)")
        elif stile.ebc_max is not None and ebc > stile.ebc_max + 3:
            out_msgs.append(f"Colore {ebc:.0f} EBC più scuro dello stile ({stile.ebc_min or '?'}–{stile.ebc_max:.0f} EBC)")

        if out_msgs:
            items.append(_make_item(
                "avviso", "Stile BJCP",
                f"Parametri fuori range per lo stile '{stile.nome}'",
                " · ".join(out_msgs) + ".",
                "Ricalibra quantità malti base/speciali o gittate di luppolo in bollitura per rientrare nei limiti BJCP dello stile scelto.",
                None, fonti_map
            ))

    # Check 9: Bilanciamento estremo BU/GU
    if bu_gu > 1.25 and ibu > 55:
        items.append(_make_item(
            "spunto", "Luppolatura",
            f"Rapporto Amaro/Densità molto spinto (BU/GU = {bu_gu:.2f})",
            f"Con {ibu:.0f} IBU su OG {og:.3f} l'amaro potrebbe risultare tagliente/astringente.",
            "Sposta parte dei luppoli da 60 min a Whirlpool (80–85°C) e assicurati che il pH di sparge non superi 5.8.",
            "SCI-10", fonti_map
        ))

    # Check 10: Efficienza teorica irrealistica
    if eff > 85.0:
        items.append(_make_item(
            "spunto", "Impianto",
            f"Efficienza impostata molto ottimistica ({eff:.0f}%)",
            "Su impianti artigianali/All-in-One l'efficienza media reale si attesta tra 68% e 78%.",
            "Verifica l'efficienza media delle tue cotte reali per evitare di ritrovarti sistematicamente sotto target di OG.",
            "SCI-08", fonti_map
        ))

    n_crit = sum(1 for x in items if x["livello"] == "critico")
    n_avv = sum(1 for x in items if x["livello"] == "avviso")
    n_spu = sum(1 for x in items if x["livello"] == "spunto")
    score = _calcola_score(items)

    return {
        "tipo": "ricetta",
        "id": ricetta.id,
        "codice": ricetta.codice or f"RIC-{ricetta.id:03d}",
        "nome": ricetta.nome,
        "stile": ricetta.stile.nome if ricetta.stile else "Stile non impostato",
        "score": score,
        "stato_salute": "ottimo" if score >= 85 else ("attenzione" if score >= 65 else "critico"),
        "n_critici": n_crit,
        "n_avvisi": n_avv,
        "n_spunti": n_spu,
        "rilievi": items,
        "metriche": {
            "og": round(og, 3) if og > 1.0 else None,
            "fg": round(fg, 3) if fg > 1.0 else None,
            "abv": round(abv, 1),
            "ibu": round(ibu, 1),
            "ebc": round(ebc, 1),
            "bu_gu": bu_gu,
            "dry_hop_g_l": dry_hop_g_l,
            "ph_stimato": ph_stimato,
            "grist_kg": round(tot_grani_kg, 2),
            "efficienza": eff,
            "volume": vol,
        },
    }


# ── 2. ANALIZZATORE COTTE EFFETTUATE & IN CORSO ───────────────────────────────

# Dizionario di text-mining sensoriale su note cotta e schede degustazione
SENSORIAL_PATTERNS = [
    (["burro", "popcorn", "diacetil", "mou", "butterscotch", "oleos"], "SCI-01", "Segnalato possibile Diacetile nelle note/degustazioni"),
    (["hop creep", "riferment", "ri-ferment"], "SCI-02", "Segnalato possibile Hop Creep nelle note"),
    (["bloccata", "ferma", "non scende", "stallo"], "SCI-03", "Segnalato rallentamento/blocco fermentazione nelle note"),
    (["cartone", "ossidat", "sherry", "marrone", "scurit", "stantio"], "SCI-04", "Segnalati sintomi di Ossidazione nelle note/degustazioni"),
    (["mais", "cavolo", "verdure bollite", "dms", "asparag"], "SCI-05", "Segnalato possibile DMS nelle note/degustazioni"),
    (["cerotto", "medicinal", "plastica", "clorofenol", "disinfett", "farmacia"], "SCI-06", "Segnalati possibili Clorofenoli nelle note/degustazioni"),
    (["mela verde", "sidro", "acetaldeid", "vernice"], "SCI-07", "Segnalata possibile Acetaldeide nelle note/degustazioni"),
    (["astring", "tannin", "allappant", "ruvid", "bocca asciutta"], "SCI-10", "Segnalata Astringenza / Tannini nelle note/degustazioni"),
    (["velata", "torbid", "chill haze", "opalesc"], "SCI-11", "Segnalata Torbidità / Chill Haze nelle note/degustazioni"),
    (["poca schiuma", "senza schiuma", "schiuma scarsa", "svanisce"], "SCI-12", "Segnalata scarsa tenuta di schiuma nelle note/degustazioni"),
    (["gushing", "esplos", "fontana", "diastatic"], "SCI-13", "Segnalato Gushing / Sovra-carbonatazione anomala"),
    (["aceto", "yogurt", "acido", "infezion", "pellicola", "contamin"], "SCI-14", "Segnalata sospetta Contaminazione Batterica nelle note"),
    (["solvente", "acetone", "fusel", "alcol caldo", "bruciant"], "SCI-15", "Segnalati Alcoli Superiori / Solvente nelle note/degustazioni"),
    (["zolfo", "uova marce", "h2s", "fiammif"], "SCI-16", "Segnalati Composti Solforati (H₂S) nelle note/degustazioni"),
    (["stuck", "blocco sparge", "letto bloccato", "intasat"], "SCI-17", "Segnalato blocco letto filtrante in sala cotta"),
    (["puzzola", "skunky", "colpo di luce", "luce"], "SCI-18", "Segnalato difetto da luce UV (3-MBT / Skunky)"),
]


def analizza_cotta(cotta: Cotta, fonti_map: Optional[Dict[str, Dict]] = None) -> Dict:
    """Analizza una cotta (misure reali, curva log, efficienza, temperature, degustazioni e note)."""
    items: List[Dict] = []
    ricetta = cotta.ricetta
    stats_tgt = {}
    if ricetta:
        try:
            stats_tgt = calcola_stats(ricetta, ricetta.ingredienti)
        except Exception:
            stats_tgt = {}

    og_tgt = float(stats_tgt.get("og") or 0.0) if stats_tgt.get("og") not in (None, "—") else 0.0
    fg_tgt = float(stats_tgt.get("fg") or 0.0) if stats_tgt.get("fg") not in (None, "—") else 0.0
    eff_tgt = float(ricetta.efficienza or 75.0) if ricetta else 75.0
    vol_tgt = float(ricetta.volume_target_litri or 20.0) if ricetta else 20.0
    stile_nome = (ricetta.stile.nome.lower() if (ricetta and ricetta.stile and ricetta.stile.nome) else "")
    is_lager = any(k in stile_nome for k in ("lager", "pils", "helles", "bock", "märzen", "marzen", "dunkel", "schwarz", "vienna"))
    is_saison = any(k in stile_nome for k in ("saison", "farmhouse", "brut", "lambic", "gueuze", "sour"))

    # Estrai serie temporali SG e °C dal diario
    misure_sg = sorted(
        [(e.timestamp or "", float(e.valore)) for e in (cotta.log or [])
         if e.valore is not None and (e.unita == "SG" or (e.tipo in ("densita", "misura") and e.unita != "°C" and 0.990 <= float(e.valore) <= 1.200))],
        key=lambda x: x[0]
    )
    misure_temp = sorted(
        [(e.timestamp or "", float(e.valore)) for e in (cotta.log or [])
         if e.valore is not None and (e.unita == "°C" or e.tipo in ("temperatura", "temp"))],
        key=lambda x: x[0]
    )

    og_reale = cotta.og_reale
    fg_cur = cotta.fg_reale or (misure_sg[-1][1] if misure_sg else None)
    att_app = None
    if og_reale and fg_cur and og_reale > 1.0:
        att_app = round(((og_reale - fg_cur) / (og_reale - 1.0)) * 100.0, 1)

    # 1. Efficienza reale vs target
    eff_reale = cotta.efficienza_reale
    if eff_reale is not None:
        if eff_reale < 62.0 or (eff_tgt - eff_reale) >= 8.0:
            items.append(_make_item(
                "critico" if eff_reale < 58.0 else "avviso",
                "Ammostamento",
                f"Efficienza reale bassa: {eff_reale:.1f}% (Target {eff_tgt:.0f}%)",
                f"Scarto di -{eff_tgt - eff_reale:.1f} punti percentuali rispetto al target ricetta.",
                "Controlla gap rulli mulino (1.1–1.2 mm), verifica il pH del mash (5.2–5.4 a 20°C), mescola bene al mash-in contro i grumi e rallenta il flusso di sparge.",
                "SCI-08", fonti_map
            ))
        elif (eff_reale - eff_tgt) >= 8.0 and eff_reale <= 95.0:
            items.append(_make_item(
                "spunto", "Impianto",
                f"Efficienza superiore al target: {eff_reale:.1f}% vs {eff_tgt:.0f}%",
                "Il tuo impianto ha estratto più zuccheri del previsto.",
                "Aggiorna l'efficienza nel tuo Profilo Impianto (/impianto) per ottenere OG più precise e ridurre gli sprechi di malto nelle prossime cotte.",
                "SCI-08", fonti_map
            ))

    # 2. Scostamento OG Reale vs Target
    if og_reale and og_tgt > 1.0:
        diff_og = round((og_reale - og_tgt) * 1000, 1)
        if diff_og <= -6.0:
            items.append(_make_item(
                "avviso", "Sala Cotta",
                f"OG Reale sotto target: {og_reale:.3f} vs {og_tgt:.3f} ({diff_og:+.0f} punti)",
                "Mosto più diluito del previsto a fine bollitura.",
                "Nelle prossime cotte verifica la densità Pre-Boil con lo strumento 'Correzione Densità' per prolungare l'evaporazione o integrare DME prima della fine bollitura.",
                "SCI-08", fonti_map
            ))
        elif diff_og >= 7.0:
            items.append(_make_item(
                "spunto", "Sala Cotta",
                f"OG Reale sopra target: {og_reale:.3f} vs {og_tgt:.3f} (+{diff_og:.0f} punti)",
                "Mosto più concentrato del previsto (probabile boil-off maggiore o efficienza più alta).",
                "Calibra il tasso di evaporazione oraria (L/h) nel Profilo Impianto o diluisci con acqua bollita e raffreddata prima dell'inoculo.",
                "SCI-08", fonti_map
            ))

    # 3. pH Mash misurato
    if cotta.ph_mash is not None:
        if cotta.ph_mash > 5.55:
            items.append(_make_item(
                "critico" if cotta.ph_mash >= 5.75 else "avviso",
                "Acqua & pH",
                f"pH Mash misurato alto: {cotta.ph_mash:.2f} (ideale 5.20–5.50)",
                "pH elevato compromette l'estrazione enzimatica e facilita il rilascio di tannini/polifenoli astringenti dalle glumelle.",
                "Aumenta la dose di Acido Lattico 80% nel mash e pre-acidifica l'acqua di sparge a pH 5.4–5.6 nella prossima cotta.",
                "SCI-09", fonti_map
            ))
        elif cotta.ph_mash < 5.10:
            items.append(_make_item(
                "avviso", "Acqua & pH",
                f"pH Mash misurato troppo basso: {cotta.ph_mash:.2f} (ideale 5.20–5.50)",
                "Eccessiva acidità in ammostamento può produrre birra dal corpo sottile e acidità sgraziata.",
                "Riduci l'acido aggiunto o tampona il mash con bicarbonato di sodio / aggiunta tardiva dei malti tostati.",
                "SCI-09", fonti_map
            ))

    # 4. Temperatura Mash
    if cotta.temp_mash_gradi is not None:
        if cotta.temp_mash_gradi > 70.0:
            items.append(_make_item(
                "avviso", "Ammostamento",
                f"Temperatura di Mash molto alta ({cotta.temp_mash_gradi:.1f}°C)",
                "Sopra i 70°C la β-amilasi si denatura rapidamente generando un mosto ricco di destrine non fermentabili (FG alta).",
                "Verifica la taratura della sonda temperatura e mantieni la saccarificazione tra 64°C e 68°C secondo lo stile.",
                "SCI-03", fonti_map
            ))

    # 5. Boil-Off / Evaporazione reale (rischio DMS se troppo debole)
    if cotta.volume_pre_bollitura and cotta.volume_post_bollitura and cotta.volume_pre_bollitura > cotta.volume_post_bollitura:
        dur_h = max(0.5, (cotta.durata_bollitura_min or 60) / 60.0)
        evap_l_h = (cotta.volume_pre_bollitura - cotta.volume_post_bollitura) / dur_h
        evap_pct_h = (evap_l_h / cotta.volume_pre_bollitura) * 100.0
        if evap_pct_h < 4.5:
            items.append(_make_item(
                "avviso", "Sala Cotta",
                f"Evaporazione in bollitura debole ({evap_l_h:.1f} L/h · {evap_pct_h:.1f}%/h)",
                "Un tasso di boil-off inferiore al 5%/ora può essere insufficiente per far evaporare il DMS e formare un buon hot-break.",
                "Aumenta la potenza di bollitura e mantieni la caldaia scoperta (target 6–10%/ora).",
                "SCI-05", fonti_map
            ))
        elif evap_pct_h > 16.0:
            items.append(_make_item(
                "spunto", "Sala Cotta",
                f"Evaporazione in bollitura molto elevata ({evap_l_h:.1f} L/h · {evap_pct_h:.1f}%/h)",
                "Un boil-off eccessivo causa spreco energetico, scurimento (reazioni di Maillard) e volumi finali ridotti.",
                "Riduci leggermente la potenza dopo il raggiungimento del bollore e aggiorna il Boil-Off nel Profilo Impianto.",
                None, fonti_map
            ))

    # 6. Fermentazione Bloccata / Bassa Attenuazione & Curva Piatta
    if att_app is not None and cotta.stato not in ("pianificata", "brewday"):
        if cotta.fg_reale and (att_app < 62.0 or (fg_tgt > 1.0 and (cotta.fg_reale - fg_tgt) >= 0.006)):
            items.append(_make_item(
                "critico", "Fermentazione",
                f"Attenuazione bassa / Possibile Fermentazione Bloccata (FG {cotta.fg_reale:.3f} · Att. {att_app:.1f}%)",
                f"La FG misurata ({cotta.fg_reale:.3f}) è sensibilmente più alta del target ({fg_tgt:.3f if fg_tgt else 'N/D'}).",
                "Se hai usato un rifrattometro, verifica la correzione alcolica! Altrimenti esegui un Forced Fermentation Test, alza la T° di +2°C e risospendi delicatamente il lievito con CO₂ (mai aria).",
                "SCI-03", fonti_map
            ))
        elif len(misure_sg) >= 2 and cotta.stato in ("fermentazione", "secondaria") and fg_tgt > 1.0:
            last_sg = misure_sg[-1][1]
            prev_sg = misure_sg[-2][1]
            if abs(last_sg - prev_sg) <= 0.001 and (last_sg - fg_tgt) >= 0.006:
                items.append(_make_item(
                    "critico", "Fermentazione",
                    f"Stallo Fermentativo rilevato dal Diario ({prev_sg:.3f} → {last_sg:.3f} SG)",
                    f"Le ultime due letture sono bloccate a {last_sg:.3f} SG, ben sopra la FG target ({fg_tgt:.3f}).",
                    "Alza la temperatura di 2–3°C, esegui Forced Fermentation Test e, se il mosto è fermentabile, inocula uno starter attivo (Kräusen).",
                    "SCI-03", fonti_map
                ))

        # 7. Sovra-attenuazione anomala (Hop Creep / Diastaticus / Infezione)
        if not is_saison and ((att_app > 88.0) or (fg_cur and fg_cur <= 1.003) or (fg_tgt > 1.0 and fg_cur and (fg_tgt - fg_cur) >= 0.006)):
            items.append(_make_item(
                "critico", "Microbiologia",
                f"Sovra-attenuazione anomala: FG {fg_cur:.3f} (Attenuazione {att_app:.1f}%)",
                f"Densità scesa ben sotto il target ({fg_tgt:.3f if fg_tgt else '—'}): tipico segnale di Hop Creep post-dry hop, contaminazione da lieviti Diastaticus (STA1+) o batteri.",
                "NON imbottigliare finché la FG non è identica per 72h, verifica assenza di diacetile (Test VDK) e acidità anomala; stocca le bottiglie al freddo (<4°C) per prevenire gushing.",
                "SCI-13", fonti_map
            ))

    # 8. Temperature di Fermentazione & Sbalzi Termici
    temps_all = [t for _, t in misure_temp]
    if cotta.temp_fermentazione is not None:
        temps_all.append(float(cotta.temp_fermentazione))
    if temps_all:
        max_t = max(temps_all)
        min_t = min(temps_all)
        soglia_max = 14.5 if is_lager else 23.5
        if max_t > soglia_max:
            items.append(_make_item(
                "avviso", "Fermentazione",
                f"Temperatura fermentazione elevata ({max_t:.1f}°C > {soglia_max:.1f}°C)",
                f"Picco termico rilevato oltre la finestra consigliata ({'Lager' if is_lager else 'Ale'}): rischio alcoli superiori (fusel/solvente) ed esteri fuori stile.",
                "Raffredda il fermentatore con sonda nel pozzetto interno soprattutto nelle prime 72 ore esotermiche.",
                "SCI-15", fonti_map
            ))
        if len(misure_temp) >= 2 and (max_t - min_t) >= 5.0 and cotta.stato in ("fermentazione", "secondaria"):
            items.append(_make_item(
                "avviso", "Fermentazione",
                f"Sbalzo termico rilevato in fermentazione ({min_t:.1f}°C ↔ {max_t:.1f}°C)",
                f"Oscillazione di {max_t - min_t:.1f}°C registrata nel diario: stressa il lievito favorendo blocco anticipato o produzione di H₂S.",
                "Stabilizza la regolazione termica (isteresi ±0.5°C) e programma rampe graduali di max 1–2°C/giorno.",
                "SCI-16", fonti_map
            ))

    # 9. Promemoria attivo Diacetil Rest in fase di chiusura fermentazione
    if cotta.stato in ("fermentazione", "secondaria") and att_app is not None and 68.0 <= att_app <= 92.0:
        items.append(_make_item(
            "spunto", "Fermentazione",
            f"Finestra ideale per Diacetil Rest (Attenuazione attuale {att_app:.1f}%)",
            "La fermentazione ha superato il 70%: è il momento ottimale per riassorbire α-acetolattato e diacetile prima del Cold Crash.",
            "Alza la temperatura di +2/+3°C per 48h ed esegui il Test Forzato VDK (60°C × 20 min) prima di raffreddare.",
            "SCI-01", fonti_map
        ))

    # 10. Analisi Degustazioni Unionbirrai & Text-Mining difetti nelle note
    degustazioni = list(cotta.degustazioni or [])
    if degustazioni:
        schiume = [d.schiuma for d in degustazioni if d.schiuma is not None]
        limpidezze = [d.limpidezza for d in degustazioni if d.limpidezza is not None]
        voti = [d.voto for d in degustazioni if d.voto is not None]
        if schiume and (sum(schiume) / len(schiume)) <= 2.5:
            items.append(_make_item(
                "avviso", "Degustazione",
                f"Punteggio Schiuma basso in degustazione ({sum(schiume)/len(schiume):.1f}/5)",
                "Le schede di degustazione evidenziano schiuma debole o poco persistente.",
                "Controlla la carbonatazione, limita il trub grasso in fermentatore, evita Protein Rest lunghi e inserisci 3–5% di CaraPils o malto frumento.",
                "SCI-12", fonti_map
            ))
        if limpidezze and (sum(limpidezze) / len(limpidezze)) <= 2.5 and "neipa" not in stile_nome and "weiss" not in stile_nome and "wit" not in stile_nome:
            items.append(_make_item(
                "spunto", "Degustazione",
                f"Punteggio Limpidezza basso ({sum(limpidezze)/len(limpidezze):.1f}/5)",
                "Possibile torbidità a freddo (chill haze) o sedimentazione incompleta.",
                "Usa Whirlfloc a -15 min in bollitura, raffredda rapidamente (cold break) ed esegui un Cold Crash a 0–1°C per 4–7 giorni.",
                "SCI-11", fonti_map
            ))
        if voti and (sum(voti) / len(voti)) < 28.0:
            items.append(_make_item(
                "avviso", "Degustazione",
                f"Valutazione sensoriale media sotto soglia ({sum(voti)/len(voti):.1f}/50)",
                "Il punteggio medio delle degustazioni indica margini di miglioramento sul profilo organolettico.",
                "Rivedi note di degustazione, curva fermentativa e ossigenazione post-fermentazione prima della prossima replica.",
                "SCI-04", fonti_map
            ))

    # Text mining sulle note cotta + note/difetti degustazioni Unionbirrai
    all_notes = " ".join(filter(None, [
        cotta.note, cotta.note_ferm, cotta.note_cond, cotta.note_imbott,
        *[d.note for d in degustazioni if d.note],
        *[" ".join(d.ubt.get("difetti") or []) for d in degustazioni if d.ubt.get("difetti")],
        *[d.ubt.get("retrolfatto") for d in degustazioni if d.ubt.get("retrolfatto")],
        *[e.note for e in (cotta.log or []) if e.note],
    ])).lower()

    seen_sci = {it["sci_codice"] for it in items if it.get("sci_codice")}
    if all_notes:
        for keywords, sci_code, title in SENSORIAL_PATTERNS:
            if sci_code in seen_sci:
                continue
            matched = [kw for kw in keywords if kw in all_notes]
            if matched:
                seen_sci.add(sci_code)
                f_info = (fonti_map or {}).get(sci_code) or {}
                items.append(_make_item(
                    "avviso", "Note & Sensoriale",
                    title,
                    f"Parole chiave rilevate nelle note/degustazioni della cotta: '{', '.join(matched)}'.",
                    f"Consulta la scheda scientifica {sci_code} ({f_info.get('problema', '')}) per il protocollo di intervento e prevenzione.",
                    sci_code, fonti_map
                ))

    # 11. Completezza registrazione misure (spunto qualità dati)
    if cotta.stato not in ("pianificata",) and not og_reale:
        items.append(_make_item(
            "spunto", "Tracciabilità Dati",
            "OG Reale non ancora registrata",
            "Senza OG Reale non è possibile calcolare l'efficienza effettiva dell'impianto né l'ABV reale.",
            "Inserisci OG Reale e Volume Post-Bollitura nella tab Brew Day della cotta.",
            "SCI-08", fonti_map
        ))

    n_crit = sum(1 for x in items if x["livello"] == "critico")
    n_avv = sum(1 for x in items if x["livello"] == "avviso")
    n_spu = sum(1 for x in items if x["livello"] == "spunto")
    score = _calcola_score(items)

    return {
        "tipo": "cotta",
        "id": cotta.id,
        "codice": cotta.codice or f"COT-{cotta.id:03d}",
        "nome": cotta.nome,
        "stato": cotta.stato,
        "data_brew": cotta.data_brew or "—",
        "ricetta_nome": ricetta.nome if ricetta else "Cotta libera",
        "ricetta_id": ricetta.id if ricetta else None,
        "score": score,
        "stato_salute": "ottimo" if score >= 85 else ("attenzione" if score >= 65 else "critico"),
        "n_critici": n_crit,
        "n_avvisi": n_avv,
        "n_spunti": n_spu,
        "rilievi": items,
        "metriche": {
            "og_reale": og_reale,
            "og_target": round(og_tgt, 3) if og_tgt > 1.0 else None,
            "fg_reale": fg_cur,
            "fg_target": round(fg_tgt, 3) if fg_tgt > 1.0 else None,
            "attenuazione": att_app,
            "efficienza_reale": eff_reale,
            "efficienza_target": eff_tgt,
            "ph_mash": cotta.ph_mash,
            "temp_ferm": cotta.temp_fermentazione,
            "n_log": len(cotta.log or []),
            "n_deg": len(degustazioni),
        },
    }


# ── 3. ANALISI GLOBALE BIRRIFICIO (TREND CROSS-COTTA & OVERVIEW) ──────────────

def analizza_birrificio(db: Session) -> Dict:
    """Analizza tutte le ricette e le cotte del birrificio e genera spunti trasversali."""
    fonti_map = _carica_fonti_map(db)

    cotte_db = db.query(Cotta).order_by(Cotta.id.desc()).all()
    ricette_db = db.query(Ricetta).order_by(Ricetta.id.desc()).all()

    report_cotte = [analizza_cotta(c, fonti_map) for c in cotte_db]
    report_ricette = [analizza_ricetta(r, fonti_map) for r in ricette_db]

    # Calcolo trend trasversali sulle cotte reali
    spunti_birrificio: List[Dict] = []

    eff_reali = [r["metriche"]["efficienza_reale"] for r in report_cotte if r["metriche"]["efficienza_reale"]]
    eff_targets = [r["metriche"]["efficienza_target"] for r in report_cotte if r["metriche"]["efficienza_reale"]]
    media_eff_reale = round(sum(eff_reali) / len(eff_reali), 1) if eff_reali else None
    media_eff_target = round(sum(eff_targets) / len(eff_targets), 1) if eff_targets else None

    if media_eff_reale is not None and media_eff_target is not None and abs(media_eff_reale - media_eff_target) >= 4.0:
        segno = "sotto" if media_eff_reale < media_eff_target else "sopra"
        spunti_birrificio.append(_make_item(
            "avviso" if media_eff_reale < media_eff_target else "spunto",
            "Calibrazione Impianto",
            f"Deriva sistematica Efficienza: media reale {media_eff_reale}% vs target {media_eff_target}%",
            f"Su {len(eff_reali)} cotte con efficienza misurata, l'impianto lavora mediamente {abs(media_eff_reale - media_eff_target):.1f} punti {segno} il target delle ricette.",
            f"Imposta l'efficienza del tuo Profilo Impianto (/impianto) a {media_eff_reale:.0f}% così tutte le prossime ricette centreranno la OG target al primo colpo.",
            "SCI-08", fonti_map
        ))

    # Frequenza codici scientifici ricorrenti
    sci_counts: Dict[str, int] = {}
    for rep in report_cotte + report_ricette:
        for it in rep["rilievi"]:
            sc = it.get("sci_codice")
            if sc and it["livello"] in ("critico", "avviso"):
                sci_counts[sc] = sci_counts.get(sc, 0) + 1

    top_ricorrenti = sorted(sci_counts.items(), key=lambda x: x[1], reverse=True)[:3]
    for sc, cnt in top_ricorrenti:
        if cnt >= 2:
            f_info = fonti_map.get(sc) or {}
            spunti_birrificio.append(_make_item(
                "avviso", "Trend Ricorrente",
                f"Tema ricorrente ({cnt} occorrenze): {f_info.get('problema', sc)}",
                f"Questo fattore di rischio compare in {cnt} ricette/cotte del tuo birrificio.",
                f"Integra i parametri soglia ({f_info.get('parametri_soglia', 'vedi scheda')}) direttamente nelle tue Procedure Operative (/procedure).",
                sc, fonti_map
            ))

    # KPI globali
    tot_critici = sum(r["n_critici"] for r in report_cotte) + sum(r["n_critici"] for r in report_ricette)
    tot_avvisi = sum(r["n_avvisi"] for r in report_cotte) + sum(r["n_avvisi"] for r in report_ricette)
    tot_spunti = sum(r["n_spunti"] for r in report_cotte) + sum(r["n_spunti"] for r in report_ricette)

    all_scores = [r["score"] for r in report_cotte] + [r["score"] for r in report_ricette]
    health_score = round(sum(all_scores) / len(all_scores)) if all_scores else 100

    # Ordina prima i casi con problemi più gravi
    report_cotte.sort(key=lambda x: (x["score"], -x["n_critici"], -x["n_avvisi"]))
    report_ricette.sort(key=lambda x: (x["score"], -x["n_critici"], -x["n_avvisi"]))

    return {
        "health_score": health_score,
        "n_cotte": len(report_cotte),
        "n_ricette": len(report_ricette),
        "tot_critici": tot_critici,
        "tot_avvisi": tot_avvisi,
        "tot_spunti": tot_spunti,
        "media_eff_reale": media_eff_reale,
        "media_eff_target": media_eff_target,
        "spunti_birrificio": spunti_birrificio,
        "report_cotte": report_cotte,
        "report_ricette": report_ricette,
    }
