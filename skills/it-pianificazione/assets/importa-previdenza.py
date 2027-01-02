#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
importa-previdenza.py — importa i dati previdenziali REALI e li trasforma in parametri di pianificazione.

Legge due file (il secondo è opzionale):
  1. l'estratto conto contributivo INPS in formato XML (scaricabile dal portale INPS)
  2. lo storico movimenti del fondo pensione complementare in CSV (export del fondo)

e produce:
  - anzianità contributiva (settimane/anni), retribuzioni imponibili per anno
  - la RICOSTRUZIONE del montante contributivo INPS (contributi × aliquota, rivalutati
    con i tassi di capitalizzazione ufficiali ISTAT — variazione media quinquennale del PIL nominale)
  - montante del fondo pensione per comparto (quote nette × ultimo NAV), stima del mix azionario,
    versamenti per anno e per fonte (iscritto / azienda / TFR)
  - un'INDICAZIONE di sigma_h, la volatilità annua del reddito da lavoro, dalle variazioni reali tra anni pieni
    consecutivi dell'estratto, con intervallo P10-P90 (solo se ci sono almeno 8 variazioni) e gli anni
    esclusi per motivo (parziali, con disoccupazione, prima del 1996, senza indice dei prezzi, al
    massimale, anomali)
  - un blocco di PARAMETRI PRONTI per proiezione-inps.py e montecarlo-pensione.py: con --json li leggono
    con --from, oppure si passano con --set

Uso:
    python importa-previdenza.py estratto_inps.xml [storico_fondo.csv] [--anonimo] [--set NOME=VALORE] [--json FILE]
    (--help elenca le costanti sovrascrivibili, per esempio ALIQUOTA_COMPUTO=0.25 per la Gestione Separata)

Con --anonimo non stampa intestatario e data di nascita (l'età resta, arrotondata all'anno): utile
quando l'output finisce in chat o in un documento condiviso.

ONESTÀ METODOLOGICA
- La ricostruzione del montante è un'approssimazione (±qualche %): l'estratto conto elenca i
  contributi ma non li capitalizza. La tabella dei tassi copre 1996-2026; finché il tasso dell'anno
  in corso non è pubblicato (l'ISTAT lo comunica in ottobre-novembre), il montante al 31/12 dell'anno
  scorso non è ancora rivalutato per quest'anno, e un avviso lo dice (i contributi dell'anno, per
  legge, si rivalutano solo dall'anno dopo).
  Il valore ESATTO è nel servizio "La mia pensione futura" sul portale INPS: se lo hai, usa quello.
- Solo il sistema contributivo: le retribuzioni prima del 1996 appartengono alla quota retributiva
  (L. 335/1995 art. 1 c. 12-13), che lo script non calcola; restano fuori dal montante e un avviso
  lo dice.
- L'indicazione di sigma_h è una stima di massima, non una misura. Quanta parte delle variazioni resta e
  quanta rientra non si ricava da un solo estratto: il report dà due indicazioni, con la quota che resta al
  20% (QUOTA_PERMANENTE, la media misurata su famiglie americane) e al 40% (QUOTA_PERMANENTE_ALTA, quanto danno al
  più i dati INPS sui dipendenti privati italiani, per eccesso). Il valore vero sta plausibilmente in mezzo;
  l'intervallo non conta questa ipotesi. Il parametro pronto è quello al 20%. Chi ha pochi premi ha una
  parte permanente più alta, chi ne ha molti più bassa. L'estratto dà il lordo, non il netto: l'indicazione è leggermente per eccesso. Il passaggio
  a part-time con 52 settimane entra nella stima; due datori nello stesso anno si sommano; un cambio con un
  periodo scoperto rende l'anno parziale ed esce, con le due variazioni che lo toccano. Escono anche gli anni
  con disoccupazione indennizzata (NASpI, mobilità…): la perdita del lavoro è già nella probabilità di
  disoccupazione. Si riconoscono dal tipo di contribuzione della riga (TIPI_DISOCCUPAZIONE): è EURISTICA, le
  etichette vere dell'estratto possono essere diverse. Chi ha avuto periodi di disoccupazione controlli la riga
  «Anni esclusi». Le altre contribuzioni figurative entrano con la retribuzione riportata, salvo l'anno
  anomalo. Una variazione annua oltre il 50% ha un avviso: una riga doppia o degli arretrati gonfiano
  l'indicazione. È il passato, non il futuro: dopo un cambio di lavoro o di settore non descrive il reddito
  che ti aspetta.
- La stima del mix azionario del fondo è EURISTICA (dal nome del comparto): verificala sulla
  nota informativa del fondo.
"""

import csv
import datetime
import math
import random
import statistics
import xml.etree.ElementTree as ET
from collections import defaultdict

from motore_bootstrap import cli, errore, numero, pct, scrivi_json

# ============================== PARAMETRI ==============================

ALIQUOTA_COMPUTO = 0.33   # aliquota di computo IVS dipendenti (artigiani e commercianti 0,24; gestione separata 0,25, sul 26,07% versato)
ANNO_CORRENTE = None      # anno a cui si ferma la ricostruzione del montante: None = l'anno di oggi. Si fissa con
                          # --set ANNO_CORRENTE=2026 per ripetere un conto; l'età resta calcolata sulla data di oggi

# Tassi di capitalizzazione del montante (L. 335/1995 art. 1 c. 8-9: variazione media quinquennale
# del PIL nominale calcolata dall'ISTAT, mai sotto 1 dal DL 65/2015 art. 5, con recupero sugli anni
# successivi, tranne per il 2014).
# Convenzione: TASSO[X] rivaluta al 31/12/X il montante accumulato fino al 31/12/(X-1); vale per le
# pensioni con decorrenza dall'anno X+1. Le tabelle INPS etichettano lo stesso valore col 31/12/(X-1).
# Tassi ISTAT 1996-2026: nota ISTAT prot. 2582754/26 del 16/10/2026 (lavoro.gov.it), con la serie
# allegata — Verificato: 2026-11. Regola del minimo e del recupero: DL 65/2015 — Verificato: 2026-10.
# I valori applicati da INPS per 2014, 2021 e 2022 (minimo e recupero) vengono dai messaggi INPS
# 840/2024 e 707/2026, letti in copia.
TASSI_CAPITALIZZAZIONE = {
    1996: 1.062054,   # rivaluta il montante al 31/12/1995, che nel contributivo è zero (INPS pubblica dal 1997)
    1997: 1.055871, 1998: 1.053597, 1999: 1.056503, 2000: 1.051781, 2001: 1.047781,
    2002: 1.043698, 2003: 1.041614, 2004: 1.039272, 2005: 1.040506, 2006: 1.035386,
    2007: 1.033937, 2008: 1.034625, 2009: 1.033201, 2010: 1.017935, 2011: 1.016165,
    2012: 1.011344, 2013: 1.001643,
    2014: 1.000000,   # ISTAT 0,998073: minimo a 1, senza recupero (DL 65/2015 art. 5 c. 1-bis)
    2015: 1.005058, 2016: 1.004684, 2017: 1.005205, 2018: 1.013478, 2019: 1.018254,
    2020: 1.019199,
    2021: 1.000000,   # ISTAT 0,999785: minimo a 1, da recuperare
    2022: 1.009756,   # ISTAT 1,009973 × 0,999785 (recupero del 2021)
    2023: 1.023082,
    2024: 1.036622,
    2025: 1.040445,   # rivaluta il montante al 31/12/2024 (decorrenze 2026)
    2026: 1.063359,   # rivaluta il montante al 31/12/2025 (decorrenze 2027)
}
# Anni senza tasso: quelli dopo l'ultimo pubblicato (l'ISTAT lo comunica in ottobre-novembre
# dell'anno stesso). Nessuna rivalutazione inventata: il montante resta quello dell'ultimo tasso.
TASSO_CAP_DEFAULT = 1.000
# Primo anno del sistema contributivo: le retribuzioni precedenti valgono per la quota retributiva
# (L. 335/1995 art. 1 c. 12-13: fino al 1995, o fino al 2011 con 18 anni di contributi al 31/12/1995)
# e non entrano nel montante.
INIZIO_CONTRIBUTIVO = 1996

# Stima della volatilità personale del reddito (sigma_h) dalle retribuzioni dell'estratto conto.
QUOTA_PERMANENTE = 0.20   # quota della varianza delle variazioni annue dovuta a shock permanenti (letteratura sui redditi da lavoro)
QUOTA_PERMANENTE_ALTA = 0.40   # estremo alto della stessa quota: nostro calcolo sui dati GRID Italia (dipendenti privati, dati INPS),
                          # 0,36-0,40, una stima per eccesso; formula e limiti in capitale-umano.md (it-pianificazione-obiettivi)
MIN_COPPIE = 8            # sotto questo numero di coppie di anni consecutivi non si indica nulla
SOGLIA_MASSIMALE = 0.995  # una retribuzione ≥ 99,5% del massimale è troncata: l'anno non misura la variabilità
SOGLIA_ANOMALO = 0.20     # una retribuzione reale < 20% della mediana è un'anomalia (anno di avvio, malattia lunga)
SOGLIA_VARIAZIONE_ANOMALA = 0.5   # una variazione annua oltre il 50% (in logaritmi, oltre ln 1,5) ha un avviso nel report
N_SIM_STIMA = 2000        # simulazioni del bootstrap per l'intervallo
SEED = 42                 # seme fisso: stesso estratto, stesso intervallo
# Parole che, nel tipo di contribuzione di una riga (TipoContribuzione, senza distinguere maiuscole), indicano una
# disoccupazione indennizzata: l'anno esce dalla stima qualunque sia il numero di settimane (le settimane figurative
# lo portano a 52 e la retribuzione è mista; la perdita del lavoro è già in p_u). È EURISTICA sul testo della riga,
# come MAPPA_AZIONARIA: le etichette vere dell'estratto possono essere diverse.
TIPI_DISOCCUPAZIONE = ("disoccupazion", "naspi", "aspi", "mobilit", "dis-coll")

# Variazione percentuale della media annua dell'indice FOI senza tabacchi (prezzi al consumo per le
# famiglie di operai e impiegati), 3,9 = +3,9%. È l'indice delle rivalutazioni di legge e quello con
# cui si rivaluta il massimale. Servono le variazioni e non i coefficienti di rivalutazione ISTAT:
# i coefficienti cambiano tutti ogni gennaio, quando cambia l'anno di riferimento; le variazioni non
# si rivedono e se ne aggiunge una l'anno (arrotondate a un decimale: su dieci anni l'errore
# accumulato sta sotto lo 0,2%).
# Fonte: ISTAT, tavola «FOI(nt) 3.3» del servizio Rivaluta (https://rivaluta.istat.it, tavole, media
# annua), letti il 30/11/2026 — Verificato: 2026-11.
# Il valore della media dell'anno X esce a metà gennaio di X+1, con il dato definitivo di dicembre
# (2025: comunicato del 16/01/2026, +1,4%): ogni gennaio si aggiunge una riga.
VARIAZIONE_PREZZI = {
    1996: 3.9, 1997: 1.7, 1998: 1.8, 1999: 1.6, 2000: 2.6, 2001: 2.7, 2002: 2.4, 2003: 2.5,
    2004: 2.0, 2005: 1.7, 2006: 2.0, 2007: 1.7, 2008: 3.2, 2009: 0.7, 2010: 1.6, 2011: 2.7,
    2012: 3.0, 2013: 1.1, 2014: 0.2, 2015: -0.1, 2016: -0.1, 2017: 1.1, 2018: 1.1, 2019: 0.5,
    2020: -0.3, 2021: 1.9, 2022: 8.1, 2023: 5.4, 2024: 0.8, 2025: 1.4,
}

# Massimale contributivo del 1996: 132 milioni di lire (L. 335/1995 art. 2 c. 18), convertiti a
# 1936,27 lire per euro = 68.172,31. La legge lo rivaluta ogni anno con lo stesso indice FOI e lo
# lascia fermo dopo una variazione negativa: massimale(X) = massimale(X-1) × (1 + max(var(X-1), 0)).
# Controllato il 30/11/2026 sui valori delle circolari INPS 1997-2026: scarto massimo 0,0013%.
MASSIMALE_1996 = 132_000_000 / 1936.27

QUOTE_DI_RIFERIMENTO = (0.20, 0.40)   # i valori delle due fonti: la nota del report le cita solo con questi


def quota_alta():
    """Estremo alto della forchetta sulla quota che resta: QUOTA_PERMANENTE_ALTA, mai sotto QUOTA_PERMANENTE.
    Chi alza la sola QUOTA_PERMANENTE oltre l'estremo alto ottiene un'indicazione sola, non un errore: la quota
    scelta è il valore pronto, e l'estremo alto non può starle sotto."""
    return max(QUOTA_PERMANENTE, QUOTA_PERMANENTE_ALTA)


def livello_prezzi():
    """Livello dei prezzi per anno: prodotto cumulato delle variazioni dal 1996 (1996 = 1 + var 1996)."""
    livello, fattore = {}, 1.0
    for anno in sorted(VARIAZIONE_PREZZI):
        fattore *= 1 + VARIAZIONE_PREZZI[anno] / 100
        livello[anno] = fattore
    return livello


def massimale(anno):
    """Massimale contributivo dell'anno, ricavato dal valore del 1996; None fuori dalla tabella (1996..ultimo anno + 1)."""
    if not INIZIO_CONTRIBUTIVO <= anno <= max(VARIAZIONE_PREZZI) + 1:
        return None
    valore = MASSIMALE_1996
    for a in range(INIZIO_CONTRIBUTIVO, anno):
        valore *= 1 + max(VARIAZIONE_PREZZI[a], 0) / 100
    return valore


def anni_validi(retrib, sett, anno_corrente, ante_1996, anni_disoccupazione=()):
    """Anni utilizzabili per stimare la volatilità, in retribuzione reale (a prezzi costanti), e anni scartati per motivo.
    Scarta, in ordine: anno con una riga di disoccupazione indennizzata, tra anni_disoccupazione (disoccupazione);
    meno di 52 settimane o retribuzione nulla (parziali); anno prima del 1996, fuori dal contributivo (ante_1996);
    anno dopo l'ultimo della tabella dei prezzi (senza_indice);
    retribuzione al massimale, solo senza contributi ante 1996 (al_massimale); retribuzione reale sotto il 20% della
    mediana (anomali). Gli anni dall'anno corrente in poi sono saltati senza essere contati."""
    livello = livello_prezzi()
    scarti = {"parziali": [], "disoccupazione": [], "ante_1996": [], "senza_indice": [], "al_massimale": [], "anomali": []}
    reali = {}
    for anno in sorted(retrib):
        if anno >= anno_corrente:
            continue
        if anno in anni_disoccupazione:
            scarti["disoccupazione"].append(anno)
        elif sett.get(anno, 0) < 52 or retrib[anno] <= 0:
            scarti["parziali"].append(anno)
        elif anno < INIZIO_CONTRIBUTIVO:
            scarti["ante_1996"].append(anno)
        elif anno not in livello:
            scarti["senza_indice"].append(anno)
        elif not ante_1996 and retrib[anno] >= SOGLIA_MASSIMALE * massimale(anno):
            scarti["al_massimale"].append(anno)
        else:
            reali[anno] = retrib[anno] / livello[anno]
    if reali:
        mediana = statistics.median(reali.values())
        for anno in sorted(reali):
            if reali[anno] < SOGLIA_ANOMALO * mediana:
                scarti["anomali"].append(anno)
                del reali[anno]
    return reali, scarti


def volatilita_osservata(reali):
    """Deviazione standard campionaria delle variazioni logaritmiche tra anni consecutivi, e numero di coppie;
    None con meno di 2 coppie."""
    diff = [math.log(reali[a + 1]) - math.log(reali[a]) for a in sorted(reali) if a + 1 in reali]
    if len(diff) < 2:
        return None, len(diff)
    return statistics.stdev(diff), len(diff)


def variazione_piu_ampia(reali):
    """Variazione logaritmica più ampia in valore assoluto tra anni consecutivi: (anno di partenza, differenza),
    la prima in ordine di anno a parità; None senza coppie."""
    diff = [(a, math.log(reali[a + 1]) - math.log(reali[a])) for a in sorted(reali) if a + 1 in reali]
    return max(diff, key=lambda x: abs(x[1])) if diff else None


def stima_volatilita(reali):
    """Indicazione di sigma_h: volatilità osservata × radice della quota permanente, con intervallo p10-p90 da bootstrap
    parametrico (seme fisso), e la stessa indicazione con la quota alta, senza intervallo.
    Tutto None, tranne le coppie, se queste sono meno di MIN_COPPIE."""
    osservata, coppie = volatilita_osservata(reali)
    if coppie < MIN_COPPIE:
        return {"osservata": None, "indicata": None, "indicata_alta": None, "p10": None, "p90": None, "coppie": coppie}
    indicata = osservata * math.sqrt(QUOTA_PERMANENTE)
    rng = random.Random(SEED)
    sp = indicata                                              # shock permanente
    se = osservata * math.sqrt((1 - QUOTA_PERMANENTE) / 2)     # shock transitorio
    anni = range(min(reali), max(reali) + 1)                   # tutti gli anni di calendario tra il primo e l'ultimo valido
    stime = []
    for _ in range(N_SIM_STIMA):
        livello, sim = 0.0, {}
        for a in anni:
            livello += rng.gauss(0, sp)
            y = livello + rng.gauss(0, se)
            if a in reali:
                sim[a] = math.exp(y)
        stime.append(volatilita_osservata(sim)[0] * math.sqrt(QUOTA_PERMANENTE))
    q = statistics.quantiles(stime, n=10, method="inclusive")
    return {"osservata": osservata, "indicata": indicata, "indicata_alta": osservata * math.sqrt(quota_alta()),
            "p10": q[0], "p90": q[8], "coppie": coppie}

# Stima euristica della quota azionaria di un comparto dal suo nome (keyword → % azioni).
# Prima corrispondenza vince: le keyword SPECIFICHE precedono le generiche
# ("obbligazionar" prima di "azionar", che ne è una sottostringa).
MAPPA_AZIONARIA = [
    ("obbligazionar", 0.05), ("bond", 0.05),
    ("garantit", 0.00), ("monetar", 0.00), ("liquidit", 0.00), ("tfr", 0.00),
    ("prudent", 0.20),
    ("bilanciat", 0.50),
    ("dinamic", 0.60), ("crescita", 0.70), ("sviluppo", 0.70), ("espansion", 0.75),
    ("azionar", 0.90), ("equity", 0.90),
]

# =======================================================================


def _tag(e):
    """Nome del tag senza namespace."""
    return e.tag.split('}')[-1]


def _num_it(s):
    """Converte un numero in formato italiano ('1.234,56') o vuoto in float."""
    s = (s or "").strip()
    if not s:
        return 0.0
    s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


# ----------------------------- INPS (XML) -----------------------------

def leggi_estratto_inps(path):
    """Estrae anagrafica e righe contributive dall'XML dell'estratto conto INPS."""
    try:
        root = ET.parse(path).getroot()
    except OSError as e:
        errore(f"file non trovato o illeggibile: {path} ({e.strerror})")
    except ET.ParseError as e:
        errore(f"'{path}' non è un XML valido ({e}).")

    # anagrafica
    anag = {}
    for e in root.iter():
        t = _tag(e)
        if t in ("Cognome", "Nome", "Sesso", "LuogoNascita") and (e.text or "").strip():
            anag[t] = e.text.strip()
        if t == "DataNascita":
            gg = {_tag(c): (c.text or "").strip() for c in e}
            if {"Giorno", "Mese", "Anno"} <= set(gg):
                anag["nascita"] = datetime.date(int(gg["Anno"]), int(gg["Mese"]), int(gg["Giorno"]))

    righe = []
    for rg in (e for e in root.iter() if _tag(e) == "RigaContributi"):
        nums = [c.text for c in rg.iter() if _tag(c) in ("Giorno", "Mese", "Anno") and c.text]
        if len(nums) < 6:
            continue  # riga senza periodo leggibile: la salto
        campi = {_tag(c): (c.text or "").strip()
                 for c in rg.iter() if _tag(c) not in ("Giorno", "Mese", "Anno", "RigaContributi")}
        try:
            riga = {
                "dal": datetime.date(int(nums[2]), int(nums[1]), int(nums[0])),
                "al": datetime.date(int(nums[5]), int(nums[4]), int(nums[3])),
                "tipo": campi.get("TipoContribuzione", ""),
                "settimane": int(float(campi.get("ContributiUtiliCalcolo", "0") or 0)),
                "retribuzione": float(campi.get("RetribuzioneEuro", "0") or 0),
                "datore": campi.get("Descrizione", ""),
            }
        except (ValueError, TypeError):
            continue
        righe.append(riga)

    if not righe:
        errore("nessuna RigaContributi leggibile nell'XML. "
                 "Struttura diversa dall'estratto conto standard INPS?")
    return anag, righe


def ricostruisci_montante(retrib_per_anno, anno_corrente):
    """Montante contributivo ricostruito: contributi × aliquota, capitalizzati anno per anno.

    Meccanica (L.335/1995): al 31/12 di ogni anno X il montante accumulato al 31/12/(X-1)
    si rivaluta col tasso dell'anno X; i contributi dell'anno X entrano senza rivalutazione.
    Contano solo le retribuzioni dal 1996 (INIZIO_CONTRIBUTIVO): le precedenti sono quota retributiva.
    Restituisce (montante, contributi_nominali, anni_con_tasso_default).
    """
    montante, nominali, anni_default = 0.0, 0.0, []
    anni = [a for a in retrib_per_anno if a >= INIZIO_CONTRIBUTIVO]
    if not anni:
        return montante, nominali, anni_default
    for anno in range(min(anni), anno_corrente + 1):
        tasso = TASSI_CAPITALIZZAZIONE.get(anno)
        if tasso is None:
            if anno > min(anni):  # il primo anno parte da montante 0: il tasso non serve
                anni_default.append(anno)
            tasso = TASSO_CAP_DEFAULT
        montante *= tasso
        contributo = retrib_per_anno.get(anno, 0.0) * ALIQUOTA_COMPUTO
        montante += contributo
        nominali += contributo
    return montante, nominali, anni_default


# ------------------------- FONDO PENSIONE (CSV) -------------------------

def leggi_storico_fondo(path):
    """Legge lo storico movimenti del fondo (formato tipico: sep ';', decimali con virgola)."""
    # utf-8-sig: gli export con il BOM (Excel) non lasciano «\ufeff» davanti alla prima intestazione
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            testa = f.read(4096)
    except OSError as e:
        errore(f"file non trovato o illeggibile: {path} ({e.strerror})")
    sep = ";" if testa.count(";") >= testa.count(",") else ","

    with open(path, encoding="utf-8-sig", errors="replace") as f:
        rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items()}
                for r in csv.DictReader(f, delimiter=sep)]
    if not rows:
        errore(f"'{path}' vuoto o non leggibile come CSV.")

    def col(*candidati):
        """Trova la colonna reale che contiene una delle keyword (match case-insensitive)."""
        for k in rows[0]:
            kl = k.lower()
            if any(c in kl for c in candidati):
                return k
        return None

    C = {
        "data": col("avvalorato", "data"),
        "causale": col("causale"),
        "comparto": col("comparto", "linea"),
        "segno": col("segno"),
        "nav": col("valore quota", "nav"),
        "q_iscr": col("quote iscritto"), "q_az": col("quote azienda"), "q_tfr": col("quote tfr"),
        "c_iscr": col("contr. iscritto", "contributo iscritto"),
        "c_az": col("contr. azienda", "contributo azienda"),
        "c_tfr": col("contr. tfr", "contributo tfr"),
    }
    mancanti = [k for k in ("data", "comparto", "nav") if C[k] is None]
    if mancanti:
        errore(f"colonne non riconosciute nel CSV: {mancanti}. "
                 f"Colonne trovate: {list(rows[0])}")

    quote = defaultdict(float)                      # comparto → quote nette
    nav = {}                                        # comparto → (data, NAV) più recente
    versamenti = defaultdict(lambda: defaultdict(float))  # anno → fonte → €
    for r in rows:
        segno = -1.0 if (C["segno"] and r.get(C["segno"], "") == "-") else 1.0
        comp = r.get(C["comparto"], "") or "(comparto non indicato)"
        try:
            data = datetime.datetime.strptime(r[C["data"]], "%d/%m/%Y").date()
        except (ValueError, KeyError):
            data = None

        q = sum(_num_it(r.get(C[k], "")) for k in ("q_iscr", "q_az", "q_tfr") if C[k])
        quote[comp] += q * segno

        v = _num_it(r.get(C["nav"], ""))
        if v > 0 and data and (comp not in nav or data > nav[comp][0]):
            nav[comp] = (data, v)

        causale = (r.get(C["causale"], "") or "").upper() if C["causale"] else ""
        if data and ("VERSAMENTO" in causale or "TFR PREGRESSO" in causale):
            for k, fonte in (("c_iscr", "iscritto"), ("c_az", "azienda"), ("c_tfr", "TFR")):
                if C[k]:
                    versamenti[data.year][fonte] += _num_it(r.get(C[k], "")) * segno
    return quote, nav, versamenti


def quota_azionaria(nome_comparto):
    nl = nome_comparto.lower()
    for kw, pct in MAPPA_AZIONARIA:
        if kw in nl:
            return pct, True
    return 0.50, False


# ================================ MAIN ================================

def eta_stampata(eta, anonimo):
    """Età per ETA_ATTUALE (via --from o --set): con --anonimo in anni interi ARROTONDATI (proiezione-inps.py
    usa round(ETA_PENSIONAMENTO − ETA_ATTUALE): troncare allungherebbe l'orizzonte di un anno)."""
    return round(eta) if anonimo else round(eta, 1)


def main():
    args = cli("Importa l'estratto conto contributivo INPS (XML) e lo storico del fondo pensione (CSV) e stampa i "
               "parametri pronti per proiezione-inps.py e montecarlo-pensione.py (anche in JSON, con --json, "
               "che quegli script leggono con --from).", globals(), json=True, argomenti=(
                   (("estratto_inps",), {"help": "estratto conto contributivo INPS in XML (dal portale INPS)"}),
                   (("storico_fondo",), {"nargs": "?", "help": "storico movimenti del fondo pensione in CSV (facoltativo)"}),
                   (("--anonimo",), {"action": "store_true",
                                     "help": "non stampa intestatario e data di nascita (l'età resta, in anni interi)"})))
    # argomenti validati PRIMA di stampare qualsiasi dato: un flag sbagliato non deve rivelare i dati
    for a in (args.estratto_inps, args.storico_fondo):
        if a and a.startswith(("-", "\u2014", "\u2013")):
            args.parser.error(f"argomento non riconosciuto: {a}")
    anonimo = args.anonimo
    path_xml = args.estratto_inps
    path_csv = args.storico_fondo
    oggi = datetime.date.today()
    anno_corrente = oggi.year if ANNO_CORRENTE is None else ANNO_CORRENTE
    if isinstance(anno_corrente, bool) or not isinstance(anno_corrente, int) \
            or not INIZIO_CONTRIBUTIVO <= anno_corrente <= 2100:
        errore(f"ANNO_CORRENTE = {ANNO_CORRENTE!r}: serve un anno, per esempio {oggi.year}")
    if isinstance(QUOTA_PERMANENTE, bool) or not isinstance(QUOTA_PERMANENTE, (int, float)) \
            or not 0 < QUOTA_PERMANENTE <= 1:
        errore(f"QUOTA_PERMANENTE = {QUOTA_PERMANENTE!r}: serve una quota tra 0 e 1, per esempio 0.2")
    if isinstance(QUOTA_PERMANENTE_ALTA, bool) or not isinstance(QUOTA_PERMANENTE_ALTA, (int, float)) \
            or not 0 < QUOTA_PERMANENTE_ALTA <= 1:
        errore(f"QUOTA_PERMANENTE_ALTA = {QUOTA_PERMANENTE_ALTA!r}: serve una quota tra 0 e 1, per esempio 0.4")
    if isinstance(MIN_COPPIE, bool) or not isinstance(MIN_COPPIE, int) or MIN_COPPIE < 2:
        errore(f"MIN_COPPIE = {MIN_COPPIE!r}: serve un intero non minore di 2, per esempio 8")
    if isinstance(N_SIM_STIMA, bool) or not isinstance(N_SIM_STIMA, int) or N_SIM_STIMA < 100:
        errore(f"N_SIM_STIMA = {N_SIM_STIMA!r}: serve un intero non minore di 100, per esempio 2000")

    # ------------------------------ INPS ------------------------------
    anag, righe = leggi_estratto_inps(path_xml)
    print("=" * 72)
    print("PILASTRO PUBBLICO — estratto conto contributivo INPS")
    print("=" * 72)
    if anonimo:
        print("Intestatario: omesso (--anonimo)")
    elif anag.get("Cognome"):
        eta = ""
        if "nascita" in anag:
            n = anag["nascita"]
            anni = (oggi - n).days / 365.25
            eta = f" — nato {n.strftime('%d/%m/%Y')} ({numero(anni, 1)} anni)"
        print(f"Intestatario: {anag.get('Cognome','')} {anag.get('Nome','')}{eta}")

    retrib = defaultdict(float)
    sett = defaultdict(int)
    for r in righe:
        retrib[r["al"].year] += r["retribuzione"]
        sett[r["al"].year] += r["settimane"]
    tot_sett = sum(sett.values())
    # per il diritto (anzianità) i periodi coincidenti contano una volta: al massimo 52 settimane per anno,
    # anche con due rapporti nello stesso anno (due part-time, dipendente e P.IVA)
    anzianita = round(sum(min(v, 52) for v in sett.values()) / 52, 2)
    primo = min(r["dal"] for r in righe)

    print(f"Prima contribuzione: {primo.strftime('%m/%Y')} | "
          f"settimane utili: {tot_sett} (≈ {numero(tot_sett/52, 2)} anni)")
    print(f"\n  {'anno':<6}{'retribuzione €':>15}{'settimane':>11}")
    for a in sorted(retrib):
        print(f"  {a:<6}{numero(retrib[a]):>15}{sett[a]:>11}")

    montante, nominali, anni_def = ricostruisci_montante(retrib, anno_corrente)
    anni_completi = [a for a in retrib if sett[a] >= 52]
    ral_rif = retrib[max(anni_completi)] if anni_completi else retrib[max(retrib)]

    print(f"\nContributi nominali (retribuzioni × {pct(ALIQUOTA_COMPUTO, 0)}): € {numero(nominali)}")
    print(f"MONTANTE CONTRIBUTIVO RICOSTRUITO: ≈ € {numero(montante)}")
    print(f"  rivalutazione con tassi ufficiali ISTAT (PIL nominale quinquennale)")
    ultimo = max(TASSI_CAPITALIZZAZIONE)
    dopo = [a for a in anni_def if a > ultimo]
    prima = sorted(a for a in retrib if a < INIZIO_CONTRIBUTIVO)
    if dopo:
        print(f"  ⚠ tasso {ultimo + 1}{'-' + str(max(dopo)) if max(dopo) > ultimo + 1 else ''} "
              f"non ancora pubblicato: il montante al 31/12/{ultimo} non è ancora rivalutato "
              f"per gli anni successivi")
    oltre = sorted(a for a in retrib if a > anno_corrente)
    if oltre:
        intervallo = f"del {oltre[0]}" if len(oltre) == 1 else f"dal {oltre[0]} al {oltre[-1]}"
        print(f"  ⚠ le retribuzioni {intervallo} vengono dopo l'anno corrente ({anno_corrente}) e restano fuori dal montante: "
              "controlla ANNO_CORRENTE")
    if prima:
        anni_prima = sum(sett[a] for a in prima) / 52
        intervallo = f"{prima[0]}-{prima[-1]}" if len(prima) > 1 else f"{prima[0]}"
        print(f"  ⚠ retribuzioni prima del 1996 ({intervallo}, ≈ {numero(anni_prima, 1)} anni): posizione mista, "
              "con una quota retributiva che lo script non calcola (L. 335/1995 art. 1 c. 12-13). "
              "Il montante sopra conta solo i contributi dal 1996")
        if anni_prima >= 18:
            print("    con 18 anni o più al 31/12/1995 la quota retributiva arriva al 2011: "
                  "il montante sopra è ancora più lontano dalla tua posizione")
        print("    per la pensione usa \"La mia pensione futura\" sul portale INPS, non proiezione-inps.py")
    print("  ⚠ ricostruzione ±qualche %: il valore esatto è ne \"La mia pensione futura\" (portale INPS)")

    # ------------------------ VOLATILITÀ DEL REDDITO ------------------------
    disoccupazione = {r["al"].year for r in righe
                      if any(parola in r["tipo"].lower() for parola in TIPI_DISOCCUPAZIONE)}
    reali, scarti = anni_validi(retrib, sett, anno_corrente, bool(prima), disoccupazione)
    stima = stima_volatilita(reali)
    alta = quota_alta()
    forchetta = alta > QUOTA_PERMANENTE     # se l'estremo alto non supera la quota c'è un'indicazione sola
    esclusi = [f"{len(scarti[k])} {uno if len(scarti[k]) == 1 else molti}" for k, uno, molti in (
        ("parziali", "parziale", "parziali"), ("disoccupazione", "con disoccupazione", "con disoccupazione"),
        ("ante_1996", "prima del 1996", "prima del 1996"),
        ("senza_indice", "senza indice dei prezzi", "senza indice dei prezzi"),
        ("al_massimale", "al massimale", "al massimale"), ("anomali", "anomalo", "anomali")) if scarti[k]]
    fuori_tabella = scarti["senza_indice"]
    print()
    if stima["indicata"] is None:
        print("VOLATILITÀ DEL REDDITO")
        print(f"  Non stimabile: servono almeno {MIN_COPPIE} variazioni tra anni pieni consecutivi, "
              f"l'estratto ne ha {stima['coppie']}.")
    else:
        print(f"VOLATILITÀ DEL REDDITO (indicazione, da {stima['coppie']} variazioni annue reali)")
        print(f"  Variazioni annue osservate:   {pct(stima['osservata'])}")
        print(f"  Indicazione per sigma_h:      {pct(stima['indicata'])}   tra {pct(stima['p10'])} e "
              f"{pct(stima['p90'])} (P10-P90 della stima)")
        if forchetta:
            etichetta = f"Se resta il {pct(alta, 0)}, non il {pct(QUOTA_PERMANENTE, 0)}:"
            print(f"  {etichetta:<30}{pct(stima['indicata_alta'])}")
        anno_ampia, diff_ampia = variazione_piu_ampia(reali)
        if abs(diff_ampia) > math.log(1 + SOGLIA_VARIAZIONE_ANOMALA):
            print(f"  ⚠ variazione più ampia: {pct(math.exp(diff_ampia) - 1, 1, True)} tra il {anno_ampia} e il "
                  f"{anno_ampia + 1}: se non è un cambiamento vero del reddito (riga doppia, arretrati), "
                  "l'indicazione ne è gonfiata")
    if esclusi:
        print(f"  Anni esclusi: {', '.join(esclusi)}")
    if fuori_tabella:
        quali = (f"l'anno {fuori_tabella[0]} resta" if len(fuori_tabella) == 1
                 else f"gli anni {fuori_tabella[0]}-{fuori_tabella[-1]} restano")
        print(f"  ⚠ la tabella dei prezzi si ferma al {max(VARIAZIONE_PREZZI)}: {quali} fuori dalla stima "
              "finché non si aggiorna VARIAZIONE_PREZZI")
    if stima["indicata"] is not None:
        if forchetta:
            print("  ⚠ Le due indicazioni contano la parte delle variazioni che resta: da un estratto non si misura.")
        else:
            print("  ⚠ L'indicazione è la parte delle variazioni che resta: si assume che sia il "
                  f"{pct(QUOTA_PERMANENTE, 0)} della loro\n    varianza, perché da un estratto non si misura.")
            if QUOTA_PERMANENTE_ALTA < QUOTA_PERMANENTE:
                print(f"    QUOTA_PERMANENTE_ALTA ({pct(QUOTA_PERMANENTE_ALTA, 0)}) è sotto QUOTA_PERMANENTE: "
                      "l'estremo alto è la quota stessa.")
        if (QUOTA_PERMANENTE, alta) == QUOTE_DI_RIFERIMENTO:
            print("    Il 20% della loro varianza è la media misurata su famiglie americane (Carroll e Samwick 1997);\n"
                  "    il 40% è quanto danno al più i dati INPS su tutti i dipendenti privati italiani, una stima per\n"
                  "    eccesso. Il valore vero sta plausibilmente in mezzo. L'intervallo non conta questa ipotesi.")
        else:   # quote cambiate con --set: la nota non attribuisce alle fonti numeri che non sono i loro
            usate = (f"Le quote usate, {pct(QUOTA_PERMANENTE, 0)} e {pct(alta, 0)}, sono" if forchetta
                     else f"La quota usata, {pct(QUOTA_PERMANENTE, 0)}, è")
            print(f"    {usate} una scelta di chi ha lanciato lo script (--set). I riferimenti\n"
                  "    sono due: il 20%, la media misurata su famiglie americane (Carroll e Samwick 1997), e il 40%,\n"
                  "    quanto danno al più i dati INPS su tutti i dipendenti privati italiani, una stima per eccesso.\n"
                  "    L'intervallo non conta questa ipotesi.")
        print("  ⚠ La lente del capitale umano usa il valore del profilo. Per usare questa, scrivila in\n"
              "    persona.override.sigma_h. Muove solo la fascia della proiezione.")

    # -------------------------- FONDO PENSIONE --------------------------
    fp_montante = None
    if path_csv:
        quote, nav, versamenti = leggi_storico_fondo(path_csv)
        print("\n" + "=" * 72)
        print("PILASTRO COMPLEMENTARE — storico movimenti del fondo pensione")
        print("=" * 72)
        fp_montante, az_ponderata, euristiche = 0.0, 0.0, False
        print(f"  {'comparto':<38}{'quote':>10}{'NAV':>9}{'valore €':>11}{'~%az':>6}")
        for comp in sorted(quote, key=lambda c: -quote[c] * nav.get(c, (None, 0))[1]):
            if abs(quote[comp]) < 1e-6:
                continue
            v_nav = nav.get(comp, (None, 0.0))[1]
            val = quote[comp] * v_nav
            quota_az, riconosciuto = quota_azionaria(comp)
            euristiche |= not riconosciuto
            fp_montante += val
            az_ponderata += val * quota_az
            flag = "" if riconosciuto else "?"
            print(f"  {comp[:37]:<38}{numero(quote[comp], 3):>10}{numero(v_nav, 3):>9}{numero(val):>11}{numero(quota_az*100):>5}{flag}")
        mix = az_ponderata / fp_montante if fp_montante else 0.0
        print(f"\nMONTANTE FONDO: ≈ € {numero(fp_montante)} | mix azionario stimato ≈ {pct(mix, 0)}")
        print("  ⚠ % azionaria EURISTICA dal nome del comparto"
              + (" ('?' = non riconosciuto, assunto 50%)" if euristiche else "")
              + ": verificala sulla nota informativa")

        if versamenti:
            print(f"\n  Versamenti per anno (€):")
            print(f"  {'anno':<6}{'iscritto':>10}{'azienda':>10}{'TFR':>10}{'totale':>10}")
            for a in sorted(versamenti):
                v = versamenti[a]
                tot = sum(v.values())
                print(f"  {a:<6}{numero(v.get('iscritto',0)):>10}{numero(v.get('azienda',0)):>10}"
                      f"{numero(v.get('TFR',0)):>10}{numero(tot):>10}")
            ultimo_anno_v = max(a for a in versamenti if a < anno_corrente) if \
                [a for a in versamenti if a < anno_corrente] else max(versamenti)
            v_annuo = sum(versamenti[ultimo_anno_v].values())

    # -------------------------- PARAMETRI PRONTI --------------------------
    print("\n" + "=" * 72)
    print("PARAMETRI PRONTI (per --set, oppure --json qui e --from negli script a valle)")
    print("=" * 72)
    print("per proiezione-inps.py:")
    print(f"  MONTANTE_ATTUALE = {montante:_.0f}" +
          ("   # solo i contributi dal 1996: posizione mista, vedi l'avviso sopra" if prima else ""))
    print(f"  RAL_ATTUALE      = {ral_rif:_.0f}" +
          "   # ultima annualità completa dall'estratto: verifica con la RAL da contratto")
    if "nascita" in anag:
        print(f"  ETA_ATTUALE      = {eta_stampata((oggi - anag['nascita']).days / 365.25, anonimo)}")
    print("per riscatto-laurea.py:")
    print(f"  ANZIANITA_ATTUALE = {anzianita}   # settimane utili / 52, al massimo 52 per anno")
    if stima["indicata"] is not None:
        print("per capitale-umano.py (indicazione, il default resta il profilo):")
        print("  override.sigma_h = " + format(stima["indicata"], ".3f") +   # valori da incollare, col punto
              ("   # fino a " + format(stima["indicata_alta"], ".3f") + f" se resta il {pct(alta, 0)}"
               if forchetta else ""))
    if fp_montante is not None:
        print("per montecarlo-pensione.py:")
        print(f"  FP_POT_ATTUALE      = {fp_montante:_.0f}")
        if versamenti:
            print(f"  FP_VERSAMENTO_ANNUO = {v_annuo:_.0f}" +
                  f"   # osservato nel {ultimo_anno_v}: aggiorna se cambi contribuzione")
    print("\nQuesto strumento è educativo e non costituisce consulenza finanziaria o previdenziale.")

    if args.json:   # mai nomi né date: solo i parametri (l'età come nei parametri pronti)
        dati = {"montante_attuale": round(montante, 2), "ral_attuale": round(ral_rif, 2),
                "anzianita_contributiva": anzianita, "contributi_solo_dal_1996": bool(prima)}
        for k in ("osservata", "indicata", "indicata_alta", "p10", "p90"):
            dati[f"sigma_h_{k}"] = None if stima[k] is None else round(stima[k], 4)
        dati["sigma_h_coppie"] = stima["coppie"]
        dati["quota_permanente"] = QUOTA_PERMANENTE
        dati["quota_permanente_alta"] = quota_alta()
        if "nascita" in anag:
            dati["eta_attuale"] = eta_stampata((oggi - anag["nascita"]).days / 365.25, anonimo)
        if fp_montante is not None:
            dati["fp_montante_attuale"] = round(fp_montante, 2)
            if versamenti:
                dati["fp_versamento_annuo"] = round(v_annuo, 2)
        scrivi_json(args.json, dati)


if __name__ == "__main__":
    main()
