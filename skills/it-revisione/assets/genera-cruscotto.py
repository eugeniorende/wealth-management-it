#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
genera-cruscotto.py — il cruscotto grafico del piano, in un file HTML autosufficiente.

Legge i JSON che gli script del plugin scrivono con --json (allocatore, look-through del portafoglio,
glide path, Monte Carlo degli obiettivi, catena della pensione con ponte e riscatto della laurea, capitale
umano, fabbisogno di protezione, importatore dei broker, ribilanciamento),
ne riconosce il tipo dalle chiavi, ne estrae solo i campi che la pagina mostra (il «bundle») e li
incorpora nel template cruscotto.html accanto a questo script. La pagina disegna i grafici nel
browser, senza librerie né risorse esterne: si apre dal disco, offline, e si può pubblicare come
Artifact su claude.ai, ma solo se l'utente lo chiede (vedi SKILL.md, «Cruscotto grafico»).

Uso (dalla cartella di lavoro):
    python "${CLAUDE_SKILL_DIR}/assets/genera-cruscotto.py" --from alloc.json --from mc.json ... \
        [-o cruscotto.html] [--json bundle.json] [--data AAAA-MM-GG] \
        [--archivia [CARTELLA]] [--solo-dati] [--precedente FILE|CARTELLA] [--anonimo]

Archivio: --archivia scrive anche il bundle in CARTELLA/cruscotto-AAAA-MM-GG.json (default revisioni/, creata
se manca; la data è quella di generato_il, e un secondo lancio nello stesso giorno sovrascrive la foto del
giorno). --solo-dati compone, archivia e legge la revisione precedente senza scrivere la pagina (vuole --json o
--archivia, non accetta -o). --precedente indica la revisione con cui confrontare: un bundle, una pagina
generata dal plugin o una cartella di foto (si prende la più recente con data precedente a quella corrente).
Versione anonimizzata: --anonimo scrive (di default in cruscotto-anonimo.html) una pagina da mostrare ad altri, senza
importi in euro (diventano un indice, un solo fattore per tutta la pagina), senza nomi di obiettivi, broker e file, senza
grandezze lorde della pensione e senza avvisi, note e motivi; priorità, profili ed etichette degli scenari tornano al
vocabolario del plugin, mentre i nomi delle classi restano come li ha scritti l'utente; indici e quote hanno solo le cifre
che la pagina mostra (vedi anonimizza()). Rifiuta il piano di ribilanciamento, il capitale umano e il fabbisogno di
protezione d'esempio, i cui importi sono pubblici. Non si usa con --archivia: l'archivio serve al confronto e tiene gli importi veri.

ONESTÀ METODOLOGICA
- Il cruscotto disegna i numeri degli script, non ne calcola di nuovi: ogni valore della pagina
  è un campo di un JSON di origine, e la testata elenca i file da cui viene.
- Un JSON non riconosciuto, incompleto o doppio ferma lo script: meglio nessun grafico che un
  grafico sbagliato. Lo ferma anche un JSON con `serie_storica`, cioè ottenuto con una serie storica
  propria: è una prova di robustezza, non un numero del piano.
- Le singole posizioni dell'estratto (ISIN, descrizioni, quantità) non entrano nella pagina:
  dalla fiscalità passano gli aggregati per broker e le righe dello zainetto.
Questo strumento è educativo e non costituisce consulenza finanziaria o fiscale.
"""

import argparse
import copy
import datetime
import json
import math
import os
import re
import sys

CARTELLA = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(CARTELLA, "cruscotto.html")
PLUGIN_JSON = os.path.join(CARTELLA, "..", "..", "..", ".claude-plugin", "plugin.json")
SEGNAPOSTO = "__DATI_CRUSCOTTO__"


class ErroreDati(Exception):
    """Un JSON o un parametro che il cruscotto non può usare: messaggio per «ERRORE:» e uscita con codice 1."""


def numero(x, decimali=0):
    """Numero in formato italiano: punto per le migliaia, virgola per i decimali (come genera-ips.py:
    questa skill non ha il motore)."""
    testo = f"{x:,.{decimali}f}"
    return testo.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _ha(d, *chiavi):
    return isinstance(d, dict) and all(k in d for k in chiavi)


def _primo(d, chiave):
    """Il primo elemento della lista d[chiave], o {} se non c'è (per le firme sugli obiettivi)."""
    v = d.get(chiave)
    return v[0] if isinstance(v, list) and v and isinstance(v[0], dict) else {}


# ═══════════════════════════ FIRME DEI JSON ═══════════════════════════
# Il tipo di un file si riconosce dalle chiavi di primo livello: i JSON degli script non hanno un
# campo «tipo». Firme verificate sugli output degli esempi del plugin (il test T17 le rilancia):
# se uno script cambia le sue chiavi, quel test fallisce e la riga qui va aggiornata.
FIRME = [
    ("allocatore",      lambda d: _ha(d, "aggregato", "capitale") and "allocato" in _primo(d, "obiettivi")),
    ("look_through",    lambda d: _ha(d, "copertura", "settori", "paesi", "titoli", "controvalore_totale")),
    ("glide_path",      lambda d: _ha(d, "anni", "portafoglio", "finestra") and "quota_azionaria" in _primo(d, "obiettivi")),
    ("mc_obiettivi",    lambda d: _ha(d, "n_sim") and "probabilita_successo" in _primo(d, "obiettivi")),
    ("inps",            lambda d: _ha(d, "pensione_inps_lorda_annua", "coefficiente_trasformazione")),
    ("mc_pensione",     lambda d: _ha(d, "tasso_sostituzione_lordo", "montante_fp") and isinstance(d["tasso_sostituzione_lordo"], dict)),
    ("netto_pensione",  lambda d: _ha(d, "scenari", "netto_pensione_inps")),
    ("ponte",           lambda d: _ha(d, "anni_ponte", "capitale_ponte")),
    ("riscatto",        lambda d: _ha(d, "onere_riscatto", "anni_riscatto")),
    ("capitale_umano",  lambda d: _ha(d, "bilancio", "proiezione", "esposizione_totale")),
    ("protezione",      lambda d: _ha(d, "perimetro", "persone", "fisco", "disclaimer")),
    ("broker",          lambda d: _ha(d, "posizioni", "zainetto", "analisi") and _ha(d["analisi"], "per_broker")),
    ("ribilanciamento", lambda d: _ha(d, "drift", "risultante", "ordini")),
]
# JSON del plugin che il cruscotto riconosce e salta: l'output di importa-previdenza.py (la catena si passa intera) e il
# bundle del cruscotto stesso (bundle.json e le foto in revisioni/ stanno nella cartella di lavoro: una revisione
# precedente si passa con --precedente)
IGNORATI = [
    ("importa-previdenza", lambda d: _ha(d, "montante_attuale", "ral_attuale", "anzianita_contributiva")),
    ("cruscotto", lambda d: _ha(d, "versione", "generato_il", "fonti")),
]
ORDINE = [t for t, _ in FIRME]


def riconosci(dati):
    """Il tipo del JSON (una chiave di FIRME), «ignorato:<script>» per gli IGNORATI, None se nessuna firma."""
    for tipo, firma in FIRME:
        if firma(dati):
            return tipo
    for nome, firma in IGNORATI:
        if firma(dati):
            return f"ignorato:{nome}"
    return None


# ═══════════════════════════ LETTURA DEI CAMPI ═══════════════════════════

def campo(dati, percorso, file, dove=""):
    """Il valore di una chiave puntata («a.b.c»); ErroreDati con file e chiave se manca. `dove` è il percorso
    dell'oggetto dentro il file (es. «obiettivi[1].»), per il messaggio."""
    v = dati
    for parte in percorso.split("."):
        if not isinstance(v, dict) or parte not in v:
            raise ErroreDati(f"«{file}»: manca {dove}{percorso}")
        v = v[parte]
    return v


def numero_di(dati, percorso, file, nullo=False, dove=""):
    """Come campo(), ma il valore deve essere un numero (o None, se nullo=True)."""
    v = campo(dati, percorso, file, dove)
    if v is None and nullo:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ErroreDati(f"«{file}»: {dove}{percorso} non è un numero ({v!r})")
    return v


def lista_di(dati, percorso, file):
    v = campo(dati, percorso, file)
    if not isinstance(v, list):
        raise ErroreDati(f"«{file}»: {percorso} non è una lista")
    return v


def estrai(elemento, chiavi, file, dove):
    """Le chiavi indicate di un elemento di lista, con il percorso dell'elemento nel messaggio d'errore."""
    if not isinstance(elemento, dict):
        raise ErroreDati(f"«{file}»: {dove} non è un oggetto")
    for k in chiavi:
        if k not in elemento:
            raise ErroreDati(f"«{file}»: manca {dove}.{k}")
    return {k: elemento[k] for k in chiavi}


def percentili(dati, percorso, file, dove=""):
    """P10, mediana e P90 di un oggetto di percentili, tutti numeri."""
    return {k: numero_di(dati, f"{percorso}.{k}", file, dove=dove) for k in ("p10", "mediana", "p90")}


# ═══════════════════════════ IL BUNDLE ═══════════════════════════

def _allocazione(alloc, rib):
    if not alloc and not rib:
        return None
    sezione = {"target_aggregato": None, "obiettivi": [], "classi": None}
    if alloc:
        f, d = alloc
        sezione["target_aggregato"] = {k: numero_di(d, f"aggregato.{k}", f) for k in ("azioni", "obbligazioni", "liquidita", "totale")}
        # le quote dagli importi veri: la versione anonimizzata arrotonda gli indici, e il loro rapporto non darebbe più la
        # stessa quota della voce «Quota azionaria del target» del confronto
        tot = sezione["target_aggregato"]["totale"]
        sezione["quote_target"] = {k: sezione["target_aggregato"][k] / tot if tot else None
                                   for k in ("azioni", "obbligazioni", "liquidita")}
        sezione["capitale"] = numero_di(d, "capitale", f)
        sezione["obiettivi"] = [estrai(o, ("nome", "profilo", "tipo", "richiesto", "allocato", "peso_az"), f, f"obiettivi[{i}]")
                                for i, o in enumerate(lista_di(d, "obiettivi", f))]
    if rib:
        f, d = rib
        risultante = campo(d, "risultante", f)
        sezione["classi"] = []
        for classe, dr in campo(d, "drift", f).items():
            riga = estrai(dr, ("peso", "target", "tight", "wide", "fuori_banda"), f, f"drift.{classe}")
            riga["classe"] = classe
            riga["risultante"] = risultante.get(classe) if isinstance(risultante, dict) else None
            sezione["classi"].append(riga)
    return sezione


def _look_through(lt):
    """Solo gli aggregati del look-through: le posizioni dell'utente (nomi, ISIN) restano fuori dalla pagina,
    ne passa il numero e la quota di quelle senza composizione. Paesi oltre i primi dieci sommati in «altri», valute oltre le
    prime otto in «altre N valute» («altra 1 valuta» se una sola). Regioni, valute e quota in euro sono facoltative (un
    JSON della 0.12.0 non le ha): se mancano valgono None e la pagina salta i due grafici. Gli ISIN dei titoli non passano."""
    if not lt:
        return None
    f, d = lt
    def voci(chiave):
        return [{"nome": str(campo(x, "nome", f, f"{chiave}[{i}].")), "peso": numero_di(x, "peso", f, dove=f"{chiave}[{i}].")}
                for i, x in enumerate(lista_di(d, chiave, f))]
    paesi, altri = voci("paesi")[:10], voci("paesi")[10:]
    if altri:
        paesi.append({"nome": f"altri {len(altri)} paesi", "peso": sum(p["peso"] for p in altri)})
    valute = voci("valute") if "valute" in d else None
    if valute is not None and len(valute) > 8:
        resto = valute[8:]
        valute = valute[:8] + [{"nome": "altra 1 valuta" if len(resto) == 1 else f"altre {len(resto)} valute", "peso": sum(v["peso"] for v in resto)}]
    copertura = {k: numero_di(d, f"copertura.{k}", f) for k in ("settori", "paesi", "titoli")}
    for k in ("regioni", "valute"):
        if k in d:
            copertura[k] = numero_di(d, f"copertura.{k}", f)
    senza = lista_di(d, "senza_composizione", f)
    # i titoli «diretti» sono posizioni dell'utente descritte a mano: restano fuori dalla pagina, se ne dice il numero
    n_report = numero_di(d, "n_titoli_report", f)
    titoli = [t for t, x in zip(voci("titoli"), lista_di(d, "titoli", f)) if not x.get("diretto")]
    return {
        "copertura": copertura,
        "settori": voci("settori"), "regioni": voci("regioni") if "regioni" in d else None, "paesi": paesi,
        "valute": valute, "quota_euro": numero_di(d, "quota_euro", f, nullo=True) if "quota_euro" in d else None,
        "titoli": titoli[:n_report],
        "n_titoli_diretti": len(voci("titoli")) - len(titoli),
        # con i titoli diretti tolti la quota è quella dei titoli mostrati (a monte comprende anche i diretti)
        "quota_primi_titoli": sum(t["peso"] for t in titoli[:n_report]) if len(titoli) < len(voci("titoli"))
        else numero_di(d, "quota_primi_titoli", f),
        "n_posizioni": len(lista_di(d, "posizioni", f)) + len(senza),
        "n_senza_composizione": len(senza),
        "quota_senza_composizione": sum(numero_di(x, "quota", f, dove=f"senza_composizione[{i}].") for i, x in enumerate(senza)),
    }


def _obiettivi(mco):
    if not mco:
        return None
    f, d = mco
    chiavi = ("nome", "profilo", "priorita", "anni", "target_oggi", "target_nominale", "gia", "probabilita_successo",
              "versamento_deterministico", "versamento_confidenza", "confidenza")
    obiettivi = []
    for i, o in enumerate(lista_di(d, "obiettivi", f)):
        riga = estrai(o, chiavi, f, f"obiettivi[{i}]")
        riga["capitale_finale"] = percentili(o, "capitale_finale", f, dove=f"obiettivi[{i}].")
        # una riserva permanente già piena (montecarlo-obiettivi.py): la sua probabilità dice solo se resta al passo con
        # l'inflazione. Un JSON di prima non ha il campo: vale come non coperta
        coperto = o.get("coperto_oggi", False)
        if not isinstance(coperto, bool):
            raise ErroreDati(f"«{f}»: obiettivi[{i}].coperto_oggi deve essere vero o falso")
        riga["coperto_oggi"] = coperto
        obiettivi.append(riga)
    return {"modello": campo(d, "modello", f), "n_sim": numero_di(d, "n_sim", f), "obiettivi": obiettivi,
            "totale_versamento_deterministico": numero_di(d, "totale_versamento_deterministico", f),
            "totale_versamento_confidenza": numero_di(d, "totale_versamento_confidenza", f)}


def _glide_path(gp):
    if not gp:
        return None
    f, d = gp
    return {"anni": lista_di(d, "anni", f), "portafoglio": lista_di(d, "portafoglio", f),
            "obiettivi": [estrai(o, ("nome", "quota_azionaria", "capitale_proiettato"), f, f"obiettivi[{i}]")
                          for i, o in enumerate(lista_di(d, "obiettivi", f))]}


def _pensione(inps, mc, netto, ponte=None, riscatto=None):
    if not (inps or mc or netto or ponte or riscatto):
        return None
    sezione = {"inps": None, "tasso_lordo": None, "target": None, "prob_target": None, "montante_fp": None, "netto": None,
               "ponte": None, "riscatto": None}
    if inps:
        f, d = inps
        sezione["inps"] = {k: numero_di(d, k, f) for k in ("pensione_inps_lorda_annua", "eta_pensionamento",
                                                           "anni_al_pensionamento", "montante_finale", "ral_finale")}
    if mc:
        f, d = mc
        sezione["tasso_lordo"] = percentili(d, "tasso_sostituzione_lordo", f)
        sezione["montante_fp"] = percentili(d, "montante_fp", f)
        sezione["target"] = numero_di(d, "target", f)
        sezione["prob_target"] = numero_di(d, "prob_target", f)
    if netto:
        f, d = netto
        sezione["netto"] = {
            "netto_ultimo_stipendio": numero_di(d, "netto_ultimo_stipendio", f),
            "netto_pensione_inps": numero_di(d, "netto_pensione_inps", f),
            "scenari": [estrai(s, ("nome", "pensione_netta_totale", "tasso_sostituzione_netto", "tasso_sostituzione_lordo"),
                               f, f"scenari[{i}]") for i, s in enumerate(lista_di(d, "scenari", f))]}
    if ponte:
        f, d = ponte
        sezione["ponte"] = {k: numero_di(d, k, f) for k in ("eta_uscita", "eta_pensione_vecchiaia", "anni_ponte", "capitale_ponte",
                                                            "probabilita_successo", "costo_permanente_lordo_annuo")}
        # None quando ponte-pensione.py non trova un capitale che basti (scrive NaN, letto come None)
        sezione["ponte"]["capitale_necessario"] = {k: numero_di(d, f"capitale_necessario.{k}", f, nullo=True) for k in ("85%", "95%")}
        sezione["ponte"]["rita"] = {"attiva": campo(d, "rita.attiva", f),
                                    "eta_inizio": numero_di(d, "rita.eta_inizio", f, nullo=True),
                                    "rata_netta": numero_di(d, "rita.rata_netta", f, nullo=True)}
    if riscatto:
        f, d = riscatto
        sezione["riscatto"] = {"modalita": campo(d, "modalita", f)}
        sezione["riscatto"].update({k: numero_di(d, k, f) for k in ("anni_riscatto", "onere_agevolato", "onere_ordinario",
                                                                    "costo_netto", "rata_mensile", "rate_mensili",
                                                                    "delta_pensione_lorda_annua", "eta_pensionamento")})
        sezione["riscatto"].update({k: numero_di(d, k, f, nullo=True) for k in ("anni_per_rientrare", "eta_anticipata_senza_riscatto",
                                                                                "eta_anticipata_con_riscatto")})
    return sezione


def _capitale_umano(cu):
    if not cu:
        return None
    f, d = cu
    settore = d.get("settore")
    if settore is not None:
        settore = estrai(settore, ("settore", "quota_settore_fin", "peso_mondo", "sovrappeso"), f, "settore")
    return {
        "voci": [estrai(v, ("nome", "valore"), f, f"bilancio.voci[{i}]") for i, v in enumerate(lista_di(d, "bilancio.voci", f))],
        "esposizione_finanziaria": numero_di(d, "esposizione_finanziaria", f, nullo=True),
        "esposizione_totale": numero_di(d, "esposizione_totale", f),
        "proiezione": [estrai(r, ("eta", "F", "HC", "esposizione", "p10", "p90"), f, f"proiezione[{i}]")
                       for i, r in enumerate(lista_di(d, "proiezione", f))],
        "eta_sorpasso": numero_di(d, "eta_sorpasso", f, nullo=True),
        "stato_sorpasso": campo(d, "stato_sorpasso", f),
        "settore": settore,
        # un JSON di prima non ha dati_esempio: vale come dati dell'utente
        "dati_esempio": d.get("dati_esempio") is True,
        "n_persone": _n_persone(d, f),
    }


def _n_persone(d, f):
    """Quante persone ha il nucleo del capitale umano: 1 o 2; un JSON della 0.13.0 non ha la chiave e vale 1."""
    n = d.get("n_persone", 1)
    if isinstance(n, bool) or n not in (1, 2):
        raise ErroreDati(f"«{f}»: n_persone non è 1 né 2 ({n!r})")
    return n


# Gli elenchi chiusi di fabbisogno-protezione.py, copiati (lo script resta autosufficiente; un test li lega alla fonte):
# MOTIVI_GATE e ANDAMENTI arrivano così come sono nella pagina anonimizzata, quindi un testo diverso ferma tutto.
MOTIVI_GATE = ("dati d'esempio", "nessuna persona a carico", "fabbisogno sotto la soglia")
ANDAMENTI = ("nessuno", "decrescente", "crescente poi decrescente", "irregolare")


def _nell_elenco(valore, elenco, file, campo_):
    """`valore` se è uno dell'elenco chiuso; altrimenti ErroreDati con il campo, senza ripetere il testo."""
    if valore not in elenco:
        raise ErroreDati(f"«{file}»: {campo_} non è tra i valori che scrive fabbisogno-protezione.py: rigenera il JSON")
    return valore


def _protezione(pr):
    """Il fabbisogno di protezione: solo numeri, età, eventi e stati del gate. Avvisi, letture e motivi del conto fiscale
    sono testi e restano fuori: passa il numero degli avvisi e quello dei premi non ammessi."""
    if not pr:
        return None
    f, d = pr

    def evento(persona, nome, dove):
        e = campo(persona, nome, f, dove)
        if e is None:
            return None
        dove = f"{dove}{nome}."
        bisogni = campo(e, "oggi.bisogni", f, dove)
        serie = campo(e, "serie", f, dove)
        if not isinstance(serie, list):
            raise ErroreDati(f"«{f}»: {dove}serie non è una lista")
        motivi = campo(e, "gate.motivi", f, dove)
        if not isinstance(motivi, list):
            raise ErroreDati(f"«{f}»: {dove}gate.motivi non è una lista")
        return {
            "oggi": numero_di(e, "oggi.reddito_perso.fabbisogno", f, dove=dove),
            "oggi_bisogni": None if bisogni is None else numero_di(e, "oggi.bisogni.fabbisogno", f, dove=dove),
            "picco": numero_di(e, "forma.picco", f, dove=dove),
            "eta_picco": numero_di(e, "forma.eta_picco", f, dove=dove),
            "eta_esaurimento": numero_di(e, "forma.eta_esaurimento", f, nullo=True, dove=dove),
            "andamento": _nell_elenco(campo(e, "forma.andamento", f, dove), ANDAMENTI, f, f"{dove}forma.andamento"),
            "costante": campo(e, "forma.costante", f, dove) is True,
            "gate_aperto": campo(e, "gate.aperto", f, dove) is True,
            "motivi_gate": [_nell_elenco(m, MOTIVI_GATE, f, f"{dove}gate.motivi") for m in motivi],
            "serie": [{k: numero_di(r, k, f, dove=f"{dove}serie[{j}].") for k in ("eta", "fabbisogno", "coperto")}
                      for j, r in enumerate(serie)],
        }

    persone = []
    for i, p in enumerate(lista_di(d, "persone", f)):
        dove = f"persone[{i}]."
        persone.append({"persona": numero_di(p, "persona", f, dove=dove), "eta": numero_di(p, "eta", f, dove=dove),
                        "morte": evento(p, "morte", dove), "invalidita": evento(p, "invalidita", dove)})
    fisco = []
    for i, c in enumerate(lista_di(d, "fisco.contribuenti", f)):
        dove = f"fisco.contribuenti[{i}]."
        premi = campo(c, "premi", f, dove)
        if not isinstance(premi, list):
            raise ErroreDati(f"«{f}»: {dove}premi non è una lista")
        riga = {"persona": numero_di(c, "persona", f, dove=dove)}
        # null se il reddito non è dichiarato: resta null
        riga.update({k: numero_di(c, k, f, nullo=True, dove=dove) for k in (
            "premio_pagato", "premio_nel_tetto", "detrazione", "detrazione_utilizzabile", "premio_netto", "tetto_residuo")})
        riga["n_premi_non_ammessi"] = sum(1 for j, x in enumerate(premi)
                                          if campo(x, "ammesso", f, f"{dove}premi[{j}].") is False)
        fisco.append(riga)
    return {
        "dati_esempio": campo(d, "dati_esempio", f) is True,
        "legame": campo(d, "perimetro.legame", f),
        "n_a_carico": numero_di(d, "perimetro.a_carico", f),
        "prestazioni_inps": campo(d, "perimetro.prestazioni_inps", f) is True,
        "persone": persone,
        "fisco": fisco,
        "avvisi_omessi": len(lista_di(d, "avvisi", f)),
        "disclaimer": str(campo(d, "disclaimer", f)),
    }


def _fiscalita(br):
    if not br:
        return None
    f, d = br
    totali = {k: numero_di(d, f"analisi.{k}", f) for k in (
        "totale_valore", "zainetto_26_equivalente", "zainetto_in_scadenza", "zainetto_scaduto",
        "plus_latenti_compensabili", "plus_realizzabili_a_costo_zero", "imposta_risparmiabile")}
    per_broker = {}
    for nome, b in campo(d, "analisi.per_broker", f).items():
        per_broker[nome] = estrai(b, ("plus_latenti_compensabili", "zainetto_26_equivalente", "zainetto_in_scadenza",
                                      "plus_realizzabili_a_costo_zero", "imposta_risparmiabile"), f, f"analisi.per_broker.{nome}")
    zainetto = [estrai(z, ("broker", "anno", "scade_il", "stato", "importo_26_equivalente"), f, f"zainetto[{i}]")
                for i, z in enumerate(lista_di(d, "zainetto", f))]
    avvisi, omessi = _avvisi_senza_posizioni(d, per_broker)
    return {"totali": totali, "per_broker": per_broker, "zainetto": zainetto, "avvisi": avvisi, "avvisi_omessi": omessi}


def _avvisi_senza_posizioni(d, per_broker):
    """Gli avvisi dell'importatore che possono entrare nella pagina: quelli dello zainetto e dei broker, mai
    quelli che nominano una posizione (descrizione o ISIN) o una riga dell'estratto. Ritorna (avvisi, omessi)."""
    nomi = [str(p.get(k)) for p in d.get("posizioni") or [] if isinstance(p, dict)
            for k in ("isin", "descrizione") if p.get(k)]
    tenuti, omessi = [], 0
    for a in d.get("avvisi") or []:
        a = str(a)
        di_broker = any(a.startswith(f"{b}: ") for b in per_broker)
        if (a.startswith("zainetto") or di_broker) and not any(n in a for n in nomi):
            tenuti.append(a)
        else:
            omessi += 1
    return tenuti, omessi


def _ribilanciamento(rib):
    if not rib:
        return None
    f, d = rib
    drift = {cl: estrai(dr, ("peso", "target", "drift", "tight", "wide", "fuori_banda", "esito", "motivo"), f, f"drift.{cl}")
             for cl, dr in campo(d, "drift", f).items()}
    ordini = [estrai(o, ("broker", "operazione", "classe", "categoria_fiscale", "importo_eur", "imposta_eur", "nota"),
                     f, f"ordini[{i}]") for i, o in enumerate(lista_di(d, "ordini", f))]
    # un JSON di prima della revisione finale non ha dati_esempio: vale come dati dell'utente
    return {k: numero_di(d, k, f) for k in ("totale", "totale_post", "imposta", "prelievo")} | {
        "drift": drift, "risultante": campo(d, "risultante", f), "zainetto": campo(d, "zainetto", f), "ordini": ordini,
        "dati_esempio": d.get("dati_esempio") is True}


def _indicatori(b):
    """La riga in testata: un indicatore c'è solo se c'è la sua fonte, sempre con l'etichetta della fonte."""
    ind = []
    if b["allocazione"] and b["allocazione"].get("capitale") is not None:
        ind.append({"id": "capitale_allocato", "etichetta": "Capitale allocato", "valore": b["allocazione"]["capitale"],
                    "formato": "euro", "fonte": "allocatore", "nota": ""})
    if b["fiscalita"]:
        ind.append({"id": "valore_portafoglio", "etichetta": "Valore in portafoglio",
                    "valore": b["fiscalita"]["totali"]["totale_valore"], "formato": "euro", "fonte": "estratto del broker", "nota": ""})
    if b["obiettivi"]:
        # la regola degli script a monte e della versione anonimizzata: «essenz» nel testo, senza maiuscole
        # fuori le riserve già coperte oggi: la loro probabilità non misura se l'obiettivo è a rischio
        essenziali = [o for o in b["obiettivi"]["obiettivi"]
                      if priorita_del_plugin(o["priorita"]) == "essenziale" and not o.get("coperto_oggi")]
        if essenziali:
            peggiore = min(essenziali, key=lambda o: o["probabilita_successo"])
            ind.append({"id": "probabilita_essenziali", "etichetta": "Probabilità minima degli obiettivi essenziali",
                        "valore": peggiore["probabilita_successo"], "formato": "percento",
                        "fonte": "Monte Carlo degli obiettivi", "nota": peggiore["nome"]})
    netto = b["pensione"] and b["pensione"]["netto"]
    if netto:
        mediana = next((s for s in netto["scenari"] if s["nome"] == "mediana"), None)
        if mediana:
            ind.append({"id": "sostituzione_netta", "etichetta": "Tasso di sostituzione netto (mediana)",
                        "valore": mediana["tasso_sostituzione_netto"], "formato": "percento",
                        "fonte": "netto della pensione", "nota": ""})
    if b["fiscalita"]:
        ind.append({"id": "zainetto_in_scadenza", "etichetta": "Zainetto in scadenza al 31/12",
                    "valore": b["fiscalita"]["totali"]["zainetto_in_scadenza"], "formato": "euro",
                    "fonte": "estratto del broker", "nota": ""})
    return ind


def componi_bundle(sorgenti, data, versione_plugin):
    """Il bundle della pagina da {tipo: (nome del file, JSON)}. Chiavi delle sezioni (le legge cruscotto.html):
    - allocazione: target_aggregato {azioni, obbligazioni, liquidita, totale} | None, quote_target {azioni, obbligazioni,
      liquidita} (le stesse in frazione del totale, None se il totale è zero; senza allocatore manca), capitale, obiettivi
      [{nome, profilo, tipo, richiesto, allocato, peso_az}], classi [{classe, peso, target, tight, wide,
      fuori_banda, risultante}] | None (dal ribilanciamento);
    - look_through: copertura {settori, paesi, titoli, e regioni, valute se il JSON le ha}, settori e titoli [{nome, peso}]
      (i titoli delle posizioni dirette esclusi, contati in n_titoli_diretti), paesi [{nome, peso}] con «altri N paesi»
      oltre i primi dieci, regioni [{nome, peso}] | None, valute [{nome, peso}] | None (le prime otto, poi «altre N valute»),
      quota_euro (quota in euro della parte coperta dalle valute) | None; senza le chiavi nuove, None;
      quota_primi_titoli (dei titoli mostrati), n_posizioni, n_senza_composizione, quota_senza_composizione;
    - obiettivi: modello, n_sim, obiettivi [{nome, profilo, priorita, anni, target_oggi, target_nominale, gia,
      probabilita_successo, capitale_finale {p10, mediana, p90}, versamento_deterministico,
      versamento_confidenza, confidenza}], totale_versamento_deterministico, totale_versamento_confidenza;
    - glide_path: anni, portafoglio, obiettivi [{nome, quota_azionaria, capitale_proiettato}];
    - pensione: inps {pensione_inps_lorda_annua, eta_pensionamento, anni_al_pensionamento, montante_finale,
      ral_finale} | None, tasso_lordo e montante_fp {p10, mediana, p90} | None, target, prob_target,
      netto {netto_ultimo_stipendio, netto_pensione_inps, scenari [{nome, pensione_netta_totale,
      tasso_sostituzione_netto, tasso_sostituzione_lordo}]} | None, ponte {eta_uscita, eta_pensione_vecchiaia,
      anni_ponte, capitale_ponte, probabilita_successo, capitale_necessario {85%, 95%}, rita {attiva, eta_inizio,
      rata_netta}, costo_permanente_lordo_annuo} | None, riscatto {modalita, anni_riscatto, onere_agevolato,
      onere_ordinario, costo_netto, rata_mensile, rate_mensili, delta_pensione_lorda_annua, eta_pensionamento, anni_per_rientrare,
      eta_anticipata_senza_riscatto, eta_anticipata_con_riscatto} | None;
    - capitale_umano: voci [{nome, valore}], esposizione_finanziaria, esposizione_totale, proiezione
      [{eta, F (patrimonio finanziario), HC (capitale umano), esposizione, p10, p90}], eta_sorpasso, stato_sorpasso, settore {settore, quota_settore_fin,
      peso_mondo, sovrappeso} | None, dati_esempio (il capitale umano gira sull'esempio dello script), n_persone (1 o 2:
      con 2 i valori sono la somma del nucleo, le voci portano «(persona N)» e l'asse delle età è quello della persona 1);
    - protezione: dati_esempio, legame, n_a_carico, prestazioni_inps, persone [{persona, eta, morte e invalidita: None o
      {oggi, oggi_bisogni, picco, eta_picco, eta_esaurimento, andamento, costante, gate_aperto, motivi_gate, serie [{eta,
      fabbisogno, coperto}]}}], fisco [{persona, premio_pagato, premio_nel_tetto, detrazione, detrazione_utilizzabile,
      premio_netto, tetto_residuo, n_premi_non_ammessi}] (None nella versione anonimizzata), avvisi_omessi, disclaimer;
    - fiscalita: totali, per_broker, zainetto [{broker, anno, scade_il, stato, importo_26_equivalente}], avvisi
      (solo quelli di zainetto e broker), avvisi_omessi (quanti nominavano una posizione);
    - ribilanciamento: totale, totale_post, imposta, prelievo, drift {classe: {peso, target, drift, tight, wide,
      fuori_banda, esito, motivo}}, risultante, zainetto, ordini [{broker, operazione, classe,
      categoria_fiscale, importo_eur, imposta_eur, nota}], dati_esempio (il piano gira sull'esempio dello script).
    - confronto: None, o con --precedente {data_precedente, plugin_precedente, versioni_diverse, nucleo_cambiato,
      protezione_cambiata, voci [{sezione, id,
      etichetta, formato, prima, ora, delta, delta_rel}], obiettivi [{nome, stato, probabilita, gia, versamento}]}
      (vedi confronta());
    - anonimo: None, o nella versione anonimizzata {base, obiettivi, broker}: l'etichetta della base dell'indice (None se la
      pagina non ha importi) e quanti nomi di obiettivi e di broker sono stati sostituiti (vedi anonimizza()).
    Una sezione senza fonte è None. ErroreDati per un campo mancante, con il file e la chiave."""
    s = sorgenti.get
    bundle = {
        "versione": 2,
        "generato_il": data,
        "plugin": versione_plugin,
        "fonti": [{"file": sorgenti[t][0], "tipo": t} for t in ORDINE if t in sorgenti],
        "allocazione": _allocazione(s("allocatore"), s("ribilanciamento")),
        "look_through": _look_through(s("look_through")),
        "obiettivi": _obiettivi(s("mc_obiettivi")),
        "glide_path": _glide_path(s("glide_path")),
        "pensione": _pensione(s("inps"), s("mc_pensione"), s("netto_pensione"), s("ponte"), s("riscatto")),
        "capitale_umano": _capitale_umano(s("capitale_umano")),
        "protezione": _protezione(s("protezione")),
        "fiscalita": _fiscalita(s("broker")),
        "ribilanciamento": _ribilanciamento(s("ribilanciamento")),
        "confronto": None,
        "anonimo": None,
    }
    bundle["indicatori"] = _indicatori(bundle)
    return bundle


# ═══════════════════════════ IL CONFRONTO ═══════════════════════════

def _via(b, *percorso):
    """Il valore di b lungo il percorso (chiavi di dizionario, indici di lista), None se un passo manca o non è
    percorribile: una sezione assente o a None non è mai un errore."""
    for passo in percorso:
        if isinstance(b, dict) and isinstance(passo, str):
            b = b.get(passo)
        elif isinstance(b, list) and isinstance(passo, int) and -len(b) <= passo < len(b):
            b = b[passo]
        else:
            return None
    return b


def _e_numero(x):
    """Un numero finito: un booleano non lo è (True non vale 1)."""
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _lista(b, *percorso):
    """La lista lungo il percorso, [] se manca o non è una lista (una sezione di tipo sbagliato lascia fuori le sue righe)."""
    elenco = _via(b, *percorso)
    return elenco if isinstance(elenco, list) else []


def _da_lista(b, percorso, chiave_nome, nome, chiave_valore):
    """Il campo `chiave_valore` dell'elemento di una lista del bundle il cui `chiave_nome` è `nome`."""
    for x in _lista(b, *percorso):
        if isinstance(x, dict) and x.get(chiave_nome) == nome:
            return x.get(chiave_valore)
    return None


def _quota_azioni(b):
    azioni, totale = _via(b, "allocazione", "target_aggregato", "azioni"), _via(b, "allocazione", "target_aggregato", "totale")
    return azioni / totale if _e_numero(azioni) and _e_numero(totale) and totale else None


def _glide_anno_0(b):
    anni = _via(b, "glide_path", "anni")
    return _via(b, "glide_path", "portafoglio", anni.index(0)) if isinstance(anni, list) and 0 in anni else None


def _scenario_mediana(b):
    return _da_lista(b, ("pensione", "netto", "scenari"), "nome", "mediana", "pensione_netta_totale")


# Le grandezze scalari del confronto (spec §7.1): (sezione, id, etichetta, formato, estrai(bundle) -> numero | None).
# Le famiglie che dipendono dai dati (i cinque indicatori, il peso di ogni classe, i primi tre settori, il picco del
# fabbisogno di protezione per persona ed evento) le genera _confronti_generati(). L'ordine della tabella è l'ordine delle sezioni nel bundle di confronto.
CONFRONTI = [
    ("allocazione", "target_azioni", "Quota azionaria del target", "percento", _quota_azioni),
    ("glide_path", "quota_azionaria_anno_0", "Quota azionaria del glide path, oggi", "percento", _glide_anno_0),
    ("pensione", "pensione_inps_lorda", "Pensione INPS lorda annua", "euro",
     lambda b: _via(b, "pensione", "inps", "pensione_inps_lorda_annua")),
    ("pensione", "tasso_lordo_mediana", "Tasso di sostituzione lordo (mediana)", "percento",
     lambda b: _via(b, "pensione", "tasso_lordo", "mediana")),
    ("pensione", "prob_target", "Probabilità del target", "percento", lambda b: _via(b, "pensione", "prob_target")),
    ("pensione", "montante_fp_mediana", "Montante del fondo pensione (mediana)", "euro",
     lambda b: _via(b, "pensione", "montante_fp", "mediana")),
    ("pensione", "pensione_netta_mediana", "Pensione netta annua, scenario mediano", "euro", _scenario_mediana),
    ("capitale_umano", "esposizione_finanziaria", "Esposizione azionaria finanziaria", "percento",
     lambda b: _via(b, "capitale_umano", "esposizione_finanziaria")),
    ("capitale_umano", "esposizione_totale", "Esposizione azionaria totale", "percento",
     lambda b: _via(b, "capitale_umano", "esposizione_totale")),
    ("capitale_umano", "patrimonio_finanziario", "Patrimonio finanziario di oggi", "euro",
     lambda b: _via(b, "capitale_umano", "proiezione", 0, "F")),
    ("capitale_umano", "capitale_umano", "Capitale umano di oggi", "euro",
     lambda b: _via(b, "capitale_umano", "proiezione", 0, "HC")),
    ("fiscalita", "zainetto", "Zainetto fiscale (26% equivalente)", "euro",
     lambda b: _via(b, "fiscalita", "totali", "zainetto_26_equivalente")),
    ("fiscalita", "plus_compensabili", "Plusvalenze latenti compensabili", "euro",
     lambda b: _via(b, "fiscalita", "totali", "plus_latenti_compensabili")),
    ("look_through", "quota_primi_titoli", "Quota dei primi titoli", "percento",
     lambda b: _via(b, "look_through", "quota_primi_titoli")),
]
ORDINE_SEZIONI_CONFRONTO = ("indicatori", "allocazione", "glide_path", "pensione", "capitale_umano", "protezione",
                            "fiscalita", "look_through")


def _confronti_generati(prima, ora):
    """Le righe che dipendono dai dati, nel formato di CONFRONTI: i cinque indicatori (per id), il peso di ogni
    classe presente in entrambe le revisioni, i primi tre settori del look-through di oggi, il picco del fabbisogno di
    protezione per ogni persona di oggi ed evento."""
    righe = []
    for ind in _lista(ora, "indicatori"):
        if isinstance(ind, dict) and isinstance(ind.get("id"), str):
            righe.append(("indicatori", ind["id"], str(ind.get("etichetta", ind["id"])), ind.get("formato"),
                          lambda b, i=ind["id"]: _da_lista(b, ("indicatori",), "id", i, "valore")))
    classi = lambda b: [c["classe"] for c in _lista(b, "allocazione", "classi") if isinstance(c, dict) and "classe" in c]  # noqa: E731
    in_prima = classi(prima)
    for classe in classi(ora):
        if classe in in_prima:
            righe.append(("allocazione", f"peso_{classe}", f"Peso {classe}", "percento",
                          lambda b, c=classe: _da_lista(b, ("allocazione", "classi"), "classe", c, "peso")))
    for s in _lista(ora, "look_through", "settori")[:3]:
        if isinstance(s, dict) and isinstance(s.get("nome"), str):
            righe.append(("look_through", f"settore_{s['nome']}", f"Settore {s['nome']}", "percento",
                          lambda b, n=s["nome"]: _da_lista(b, ("look_through", "settori"), "nome", n, "peso")))
    for p in _lista(ora, "protezione", "persone"):
        if isinstance(p, dict) and _e_numero(p.get("persona")):
            for evento, nome in (("morte", "morte"), ("invalidita", "invalidità")):
                righe.append(("protezione", f"protezione_picco_{evento}_{p['persona']}",
                              f"Fabbisogno in caso di {nome}, persona {p['persona']} (picco)", "euro",
                              lambda b, n=p["persona"], e=evento:
                                  _via({"e": _da_lista(b, ("protezione", "persone"), "persona", n, e)}, "e", "picco")))
    return righe


def _obiettivi_per_nome(b):
    """{nome senza spazi ai bordi: [obiettivi]} nell'ordine del bundle."""
    per_nome = {}
    for o in _lista(b, "obiettivi", "obiettivi"):
        if isinstance(o, dict) and isinstance(o.get("nome"), str):
            per_nome.setdefault(o["nome"].strip(), []).append(o)
    return per_nome


def _variazione(prima, ora):
    return {"prima": prima, "ora": ora, "delta": ora - prima} if _e_numero(prima) and _e_numero(ora) else None


def _confronta_obiettivi(prima, ora):
    """Gli obiettivi si confrontano per nome. Presente in un solo bundle: «nuovo» o «non_piu_presente»; un nome
    ripetuto in uno dei due non si confronta («ripetuto»). Il piano di ribilanciamento non si confronta."""
    p, o = _obiettivi_per_nome(prima), _obiettivi_per_nome(ora)
    risultato = []
    for nome in [*o, *(n for n in p if n not in o)]:
        riga = {"nome": nome, "stato": None, "probabilita": None, "gia": None, "versamento": None}
        if len(p.get(nome, [])) > 1 or len(o.get(nome, [])) > 1:
            riga["stato"] = "ripetuto"
        elif nome not in p:
            riga["stato"] = "nuovo"
        elif nome not in o:
            riga["stato"] = "non_piu_presente"
        else:
            riga["stato"] = "presente"
            for k, chiave in (("probabilita", "probabilita_successo"), ("gia", "gia"), ("versamento", "versamento_confidenza")):
                riga[k] = _variazione(p[nome][0].get(chiave), o[nome][0].get(chiave))
        risultato.append(riga)
    return risultato


def _nucleo_cambiato(prima, ora):
    """Vero se tutti e due i bundle hanno il capitale umano e il numero dei redditi del nucleo è diverso (un bundle della
    0.13.0 non ha n_persone: vale 1). Due nuclei diversi non sono grandezze confrontabili."""
    cu_prima, cu_ora = prima.get("capitale_umano"), ora.get("capitale_umano")
    if not (isinstance(cu_prima, dict) and isinstance(cu_ora, dict)):
        return False
    return cu_prima.get("n_persone", 1) != cu_ora.get("n_persone", 1)


NUCLEO_NON_CONFRONTATO = ("Capitale umano: non confrontato, perché tra le due revisioni è cambiato il numero dei redditi "
                          "del nucleo.")


def _protezione_cambiata(prima, ora):
    """Vero se tutti e due i bundle hanno la protezione e il perimetro è diverso: legame, numero delle persone a carico,
    prestazioni INPS o numero delle persone. Due perimetri diversi non sono grandezze confrontabili; un archivio senza la
    sezione non ha un perimetro da confrontare."""
    p, o = prima.get("protezione"), ora.get("protezione")
    if not (isinstance(p, dict) and isinstance(o, dict)):
        return False
    return any(p.get(k) != o.get(k) for k in ("legame", "n_a_carico", "prestazioni_inps")) or \
        len(_lista(p, "persone")) != len(_lista(o, "persone"))


PROTEZIONE_NON_CONFRONTATA = ("Protezione: non confrontata, perché tra le due revisioni è cambiato il perimetro (legame, "
                              "persone a carico, numero delle persone o prestazioni INPS).")


def confronta(prima, ora):
    """Il confronto tra due bundle (la revisione precedente e quella di oggi, di versione 1 o 2), con le sole
    grandezze che sono un numero in entrambi: una sezione assente, a None o di un tipo sbagliato (una lista che non è una
    lista) in uno dei due lascia fuori le sue righe, senza errori. Ritorna {data_precedente, plugin_precedente, versioni_diverse,
    nucleo_cambiato, protezione_cambiata, voci, obiettivi}; una voce è
    {sezione, id, etichetta, formato, prima, ora, delta, delta_rel}: gli importi hanno delta in euro e delta_rel la
    variazione relativa (None se «prima» è zero), le quote hanno delta in frazione e delta_rel None. Con nucleo_cambiato
    (il numero dei redditi del capitale umano è diverso, vedi _nucleo_cambiato()) le righe del capitale umano non entrano
    in voci: così nemmeno la versione anonimizzata ne ricalcola la differenza. Lo stesso vale per le righe della protezione
    con protezione_cambiata (vedi _protezione_cambiata())."""
    nucleo_cambiato = _nucleo_cambiato(prima, ora)
    protezione_cambiata = _protezione_cambiata(prima, ora)
    fuori = {sezione for sezione, cambiata in (("capitale_umano", nucleo_cambiato), ("protezione", protezione_cambiata))
             if cambiata}
    righe = [r for r in [*_confronti_generati(prima, ora), *CONFRONTI] if r[0] not in fuori]
    righe.sort(key=lambda r: ORDINE_SEZIONI_CONFRONTO.index(r[0]))      # stabile: dentro la sezione, l'ordine di generazione
    voci = []
    for sezione, id_, etichetta, formato, estrai_valore in righe:
        v_prima, v_ora = estrai_valore(prima), estrai_valore(ora)
        if not (_e_numero(v_prima) and _e_numero(v_ora)):
            continue
        delta = v_ora - v_prima
        voci.append({"sezione": sezione, "id": id_, "etichetta": etichetta, "formato": formato, "prima": v_prima, "ora": v_ora,
                     "delta": delta, "delta_rel": delta / v_prima if formato == "euro" and v_prima != 0 else None})
    plugin_prima, plugin_ora = str(prima.get("plugin", "?")), str(ora.get("plugin", "?"))
    return {"data_precedente": str(prima["generato_il"]), "plugin_precedente": plugin_prima,
            "versioni_diverse": plugin_prima != plugin_ora, "nucleo_cambiato": nucleo_cambiato,
            "protezione_cambiata": protezione_cambiata, "voci": voci,
            "obiettivi": _confronta_obiettivi(prima, ora)}


def confronto_tutto_uguale(confronto):
    """Vero se il confronto ha almeno una voce, tutte le voci hanno delta zero e nessun obiettivo è cambiato (tutti
    «presente», con ogni variazione confrontata a zero): quasi certamente la revisione precedente è la foto di questa
    stessa revisione, presa da --precedente CARTELLA in un giorno successivo."""
    voci, obiettivi = confronto.get("voci") or [], confronto.get("obiettivi") or []
    if not voci or any(v.get("delta") != 0 for v in voci):
        return False
    for o in obiettivi:
        if o.get("stato") != "presente":
            return False
        if any(isinstance(o.get(k), dict) and o[k].get("delta") != 0 for k in ("probabilita", "gia", "versamento")):
            return False
    return True


# ═══════════════════════════ LA VERSIONE ANONIMIZZATA ═══════════════════════════

# Ogni campo numerico del bundle è dichiarato qui: importo in euro o no. Il percorso ha i punti tra le chiavi, «[]» per
# gli elementi di una lista e «{}» per i valori di un dizionario a chiavi libere (CHIAVI_LIBERE). Un campo numerico
# aggiunto al bundle e non dichiarato è un errore del test T17: non può portare un importo nella pagina anonima per
# dimenticanza. Nel dubbio si guarda come il template stampa il campo: euro(...) vuol dire importo.
CAMPI_EURO = frozenset({
    "allocazione.capitale",
    "allocazione.target_aggregato.azioni", "allocazione.target_aggregato.obbligazioni",
    "allocazione.target_aggregato.liquidita", "allocazione.target_aggregato.totale",
    "allocazione.obiettivi[].richiesto", "allocazione.obiettivi[].allocato",
    "obiettivi.obiettivi[].target_oggi", "obiettivi.obiettivi[].target_nominale", "obiettivi.obiettivi[].gia",
    "obiettivi.obiettivi[].versamento_deterministico", "obiettivi.obiettivi[].versamento_confidenza",
    "obiettivi.obiettivi[].capitale_finale.p10", "obiettivi.obiettivi[].capitale_finale.mediana",
    "obiettivi.obiettivi[].capitale_finale.p90",
    "obiettivi.totale_versamento_deterministico", "obiettivi.totale_versamento_confidenza",
    "glide_path.obiettivi[].capitale_proiettato[]",
    "pensione.inps.pensione_inps_lorda_annua", "pensione.inps.montante_finale", "pensione.inps.ral_finale",
    "pensione.montante_fp.p10", "pensione.montante_fp.mediana", "pensione.montante_fp.p90",
    "pensione.netto.netto_ultimo_stipendio", "pensione.netto.netto_pensione_inps",
    "pensione.netto.scenari[].pensione_netta_totale",
    "pensione.ponte.capitale_ponte", "pensione.ponte.costo_permanente_lordo_annuo",
    "pensione.ponte.capitale_necessario.85%", "pensione.ponte.capitale_necessario.95%", "pensione.ponte.rita.rata_netta",
    "pensione.riscatto.onere_agevolato", "pensione.riscatto.onere_ordinario", "pensione.riscatto.costo_netto",
    "pensione.riscatto.rata_mensile", "pensione.riscatto.delta_pensione_lorda_annua",
    "capitale_umano.voci[].valore", "capitale_umano.proiezione[].F", "capitale_umano.proiezione[].HC",
    "protezione.persone[].morte.oggi", "protezione.persone[].morte.oggi_bisogni", "protezione.persone[].morte.picco",
    "protezione.persone[].morte.serie[].fabbisogno", "protezione.persone[].morte.serie[].coperto",
    "protezione.persone[].invalidita.oggi", "protezione.persone[].invalidita.oggi_bisogni",
    "protezione.persone[].invalidita.picco", "protezione.persone[].invalidita.serie[].fabbisogno",
    "protezione.persone[].invalidita.serie[].coperto",
    "protezione.fisco[].premio_pagato", "protezione.fisco[].premio_nel_tetto", "protezione.fisco[].detrazione",
    "protezione.fisco[].detrazione_utilizzabile", "protezione.fisco[].premio_netto", "protezione.fisco[].tetto_residuo",
    "fiscalita.totali.totale_valore", "fiscalita.totali.zainetto_26_equivalente", "fiscalita.totali.zainetto_in_scadenza",
    "fiscalita.totali.zainetto_scaduto", "fiscalita.totali.plus_latenti_compensabili",
    "fiscalita.totali.plus_realizzabili_a_costo_zero", "fiscalita.totali.imposta_risparmiabile",
    "fiscalita.per_broker.{}.plus_latenti_compensabili", "fiscalita.per_broker.{}.zainetto_26_equivalente",
    "fiscalita.per_broker.{}.zainetto_in_scadenza", "fiscalita.per_broker.{}.plus_realizzabili_a_costo_zero",
    "fiscalita.per_broker.{}.imposta_risparmiabile",
    "fiscalita.zainetto[].importo_26_equivalente",
    "ribilanciamento.totale", "ribilanciamento.totale_post", "ribilanciamento.imposta", "ribilanciamento.prelievo",
    "ribilanciamento.zainetto.{}", "ribilanciamento.ordini[].importo_eur", "ribilanciamento.ordini[].imposta_eur",
    "confronto.obiettivi[].gia.prima", "confronto.obiettivi[].gia.ora", "confronto.obiettivi[].gia.delta",
    "confronto.obiettivi[].versamento.prima", "confronto.obiettivi[].versamento.ora", "confronto.obiettivi[].versamento.delta",
})
CAMPI_NON_EURO = frozenset({
    "versione",
    "allocazione.classi[].peso", "allocazione.classi[].target", "allocazione.classi[].tight", "allocazione.classi[].wide",
    "allocazione.classi[].risultante", "allocazione.obiettivi[].peso_az",
    "allocazione.quote_target.azioni", "allocazione.quote_target.obbligazioni", "allocazione.quote_target.liquidita",
    "look_through.copertura.settori", "look_through.copertura.paesi", "look_through.copertura.titoli",
    "look_through.copertura.regioni", "look_through.copertura.valute",
    "look_through.settori[].peso", "look_through.regioni[].peso", "look_through.paesi[].peso",
    "look_through.valute[].peso", "look_through.titoli[].peso", "look_through.quota_euro",
    "look_through.quota_primi_titoli", "look_through.n_titoli_diretti", "look_through.n_posizioni",
    "look_through.n_senza_composizione", "look_through.quota_senza_composizione",
    "obiettivi.n_sim", "obiettivi.obiettivi[].anni", "obiettivi.obiettivi[].probabilita_successo",
    "obiettivi.obiettivi[].confidenza",
    "glide_path.anni[]", "glide_path.portafoglio[]", "glide_path.obiettivi[].quota_azionaria[]",
    "pensione.inps.eta_pensionamento", "pensione.inps.anni_al_pensionamento",
    "pensione.tasso_lordo.p10", "pensione.tasso_lordo.mediana", "pensione.tasso_lordo.p90",
    "pensione.target", "pensione.prob_target",
    "pensione.netto.scenari[].tasso_sostituzione_netto", "pensione.netto.scenari[].tasso_sostituzione_lordo",
    "pensione.ponte.eta_uscita", "pensione.ponte.eta_pensione_vecchiaia", "pensione.ponte.anni_ponte",
    "pensione.ponte.probabilita_successo", "pensione.ponte.rita.eta_inizio",
    "pensione.riscatto.anni_riscatto", "pensione.riscatto.rate_mensili", "pensione.riscatto.eta_pensionamento",
    "pensione.riscatto.anni_per_rientrare", "pensione.riscatto.eta_anticipata_senza_riscatto",
    "pensione.riscatto.eta_anticipata_con_riscatto",
    "capitale_umano.esposizione_finanziaria", "capitale_umano.esposizione_totale", "capitale_umano.eta_sorpasso",
    "capitale_umano.proiezione[].eta", "capitale_umano.proiezione[].esposizione", "capitale_umano.proiezione[].p10",
    "capitale_umano.proiezione[].p90", "capitale_umano.settore.quota_settore_fin", "capitale_umano.settore.peso_mondo",
    "capitale_umano.n_persone",
    "protezione.n_a_carico", "protezione.avvisi_omessi", "protezione.persone[].persona", "protezione.persone[].eta",
    "protezione.persone[].morte.eta_picco", "protezione.persone[].morte.eta_esaurimento",
    "protezione.persone[].morte.serie[].eta", "protezione.persone[].invalidita.eta_picco",
    "protezione.persone[].invalidita.eta_esaurimento", "protezione.persone[].invalidita.serie[].eta",
    "protezione.fisco[].persona", "protezione.fisco[].n_premi_non_ammessi",
    "fiscalita.zainetto[].anno", "fiscalita.avvisi_omessi",
    "ribilanciamento.drift.{}.peso", "ribilanciamento.drift.{}.target", "ribilanciamento.drift.{}.drift",
    "ribilanciamento.drift.{}.tight", "ribilanciamento.drift.{}.wide", "ribilanciamento.risultante.{}",
    "confronto.voci[].delta_rel",
    "confronto.obiettivi[].probabilita.prima", "confronto.obiettivi[].probabilita.ora",
    "confronto.obiettivi[].probabilita.delta",
})
# Importi solo se il campo «formato» dello stesso oggetto è «euro»: gli indicatori e le voci del confronto sono di
# formati diversi (euro, percento).
CAMPI_EURO_SE_FORMATO = ("indicatori[].valore", "confronto.voci[].prima", "confronto.voci[].ora", "confronto.voci[].delta")
# Dizionari le cui chiavi sono nomi dell'utente o classi: nel percorso la chiave diventa «{}». CHIAVI_RINOMINATE: le chiavi
# sono nomi di broker e nella versione anonima diventano «Broker X». CHIAVI_CLASSI: le chiavi sono i nomi delle classi
# del piano, che restano come li ha scritti l'utente (rinominarle svuoterebbe i grafici dell'allocazione).
CHIAVI_RINOMINATE = frozenset({"fiscalita.per_broker", "ribilanciamento.zainetto"})
CHIAVI_CLASSI = frozenset({"ribilanciamento.drift", "ribilanciamento.risultante"})
CHIAVI_LIBERE = CHIAVI_RINOMINATE | CHIAVI_CLASSI
# Le grandezze lorde della pensione, che la versione anonima azzera tutte, importi e tassi. L'IRPEF è progressiva e
# pubblica: lordo e netto della stessa grandezza danno il livello del reddito, e i tassi di sostituzione lordi accanto
# alle pensioni nette degli scenari danno la RAL finale (in indice, quindi il fattore). Il target e la sua probabilità
# sono un quantile della stessa distribuzione lorda; il costo permanente del ponte è lineare nello stipendio lordo con
# coefficienti pubblici. Il riscatto, importo di legge, si azzera per intero (ogni suo campo in euro). Ogni percorso
# numerico che contiene «lord» deve stare qui: lo controlla il test T17.
CAMPI_LORDI = frozenset({"pensione.inps.pensione_inps_lorda_annua", "pensione.inps.montante_finale",
                         "pensione.inps.ral_finale",
                         "pensione.tasso_lordo.p10", "pensione.tasso_lordo.mediana", "pensione.tasso_lordo.p90",
                         "pensione.netto.scenari[].tasso_sostituzione_lordo", "pensione.target", "pensione.prob_target",
                         "pensione.ponte.costo_permanente_lordo_annuo", "pensione.riscatto.delta_pensione_lorda_annua"})
# Le voci del confronto che escono dalla versione anonima, per le stesse ragioni (id di CONFRONTI).
VOCI_CONFRONTO_TOLTE = frozenset({"pensione_inps_lorda", "tasso_lordo_mediana", "prob_target"})
# Le basi dell'indice, in ordine di preferenza: (etichetta, percorso nel bundle).
BASI_INDICE = (
    ("capitale allocato", ("allocazione", "capitale")),
    ("valore in portafoglio", ("fiscalita", "totali", "totale_valore")),
    ("patrimonio finanziario di oggi", ("capitale_umano", "proiezione", 0, "F")),
    ("totale del ribilanciamento", ("ribilanciamento", "totale")),
    ("netto dell'ultimo stipendio", ("pensione", "netto", "netto_ultimo_stipendio")),
    ("capitale-ponte", ("pensione", "ponte", "capitale_ponte")),
)
BASE_MASSIMO = "importo più grande della pagina"


def _percorre(nodo, percorso="", testi=False):
    """Ogni numero del bundle (ogni stringa, con testi=True) come (percorso generalizzato, valore, contenitore,
    chiave): i booleani non sono numeri."""
    foglia = (lambda v: isinstance(v, str)) if testi else _e_numero
    if isinstance(nodo, dict):
        for chiave, valore in nodo.items():
            figlio = f"{percorso}.{{}}" if percorso in CHIAVI_LIBERE else (f"{percorso}.{chiave}" if percorso else str(chiave))
            if isinstance(valore, (dict, list)):
                yield from _percorre(valore, figlio, testi)
            elif foglia(valore):
                yield figlio, valore, nodo, chiave
    elif isinstance(nodo, list):
        for i, valore in enumerate(nodo):
            if isinstance(valore, (dict, list)):
                yield from _percorre(valore, f"{percorso}[]", testi)
            elif foglia(valore):
                yield f"{percorso}[]", valore, nodo, i


def foglie_numeriche(bundle):
    """[(percorso generalizzato, valore)] di ogni numero del bundle. Sintassi dei percorsi: punti tra le chiavi, «[]»
    per gli elementi di una lista, «{}» per i valori di un dizionario a chiavi libere."""
    return [(p, v) for p, v, _, _ in _percorre(bundle)]


def classifica(percorso):
    """«euro», «altro», «dipende» (importo solo se il formato dello stesso oggetto è euro) o None se non dichiarato."""
    if percorso in CAMPI_EURO:
        return "euro"
    if percorso in CAMPI_NON_EURO:
        return "altro"
    if percorso in CAMPI_EURO_SE_FORMATO:
        return "dipende"
    return None


def _e_importo(percorso, contenitore):
    """Un importo è un campo di CAMPI_EURO o uno di CAMPI_EURO_SE_FORMATO il cui «formato» non è «percento»: un formato
    mancante o sconosciuto vale importo (si sbaglia verso l'indice, mai verso l'euro)."""
    tipo = classifica(percorso)
    return tipo == "euro" or (tipo == "dipende" and not (isinstance(contenitore, dict) and contenitore.get("formato") == "percento"))


# Le stringhe del bundle. CAMPI_TESTO restano come sono: categorie ed etichette fisse scritte dagli script, date, versione
# del plugin, settore del lavoro, nomi del look-through (aggregati dei fondi, non posizioni dell'utente) e i nomi delle
# classi del piano, che l'utente scrive a mano e che la versione anonima dichiara visibili. CAMPI_VOCABOLARIO vengono da
# celle o etichette libere: restano solo se sono nel vocabolario del plugin, altrimenti si riportano a quello (priorità)
# o diventano «Profilo A», «Scenario 1»… CAMPI_NOME: nomi di obiettivi e di broker, sostituiti con «Obiettivo N» e
# «Broker X» (anche le chiavi dei dizionari di CHIAVI_RINOMINATE). CAMPI_TESTO_TOLTI: testi liberi che possono portare
# importi o nomi, tolti. Ogni altra stringa è ignota e nella pagina anonima diventa None (le stringhe vuote non portano
# nulla e restano).
CAMPI_TESTO = frozenset({
    "generato_il", "plugin", "fonti[].tipo", "anonimo.base",
    "allocazione.classi[].classe",
    "look_through.settori[].nome", "look_through.regioni[].nome", "look_through.paesi[].nome",
    "look_through.valute[].nome", "look_through.titoli[].nome",
    "obiettivi.modello", "pensione.riscatto.modalita",
    "capitale_umano.voci[].nome", "capitale_umano.stato_sorpasso", "capitale_umano.settore.settore",
    "fiscalita.zainetto[].scade_il", "fiscalita.zainetto[].stato",
    "protezione.legame", "protezione.disclaimer",
    "protezione.persone[].morte.andamento", "protezione.persone[].morte.motivi_gate[]",
    "protezione.persone[].invalidita.andamento", "protezione.persone[].invalidita.motivi_gate[]",
    "ribilanciamento.drift.{}.esito", "ribilanciamento.ordini[].operazione", "ribilanciamento.ordini[].classe",
    "ribilanciamento.ordini[].categoria_fiscale",
    "indicatori[].id", "indicatori[].etichetta", "indicatori[].formato", "indicatori[].fonte",
    "confronto.data_precedente", "confronto.plugin_precedente", "confronto.obiettivi[].stato",
    "confronto.voci[].sezione", "confronto.voci[].id", "confronto.voci[].etichetta", "confronto.voci[].formato",
})
CAMPI_NOME = frozenset({
    "allocazione.obiettivi[].nome", "obiettivi.obiettivi[].nome", "glide_path.obiettivi[].nome",
    "confronto.obiettivi[].nome", "indicatori[].nota",
    "fiscalita.zainetto[].broker", "ribilanciamento.ordini[].broker",
})
CAMPI_VOCABOLARIO = frozenset({
    "allocazione.obiettivi[].profilo", "obiettivi.obiettivi[].profilo", "obiettivi.obiettivi[].priorita",
    "pensione.netto.scenari[].nome",
})
CAMPI_TESTO_TOLTI = frozenset({"fonti[].file", "fiscalita.avvisi[]", "ribilanciamento.ordini[].nota",
                               "ribilanciamento.drift.{}.motivo", "allocazione.obiettivi[].tipo"})
# Il vocabolario del plugin, copiato dalle fonti (lo script resta autosufficiente; il test T17 lega ogni costante alla sua
# fonte). PROFILI_MODELLO: i profili della tabella del pianificatore-obiettivi.xlsx modello, nell'ordine del foglio
# Parametri. ETICHETTE_SCENARI: gli scenari di netto-pensione.py (RENDITE_FP). DA_FINANZIARE: il segnaposto che
# ribilanciamento-multibroker.py scrive al posto del broker quando un ordine non ha cassa: non è un broker.
PROFILI_MODELLO = ("Preservazione", "Conservativo", "Moderato", "Crescita", "Crescita massima", "Azionario totale")
ETICHETTE_SCENARI = ("P10", "mediana", "P90")
DA_FINANZIARE = "(da finanziare)"


def foglie_testo(bundle):
    """[(percorso generalizzato, valore)] di ogni stringa del bundle (stessa sintassi di foglie_numeriche)."""
    return [(p, v) for p, v, _, _ in _percorre(bundle, testi=True)]


def classifica_testo(percorso):
    """«resta», «vocabolario», «nome», «tolto» o None se la stringa non è dichiarata."""
    if percorso in CAMPI_TESTO:
        return "resta"
    if percorso in CAMPI_VOCABOLARIO:
        return "vocabolario"
    if percorso in CAMPI_NOME:
        return "nome"
    if percorso in CAMPI_TESTO_TOLTI:
        return "tolto"
    return None


def priorita_del_plugin(testo):
    """Una priorità scritta a mano riportata a uno dei tre valori del plugin, con la regola per sottostringa degli script a
    monte e in quest'ordine: «essenz» → essenziale; «desider» o «discrez» → desiderabile; «import» → importante.
    None se il testo non ne contiene nessuna (o non è un testo)."""
    t = testo.casefold() if isinstance(testo, str) else ""
    if "essenz" in t:
        return "essenziale"
    if "desider" in t or "discrez" in t:
        return "desiderabile"
    if "import" in t:
        return "importante"
    return None


def base_indice(bundle):
    """(etichetta, valore) della base dell'indice: la prima base non nulla e maggiore di zero tra capitale allocato,
    valore in portafoglio, patrimonio finanziario di oggi, totale del ribilanciamento, netto dell'ultimo stipendio,
    capitale-ponte; in mancanza l'importo più grande del bundle. None se il bundle non ha importi."""
    for etichetta, percorso in BASI_INDICE:
        valore = _via(bundle, *percorso)
        if _e_numero(valore) and valore > 0:
            return etichetta, valore
    massimo = max((abs(v) for p, v, c, _ in _percorre(bundle) if _e_importo(p, c)), default=0)
    return (BASE_MASSIMO, massimo) if massimo > 0 else None


def _lettera(i):
    """A, B, … Z, AA, AB, …"""
    lettere, i = "", i + 1
    while i:
        i, resto = divmod(i - 1, 26)
        lettere = chr(65 + resto) + lettere
    return lettere


def _elementi(b, *percorso):
    elenco = _via(b, *percorso)
    return [x for x in elenco if isinstance(x, dict)] if isinstance(elenco, list) else []


def _rifiuta_precedente_d_esempio(bundle):
    """La versione anonimizzata rifiuta, come per il bundle di oggi, anche una revisione precedente con una sezione calcolata
    sui dati d'esempio: la colonna «prima» del confronto porterebbe in indice importi pubblici."""
    for sezione, nome in (("ribilanciamento", "il piano di ribilanciamento"), ("capitale_umano", "il capitale umano"),
                          ("protezione", "il fabbisogno di protezione")):
        if _via(bundle, sezione, "dati_esempio") is True:
            raise ErroreDati(f"la revisione precedente è stata fatta sui dati d'esempio ({nome}, {sezione}.dati_esempio): in "
                             "indice i suoi importi pubblici rivelerebbero il fattore, cioè tutti gli altri importi. Togli "
                             "--precedente o indica una foto fatta sui tuoi dati")


def anonimizza(bundle):
    """Una copia del bundle per la versione anonimizzata (spec §7.2, da cui si scosta togliendo anche i tassi lordi della
    pensione); l'argomento non cambia.
    - Rifiuta il piano di ribilanciamento, il capitale umano e il fabbisogno di protezione d'esempio
      (ribilanciamento.dati_esempio, capitale_umano.dati_esempio, protezione.dati_esempio veri): i loro importi sono
      costanti pubbliche degli script e accanto all'indice rivelerebbero il fattore. ErroreDati.
    - protezione.fisco diventa None: con i tetti di legge noti, premio e detrazione ridarebbero la scala in euro.
    - Ogni importo in euro diventa un indice: importo × 100 / base, un solo fattore per tutta la pagina (la base la
      sceglie base_indice(), dichiarata in anonimo.base); senza importi la base è None e nulla cambia.
    - Azzerati (None): nessuna grandezza lorda della pensione, né importo né tasso (CAMPI_LORDI: importi lordi della
      proiezione INPS, tassi di sostituzione lordi, target e sua probabilità, costo permanente lordo del ponte), e gli
      importi del riscatto; pensione.tasso_lordo, con le foglie tutte a None, diventa None. Le voci del confronto di
      VOCI_CONFRONTO_TOLTE escono.
    - Nomi: «Obiettivo 1…n» e «Broker A, B…» per ordine di prima comparsa, gli stessi in ogni sezione (anche le chiavi di
      CHIAVI_RINOMINATE, la nota dell'indicatore, il confronto); gli obiettivi per nome senza spazi ai bordi, i broker per
      nome esatto (due broker che differiscono per gli spazi restano due); il segnaposto DA_FINANZIARE degli ordini resta
      com'è e non si conta. Dalle fonti restano solo i tipi.
    - Vocabolario del plugin (CAMPI_VOCABOLARIO): la priorità torna a essenziale, importante o desiderabile con
      priorita_del_plugin(), altrimenti None; un profilo resta se, senza maiuscole e spazi ai bordi, è uno di
      PROFILI_MODELLO (scritto nella forma del modello), altrimenti diventa «Profilo A, B…» per ordine di prima comparsa,
      lo stesso nelle due sezioni; il nome di uno scenario resta se è in ETICHETTE_SCENARI, altrimenti «Scenario N» per
      posizione.
    - Testi liberi tolti: gli avvisi della fiscalità (contati in avvisi_omessi), la nota degli ordini, il motivo del drift,
      il tipo degli obiettivi dell'allocatore.
    - Fallisce chiuso: un numero non dichiarato (classifica() None) e una stringa non dichiarata (classifica_testo() None)
      diventano None; un formato mancante o sconosciuto in CAMPI_EURO_SE_FORMATO vale importo.
    - Ultimo passo: nessun numero porta più cifre di quelle che la pagina mostra. Gli importi in indice a un decimale da 10
      in su e a due sotto (come euro() del template), ogni altro numero non intero a DECIMALI_QUOTE decimali
      (_cifre_quota()); le variazioni del confronto si rifanno sui valori arrotondati (delta a due decimali per gli importi,
      a quattro per le quote; delta_rel = delta / prima a quattro, None come prima). A piena precisione ogni indice/100
      sarebbe la frazione esatta importo/base tra centesimi, e il denominatore comune restituirebbe la base.
    Il resto (percentuali, probabilità, tassi di sostituzione netti, anni, età, date, conteggi, esiti, i booleani come
    confronto.versioni_diverse, confronto.nucleo_cambiato e confronto.protezione_cambiata, capitale_umano.n_persone, aggregati del look-through, i nomi delle classi e le chiavi di CHIAVI_CLASSI come li ha scritti l'utente) resta, con le cifre che
    la pagina mostra. Il bundle scritto con --json è lo stesso oggetto incorporato nella pagina.
    anonimo = {base, obiettivi, broker}: l'etichetta della base e quanti nomi sono stati sostituiti."""
    if _via(bundle, "ribilanciamento", "dati_esempio") is True:
        raise ErroreDati("il piano di ribilanciamento è quello d'esempio dello script (dati_esempio): i suoi importi sono "
                         "pubblici e, accanto all'indice, rivelerebbero il fattore, cioè tutti gli altri importi. Togli quel "
                         "JSON dai --from, o rigenera il piano dai tuoi dati con ribilanciamento-multibroker.py --dati")
    if _via(bundle, "capitale_umano", "dati_esempio") is True:
        raise ErroreDati("il capitale umano è quello d'esempio dello script (dati_esempio): i suoi importi sono pubblici e, "
                         "accanto all'indice, rivelerebbero il fattore, cioè tutti gli altri importi. Togli quel JSON dai --from, "
                         "o rigenera il capitale umano dai tuoi dati con capitale-umano.py --dati")
    if _via(bundle, "protezione", "dati_esempio") is True:
        raise ErroreDati("il fabbisogno di protezione è quello d'esempio dello script (dati_esempio): i suoi importi sono "
                         "pubblici e, accanto all'indice, rivelerebbero il fattore, cioè tutti gli altri importi. Togli quel "
                         "JSON dai --from, o rigeneralo dai tuoi dati con fabbisogno-protezione.py --from e --dati")
    b = copy.deepcopy(bundle)
    if isinstance(b.get("protezione"), dict):
        b["protezione"]["fisco"] = None       # prima di scegliere la base: l'indice non lo vede
    # 0. fallisce chiuso: un numero che non è dichiarato non entra nella pagina
    for percorso, _, contenitore, chiave in list(_percorre(b)):
        if classifica(percorso) is None:
            contenitore[chiave] = None
    # 1. le grandezze lorde e gli importi di legge escono prima di scegliere la base: l'indice non li vede
    for percorso, _, contenitore, chiave in list(_percorre(b)):
        if percorso in CAMPI_LORDI or (percorso.startswith("pensione.riscatto.") and classifica(percorso) == "euro"):
            contenitore[chiave] = None
    pensione = b.get("pensione")
    if isinstance(pensione, dict) and isinstance(pensione.get("tasso_lordo"), dict) and \
            all(v is None for v in pensione["tasso_lordo"].values()):
        pensione["tasso_lordo"] = None
    if isinstance(b.get("confronto"), dict):
        b["confronto"]["voci"] = [v for v in b["confronto"].get("voci") or []
                                  if not (isinstance(v, dict) and v.get("id") in VOCI_CONFRONTO_TOLTE)]
    # 2. nomi: gli obiettivi (per nome senza spazi ai bordi, come nel confronto) e i broker, per ordine di prima comparsa
    obiettivi, broker, profili = {}, {}, {}
    def etichetta(mappa, chiave, modello):
        return mappa.setdefault(chiave, modello(len(mappa)))
    ob = lambda n: etichetta(obiettivi, n.strip() if isinstance(n, str) else n, lambda i: f"Obiettivo {i + 1}")   # noqa: E731
    # i broker per nome esatto: due chiavi di per_broker che differiscono per gli spazi restano due etichette (e due importi)
    br = lambda n: n if n == DA_FINANZIARE else etichetta(broker, n, lambda i: f"Broker {_lettera(i)}")   # noqa: E731
    modello = {p.casefold(): p for p in PROFILI_MODELLO}
    def profilo(p):
        if not isinstance(p, str):
            return p
        chiave = p.strip().casefold()
        return modello.get(chiave) or profili.setdefault(chiave, f"Profilo {_lettera(len(profili))}")
    # 2a. vocabolario del plugin: profili (nell'ordine delle sezioni, come i nomi degli obiettivi), priorità, scenari
    for o in _elementi(b, "allocazione", "obiettivi") + _elementi(b, "obiettivi", "obiettivi"):
        if "profilo" in o:
            o["profilo"] = profilo(o["profilo"])
    for o in _elementi(b, "obiettivi", "obiettivi"):
        if "priorita" in o:
            o["priorita"] = priorita_del_plugin(o["priorita"])
    for i, s in enumerate(_elementi(b, "pensione", "netto", "scenari")):
        if "nome" in s and s["nome"] not in ETICHETTE_SCENARI:
            s["nome"] = f"Scenario {i + 1}"
    for o in _elementi(b, "allocazione", "obiettivi") + _elementi(b, "obiettivi", "obiettivi") + \
            _elementi(b, "glide_path", "obiettivi"):
        if isinstance(o.get("nome"), str):
            o["nome"] = ob(o["nome"])
    for ind in _elementi(b, "indicatori"):
        if isinstance(ind.get("nota"), str) and ind["nota"].strip():      # la nota nomina un obiettivo: stesso nome, stessa etichetta
            ind["nota"] = ob(ind["nota"])
        elif ind.get("nota"):
            ind["nota"] = None
    for o in _elementi(b, "confronto", "obiettivi"):
        if isinstance(o.get("nome"), str):
            o["nome"] = ob(o["nome"])
    fisc = b.get("fiscalita")
    if isinstance(fisc, dict):
        if isinstance(fisc.get("per_broker"), dict):
            fisc["per_broker"] = {br(nome): v for nome, v in fisc["per_broker"].items()}
        for z in _elementi(b, "fiscalita", "zainetto"):
            if isinstance(z.get("broker"), str):
                z["broker"] = br(z["broker"])
        fisc["avvisi_omessi"] = (fisc.get("avvisi_omessi") or 0) + len(fisc.get("avvisi") or [])
        fisc["avvisi"] = []
    rib = b.get("ribilanciamento")
    if isinstance(rib, dict):
        if isinstance(rib.get("zainetto"), dict):
            rib["zainetto"] = {br(nome): v for nome, v in rib["zainetto"].items()}
        for o in _elementi(b, "ribilanciamento", "ordini"):
            if isinstance(o.get("broker"), str):
                o["broker"] = br(o["broker"])
            o["nota"] = None
        for d in (rib.get("drift") or {}).values():
            if isinstance(d, dict):
                d["motivo"] = None
    b["fonti"] = [{"tipo": f.get("tipo")} for f in b.get("fonti") or [] if isinstance(f, dict)]
    # 2b. fallisce chiuso: una stringa che non resta, non è stata riportata al vocabolario e non è un nome già sostituito
    # diventa None (le vuote restano)
    for percorso, valore, contenitore, chiave in list(_percorre(b, testi=True)):
        if valore != "" and classifica_testo(percorso) not in ("resta", "vocabolario", "nome"):
            contenitore[chiave] = None
    # 3. l'indice: un solo fattore per tutti gli importi (con la base a None gli importi sono tutti zero e restano zero)
    base = base_indice(b)
    if base:
        for percorso, valore, contenitore, chiave in list(_percorre(b)):
            if _e_importo(percorso, contenitore):
                contenitore[chiave] = valore * 100 / base[1]
    # 4. nessun numero porta più cifre di quelle che la pagina mostra: a piena precisione ogni indice/100 è la frazione
    # esatta importo/base tra centesimi, e il denominatore comune degli indici restituisce la base (lo stesso fanno i rapporti
    # tra importi, come i pesi delle classi). Le variazioni del confronto si rifanno sui valori arrotondati.
    for percorso, valore, contenitore, chiave in list(_percorre(b)):
        if isinstance(valore, float):
            contenitore[chiave] = _cifre_indice(valore) if _e_importo(percorso, contenitore) else _cifre_quota(valore)
    for v in _elementi(b, "confronto", "voci"):
        if _e_numero(v.get("prima")) and _e_numero(v.get("ora")):
            importo = _e_importo("confronto.voci[].delta", v)
            v["delta"] = round(v["ora"] - v["prima"], 2 if importo else DECIMALI_QUOTE)
            v["delta_rel"] = round(v["delta"] / v["prima"], DECIMALI_QUOTE) \
                if _e_numero(v.get("delta_rel")) and importo and v["prima"] != 0 else None
    for o in _elementi(b, "confronto", "obiettivi"):
        for k, dec in (("gia", 2), ("versamento", 2), ("probabilita", DECIMALI_QUOTE)):
            x = o.get(k)
            if isinstance(x, dict) and _e_numero(x.get("prima")) and _e_numero(x.get("ora")):
                x["delta"] = round(x["ora"] - x["prima"], dec)
    b["anonimo"] = {"base": base[0] if base else None, "obiettivi": len(obiettivi), "broker": len(broker)}
    return b


# Le cifre che la versione anonimizzata tiene: quelle che la pagina mostra. Gli importi in indice come euro() del template
# in versione anonima (un decimale da 10 in su, due sotto); ogni altro numero non intero (quote, probabilità, tassi, età,
# anni) a quattro decimali, quanti ne servono a una percentuale con due decimali.
DECIMALI_QUOTE = 4


def _cifre_indice(x):
    return round(x, 1) if abs(x) >= 10 else round(x, 2)


def _cifre_quota(x):
    """x a DECIMALI_QUOTE decimali. Se l'arrotondamento cade proprio a metà tra due valori che la pagina mostra con meno
    cifre (0,5250 tra 52% e 53%, 0,1235 tra 12,3% e 12,4%), si sceglie il vicino dal lato del valore vero: la pagina
    mostra lo stesso numero che mostrerebbe con x (0,52496 → 0,5249, cioè 52%, come 52,496%)."""
    r = round(x, DECIMALI_QUOTE)
    if r != x:
        n = round(abs(r) * 10 ** DECIMALI_QUOTE)
        if any(n % m == m // 2 for m in (10, 100, 1000)):
            r = round(r + (10 ** -DECIMALI_QUOTE if x > r else -10 ** -DECIMALI_QUOTE), DECIMALI_QUOTE)
    return r


def incorpora(template, bundle):
    """Il template con il bundle al posto del segnaposto. Ogni «<» del JSON diventa \\u003c: nessuna stringa
    dei dati può chiudere il tag <script> che lo contiene."""
    if template.count(SEGNAPOSTO) != 1:
        raise ErroreDati(f"il template deve contenere {SEGNAPOSTO} esattamente una volta "
                         f"(trovato {template.count(SEGNAPOSTO)} volte): reinstallare il plugin")
    dati = json.dumps(bundle, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    return template.replace(SEGNAPOSTO, dati)


_RE_DATI = re.compile(r'<script id="dati" type="application/json">(.*?)</script>', re.S)


def estrai_bundle_da_pagina(html):
    """Il bundle incorporato in una pagina del plugin (blocco <script id="dati" type="application/json">),
    o None se il blocco manca, contiene ancora il segnaposto del template o non è un JSON."""
    m = _RE_DATI.search(html)
    if not m or SEGNAPOSTO in m.group(1):
        return None
    try:
        return json.loads(m.group(1))
    except ValueError:
        return None


def _bundle_da_file(percorso):
    """(nome del file, bundle) letto da un bundle JSON o da una pagina del plugin; ErroreDati se non lo è."""
    nome = os.path.basename(percorso)
    try:
        with open(percorso, encoding="utf-8-sig") as f:       # un bundle o una pagina risalvati con il BOM restano leggibili
            testo = f.read()
    except UnicodeDecodeError:
        raise ErroreDati(f"«{nome}» non è una revisione del cruscotto: non è un testo")
    except OSError as e:
        raise ErroreDati(f"impossibile leggere «{percorso}»: {e}")
    try:
        bundle = json.loads(testo)
    except ValueError:
        bundle = estrai_bundle_da_pagina(testo)
        if bundle is None:
            if SEGNAPOSTO in testo:
                raise ErroreDati(f"«{nome}» è il template del cruscotto, senza dati: serve una pagina già generata "
                                 "o un bundle")
            raise ErroreDati(f"«{nome}» non è una revisione del cruscotto (né un bundle né una pagina del plugin)")
    if not _ha(bundle, "versione", "generato_il", "fonti"):
        raise ErroreDati(f"«{nome}» non è una revisione del cruscotto (né un bundle né una pagina del plugin)")
    if bundle["versione"] not in (1, 2) or isinstance(bundle["versione"], bool):
        raise ErroreDati(f"«{nome}»: versione {bundle['versione']!r} del bundle sconosciuta "
                         "(si leggono la 1 e la 2): aggiornare il plugin")
    if bundle.get("anonimo") is not None:
        raise ErroreDati(f"«{nome}» è una versione anonimizzata: i suoi numeri sono riscalati, "
                         "non si confronta con una revisione anonimizzata")
    # la forma esatta AAAA-MM-GG: le date si confrontano come stringhe e la pagina le scrive GG/MM/AAAA tagliando la stringa,
    # mentre date.fromisoformat() accetta anche altre forme («20251120», «2025-W47-4»)
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", str(bundle["generato_il"])):
            raise ValueError
        datetime.date.fromisoformat(str(bundle["generato_il"]))
    except ValueError:
        raise ErroreDati(f"«{nome}»: generato_il {bundle['generato_il']!r} non è una data AAAA-MM-GG")
    return nome, bundle


def _data_dichiarata(percorso):
    """Il generato_il di un bundle JSON se è una data AAAA-MM-GG valida, altrimenti None (anche se il file non si legge)."""
    try:
        with open(percorso, encoding="utf-8-sig") as f:
            d = json.load(f)
        g = d.get("generato_il") if isinstance(d, dict) else None
        if isinstance(g, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", g):
            datetime.date.fromisoformat(g)
            return g
    except (OSError, ValueError):
        pass
    return None


def leggi_precedente(percorso, data_corrente):
    """(nome del file, bundle) della revisione precedente a data_corrente. `percorso` è un bundle JSON, una
    pagina del plugin o una cartella: tra i suoi cruscotto-*.json si prende la foto con il generato_il più
    recente tra quelli precedenti a data_corrente (la data è il generato_il, non il nome del file). Gli altri
    file della cartella si ignorano, e così una foto con un generato_il AAAA-MM-GG leggibile e non precedente a
    data_corrente (per esempio un bundle anonimizzato salvato oggi), che non sarebbe mai scelta: si salta senza
    validarla. Ogni altra foto illeggibile o non valida ferma la lettura e si nomina, senza saltare a una più
    vecchia. ErroreDati se manca il percorso o la foto, se la cartella non si può elencare o se la revisione non è
    utilizzabile."""
    if os.path.isdir(percorso):
        try:
            elenco = os.listdir(percorso)
        except OSError as e:
            raise ErroreDati(f"impossibile leggere la cartella «{percorso}»: {e}")
        foto = sorted(f for f in elenco
                      if f.startswith("cruscotto-") and f.endswith(".json") and os.path.isfile(os.path.join(percorso, f)))
        precedenti = []
        for f in foto:
            data = _data_dichiarata(os.path.join(percorso, f))
            if data is not None and data >= data_corrente:
                continue
            nome, bundle = _bundle_da_file(os.path.join(percorso, f))
            if str(bundle["generato_il"]) < data_corrente:
                precedenti.append((str(bundle["generato_il"]), nome, bundle))
        if not precedenti:
            raise ErroreDati(f"nessuna revisione precedente al {data_corrente} nella cartella «{percorso}» "
                             "(cercati i cruscotto-*.json)")
        precedenti.sort(key=lambda t: (t[0], t[1]))
        _, nome, bundle = precedenti[-1]
        return nome, bundle
    if not os.path.exists(percorso):
        raise ErroreDati(f"--precedente: «{percorso}» non trovato")
    nome, bundle = _bundle_da_file(percorso)
    if str(bundle["generato_il"]) >= data_corrente:
        raise ErroreDati(f"«{nome}» è del {bundle['generato_il']}: la data non è precedente a quella corrente "
                         f"({data_corrente}), non è una revisione precedente")
    return nome, bundle


def archivia(bundle, cartella):
    """Scrive il bundle in cartella/cruscotto-<generato_il>.json, creando la cartella. Ritorna (percorso,
    se ha sovrascritto la foto dello stesso giorno). ErroreDati se non si può scrivere."""
    percorso = os.path.join(cartella, f"cruscotto-{bundle['generato_il']}.json")
    sovrascritta = os.path.isfile(percorso)
    try:
        os.makedirs(cartella, exist_ok=True)
        with open(percorso, "w", encoding="utf-8") as f:
            f.write(json.dumps(bundle, ensure_ascii=False, indent=2, allow_nan=False))
    except OSError as e:
        raise ErroreDati(f"impossibile scrivere {percorso}: {e}")
    return percorso, sovrascritta


def _controlla_scrivibile(percorso, crea_cartelle=False):
    """Prima della prima scrittura: ErroreDati se `percorso` (un file) non si potrà scrivere. Un file che esiste già
    (anche /dev/null o /dev/stdout) basta che sia scrivibile, qualunque sia la sua cartella. Se non esiste: errore se
    la sua cartella è un file o un file esiste già al posto di una cartella, se il percorso è una cartella, se la
    cartella non è scrivibile. Solo con `crea_cartelle` (l'archivio) le cartelle mancanti vanno bene, perché le crea
    lo script; per -o e --json la cartella deve già esistere. Un'unità o una condivisione che non esiste (risalendo,
    dirname non avanza più) è una cartella che non esiste."""
    p = os.path.abspath(percorso)
    if os.path.isdir(p):
        raise ErroreDati(f"impossibile scrivere {percorso}: è una cartella")
    if os.path.exists(p):
        if not os.access(p, os.W_OK):
            raise ErroreDati(f"impossibile scrivere {percorso}: file non scrivibile")
        return
    cartella = os.path.dirname(p)
    if not crea_cartelle and not os.path.exists(cartella):
        raise ErroreDati(f"impossibile scrivere {percorso}: la cartella «{cartella}» non esiste")
    while not os.path.exists(cartella):
        su = os.path.dirname(cartella)
        if su == cartella:
            raise ErroreDati(f"impossibile scrivere {percorso}: la cartella «{os.path.dirname(p)}» non esiste")
        cartella = su
    if not os.path.isdir(cartella):
        raise ErroreDati(f"impossibile scrivere {percorso}: «{cartella}» non è una cartella")
    if not os.access(cartella, os.W_OK | os.X_OK):
        raise ErroreDati(f"impossibile scrivere {percorso}: «{cartella}» non è scrivibile")


# ═══════════════════════════ RIGA DI COMANDO ═══════════════════════════

def _senza_non_finiti(nodo):
    """(copia di nodo con None al posto dei numeri non finiti, quanti erano). Gli script a monte possono scrivere NaN
    (ponte-pensione.py, quando nessun capitale copre il ponte), che JSON.parse non legge e che il bundle non porta."""
    if isinstance(nodo, float) and not math.isfinite(nodo):
        return None, 1
    if isinstance(nodo, dict):
        coppie = {k: _senza_non_finiti(v) for k, v in nodo.items()}
        return {k: v for k, (v, _) in coppie.items()}, sum(n for _, n in coppie.values())
    if isinstance(nodo, list):
        coppie = [_senza_non_finiti(v) for v in nodo]
        return [v for v, _ in coppie], sum(n for _, n in coppie)
    return nodo, 0


def leggi_sorgenti(percorsi):
    """{tipo: (nome del file, JSON)} dai --from, più l'elenco degli ignorati [(file, script)] e quello dei file con numeri
    non finiti, letti come None [(file, tipo, quanti)]."""
    sorgenti, ignorati, non_finiti = {}, [], []
    for percorso in percorsi:
        nome = os.path.basename(percorso)
        try:
            with open(percorso, encoding="utf-8-sig") as f:
                dati = json.load(f)
        except FileNotFoundError:
            raise ErroreDati(f"«{percorso}» non trovato")
        except json.JSONDecodeError as e:
            raise ErroreDati(f"«{nome}» non è un JSON valido: {e}")
        except OSError as e:
            raise ErroreDati(f"impossibile leggere «{percorso}»: {e}")
        if not isinstance(dati, dict):
            raise ErroreDati(f"«{nome}» non è un oggetto JSON: il cruscotto legge i --json degli script del plugin")
        dati, n = _senza_non_finiti(dati)
        tipo = riconosci(dati)
        if tipo is None:
            raise ErroreDati(f"«{nome}» non è un output riconosciuto. Tipi accettati: {', '.join(ORDINE)} "
                             "(i --json di allocatore, look-through del portafoglio, glide path, Monte Carlo degli "
                             "obiettivi, proiezione INPS, Monte Carlo e netto della pensione, ponte pensione, riscatto della "
                             "laurea, capitale umano, fabbisogno di protezione, importatore dei broker, ribilanciamento)")
        if tipo.startswith("ignorato:"):
            ignorati.append((nome, tipo.split(":", 1)[1]))
            continue
        if "serie_storica" in dati:      # la scrivono Monte Carlo e ponte con una serie propria, e chi li legge con --from
            raise ErroreDati(f"«{nome}» è stato ottenuto con una serie storica propria (chiave serie_storica): quei risultati sono "
                             "prove di robustezza e non vanno nel cruscotto, dove sembrerebbero quelli del piano. Rilancia il "
                             "Monte Carlo o il ponte con la serie di default, cioè senza --set FILE_STORICO, rigenera anche i "
                             "JSON che leggono quel file con --from (netto e ponte della pensione), e passa quelli")
        if tipo in sorgenti:
            raise ErroreDati(f"«{sorgenti[tipo][0]}» e «{nome}» sono dello stesso tipo ({tipo}): passane uno solo, "
                             "il cruscotto non sceglie al posto tuo")
        sorgenti[tipo] = (nome, dati)
        if n:
            non_finiti.append((nome, tipo, n))
    return sorgenti, ignorati, non_finiti


def versione_plugin():
    try:
        with open(PLUGIN_JSON, encoding="utf-8") as f:
            return str(json.load(f).get("version", "?"))
    except (OSError, ValueError):
        return "?"


def _valore(ind, anonimo=False):
    if ind["formato"] == "euro":
        return f"indice {numero(ind['valore'], 1)}" if anonimo else f"€{numero(ind['valore'])}"
    return f"{numero(ind['valore'] * 100, 1)}%"


def main(argv=None):
    for flusso in (sys.stdout, sys.stderr):   # UTF-8 anche su Windows (cp1252)
        try:
            flusso.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(
        allow_abbrev=False,
        description="Cruscotto grafico del piano: legge i JSON scritti con --json dagli script del plugin e genera "
                    "una pagina HTML autosufficiente con i grafici (nessuna risorsa esterna). "
                    "Codici d'uscita: 0 riuscito, 1 errore nei dati o nella scrittura, 2 riga di comando errata.")
    ap.add_argument("--from", dest="sorgenti", metavar="FILE", action="append",
                    help="JSON di uno script del plugin (ripetibile, l'ordine non conta)")
    ap.add_argument("-o", "--output", metavar="FILE",
                    help="la pagina da scrivere (default: cruscotto.html nella cartella corrente)")
    ap.add_argument("--json", metavar="FILE", help="scrive anche il bundle, cioè i dati che finiscono nella pagina")
    ap.add_argument("--data", metavar="AAAA-MM-GG", help="data in testata (default: oggi)")
    ap.add_argument("--archivia", nargs="?", const="revisioni", metavar="CARTELLA",
                    help="scrive anche il bundle in CARTELLA/cruscotto-AAAA-MM-GG.json (default: revisioni/; "
                         "un secondo lancio nello stesso giorno sovrascrive la foto del giorno)")
    ap.add_argument("--solo-dati", action="store_true",
                    help="compone, archivia e confronta senza scrivere la pagina (vuole --json o --archivia, non -o)")
    ap.add_argument("--precedente", metavar="FILE|CARTELLA",
                    help="la revisione con cui confrontare: un bundle, una pagina del plugin o una cartella di foto")
    ap.add_argument("--anonimo", action="store_true",
                    help="versione da mostrare ad altri: importi in euro come indice, senza nomi di obiettivi, broker e file "
                         "(default di -o: cruscotto-anonimo.html; non si usa con --archivia)")
    args = ap.parse_args(argv)
    if not args.sorgenti:
        ap.error("serve almeno un --from FILE")
    if args.solo_dati and args.output:
        ap.error("--solo-dati non scrive la pagina: non si usa con -o")
    if args.solo_dati and not (args.json or args.archivia):
        ap.error("--solo-dati vuole --json o --archivia: altrimenti non scrive nulla")
    for opzione, valore in (("--archivia", args.archivia), ("--precedente", args.precedente)):
        if valore is not None and not valore.strip():
            ap.error(f"{opzione} vuole una cartella o un file, non un testo vuoto")
    if args.anonimo and args.archivia:
        ap.error("--anonimo non si usa con --archivia: l'archivio serve al confronto e tiene gli importi veri")
    if not args.solo_dati and not args.output:
        args.output = "cruscotto-anonimo.html" if args.anonimo else "cruscotto.html"
    try:
        for opzione, valore in (("-o", args.output), ("--json", args.json)):
            if valore == "-":
                raise ErroreDati(f"{opzione} -: questo script non scrive su stdout, serve il nome di un file")
        data = datetime.date.today().isoformat()
        if args.data:
            try:
                data = datetime.date.fromisoformat(args.data).isoformat()
            except ValueError:
                raise ErroreDati(f"--data {args.data}: data non valida, il formato è AAAA-MM-GG")
        sorgenti, ignorati, non_finiti = leggi_sorgenti(args.sorgenti)
        if not sorgenti:
            raise ErroreDati("nessun JSON che il cruscotto sappia disegnare tra quelli passati")
        precedente = leggi_precedente(args.precedente, data) if args.precedente else None   # letta per intero prima di scrivere
        if args.anonimo and precedente:
            _rifiuta_precedente_d_esempio(precedente[1])
        bundle = componi_bundle(sorgenti, data, versione_plugin())
        tutto_uguale = False
        if precedente:
            bundle["confronto"] = confronta(precedente[1], bundle)
            tutto_uguale = confronto_tutto_uguale(bundle["confronto"])
        if args.anonimo:
            bundle = anonimizza(bundle)
        html = None
        if not args.solo_dati:
            with open(TEMPLATE, encoding="utf-8") as f:
                html = incorpora(f.read(), bundle)
        # tutti i controlli prima della prima scrittura: un errore non lascia file a metà
        testo_bundle = json.dumps(bundle, ensure_ascii=False, indent=2, allow_nan=False)
        if args.archivia:
            _controlla_scrivibile(os.path.join(args.archivia, f"cruscotto-{bundle['generato_il']}.json"), crea_cartelle=True)
        for percorso in (args.output, args.json):
            if percorso:
                _controlla_scrivibile(percorso)
        archiviato = archivia(bundle, args.archivia) if args.archivia else None
        for percorso, testo in ((args.output, html), (args.json, testo_bundle)):
            if percorso:
                try:
                    with open(percorso, "w", encoding="utf-8") as f:
                        f.write(testo)
                except OSError as e:
                    raise ErroreDati(f"impossibile scrivere {percorso}: {e}")
    except ErroreDati as e:
        print(f"ERRORE: {e}", file=sys.stderr)
        raise SystemExit(1)

    if args.solo_dati:
        print("Dati del cruscotto: nessuna pagina scritta")
    else:
        print(f"Cruscotto: {args.output}")
    if archiviato:
        print(f"Archiviato: {archiviato[0]}" + (" (sovrascritta la foto dello stesso giorno)" if archiviato[1] else ""))
    for fonte in bundle["fonti"]:
        print(f"  {fonte['tipo']}" if args.anonimo else f"  {fonte['file']} → {fonte['tipo']}")
    for nome, tipo, n in non_finiti:
        print(f"  ⚠️  {tipo if args.anonimo else nome}: {n} {'numero non finito' if n == 1 else 'numeri non finiti'} "
              f"(NaN o infiniti), {'letto' if n == 1 else 'letti'} come n/d")
    for nome, script in ignorati:
        if script == "cruscotto":
            print(f"  ℹ {'un file' if args.anonimo else nome} è un bundle del cruscotto: ignorato; per il confronto si passa "
                  "con --precedente")
        else:
            print(f"  ℹ {script} ignorato: il cruscotto non lo usa" if args.anonimo else
                  f"  ℹ {nome} ({script}) ignorato: il cruscotto non lo usa")
    sezioni = [k for k in ("allocazione", "look_through", "obiettivi", "glide_path", "pensione", "capitale_umano",
                           "protezione", "fiscalita", "ribilanciamento") if bundle[k]]
    print(f"Sezioni: {', '.join(sezioni)}")
    for ind in bundle["indicatori"]:
        nota = f" ({ind['nota']})" if ind["nota"] else ""
        print(f"  {ind['etichetta']}: {_valore(ind, args.anonimo)}{nota}")
    if bundle["confronto"]:
        c, d = bundle["confronto"], bundle["confronto"]["data_precedente"]
        data_it = f"{d[8:]}/{d[5:7]}/{d[:4]}"
        print(f"Confronto con la revisione del {data_it}{'' if args.anonimo else f' ({precedente[0]})'}: "
              f"{len(c['voci'])} grandezze, {len(c['obiettivi'])} obiettivi")
        if tutto_uguale:
            foto = "il file della foto precedente" if args.anonimo else "il file della foto (--precedente revisioni/cruscotto-AAAA-MM-GG.json)"
            print(f"  ⚠️  Tutte le grandezze confrontate sono identiche a quelle della revisione del {data_it}: probabilmente è "
                  f"la foto di questa stessa revisione. Per confrontare con quella prima, indica {foto} o passa --data con "
                  "la data della revisione.")
        if c["versioni_diverse"]:
            print(f"  ⚠️  La revisione precedente viene dalla versione {c['plugin_precedente']} del plugin, ora "
                  f"{bundle['plugin']}: parte delle differenze può venire da dati normativi e metodi aggiornati (vedi CHANGELOG).")
        if c.get("nucleo_cambiato"):
            print(f"  ⚠️  {NUCLEO_NON_CONFRONTATO}")
        if c.get("protezione_cambiata"):
            print(f"  ⚠️  {PROTEZIONE_NON_CONFRONTATA}")
    if args.anonimo:
        a = bundle["anonimo"]
        indice = f"importi come indice (base 100 = {a['base']})" if a["base"] else "nessun importo in euro nella pagina, quindi nessun indice"
        print(f"Versione anonimizzata: {indice}; {a['obiettivi']} obiettivi e {a['broker']} broker rinominati")
    if args.json:
        print(f"Bundle: {args.json}")
    if not args.solo_dati:
        print("Il file resta nella cartella di lavoro. Pubblicarlo come Artifact lo mette su claude.ai: "
              "farlo solo su richiesta esplicita.")
    print("Strumento educativo: non costituisce consulenza finanziaria o fiscale.")


if __name__ == "__main__":
    main()
