#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
capitale-umano.py — il portafoglio dentro la ricchezza totale: capitale finanziario, capitale umano
(i redditi da lavoro futuri) e capitale pensionistico (la pensione INPS futura), con cinque diagnosi.

Il capitale umano è il valore attuale dei redditi da lavoro futuri (Ibbotson, Milevsky, Chen e Zhu,
«Lifetime Financial Advice», CFA Institute Research Foundation 2007, eq. 2.1):

    HC = Σ_{t=1..N} E[h_t] / (1 + r_f + ν)^t,   h_t = (netto + TFR + contributo del datore) × (1 + g)^t
    E[h_t] = h_t × (1 − p_u × durata × (1 − sostituzione NASpI))

Una parte del capitale umano si comporta come un'azione, il resto come un'obbligazione: la quota
azionaria è un parametro esplicito del profilo di lavoro (profili-capitale-umano.csv), non una stima
personale. La pensione INPS è un blocco a sé, tutto obbligazionario.

Le cinque diagnosi: 1) bilancio patrimoniale totale; 2) esposizione azionaria del portafoglio contro
quella della ricchezza totale, con la riga di equivalenza facoltativa; 3) proiezione fino alla pensione
con una fascia Monte Carlo; 4) sovrapposizione tra il settore del proprio lavoro e il portafoglio;
5) sensibilità ai parametri.

Nucleo di due redditi: con `persone` (una lista di una o due, ciascuna con pensione, fondo pensione e TFR)
le diagnosi valgono per il nucleo. Capitali umani e pensioni si sommano; la sovrapposizione ha una sezione
per settore distinto, e chi non ha un settore resta nel denominatore; la sensibilità varia i parametri una
persona alla volta e aggiunge, per ciascuna, «il reddito si ferma» (netto, TFR e contributo del datore a zero
da oggi, la pensione dichiarata ferma). Con una persona, report e numeri sono quelli della forma `persona`.

È una LENTE, non un target: non modifica l'allocazione degli obiettivi né quella di it-rebalance.
Non è consulenza finanziaria. Metodo, fonti e limiti: references/capitale-umano.md.

Uso:
    python capitale-umano.py [--dati FILE] [--composizione FILE] [--from FILE ...] [--set NOME=VALORE ...]
                             [--json FILE]
    (senza --dati gira sull'esempio esempio-capitale-umano.json e lo dichiara; --from legge i JSON di
     proiezione-inps.py, netto-pensione.py e glidepath-obiettivi.py; precedenza --set > --dati > --from)

ONESTÀ METODOLOGICA
- Euro di oggi, termini reali, redditi netti: i contributi tornano come pensione, valutata a parte.
- La quota azionaria del capitale umano è una stima per categoria di lavoro: la sensibilità mostra
  quanto pesa.
- Il capitale umano non si vende né si frazione: l'esposizione totale serve a ragionare, non è un
  portafoglio da replicare.
"""
import csv
import json
import math
import os
import sys

import numpy as np

from motore_bootstrap import cli, e_un_esempio, errore, numero, euro, pct, scrivi_json

# ── Costanti di scenario (sovrascrivibili con --set) ────────────────────────
# R_F, tasso reale privo di rischio. Misura: spot a 10 anni della curva BCE dei titoli di Stato AAA dell'area euro
# (YC, SR_10Y) meno l'inflazione attesa di lungo periodo della Survey of Professional Forecasters (SPF, HICP LT).
# Letti il 30/12/2026: 3,338% (29/12/2026) − 2,019% (2026-Q4) = 1,32%; media per trimestri dal 2004: 0,14%.
# Il default resta 1%, tra il livello di oggi e la media lunga: il capitale umano si sconta su decenni.
# Dove rileggerla: references/capitale-umano.md — Verificato: 2026-12
R_F = 0.01               # tasso reale privo di rischio
NU_PENSIONE = 0.0075     # premio per il rischio normativo sulla pensione INPS
ETA_FINE = 90            # età fino a cui si conta la pensione
ETA_PENSIONE = None      # da --dati, --from (proiezione-inps.py) o --set
PENSIONE_NETTA = None    # annua, euro di oggi: da --dati, --from (netto-pensione.py) o --set
REND_AZ_REALE = 0.03     # rendimento reale annualizzato, netto di costi e imposte (mercati-e-correlazione.md)
REND_OBB_REALE = 0.005
SIGMA_AZ = 0.18          # volatilità azionaria del Monte Carlo
N_SIM = 2000
SEED = 42
QUOTE_GLIDE = None       # quota azionaria per anno, da --from del JSON di glidepath-obiettivi.py
SOGLIA_SOVRAPPESO = 2.0  # avviso se il settore pesa nel portafoglio più di N volte il mercato mondiale

PROFILI_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "profili-capitale-umano.csv")
CAMPI_NUMERICI = ("quota_azionaria_hc", "nu", "rho", "sigma_h", "p_u", "durata_anni", "sostituzione_naspi")

# I settori GICS con il nome inglese degli emittenti di ETF e quello italiano del report
SETTORI_GICS = {
    "Information Technology": "Tecnologia dell'informazione",
    "Financials": "Finanza",
    "Health Care": "Sanità",
    "Consumer Discretionary": "Beni voluttuari",
    "Communication Services": "Servizi di comunicazione",
    "Industrials": "Industria",
    "Consumer Staples": "Beni di prima necessità",
    "Energy": "Energia",
    "Materials": "Materiali",
    "Utilities": "Servizi di pubblica utilità",
    "Real Estate": "Immobiliare",
}

# Pesi dei settori nell'indice MSCI ACWI (USD), dalla scheda ufficiale MSCI «Index Factsheet» del 30/10/2026,
# sezione Sector Weights: https://www.msci.com/documents/10199/255599/msci-acwi-net.pdf — Verificato: 2026-11
# Da riverificare a ogni release: il peso della tecnologia cambia di qualche punto in pochi mesi.
PESI_MONDO = {
    "Information Technology": 0.3118, "Financials": 0.1663, "Industrials": 0.1023, "Health Care": 0.0936,
    "Consumer Discretionary": 0.0857, "Communication Services": 0.0704, "Consumer Staples": 0.0509,
    "Energy": 0.0449, "Materials": 0.0345, "Utilities": 0.0244, "Real Estate": 0.0153,
}


def _numero_csv(testo):
    """Numero da CSV italiano o anglosassone: «0,30», «0.30», «23,4»."""
    return float(testo.strip().replace(",", "."))


def carica_profili(path=None):
    """I profili di lavoro dal CSV (righe «#» saltate, «;» come separatore, virgola decimale)."""
    path = path or PROFILI_CSV
    if not os.path.exists(path):
        errore(f"profili non trovati: {path}")
    with open(path, encoding="utf-8-sig") as f:
        righe = [r for r in f if r.strip() and not r.lstrip().startswith("#")]
    profili = {}
    for r in csv.DictReader(righe, delimiter=";"):
        p = {k: _numero_csv(r[k]) for k in CAMPI_NUMERICI}
        p["settore_default"] = r["settore_default"].strip() or None
        p["fonte"], p["natura"] = r["fonte"], r["natura"]
        profili[r["profilo"].strip()] = p
    return profili


def profilo_effettivo(persona, profili):
    """Il profilo della persona con i suoi override applicati (la tabella non cambia)."""
    nome = persona.get("profilo")
    if nome not in profili:
        errore(f"profilo {nome!r} sconosciuto: usa uno di {', '.join(profili)}")
    p = dict(profili[nome], nome=nome)
    for k, v in (persona.get("override") or {}).items():
        if k not in CAMPI_NUMERICI and k != "settore_default":
            errore(f"override {k!r} sconosciuto: ammessi {', '.join(CAMPI_NUMERICI)}")
        p[k] = v
    return p


def frazione_lavorata(p_u, durata_anni, sostituzione_naspi):
    """Quota del reddito attesa al netto dei periodi senza lavoro, attenuati dalla NASpI."""
    return 1 - p_u * durata_anni * (1 - sostituzione_naspi)


def valore_capitale_umano(reddito0, g, anni, r_f, nu, frazione):
    """Valore attuale dei redditi da lavoro dei prossimi `anni` anni (fine anno, crescita reale g)."""
    return sum(reddito0 * (1 + g) ** t * frazione / (1 + r_f + nu) ** t for t in range(1, int(anni) + 1))


def valore_pensione(pensione, anni_a_pensione, anni_a_fine, r_f, nu_pens):
    """Valore attuale della pensione annua dall'anno dopo la pensione fino all'età finale."""
    inizio = max(int(anni_a_pensione), 0) + 1
    return sum(pensione / (1 + r_f + nu_pens) ** t for t in range(inizio, int(anni_a_fine) + 1))


def quota_azionaria_effettiva(s, quota_azioni_datore):
    """La parte pagata in azioni del datore conta tutta come azione; il resto con la quota del profilo."""
    return quota_azioni_datore + (1 - quota_azioni_datore) * s


ESEMPIO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "esempio-capitale-umano.json")
ESEMPIO_NUCLEO = os.path.join(os.path.dirname(ESEMPIO), "esempio-capitale-umano-nucleo.json")
CLASSI_NOTE = ("azionario", "obbligazionario", "monetario")
ETICHETTA_EQUIVALENZA = ("calcolo, non target: non modifica l'allocazione degli obiettivi "
                         "né quella di it-rebalance")
# chiavi lette con --from dai JSON degli altri script
DA_JSON = {
    "eta_pensionamento": ("ETA_PENSIONE", int),      # proiezione-inps.py
    "netto_pensione_inps": "PENSIONE_NETTA",         # netto-pensione.py
    "portafoglio": "QUOTE_GLIDE",                    # glidepath-obiettivi.py: quota azionaria aggregata per anno
}


def _non_negativo(nome, valore):
    if not isinstance(valore, (int, float)) or isinstance(valore, bool):
        errore(f"{nome} = {valore!r}: serve un numero")
    if valore < 0:
        errore(f"{nome} = {valore}: valore negativo")


def _quota(nome, valore):
    _non_negativo(nome, valore)
    if valore > 1:
        errore(f"{nome} = {valore}: quota fuori da [0, 1] (le quote sono frazioni: 0.6 per il 60%)")


def _oggetto(blocco, chiave, percorso, contenuto):
    """Un blocco del JSON (pensione, fondo_pensione, override), se c'è, è un oggetto: scritto come numero o lista
    l'errore dice il percorso e cosa ci va dentro."""
    valore = blocco.get(chiave)
    if valore is not None and not isinstance(valore, dict):
        errore(f"{percorso}: serve un oggetto con {contenuto}, non {valore!r}")


def _valida_persona(persona, nome):
    """I controlli su una persona; `nome` è «persona» o «persone[i]» e compare nei messaggi."""
    _oggetto(persona, "override", f"{nome}.override", 'i valori del profilo da cambiare, per esempio {"sigma_h": 0.03}')
    for k in ("profilo", "eta"):
        if k not in persona:
            errore(f'--dati: manca "{nome}.{k}"')
    _non_negativo(f"{nome}.eta", persona["eta"])
    for k in ("netto_annuo", "tfr_annuo", "contributo_datore_fp"):
        _non_negativo(f"{nome}.{k}", persona.get(k, 0))
    if "eta_pensione" in persona:
        _non_negativo(f"{nome}.eta_pensione", persona["eta_pensione"])
    _quota(f"{nome}.quota_reddito_azioni_datore", persona.get("quota_reddito_azioni_datore", 0))
    if not isinstance(persona.get("tfr_nel_fondo", False), bool):
        errore(f"{nome}.tfr_nel_fondo = {persona['tfr_nel_fondo']!r}: serve true o false")
    for k, v in (persona.get("override") or {}).items():
        if k in ("quota_azionaria_hc", "p_u", "sostituzione_naspi"):
            _quota(f"{nome}.override.{k}", v)
        elif k in ("nu", "sigma_h", "durata_anni"):
            _non_negativo(f"{nome}.override.{k}", v)
        elif k == "rho" and (not isinstance(v, (int, float)) or isinstance(v, bool) or not -1 <= v <= 1):
            errore(f"{nome}.override.rho = {v!r}: la correlazione sta tra -1 e 1")
    g = crescita_reale(persona)
    if not isinstance(g, (int, float)) or isinstance(g, bool) or g <= -1:
        errore(f"{nome}.crescita_reale = {g!r}: serve un numero come frazione (0.01 per l'1%)")


def _valida_pensione_fondo_tfr(blocco, prefisso):
    """Pensione, fondo pensione e TFR maturato: al primo livello (forma `persona`, prefisso vuoto) o dentro
    una persona (forma `persone`, prefisso «persone[i].»)."""
    _oggetto(blocco, "pensione", f"{prefisso}pensione", "netta_annua (e, se serve, eta_fine)")
    _oggetto(blocco, "fondo_pensione", f"{prefisso}fondo_pensione", "valore e quota_azionaria")
    pensione = blocco.get("pensione") or {}
    for k in ("netta_annua", "eta_fine"):
        if k in pensione:
            _non_negativo(f"{prefisso}pensione.{k}", pensione[k])
    fp = blocco.get("fondo_pensione") or {}
    _non_negativo(f"{prefisso}fondo_pensione.valore", fp.get("valore", 0))
    _quota(f"{prefisso}fondo_pensione.quota_azionaria", fp.get("quota_azionaria", 0))
    _non_negativo(f"{prefisso}tfr_maturato_azienda", blocco.get("tfr_maturato_azienda", 0))


def _valida_posizioni_e_nucleo(d):
    for i, pos in enumerate(d.get("posizioni") or []):
        if "asset_class" not in pos or "valore" not in pos:
            errore(f"posizioni[{i}]: servono asset_class e valore")
        _non_negativo(f"posizioni[{i}].valore", pos["valore"])
    for k in ("liquidita", "risparmio_annuo", "altri_attivi"):
        _non_negativo(k, d.get(k, 0))
    if d.get("esposizione_totale_desiderata") is not None:
        _quota("esposizione_totale_desiderata", d["esposizione_totale_desiderata"])


def _valida_correlazione(d, persone):
    """nucleo.correlazione_redditi: null o un numero tra -1 e 1, ammessa solo con due persone."""
    nucleo = d.get("nucleo")
    if nucleo is None:
        return
    if not isinstance(nucleo, dict):
        errore('--dati: "nucleo" deve essere un oggetto (la sola chiave è correlazione_redditi)')
    rho = nucleo.get("correlazione_redditi")
    if rho is None:
        return
    if not isinstance(rho, (int, float)) or isinstance(rho, bool) or not -1 <= rho <= 1:
        errore(f"nucleo.correlazione_redditi = {rho!r}: la correlazione sta tra -1 e 1")
    if persone is None or len(persone) != 2:
        errore("nucleo.correlazione_redditi: ha senso solo con due persone (la lista `persone` di due elementi)")


def leggi_dati(path):
    """Il JSON della persona (o delle due persone) e del patrimonio (schema in references/capitale-umano.md),
    validato. Due forme: `persona` (un oggetto, con pensione, fondo e TFR al primo livello) oppure `persone`
    (una lista di una o due, con pensione, fondo e TFR dentro ciascuna)."""
    if not os.path.exists(path):
        errore(f"--dati: file non trovato: {path}")
    try:
        with open(path, encoding="utf-8-sig") as f:
            d = json.load(f)
    except ValueError as e:
        errore(f"--dati: {path} non è un JSON valido ({e})")
    if "persone" in d and "persona" in d:
        errore('--dati: "persona" e "persone" insieme: usa una sola delle due forme')
    if "persone" in d:
        persone = d["persone"]
        if not isinstance(persone, list) or not 1 <= len(persone) <= 2:
            errore('--dati: "persone" è una lista di una o due persone')
        for k in ("pensione", "fondo_pensione", "tfr_maturato_azienda"):
            if k in d:
                errore(f'--dati: con "persone" la chiave "{k}" va scritta dentro ciascuna persona, non al primo livello')
        for i, persona in enumerate(persone):
            nome = f"persone[{i}]"
            if not isinstance(persona, dict):
                errore(f"--dati: {nome} deve essere un oggetto con profilo, età e reddito")
            _valida_persona(persona, nome)
            _valida_pensione_fondo_tfr(persona, f"{nome}.")
        _valida_posizioni_e_nucleo(d)
        _valida_correlazione(d, persone)
        return d
    persona = d.get("persona")
    if not isinstance(persona, dict):
        errore('--dati: manca "persona", l\'oggetto con profilo, età e reddito')
    _valida_persona(persona, "persona")
    _valida_pensione_fondo_tfr(d, "")
    _valida_posizioni_e_nucleo(d)
    _valida_correlazione(d, None)
    return d


CHIAVI_PERSONA = {"profilo", "settore", "eta", "eta_pensione", "netto_annuo", "crescita_reale", "tfr_annuo", "tfr_nel_fondo",
                  "contributo_datore_fp", "quota_reddito_azioni_datore", "override"}
CHIAVI_NOTE = {
    "": {"persona", "persone", "nucleo", "pensione", "posizioni", "fondo_pensione", "tfr_maturato_azienda", "liquidita",
         "risparmio_annuo", "esposizione_totale_desiderata", "altri_attivi"},
    "persona": CHIAVI_PERSONA,
    "nucleo": {"correlazione_redditi"},
    "pensione": {"netta_annua", "eta_fine"},
    "fondo_pensione": {"valore", "quota_azionaria"},
}
# dentro ciascuna persona della forma `persone`
CHIAVI_NOTE_PERSONE = {
    "": CHIAVI_PERSONA | {"pensione", "fondo_pensione", "tfr_maturato_azienda"},
    "pensione": CHIAVI_NOTE["pensione"],
    "fondo_pensione": CHIAVI_NOTE["fondo_pensione"],
}


def chiavi_sconosciute(dati):
    """Le chiavi del JSON che lo script non legge (un refuso vale zero in silenzio). Le chiavi che iniziano con
    «_» sono note libere; le posizioni non si controllano, perché si copiano dal JSON di it-rebalance con
    campi in più (broker, categoria fiscale, plus)."""
    ignote = []

    def controlla(radice, note_per_sezione, prefisso):
        for sezione, note in note_per_sezione.items():
            blocco = radice if not sezione else radice.get(sezione)
            if not isinstance(blocco, dict):
                continue
            for k in blocco:
                if k not in note and not k.startswith("_"):
                    ignote.append(f"{prefisso}{sezione}.{k}" if sezione else f"{prefisso}{k}")

    controlla(dati, CHIAVI_NOTE, "")
    if isinstance(dati.get("persone"), list):
        for i, persona in enumerate(dati["persone"]):
            if isinstance(persona, dict):
                controlla(persona, CHIAVI_NOTE_PERSONE, f"persone[{i}].")
    return ignote


def verifica_eta(persona, c, nome="persona", due=False):
    """Età coerenti tra loro: chi ha ancora un reddito da lavoro non può essere oltre l'età di pensione.
    `c`: ETA_PENSIONE ed ETA_FINE di questa persona; `nome` compare nei messaggi («persone[1]» con due redditi);
    `due`: la persona è una delle due del nucleo (oltre l'età finale resta da valutare l'altra)."""
    eta, ep, ef = persona["eta"], c["ETA_PENSIONE"], c["ETA_FINE"]
    quale = "eta" if nome == "persona" else f"{nome}.eta"
    if eta >= ef:
        if due:
            errore(f"{quale} ({eta}) non è minore di eta_fine ({ef}): per tenerla nel nucleo alza {nome}.pensione.eta_fine")
        errore(f"{quale} ({eta}) non è minore di eta_fine ({ef}): non resta nulla da valutare")
    reddito = persona.get("netto_annuo", 0) + persona.get("tfr_annuo", 0) + persona.get("contributo_datore_fp", 0)
    if ep < eta and reddito > 0:
        errore(f"eta_pensione ({ep}) è prima di {quale} ({eta}) ma il reddito da lavoro non è zero: "
               "chi è già in pensione mette netto_annuo e tfr_annuo a 0")


def crescita_reale(persona):
    """Crescita reale annua del reddito della persona; senza il dato, l'1%."""
    return persona.get("crescita_reale", 0.01)


def frazione_del_profilo(prof):
    """Frazione lavorata attesa con il profilo (`frazione_lavorata` sui suoi tre parametri)."""
    return frazione_lavorata(prof["p_u"], prof["durata_anni"], prof["sostituzione_naspi"])


def vista_nucleo(dati, profilo, c):
    """La vista interna del nucleo, uguale per le due forme dell'ingresso: la lista delle persone (1 o 2), con
    per ciascuna il profilo effettivo, le età, la pensione, il fondo pensione e il TFR, più le costanti comuni
    e la correlazione tra i redditi (None se non indicata o con una sola persona).
    Forma `persona`: `profilo` è un dizionario e `c` ha ETA_PENSIONE, PENSIONE_NETTA, ETA_FINE.
    Forma `persone`: `profilo` è la lista dei profili e `c["persone"]` la lista delle costanti di ciascuna."""
    if "persone" in dati:
        grezze = [(p, p) for p in dati["persone"]]
        profili = profilo
        costanti = c["persone"]
    else:
        grezze = [(dati["persona"], dati)]
        profili = [profilo]
        costanti = [c]
    persone = []
    for n, ((persona, sede), prof, cp) in enumerate(zip(grezze, profili, costanti), start=1):
        fp = sede.get("fondo_pensione") or {}
        persone.append({"n": n, "persona": persona, "profilo": prof,
                        "eta_pensione": cp["ETA_PENSIONE"], "pensione_netta": cp["PENSIONE_NETTA"],
                        "eta_fine": cp["ETA_FINE"],
                        "fondo": {"valore": fp.get("valore", 0), "quota_azionaria": fp.get("quota_azionaria", 0)},
                        "tfr": sede.get("tfr_maturato_azienda", 0)})
    correlazione = (dati.get("nucleo") or {}).get("correlazione_redditi")
    return {"persone": persone, "R_F": c["R_F"], "NU_PENSIONE": c["NU_PENSIONE"], "correlazione": correlazione}


def bilancio(dati, profilo, c):
    """Diagnosi 1 e 2: le voci della ricchezza totale e le due esposizioni azionarie, sul nucleo (una o due persone).
    `c`: le costanti risolte, come le vuole `vista_nucleo`. Capitale umano, quota azionaria del capitale umano e
    capitale pensionistico sono somme delle persone; `s` è la quota azionaria aggregata del capitale umano
    (HC_az / HC con due persone, None se HC è zero; il valore della persona con una sola)."""
    v = vista_nucleo(dati, profilo, c)
    R_F = v["R_F"]
    per_persona = []
    for p in v["persone"]:
        pers, prof = p["persona"], p["profilo"]
        eta = pers["eta"]
        # il lavoro finisce con la pensione, e comunque all'età finale
        anni_lavoro = max(int(min(p["eta_pensione"], p["eta_fine"]) - eta), 0)
        reddito0 = pers.get("netto_annuo", 0) + pers.get("tfr_annuo", 0) + pers.get("contributo_datore_fp", 0)
        frazione = frazione_del_profilo(prof)
        HC_i = valore_capitale_umano(reddito0, crescita_reale(pers), anni_lavoro, R_F, prof["nu"], frazione)
        s_i = quota_azionaria_effettiva(prof["quota_azionaria_hc"], pers.get("quota_reddito_azioni_datore", 0))
        PP_i = valore_pensione(p["pensione_netta"], int(p["eta_pensione"] - eta), int(p["eta_fine"] - eta),
                               R_F, v["NU_PENSIONE"])
        per_persona.append({"persona": p["n"], "HC": HC_i, "HC_az": s_i * HC_i, "s": s_i, "PP": PP_i,
                            "fondo": p["fondo"]["valore"], "tfr": p["tfr"]})
    n = len(per_persona)
    HC = sum(x["HC"] for x in per_persona)
    HC_az = sum(x["HC_az"] for x in per_persona)
    PP = sum(x["PP"] for x in per_persona)
    if n == 1:
        s = per_persona[0]["s"]
    else:
        s = HC_az / HC if HC else None

    avvisi = []
    posizioni = dati.get("posizioni") or []
    pos_tot = sum(p["valore"] for p in posizioni)
    pos_az = sum(p["valore"] for p in posizioni if p["asset_class"] == "azionario")
    ignote = sorted({p["asset_class"] for p in posizioni if p["asset_class"] not in CLASSI_NOTE})
    if ignote:
        avvisi.append(f"asset_class fuori da {', '.join(CLASSI_NOTE)} contate come non azionarie: {', '.join(ignote)}")
    liquidita = dati.get("liquidita", 0)
    fp_valore = sum(p["fondo"]["valore"] for p in v["persone"])
    fp_az = sum(p["fondo"]["valore"] * p["fondo"]["quota_azionaria"] for p in v["persone"])
    tfr = sum(p["tfr"] for p in v["persone"])

    F_portafoglio = pos_tot + liquidita
    F = F_portafoglio + fp_valore + tfr
    F_az = pos_az + fp_az
    W = F + HC + PP
    if W <= 0:
        errore("ricchezza totale nulla: nessun patrimonio, reddito o pensione da valutare")

    def per_ciascuna(nome, valori):
        """Una voce per persona, con «(persona n)» solo se sono due."""
        return [(f"{nome} (persona {i})" if n == 2 else nome, val, q) for i, (val, q) in enumerate(valori, start=1)]

    voci = [("Portafoglio", pos_tot, pos_az / pos_tot if pos_tot else 0)]
    voci += per_ciascuna("Fondo pensione", [(p["fondo"]["valore"], p["fondo"]["quota_azionaria"]) for p in v["persone"]])
    voci += per_ciascuna("TFR maturato in azienda", [(p["tfr"], 0) for p in v["persone"]])
    voci.append(("Liquidità", liquidita, 0))
    voci += per_ciascuna("Capitale umano, parte azionaria", [(x["HC_az"], 1) for x in per_persona])
    voci += per_ciascuna("Capitale umano, parte obbligazionaria", [(x["HC"] - x["HC_az"], 0) for x in per_persona])
    voci += per_ciascuna("Capitale pensionistico (INPS)", [(x["PP"], 0) for x in per_persona])
    return {
        "voci": [{"nome": nome, "valore": val, "peso": val / W, "quota_azionaria": q} for nome, val, q in voci],
        "F": F, "F_az": F_az, "F_portafoglio": F_portafoglio, "F_az_fondo": fp_az,
        "HC": HC, "HC_az": HC_az, "s": s, "PP": PP, "W": W,
        "esposizione_finanziaria": F_az / F if F > 0 else None,
        "esposizione_totale": (F_az + HC_az) / W,
        "altri_attivi": dati.get("altri_attivi", 0),
        "avvisi": avvisi,
        "n_persone": n,
        "persone": per_persona,
    }


def equivalenza(T, b):
    """La quota azionaria del portafoglio (posizioni e liquidità) che darebbe un'esposizione totale T,
    con fondo pensione e capitale umano fermi; limitata a [0, 1]. Calcolo, non target."""
    if b["F_portafoglio"] <= 0:
        return {"x": None, "limite": None,
                "messaggio": f"nessun portafoglio su cui calcolarla (posizioni e liquidità a zero); {ETICHETTA_EQUIVALENZA}"}
    fermo = b["HC_az"] + b["F_az_fondo"]
    x = (T * b["W"] - fermo) / b["F_portafoglio"]
    if x > 1:
        massimo = (b["F_portafoglio"] + fermo) / b["W"]
        return {"x": 1, "limite": "max",
                "messaggio": f"anche con il portafoglio al 100% in azioni l'esposizione totale resta al {pct(massimo)}, "
                             f"sotto il {pct(T)} desiderato; {ETICHETTA_EQUIVALENZA}"}
    if x < 0:
        minimo = fermo / b["W"]
        return {"x": 0, "limite": "min",
                "messaggio": f"anche con il portafoglio senza azioni l'esposizione totale è già al {pct(minimo)}, "
                             f"sopra il {pct(T)} desiderato; {ETICHETTA_EQUIVALENZA}"}
    return {"x": x, "limite": None,
            "messaggio": f"per un'esposizione totale del {pct(T)} il portafoglio dovrebbe stare al {pct(x)} in azioni; "
                         f"{ETICHETTA_EQUIVALENZA}"}


def correlazione_propria(corr, rho_1, rho_2):
    """La correlazione `c` tra le parti proprie degli shock di reddito delle due persone, ricavata dalla
    correlazione complessiva `corr` (nucleo.correlazione_redditi) e dalle due correlazioni con la borsa:
    c = (corr − ρ_1ρ_2) / √((1−ρ_1²)(1−ρ_2²)). Con `corr` None c = 0: i redditi si muovono insieme solo
    attraverso la borsa. Se c esce da [−1, 1] (o, con un ρ = ±1, corr non è ρ_1ρ_2) è un errore che dice
    l'intervallo ammesso con quei due profili."""
    if corr is None:
        return 0.0
    prodotto = rho_1 * rho_2
    radice = math.sqrt(max((1 - rho_1 ** 2) * (1 - rho_2 ** 2), 0.0))
    if radice == 0:
        c = 0.0 if abs(corr - prodotto) <= 1e-9 else None
    else:
        c = (corr - prodotto) / radice
    if c is None or abs(c) > 1 + 1e-9:
        # il valore com'è scritto e i limiti con tre decimali: un valore appena fuori non si legge uguale al limite
        errore(f"correlazione_redditi = {str(corr).replace('.', ',')}: con questi due profili sta tra "
               f"{numero(prodotto - radice, 3)} e {numero(prodotto + radice, 3)}")
    return max(-1.0, min(1.0, c))


def proiezione(dati, profilo, c, quote_glide, n_sim, seed):
    """Diagnosi 3: anno per anno fino a 5 anni dopo la pensione più lontana (o dopo l'età attuale, se è più
    alta), senza superare l'età finale meno uno dell'ultima persona che ci arriva. Percorso atteso (rendimenti
    e crescita ai valori centrali) e fascia P10-P50-P90 dell'esposizione totale da un Monte Carlo con shock di
    borsa e di reddito correlati (Ibbotson et al. 2007, eq. A.6-A.9).
    Il patrimonio è in contenitori: il portafoglio del nucleo (posizioni e liquidità, con la quota azionaria di
    oggi o quella del glide path dall'anno 1), e per ciascuna persona il fondo pensione (con la sua quota) e il
    TFR in azienda (obbligazionario). Ogni anno di lavoro di una persona il risparmio del nucleo entra nel
    portafoglio in proporzione ai redditi ancora in corso, il suo contributo del datore nel suo fondo e il suo
    TFR nel suo contenitore TFR, o nel fondo con tfr_nel_fondo: quello che esce dal capitale umano entra nel
    patrimonio. L'anno 0 è la fotografia di oggi e coincide con la diagnosi 2. Le righe hanno l'età della
    persona 1 (`eta`) e, con due persone, quella della persona 2 (`eta_2`), e in `persone` i numeri di ciascuna:
    HC, PP, fondo, TFR e `reddito`, il flusso di quell'anno che il capitale umano sconta (zero nell'anno 0 e dalla
    pensione).
    Monte Carlo: la persona 1 usa il generatore del seme; la parte propria dello shock della persona 2 viene
    da un secondo generatore (seme + 1), con correlazione `correlazione_propria` con quella della persona 1."""
    v = vista_nucleo(dati, profilo, c)
    R_F, NU_P = v["R_F"], v["NU_PENSIONE"]
    persone = []
    for x in v["persone"]:
        pers, prof = x["persona"], x["profilo"]
        tfr_annuo, contributo = pers.get("tfr_annuo", 0), pers.get("contributo_datore_fp", 0)
        persone.append({
            "eta0": pers["eta"], "ep": x["eta_pensione"], "ef": x["eta_fine"], "pensione": x["pensione_netta"],
            "stop": min(x["eta_pensione"], x["eta_fine"]),     # età a cui finisce il reddito da lavoro
            "g": crescita_reale(pers), "tfr_annuo": tfr_annuo, "contributo": contributo,
            "nel_fondo": bool(pers.get("tfr_nel_fondo", False)),
            "reddito0": pers.get("netto_annuo", 0) + tfr_annuo + contributo,
            "frazione": frazione_del_profilo(prof),
            "s": quota_azionaria_effettiva(prof["quota_azionaria_hc"], pers.get("quota_reddito_azioni_datore", 0)),
            "nu": prof["nu"], "rho": prof["rho"], "sigma_h": prof["sigma_h"],
            "q_fondo": x["fondo"]["quota_azionaria"], "FP0": x["fondo"]["valore"], "TFR0": x["tfr"]})
    due = len(persone) == 2
    corr_propria = correlazione_propria(v["correlazione"], persone[0]["rho"], persone[1]["rho"]) if due else 0.0
    b0 = bilancio(dati, profilo, c)
    P0 = b0["F_portafoglio"]
    q0 = (b0["F_az"] - b0["F_az_fondo"]) / P0 if P0 > 0 else 0.0
    risparmio = dati.get("risparmio_annuo", 0)
    H0 = sum(x["reddito0"] for x in persone)
    # parte del risparmio legata al reddito di ciascuno (1 con una persona: il calcolo di oggi)
    peso = [x["reddito0"] / H0 if H0 else 0.0 for x in persone]
    t_max = max(min(max(max(int(x["stop"]), x["eta0"]) + 5 - x["eta0"] for x in persone),
                    max(int(x["ef"]) - 1 - x["eta0"] for x in persone)), 0)
    anni = t_max + 1
    avvisi = []
    if quote_glide is not None and len(quote_glide) < anni:
        avvisi.append(f"glide path più corto della proiezione ({len(quote_glide)} anni su {anni}): "
                      "tenuta l'ultima quota per gli anni successivi")

    def quota(t):
        if t == 0 or quote_glide is None or not len(quote_glide):
            return q0
        return quote_glide[min(t, len(quote_glide) - 1)]

    rng = np.random.default_rng(seed)
    rng2 = np.random.default_rng(seed + 1) if due else None
    P = float(P0)
    FP = [float(x["FP0"]) for x in persone]
    TFR = [float(x["TFR0"]) for x in persone]
    h_sim = [np.full(n_sim, float(x["reddito0"])) for x in persone]
    P_sim = np.full(n_sim, P)
    FP_sim = [np.full(n_sim, f) for f in FP]
    TFR_sim = [np.full(n_sim, f) for f in TFR]
    righe, sorpasso, sorpasso_2, sopra_prima = [], None, None, None
    for t in range(anni):
        eta = [x["eta0"] + t for x in persone]
        HC_i, HC_sim_i, PP_i, PP = [], [], [], 0.0
        for x, e, hs in zip(persone, eta, h_sim):
            anni_lavoro = max(int(x["stop"] - e), 0)
            fattore_hc = valore_capitale_umano(1.0, x["g"], anni_lavoro, R_F, x["nu"], x["frazione"])
            HC_i.append(x["reddito0"] * (1 + x["g"]) ** t * fattore_hc if anni_lavoro > 0 else 0.0)
            HC_sim_i.append(hs * fattore_hc if anni_lavoro > 0 else np.zeros(n_sim))
            PP_i.append(valore_pensione(x["pensione"], int(x["ep"] - e), int(x["ef"] - e), R_F, NU_P))
            PP += PP_i[-1]
        HC = sum(HC_i)
        q = quota(t)
        F = P + sum(FP) + sum(TFR)
        W = F + HC + PP
        az_fondo = sum(x["q_fondo"] * f for x, f in zip(persone, FP))
        esposizione = (q * P + az_fondo + sum(x["s"] * h for x, h in zip(persone, HC_i))) / W
        esp_sim = ((q * P_sim + sum(x["q_fondo"] * f for x, f in zip(persone, FP_sim))
                    + sum(x["s"] * h for x, h in zip(persone, HC_sim_i)))
                   / (P_sim + sum(FP_sim) + sum(TFR_sim) + sum(HC_sim_i) + PP))
        riga = {"eta": eta[0]}
        if due:
            riga["eta_2"] = eta[1]
        riga.update({"F": F, "portafoglio": P, "fondo": sum(FP), "tfr": sum(TFR),
                     "az_portafoglio": q * P, "az_fondo": az_fondo, "HC": float(HC), "PP": float(PP),
                     "quota_hc": float(HC / W), "esposizione": float(esposizione),
                     "p10": float(np.percentile(esp_sim, 10)), "p50": float(np.percentile(esp_sim, 50)),
                     "p90": float(np.percentile(esp_sim, 90))})
        riga["persone"] = [
            # all'anno 0 il capitale umano è quello del bilancio, senza la differenza di arrotondamento del fattore
            {"HC": float(b0["persone"][i]["HC"] if t == 0 else HC_i[i]), "PP": float(PP_i[i]),
             "reddito": float(x["reddito0"] * (1 + x["g"]) ** t * x["frazione"])
                        if 1 <= t <= int(x["stop"] - x["eta0"]) else 0.0,
             "fondo": FP[i], "tfr": TFR[i]} for i, x in enumerate(persone)]
        righe.append(riga)
        sopra = F > HC
        if sopra_prima is False and sopra and sorpasso is None:
            sorpasso = eta[0]
            sorpasso_2 = eta[1] if due else None
        sopra_prima = sopra
        # anno successivo: rendimenti, poi i flussi di chi lavora ancora
        lavora = [e < x["stop"] and x["reddito0"] > 0 for x, e in zip(persone, eta)]
        crescita = [(1 + x["g"]) ** t for x in persone]
        P = P * (1 + q * REND_AZ_REALE + (1 - q) * REND_OBB_REALE)
        for i, x in enumerate(persone):
            FP[i] = FP[i] * (1 + x["q_fondo"] * REND_AZ_REALE + (1 - x["q_fondo"]) * REND_OBB_REALE)
            TFR[i] = TFR[i] * (1 + REND_OBB_REALE)
        if any(lavora):
            P += risparmio * sum(peso[i] * crescita[i] for i in range(len(persone)) if lavora[i])
        for i, x in enumerate(persone):
            if lavora[i]:
                FP[i] += (x["contributo"] + (x["tfr_annuo"] if x["nel_fondo"] else 0)) * crescita[i]
                TFR[i] += (0 if x["nel_fondo"] else x["tfr_annuo"]) * crescita[i]
        z_s, e_1 = rng.standard_normal(n_sim), rng.standard_normal(n_sim)
        parti_proprie = [e_1]
        if due:
            w = rng2.standard_normal(n_sim)
            parti_proprie.append(corr_propria * e_1 + math.sqrt(1 - corr_propria ** 2) * w)
        r_az = np.exp(math.log(1 + REND_AZ_REALE) + SIGMA_AZ * z_s) - 1
        P_sim = P_sim * (1 + q * r_az + (1 - q) * REND_OBB_REALE)
        for i, x in enumerate(persone):
            FP_sim[i] = FP_sim[i] * (1 + x["q_fondo"] * r_az + (1 - x["q_fondo"]) * REND_OBB_REALE)
            TFR_sim[i] = TFR_sim[i] * (1 + REND_OBB_REALE)
        k = [h_sim[i] / x["reddito0"] if lavora[i] else None for i, x in enumerate(persone)]
        if any(lavora):
            P_sim = P_sim + risparmio * sum(peso[i] * k[i] for i in range(len(persone)) if lavora[i])
        for i, x in enumerate(persone):
            if lavora[i]:
                FP_sim[i] = FP_sim[i] + (x["contributo"] + (x["tfr_annuo"] if x["nel_fondo"] else 0)) * k[i]
                TFR_sim[i] = TFR_sim[i] + (0 if x["nel_fondo"] else x["tfr_annuo"]) * k[i]
        for i, x in enumerate(persone):
            z_h = x["rho"] * z_s + math.sqrt(1 - x["rho"] ** 2) * parti_proprie[i]
            h_sim[i] = h_sim[i] * np.exp(math.log(1 + x["g"]) + x["sigma_h"] * z_h)
    if righe and righe[0]["F"] > righe[0]["HC"]:
        stato = "gia_superato"
    elif sorpasso is not None:
        stato = "entro_la_proiezione"
    else:
        stato = "non_prima_della_fine"
    return {"anni": righe, "eta_sorpasso": sorpasso, "eta_sorpasso_2": sorpasso_2, "stato_sorpasso": stato,
            "avvisi": avvisi}


def stampa_proiezione(p, eta_fine=None):
    """Con due persone l'età è «35/38»; `eta_fine`: le età finali delle persone, e chi l'ha passata si legge «—»
    (solo nella stampa: le righe e il JSON tengono l'età)."""
    anni = p["anni"]
    due = bool(anni) and "eta_2" in anni[0]

    def eta(valore, i):
        return "—" if eta_fine is not None and valore > eta_fine[i] else valore
    larghezza = 7 if due else 4     # «35/38» con due persone
    print("\n3. PROIEZIONE (euro di oggi; esposizione totale attesa e percentili del Monte Carlo)")
    print(f"   {'Età':>{larghezza}}{'Finanziario':>14}{'Cap. umano':>14}{'Pensione':>13}{'Peso c.u.':>11}{'Esposizione':>13}"
          f"{'P10 · P50 · P90':>24}")
    for i, r in enumerate(anni):
        if i % 5 and i != len(anni) - 1:
            continue
        colonna = f"{eta(r['eta'], 0)}/{eta(r['eta_2'], 1)}" if due else r["eta"]
        print(f"   {colonna:>{larghezza}}{euro(r['F']):>14}{euro(r['HC']):>14}{euro(r['PP']):>13}{pct(r['quota_hc']):>11}"
              f"{pct(r['esposizione']):>13}{pct(r['p10']) + ' · ' + pct(r['p50']) + ' · ' + pct(r['p90']):>24}")
    if p["stato_sorpasso"] == "entro_la_proiezione":
        if due:
            print(f"   Il patrimonio finanziario supera il capitale umano a {eta(p['eta_sorpasso'], 0)} anni della persona 1 "
                  f"({eta(p['eta_sorpasso_2'], 1)} della persona 2).")
        else:
            print(f"   Il patrimonio finanziario supera il capitale umano a {p['eta_sorpasso']} anni.")
    elif p["stato_sorpasso"] == "gia_superato":
        print("   Il patrimonio finanziario supera già il capitale umano.")
    else:
        print("   Il patrimonio finanziario non supera il capitale umano prima della fine della proiezione.")
    print("   La mediana P50 sta di solito un po' sopra l'esposizione attesa: un portafoglio misto ribilanciato ogni "
          "anno cresce, in mediana, più della media dei suoi pezzi.")
    for a in p["avvisi"]:
        print(f"   ⚠️  {a}")


def leggi_composizione(path):
    """Composizione settoriale degli strumenti, da un CSV in uno dei due formati (righe «#» saltate, BOM ammesso):
    strumento;dimensione;voce;peso scritto da importa-composizione-etf.py, di cui contano le righe «settore»
    (le righe «paese», «titolo» e «valuta» servono al look-through), oppure strumento;settore;peso compilato a mano.
    La chiave è il campo «strumento» del CSV: un ISIN o un nome (vedi chiave_composizione).
    Pesi in frazione o in percento (se quelli di uno strumento sommano più di 1,5), virgola o punto."""
    if not os.path.exists(path):
        errore(f"--composizione: file non trovato: {path}")
    with open(path, "rb") as f:
        grezzo = f.read()
    try:
        testo = grezzo.decode("utf-8-sig")
    except UnicodeDecodeError:
        testo = grezzo.decode("cp1252", errors="replace")   # «CSV» semplice di Excel italiano
    righe = [r for r in testo.splitlines() if r.strip(" ;\t") and not r.lstrip().startswith("#")]
    lettore = csv.DictReader(righe, delimiter=";")
    colonne = {c.strip() for c in lettore.fieldnames or ()}
    importato = {"strumento", "dimensione", "voce", "peso"} <= colonne
    if not importato and not {"strumento", "settore", "peso"} <= colonne:
        errore("--composizione: servono le colonne strumento;dimensione;voce;peso (da importa-composizione-etf.py) "
               "o strumento;settore;peso")
    comp = {}
    for r in lettore:
        r = {k.strip(): (v or "").strip() for k, v in r.items() if k is not None}   # «;» in fondo alle righe
        if not any(r.values()):
            continue
        if importato:
            if r["dimensione"] not in ("settore", "paese", "titolo", "valuta"):
                errore(f"--composizione: dimensione {r['dimensione']!r} sconosciuta ({r['strumento']}): "
                       "attese «settore», «paese», «titolo» o «valuta»")
            if r["dimensione"] != "settore":
                continue
            r["settore"] = r["voce"]
        if r["settore"] not in SETTORI_GICS:
            errore(f"--composizione: settore {r['settore']!r} non GICS: usa uno di {', '.join(SETTORI_GICS)}")
        try:
            peso = _numero_csv(r["peso"].rstrip("%"))
        except ValueError:
            errore(f"--composizione: peso {r['peso']!r} non numerico ({r['strumento']})")
        if r["peso"].endswith("%"):
            peso /= 100
        settori = comp.setdefault(r["strumento"], {})
        settori[r["settore"]] = settori.get(r["settore"], 0) + peso
    for strumento, settori in comp.items():
        totale = sum(settori.values())
        if totale > 1.5:
            for k in settori:
                settori[k] /= 100
            totale /= 100
        if abs(totale - 1) > 0.02:
            errore(f"--composizione: i pesi di {strumento!r} sommano a {pct(totale)}, non a 100%")
    return comp


def chiave_composizione(pos, composizione):
    """La chiave con cui una posizione trova la sua composizione: prima l'ISIN, poi il nome dello strumento
    (spazi ai bordi tolti, maiuscole rispettate: un refuso deve restare visibile tra i mancanti). None se nessuna."""
    for campo in ("isin", "strumento"):
        chiave = (pos.get(campo) or "").strip()
        if chiave and chiave in composizione:
            return chiave
    return None


def nome_posizione(pos):
    """Come l'utente vede la posizione nel report: lo strumento, o l'ISIN se manca."""
    return (pos.get("strumento") or pos.get("isin") or "(senza strumento)").strip()


def sovrapposizione(posizioni, composizione, settore, F_az, HC_az, pesi_mondo, HC_az_totale=None):
    """Diagnosi 4: quanto della parte azionaria del portafoglio sta nel settore del proprio lavoro, contro il
    mercato mondiale, e l'esposizione combinata se la parte azionaria del capitale umano sta tutta lì.
    Contano solo le posizioni azionarie con una composizione; le altre sono elencate in «mancanti».
    `HC_az`: il capitale umano azionario di chi lavora in questo settore; `HC_az_totale` (default `HC_az`): quello
    di tutto il nucleo, che sta nel denominatore dell'esposizione combinata."""
    con, num, mancanti = 0.0, 0.0, []
    for p in posizioni:
        if p["asset_class"] != "azionario":
            continue
        chiave = chiave_composizione(p, composizione)
        if chiave is None:
            mancanti.append(nome_posizione(p))
            continue
        con += p["valore"]
        num += p["valore"] * composizione[chiave].get(settore, 0)
    quota = num / con if con else None
    peso_mondo = pesi_mondo[settore]
    rapporto = quota / peso_mondo if quota is not None else None
    totale = HC_az if HC_az_totale is None else HC_az_totale
    combinata = (F_az * quota + HC_az) / (F_az + totale) if quota is not None and F_az + totale > 0 else None
    return {"settore": settore, "quota_settore_fin": quota, "peso_mondo": peso_mondo, "rapporto": rapporto,
            "esposizione_combinata": combinata, "sovrappeso": bool(rapporto is not None and rapporto > SOGLIA_SOVRAPPESO),
            "mancanti": mancanti}


def sovrapposizione_nucleo(posizioni, composizione, vista, bilancio, pesi_mondo):
    """Diagnosi 4 sul nucleo: una voce per settore distinto, nell'ordine in cui compare, con le chiavi di
    `sovrapposizione` più `persone` (i numeri di chi lavora in quel settore). Il numeratore dell'esposizione
    combinata somma il capitale umano azionario di chi sta nel settore; il denominatore quello di tutto il nucleo,
    anche di chi non ha un settore (è ricchezza che sta fuori). Settore di una persona: `settore`, o quello di
    default del suo profilo. Ritorna (voci, numeri delle persone senza settore)."""
    A = sum(q["valore"] for q in posizioni
            if q["asset_class"] == "azionario" and chiave_composizione(q, composizione) is not None)
    per_settore, senza = {}, []
    for p in vista["persone"]:
        settore = p["persona"].get("settore") or p["profilo"].get("settore_default")
        if settore:
            per_settore.setdefault(settore, []).append(p["n"])
        else:
            senza.append(p["n"])
    HC_az = {x["persona"]: x["HC_az"] for x in bilancio["persone"]}
    voci = []
    for settore, chi in per_settore.items():
        z = sovrapposizione(posizioni, composizione, settore, A, sum(HC_az[n] for n in chi), pesi_mondo,
                            HC_az_totale=bilancio["HC_az"])
        z["persone"] = chi
        voci.append(z)
    return voci, senza


def _righe_settore(z, rientro, qui):
    righe = []
    if z["quota_settore_fin"] is None:
        righe.append("Nessuna posizione azionaria con una composizione: aggiungi le righe nel CSV di --composizione.")
    else:
        righe.append(f"Nel portafoglio azionario: {pct(z['quota_settore_fin'])}; nel mercato mondiale (MSCI ACWI): "
                     f"{pct(z['peso_mondo'])}, cioè {numero(z['rapporto'], 1)} volte.")
    if z["esposizione_combinata"] is not None:
        righe.append(f"Azioni del portafoglio più parte azionaria del capitale umano, quota in questo settore: "
                     f"{pct(z['esposizione_combinata'])} ({qui}).")
    if z["sovrappeso"]:
        righe.append(f"⚠️  Il settore pesa più di {numero(SOGLIA_SOVRAPPESO, 0)} volte il mercato: reddito e portafoglio "
                     "dipendono dalla stessa parte dell'economia.")
    for r in righe:
        print(f"{rientro}{r}")


def stampa_settore(voci, senza=(), due=False):
    """Diagnosi 4: con una persona la sezione di oggi; con due una sottosezione per settore del nucleo e, se
    serve, chi è senza settore."""
    if not due:
        z = voci[0]
        print(f"\n4. SOVRAPPOSIZIONE SETTORIALE: {SETTORI_GICS[z['settore']]} ({z['settore']})")
        _righe_settore(z, "   ", "si assume che il capitale umano azionario sia tutto qui")
    else:
        print("\n4. SOVRAPPOSIZIONE SETTORIALE (una sezione per settore del nucleo)")
        for z in voci:
            chi = "persone " + " e ".join(map(str, z["persone"])) if len(z["persone"]) > 1 else f"persona {z['persone'][0]}"
            print(f"   {SETTORI_GICS[z['settore']]} ({z['settore']}), {chi}:")
            _righe_settore(z, "     ", "si assume che il capitale umano azionario di chi lavora in questo settore sia "
                                       "tutto qui; quello degli altri conta nel totale")
    if voci[0]["mancanti"]:
        print(f"   Senza composizione, esclusi dal calcolo: {', '.join(voci[0]['mancanti'])}.")
    if senza:
        print(f"   Senza settore, fuori da questa diagnosi: {', '.join(f'persona {n}' for n in senza)}.")
    print("   Il fondo pensione non entra nel calcolo: la sua composizione non è disponibile.")


NOMI_PARAMETRI = {"s": "quota azionaria del capitale umano", "nu": "premio ν del profilo", "g": "crescita reale del reddito",
                  "p_u": "probabilità di perdere il lavoro", "r_f": "tasso reale privo di rischio",
                  "reddito_fermo": "il reddito si ferma"}
NOTA_REDDITO_FERMO = ("   «Il reddito si ferma»: capitale umano di quella persona a zero da oggi; la sua pensione resta "
                      "quella dichiarata, nella realtà sarebbe più bassa.")


def punti(frazione):
    """Differenza di esposizione in punti percentuali, con un decimale; zero senza segno («0,0 punti»)."""
    v = round(frazione * 100, 1)
    return "0,0 punti" if v == 0 else f"{numero(v, 1, segno=True)} punti"


def etichetta_punti(frazione):
    """Variazione di un parametro in punti: «+10 punti», «+1,5 punti», «-1 punto»."""
    v = round(frazione * 100, 6)
    testo = numero(v, 0 if v == int(v) else 1, segno=True)
    return f"{testo} {'punto' if abs(v) == 1 else 'punti'}"


def sensibilita(dati, profilo, c):
    """Diagnosi 5: un parametro alla volta, capitale umano ed esposizione totale rispetto al caso base.
    I parametri personali (s, ν, g, p_u) si variano una persona alla volta, r_f è comune; ogni riga porta
    `persona` (1, 2, o None per r_f). Con due persone in più «il reddito si ferma» per ciascuna: netto, TFR e
    contributo del datore di quella persona a zero da oggi, il resto fermo (anche la sua pensione).
    Ordinate per l'effetto più ampio sull'esposizione totale, con le varianti dello stesso parametro e della
    stessa persona vicine."""
    import copy
    base = bilancio(dati, profilo, c)["esposizione_totale"]
    forma_persone = "persone" in dati
    profili = vista_nucleo(dati, profilo, c)["persone"]
    due = len(profili) == 2

    def con_profilo(i, **modifiche):
        """Il profilo (o la lista dei profili) con quello della persona i modificato."""
        if not forma_persone:
            return dict(profilo, **modifiche)
        return [dict(p, **modifiche) if k == i else p for k, p in enumerate(profilo)]

    def con_persona(i, **modifiche):
        d = copy.deepcopy(dati)
        (d["persone"][i] if forma_persone else d["persona"]).update(modifiche)
        return d

    varianti = []
    for i, x in enumerate(profili):
        pr, n = x["profilo"], i + 1
        varianti += [
            ("s", n, etichetta_punti(0.10), dati, con_profilo(i, quota_azionaria_hc=min(pr["quota_azionaria_hc"] + 0.10, 1)), c),
            ("s", n, etichetta_punti(-0.10), dati, con_profilo(i, quota_azionaria_hc=max(pr["quota_azionaria_hc"] - 0.10, 0)), c),
            ("nu", n, etichetta_punti(0.015), dati, con_profilo(i, nu=pr["nu"] + 0.015), c),
            ("nu", n, etichetta_punti(-0.015), dati, con_profilo(i, nu=max(pr["nu"] - 0.015, 0)), c),
            ("g", n, pct(0, 0), con_persona(i, crescita_reale=0.0), profilo, c),
            ("g", n, pct(0.02, 0), con_persona(i, crescita_reale=0.02), profilo, c),
            ("p_u", n, "× 2", dati, con_profilo(i, p_u=min(pr["p_u"] * 2, 1)), c),
        ]
    varianti += [
        ("r_f", None, etichetta_punti(0.01), dati, profilo, dict(c, R_F=c["R_F"] + 0.01)),
        ("r_f", None, etichetta_punti(-0.01), dati, profilo, dict(c, R_F=c["R_F"] - 0.01)),
    ]
    if due:
        for i in range(2):
            varianti.append(("reddito_fermo", i + 1, "da oggi",
                             con_persona(i, netto_annuo=0, tfr_annuo=0, contributo_datore_fp=0), profilo, c))
    righe = []
    for parametro, persona, variante, d, prof, cc in varianti:
        b = bilancio(d, prof, cc)
        righe.append({"parametro": parametro, "persona": persona, "variante": variante, "HC": b["HC"],
                      "esposizione_totale": b["esposizione_totale"], "delta": b["esposizione_totale"] - base})
    ampiezza = {}
    for r in righe:
        gruppo = (r["parametro"], r["persona"])
        ampiezza[gruppo] = max(ampiezza.get(gruppo, 0), abs(r["delta"]))
    ordine = sorted(ampiezza, key=lambda k: -ampiezza[k])
    return sorted(righe, key=lambda r: ordine.index((r["parametro"], r["persona"])))


def stampa_sensibilita(righe, due=False):
    """Con due persone il parametro personale porta «(persona N)», e sotto la tabella la nota sul reddito fermo."""
    def nome(r):
        testo = NOMI_PARAMETRI[r["parametro"]]
        return f"{testo} (persona {r['persona']})" if due and r["persona"] is not None else testo
    larghezza = max([38] + [len(nome(r)) + 2 for r in righe])
    print("\n5. SENSIBILITÀ (un parametro alla volta, dal più influente)")
    print(f"   {'Parametro':<{larghezza}}{'Variante':>12}{'Cap. umano':>14}{'Esposizione':>13}{'Differenza':>14}")
    for r in righe:
        print(f"   {nome(r):<{larghezza}}{r['variante']:>12}{euro(r['HC']):>14}"
              f"{pct(r['esposizione_totale']):>13}{punti(r['delta']):>14}")
    if any(r["parametro"] == "reddito_fermo" for r in righe):
        print(NOTA_REDDITO_FERMO)


def eta_intera(valore, nome, note, chi=""):
    """Il modello lavora ad anni interi: un'età frazionaria (proiezione-inps.py le accetta) si arrotonda per
    difetto, dicendolo. `chi`: «(persona 2)» quando le persone sono due."""
    if valore != int(valore):
        note.append(f"{nome} {numero(valore, 1)}{chi} arrotondata per difetto a {int(valore)}: il modello lavora ad anni interi")
    return int(valore)


def _risolvi_costanti_persone(dati, nomi_set, note):
    """Forma `persone`: età di pensione e pensione netta si scrivono dentro ciascuna persona (da fuori non si
    capisce di chi sono); l'età finale è --set > persone[i].pensione.eta_fine > 90."""
    for nome in ("ETA_PENSIONE", "PENSIONE_NETTA"):
        if nome in nomi_set or globals()[nome] is not None:
            errore(f"{nome}: con \"persone\" va scritto dentro ciascuna persona (eta_pensione, pensione.netta_annua), "
                   "non con --set o --from: da fuori non si capisce di chi è")
    due = len(dati["persone"]) == 2
    costanti, origini = [], []
    for i, persona in enumerate(dati["persone"]):
        chi = f" (persona {i + 1})" if due else ""
        pensione = persona.get("pensione") or {}
        if persona.get("eta_pensione") is None:
            errore(f"manca l'età di pensione: indicala in --dati (persone[{i}].eta_pensione)")
        if pensione.get("netta_annua") is None:
            errore(f"manca la pensione netta annua: indicala in --dati (persone[{i}].pensione.netta_annua)")
        if "ETA_FINE" in nomi_set:
            eta_fine, origine_fine = ETA_FINE, "set"
        elif pensione.get("eta_fine") is not None:
            eta_fine, origine_fine = pensione["eta_fine"], "dati"
        else:
            eta_fine, origine_fine = 90, "default"
        costanti.append({"ETA_PENSIONE": eta_intera(persona["eta_pensione"], "età di pensione", note, chi),
                         "PENSIONE_NETTA": pensione["netta_annua"],
                         "ETA_FINE": eta_intera(eta_fine, "età finale", note, chi)})
        origini.append({"ETA_PENSIONE": "dati", "PENSIONE_NETTA": "dati", "ETA_FINE": origine_fine})
    return {"R_F": R_F, "NU_PENSIONE": NU_PENSIONE, "persone": costanti}, origini


def risolvi_costanti(dati, nomi_set, note):
    """Età di pensione, pensione netta ed età finale con la precedenza --set > --dati > --from > default.
    Le età diventano intere; quando --dati scavalca un valore letto con --from lo aggiunge alle note.
    Con `persone`: `c` ha R_F, NU_PENSIONE e la lista `persone` delle costanti di ciascuna, `origine` è una
    lista (una voce per persona)."""
    global ETA_PENSIONE, PENSIONE_NETTA, ETA_FINE
    if "persone" in dati:
        return _risolvi_costanti_persone(dati, nomi_set, note)
    persona, pensione = dati["persona"], dati.get("pensione") or {}
    origine = {}
    for nome, valore_dati, default in (("ETA_PENSIONE", persona.get("eta_pensione"), None),
                                       ("PENSIONE_NETTA", pensione.get("netta_annua"), None),
                                       ("ETA_FINE", pensione.get("eta_fine"), 90)):
        if nome in nomi_set:
            origine[nome] = "set"
        elif valore_dati is not None:
            letto = globals()[nome]
            if letto is not None and letto != default and letto != valore_dati:
                note.append(f"{nome}: uso {valore_dati} da --dati, non {letto} letto con --from "
                            "(per usare il valore di --from, togli la chiave da --dati)")
            globals()[nome] = valore_dati
            origine[nome] = "dati"
        elif globals()[nome] is not None and globals()[nome] != default:
            origine[nome] = "from"
        else:
            origine[nome] = "default"
    if ETA_PENSIONE is None:
        errore("manca l'età di pensione: indicala in --dati (persona.eta_pensione), con --from del JSON di "
               "proiezione-inps.py o con --set ETA_PENSIONE=67")
    if PENSIONE_NETTA is None:
        errore("manca la pensione netta annua: indicala in --dati (pensione.netta_annua), con --from del JSON di "
               "netto-pensione.py o con --set PENSIONE_NETTA=18000")
    _non_negativo("PENSIONE_NETTA", PENSIONE_NETTA)
    _non_negativo("ETA_PENSIONE", ETA_PENSIONE)
    ETA_PENSIONE = eta_intera(ETA_PENSIONE, "età di pensione", note)
    ETA_FINE = eta_intera(ETA_FINE, "età finale", note)
    c = {"R_F": R_F, "NU_PENSIONE": NU_PENSIONE, "ETA_FINE": ETA_FINE, "ETA_PENSIONE": ETA_PENSIONE,
         "PENSIONE_NETTA": PENSIONE_NETTA}
    return c, origine


def stampa_bilancio(b, eq):
    print("\n1. BILANCIO PATRIMONIALE TOTALE (euro di oggi)")
    larghezza = max(40, max(len(v["nome"]) for v in b["voci"]) + 2)
    print(f"   {'Voce':<{larghezza}}{'Valore':>14}{'Peso':>9}{'Azioni':>9}")
    for v in b["voci"]:
        print(f"   {v['nome']:<{larghezza}}{euro(v['valore']):>14}{pct(v['peso']):>9}{pct(v['quota_azionaria'], 0):>9}")
    print(f"   {'Ricchezza totale':<{larghezza}}{euro(b['W']):>14}{pct(1, 0):>9}")
    if b["altri_attivi"]:
        print(f"   Altri attivi (casa e simili, fuori dall'esposizione): {euro(b['altri_attivi'])}")
    for a in b["avvisi"]:
        print(f"   ⚠️  {a}")

    print("\n2. ESPOSIZIONE AZIONARIA")
    ef = b["esposizione_finanziaria"]
    print(f"   Patrimonio finanziario: {pct(ef) if ef is not None else 'n/d'} in azioni")
    print(f"   Ricchezza totale:       {pct(b['esposizione_totale'])} in azioni")
    peso_hc = b["HC"] / b["W"]
    blocchi = {"il capitale umano": b["HC"], "il capitale pensionistico": b["PP"], "il patrimonio finanziario": b["F"]}
    maggiore = max(blocchi, key=blocchi.get)
    print(f"   Peso del capitale umano sulla ricchezza totale: {pct(peso_hc)}; sua quota azionaria: {pct(b['s'], 0) if b['s'] is not None else 'n/d'}.")
    if maggiore == "il patrimonio finanziario":
        print(f"   Il blocco più grande è il patrimonio finanziario ({pct(b['F'] / b['W'])}): "
              "l'esposizione totale gli somiglia.")
    else:
        print(f"   Il blocco più grande è {maggiore} ({pct(blocchi[maggiore] / b['W'])}): l'esposizione totale "
              "dipende soprattutto da lui, non dal portafoglio.")
    if eq is not None:
        print(f"   Equivalenza: {eq['messaggio']}")


def main():
    args = cli(__doc__.strip().splitlines()[0].split("— ", 1)[1], spazio=globals(), json="stdout", da_json=DA_JSON,
               argomenti=[(("--dati",), {"metavar": "FILE", "help": "JSON di persona e patrimonio (default: l'esempio)"}),
                          (("--composizione",), {"metavar": "FILE",
                                                 "help": "CSV della composizione per la sovrapposizione settoriale (strumento;dimensione;voce;peso da "
                                                         "importa-composizione-etf.py, o strumento;settore;peso compilato a mano)"})])
    dati = leggi_dati(ESEMPIO if args.dati is None else args.dati)
    esempio = e_un_esempio(dati, ESEMPIO, ESEMPIO_NUCLEO)      # anche quando il file è passato con --dati
    forma_persone = "persone" in dati
    persone = dati["persone"] if forma_persone else [dati["persona"]]
    note = []
    for i, persona in enumerate(persone):
        chi = f" (persona {i + 1})" if len(persone) == 2 else ""
        persona["eta"] = eta_intera(persona["eta"], "età", note, chi)
    ignote = chiavi_sconosciute(dati)
    if ignote:
        note.append(f"chiavi non riconosciute, ignorate (refusi?): {', '.join(ignote)}")
    nomi_set = {e.split("=", 1)[0].strip() for e in args.set}
    c, origine = risolvi_costanti(dati, nomi_set, note)
    carica = carica_profili()
    profili = [profilo_effettivo(p, carica) for p in persone]
    if forma_persone:
        for i, (persona, cp) in enumerate(zip(persone, c["persone"])):
            verifica_eta(persona, cp, f"persone[{i}]", due=len(persone) == 2)
    else:
        verifica_eta(persone[0], c)
    # il reddito da lavoro si ferma all'età finale anche se la pensione è dopo: si dice, nel report e nel JSON
    avvisi = []
    for i, cp in enumerate(c["persone"] if forma_persone else [c]):
        if cp["ETA_PENSIONE"] > cp["ETA_FINE"]:
            chi = f"persona {i + 1}: " if len(persone) == 2 else ""
            avvisi.append(f"{chi}l'età di pensione ({cp['ETA_PENSIONE']}) è oltre l'età finale ({cp['ETA_FINE']}): il reddito "
                          "da lavoro si ferma all'età finale, senza pensione")
    note.extend(avvisi)
    if QUOTE_GLIDE is not None:
        if not isinstance(QUOTE_GLIDE, list) or not all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in QUOTE_GLIDE):
            errore("QUOTE_GLIDE: serve una lista di quote tra 0 e 1 (il campo «portafoglio» del JSON del glide path)")
    # le due forme passano dallo stesso percorso: la vista dà a ciascuna persona profilo, età, pensione, fondo e TFR
    profilo = profili if forma_persone else profili[0]
    v = vista_nucleo(dati, profilo, c)
    due = len(v["persone"]) == 2
    if due:
        # la correlazione tra i redditi si controlla prima di stampare, con gli stessi valori che legge la proiezione
        correlazione_propria(v["correlazione"], v["persone"][0]["profilo"]["rho"], v["persone"][1]["profilo"]["rho"])
    comp = None
    if args.composizione:
        comp = leggi_composizione(args.composizione)
        settori_persone = [(x["persona"].get("settore") or x["profilo"].get("settore_default"),
                            f"persone[{x['n'] - 1}].settore" if forma_persone else "persona.settore")
                           for x in v["persone"]]
        if not any(st for st, _ in settori_persone):
            if due:
                errore('--composizione: nessuna delle due persone ha un settore: indica "persone[0].settore" o '
                       '"persone[1].settore", il settore GICS del lavoro')
            errore(f'--composizione: manca "{settori_persone[0][1]}", il settore GICS del tuo lavoro')
        for st, nome in settori_persone:
            if st and st not in SETTORI_GICS:
                errore(f"{nome} {st!r} non GICS: usa uno di {', '.join(SETTORI_GICS)}")

    # tutti i calcoli prima di stampare: un errore non lascia mezzo report
    b = bilancio(dati, profilo, c)
    T = dati.get("esposizione_totale_desiderata")
    eq = equivalenza(T, b) if T is not None else None
    p = proiezione(dati, profilo, c, QUOTE_GLIDE, N_SIM, SEED)
    settori, senza = [], []
    if comp is not None:
        settori, senza = sovrapposizione_nucleo(dati.get("posizioni") or [], comp, v, b, PESI_MONDO)
    # la voce che decide l'avviso: il settore più sovrappesato rispetto al mercato mondiale (la prima se nessuna ha un rapporto)
    con_rapporto = [z for z in settori if z["rapporto"] is not None]
    settore = max(con_rapporto, key=lambda z: z["rapporto"]) if con_rapporto else (settori[0] if settori else None)
    sens = sensibilita(dati, profilo, c)

    origini = origine if isinstance(origine, list) else [origine]

    def ingressi(x):
        """I dati della persona con cui un altro script ricostruisce i suoi flussi."""
        pers, prof = x["persona"], x["profilo"]
        return {"eta": pers["eta"], "eta_pensione": x["eta_pensione"], "eta_fine": x["eta_fine"],
                "pensione_netta": x["pensione_netta"], "netto_annuo": pers.get("netto_annuo", 0),
                "crescita_reale": crescita_reale(pers), "nu": prof["nu"],
                "frazione_lavorata": frazione_del_profilo(prof)}

    def profilo_usato(x):
        return {**{k: val for k, val in x["profilo"].items() if k not in ("fonte", "natura")},
                "eta_pensione": x["eta_pensione"], "pensione_netta": x["pensione_netta"],
                "eta_fine": x["eta_fine"], "origine": origini[x["n"] - 1]}

    risultati = {
        "bilancio": {k: val for k, val in b.items()},
        "esposizione_finanziaria": b["esposizione_finanziaria"],
        "esposizione_totale": b["esposizione_totale"],
        "equivalenza": eq,
        "proiezione": p["anni"],
        "eta_sorpasso": p["eta_sorpasso"],
        "stato_sorpasso": p["stato_sorpasso"],
        "settore": settore,
        "sensibilita": sens,
        "profilo_usato": profilo_usato(v["persone"][0]),
        # vero senza --dati o con un file d'esempio: il JSON può circolare da solo, e il cruscotto anonimo rifiuta gli importi d'esempio
        "dati_esempio": esempio,
        "n_persone": b["n_persone"],
        "persone": [{**voce, **ingressi(x), "profilo_usato": profilo_usato(x)}
                    for voce, x in zip(b["persone"], v["persone"])],
        "settori": settori,
        "eta_sorpasso_2": p["eta_sorpasso_2"],
        "costanti": {"R_F": c["R_F"], "NU_PENSIONE": c["NU_PENSIONE"]},
    }
    if avvisi:                            # la chiave c'è solo quando c'è qualcosa da dire
        risultati["avvisi"] = avvisi
    if args.json == "-":
        print(json.dumps(risultati, ensure_ascii=False, indent=2))
        for n in note:                    # nel JSON le note non ci sono: su stdout romperebbero il JSON
            print(n, file=sys.stderr)
        return

    print("=" * 74)
    print("CAPITALE UMANO — il portafoglio dentro la ricchezza totale")
    print("=" * 74)
    print("⚠️  Lente diagnostica, non consulenza: non modifica i target degli obiettivi né di it-rebalance.")
    if esempio:
        print("   (dati d'esempio: passa i tuoi con --dati FILE)")
    if due:
        print("   Nucleo di due redditi")
        for x in v["persone"]:
            print(f"   persona {x['n']}: profilo {x['profilo']['nome']}, {x['persona']['eta']} anni, pensione a "
                  f"{x['eta_pensione']}, netto {euro(x['persona'].get('netto_annuo', 0))} l'anno")
    else:
        x = v["persone"][0]
        print(f"   Profilo {x['profilo']['nome']}, {x['persona']['eta']} anni, pensione a {x['eta_pensione']}, "
              f"netto {euro(x['persona'].get('netto_annuo', 0))} l'anno")
    for n in note:
        print(f"   ℹ️  {n}")
    stampa_bilancio(b, eq)
    stampa_proiezione(p, [x["eta_fine"] for x in v["persone"]])
    if settori:
        stampa_settore(settori, senza, due)
    stampa_sensibilita(sens, due)
    print("\nNon è consulenza: è una lente per ragionare sul rischio complessivo, non un'allocazione da adottare.")

    if args.json:
        scrivi_json(args.json, risultati)


if __name__ == "__main__":
    main()
