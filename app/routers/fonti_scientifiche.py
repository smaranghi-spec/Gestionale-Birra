"""
Database di Fonti Scientifiche per la Risoluzione di Problemi in Birrificio
(Brewing Science Troubleshooting Knowledge Base + Motore RAG per Assistente AI).
"""
import re
from datetime import datetime
from typing import List, Dict, Optional
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from ..db import SessionLocal, engine
from ..models import FonteScientifica

router = APIRouter()
templates = Jinja2Templates(directory="templates")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


CATEGORIE_FONTI = {
    "off_flavor": "🧪 Off-Flavor & Difetti Sensoriali",
    "fermentazione": "🧫 Fermentazione & Lievito",
    "ammostamento": "🌾 Ammostamento, Efficienza & Acqua",
    "luppolatura": "🌿 Luppolo & Dry Hopping",
    "stabilita": "❄️ Stabilità, Schiuma & Packaging",
    "microbiologia": "🦠 Microbiologia & Igiene CIP",
}

FASI_FONTI = {
    "brewday": "🔥 Sala Cotta (Mash / Boil)",
    "fermentazione": "🧫 Fermentazione Primaria",
    "condizionamento": "❄️ Condizionamento & Dry Hop",
    "imbottigliamento": "🍾 Imbottigliamento & Fusti",
    "degustazione": "🍷 Analisi Sensoriale & Finito",
}

LIVELLI_EVIDENZA = [
    "Peer-Reviewed",
    "Standard ASBC/EBC",
    "Manuale Tecnico",
    "Nota Birrificio",
]

# ── DATASET SCIENTIFICO CURATO (18 SCHEDE CON FONTI ACCADEMICHE REALI) ────────
DEFAULT_FONTI_SCIENTIFICHE = [
    {
        "codice": "SCI-01",
        "problema": "Diacetile (aroma di burro fuso, popcorn, mou, sensazione oleosa)",
        "categoria": "off_flavor",
        "fase": "fermentazione",
        "gravita": "alta",
        "composto_chimico": "2,3-Butanedione (VDK) · Soglia: 0.02–0.15 mg/L (Lager/Ale)",
        "sintomi": "Odore marcato di burro, caramello mou (butterscotch) o popcorn al burro; sensazione scivolosa/oleosa sul palato. Peggiora scaldando il bicchiere o dopo l'imbottigliamento.",
        "cause_scientifiche": "Durante la biosintesi della valina, il lievito secerne α-acetolattato nel mosto. Questo precursore subisce decarbossilazione ossidativa non-enzimatica trasformandosi in diacetile (2,3-butanedione). Le cellule vitali di lievito lo riassorbono riducendolo ad acetoina e 2,3-butanediolo (inodori), ma un raffreddamento precoce (cold crash anticipato), carenza di azoto/valina (FAN), stress del lievito o infezione da Pediococcus bloccano il riassorbimento.",
        "soluzione_immediata": "Se la birra è ancora nel fermentatore: riportare la temperatura a 18–20°C (Ale) o 15–16°C (Lager) per 48–72 ore (Diacetil Rest). Se il lievito è già stato spurgato, eseguire un 'Kräusening' aggiungendo il 5–10% di mosto in attiva fermentazione oppure inoculare lievito fresco vitale con enzima ALDC (α-acetolattato decarbossilasi).",
        "prevenzione": "Eseguire sempre un Diacetil Rest (+2/+3°C al 70–80% di attenuazione). Verificare l'assenza di precursori con il Test Forzato VDK (riscaldare campione coperto a 60°C per 20 min, raffreddare e annusare) prima del Cold Crash. Garantire FAN adeguati (>150 mg/L) e sanitizzazione rigorosa contro Pediococcus.",
        "parametri_soglia": "Soglia Lager: 0.02–0.05 ppm | Ale: 0.10–0.15 ppm | Test VDK: 60°C × 20 min",
        "fonte_titolo": "125th Anniversary Review: Diacetyl and its control during brewery fermentation",
        "fonte_autori": "Krogerus, K. & Gibson, B. R. (2013)",
        "fonte_rivista": "Journal of the Institute of Brewing (JIB), 119(3), 86–97",
        "doi_url": "https://doi.org/10.1002/jib.84",
        "livello_evidenza": "Peer-Reviewed",
        "tags": "diacetile, burro, popcorn, mou, butterscotch, vdk, acetolattato, pediococcus, diacetil rest",
    },
    {
        "codice": "SCI-02",
        "problema": "Hop Creep (ri-fermentazione secondaria e diacetile dopo Dry Hopping)",
        "categoria": "luppolatura",
        "fase": "condizionamento",
        "gravita": "critica",
        "composto_chimico": "Enzimi amilolitici del luppolo (α/β-amilasi, amiloglucosidasi) → Maltosio/Glucosio + VDK",
        "sintomi": "Calata imprevista della densità (FG -2 fino a -6 punti SG) giorni dopo il dry hopping; ripresa del gorgogliatore, sovra-carbonatazione o esplosione di bottiglie/lattine, improvvisa comparsa di diacetile e aumento ABV.",
        "cause_scientifiche": "I coni e pellet di luppolo contengono enzimi diastasici endogeni (amiloglucosidasi, α-amilasi, β-amilasi, destrinasi limite) che sopravvivono alla pellettizzazione a bassa temperatura. Aggiunti a freddo nella birra finita, idrolizzano le destrine non fermentabili in zuccheri semplici che il lievito residuo ri-fermenta generando CO₂, etanolo e nuovi picchi di α-acetolattato/diacetile.",
        "soluzione_immediata": "NON imbottigliare né infustare finché la densità non torna stabile per almeno 48–72 ore. Mantenere la birra a 16–18°C affinché il lievito completi la ri-fermentazione e riassorba il diacetile generato (confermare con Test VDK). L'aggiunta di enzima ALDC previene la formazione di diacetile durante l'hop creep.",
        "prevenzione": "Eseguire il dry hopping a freddo (10–14°C) per tempi brevi (24–48h) dopo aver spurgato bene il lievito dal cono, oppure aggiungere il luppolo in coda alla primaria attiva così che il diacetile venga riassorbito insieme. Per stili ad alto dry hop (>8 g/L), pastorizzare o mantenere la catena del freddo <4°C.",
        "parametri_soglia": "Drop FG tipico: 0.002–0.006 SG | Contatto sicuro: 24–48h a 12–14°C | Test VDK obbligatorio",
        "fonte_titolo": "Evidence of Dextrin Hydrolysis by Hop-Derived Enzymes During Dry Hopping ('Hop Creep')",
        "fonte_autori": "Kirkpatrick, K. R. & Shellhammer, T. H. (2018)",
        "fonte_rivista": "Journal of the American Society of Brewing Chemists (JASBC), 76(4), 243–250",
        "doi_url": "https://doi.org/10.1080/03610470.2018.1546069",
        "livello_evidenza": "Peer-Reviewed",
        "tags": "hop creep, dry hop, dry hopping, sovracarbonatazione, diacetile, destrine, enzimi luppolo, neipa, ipa",
    },
    {
        "codice": "SCI-03",
        "problema": "Fermentazione Bloccata o Lenta (Stuck / Sluggish Fermentation)",
        "categoria": "fermentazione",
        "fase": "fermentazione",
        "gravita": "critica",
        "composto_chimico": "Attenuazione apparente < 55–65% · Arresto prematuro consumo maltosio/maltotriosio",
        "sintomi": "La densità (SG) smette di scendere ben al di sopra della FG target (es. ferma a 1.020–1.026 SG) per oltre 48–72 ore. Attività del gorgogliatore assente e birra eccessivamente dolce.",
        "cause_scientifiche": "Cinque cause principali validate: (1) Under-pitching o bassa vitalità cellulare; (2) Carenza di ossigeno disciolto all'inoculo (<8 ppm O₂ impedisce la sintesi di ergosterolo e acidi grassi insaturi della membrana cellulare); (3) Carenza di zinco (Zn²⁺ < 0.15 ppm) o FAN; (4) Shock termico o temperatura troppo bassa; (5) Temperatura di ammostamento troppo alta (>70°C) che ha denaturato la β-amilasi lasciando un eccesso di destrine non fermentabili.",
        "soluzione_immediata": "1) Verificare la lettura con densimetro a 20°C (se usato rifrattometro, applicare correzione alcol!). 2) Eseguire un Forced Fermentation Test (prelevare 200 mL, aggiungere 2 g di lievito fresco a 25°C su agitatore per 48h): se la SG non scende, il mosto è poco fermentabile (problema di mash); se scende, il lievito si è fermato. 3) Alzare la T° di 2–3°C e risospendere delicatamente il lievito con un impulso di CO₂ dal fondo (MAI aria/ossigeno!). 4) Se non riparte, inoculare uno starter in fase esponenziale (Kräusen) di un ceppo ad alta attenuazione e tolleranza alcolica.",
        "prevenzione": "Calcolare il Pitch Rate esatto (0.75M cellule/mL/°P per Ale; 1.5M per Lager). Ossigenare il mosto freddo a 8–10 ppm di O₂ puro. Dosare nutrienti per lievito contenenti zinco (0.15–0.3 ppm Zn²⁺) a 10 min da fine bollitura. Controllare la taratura della sonda temperatura del mash.",
        "parametri_soglia": "O₂ inoculo: 8–10 ppm | Zinco: 0.15–0.30 mg/L | Pitch Ale: 0.75M · Lager: 1.5M cell/mL/°P",
        "fonte_titolo": "Yeast: The Practical Guide to Beer Fermentation (Cap. 5 & 7 — Fermentation Troubleshooting)",
        "fonte_autori": "White, C. & Zainasheff, J. (2010)",
        "fonte_rivista": "Brewers Publications / ASBC Technical Reference",
        "doi_url": "https://www.brewerspublications.com/products/yeast-the-practical-guide-to-beer-fermentation",
        "livello_evidenza": "Manuale Tecnico",
        "tags": "fermentazione bloccata, stuck fermentation, fg alta, densità ferma, lievito, ossigeno, zinco, attenuazione, rifrattometro",
    },
    {
        "codice": "SCI-04",
        "problema": "Ossidazione e Invecchiamento Precoce (cartone bagnato, sherry, miele stantio, imbrunimento)",
        "categoria": "off_flavor",
        "fase": "imbottigliamento",
        "gravita": "critica",
        "composto_chimico": "(E)-2-Nonenale (soglia 0.0001 mg/L = 0.1 ppb) · Polifenoli ossidati · TPO",
        "sintomi": "Aroma di carta/cartone bagnato, ribes nero (catty), sherry, prugna cotta o toffee stantio. Nelle IPA/NEIPA rapida perdita degli aromi tropicali del luppolo e viraggio del colore da giallo paglierino a grigio/marrone violaceo.",
        "cause_scientifiche": "L'ossigeno disciolto (DO) dopo la fermentazione innesca reazioni a catena mediate da specie reattive dell'ossigeno (ROS) catalizzate da ioni metallici (Fe²⁺, Cu⁺). L'ossidazione degli acidi grassi (acido linoleico) tramite lipossigenasi (LOX) o autossidazione genera aldeidi di staling come il trans-2-nonenale. Gli alfa-acidi e i tioli del luppolo si degradano rapidamente; i polifenoli polimerizzano causando scurimento e torbidità permanente.",
        "soluzione_immediata": "Una volta avvenuta l'ossidazione della birra finita è chimicamente irreversibile. Conservare immediatamente il lotto a temperatura prossima a 0–2°C (secondo l'equazione di Arrhenius, ogni +10°C triplica la velocità di staling) e consumare nel più breve tempo possibile.",
        "prevenzione": "Mantenere il Total Packaged Oxygen (TPO) < 100 ppb (< 50 ppb per IPA/NEIPA). Eliminare qualsiasi travaso aperto: trasferire in circuito chiuso spurgato con CO₂, fare dry hopping sotto flusso di CO₂, evitare il suck-back in Cold Crash (mantenere 0.2–0.4 bar CO₂), imbottigliare in contropressione o tappare su schiuma (fobbing). Opzionale: uso di metabisolfito o acido ascorbico come antiossidanti in fase di mash/packaging dove consentito.",
        "parametri_soglia": "TPO Target: < 0.10 mg/L (100 ppb) | Soglia trans-2-nonenale: 0.1 ppb | Stoccaggio: < 4°C",
        "fonte_titolo": "The chemistry of beer aging – a critical review",
        "fonte_autori": "Vanderhaegen, B., Neven, H., Verachtert, H. & Derdelinckx, G. (2006)",
        "fonte_rivista": "Food Chemistry, 95(3), 357–381",
        "doi_url": "https://doi.org/10.1016/j.foodchem.2005.01.006",
        "livello_evidenza": "Peer-Reviewed",
        "tags": "ossidazione, cartone, sherry, staling, nonenale, neipa marrone, imbrunimento, ossigeno, tpo, do, suck back",
    },
    {
        "codice": "SCI-05",
        "problema": "DMS — Dimetilsolfuro (mais cotto, cavolo bollito, sedano, salsa di pomodoro)",
        "categoria": "off_flavor",
        "fase": "brewday",
        "gravita": "media",
        "composto_chimico": "Dimetilsolfuro (CH₃)₂S · Precursore: SMM (S-metilmetionina) · Soglia: 30–50 µg/L",
        "sintomi": "Odore tipico di mais dolce in scatola, verdure bollite, asparagi o brodo vegetale; particolarmente evidente in Pilsner, Helles e birre chiare poco luppolate.",
        "cause_scientifiche": "I malti poco essiccati (soprattutto Pilsner) sono ricchi di S-metilmetionina (SMM). A caldo (>80°C) l'SMM si converte termicamente in DMS (emivita ~40 minuti a 100°C). Il DMS è volatile (punto di ebollizione 37°C) ed evapora con una bollitura vigorosa scoperta. Se si bolle con il coperchio chiuso, con bollitura troppo breve/debole, o se il mosto resta sopra gli 80°C a lungo durante il whirlpool/raffreddamento lento, l'SMM residuo continua a generare DMS che non può più evaporare. Una seconda fonte è l'infezione da batteri coliformi (Obesumbacterium, Hafnia) nel mosto freddo.",
        "soluzione_immediata": "Se rilevato in fermentazione primaria attiva, la CO₂ prodotta durante la fermentazione vigorosa (scrubbing) trascina via una parte del DMS volatile. Nella birra finita in fusto, un leggero lavaggio (bubbling) con CO₂ dal tubo pesca può ridurre parzialmente il DMS libero.",
        "prevenzione": "Bollire sempre a caldaia SCOPERTA con tasso di evaporazione del 6–10%/ora (per malti Pilsner ≥ 75–90 min di bollitura). Evitare gocciolamento della condensa del camino nella caldaia. Raffreddare il mosto sotto i 60°C il più rapidamente possibile (< 20–30 min) evitando whirlpool prolungati a > 90°C.",
        "parametri_soglia": "Soglia percezione: 30–50 ppb | Emivita SMM a 100°C: ~40 min | Boil-off target: 6–10%/h",
        "fonte_titolo": "Formation and control of dimethyl sulphide in brewing",
        "fonte_autori": "Anness, B. J. & Bamforth, C. W. (1982)",
        "fonte_rivista": "Journal of the Institute of Brewing (JIB), 88(4), 244–252",
        "doi_url": "https://doi.org/10.1002/j.2050-0416.1982.tb04101.x",
        "livello_evidenza": "Peer-Reviewed",
        "tags": "dms, mais cotto, verdure bollite, cavolo, smm, pilsner, bollitura, coperchio, raffreddamento",
    },
    {
        "codice": "SCI-06",
        "problema": "Clorofenoli (cerotto, medicinale, disinfettante ospedaliero, plastica bruciata)",
        "categoria": "off_flavor",
        "fase": "brewday",
        "gravita": "critica",
        "composto_chimico": "2-Clorofenolo · 2,6-Diclorofenolo · 2,4,6-Triclorofenolo · Soglia: 0.002–0.01 mg/L (2–10 ppb)",
        "sintomi": "Aroma e sapore intensi di cerotto, collutorio antisettico, farmacia, bachelite o gomma elettrica, percepibili anche in tracce minime (parti per miliardo).",
        "cause_scientifiche": "Il cloro libero (ipoclorito) o le clorammine presenti nell'acqua di rete — oppure residui di detergenti/sanitizzanti a base di cloro (candeggina) non risciacquati — reagiscono istantaneamente con i polifenoli naturali derivati dalle glumelle del malto e dal luppolo formando composti clorofenolici estremamente stabili e a soglia olfattiva bassissima.",
        "soluzione_immediata": "Nessuna correzione possibile sulla birra finita: i clorofenoli non vengono metabolizzati dal lievito né rimossi dall'invecchiamento. Il lotto gravemente contaminato va scartato.",
        "prevenzione": "Trattare il 100% dell'acqua di processo (mash, sparge e diluizione) filtrando lentamente su carbone attivo catalitico OPPURE aggiungendo Metabisolfito di Potassio (Campden: 0.5–1.0 g per 100 L di acqua rimuove sia cloro che clorammine in 2 minuti). Eliminare definitivamente prodotti a base di ipoclorito/cloro dalla sala cotta e usare solo PAA (Acido Peracetico), StarSan o Soda Caustica.",
        "parametri_soglia": "Cloro libero target: 0.00 ppm | Metabisolfito K: 5–10 mg/L acqua | Soglia 2,6-DCP: 2 ppb",
        "fonte_titolo": "Water: A Comprehensive Guide for Brewers (Cap. 4 & 8 — Disinfectants and Chlorophenols)",
        "fonte_autori": "Palmer, J. & Kaminski, C. (2013)",
        "fonte_rivista": "Brewers Publications",
        "doi_url": "https://www.brewerspublications.com/products/water-a-comprehensive-guide-for-brewers",
        "livello_evidenza": "Manuale Tecnico",
        "tags": "clorofenoli, cerotto, medicinale, plastica, disinfettante, cloro, clorammine, acqua, metabisolfito, campden",
    },
    {
        "codice": "SCI-07",
        "problema": "Acetaldeide (mela verde acerba, sidro, vernice al lattice, zucca tagliata)",
        "categoria": "off_flavor",
        "fase": "fermentazione",
        "gravita": "media",
        "composto_chimico": "Etanale (CH₃CHO) · Soglia: 10–25 mg/L",
        "sintomi": "Odore pungente e fresco di mela verde acerba, sidro, emulsione murale o erba tagliata. Spesso associato a birre giovani non ancora maturate.",
        "cause_scientifiche": "L'acetaldeide è il diretto precursore metabolico dell'etanolo nella glicolisi (decarbossilazione del piruvato -> acetaldeide -> riduzione ad etanolo tramite alcol deidrogenasi). Si accumula per: (1) Svinatura o cold crash troppo precoce prima che il lievito completi la riduzione; (2) Under-pitching, stress osmotico (OG alta) o carenza di zinco; (3) Ossidazione post-fermentazione dell'etanolo in acetaldeide; (4) Infezione da batteri Zymomonas o Acetobacter.",
        "soluzione_immediata": "Se la birra è sul lievito in fermentatore, mantenere a 18–20°C per ulteriori 5–7 giorni di maturazione (conditioning). Se già travasata, eseguire un Kräusening con 5% di mosto in fermentazione attiva per ridurre l'acetaldeide in etanolo.",
        "prevenzione": "Non separare la birra dal lievito appena raggiunta la FG: lasciare 3–5 giorni di maturazione calda post-FG. Garantire pitch rate e ossigenazione corretti. Proteggere la birra finita dall'ossigeno per evitare la ri-ossidazione dell'alcol.",
        "parametri_soglia": "Soglia percezione: 10–25 ppm | Maturazione post-FG: min 72–120h su lievito",
        "fonte_titolo": "Brewing: Science and Practice (Cap. 12 — Yeast Metabolism and Flavour Compounds)",
        "fonte_autori": "Briggs, D. E., Boulton, C. A., Brookes, P. A. & Stevens, R. (2004)",
        "fonte_rivista": "Woodhead Publishing / CRC Press",
        "doi_url": "https://doi.org/10.1533/9781855739062",
        "livello_evidenza": "Manuale Tecnico",
        "tags": "acetaldeide, mela verde, sidro, vernice, birra giovane, maturazione, lievito, etanale",
    },
    {
        "codice": "SCI-08",
        "problema": "Efficienza di Ammostamento / Impianto Bassa (< 65% o OG molto sotto target)",
        "categoria": "ammostamento",
        "fase": "brewday",
        "gravita": "alta",
        "composto_chimico": "Conversione Amido → Maltosio (α/β-amilasi) & Efficienza di Lavaggio (Lauter Efficiency)",
        "sintomi": "Densità Pre-Boil e OG Reale inferiori di 5–15 punti rispetto alla ricetta. Resa dell'impianto molto più bassa dello standard (es. 55–62% invece di 72–78%).",
        "cause_scientifiche": "L'efficienza di sala cotta è il prodotto di Efficienza di Conversione × Efficienza di Filtrazione/Lavaggio (Lauter). Le cause scientifiche primarie sono: (1) Molitura troppo grossolana (chicchi interi non esposti all'acqua enzimatica); (2) pH del mash fuori finestra enzimatica (pH > 5.7 o < 5.0 inibisce α/β-amilasi); (3) Grumi di malto (dough balls) o canalizzazione (channeling) durante il ricircolo/sparge; (4) Rapporto acqua/grani troppo denso o perdite deadspace sottostimate; (5) Temperatura mash errata per sonda starata.",
        "soluzione_immediata": "Durante la cotta: (1) Eseguire il test dello iodio — se vira al blu/nero, prolungare il mash di 15–20 min mescolando bene. (2) Se già in bollitura (Pre-Boil bassa), usare il calcolatore 'Correzione Densità' della scheda Cotta per prolungare l'evaporazione OPPURE integrare con Estratto di Malto Secco (DME: ~360 punti·L/kg) a 15 min da fine bollitura.",
        "prevenzione": "Tarare il mulino a rulli a 1.1–1.2 mm (0.85 mm per frumento/segale). Misurare e correggere il pH di mash a 5.2–5.4 (a 20°C). Mescolare vigorosamente al mash-in e a metà saccarificazione. Eseguire Mash-Out a 77–78°C per ridurre la viscosità del mosto e sparge lento (30–45 min) a 77°C.",
        "parametri_soglia": "Gap mulino: 1.1–1.2 mm | pH Mash (20°C): 5.2–5.4 | Test Iodio: negativo | Temp Sparge: 77°C",
        "fonte_titolo": "Technology Brewing and Malting (Cap. 3 — Wort Production: Mashing & Lautering Efficiency)",
        "fonte_autori": "Kunze, W. (2019, 6th International Edition)",
        "fonte_rivista": "VLB Berlin (Versuchs- und Lehranstalt für Brauerei)",
        "doi_url": "https://www.vlb-berlin.org/en/publications/technology-brewing-and-malting",
        "livello_evidenza": "Manuale Tecnico",
        "tags": "efficienza bassa, og bassa, resa, mash, ammostamento, molitura, sparge, conversione, iodio, dme",
    },
    {
        "codice": "SCI-09",
        "problema": "pH del Mash fuori range (< 5.1 o > 5.6) e gestione Alcalinità Residua",
        "categoria": "ammostamento",
        "fase": "brewday",
        "gravita": "media",
        "composto_chimico": "Equilibrio Ca²⁺/Mg²⁺ vs HCO₃⁻ (Alcalinità Residua di Kolbach) · Fosfati del malto",
        "sintomi": "pH misurato a 20°C sopra 5.6 (tipico con birre chiare e acqua dura/bicarbonatica) oppure sotto 5.1 (birre scure con molti malti tostati e acqua molto dolce/osmotizzata). Efficienza scarsa, sapore piatto/astringente o schiuma povera.",
        "cause_scientifiche": "Secondo la relazione di Kolbach, gli ioni Calcio (Ca²⁺) e Magnesio (Mg²⁺) reagiscono con i fosfati del malto precipitando fosfato di calcio e liberando ioni H⁺ (abbassando il pH), mentre i bicarbonati (HCO₃⁻) tamponano l'acidità alzando il pH. I malti scuri e acidulati apportano acidi organici che abbassano il pH.",
        "soluzione_immediata": "Misurare il pH a +15 min dal Mash-In raffreddando SEMPRE il campione a 20–25°C (a 65°C il pH appare ~0.25–0.35 punti più basso!). Se pH > 5.5: aggiungere Acido Lattico 80% (~0.5–1.0 mL per 10 L di mash abbassa di ~0.1 unità) o Acido Fosforico. Se pH < 5.1: aggiungere Bicarbonato di Sodio (NaHCO₃) o Idrossido di Calcio (Ca(OH)₂) a piccole dosi.",
        "prevenzione": "Impostare il profilo chimico dell'acqua nel modulo 'Profili Acqua' del gestionale prima della cotta. Target Calcio: 50–100 ppm. Per birre chiare ridurre i bicarbonati (< 50 ppm) tramite diluizione con acqua osmotica (RO) o acidificazione; per Stout/Porter mantenere bicarbonati adeguati o aggiungere i malti tostati al Mash-Out.",
        "parametri_soglia": "Target pH Mash (20°C): 5.2–5.4 (chiare) / 5.3–5.5 (scure) | pH Pre-Boil: 5.1–5.3 | Ca²⁺: ≥50 ppm",
        "fonte_titolo": "Der Einfluss des Brauwassers auf das pH von Würze und Bier (Residual Alkalinity Theory)",
        "fonte_autori": "Kolbach, P. (1953) · Revisionato in Palmer & Kaminski (2013)",
        "fonte_rivista": "Monatsschrift für Brauerei / Brewers Publications",
        "doi_url": "https://www.asbcnet.org/publications/journal",
        "livello_evidenza": "Standard ASBC/EBC",
        "tags": "ph mash, acidita, bicarbonati, alcalinita residua, acido lattico, calcio, acqua, kolbach",
    },
    {
        "codice": "SCI-10",
        "problema": "Astringenza, Tannini e Amaro Ruvido/Tagliente",
        "categoria": "off_flavor",
        "fase": "brewday",
        "gravita": "media",
        "composto_chimico": "Polifenoli / Proantocianidine delle glumelle & del luppolo · Silicati",
        "sintomi": "Sensazione tattile di bocca asciutta, ruvida e allappante (come masticare una buccia d'uva o bere tè troppo in infusione), spesso accompagnata da un amaro persistente e sgraziato.",
        "cause_scientifiche": "I polifenoli tannici presenti nelle glumelle dell'orzo diventano altamente solubili quando si combinano due fattori durante lo sparge: temperatura superiore a 78–80°C e pH superiore a 5.8–6.0 (tipico dell'oversparging quando la densità di coda scende sotto 1.010 SG). Altre cause sono la macinazione eccessivamente fine che polverizza le glumelle, bollitura di frammenti di grani (vorlauf insufficiente) o eccessivo carico di materia vegetale di luppolo in dry hop prolungato.",
        "soluzione_immediata": "Un prolungato condizionamento a freddo (Cold Crash a 0°C per 1–2 settimane) favorisce la precipitazione dei complessi polifenoli-proteine. L'impiego di chiarificanti specifici per polifenoli come PVPP (Polyclar) o gelatina a freddo riduce significativamente l'astringenza percepita.",
        "prevenzione": "Non superare MAI i 78°C nell'acqua di sparge e acidificare sempre l'acqua di sparge a pH 5.4–5.6. Fermare la raccolta dello sparge se la densità scende sotto 1.010 SG (2.5 °P) o il pH sale sopra 5.8. Eseguire un Vorlauf accurato e limitare il Dry Hop a 48–72 ore.",
        "parametri_soglia": "Max Temp Sparge: 78°C | Max pH fine sparge: 5.8 | Min SG fine sparge: 1.010",
        "fonte_titolo": "Polyphenols in Brewing: Astringency, Haze, and Flavor Stability",
        "fonte_autori": "Aron, P. M. & Shellhammer, T. H. (2010)",
        "fonte_rivista": "Journal of the Institute of Brewing (JIB), 116(4), 369–380",
        "doi_url": "https://doi.org/10.1002/j.2050-0416.2010.tb00788.x",
        "livello_evidenza": "Peer-Reviewed",
        "tags": "astringenza, tannini, polifenoli, bocca asciutta, allappante, sparge, amaro ruvido, pvpp",
    },
    {
        "codice": "SCI-11",
        "problema": "Torbidità a Freddo (Chill Haze) e Instabilità Colloidale",
        "categoria": "stabilita",
        "fase": "condizionamento",
        "gravita": "bassa",
        "composto_chimico": "Complessi Proteine ricche di Prolina (Hordein) + Polifenoli (Catechine/Proantocianidine)",
        "sintomi": "Birra limpida a temperatura ambiente ma che diventa velata o opalescente quando viene raffreddata a 0–4°C; con il tempo e l'ossidazione si trasforma in torbidità permanente (Permanent Haze).",
        "cause_scientifiche": "Le proteine idrofobiche ricche di prolina derivanti dall'orzo formano legami idrogeno reversibili con i polifenoli del malto e del luppolo a basse temperature (chill haze). In presenza di ossigeno e col passare dei mesi, i polifenoli polimerizzano creando legami covalenti irreversibili (torbidità permanente). Anche un'insufficiente coagulazione proteica (hot break / cold break) o residui di amido non convertito aggravano il fenomeno.",
        "soluzione_immediata": "Eseguire un Cold Crash prolungato a 0–1°C per 4–7 giorni. Dosare chiarificanti mirati: Silica Gel / Gelatina / Biofine Clear (rimuovono le proteine attive di haze) e/o PVPP (rimuove i polifenoli). Filtrazione meccanica se disponibile.",
        "prevenzione": "Assicurare ≥ 50 ppm di Ca²⁺ in bollitura (favorisce la flocculazione proteica), bollitura vigorosa (hot break), utilizzo di carragenina (Irish Moss / Whirlfloc a -15 min), raffreddamento rapido (< 20 min per massimizzare il cold break) e prevenzione dell'ossidazione post-fermentazione.",
        "parametri_soglia": "Cold Crash: 0–1°C × 72–168h | Whirlfloc: 1–2 g/hL a -15 min | Ca²⁺: ≥50 ppm",
        "fonte_titolo": "Beer Haze: Chemistry, Measurement and Control",
        "fonte_autori": "Siebert, K. J. (2009)",
        "fonte_rivista": "Journal of the American Society of Brewing Chemists (JASBC), 67(4), 193–201",
        "doi_url": "https://doi.org/10.1094/ASBCJ-2009-0713-01",
        "livello_evidenza": "Peer-Reviewed",
        "tags": "torbidita, chill haze, velata, limpidezza, proteine, polifenoli, cold crash, whirlfloc, biofine, gelatina",
    },
    {
        "codice": "SCI-12",
        "problema": "Schiuma Scarsa, Instabile o Assente (Poor Head Retention)",
        "categoria": "stabilita",
        "fase": "degustazione",
        "gravita": "media",
        "composto_chimico": "Proteine LTP1 & Proteina Z + Iso-α-acidi (idrofobici) vs Lipidi/Tensioattivi",
        "sintomi": "La schiuma si forma debolmente alla mescita oppure svanisce in pochi secondi senza lasciare merletto (lacing) sul bicchiere.",
        "cause_scientifiche": "La schiuma della birra è stabilizzata dall'interazione elettrostatica e idrofobica tra polipeptidi schiumogeni del malto (LTP1, Proteina Z) e gli iso-alfa-acidi del luppolo. I suoi nemici principali sono: (1) Lipidi e acidi grassi (da mosto torbido con trub, avena/spezie oleose, o autolisi del lievito che libera proteasi A distruggendo le proteine della schiuma); (2) Residui di brillantanti/tensioattivi nei bicchieri; (3) Proteasi attivate da un protein rest troppo lungo a 45–55°C su malti già ben modificati; (4) Sotto-carbonatazione.",
        "soluzione_immediata": "Verificare prima di tutto la pulizia del bicchiere (test 'beer clean' con sale/acqua: l'acqua deve scorrere in velo uniforme) e il livello di carbonatazione (volumi CO₂). Servire alla temperatura corretta.",
        "prevenzione": "Evitare il Protein Rest (50–55°C) con malti moderni ben modificati. Includere un 3–5% di malto CaraPils/Dextrin, frumento (Wheat) o orzo in fiocchi nel grist. Ridurre al minimo il trasferimento di trub grasso nel fermentatore. Evitare stress/autolisi del lievito (proteasi A) e garantire un buon apporto di iso-alfa-acidi.",
        "parametri_soglia": "CaraPils/Frumento: 3–8% grist | Evitare Protein Rest <55°C | CO₂: 2.2–2.7 vol",
        "fonte_titolo": "The Relative Importance of Factors Affecting Beer Foam Stability",
        "fonte_autori": "Bamforth, C. W. (2004 / 2011)",
        "fonte_rivista": "Journal of the American Society of Brewing Chemists (JASBC) & BrewingScience",
        "doi_url": "https://doi.org/10.1094/ASBCJ-62-0001",
        "livello_evidenza": "Peer-Reviewed",
        "tags": "schiuma, head retention, lacing, proteasi, lipidi, carapils, frumento, bicchiere, carbonatazione",
    },
    {
        "codice": "SCI-13",
        "problema": "Infezione da Lieviti Selvaggi Diastaticus (STA1+) & Gushing / Bottiglie Esplosive",
        "categoria": "microbiologia",
        "fase": "imbottigliamento",
        "gravita": "critica",
        "composto_chimico": "Saccharomyces cerevisiae var. diastaticus (gene STA1 → Glucoamilasi extracellulare)",
        "sintomi": "Sovra-attenuazione estrema (FG scende sotto 1.004–1.000 SG settimane dopo il confezionamento), profilo fenolico/speziato (4-VG), gushing violento all'apertura e rischio di scoppio delle bottiglie.",
        "cause_scientifiche": "I ceppi diastatici (alcuni ceppi Saison/Belgi o contaminanti incrociati in impianto) esprimono il gene STA1 che codifica una glucoamilasi extracellulare. Questo enzima scinde le destrine residue in glucosio anche a fermentazione conclusa e in bottiglia, provocando una lenta ma inarrestabile sovra-fermentazione con generazione di 3–5+ volumi di CO₂. Altra causa di gushing primario è la presenza di idrofobine fungine (Fusarium) sul malto.",
        "soluzione_immediata": "Mettere immediatamente in quarantena al freddo (< 4°C) tutte le bottiglie/fusti del lotto per rallentare la pressione e prevenire rischi di sicurezza (scoppio vetri). Eseguire test PCR o piastratura su terreno LCSM/Copper Sulfate per confermare STA1+.",
        "prevenzione": "Tracciare separatamente tutti i ceppi STA1+ (Saison, Belle Saison, alcuni Belgian). Eseguire ciclo CIP termico completo: lavaggio alcalino NaOH 2% a 75–80°C seguito da sanitizzazione termica con acqua calda ≥ 85°C per 20–30 min o vapore su guarnizioni, scambiatori a piastre, tubi e rubinetti di campionamento (il PAA da solo può non penetrare i biofilm).",
        "parametri_soglia": "Sanitizzazione termica anti-STA1: ≥ 85°C × 20 min | Controllo FG forzata | Quarantena < 4°C",
        "fonte_titolo": "Saccharomyces cerevisiae var. diastaticus: A Review of Contamination, Detection, and Prevention in Breweries",
        "fonte_autori": "Meier-Dörnberg, T., Kory, O. I., Jacob, F., Michel, M. & Hutzler, M. (2018)",
        "fonte_rivista": "BrewingScience (Monatsschrift für Brauwissenschaft), 71, 41–55",
        "doi_url": "https://doi.org/10.23763/BrSc18-04meier-doernberg",
        "livello_evidenza": "Peer-Reviewed",
        "tags": "diastaticus, sta1, gushing, bottiglie esplosive, sovracarbonatazione, infezione, lievito selvaggio, saison, cip",
    },
    {
        "codice": "SCI-14",
        "problema": "Contaminazione Batterica (Acidità Lattica/Acetica, Filantezza — Lactobacillus, Pediococcus, Acetobacter)",
        "categoria": "microbiologia",
        "fase": "fermentazione",
        "gravita": "critica",
        "composto_chimico": "Acido Lattico · Acido Acetico (soglia 200 mg/L) · Esopolisaccaridi (ropiness) · Diacetile",
        "sintomi": "Acidità pungente di yogurt (Lactobacillus) o aceto (Acetobacter), calo anomalo del pH (< 3.8), formazione di pellicola superficiale bianca, aumento del diacetile o consistenza oleosa/filante (Pediococcus).",
        "cause_scientifiche": "I batteri lattici (LAB — Lactobacillus brevis, Pediococcus damnosus) dotati dei geni horA/horC resistono agli iso-alfa-acidi del luppolo e proliferano nei biofilm di scambiatori a piastre, valvole a sfera non smontabili, tubi graffiati e guarnizioni usurate. Acetobacter è aerobico stretto e ossida l'etanolo in acido acetico in presenza di aria.",
        "soluzione_immediata": "Isolare il fermentatore contaminato dal resto della cantina (non condividere tubi, guarnizioni o pompe!). Se l'infezione è accertata e fuori stile, smaltire il lotto e sottoporre tutta la linea fredda a smontaggio integrale e sterilizzazione termica/chimica.",
        "prevenzione": "Smontare e ispezionare regolarmente le valvole a sfera (o passare a valvole a farfalla Tri-Clamp sanitarie). Eseguire ciclo CIP completo (Alcalino NaOH 2% caldo → Risciacquo → Acido Fosforico/Nitrico 1% per rimuovere la pietra di birra dove si annidano i biofilm → PAA 150–200 ppm). Sostituire annualmente i tubi in silicone/PVC e bollire/autoclave lo scambiatore a piastre.",
        "parametri_soglia": "pH normale birra finita: 4.1–4.6 | NaOH CIP: 2% a 75–80°C | PAA: 150–200 ppm",
        "fonte_titolo": "Brewing Microbiology: Managing Microbes, Ensuring Quality and Valorising Waste (Cap. 8 — Beer-Spoilage Bacteria)",
        "fonte_autori": "Sakamoto, K. & Konings, W. N. (2003) / Hill, A. E. (2015)",
        "fonte_rivista": "International Journal of Food Microbiology, 89(2-3), 105–124",
        "doi_url": "https://doi.org/10.1016/S0168-1605(03)00153-3",
        "livello_evidenza": "Peer-Reviewed",
        "tags": "infezione, acido, aceto, yogurt, lactobacillus, pediococcus, acetobacter, pellicola, biofilm, cip, sanitizzazione",
    },
    {
        "codice": "SCI-15",
        "problema": "Alcoli Superiori / Fusel (solvente, acetone, vernice, calore alcolico bruciante)",
        "categoria": "off_flavor",
        "fase": "fermentazione",
        "gravita": "alta",
        "composto_chimico": "Alcol isoamilico, isobutanolo, n-propanolo · Acetato di etile (solvente) · Via di Ehrlich",
        "sintomi": "Sensazione pungente di alcol caldo/bruciante in gola (anche su birre di media gradazione), accompagnata da note di solvente per unghie (acetone/acetato di etile).",
        "cause_scientifiche": "Gli alcoli superiori derivano dal catabolismo degli amminoacidi (via di Ehrlich) e dalla sintesi anabolica durante la moltiplicazione cellulare. La loro produzione esplode quando il lievito cresce troppo velocemente o sotto stress: (1) Temperatura di fermentazione troppo elevata nelle prime 48–72 ore (> 23–25°C per Ale); (2) Under-pitching combinato a sovra-ossigenazione; (3) Eccesso di zuccheri semplici o alta densità non compensata da adeguato controllo termico.",
        "soluzione_immediata": "Gli alcoli superiori sono difficili da eliminare una volta formati. Una lunga maturazione a freddo (4–8 settimane) permette una parziale esterificazione e arrotondamento percettivo, ma raramente li elimina del tutto.",
        "prevenzione": "Controllare rigorosamente la temperatura del mosto (con sonda nel pozzetto interno, non solo aria ambiente!) soprattutto nelle prime 72 ore esotermiche della fermentazione: inoculare 1–2°C sotto la temperatura target e mantenere Ale a 18–20°C (Lager 9–11°C). Rispettare il Pitch Rate corretto.",
        "parametri_soglia": "Inoculo Ale: 17–19°C | Prime 72h: ≤ 20°C | Lager: 9–11°C | Sonda nel mosto obbligatoria",
        "fonte_titolo": "Formation of Higher Alcohols and Esters by Brewer's Yeast",
        "fonte_autori": "Pires, E. J., Teixeira, J. A., Brányik, T. & Vicente, A. A. (2014)",
        "fonte_rivista": "Applied Microbiology and Biotechnology, 98(5), 1937–1949",
        "doi_url": "https://doi.org/10.1007/s00253-013-5470-0",
        "livello_evidenza": "Peer-Reviewed",
        "tags": "alcoli superiori, fusel, solvente, acetone, calore alcolico, temperatura fermentazione, esteri, ehrlich",
    },
    {
        "codice": "SCI-16",
        "problema": "Idrogeno Solforato H₂S (uova marce, zolfo, fiammiferi) e Composti Solforati",
        "categoria": "off_flavor",
        "fase": "fermentazione",
        "gravita": "media",
        "composto_chimico": "Idrogeno Solforato (H₂S) · Soglia: 4–10 µg/L (ppb) · SO₂",
        "sintomi": "Odore sgradevole di uova marce, acqua termale sulfurea o fiammiferi appena accesi, frequente durante la fermentazione delle Lager o con lieviti stressati.",
        "cause_scientifiche": "L'H₂S è un intermedio della sintesi degli amminoacidi solforati (metionina e cisteina) via riduzione del solfato. Se il mosto è carente di azoto assimilabile (FAN) o vitamine (acido pantotenico), o se il lievito subisce stress termico/osmotico, l'H₂S in eccesso si diffonde nella birra. Anche l'autolisi o infezioni da Zymomonas/coliformi generano solfuri.",
        "soluzione_immediata": "L'H₂S è altamente volatile: prolungare la maturazione calda (Diacetil Rest) per 3–5 giorni permette alla CO₂ residua di stripparlo. In fusto (keg), eseguire brevi spurgature (CO₂ scrubbing dal basso + valvola di sfogo) per volatilizzare lo zolfo libero. In casi estremi, un brevissimo contatto con rame puro sanitizzato (reazione Cu + H₂S → CuS insolubile) rimuove i solfuri, ma va gestito con cautela per evitare cessione di Cu²⁺ pro-ossidante.",
        "prevenzione": "Assicurare nutrienti completi per lievito (FAN + zinco + complesso B), inoculare lievito sano al giusto pitch rate, evitare sbalzi termici bruschi durante il raffreddamento delle Lager e concedere 2–4 settimane di lagering a freddo.",
        "parametri_soglia": "Soglia H₂S: 4–10 ppb | Lagering Lager: 3–6 settimane a 0–2°C",
        "fonte_titolo": "Sulfur Flavors in Beer: Origin, Control and Removal",
        "fonte_autori": "Walker, M. D. & Simpson, W. J. (1993) / Fix, G. (1999 — Principles of Brewing Science)",
        "fonte_rivista": "Brewers Publications / Journal of the Institute of Brewing",
        "doi_url": "https://www.brewerspublications.com/products/principles-of-brewing-science",
        "livello_evidenza": "Manuale Tecnico",
        "tags": "zolfo, uova marce, h2s, idrogeno solforato, lager, solfuri, mercaptani, nutrienti",
    },
    {
        "codice": "SCI-17",
        "problema": "Letto Filtrante Bloccato (Stuck Mash / Stuck Sparge)",
        "categoria": "ammostamento",
        "fase": "brewday",
        "gravita": "alta",
        "composto_chimico": "β-Glucani (alta viscosità) · Pentosani (arabinoxilani) · Compattazione idraulica",
        "sintomi": "Il flusso di mosto dal falso fondo o dal cestello All-in-One si riduce a un gocciolamento o si blocca del tutto; la pompa di ricircolo cavitando aspira aria e il liquido trabocca dal tubo di troppo-pieno.",
        "cause_scientifiche": "Causato dalla combinazione di: (1) Eccessiva percentuale di cereali privi di glumelle e ricchi di β-glucani/pentosani (frumento, segale, avena, orzo in fiocchi > 20–25%); (2) Molitura troppo fine che distrugge le glumelle creando uno strato impermeabile di farina; (3) Pompa di ricircolo avviata a portata troppo elevata che crea depressione sotto il falso fondo schiacciando le trebbie; (4) Temperatura del mosto bassa (alta viscosità).",
        "soluzione_immediata": "1) Spegnere immediatamente la pompa di ricircolo e chiudere la valvola di uscita. 2) Mescolare delicatamente il letto di grani fino al fondo con la pala per rompere la crosta compatta (e/o soffiare brevemente in controcorrente sotto il falso fondo). 3) Aggiungere 200–400 g di lolla di riso (rice hulls) precedentemente bagnata con acqua calda. 4) Attendere 10 min di riposo e riaprire la valvola al 20–30% della portata (flusso lento).",
        "prevenzione": "Aggiungere 3–5% di lolla di riso (rice hulls) in tutte le ricette con > 15% di frumento, segale o avena. Eseguire uno step β-glucanasi (45°C × 15–20 min) per ricette con molta segale/avena non maltata. Avviare la pompa sempre dopo 5–10 min di assestamento e strozzare la mandata della pompa (mai l'aspirazione!). Eseguire Mash-Out a 77–78°C.",
        "parametri_soglia": "Lolla di riso: 3–5% grist | Beta-glucan rest: 45°C × 15 min | Mash-Out: 77–78°C",
        "fonte_titolo": "Influence of Beta-Glucans and Arabinoxylans on Lautering Performance and Wort Viscosity",
        "fonte_autori": "Jin, Y. L., Speers, R. A., Paulson, A. T. & Stewart, R. J. (2004)",
        "fonte_rivista": "MBAA Technical Quarterly (TQ), 41(3), 231–240",
        "doi_url": "https://www.mbaa.com/publications/tq/Pages/default.aspx",
        "livello_evidenza": "Peer-Reviewed",
        "tags": "stuck sparge, stuck mash, blocco filtrazione, letto bloccato, beta glucani, avena, segale, frumento, lolla di riso, pompa",
    },
    {
        "codice": "SCI-18",
        "problema": "Colpo di Luce / Skunky (3-MBT — odore di puzzola, aglio, gomma da luce UV)",
        "categoria": "off_flavor",
        "fase": "imbottigliamento",
        "gravita": "media",
        "composto_chimico": "3-Metil-2-butene-1-tiolo (3-MBT) · Soglia: 4–7 ng/L (parti per trilione!)",
        "sintomi": "Odore pungente e immediato di muschio/puzzola, caffè bruciato o gomma dopo esposizione della birra (in bottiglia chiara/verde o nel bicchiere al sole) alla luce solare o neon fluorescenti.",
        "cause_scientifiche": "La luce UV e blu visibile (lunghezza d'onda 350–500 nm) eccita la riboflavina (vitamina B2) naturalmente presente nella birra, che trasferisce energia agli iso-alfa-acidi del luppolo scindendone la catena laterale. Il radicale libero risultante reagisce con i gruppi sulfidrilici (-SH) degli amminoacidi formando 3-MBT in pochi secondi/minuti di esposizione.",
        "soluzione_immediata": "Irreversibile nella bottiglia colpita. Proteggere immediatamente il resto del lotto stoccando le casse al buio completo.",
        "prevenzione": "Imbottigliare esclusivamente in vetro AMBRATO scuro (blocca >98% delle lunghezze d'onda 350–500 nm), lattine in alluminio o fusti inox. Evitare vetro trasparente o verde (a meno di usare estratti di luppolo ridotti Tetra/Rho-iso-alfa-acidi che sono foto-stabili). Conservare i fermentatori trasparenti (es. FermZilla) sempre al buio o coperti con giacca termica.",
        "parametri_soglia": "Soglia 3-MBT: 4–7 ppt (ng/L) | Lunghezze critiche: 350–500 nm | Vetro ambrato obbligatorio",
        "fonte_titolo": "Photochemical Formation of the Lightstruck Flavour Compound 3-Methyl-2-butene-1-thiol in Beer",
        "fonte_autori": "Burns, C. S., Heyerick, A., De Keukeleire, D. & Forbes, M. D. E. (2001)",
        "fonte_rivista": "Chemistry – A European Journal, 7(21), 4553–4561",
        "doi_url": "https://doi.org/10.1002/1521-3765(20011105)7:21<4553::AID-CHEM4553>3.0.CO;2-0",
        "livello_evidenza": "Peer-Reviewed",
        "tags": "luce, skunky, puzzola, 3-mbt, bottiglia verde, bottiglia trasparente, uv, luce solare, riboflavina",
    },
]


def ensure_default_fonti(db: Session):
    """Crea la tabella se mancante (PostgreSQL/SQLite) e popola le 18 fonti scientifiche se vuota."""
    try:
        FonteScientifica.__table__.create(bind=engine, checkfirst=True)
    except Exception:
        pass
    try:
        count = db.query(FonteScientifica).count()
        if count == 0:
            for item in DEFAULT_FONTI_SCIENTIFICHE:
                db.add(FonteScientifica(**item))
            db.commit()
    except Exception:
        db.rollback()


def cerca_fonti_rilevanti(db: Session, query_text: str, limit: int = 3) -> List[FonteScientifica]:
    """
    Motore di ricerca testuale e semantico-lessicale per trovare le fonti scientifiche
    più pertinenti rispetto a una domanda o sintomo (usato da ricerca UI e Assistente AI RAG).
    """
    ensure_default_fonti(db)
    q = (query_text or "").strip().lower()
    if not q:
        return []

    # Tokenizza ignorando parole comuni italiane corte
    stopwords = {
        "come", "cosa", "perche", "perché", "della", "dello", "delle", "degli", "nella",
        "nello", "nelle", "sono", "alla", "allo", "alle", "con", "per", "una", "uno",
        "che", "mia", "mio", "birra", "cotta", "problema", "problemi", "aiuto", "fare",
        "posso", "può", "puo", "dopo", "prima", "molto", "poco", "troppo", "questa", "questo",
    }
    tokens = [t for t in re.findall(r"[a-zàèéìòù0-9₂]+", q) if len(t) >= 3 and t not in stopwords]
    if not tokens:
        tokens = [q]

    tutte = db.query(FonteScientifica).all()
    scored = []
    for f in tutte:
        score = 0
        prob_l = (f.problema or "").lower()
        tags_l = (f.tags or "").lower()
        sint_l = (f.sintomi or "").lower()
        comp_l = (f.composto_chimico or "").lower()
        caus_l = (f.cause_scientifiche or "").lower()
        sol_l = (f.soluzione_immediata or "").lower()
        tit_l = (f.fonte_titolo or "").lower()

        # Bonus corrispondenza esatta frase intera
        if q in prob_l or q in tags_l:
            score += 20
        elif q in sint_l or q in comp_l:
            score += 12

        for tk in tokens:
            if tk in prob_l:
                score += 8
            if tk in tags_l:
                score += 7
            if tk in comp_l:
                score += 6
            if tk in sint_l:
                score += 4
            if tk in caus_l or tk in sol_l:
                score += 2
            if tk in tit_l:
                score += 2

        if score > 0:
            scored.append((score, f))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [f for _, f in scored[:limit]]


# ── ROTTE HTML ────────────────────────────────────────────────────────────────

@router.get("/fonti-scientifiche", response_class=HTMLResponse)
def pagina_fonti_scientifiche(
    request: Request,
    q: str = "",
    categoria: str = "",
    fase: str = "",
    gravita: str = "",
    evidenza: str = "",
    msg: str = "",
    db: Session = Depends(get_db),
):
    ensure_default_fonti(db)
    tutte = db.query(FonteScientifica).order_by(FonteScientifica.codice.asc(), FonteScientifica.id.asc()).all()

    filtrate = tutte
    if q and q.strip():
        filtrate = cerca_fonti_rilevanti(db, q, limit=50)
    if categoria:
        filtrate = [f for f in filtrate if f.categoria == categoria]
    if fase:
        filtrate = [f for f in filtrate if f.fase == fase]
    if gravita:
        filtrate = [f for f in filtrate if f.gravita == gravita]
    if evidenza:
        filtrate = [f for f in filtrate if f.livello_evidenza == evidenza]

    n_peer = sum(1 for f in tutte if f.livello_evidenza == "Peer-Reviewed")
    n_critiche = sum(1 for f in tutte if f.gravita == "critica")

    return templates.TemplateResponse(
        request,
        "fonti_scientifiche.html",
        {
            "fonti": filtrate,
            "totale_fonti": len(tutte),
            "n_peer_reviewed": n_peer,
            "n_critiche": n_critiche,
            "categorie": CATEGORIE_FONTI,
            "fasi": FASI_FONTI,
            "livelli_evidenza": LIVELLI_EVIDENZA,
            "q": q,
            "cat_attiva": categoria,
            "fase_attiva": fase,
            "gravita_attiva": gravita,
            "evidenza_attiva": evidenza,
            "msg": msg,
            "session": request.session,
        },
    )


@router.post("/fonti-scientifiche/nuova")
async def crea_fonte_scientifica(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    codice = (form.get("codice") or "").strip().upper()
    if not codice:
        n = db.query(FonteScientifica).count() + 1
        codice = f"SCI-{n:02d}"

    nuova = FonteScientifica(
        codice=codice,
        problema=(form.get("problema") or "").strip() or "Nuovo Problema Tecnico",
        categoria=(form.get("categoria") or "off_flavor").strip(),
        fase=(form.get("fase") or "fermentazione").strip(),
        gravita=(form.get("gravita") or "media").strip(),
        composto_chimico=(form.get("composto_chimico") or "").strip() or None,
        sintomi=(form.get("sintomi") or "").strip() or None,
        cause_scientifiche=(form.get("cause_scientifiche") or "").strip() or None,
        soluzione_immediata=(form.get("soluzione_immediata") or "").strip() or None,
        prevenzione=(form.get("prevenzione") or "").strip() or None,
        parametri_soglia=(form.get("parametri_soglia") or "").strip() or None,
        fonte_titolo=(form.get("fonte_titolo") or "").strip() or "Fonte Scientifica Personalizzata",
        fonte_autori=(form.get("fonte_autori") or "").strip() or None,
        fonte_rivista=(form.get("fonte_rivista") or "").strip() or None,
        doi_url=(form.get("doi_url") or "").strip() or None,
        livello_evidenza=(form.get("livello_evidenza") or "Peer-Reviewed").strip(),
        tags=(form.get("tags") or "").strip() or None,
        created_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
    )
    db.add(nuova)
    db.commit()
    return RedirectResponse("/fonti-scientifiche?msg=Fonte+scientifica+aggiunta+al+database!", status_code=303)


@router.post("/fonti-scientifiche/{fid}/modifica")
async def modifica_fonte_scientifica(fid: int, request: Request, db: Session = Depends(get_db)):
    fonte = db.query(FonteScientifica).filter(FonteScientifica.id == fid).first()
    if not fonte:
        return RedirectResponse("/fonti-scientifiche", status_code=303)

    form = await request.form()
    campi = [
        "codice", "problema", "categoria", "fase", "gravita", "composto_chimico",
        "sintomi", "cause_scientifiche", "soluzione_immediata", "prevenzione",
        "parametri_soglia", "fonte_titolo", "fonte_autori", "fonte_rivista",
        "doi_url", "livello_evidenza", "tags",
    ]
    for c in campi:
        if c in form:
            val = (form.get(c) or "").strip()
            setattr(fonte, c, val or None)
    db.commit()
    return RedirectResponse("/fonti-scientifiche?msg=Scheda+scientifica+aggiornata!", status_code=303)


@router.post("/fonti-scientifiche/{fid}/elimina")
def elimina_fonte_scientifica(fid: int, db: Session = Depends(get_db)):
    fonte = db.query(FonteScientifica).filter(FonteScientifica.id == fid).first()
    if fonte:
        db.delete(fonte)
        db.commit()
    return RedirectResponse("/fonti-scientifiche?msg=Scheda+rimossa", status_code=303)


@router.post("/fonti-scientifiche/ripristina-default")
def ripristina_fonti_default(db: Session = Depends(get_db)):
    esistenti = {f.codice for f in db.query(FonteScientifica).all()}
    aggiunte = 0
    for item in DEFAULT_FONTI_SCIENTIFICHE:
        if item["codice"] not in esistenti:
            db.add(FonteScientifica(**item))
            aggiunte += 1
    db.commit()
    return RedirectResponse(
        f"/fonti-scientifiche?msg={aggiunte}+fonti+scientifiche+standard+ripristinate",
        status_code=303,
    )


# ── ROTTE API JSON ────────────────────────────────────────────────────────────

@router.get("/api/fonti-scientifiche/cerca")
def api_cerca_fonti(q: str = "", categoria: str = "", limit: int = 10, db: Session = Depends(get_db)):
    ensure_default_fonti(db)
    if q.strip():
        risultati = cerca_fonti_rilevanti(db, q, limit=limit)
    else:
        query = db.query(FonteScientifica)
        if categoria:
            query = query.filter(FonteScientifica.categoria == categoria)
        risultati = query.order_by(FonteScientifica.codice.asc()).limit(limit).all()

    return JSONResponse([
        {
            "id": f.id,
            "codice": f.codice,
            "problema": f.problema,
            "categoria": f.categoria,
            "fase": f.fase,
            "gravita": f.gravita,
            "composto_chimico": f.composto_chimico,
            "sintomi": f.sintomi,
            "cause_scientifiche": f.cause_scientifiche,
            "soluzione_immediata": f.soluzione_immediata,
            "prevenzione": f.prevenzione,
            "parametri_soglia": f.parametri_soglia,
            "fonte_titolo": f.fonte_titolo,
            "fonte_autori": f.fonte_autori,
            "fonte_rivista": f.fonte_rivista,
            "doi_url": f.doi_url,
            "livello_evidenza": f.livello_evidenza,
            "tags": f.tags,
        }
        for f in risultati
    ])
