import math
import json


def _to_kg(quantita, unita):
    conversioni = {"kg": 1.0, "g": 0.001, "lb": 0.453592, "oz": 0.0283495}
    return float(quantita or 0.0) * conversioni.get((unita or "kg").lower(), 1.0)


def _to_g(quantita, unita):
    return _to_kg(quantita, unita) * 1000.0


def plato_from_sg(sg: float) -> float:
    """Converte densità specifica (SG) in Gradi Plato (°P) tramite equazione polinomiale ASBC / Lincoln."""
    if sg <= 1.0:
        return 0.0
    return (-1.0 * 616.868) + (1111.14 * sg) - (630.272 * (sg**2)) + (135.997 * (sg**3))


def _get_val(obj, key, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def calcola_stats(ricetta, ingredienti=None, efficienza_param=None):
    """
    Calcola statistiche birrarie complete allineate agli standard e algoritmi di Brewfather.
    Supporta signature flessibile:
      - calcola_stats(ricetta, ingredienti)
      - calcola_stats(ricetta) dove ricetta contiene "ingredienti"
      - calcola_stats(ingredienti, volume, efficienza)
    """
    if isinstance(ricetta, (list, tuple)) and not hasattr(ricetta, "volume_target_litri") and not (isinstance(ricetta, dict) and "volume_target_litri" in ricetta):
        actual_ingredienti = ricetta
        actual_volume = ingredienti
        actual_eff = efficienza_param
        ricetta_obj = None
    else:
        actual_ingredienti = ingredienti if ingredienti is not None else (_get_val(ricetta, "ingredienti") or [])
        actual_volume = _get_val(ricetta, "volume_target_litri")
        actual_eff = _get_val(ricetta, "efficienza")
        ricetta_obj = ricetta

    try:
        vol = float(actual_volume) if actual_volume is not None and float(actual_volume) > 0 else 20.0
    except (ValueError, TypeError):
        vol = 20.0

    try:
        eff_raw = float(actual_eff) if actual_eff is not None and float(actual_eff) > 0 else 75.0
    except (ValueError, TypeError):
        eff_raw = 75.0
    eff = eff_raw / 100.0

    volume = vol
    efficienza = eff

    gu_mashed = 0.0
    gu_unmashed = 0.0
    gu_unfermentable = 0.0
    mcu = 0.0
    grist_totale_kg = 0.0
    attenuazione_lievito = None
    hop_entries = []

    # 1. Analisi ingredienti (Fermentabili, Luppoli, Lieviti)
    for i in actual_ingredienti:
        try:
            categoria = (getattr(i, "categoria", None) or (i.get("categoria") if isinstance(i, dict) else "") or "").lower()
            quantita = getattr(i, "quantita", None) or (i.get("quantita") if isinstance(i, dict) else 0.0) or 0.0
            unita = getattr(i, "unita", None) or (i.get("unita") if isinstance(i, dict) else "kg") or "kg"
            nome = str(getattr(i, "nome", None) or (i.get("nome") if isinstance(i, dict) else "") or "").strip()
            nome_lower = nome.lower()

            if categoria == "grain":
                q_kg = _to_kg(float(quantita), unita)
                ftype = str(getattr(i, "fermentable_type", None) or (i.get("fermentable_type") if isinstance(i, dict) else "") or "").strip()
                ftype_lower = ftype.lower()

                # Controllo se è uno zucchero/estratto che non subisce perdite di ammostamento (efficienza 100%)
                is_sugar_or_extract = (
                    ftype_lower in ("sugar", "dry extract", "liquid extract", "extract")
                    or any(k in nome_lower for k in ("sugar", "zucchero", "candi", "miele", "honey", "dextrose", "destrosio", "dme", "lme", "sciroppo", "syrup", "estratto"))
                )

                # Controllo se è non fermentabile (es. Lattosio, Maltodestrina)
                is_unfermentable = any(k in nome_lower for k in ("lactose", "lattosio", "maltodextrin", "maltodestrina"))

                # Resa potenziale (Yield % su base fine dry basis, standard saccarosio = 100% = 46.21 PPG = 383.9 PKE)
                yield_raw = getattr(i, "yield_percent", None) or (i.get("yield_percent") if isinstance(i, dict) else 0.0) or 0.0
                try:
                    y = float(yield_raw) / 100.0 if float(yield_raw) > 0 else (1.0 if is_sugar_or_extract else 0.78)
                except (ValueError, TypeError):
                    y = 1.0 if is_sugar_or_extract else 0.78

                color_raw = getattr(i, "color_srm", None) or (i.get("color_srm") if isinstance(i, dict) else 0.0) or 0.0
                try:
                    color = max(0.0, float(color_raw))
                except (ValueError, TypeError):
                    color = 2.0

                # Calcolo punti gravità (GU)
                if volume > 0 and q_kg > 0:
                    if is_sugar_or_extract:
                        pts = q_kg * y * 1.0 * 383.9 / volume
                        gu_unmashed += pts
                    else:
                        pts = q_kg * y * efficienza * 383.9 / volume
                        gu_mashed += pts
                        grist_totale_kg += q_kg

                    if is_unfermentable:
                        gu_unfermentable += pts

                # Calcolo colore Morey MCU
                q_lb = q_kg * 2.20462
                v_gal = volume / 3.78541
                if v_gal > 0 and color > 0:
                    mcu += (color * q_lb) / v_gal

            elif categoria == "hop":
                q_g = _to_g(float(quantita), unita)
                alpha_raw = getattr(i, "alpha_acid", None) or (i.get("alpha_acid") if isinstance(i, dict) else None)
                alpha = (float(alpha_raw) / 100.0) if alpha_raw else 0.05
                t_raw = getattr(i, "time_min", None) or (i.get("time_min") if isinstance(i, dict) else 0) or 0
                t = float(t_raw) if t_raw is not None else 0.0
                use = str(getattr(i, "hop_use", None) or (i.get("hop_use") if isinstance(i, dict) else "Boil") or "Boil").strip()
                form = str(getattr(i, "hop_form", None) or (i.get("hop_form") if isinstance(i, dict) else "Pellet") or "Pellet").strip()
                hop_id = getattr(i, "id", None) or (i.get("id") if isinstance(i, dict) else None)
                hop_entries.append({
                    "id": hop_id,
                    "q_g": q_g,
                    "alpha": alpha,
                    "time_min": t,
                    "use": use,
                    "form": form,
                })

            elif categoria == "yeast":
                att_raw = getattr(i, "attenuation", None) or (i.get("attenuation") if isinstance(i, dict) else None)
                if att_raw:
                    try:
                        attenuazione_lievito = float(att_raw) / 100.0
                    except (ValueError, TypeError):
                        pass
        except Exception:
            continue

    total_gu = gu_mashed + gu_unmashed
    og = 1.0 + (total_gu / 1000.0)

    # 2. Modulazione dell'attenuazione da temperatura di ammostamento (Stile Brewfather)
    temp_mash_effettiva = 67.0
    pm = _get_val(ricetta_obj, "profilo_mash")
    if pm:
        steps = None
        if isinstance(pm, dict):
            steps = pm.get("steps") or pm.get("steps_json")
        elif hasattr(pm, "steps_json"):
            steps = getattr(pm, "steps_json")
        elif hasattr(pm, "steps"):
            steps = getattr(pm, "steps")

        if isinstance(steps, str):
            try:
                steps = json.loads(steps)
            except Exception:
                steps = None

        if isinstance(steps, list):
            for st in steps:
                if isinstance(st, dict):
                    t_step = float(st.get("temp_gradi") or st.get("step_temp") or st.get("temp") or 0)
                    if 60 <= t_step <= 72:
                        temp_mash_effettiva = t_step
                        break

    att_base = attenuazione_lievito if attenuazione_lievito is not None else 0.76
    # Brewfather: per ogni grado sotto 67°C beta-amilasi favorisce fermentescibilità (+0.8%/°C, max +3%)
    # per ogni grado sopra 67°C alfa-amilasi crea destrine non fermentabili (-1.2%/°C, max -4%)
    delta_t = temp_mash_effettiva - 67.0
    if delta_t < 0:
        mash_att_mod = min(0.03, abs(delta_t) * 0.008)
    else:
        mash_att_mod = -min(0.045, delta_t * 0.012)
    att_effettiva = max(0.60, min(0.95, att_base + mash_att_mod))

    # Punti fermentabili vs non fermentabili (Lattosio / maltodestrine)
    gu_fermentable = max(0.0, total_gu - gu_ununfermentable_pts if (gu_ununfermentable_pts := gu_unfermentable) else total_gu)
    fg_pts = (gu_fermentable * (1.0 - att_effettiva)) + gu_unfermentable
    fg = 1.0 + (fg_pts / 1000.0)

    # 3. Calcolo Alcol (ABV): Formula Hall / Brewfather per massima precisione, più standard
    abv_std = max(0.0, (og - fg) * 131.25)
    if og > fg and (1.775 - og) > 0 and fg > 0:
        abv_adv = (76.08 * (og - fg) / (1.775 - og)) * (fg / 0.794)
        abv = abv_adv
    else:
        abv = abv_std

    # Alcol in peso (ABW)
    abw = (abv * 0.79336 / fg) if fg > 0 else 0.0

    # Gradi Plato (°P)
    plato_og = plato_from_sg(og)
    plato_fg = plato_from_sg(fg)

    # Attenuazione apparente reale misurata
    att_apparente = ((og - fg) / (og - 1.0) * 100.0) if og > 1.0 else 0.0

    # Calorie per bottiglia 33 cl (Brewfather caloric estimation)
    real_extract = (0.1808 * plato_og) + (0.8192 * plato_fg)
    calorie_33cl = max(0.0, ((6.9 * abw) + 4.0 * (real_extract - 0.1)) * fg * 3.3)

    # 4. Calcolo IBU Metodo Tinseth Metrico Esatto (Brewfather Aligned)
    total_ibu = 0.0
    ibu_boil = 0.0
    ibu_whirlpool = 0.0
    ibu_first_wort = 0.0
    dry_hop_g_tot = 0.0
    hop_breakdown = {}
    bigness = 1.65 * (0.000125 ** (max(1.0, og) - 1.0))

    for h in hop_entries:
        q_g = h["q_g"]
        alpha = h["alpha"]
        t = h["time_min"]
        use = h["use"].lower()
        form = h["form"].lower()
        hid = h.get("id")

        pellet_factor = 1.10 if form == "pellet" or not form else 1.00

        if "dry" in use or "freddo" in use:
            # Dry Hop non apporta IBU da isomerizzazione
            u = 0.0
            stage = "dry_hop"
        elif "first" in use or "fwh" in use:
            # First Wort Hop: resa circa +10% rispetto a 60 min boil
            tf = (1.0 - math.exp(-0.04 * 60.0)) / 4.15
            u = bigness * tf * 1.10
            stage = "first_wort"
        elif "whirl" in use or "hopstand" in use or "fiamma" in use or "steep" in use:
            # Whirlpool sub-ebollizione (~85°C): tasso isomerizzazione ~35% con stima 10m se a fine fiamma
            durata_whirl = t if t > 0 else 10.0
            tf = (1.0 - math.exp(-0.04 * durata_whirl)) / 4.15
            u = bigness * tf * 0.35
            stage = "whirlpool"
        elif "mash" in use:
            tf = (1.0 - math.exp(-0.04 * 60.0)) / 4.15
            u = bigness * tf * 0.20
            stage = "mash"
        else:
            # Boil standard
            tf = (1.0 - math.exp(-0.04 * t)) / 4.15 if t > 0 else 0.0
            u = bigness * tf
            stage = "boil"

        utilization = u * pellet_factor
        hop_ibu = 0.0
        if volume > 0 and q_g > 0 and alpha > 0:
            hop_ibu = (q_g * alpha * 1000.0 * utilization) / volume
            total_ibu += hop_ibu

        g_l = (q_g / volume) if volume > 0 else 0.0

        if stage == "dry_hop":
            dry_hop_g_tot += q_g
        elif stage == "whirlpool":
            ibu_whirlpool += hop_ibu
        elif stage == "first_wort":
            ibu_first_wort += hop_ibu
        else:
            ibu_boil += hop_ibu

        if hid is not None:
            hop_breakdown[hid] = {
                "ibu": round(hop_ibu, 1),
                "g_l": round(g_l, 2),
                "stage": stage,
            }

    # 5. Colore Morey
    srm = 1.4922 * (mcu**0.6859) if mcu > 0 else 0.0
    ebc = srm * 1.97

    # 6. Bilanciamento Amaro BU/GU & Ray Daniels Ratio
    bu_gu = round(total_ibu / total_gu, 2) if total_gu > 0 else 0.0
    if bu_gu < 0.35:
        bilanciamento_desc = "Molto maltosa"
    elif bu_gu < 0.50:
        bilanciamento_desc = "Maltosa"
    elif bu_gu < 0.65:
        bilanciamento_desc = "Bilanciata"
    elif bu_gu < 0.85:
        bilanciamento_desc = "Luppolata"
    else:
        bilanciamento_desc = "Molto amara"

    # 7. Budget Acqua e Volumi di Cotta (Stile Brewfather con Profilo Impianto)
    pb = _get_val(ricetta_obj, "profilo_birrificio")
    v_boil_loss = float(_get_val(pb, "boil_off_litri_ora") or 2.5)
    v_trub_loss = float(_get_val(pb, "trub_loss_litri") or 1.5)
    v_deadspace = float(_get_val(pb, "mash_tun_deadspace_litri") or 0.0)
    grain_absorp = float(_get_val(pb, "assorbimento_grani_l_kg") or 0.96)
    mash_ratio = float(_get_val(pb, "rapporto_mash_l_kg") or 3.0)

    v_preboil = volume + v_boil_loss + v_trub_loss
    assorbimento_grani = grist_totale_kg * grain_absorp
    acqua_totale = v_preboil + assorbimento_grani + v_deadspace
    acqua_mash = round((grist_totale_kg * mash_ratio) + v_deadspace, 1) if grist_totale_kg > 0 else 0.0
    acqua_sparge = round(max(0.0, acqua_totale - acqua_mash), 1)

    temp_mash_target = temp_mash_effettiva or 67.0
    strike_water_temp = round(temp_mash_target + 0.4 * (grist_totale_kg / max(1.0, acqua_mash)) * (temp_mash_target - 20.0), 1) if acqua_mash > 0 else temp_mash_target

    preboil_gu = (gu_mashed * volume / v_preboil) if v_preboil > 0 else 0.0
    preboil_og = 1.0 + (preboil_gu / 1000.0)
    preboil_plato = plato_from_sg(preboil_og)

    # 8. Moduli Avanzati Brewfather / Troester / Kolbach (pH Mash, Acidi, Pitch Rate, Priming)
    profilo_acqua_obj = _get_val(ricetta_obj, "profilo_acqua")
    ph_info = calcola_ph_mash(ricetta_obj, actual_ingredienti, profilo_acqua_obj, vol_mash=acqua_mash)
    acidi_info = calcola_dosi_acido(
        vol_mash=acqua_mash,
        vol_sparge=acqua_sparge,
        ph_stimato=ph_info["ph_stimato"],
        grist_kg=ph_info.get("grist_kg") or grist_totale_kg,
        hco3_ppm=ph_info.get("hco3_ppm"),
        vol_batch=volume,
        lattico_gia_presente_g=ph_info.get("lattico_in_ricetta_g", 0.0),
    )

    stile_obj = _get_val(ricetta_obj, "stile")
    stile_nome = str(_get_val(stile_obj, "nome") or _get_val(ricetta_obj, "stile_nome") or "")
    pitch_info = calcola_pitch_rate(og, volume, stile_nome)

    priming_info = calcola_priming(volume, 20.0, 2.4)

    volumi_dict = {
        "volume_target": round(volume, 1),
        "peso_grani_kg": round(grist_totale_kg, 2),
        "preboil_volume": round(v_preboil, 1),
        "preboil_og": round(preboil_og, 3),
        "preboil_plato": round(preboil_plato, 1),
        "acqua_totale": round(acqua_totale, 1),
        "acqua_mash": round(acqua_mash, 1),
        "acqua_sparge": round(acqua_sparge, 1),
        "strike_water_temp": strike_water_temp,
        "strike_water_temp_c": strike_water_temp,
        "assorbimento_grani": round(assorbimento_grani, 1),
        "deadspace": v_deadspace,
        "boil_loss": v_boil_loss,
        "trub_loss": v_trub_loss,
    }

    return {
        "og": round(og, 3),
        "fg": round(fg, 3),
        "abv": round(abv, 1),
        "abv_standard": round(abv_std, 1),
        "abw": round(abw, 1),
        "plato_og": round(plato_og, 1),
        "plato_fg": round(plato_fg, 1),
        "og_plato": round(plato_og, 1),
        "fg_plato": round(plato_fg, 1),
        "attenuazione": round(att_apparente, 1),
        "attenuazione_apparente": round(att_apparente, 1),
        "ibu": round(total_ibu, 1),
        "ibu_boil": round(ibu_boil, 1),
        "ibu_whirlpool": round(ibu_whirlpool, 1),
        "ibu_first_wort": round(ibu_first_wort, 1),
        "dry_hop_g_tot": round(dry_hop_g_tot, 1),
        "dry_hop_g_l": round(dry_hop_g_tot / volume, 2) if volume > 0 else 0.0,
        "hop_breakdown": hop_breakdown,
        "srm": round(srm, 1),
        "ebc": round(ebc, 1),
        "bu_gu": bu_gu,
        "gu": round(total_gu, 1),
        "bilanciamento": bilanciamento_desc,
        "calorie_33cl": int(round(calorie_33cl)),
        "preboil_volume": round(v_preboil, 1),
        "preboil_og": round(preboil_og, 3),
        "preboil_plato": round(preboil_plato, 1),
        "acqua_totale": round(acqua_totale, 1),
        "acqua_mash": round(acqua_mash, 1),
        "acqua_sparge": round(acqua_sparge, 1),
        "strike_water_temp": strike_water_temp,
        "strike_water_temp_c": strike_water_temp,
        "assorbimento_grani": round(assorbimento_grani, 1),
        "volumi": volumi_dict,
        "ph_mash": ph_info,
        "acidi": acidi_info,
        "pitch_rate": pitch_info,
        "priming": priming_info,
    }


def _check(valore, minv, maxv):
    if minv is None or maxv is None:
        return "na"
    if valore < minv:
        return "sotto"
    if valore > maxv:
        return "sopra"
    return "ok"


def calcola_percentuali(ingredienti):
    from collections import defaultdict

    PESO_UNITA = {"g", "kg", "lb", "oz"}

    cat_totals = defaultdict(float)
    ing_norms = {}

    for i in ingredienti:
        q = i.quantita or 0.0
        u = (i.unita or "").lower()

        if i.categoria == "grain":
            norm = _to_kg(q, u)
        elif i.categoria == "hop":
            norm = _to_g(q, u)
        elif i.categoria == "yeast":
            norm = q
        else:
            norm = _to_g(q, u) if u in PESO_UNITA else q

        ing_norms[i.id] = norm
        cat_totals[i.categoria] += norm

    UNITA_BASE = {"grain": "kg", "hop": "g", "yeast": "pz", "misc": "g"}

    result = {}
    for i in ingredienti:
        totale = cat_totals[i.categoria]
        norm = ing_norms.get(i.id, 0.0)
        perc = round(norm / totale * 100, 1) if totale > 0 else 0.0
        result[i.id] = {
            "perc": perc,
            "norm": round(norm, 4),
            "cat_totale": round(totale, 4),
            "unita_base": UNITA_BASE.get(i.categoria, ""),
        }

    return result


def confronta_stile(stats, stile):
    if stile is None:
        return None
    return {
        "nome": stile.nome,
        "linea_guida": stile.linea_guida,
        "og": {
            "valore": stats["og"],
            "min": stile.og_min,
            "max": stile.og_max,
            "stato": _check(stats["og"], stile.og_min, stile.og_max),
        },
        "fg": {
            "valore": stats["fg"],
            "min": stile.fg_min,
            "max": stile.fg_max,
            "stato": _check(stats["fg"], stile.fg_min, stile.fg_max),
        },
        "ibu": {
            "valore": stats["ibu"],
            "min": stile.ibu_min,
            "max": stile.ibu_max,
            "stato": _check(stats["ibu"], stile.ibu_min, stile.ibu_max),
        },
        "srm": {
            "valore": stats["srm"],
            "min": stile.srm_min,
            "max": stile.srm_max,
            "stato": _check(stats["srm"], stile.srm_min, stile.srm_max),
        },
        "ebc": {
            "valore": stats["ebc"],
            "min": stile.ebc_min,
            "max": stile.ebc_max,
            "stato": _check(stats["ebc"], stile.ebc_min, stile.ebc_max),
        },
        "abv": {
            "valore": stats["abv"],
            "min": stile.abv_min,
            "max": stile.abv_max,
            "stato": _check(stats["abv"], stile.abv_min, stile.abv_max),
        },
    }


SRM_COLORS = [
    (2, "#F3F993"),
    (3, "#F5F75C"),
    (4, "#F6F513"),
    (5, "#EAE615"),
    (6, "#E0D01B"),
    (7, "#D5BC26"),
    (8, "#CDAA37"),
    (9, "#C1963C"),
    (10, "#BE8C3A"),
    (12, "#BE823A"),
    (14, "#BC7A3A"),
    (16, "#B87033"),
    (18, "#B56727"),
    (20, "#B26033"),
    (24, "#A85839"),
    (30, "#985336"),
    (40, "#8D4C32"),
    (50, "#7C3D2B"),
    (60, "#6B3122"),
    (80, "#520F06"),
]


def srm_to_hex(srm):
    """Converte un valore SRM nel colore esadecimale corrispondente."""
    try:
        srm = max(0.0, float(srm or 0))
    except (ValueError, TypeError):
        return "#F3F993"
    if srm <= 0:
        return "#F3F993"
    for threshold, color in SRM_COLORS:
        if srm <= threshold:
            return color
    return "#0F0101"


def calcola_costo(ingredienti):
    """Calcola costo totale materie prime (prezzo_unitario × quantita per ingrediente)."""
    totale = 0.0
    dettaglio = []
    for i in ingredienti:
        pu = getattr(i, "prezzo_unitario", None) or 0.0
        costo = round(pu * (i.quantita or 0.0), 4)
        totale += costo
        if pu > 0:
            dettaglio.append(
                {
                    "id": i.id,
                    "nome": i.nome,
                    "quantita": i.quantita,
                    "unita": i.unita,
                    "prezzo_unitario": round(pu, 4),
                    "costo": round(costo, 2),
                }
            )
    return {"totale": round(totale, 2), "dettaglio": dettaglio}


# Costanti stechiometriche modello buffer Troester / Kolbach / Bru'n Water (a 20°C)
MASH_BUFFER_MEQ_KG_PH = 36.0          # Capacità tamponante media malto d'orzo: ~36 mEq/(kg·pH)
LACTIC_MW = 90.08                     # Peso molecolare Acido Lattico C3H6O3 (g/mol)
LACTIC_PKA = 3.86                     # pKa Acido Lattico a 20°C
# A pH 5.35, frazione dissociata α = 1 / (1 + 10^(3.86 - 5.35)) = 0.9686
LACTIC_DISSOC_535 = 1.0 / (1.0 + (10.0 ** (LACTIC_PKA - 5.35)))
LACTIC_PURE_POWDER_MEQ_G = (1000.0 / LACTIC_MW) * LACTIC_DISSOC_535      # 10.75 mEq/g (Polvere Pura 100%)
LACTIC_POWDER_60_MEQ_G = LACTIC_PURE_POWDER_MEQ_G * 0.60                 # 6.45 mEq/g (Polvere alimentare 60% supportata)
LACTIC_LIQ_80_MEQ_ML = (1.186 * 0.80 * 1000.0 / LACTIC_MW) * LACTIC_DISSOC_535  # 10.20 mEq/mL (Liquido 80%, d=1.186 g/mL)
PHOSPHORIC_LIQ_75_MEQ_ML = (1.58 * 0.75 * 1000.0 / 98.0) * 0.99          # 11.97 mEq/mL (Fosforico 75%, d=1.58 g/mL)


def calcola_ph_mash(ricetta, ingredienti, profilo_acqua=None, vol_mash=None):
    """
    Stima il pH dell'impasto (Mash pH a 20°C) secondo il modello buffer di Troester & Kolbach
    (allineato a Bru'n Water / Brewfather):
      1. Calcola il pH in acqua distillata (pH_DI) pesato sui singoli malti (base, frumento, crystal, tostati, acidulati).
      2. Calcola l'Alcalinità Residua (RA) esatta di Kolbach da HCO3-, Ca2+ e Mg2+.
      3. Applica lo spostamento dell'acqua in funzione del rapporto reale acqua/grani (V_mash / M_grist)
         e della capacità tamponante del malto (~36 mEq/(kg·pH)).
    """
    grist_kg = 0.0
    weighted_ph_sum = 0.0
    weight_sum = 0.0
    sauermalz_kg = 0.0

    for i in ingredienti or []:
        categoria = (getattr(i, "categoria", None) or (i.get("categoria") if isinstance(i, dict) else "") or "").lower()
        if categoria in ("grain", "fermentabile", "malto"):
            quantita = getattr(i, "quantita", None) or (i.get("quantita") if isinstance(i, dict) else 0.0) or 0.0
            unita = getattr(i, "unita", None) or (i.get("unita") if isinstance(i, dict) else "kg") or "kg"
            q_kg = _to_kg(quantita, unita)
            if q_kg <= 0:
                continue

            nome = str(getattr(i, "nome", None) or (i.get("nome") if isinstance(i, dict) else "") or "").lower()
            ftype = str(getattr(i, "fermentable_type", None) or (i.get("fermentable_type") if isinstance(i, dict) else "") or "").lower()
            # Zuccheri semplici/estratti aggiunti in bollitura non tamponano il mash
            if ftype in ("sugar", "dry extract", "extract") or any(k in nome for k in ["zucchero", "destrosio", "saccarosio", "miele", "lattosio", "candi", "dme", "lme"]):
                continue

            color_srm = float(getattr(i, "color_srm", None) or (i.get("color_srm") if isinstance(i, dict) else 0.0) or 0.0)
            grist_kg += q_kg

            if any(k in nome for k in ["sauermalz", "acidulated", "acido", "acid malt"]):
                # Malto acidulato (~2.5-3% acido lattico): pH_DI ~3.45, ~-0.09/-0.10 pH per 1% di grist
                sauermalz_kg += q_kg
                weighted_ph_sum += 5.70 * q_kg
                weight_sum += q_kg
            elif color_srm >= 180 or any(k in nome for k in ["roasted", "black", "chocolate", "carafa", "patent", "midnight", "de-husked"]):
                # Malti tostati (Troester: pH_DI ~4.65 con potere acidificante leggermente superiore ~1.35x)
                ph_di = 4.65
                w = q_kg * 1.35
                weighted_ph_sum += ph_di * w
                weight_sum += w
            elif color_srm >= 15 or any(k in nome for k in ["crystal", "caramel", "cara", "special b", "melanoidin"]):
                # Malti Crystal/Caramel (regressione lineare Troester: pH_DI = 5.22 - 0.00504 * SRM)
                c_eff = max(15.0, color_srm if color_srm > 0 else 45.0)
                ph_di = max(4.35, min(5.22, 5.22 - 0.00504 * c_eff))
                w = q_kg * 1.15
                weighted_ph_sum += ph_di * w
                weight_sum += w
            elif any(k in nome for k in ["wheat", "frumento", "avena", "oat", "segale", "rye"]):
                # Frumento / cereali non d'orzo: pH_DI leggermente più alto (~5.82-5.88)
                ph_di = 5.84
                weighted_ph_sum += ph_di * q_kg
                weight_sum += q_kg
            else:
                # Malti base / kilned (Pilsner ~5.72, Pale ~5.68, Vienna ~5.62, Munich ~5.54)
                c_eff = color_srm if color_srm > 0 else 2.0
                ph_di = max(5.40, 5.75 - 0.014 * c_eff)
                weighted_ph_sum += ph_di * q_kg
                weight_sum += q_kg

    # 1. Impatto Malti (pH in acqua distillata)
    if grist_kg > 0 and weight_sum > 0:
        ph_malts_raw = weighted_ph_sum / weight_sum
        pct_sauermalz = (sauermalz_kg / grist_kg) * 100.0
        # Ogni 1% di malto acidulato (3% acido lattico) abbassa il pH mash di ~0.092 unità
        ph_malts = ph_malts_raw - (0.092 * pct_sauermalz)
    else:
        ph_malts = 5.72

    # 2. Impatto Acqua (Alcalinità Residua di Kolbach) + Sali/Acidi già inseriti tra gli ingredienti
    has_water_profile = False
    hco3_ppm = 120.0   # default acqua di rete italiana media
    ca_ppm = 50.0
    mg_ppm = 10.0

    if profilo_acqua:
        ca_v = float(getattr(profilo_acqua, "ca", None) or (profilo_acqua.get("ca") if isinstance(profilo_acqua, dict) else 0.0) or 0.0)
        mg_v = float(getattr(profilo_acqua, "mg", None) or (profilo_acqua.get("mg") if isinstance(profilo_acqua, dict) else 0.0) or 0.0)
        hco3_v = float(getattr(profilo_acqua, "hco3", None) or (profilo_acqua.get("hco3") if isinstance(profilo_acqua, dict) else 0.0) or 0.0)
        if ca_v > 0 or mg_v > 0 or hco3_v > 0:
            has_water_profile = True
            ca_ppm, mg_ppm, hco3_ppm = ca_v, mg_v, hco3_v

    v_mash_eff = float(vol_mash) if (vol_mash and float(vol_mash) > 0) else (grist_kg * 3.0 if grist_kg > 0 else 15.0)
    m_grist_eff = grist_kg if grist_kg > 0 else 5.0

    # 2b. Analisi automatica di acidi (es. Acido Lattico Polvere Puro / Liquido / Fosforico)
    #     e sali minerali (Gypsum, CaCl2, Epsom, Bicarbonato) aggiunti direttamente negli ingredienti ricetta!
    meq_acidi_mash = 0.0          # positivo = abbassa il pH, negativo = alza il pH (basi)
    ca_extra_mg = 0.0
    mg_extra_mg = 0.0
    lattico_in_ricetta_g = 0.0    # grammi equivalenti di acido lattico puro (per calcolo lattato ppm)

    for i in ingredienti or []:
        categoria = (getattr(i, "categoria", None) or (i.get("categoria") if isinstance(i, dict) else "") or "").lower()
        if categoria in ("grain", "fermentabile", "malto", "hop", "luppolo", "yeast", "lievito"):
            continue
        quantita = float(getattr(i, "quantita", None) or (i.get("quantita") if isinstance(i, dict) else 0.0) or 0.0)
        if quantita <= 0:
            continue
        unita = str(getattr(i, "unita", None) or (i.get("unita") if isinstance(i, dict) else "g") or "g").strip().lower()
        nome = str(getattr(i, "nome", None) or (i.get("nome") if isinstance(i, dict) else "") or "").lower()
        misc_use = str(getattr(i, "misc_use", None) or (i.get("misc_use") if isinstance(i, dict) else "") or "").lower()
        note = str(getattr(i, "note", None) or (i.get("note") if isinstance(i, dict) else "") or "").lower()

        is_sparge_only = ("sparge" in misc_use or "sparge" in nome or "sparge" in note) and ("mash" not in misc_use and "mash" not in nome)

        # Helper conversione unità in grammi o mL
        q_g = quantita * 1000.0 if unita == "kg" else (quantita * 0.001 if unita == "mg" else quantita)
        q_ml = quantita * 1000.0 if unita in ("l", "lt", "litri") else quantita
        is_weight_unit = unita in ("g", "gr", "grammi", "kg", "mg")
        is_volume_unit = unita in ("ml", "cc", "l", "lt", "litri")

        # ── ACIDO LATTICO (Polvere Puro 100% / Polvere 60% / Liquido 80% / Liquido 88%) ──
        if "lattic" in nome or "lactic" in nome:
            if is_weight_unit or any(k in nome for k in ("polvere", "powder", "puro", "cristall", "anidro")):
                if "60%" in nome:
                    purezza = 0.60
                elif "80%" in nome and "100%" not in nome:
                    purezza = 0.80
                elif "88%" in nome and "100%" not in nome:
                    purezza = 0.88
                else:
                    purezza = 1.00  # Default polvere pura 100%
                lattico_in_ricetta_g += q_g * purezza
                if not is_sparge_only:
                    meq_acidi_mash += q_g * LACTIC_PURE_POWDER_MEQ_G * purezza
            else:
                # Liquido (mL)
                if "88%" in nome:
                    meq_per_ml = (1.206 * 0.88 * 1000.0 / LACTIC_MW) * LACTIC_DISSOC_535  # 11.41 mEq/mL
                    lattico_in_ricetta_g += q_ml * (1.206 * 0.88)
                else:
                    meq_per_ml = LACTIC_LIQ_80_MEQ_ML  # 10.20 mEq/mL (80%)
                    lattico_in_ricetta_g += q_ml * (1.186 * 0.80)
                if not is_sparge_only:
                    meq_acidi_mash += q_ml * meq_per_ml

        # ── ACIDO FOSFORICO ──
        elif ("fosforic" in nome or "phosphoric" in nome) and not is_sparge_only:
            if "10%" in nome:
                meq_acidi_mash += q_ml * 1.07
            elif "85%" in nome:
                meq_acidi_mash += q_ml * 14.50
            elif is_weight_unit and not is_volume_unit:
                meq_acidi_mash += q_g * 7.58  # 75% in grammi
            else:
                meq_acidi_mash += q_ml * PHOSPHORIC_LIQ_75_MEQ_ML  # 75% in mL

        # ── ACIDO CITRICO ──
        elif ("citric" in nome or "citrico" in nome) and not is_sparge_only:
            meq_acidi_mash += q_g * 12.50

        # ── SALI DI BIRRIFICAZIONE (Calcio / Magnesio / Basi alcalinizzanti) ──
        elif not is_sparge_only and is_weight_unit:
            if any(k in nome for k in ("gypsum", "caso4", "solfato di calcio", "gesso")):
                ca_extra_mg += q_g * 232.8
            elif any(k in nome for k in ("cacl2", "cloruro di calcio", "calcium chloride")):
                ca_extra_mg += q_g * 272.6
            elif any(k in nome for k in ("mgso4", "epsom", "solfato di magnesio", "magnesium sulfate")):
                mg_extra_mg += q_g * 98.6
            elif any(k in nome for k in ("bicarbonat", "nahco3", "baking soda")):
                meq_acidi_mash -= q_g * 11.90
            elif any(k in nome for k in ("idrossido di calcio", "pickling lime", "calcium hydroxide", "ca(oh)2")):
                meq_acidi_mash -= q_g * 27.00
            elif any(k in nome for k in ("chalk", "caco3", "carbonato di calcio", "calcium carbonate")):
                meq_acidi_mash -= q_g * 10.00

    # Applica Calcio/Magnesio extra dai sali aggiunti in ricetta sul volume mash
    ca_eff = ca_ppm + (ca_extra_mg / max(1.0, v_mash_eff))
    mg_eff = mg_ppm + (mg_extra_mg / max(1.0, v_mash_eff))

    # Alcalinità effettiva a pH mash (~5.4: 90% dei bicarbonati neutralizzati)
    alk_eff_meq = (hco3_ppm / 61.02) * 0.90
    ra_meq = alk_eff_meq - ((ca_eff / 70.14) + (mg_eff / 85.07))
    ra_ppm = ra_meq * 50.04  # equivalente in mg/L CaCO3

    # Spostamento pH dell'acqua e degli acidi/basi aggiunti in ricetta
    delta_water = (ra_meq * v_mash_eff) / (m_grist_eff * MASH_BUFFER_MEQ_KG_PH)
    delta_acidi_ing = -(meq_acidi_mash / (m_grist_eff * MASH_BUFFER_MEQ_KG_PH))

    ph_senza_acidi = round(max(4.60, min(6.30, ph_malts + delta_water)), 2)
    ph_stimato = round(max(4.40, min(6.30, ph_malts + delta_water + delta_acidi_ing)), 2)

    if 5.20 <= ph_stimato <= 5.50:
        stato_key = "ottimale"
        stato_label = "Ottimale (5.20 - 5.50)"
        colore_badge = "#15803d"
        extra_txt = f" (già inclusi {delta_acidi_ing:+.2f} pH da acidi/sali in ricetta)" if abs(delta_acidi_ing) >= 0.01 else ""
        consiglio = (
            f"pH stimato ({ph_stimato}) nella finestra enzimatica ideale (5.20–5.50 a 20°C){extra_txt}. "
            "Verifica comunque il pH a +15 min dal mash-in raffreddando il campione a 20°C."
        )
    elif ph_stimato > 5.50:
        stato_key = "alto"
        stato_label = "Alto (Consigliata acidificazione)"
        colore_badge = "#b45309"
        consiglio = (
            f"pH stimato alto ({ph_stimato}): per scendere a 5.35 aggiungi la dose residua di Acido Lattico in Polvere Puro (g) "
            f"o Liquido 80% (mL) indicata qui sopra{' (acqua stimata: imposta il profilo acqua reale per massima precisione)' if not has_water_profile else ''}."
        )
    else:
        stato_key = "basso"
        stato_label = "Basso (Valuta riduzione acido)"
        colore_badge = "#1d4ed8"
        consiglio = (
            f"pH stimato basso ({ph_stimato} < 5.20): {'riduci la quantità di acido inserita tra gli ingredienti!' if delta_acidi_ing < -0.05 else 'non acidificare il mash; valuta Bicarbonato di Sodio o malti tostati al Mash-Out.'}"
        )

    return {
        "ph_stimato": ph_stimato,
        "ph_senza_acidi": ph_senza_acidi,
        "stato": stato_key,
        "stato_label": stato_label,
        "colore_badge": colore_badge,
        "alcalinita_residua": round(ra_ppm, 1),
        "alcalinita_residua_ppm": round(ra_ppm, 1),
        "ra_meq_l": round(ra_meq, 2),
        "ph_base_malti": round(ph_malts, 2),
        "delta_acqua": round(delta_water, 3),
        "delta_acidi_ing": round(delta_acidi_ing, 3),
        "meq_acidi_in_ricetta": round(meq_acidi_mash, 1),
        "lattico_in_ricetta_g": round(lattico_in_ricetta_g, 2),
        "grist_kg": round(grist_kg, 2),
        "hco3_ppm": round(hco3_ppm, 1),
        "profilo_acqua_impostato": has_water_profile,
        "consiglio": consiglio,
    }


def calcola_dosi_acido(
    vol_mash,
    vol_sparge,
    ph_stimato,
    grist_kg=5.0,
    hco3_ppm=None,
    ph_target_mash=5.35,
    ph_target_sparge=5.55,
    vol_batch=20.0,
    lattico_gia_presente_g=0.0,
):
    """
    Calcola la dose stechiometrica esatta per portare il Mash a `ph_target_mash` (default 5.35 a 20°C)
    e neutralizzare l'alcalinità dell'acqua di Sparge a `ph_target_sparge` (~5.55), in:
      - Acido Lattico in Polvere Puro (100% anidro, MW 90.08, 10.75 mEq/g a pH 5.35) -> grammi (g)
      - Acido Lattico in Polvere Alimentare Supportato 60% (6.45 mEq/g) -> grammi (g)
      - Acido Lattico Liquido 80% (d=1.186 g/mL, 10.20 mEq/mL) -> mL
      - Acido Fosforico Liquido 75% (d=1.58 g/mL, 11.97 mEq/mL) -> mL
    Include il controllo sulla soglia gustativa dello ione lattato (~400 ppm).
    """
    v_mash = max(0.0, float(vol_mash or 0.0))
    v_sparge = max(0.0, float(vol_sparge or 0.0))
    m_grist = float(grist_kg) if (grist_kg and float(grist_kg) > 0) else max(1.0, v_mash / 3.0)
    hco3 = 120.0 if hco3_ppm is None else max(0.0, float(hco3_ppm))
    v_batch = max(1.0, float(vol_batch or 20.0))

    # 1. mEq necessari nel Mash (in funzione del peso grani × buffer 36 mEq/(kg·pH))
    delta_mash = max(0.0, float(ph_stimato or 5.35) - float(ph_target_mash))
    meq_mash = delta_mash * m_grist * MASH_BUFFER_MEQ_KG_PH

    # 2. mEq necessari nello Sparge (neutralizzazione bicarbonati HCO3- a pH ~5.55 -> ~88%)
    # frazione bicarbonati protonati a ph_target_sparge (pKa1 H2CO3 = 6.35)
    frac_sparge = 1.0 / (1.0 + (10.0 ** (float(ph_target_sparge) - 6.35)))
    meq_sparge = (hco3 / 61.02) * frac_sparge * v_sparge

    # 3. Conversione esatta in Acido Lattico Polvere Puro (100% — grammi)
    polvere_mash_g = round(meq_mash / LACTIC_PURE_POWDER_MEQ_G, 2) if meq_mash > 0 else 0.0
    polvere_sparge_g = round(meq_sparge / LACTIC_PURE_POWDER_MEQ_G, 2) if meq_sparge > 0 else 0.0
    polvere_totale_g = round(polvere_mash_g + polvere_sparge_g, 2)

    # 4. Equivalente se polvere alimentare supportata al 60% (es. 60% acido lattico + 40% calcio lattato/silice)
    polvere60_mash_g = round(meq_mash / LACTIC_POWDER_60_MEQ_G, 2) if meq_mash > 0 else 0.0
    polvere60_sparge_g = round(meq_sparge / LACTIC_POWDER_60_MEQ_G, 2) if meq_sparge > 0 else 0.0

    # 5. Equivalente Acido Lattico Liquido 80% (mL)
    lattico_mash_ml = round(meq_mash / LACTIC_LIQ_80_MEQ_ML, 1) if meq_mash > 0 else 0.0
    lattico_sparge_ml = round(meq_sparge / LACTIC_LIQ_80_MEQ_ML, 1) if meq_sparge > 0 else 0.0
    lattico_totale_ml = round(lattico_mash_ml + lattico_sparge_ml, 1)

    # 6. Equivalente Acido Fosforico Liquido 75% (mL)
    fosforico_mash_ml = round(meq_mash / PHOSPHORIC_LIQ_75_MEQ_ML, 1) if meq_mash > 0 else 0.0
    fosforico_sparge_ml = round(meq_sparge / PHOSPHORIC_LIQ_75_MEQ_ML, 1) if meq_sparge > 0 else 0.0
    fosforico_totale_ml = round(fosforico_mash_ml + fosforico_sparge_ml, 1)

    # 7. Concentrazione stimata di lattato nella birra finita (include già quello inserito negli ingredienti!)
    lattico_tot_complessivo_g = polvere_totale_g + max(0.0, float(lattico_gia_presente_g or 0.0))
    lattato_ppm = int(round((lattico_tot_complessivo_g * 1000.0) / v_batch))
    avviso_soglia_lattato = lattato_ppm >= 350

    return {
        "ph_target_mash": ph_target_mash,
        "meq_mash": round(meq_mash, 1),
        "meq_sparge": round(meq_sparge, 1),
        # Acido Lattico in Polvere Puro (100%)
        "lattico_polvere_mash_g": polvere_mash_g,
        "lattico_polvere_sparge_g": polvere_sparge_g,
        "lattico_polvere_totale_g": polvere_totale_g,
        # Acido Lattico in Polvere 60% (supportato)
        "lattico_polvere_60_mash_g": polvere60_mash_g,
        "lattico_polvere_60_sparge_g": polvere60_sparge_g,
        # Acido Lattico Liquido 80% (doppia chiave per piena retrocompatibilità)
        "lattico_mash_ml": lattico_mash_ml,
        "lattico_sparge_ml": lattico_sparge_ml,
        "lattico_totale_ml": lattico_totale_ml,
        "acido_lattico_mash_ml": lattico_mash_ml,
        "acido_lattico_sparge_ml": lattico_sparge_ml,
        # Acido Fosforico 75% (doppia chiave per piena retrocompatibilità)
        "fosforico_mash_ml": fosforico_mash_ml,
        "fosforico_sparge_ml": fosforico_sparge_ml,
        "fosforico_totale_ml": fosforico_totale_ml,
        "acido_fosforico_mash_ml": fosforico_mash_ml,
        "acido_fosforico_sparge_ml": fosforico_sparge_ml,
        # Controllo soglia gustativa lattato
        "lattato_ppm": lattato_ppm,
        "avviso_soglia_lattato": avviso_soglia_lattato,
    }


def calcola_pitch_rate(og, volume_litri, stile_nome="", yeast_type="", yeast_form=""):
    """
    Calcola il Pitch Rate raccomandato e il fabbisogno in miliardi di cellule e bustine/fiale.
    """
    plato = plato_from_sg(og)
    nome_low = (stile_nome or "").lower()
    type_low = (yeast_type or "").lower()
    is_lager = "lager" in type_low or any(k in nome_low for k in ["lager", "pils", "bock", "märzen", "helles", "dunkel", "schwarzbier"])
    is_high_gravity = plato > 14.5

    if is_lager:
        rate = 2.0 if is_high_gravity else 1.5
        tipo_desc = "Lager (Alta densità)" if is_high_gravity else "Lager Standard"
    else:
        rate = 1.0 if is_high_gravity else 0.75
        tipo_desc = "Ale (Alta gravità)" if is_high_gravity else "Ale Standard"

    v_ml = max(1.0, float(volume_litri or 20.0)) * 1000.0
    cellule_miliardi = round((rate * v_ml * max(1.0, plato)) / 1000.0)

    bustine_secco = max(1, math.ceil(cellule_miliardi / 160.0))
    fiale_liquido = max(1, math.ceil(cellule_miliardi / 100.0))

    starter_consigliato = cellule_miliardi > 180 or (is_lager and "dry" not in (yeast_form or "").lower())
    starter_vol_l = round(max(0.8, min(4.0, cellule_miliardi / 160.0 * 0.9)), 1)
    starter_dme_g = round(starter_vol_l * 100.0)

    return {
        "pitch_rate": rate,
        "tipo_desc": tipo_desc,
        "is_lager": is_lager,
        "cellule_miliardi": cellule_miliardi,
        "bustine_secco_11g": bustine_secco,
        "fiale_liquido": fiale_liquido,
        "starter_consigliato": starter_consigliato,
        "starter_vol_litri": starter_vol_l,
        "starter_dme_g": starter_dme_g,
    }


def calcola_priming(volume_litri, temp_max_ferm=20.0, co2_vols_target=2.4):
    """
    Calcola i grammi di zucchero per priming in bottiglia e la pressione per infustamento (keg).
    """
    t = float(temp_max_ferm or 20.0)
    v_target = float(co2_vols_target or 2.4)
    vol = float(volume_litri or 20.0)

    co2_diss = max(0.6, min(1.8, 1.013 * (0.0101 * (t**2) - 0.285 * t + 2.716)))
    delta_co2 = max(0.0, v_target - co2_diss)

    g_l_saccarosio = round(delta_co2 * 4.0, 2)
    g_l_destrosio = round(delta_co2 * 4.4, 2)
    g_l_dme = round(delta_co2 * 5.8, 2)
    g_l_miele = round(delta_co2 * 5.3, 2)

    p_bar = round(max(0.2, -1.13 + (0.042 * 4.0) + (0.177 * v_target) + (0.0037 * 4.0 * v_target)), 2)
    p_psi = round(p_bar * 14.5038, 1)

    return {
        "co2_target": round(v_target, 1),
        "co2_dissolta": round(co2_diss, 2),
        "delta_co2": round(delta_co2, 2),
        "saccarosio": {
            "grammi_totali": round(g_l_saccarosio * vol),
            "grammi_litro": g_l_saccarosio,
        },
        "destrosio": {
            "grammi_totali": round(g_l_destrosio * vol),
            "grammi_litro": g_l_destrosio,
        },
        "dme": {
            "grammi_totali": round(g_l_dme * vol),
            "grammi_litro": g_l_dme,
        },
        "miele": {
            "grammi_totali": round(g_l_miele * vol),
            "grammi_litro": g_l_miele,
        },
        "keg_4c": {
            "bar": p_bar,
            "psi": p_psi,
        },
    }

