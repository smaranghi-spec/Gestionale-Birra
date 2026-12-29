import hashlib
import hmac
from datetime import datetime
from passlib.context import CryptContext
from sqlalchemy import Column, Integer, String, Float, Text, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from .db import Base

_pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ── AUTH ─────────────────────────────────────────────────────────────────────

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    nome = Column(String, default="")
    ruolo = Column(String, default="birraio")   # admin / birraio
    is_active = Column(Boolean, default=True)
    created_at = Column(String, default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))
    reset_richiesto = Column(Boolean, default=False)

    @staticmethod
    def hash_pw(plain: str) -> str:
        """Hash password con Bcrypt salted (retrocompatibile con verifica SHA-256)."""
        try:
            return _pwd_ctx.hash((plain or "")[:72])
        except Exception:
            return hashlib.sha256((plain or "").encode()).hexdigest()

    def check_pw(self, plain: str) -> bool:
        """Verifica sia i nuovi hash Bcrypt ($2b$/$2a$) sia gli hash storici SHA-256."""
        if not self.password_hash or not plain:
            return False
        if self.password_hash.startswith("$2"):
            try:
                return _pwd_ctx.verify(plain[:72], self.password_hash)
            except Exception:
                return False
        legacy_sha = hashlib.sha256(plain.encode()).hexdigest()
        return hmac.compare_digest(self.password_hash, legacy_sha)


# ── STILI BJCP ────────────────────────────────────────────────────────────────

class Stile(Base):
    __tablename__ = "stili"
    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String, nullable=False)
    linea_guida = Column(String, default="")
    og_min = Column(Float, nullable=True)
    og_max = Column(Float, nullable=True)
    fg_min = Column(Float, nullable=True)
    fg_max = Column(Float, nullable=True)
    ibu_min = Column(Float, nullable=True)
    ibu_max = Column(Float, nullable=True)
    srm_min = Column(Float, nullable=True)
    srm_max = Column(Float, nullable=True)
    ebc_min = Column(Float, nullable=True)
    ebc_max = Column(Float, nullable=True)
    abv_min = Column(Float, nullable=True)
    abv_max = Column(Float, nullable=True)
    ricette = relationship("Ricetta", back_populates="stile")


# ── RICETTE ───────────────────────────────────────────────────────────────────

class Ricetta(Base):
    __tablename__ = "ricette"
    id = Column(Integer, primary_key=True, index=True)
    codice = Column(String, index=True, nullable=True)  # es. RIC-001
    nome = Column(String, nullable=False)
    tipo = Column(String, default="All Grain")
    volume_target_litri = Column(Float, default=20.0)
    efficienza = Column(Float, default=75.0)
    versione = Column(Integer, default=1)
    note = Column(Text, nullable=True)
    stile_id = Column(Integer, ForeignKey("stili.id"), nullable=True)
    profilo_birrificio_id = Column(Integer, ForeignKey("profilo_birrificio.id"), nullable=True)
    profilo_fermentazione_json = Column(Text, nullable=True)
    pubblica = Column(Boolean, default=False)
    stile = relationship("Stile", back_populates="ricette")
    profilo_birrificio = relationship("ProfiloBirrificio", foreign_keys=[profilo_birrificio_id])
    ingredienti = relationship("IngredienteRicetta", back_populates="ricetta", cascade="all, delete-orphan")
    cotte = relationship("Cotta", back_populates="ricetta")
    profilo_acqua = relationship("ProfiloAcqua", back_populates="ricetta", uselist=False, cascade="all, delete-orphan")
    profilo_mash = relationship("ProfiloAmmostamento", back_populates="ricetta", uselist=False, cascade="all, delete-orphan")


class IngredienteRicetta(Base):
    __tablename__ = "ingredienti_ricetta"
    id = Column(Integer, primary_key=True, index=True)
    ricetta_id = Column(Integer, ForeignKey("ricette.id"), nullable=False)
    codice_ingrediente = Column(String, nullable=True)  # SKU es. MAL-001
    nome = Column(String, nullable=False)
    categoria = Column(String, nullable=False)
    quantita = Column(Float, default=0.0)
    unita = Column(String, default="kg")
    note = Column(Text, nullable=True)
    time_min = Column(Integer, nullable=True)
    prezzo_unitario = Column(Float, nullable=True)
    fermentable_type = Column(String, nullable=True)
    yield_percent = Column(Float, nullable=True)
    color_srm = Column(Float, nullable=True)
    alpha_acid = Column(Float, nullable=True)
    hop_use = Column(String, nullable=True)
    hop_form = Column(String, nullable=True)
    attenuation = Column(Float, nullable=True)
    yeast_type = Column(String, nullable=True)
    yeast_form = Column(String, nullable=True)
    misc_type = Column(String, nullable=True)
    misc_use = Column(String, nullable=True)
    numero_lotto = Column(String, nullable=True)
    fornitore_lotto = Column(String, nullable=True)
    data_scadenza_lotto = Column(String, nullable=True)
    ricetta = relationship("Ricetta", back_populates="ingredienti")


class CatalogoIngrediente(Base):
    __tablename__ = "catalogo_ingredienti"
    id = Column(Integer, primary_key=True, index=True)
    codice = Column(String, index=True, nullable=True)  # SKU univoco es. MAL-001
    nome = Column(String, nullable=False)
    categoria = Column(String, nullable=False)
    fermentable_type = Column(String, nullable=True)
    yield_percent = Column(Float, nullable=True)
    color_srm = Column(Float, nullable=True)
    alpha_acid = Column(Float, nullable=True)
    hop_use = Column(String, nullable=True)
    hop_form = Column(String, nullable=True)
    attenuation = Column(Float, nullable=True)
    yeast_type = Column(String, nullable=True)
    yeast_form = Column(String, nullable=True)
    misc_type = Column(String, nullable=True)
    misc_use = Column(String, nullable=True)


class ProfiloAcqua(Base):
    __tablename__ = "profilo_acqua"
    id = Column(Integer, primary_key=True, index=True)
    ricetta_id = Column(Integer, ForeignKey("ricette.id"), unique=True, nullable=False)
    nome = Column(String, default="Custom")
    ca = Column(Float, default=0.0)
    mg = Column(Float, default=0.0)
    na = Column(Float, default=0.0)
    cl = Column(Float, default=0.0)
    so4 = Column(Float, default=0.0)
    hco3 = Column(Float, default=0.0)
    ricetta = relationship("Ricetta", back_populates="profilo_acqua")


class ProfiloAmmostamento(Base):
    __tablename__ = "profilo_ammostamento"
    id = Column(Integer, primary_key=True, index=True)
    ricetta_id = Column(Integer, ForeignKey("ricette.id"), unique=True, nullable=False)
    nome = Column(String, default="Singolo infuso")
    steps_json = Column(Text, default="[]")
    ricetta = relationship("Ricetta", back_populates="profilo_mash")


# ── COTTE ─────────────────────────────────────────────────────────────────────

STATI_COTTA = [
    "pianificata", "brewday", "fermentazione", "secondaria",
    "condizionamento", "imbottigliamento", "maturazione", "pronta", "archiviata",
]


class Cotta(Base):
    __tablename__ = "cotte"
    id = Column(Integer, primary_key=True, index=True)
    ricetta_id = Column(Integer, ForeignKey("ricette.id"), nullable=True)
    nome = Column(String, nullable=False)
    codice = Column(String, nullable=True)
    stato = Column(String, default="pianificata")
    data_brew = Column(String, nullable=True)
    volume_pre_bollitura = Column(Float, nullable=True)
    volume_post_bollitura = Column(Float, nullable=True)
    ph_mash = Column(Float, nullable=True)
    ph_pre_bollitura = Column(Float, nullable=True)
    temp_mash_gradi = Column(Float, nullable=True)
    durata_bollitura_min = Column(Integer, nullable=True)
    efficienza_reale = Column(Float, nullable=True)
    fermentatore = Column(String, nullable=True)
    data_inoculo = Column(String, nullable=True)
    temp_fermentazione = Column(Float, nullable=True)
    og_reale = Column(Float, nullable=True)
    data_travasamento = Column(String, nullable=True)
    temp_secondaria = Column(Float, nullable=True)
    data_imbottigliamento = Column(String, nullable=True)
    tipo_packaging = Column(String, nullable=True)
    volume_imbottigliato = Column(Float, nullable=True)
    carbonatazione_vols = Column(Float, nullable=True)
    priming_sugar_g = Column(Float, nullable=True)
    fg_reale = Column(Float, nullable=True)
    abv_reale = Column(Float, nullable=True)
    colore_visivo = Column(String, nullable=True)
    limpidezza = Column(String, nullable=True)
    note = Column(Text, nullable=True)
    temp_ambiente = Column(Float, nullable=True)
    acqua_totale_litri = Column(Float, nullable=True)
    pressione_bar = Column(Float, nullable=True)
    note_ferm = Column(Text, nullable=True)
    note_cond = Column(Text, nullable=True)
    note_imbott = Column(Text, nullable=True)
    checklist_json = Column(Text, nullable=True, default="{}")
    ricetta = relationship("Ricetta", back_populates="cotte")
    log = relationship("LogCotta", back_populates="cotta", cascade="all, delete-orphan", order_by="LogCotta.timestamp")
    degustazioni = relationship("Degustazione", back_populates="cotta", cascade="all, delete-orphan")
    ingredienti_lotti = relationship("CottaIngredienteLotto", back_populates="cotta", cascade="all, delete-orphan")


class CottaIngredienteLotto(Base):
    """Tracciabilità dei lotti effettivi di materie prime consumati in una cotta."""
    __tablename__ = "cotta_ingredienti_lotti"
    id = Column(Integer, primary_key=True, index=True)
    cotta_id = Column(Integer, ForeignKey("cotte.id"), nullable=False)
    inventario_id = Column(Integer, ForeignKey("inventario.id"), nullable=True)
    codice_ingrediente = Column(String, index=True, nullable=True)  # SKU es. MAL-001
    nome_ingrediente = Column(String, nullable=False)
    categoria = Column(String, nullable=True)
    numero_lotto = Column(String, index=True, nullable=True)
    fornitore = Column(String, nullable=True)
    data_scadenza = Column(String, nullable=True)
    quantita_usata = Column(Float, default=0.0)
    unita = Column(String, default="kg")
    timestamp = Column(String, default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))
    note = Column(Text, nullable=True)
    cotta = relationship("Cotta", back_populates="ingredienti_lotti")
    inventario_item = relationship("InventarioItem", foreign_keys=[inventario_id])


class LogCotta(Base):
    __tablename__ = "log_cotta"
    id = Column(Integer, primary_key=True, index=True)
    cotta_id = Column(Integer, ForeignKey("cotte.id"), nullable=False)
    timestamp = Column(String, nullable=False)
    fase = Column(String, nullable=True)
    tipo = Column(String, nullable=False, default="nota")
    descrizione = Column(String, nullable=False)
    valore = Column(Float, nullable=True)
    unita = Column(String, nullable=True)
    note = Column(Text, nullable=True)
    cotta = relationship("Cotta", back_populates="log")


class Degustazione(Base):
    __tablename__ = "degustazioni"
    id = Column(Integer, primary_key=True, index=True)
    cotta_id = Column(Integer, ForeignKey("cotte.id"), nullable=False)
    data = Column(String, nullable=False)
    degustatore = Column(String, nullable=True)
    # Legacy (vecchio formato semplificato)
    aspetto = Column(Float, nullable=True)
    aroma = Column(Float, nullable=True)
    gusto = Column(Float, nullable=True)
    sensazione = Column(Float, nullable=True)
    voto = Column(Float, nullable=True)
    # Scheda Unionbirrai UBT (50 punti totali)
    # Esame Visivo (max 15)
    limpidezza = Column(Float, nullable=True)
    colore = Column(Float, nullable=True)
    schiuma = Column(Float, nullable=True)
    # Esame Olfattivo (max 15)
    intensita_olfattiva = Column(Float, nullable=True)
    finezza_olfattiva = Column(Float, nullable=True)
    complessita_olfattiva = Column(Float, nullable=True)
    # Esame Gusto-Olfattivo (max 15)
    corpo = Column(Float, nullable=True)
    equilibrio = Column(Float, nullable=True)
    persistenza_gusto_olfattiva = Column(Float, nullable=True)
    # Impressione Generale (max 5)
    impressione_generale = Column(Float, nullable=True)
    # Dettagli descrittivi completi scheda Unionbirrai (UBT) in JSON
    dettagli_ubt = Column(Text, nullable=True)
    note = Column(Text, nullable=True)
    cotta = relationship("Cotta", back_populates="degustazioni")

    @property
    def ubt(self) -> dict:
        if not self.dettagli_ubt:
            return {}
        try:
            import json
            val = json.loads(self.dettagli_ubt)
            return val if isinstance(val, dict) else {}
        except Exception:
            return {}


# ── ATTREZZATURA ──────────────────────────────────────────────────────────────

class Attrezzatura(Base):
    __tablename__ = "attrezzature"
    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String, nullable=False)
    tipo = Column(String, default="generico")
    marca = Column(String, nullable=True)
    modello = Column(String, nullable=True)
    numero_seriale = Column(String, nullable=True)
    capacita_litri = Column(Float, nullable=True)
    ubicazione = Column(String, nullable=True)
    data_acquisto = Column(String, nullable=True)
    ultima_manutenzione = Column(String, nullable=True)
    note = Column(Text, nullable=True)
    attiva = Column(Boolean, default=True)


# ── INVENTARIO ────────────────────────────────────────────────────────────────

class InventarioItem(Base):
    __tablename__ = "inventario"
    id = Column(Integer, primary_key=True, index=True)
    codice = Column(String, index=True, nullable=True)  # codice articolo / SKU
    codice_ingrediente = Column(String, index=True, nullable=True)  # SKU che punta a CatalogoIngrediente
    nome = Column(String, nullable=False)
    categoria = Column(String, default="consumabile")  # consumabile / non_consumabile / ingrediente / chimico / packaging
    tipo_ingrediente = Column(String, nullable=True)    # malto / luppolo / lievito / aroma / altro
    unita = Column(String, default="pz")
    quantita = Column(Float, default=0.0)
    quantita_minima = Column(Float, default=0.0)
    prezzo_unitario = Column(Float, nullable=True)
    fornitore = Column(String, nullable=True)
    numero_lotto = Column(String, nullable=True)
    data_scadenza = Column(String, nullable=True)       # TMC
    # Specifiche per tipo
    alfa_acidi = Column(Float, nullable=True)           # luppoli %
    ibu_teorici = Column(Float, nullable=True)          # luppoli
    attenuazione = Column(Float, nullable=True)         # lieviti %
    flocculazione = Column(String, nullable=True)       # lieviti: alta/media/bassa
    resa_estratto = Column(Float, nullable=True)        # malti %
    colore_ebc = Column(Float, nullable=True)           # malti EBC
    note = Column(Text, nullable=True)
    ultimo_aggiornamento = Column(String, nullable=True)


# ── VENDITE ───────────────────────────────────────────────────────────────────

class Vendita(Base):
    __tablename__ = "vendite"
    id = Column(Integer, primary_key=True, index=True)
    ordine_codice = Column(String, index=True, nullable=True)  # Raggruppa più righe nello stesso ordine
    data = Column(String, nullable=False)
    cliente = Column(String, nullable=True)
    prodotto = Column(String, nullable=False)
    ricetta_id = Column(Integer, ForeignKey("ricette.id"), nullable=True)
    prodotto_finito_id = Column(Integer, nullable=True)
    quantita_litri = Column(Float, nullable=True)
    n_bottiglie = Column(Integer, nullable=True)
    prezzo_euro = Column(Float, nullable=True)
    note = Column(Text, nullable=True)
    stato = Column(String, default="confermata")  # bozza (provvisorio) / confermata


# ── CALENDARIO / PRESENZE ─────────────────────────────────────────────────────

class EventoCalendario(Base):
    __tablename__ = "eventi_calendario"
    id = Column(Integer, primary_key=True, index=True)
    data = Column(String, nullable=False)
    ora = Column(String, nullable=True)
    tipo = Column(String, default="altro")  # cotta / imbottigliamento / pulizia / degustazione / altro
    titolo = Column(String, nullable=False)
    descrizione = Column(Text, nullable=True)
    ricetta_id = Column(Integer, ForeignKey("ricette.id"), nullable=True)
    responsabile = Column(String, nullable=True)
    completato = Column(Boolean, default=False)


class Presenza(Base):
    __tablename__ = "presenze"
    id = Column(Integer, primary_key=True, index=True)
    data = Column(String, nullable=False)
    utente_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    utente_nome = Column(String, nullable=False)
    check_in = Column(String, nullable=True)
    check_out = Column(String, nullable=True)
    ore_totali = Column(Float, nullable=True)
    note = Column(Text, nullable=True)


# ── REGISTRO PULIZIE ──────────────────────────────────────────────────────────

class RegistroPulizie(Base):
    __tablename__ = "registro_pulizie"
    id = Column(Integer, primary_key=True, index=True)
    data = Column(String, nullable=False)
    tipo_pulizia = Column(String, nullable=False)
    luogo = Column(String, nullable=False)
    operatore = Column(String, nullable=True)
    detergente = Column(String, nullable=True)
    note = Column(Text, nullable=True)
    timestamp = Column(String, default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))


class ProfiloBirrificio(Base):
    """Profilo impianto (es. BrewMonk B50) usato per calcolare volumi/efficienza."""
    __tablename__ = "profilo_birrificio"
    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String, nullable=False, default="Impianto principale")
    marca = Column(String, nullable=True)
    modello = Column(String, nullable=True)
    vol_batch_litri = Column(Float, default=50.0)
    vol_preboil_litri = Column(Float, default=57.0)
    vol_mash_litri = Column(Float, default=67.0)
    dead_space_litri = Column(Float, default=3.5)
    perdita_bollitura_pct = Column(Float, default=7.0)
    boil_off_litri_ora = Column(Float, default=2.5)
    trub_loss_litri = Column(Float, default=1.5)
    mash_tun_deadspace_litri = Column(Float, default=1.0)
    assorbimento_grani_l_kg = Column(Float, default=0.96)
    rapporto_mash_l_kg = Column(Float, default=3.0)
    contrazione_termica_pct = Column(Float, default=4.0)
    efficienza_default = Column(Float, default=72.0)
    durata_bollitura_min = Column(Integer, default=60)
    note = Column(Text, nullable=True)
    is_principale = Column(Boolean, default=False)


class ProfiloAcquaPreset(Base):
    """Profili acqua di riferimento per stile (Plzeň, Burton, Dublin…)."""
    __tablename__ = "profilo_acqua_preset"
    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String, nullable=False)
    citta = Column(String, nullable=True)
    stili_consigliati = Column(String, nullable=True)
    ca = Column(Float, default=0.0)
    mg = Column(Float, default=0.0)
    na = Column(Float, default=0.0)
    cl = Column(Float, default=0.0)
    so4 = Column(Float, default=0.0)
    hco3 = Column(Float, default=0.0)
    note = Column(Text, nullable=True)


class PrezzoCache(Base):
    """Cache dei prezzi scraped dai fornitori."""
    __tablename__ = "prezzi_cache"
    id = Column(Integer, primary_key=True, index=True)
    query = Column(String, nullable=False, index=True)
    fornitore = Column(String, nullable=False)
    nome_prodotto = Column(String, nullable=False)
    prezzo = Column(Float, nullable=True)
    url = Column(String, nullable=True)
    aggiornato_il = Column(String, default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))


class OrdineAcquisto(Base):
    """Ordine di acquisto da confermare prima di aggiungere a magazzino."""
    __tablename__ = "ordini_acquisto"
    id = Column(Integer, primary_key=True, index=True)
    data = Column(String, nullable=False, default=lambda: datetime.now().strftime("%Y-%m-%d"))
    fornitore = Column(String, nullable=True)
    stato = Column(String, default="bozza")   # bozza / confermato / ricevuto
    note = Column(Text, nullable=True)
    totale = Column(Float, nullable=True)
    acquirente = Column(String, nullable=True)  # chi ha fatto l'acquisto / speso i soldi
    created_at = Column(String, default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))
    righe = relationship("RigaOrdine", back_populates="ordine", cascade="all, delete-orphan")


class RigaOrdine(Base):
    __tablename__ = "righe_ordine"
    id = Column(Integer, primary_key=True, index=True)
    ordine_id = Column(Integer, ForeignKey("ordini_acquisto.id"), nullable=False)
    nome = Column(String, nullable=False)
    categoria = Column(String, default="ingrediente")
    quantita = Column(Float, default=1.0)
    unita = Column(String, default="kg")
    prezzo_unitario = Column(Float, nullable=True)
    note = Column(String, nullable=True)
    ordine = relationship("OrdineAcquisto", back_populates="righe")


class ProfiloSocio(Base):
    __tablename__ = "profili_soci"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, unique=True)
    nome = Column(String, nullable=False)
    cognome = Column(String, nullable=True)
    email = Column(String, nullable=True)
    telefono = Column(String, nullable=True)
    data_nascita = Column(String, nullable=True)
    codice_fiscale = Column(String, nullable=True)
    anno_iscrizione = Column(Integer, nullable=True)
    quota_annuale = Column(Float, nullable=True)
    quota_versata = Column(Boolean, default=False)
    stato_socio = Column(String, default="attivo")   # attivo / sospeso / uscito
    ruolo_interno = Column(String, nullable=True)    # mastro birraio, tesoriere, ecc.
    note = Column(Text, nullable=True)
    created_at = Column(String, default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))

    user = relationship("User", backref="profilo_socio", foreign_keys=[user_id])


class BrewMonkConfig(Base):
    __tablename__ = "brewmonk_config"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, nullable=False, default="")
    password = Column(String, nullable=False, default="")
    base_url = Column(String, nullable=False, default="https://mybrewmonk.eu")
    attivo = Column(Boolean, default=False)
    ultimo_sync = Column(String, nullable=True)
    note = Column(Text, nullable=True)


class ListaAcquisti(Base):
    """Lista della spesa / acquisti pianificati."""
    __tablename__ = "lista_acquisti"
    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String, nullable=False)
    categoria = Column(String, default="ingrediente")
    quantita = Column(Float, default=1.0)
    unita = Column(String, default="kg")
    fornitore = Column(String, nullable=True)
    priorita = Column(Integer, default=2)  # 1=alta 2=media 3=bassa
    note = Column(Text, nullable=True)
    completato = Column(Boolean, default=False)
    created_at = Column(String, default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)


class AggiuntaCotta(Base):
    """Aggiunte fuori ricetta durante la cotta (infusi, puree, spezie…)."""
    __tablename__ = "aggiunte_cotta"
    id = Column(Integer, primary_key=True, index=True)
    cotta_id = Column(Integer, ForeignKey("cotte.id"), nullable=False)
    nome = Column(String, nullable=False)
    tipo = Column(String, default="infuso")  # infuso / purea / spezia / frutta / altro
    quantita = Column(Float, nullable=True)
    unita = Column(String, default="g")
    fase = Column(String, default="fermentazione")
    timestamp = Column(String, default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))
    note = Column(Text, nullable=True)
    cotta = relationship("Cotta", backref="aggiunte")


class RicettaModalita(Base):
    """Modalità di una ricetta: 'catalogo' (da elenco) o 'magazzino'."""
    __tablename__ = "ricetta_modalita"
    id = Column(Integer, primary_key=True, index=True)
    ricetta_id = Column(Integer, ForeignKey("ricette.id"), unique=True, nullable=False)
    modalita = Column(String, default="catalogo")  # catalogo / magazzino
    convertita_il = Column(String, nullable=True)
    ricetta = relationship("Ricetta", backref="modalita_info", uselist=False)


# ── PRODOTTI FINITI ───────────────────────────────────────────────────────────

class ProdottoFinito(Base):
    """Magazzino prodotto finito: bottiglie/fusti imbottigliati da una cotta."""
    __tablename__ = "prodotti_finiti"
    id = Column(Integer, primary_key=True, index=True)
    cotta_id = Column(Integer, ForeignKey("cotte.id"), nullable=True)
    codice = Column(String, nullable=True)             # SKU Articolo Finito: PF-001, PF-002...
    nome = Column(String, nullable=False)
    codice_lotto = Column(String, nullable=True)       # Lotto confezionamento: L-COT-2026-001-330
    formato_ml = Column(Integer, default=750)          # 330 / 500 / 750 / 1000 / fusto
    tipo_packaging = Column(String, default="bottiglia")  # bottiglia / fusto / lattina
    n_pezzi_iniziali = Column(Integer, default=0)
    n_pezzi_disponibili = Column(Integer, default=0)
    data_imbottigliamento = Column(String, nullable=True)
    data_scadenza = Column(String, nullable=True)
    prezzo_vendita = Column(Float, nullable=True)      # € per pezzo
    note = Column(Text, nullable=True)
    stato = Column(String, default="disponibile")      # disponibile / esaurito / archiviato
    created_at = Column(String, default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))
    cotta = relationship("Cotta", backref="prodotti_finiti")


# ── COSTI FISSI ───────────────────────────────────────────────────────────────

class CostoFisso(Base):
    """Costi fissi del birrificio (energia, affitto, attrezzatura…) per calcolo breakeven."""
    __tablename__ = "costi_fissi"
    id = Column(Integer, primary_key=True, index=True)
    categoria = Column(String, nullable=False)          # energia / affitto / personale / attrezzatura / altro
    descrizione = Column(String, nullable=False)
    importo = Column(Float, nullable=False, default=0.0)
    periodicita = Column(String, default="mensile")    # mensile / annuale / per_cotta
    attivo = Column(Boolean, default=True)


# ── IMPOSTAZIONI ──────────────────────────────────────────────────────────────

class Impostazioni(Base):
    __tablename__ = "impostazioni"
    chiave = Column(String, primary_key=True, index=True)
    valore = Column(String, nullable=True)
    note = Column(Text, nullable=True)


# ── PROCEDURE OPERATIVE DI LAVORAZIONE (SOP) ──────────────────────────────────

class ProceduraOperativa(Base):
    """Procedure Operative Standard (SOP / HACCP / Istruzioni di Lavorazione)."""
    __tablename__ = "procedure_operative"
    id = Column(Integer, primary_key=True, index=True)
    codice = Column(String, index=True, nullable=False)        # es. SOP-01
    titolo = Column(String, nullable=False)
    fase = Column(String, default="brewday")                   # pianificata / brewday / fermentazione / secondaria / condizionamento / imbottigliamento / pulizia
    revisione = Column(String, default="Rev. 1.0")
    scopo = Column(Text, nullable=True)
    dpi_attrezzature = Column(Text, nullable=True)
    parametri_critici = Column(Text, nullable=True)            # es. "pH 5.2-5.5 | T Strike 72°C"
    steps_json = Column(Text, default="[]")                    # Lista JSON di step operativi [{titolo, descrizione, punto_critico}]
    attiva = Column(Boolean, default=True)
    updated_at = Column(String, default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))


# ── DATABASE FONTI SCIENTIFICHE PER RISOLUZIONE PROBLEMI ──────────────────────

class FonteScientifica(Base):
    """Database di fonti scientifiche e letteratura birraria per diagnostica e risoluzione problemi."""
    __tablename__ = "fonti_scientifiche"
    id = Column(Integer, primary_key=True, index=True)
    codice = Column(String, index=True, nullable=False)        # es. SCI-01
    problema = Column(String, index=True, nullable=False)      # es. "Diacetile (aroma di burro / popcorn)"
    categoria = Column(String, default="off_flavor")           # off_flavor / fermentazione / ammostamento / luppolatura / stabilita / microbiologia
    fase = Column(String, default="fermentazione")             # brewday / fermentazione / condizionamento / imbottigliamento / degustazione
    gravita = Column(String, default="alta")                   # critica / alta / media / bassa
    composto_chimico = Column(String, nullable=True)           # es. "2,3-Butanedione (VDK) · Soglia 0.02–0.15 mg/L"
    sintomi = Column(Text, nullable=True)                      # Sintomi sensoriali, analitici o di processo
    cause_scientifiche = Column(Text, nullable=True)           # Meccanismo biochimico / microbiologico / termodinamico
    soluzione_immediata = Column(Text, nullable=True)          # Azioni correttive sul lotto in corso
    prevenzione = Column(Text, nullable=True)                  # Interventi preventivi su ricetta / SOP / impianto
    parametri_soglia = Column(String, nullable=True)           # Valori critici quantitativi
    fonte_titolo = Column(String, nullable=False)              # Titolo articolo scientifico o manuale
    fonte_autori = Column(String, nullable=True)               # Autori e anno
    fonte_rivista = Column(String, nullable=True)              # Rivista / Editore (JASBC, JIB, MBAA TQ, VLB, ecc.)
    doi_url = Column(String, nullable=True)                    # DOI o URL ufficiale della fonte
    livello_evidenza = Column(String, default="Peer-Reviewed") # Peer-Reviewed / Standard ASBC-EBC / Manuale Tecnico / Nota Birrificio
    tags = Column(String, nullable=True)                       # Parole chiave separate da virgola per ricerca e RAG AI
    created_at = Column(String, default=lambda: datetime.now().strftime("%Y-%m-%d %H:%M"))


