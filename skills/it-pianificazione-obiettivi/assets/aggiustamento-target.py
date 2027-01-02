#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
aggiustamento-target.py — quale quota azionaria avrebbero quest'anno gli obiettivi se compensassero lo scarto tra il
capitale umano e quello di un lavoro neutro.

Legge i due JSON già scritti dagli altri script, il calendario di glidepath-obiettivi.py e la lente di
capitale-umano.py, e misura lo scarto in euro di oggi tra il capitale umano di ciascuna persona e quello di un
lavoro neutro (il profilo «privato_stabile» di profili-capitale-umano.csv) dello stesso valore:

    scarto = Σ (s − s_neutro) × HC

HC è il capitale umano della persona e s la sua quota azionaria effettiva, come li calcola la lente. Scarto
positivo: lavoro più azionario del neutro, verso meno azioni nel portafoglio; negativo: il contrario; sotto un
euro vale zero. In un nucleo gli scarti si sommano con il segno.

Lo scarto diventa punti di quota azionaria, uguali per tutti gli obiettivi ammessi:

    punti = min(|scarto| / già accantonato degli ammessi, tetto del verso)

Verso meno azioni sono ammessi gli obiettivi terminanti non essenziali, con un tetto di 20 punti e mai sotto la quota
di atterraggio. Verso più azioni l'aggiustamento si vede solo con AGGIUSTA_IN_AUMENTO=True, ha un tetto di 10 punti e
riguarda i soli obiettivi desiderabili, lontani e non ancora coperti. Ciò che tetti e limiti non lasciano compensare
resta scoperto, e il report lo dice. La sensibilità sposta di ±10 punti la quota azionaria del lavoro, una persona
alla volta: con il tetto raggiunto i punti sembrano stabili, e quelli prima del tetto mostrano che non lo sono.

Non modifica niente: non scrive il pianificatore, l'IPS né i target del ribilanciamento, e il suo JSON non è un
calendario. Vale per l'anno del piano indicato e si rifà a ogni revisione, rigenerando insieme i due JSON.

Uso:
    python glidepath-obiettivi.py pianificatore.xlsx --json glide.json
    python capitale-umano.py --dati persona.json --json cu.json
    python aggiustamento-target.py --from glide.json --from cu.json [--set NOME=VALORE ...] [--json FILE|-]
    (i due --from servono entrambi, in qualunque ordine: ogni file si riconosce dalle sue chiavi. --json - manda
     il solo JSON su stdout, senza report; l'elenco dei --set va allora su stderr)

NON è consulenza di investimento. Lo scarto guarda il tipo di lavoro, non quanto capitale umano resta, e il
profilo neutro è un giudizio dichiarato, non una stima.
"""
import importlib.util
import json
import os
import textwrap

from motore_bootstrap import cli, costanti_sovrascrivibili, errore, euro, numero, pct, scrivi_json

# ── Costanti di scenario (sovrascrivibili con --set) ────────────────────────
ANNO_PIANO = 0                # riga del calendario da leggere: 0 per un piano che parte oggi, 3 per uno di tre anni fa
TETTO_RIDUZIONE = 0.20        # verso meno azioni, massimo spostamento della quota di un obiettivo (0,20 = 20 punti)
AGGIUSTA_IN_AUMENTO = False   # True: mostra anche l'aggiustamento verso più azioni

# ── Fisse: il nome che inizia con «_» fa sì che --set le rifiuti ────────────
_TETTO_AUMENTO = 0.10         # verso più azioni, massimo spostamento: metà del precedente
_ORIZZONTE_MINIMO = 10        # verso più azioni, anni che devono mancare almeno alla scadenza
_PROFILO_NEUTRO = "privato_stabile"   # la sua quota azionaria si legge dal CSV dei profili
_IPOTESI_LENTE = ("R_F", "NU_PENSIONE")   # le costanti che capitale-umano.py scrive nel suo JSON
_TOLLERANZA = 1.0             # euro: sotto, uno scarto vale zero
_MASSIMO = 1e15               # un importo più grande è un errore nei dati, e le somme restano numeri finiti
_SCATTO = 1e-9                # un limite scatta solo se toglie più di così: sotto è arrotondamento
_VARIAZIONE = 0.10            # sensibilità: spostamento della quota azionaria del lavoro, come nella lente
_SCOSTAMENTO = 0.10           # oltre ±10% tra già accantonato e portafoglio della lente esce un avviso
_PRIORITA = ("essenz", "importan", "desider", "discrez")   # le priorità del foglio; con un'altra esce un avviso
_FOGLI = (".xlsx", ".xlsm", ".xls", ".ods")     # a --from va il JSON, non il pianificatore
_LIMITI = ("tetto", "atterraggio", "massimo")   # l'ordine in cui si elencano

_DISCLAIMER = ("Strumento educativo, non è consulenza finanziaria: un calcolo su ipotesi dichiarate, non un'indicazione "
               "di investimento.")
_VALIDITA = "Vale per quest'anno; i target del piano non sono cambiati."

# perché un obiettivo non si tocca, nell'ordine in cui motivo_esclusione controlla
_MOTIVI_ESCLUSIONE = {
    "permanente": "permanente: è una riserva, senza una scadenza",
    "concluso": "già concluso prima dell'anno del piano",
    "scade": "scade nell'anno del piano",
    "essenziale": "essenziale",
    "priorita": "verso più azioni contano solo gli obiettivi desiderabili",
    "orizzonte": f"mancano meno di {_ORIZZONTE_MINIMO} anni, o è già nella finestra di de-risking",
    "atterraggio": "quota già all'atterraggio o sotto",
    "massimo": "già al 100% di azioni",
    "capitale": "nulla di accantonato da spostare",
    "coperto": "già coperto: più rischio non gli serve",
}

_MOTIVI_GATE = {
    "meno_azioni": "Verso meno azioni: lanciare lo script è la richiesta.",
    "aumento_richiesto": "Verso più azioni: richiesto con AGGIUSTA_IN_AUMENTO=True.",
    "aumento_non_richiesto": ("Verso più azioni: chiuso, perché aumentare il rischio è una scelta da chiedere in modo "
                              "esplicito (AGGIUSTA_IN_AUMENTO=True)."),
    "nessuno_scarto": "Nessuno scarto dal lavoro neutro: le quote della pianificazione restano le tue.",
    "nessun_reddito": "Nessun reddito da lavoro futuro: non c'è nulla da compensare.",
}

_CAPITALE_UMANO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "capitale-umano.py")
_SCRIVE_GLIDE = "glidepath-obiettivi.py --json FILE"
_SCRIVE_LENTE = "capitale-umano.py --json FILE"

# le chiavi da cui si riconosce ciascun file
_FIRMA_GLIDE = ("anni", "portafoglio", "finestra", "obiettivi")
_FIRMA_LENTE = ("bilancio", "proiezione")


def _numero(valore):
    """Un numero vero entro _MASSIMO in valore assoluto: fuori anche NaN, infinito e gli interi senza fine."""
    return isinstance(valore, (int, float)) and not isinstance(valore, bool) and abs(valore) <= _MASSIMO


def _troppo_grande(valore):
    """Un numero oltre _MASSIMO, infinito compreso: è un errore di battitura, non un campo che manca."""
    return isinstance(valore, (int, float)) and not isinstance(valore, bool) and abs(valore) > _MASSIMO


def _quota_intera(valore):
    """Una quota tra 0 e 1, con la tolleranza dell'arrotondamento."""
    return _numero(valore) and -_SCATTO <= valore <= 1 + _SCATTO


def _intero(valore):
    return isinstance(valore, int) and not isinstance(valore, bool)


# ── Ingressi ────────────────────────────────────────────────────────────────
def _leggi_json(path):
    if not os.path.exists(path):
        errore(f"--from: file non trovato: {path}")
    try:
        with open(path, encoding="utf-8-sig") as f:      # anche con il BOM
            return json.load(f)
    except OSError as e:
        errore(f"--from: impossibile leggere {path}: {e.strerror}")
    except (ValueError, RecursionError):
        if path.lower().endswith(_FOGLI):
            errore(f"--from: {path} è un foglio di calcolo, non un JSON: prima si lancia {_SCRIVE_GLIDE} sul pianificatore, "
                   "poi si passa a --from il JSON che ha scritto")
        # non valido, annidato senza fine o non UTF-8 (il «>» di PowerShell scrive in UTF-16)
        errore(f"--from: {path} non è un JSON leggibile (vuoto, troncato o non in UTF-8): riscrivilo con l'opzione "
               "--json FILE dello script, senza «>»")


def _rifiuta(path, campo, valore, script, serve=""):
    """L'errore su un campo di un ingresso: se l'importo è fuori scala dice quello, altrimenti che manca o non è valido."""
    if _troppo_grande(valore):
        errore(f"--from: in {path} il valore di {campo} è troppo grande (il limite è {euro(_MASSIMO)}): correggi il dato di "
               f"partenza e rigenera il file con {script}")
    errore(f"--from: in {path} manca o non è valido {campo}{f' ({serve})' if serve else ''}: rigenera il file con {script}")


def _stesso_file(a, b):
    """Vero se i due percorsi portano allo stesso file (collegamenti, percorsi relativi, maiuscole su Windows)."""
    forma = lambda p: os.path.normcase(os.path.realpath(p))
    return forma(a) == forma(b) or (os.path.exists(a) and os.path.exists(b) and os.path.samefile(a, b))


def controlla_destinazione(destinazione, ingressi):
    """--json non può essere uno dei file di --from: la scrittura cancellerebbe l'ingresso."""
    for path in ingressi:
        if destinazione not in (None, "-") and _stesso_file(destinazione, path):
            errore(f"--json: {destinazione} è anche uno dei file di --from e verrebbe sovrascritto: scegli un altro nome")


def _controlla_glide(d, path):
    """I campi del calendario che servono al calcolo; un file che non li ha va rigenerato."""
    def manca(che_cosa, valore=None):
        _rifiuta(path, che_cosa, valore, _SCRIVE_GLIDE)

    def quote(valori):
        return isinstance(valori, list) and len(valori) == len(d["anni"])
    if not isinstance(d.get("dati_esempio"), bool):
        manca("«dati_esempio»")
    if not isinstance(d["anni"], list) or not d["anni"] or not all(_intero(a) for a in d["anni"]):
        manca("«anni»")
    if not quote(d["portafoglio"]) or not all(_numero(q) for q in d["portafoglio"]):
        manca("«portafoglio»")
    for k in ("finestra", "atterraggio"):
        if not _numero(d.get(k)):
            manca(f"«{k}»", d.get(k))
    if not isinstance(d["obiettivi"], list) or not d["obiettivi"]:
        manca("«obiettivi»")
    for i, g in enumerate(d["obiettivi"]):
        dove = f"obiettivi[{i}]"
        if not isinstance(g, dict):
            manca(f"«{dove}»")
        for k, valido in (("nome", lambda v: isinstance(v, str)), ("priorita", lambda v: isinstance(v, str)),
                          ("permanente", lambda v: isinstance(v, bool)), ("orizzonte", _numero), ("gia", _numero),
                          ("quota_azionaria", lambda v: quote(v) and all(q is None or _numero(q) for q in v))):
            if not valido(g.get(k)):
                manca(f"«{dove}.{k}»", g.get(k))
        # senza target («il più possibile») il valore è null, ma la chiave c'è
        if "target_oggi" not in g or not (g["target_oggi"] is None or _numero(g["target_oggi"])):
            manca(f"«{dove}.target_oggi»", g.get("target_oggi"))


def _controlla_lente(d, path):
    """I campi della lente che servono al calcolo; un file che non li ha va rigenerato."""
    def manca(che_cosa, valore=None, serve=""):
        _rifiuta(path, che_cosa, valore, _SCRIVE_LENTE, serve)

    if not isinstance(d.get("dati_esempio"), bool):
        manca("«dati_esempio»")
    bilancio = d["bilancio"] if isinstance(d["bilancio"], dict) else {}
    if not _numero(bilancio.get("F_portafoglio")):
        manca("«bilancio.F_portafoglio»", bilancio.get("F_portafoglio"))
    if not isinstance(d.get("persone"), list) or not d["persone"]:
        manca("«persone»")
    for i, p in enumerate(d["persone"]):
        if not isinstance(p, dict):
            manca(f"«persone[{i}]»")
        for k, valido, serve in (("persona", _intero, ""), ("HC", lambda v: _numero(v) and v >= 0, "serve un importo, zero o più"),
                                 ("s", _quota_intera, "serve una quota tra 0 e 1")):
            if not valido(p.get(k)):
                manca(f"«persone[{i}].{k}»", p.get(k), serve)
        profilo = p.get("profilo_usato")
        if not isinstance(profilo, dict) or not isinstance(profilo.get("nome"), str):
            manca(f"«persone[{i}].profilo_usato.nome»")


def leggi_da(percorsi):
    """I due JSON di --from, riconosciuti dalle chiavi, in qualunque ordine: (glide path, lente del capitale umano).
    Ogni problema è un errore con il rimedio, anche quando uno solo dei due viene dai dati d'esempio."""
    trovati = {}      # tipo → (percorso, dati)
    for path in percorsi:
        d = _leggi_json(path)
        if isinstance(d, dict) and all(k in d for k in _FIRMA_GLIDE):
            tipo, script = "glide", "glidepath-obiettivi.py"
        elif isinstance(d, dict) and all(k in d for k in _FIRMA_LENTE):
            tipo, script = "lente", "capitale-umano.py"
        else:
            errore(f"--from: {path} non è il JSON di glidepath-obiettivi.py né quello di capitale-umano.py")
        if tipo in trovati:
            errore(f"--from: {trovati[tipo][0]} e {path} sono entrambi JSON di {script}: ne serve uno solo")
        trovati[tipo] = (path, d)
    if not trovati:
        errore(f"servono due file, ciascuno con il suo --from: il calendario degli obiettivi (lo scrive {_SCRIVE_GLIDE}) "
               f"e il capitale umano (lo scrive {_SCRIVE_LENTE})")
    if "lente" not in trovati:
        errore(f"manca il JSON del capitale umano: passalo con un secondo --from (lo scrive {_SCRIVE_LENTE})")
    if "glide" not in trovati:
        errore(f"manca il JSON del calendario degli obiettivi: passalo con un secondo --from (lo scrive {_SCRIVE_GLIDE})")
    (path_glide, glide), (path_lente, lente) = trovati["glide"], trovati["lente"]
    _controlla_glide(glide, path_glide)
    _controlla_lente(lente, path_lente)
    if glide["dati_esempio"] != lente["dati_esempio"]:
        # il modello compilato dentro il plugin è confrontato con se stesso, e con lui la copia: va rimesso l'originale
        path, rimedio = ((path_glide, "compila il pianificatore e rilancia glidepath-obiettivi.py. Se l'hai compilato dentro la "
                                      "cartella del plugin, copialo nella cartella di lavoro, ripristina il modello reinstallando "
                                      "il plugin e rilancia glidepath-obiettivi.py sulla copia") if glide["dati_esempio"]
                         else (path_lente, "compila i dati della persona e rilancia capitale-umano.py con --dati"))
        errore(f"{path} viene dai dati d'esempio del plugin e l'altro file no: il risultato mescolerebbe dati veri e "
               f"finti. Per usare i tuoi, {rimedio}")
    return glide, lente


def valida_costanti(glide):
    """I valori di --set: un valore fuori posto è un errore, mai un'interpretazione."""
    ultimo = glide["anni"][-1]
    if not _intero(ANNO_PIANO) or not 0 <= ANNO_PIANO <= ultimo:
        errore(f"ANNO_PIANO = {ANNO_PIANO!r}: serve un numero intero tra 0 e {ultimo}, l'ultimo anno del calendario")
    if not _numero(TETTO_RIDUZIONE) or not 0 <= TETTO_RIDUZIONE <= 1:
        errore(f"TETTO_RIDUZIONE = {TETTO_RIDUZIONE!r}: serve una quota tra 0 e 1 (0.20 = 20 punti)")
    if not isinstance(AGGIUSTA_IN_AUMENTO, bool):
        errore(f"AGGIUSTA_IN_AUMENTO = {AGGIUSTA_IN_AUMENTO!r}: serve True o False")


# ── Scarto dal lavoro neutro ────────────────────────────────────────────────
def _modulo_lente():
    spec = importlib.util.spec_from_file_location("capitale_umano", _CAPITALE_UMANO)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def ipotesi_lente(lente):
    """Le ipotesi con cui capitale-umano.py ha prodotto la lente, dal suo JSON: ({nome: valore}, {nome: default}).
    Il capitale umano, e quindi lo scarto, dipende da queste. Un JSON che non le porta, o non come numeri: (None, {})."""
    costanti = lente.get("costanti")
    if not isinstance(costanti, dict) or not all(_numero(costanti.get(k)) for k in _IPOTESI_LENTE):
        return None, {}
    modulo = _modulo_lente()
    return {k: costanti[k] for k in _IPOTESI_LENTE}, {k: getattr(modulo, k) for k in _IPOTESI_LENTE}


def quota_neutro():
    """La quota azionaria del capitale umano del profilo neutro, dal CSV dei profili con il lettore di capitale-umano.py."""
    modulo = _modulo_lente()
    profili = modulo.carica_profili()
    if _PROFILO_NEUTRO not in profili:
        errore(f"il profilo neutro «{_PROFILO_NEUTRO}» non è in {modulo.PROFILI_CSV}: ripristina il file del plugin")
    return profili[_PROFILO_NEUTRO]["quota_azionaria_hc"]


def scarti_persone(persone, neutro):
    """Per ogni persona della lente lo scarto in euro dal lavoro neutro dello stesso valore, non arrotondato."""
    return [{"persona": p["persona"], "profilo": p["profilo_usato"]["nome"], "HC": p["HC"], "s": p["s"],
             "scarto": (p["s"] - neutro) * p["HC"]} for p in persone]


def scarto_totale(scarti):
    """La somma con il segno degli scarti delle persone; sotto la tolleranza vale zero."""
    totale = sum(p["scarto"] for p in scarti)
    return 0.0 if verso(totale) == "nessuno" else totale


def verso(euro):
    """Dove porterebbe lo scarto: «meno_azioni» se il lavoro è più azionario del neutro, «piu_azioni» se lo è meno."""
    if abs(euro) < _TOLLERANZA:
        return "nessuno"
    return "meno_azioni" if euro > 0 else "piu_azioni"


# ── Ammissione, punti e tetti ───────────────────────────────────────────────
def motivo_esclusione(g, anno, verso, finestra, atterraggio):
    """Perché l'obiettivo `g` del glide path non si tocca in questo verso: un testo di _MOTIVI_ESCLUSIONE, None se è
    ammesso. Verso più azioni le condizioni sono di più."""
    aumento = verso == "piu_azioni"
    quota, residuo = g["quota_azionaria"][anno], g["orizzonte"] - anno
    priorita = g["priorita"].lower()      # riconosciuta come nel Monte Carlo
    if g["permanente"]:
        motivo = "permanente"
    elif quota is None:
        motivo = "concluso"
    elif residuo <= 0:
        motivo = "scade"
    elif "essenz" in priorita:
        motivo = "essenziale"
    elif aumento and not any(k in priorita for k in ("desider", "discrez")):
        motivo = "priorita"
    elif aumento and (residuo < _ORIZZONTE_MINIMO or residuo <= finestra):
        motivo = "orizzonte"
    elif quota <= atterraggio:
        motivo = "atterraggio"
    elif aumento and quota >= 1:
        motivo = "massimo"
    elif g["gia"] <= 0:
        motivo = "capitale"
    elif aumento and g["target_oggi"] is not None and g["gia"] >= g["target_oggi"]:
        motivo = "coperto"
    else:
        return None
    return _MOTIVI_ESCLUSIONE[motivo]


def gate(verso, in_aumento, capitale_umano):
    """Se l'aggiustamento si può mostrare, e perché: chiuso solo verso più azioni senza l'interruttore."""
    if verso == "nessuno":
        motivo = "nessuno_scarto" if capitale_umano > 0 else "nessun_reddito"
    elif verso == "meno_azioni":
        motivo = "meno_azioni"
    else:
        motivo = "aumento_richiesto" if in_aumento else "aumento_non_richiesto"
    return {"aperto": motivo != "aumento_non_richiesto", "motivo": _MOTIVI_GATE[motivo]}


def aggiusta(glide, scarto, anno, tetto_riduzione):
    """Le quote dell'anno del piano che compenserebbero lo scarto, entro i limiti del suo verso, non arrotondate. Il gate
    lo controlla chi chiama. None se lo scarto è nullo o nessun obiettivo è ammesso. La parte che un obiettivo al limite
    non assorbe resta scoperta: non passa agli altri."""
    dove = verso(scarto)
    if dove == "nessuno":
        return None
    motivi = [motivo_esclusione(g, anno, dove, glide["finestra"], glide["atterraggio"]) for g in glide["obiettivi"]]
    capitale = sum(g["gia"] for g, motivo in zip(glide["obiettivi"], motivi) if motivo is None)
    if capitale <= 0:
        return None
    tetto = tetto_riduzione if dove == "meno_azioni" else _TETTO_AUMENTO
    prima = abs(scarto) / capitale
    punti = min(prima, tetto)
    scattati = {"tetto"} if prima - tetto > _SCATTO else set()
    voci = []
    for g, motivo in zip(glide["obiettivi"], motivi):
        quota = nuova = g["quota_azionaria"][anno]
        if motivo is None:
            libera = quota - punti if dove == "meno_azioni" else quota + punti
            nuova = max(glide["atterraggio"], libera) if dove == "meno_azioni" else min(1.0, libera)
            if abs(nuova - libera) > _SCATTO:
                scattati.add("atterraggio" if dove == "meno_azioni" else "massimo")
        differenza = None if quota is None else nuova - quota
        voci.append({"nome": g["nome"], "ammesso": motivo is None, "motivo_esclusione": motivo, "capitale": g["gia"],
                     "quota_originale": quota, "quota_aggiustata": nuova, "differenza": differenza,
                     "euro": g["gia"] * abs(differenza or 0.0)})
    mossi = sum(v["euro"] for v in voci)
    scoperti = abs(scarto) - mossi
    # la quota del portafoglio pesa tutti gli obiettivi non conclusi, anche esclusi; un già accantonato negativo, che il
    # foglio lascia scrivere, non pesa
    attivi = [(max(0.0, v["capitale"]), v) for v in voci if v["quota_originale"] is not None]
    totale = sum(peso for peso, _ in attivi)
    originale, aggiustata = (sum(peso * v[k] for peso, v in attivi) / totale for k in ("quota_originale", "quota_aggiustata"))
    return {
        "punti_prima_del_tetto": prima, "punti": punti, "tetto": tetto,
        "limiti_scattati": [k for k in _LIMITI if k in scattati],
        "capitale_ammesso": capitale, "euro_mossi": mossi, "euro_scoperti": scoperti if scoperti >= _TOLLERANZA else 0.0,
        "voci": voci,
        "quota_complessiva": {"originale": originale, "aggiustata": aggiustata, "calendario": glide["portafoglio"][anno],
                              "differenza": aggiustata - originale},
    }


# ── Sensibilità e avvisi ────────────────────────────────────────────────────
def punti_scarto(glide, scarto, anno, tetto_riduzione, in_aumento):
    """(punti prima del tetto, punti) di uno scarto con le regole del suo verso: 0 se lo scarto è nullo, None se il verso
    è chiuso o nessun obiettivo è ammesso."""
    if verso(scarto) == "nessuno":
        return 0.0, 0.0
    a = aggiusta(glide, scarto, anno, tetto_riduzione) if gate(verso(scarto), in_aumento, 0)["aperto"] else None
    return (a["punti_prima_del_tetto"], a["punti"]) if a else (None, None)


def quota_variata(s, segno):
    """La quota azionaria del lavoro spostata di ±10 punti, ferma a 0 e a 1."""
    return min(1.0, max(0.0, s + segno * _VARIAZIONE))


def nome_variante(segno):
    return f"{numero(segno * _VARIAZIONE * 100, segno=True)} punti"


def sensibilita(glide, lente, neutro, anno, tetto_riduzione, in_aumento):
    """Lo scarto e i punti con la quota azionaria del lavoro spostata di ±10 punti, una persona alla volta, non arrotondati.
    Ogni variante segue le regole del proprio verso. Chi non ha capitale umano non ha righe: la variazione non muove nulla."""
    righe = []
    for i, p in enumerate(lente["persone"]):
        if p["HC"] <= 0:
            continue
        for segno in (1, -1):
            variata = {**p, "s": quota_variata(p["s"], segno)}
            scarto = scarto_totale(scarti_persone([*lente["persone"][:i], variata, *lente["persone"][i + 1:]], neutro))
            prima, punti = punti_scarto(glide, scarto, anno, tetto_riduzione, in_aumento)
            righe.append({"persona": p["persona"], "variante": nome_variante(segno),
                          "scarto": scarto, "verso": verso(scarto), "punti_prima_del_tetto": prima, "punti": punti})
    return righe


def confronto_capitale(glide, lente):
    """(già accantonato di tutti gli obiettivi, portafoglio della lente) se distano più del 10%, altrimenti None."""
    somma, portafoglio = sum(g["gia"] for g in glide["obiettivi"]), lente["bilancio"]["F_portafoglio"]
    return None if (1 - _SCOSTAMENTO) * portafoglio <= somma <= (1 + _SCOSTAMENTO) * portafoglio else (somma, portafoglio)


def effetto_capitale(somma, portafoglio):
    """Che cosa succede ai punti, calcolati su `somma`, quando si applicano a `portafoglio`."""
    if somma < portafoglio:
        return "su un portafoglio più grande spostano più euro di quelli indicati, e possono superare lo scarto"
    return "su un portafoglio più piccolo spostano meno euro di quelli indicati"


def avvisi(glide, lente, anno):
    """I testi su ciò che negli ingressi può non tornare. Non dipendono dal verso né dal gate."""
    nomi = lambda obiettivi: ", ".join(f"«{g['nome']}»" for g in obiettivi)
    testi = []
    corti = [g for g in glide["obiettivi"] if not g["permanente"] and g["orizzonte"] < glide["finestra"]]
    if anno == 0 and corti:
        testi.append(f"Anno del piano 0, orizzonte più corto della finestra di de-risking ({numero(glide['finestra'])} anni): "
                     f"{nomi(corti)}. Nell'anno 0 la quota di partenza è quella piena del profilo; per un piano già in "
                     "corso serve l'anno giusto, per esempio --set ANNO_PIANO=3 se è cominciato tre anni fa, con gli orizzonti "
                     "originali nel pianificatore.")
    distanti = confronto_capitale(glide, lente)
    if distanti:
        somma, portafoglio = distanti
        testi.append(f"Il già accantonato di tutti gli obiettivi è {euro(somma)}, il portafoglio del capitale umano "
                     f"{euro(portafoglio)}: dovrebbero essere gli stessi soldi. Di solito il pianificatore non è aggiornato; può "
                     "anche contenere fondo pensione o TFR, che la lente tiene fuori dal portafoglio. I punti valgono per il "
                     f"capitale scritto nel pianificatore: {effetto_capitale(somma, portafoglio)}. Se il pianificatore non è "
                     "aggiornato, prima si corregge il già accantonato e si rilancia, da glidepath-obiettivi.py.")
    ignote = [g for g in glide["obiettivi"] if not g["permanente"] and not any(k in g["priorita"].lower() for k in _PRIORITA)]
    if ignote:
        testi.append(f"Obiettivi con la priorità vuota o non riconosciuta: {nomi(ignote)}. Così possono essere ammessi solo "
                     "verso meno azioni; le priorità riconosciute sono essenziale, importante, desiderabile e discrezionale.")
    return testi


# ── Uscite ──────────────────────────────────────────────────────────────────
def _in_euro(x):
    """Importo per il JSON, a 2 decimali; la somma con zero toglie il segno a «-0.0»."""
    return round(x, 2) + 0.0


def _in_quota(x):
    """Quota o punti per il JSON: frazione a 4 decimali; None (obiettivo concluso) resta None."""
    return None if x is None else round(x, 4) + 0.0


def _aggiustamento_json(a):
    """Il risultato di aggiusta() arrotondato per il JSON."""
    if a is None:
        return None
    quote = ("quota_originale", "quota_aggiustata", "differenza")
    return {
        **{k: _in_quota(a[k]) for k in ("punti_prima_del_tetto", "punti", "tetto")},
        "limiti_scattati": a["limiti_scattati"],
        **{k: _in_euro(a[k]) for k in ("capitale_ammesso", "euro_mossi", "euro_scoperti")},
        "voci": [{**v, **{k: _in_quota(v[k]) for k in quote}, "capitale": _in_euro(v["capitale"]), "euro": _in_euro(v["euro"])}
                 for v in a["voci"]],
        "quota_complessiva": {k: _in_quota(q) for k, q in a["quota_complessiva"].items()},
    }


def costruisci_json(glide, neutro, scarti, stato_gate, aggiustamento, varianti, testi_avvisi, ipotesi=None):
    totale = scarto_totale(scarti)
    return {
        "dati_esempio": glide["dati_esempio"],      # i due ingressi hanno lo stesso valore: lo pretende leggi_da
        "anno_piano": ANNO_PIANO,
        "lente": ipotesi,                           # le ipotesi della lente, None se il suo JSON non le porta
        "neutro": {"profilo": _PROFILO_NEUTRO, "quota": _in_quota(neutro)},
        "scarto": {"euro": _in_euro(totale), "verso": verso(totale),
                   "persone": [{**p, "HC": _in_euro(p["HC"]), "s": _in_quota(p["s"]), "scarto": _in_euro(p["scarto"])}
                               for p in scarti]},
        "gate": stato_gate,
        "aggiustamento": _aggiustamento_json(aggiustamento),
        "sensibilita": [{**r, "scarto": _in_euro(r["scarto"]),
                         **{k: _in_quota(r[k]) for k in ("punti_prima_del_tetto", "punti")}} for r in varianti],
        "avvisi": testi_avvisi,
        "validita": _VALIDITA,
        "disclaimer": _DISCLAIMER,
    }


def stampa_testata(esempio):
    print("=" * 74)
    print("AGGIUSTAMENTO DEI TARGET — il capitale umano contro un lavoro neutro")
    print("=" * 74)
    print(_DISCLAIMER)
    print(_VALIDITA)
    if esempio:
        print("(dati d'esempio del plugin: non sono i tuoi)")


def _pct_ipotesi(valore):
    """Un tasso con una o due cifre decimali: 1,0% e 0,75%."""
    return pct(valore, 2 if abs(round(valore * 100, 2) - round(valore * 100, 1)) > 1e-9 else 1)


def stampa_scarto(scarti, neutro, ipotesi=None, default=None):
    lettura = {"meno_azioni": "più azionario del neutro, verso meno azioni nel portafoglio",
               "piu_azioni": "più obbligazionario del neutro, verso più azioni nel portafoglio",
               "nessuno": "nessuno scarto dal neutro"}
    print(f"\nSCARTO DAL LAVORO NEUTRO ({_PROFILO_NEUTRO}, quota azionaria {pct(neutro)}), euro di oggi")
    if ipotesi:
        voci = [f"{k} {_pct_ipotesi(v)}" + ("" if v == default[k] else f" (diverso dal default {_pct_ipotesi(default[k])})")
                for k, v in ipotesi.items()]
        print(f"  Ipotesi della lente (dal JSON di capitale-umano.py): {', '.join(voci)}")
    for p in scarti:
        print(f"  persona {p['persona']}, {p['profilo']}: capitale umano {euro(p['HC'])}, quota azionaria {pct(p['s'])}, "
              f"scarto {euro(p['scarto'])}")
    totale = scarto_totale(scarti)
    print(f"  Totale: {euro(totale)} ({lettura[verso(totale)]})")


def _punti(differenza):
    """Una differenza tra quote in punti, con il segno; zero resta senza segno."""
    testo = numero(differenza * 100, 1, segno=True)
    return testo if testo.strip("+-0,") else "0,0"


def stampa_gate(stato_gate, totale):
    print(f"\nVERSO\n  {stato_gate['motivo']}")
    if not stato_gate["aperto"]:
        print(f"  Il lavoro è più obbligazionario del neutro di {euro(abs(totale))}. L'opzione mostrerebbe una quota azionaria più "
              f"alta,\n  entro un tetto, per i soli obiettivi desiderabili, non coperti e con almeno {_ORIZZONTE_MINIMO} anni davanti.\n"
              "  Per vederla: --set AGGIUSTA_IN_AUMENTO=True")
    elif AGGIUSTA_IN_AUMENTO and verso(totale) != "piu_azioni":
        print("  AGGIUSTA_IN_AUMENTO=True qui non ha effetto: lo scarto non va verso più azioni.")


def stampa_esclusi(glide, totale):
    """Senza nessun obiettivo ammesso: nessuna quota, solo i motivi."""
    print(f"\nOBIETTIVI, anno del piano {ANNO_PIANO}: nessuno ammesso, nessuna quota da aggiustare")
    for g in glide["obiettivi"]:
        motivo = motivo_esclusione(g, ANNO_PIANO, verso(totale), glide["finestra"], glide["atterraggio"])
        print(f"  {g['nome']}: escluso, {motivo}")


def stampa_aggiustamento(a, totale, atterraggio):
    quota = lambda q: "concluso" if q is None else pct(q)
    largo = max(len("Portafoglio"), *(len(v["nome"]) for v in a["voci"]))
    riga = lambda nome, prima, dopo, punti, mossi: print(f"  {nome:<{largo}}  {prima:>16}  {dopo:>20}  {punti:>18}  {mossi:>11}")
    print(f"\nOBIETTIVI, anno del piano {ANNO_PIANO} (euro mossi: sul già accantonato)")
    riga("", "target del piano", "con l'aggiustamento", "punti da applicare", "euro mossi")
    for v in a["voci"]:
        if v["ammesso"]:
            riga(v["nome"], quota(v["quota_originale"]), quota(v["quota_aggiustata"]), _punti(v["differenza"]), euro(v["euro"]))
        else:
            print(f"  {v['nome']:<{largo}}  {quota(v['quota_originale']):>16}  escluso, {v['motivo_esclusione']}")
    q = a["quota_complessiva"]
    riga("Portafoglio", pct(q["originale"]), pct(q["aggiustata"]), _punti(q["differenza"]), euro(a["euro_mossi"]))
    print(f"  Target del calendario per l'anno {ANNO_PIANO}: {pct(q['calendario'])}; con la differenza di "
          f"{_punti(q['differenza'])} punti diventa {pct(min(1.0, max(0.0, q['calendario'] + q['differenza'])))}.")
    print("  Percentuali e punti sono arrotondati: una sottrazione a mano può differire di 0,1.")

    print(f"\nPUNTI E LIMITI\n  {euro(abs(totale))} di scarto su {euro(a['capitale_ammesso'])} ammessi: "
          f"{numero(a['punti_prima_del_tetto'] * 100, 1)} punti per obiettivo ammesso; dopo il tetto di {numero(a['tetto'] * 100, 1)}: "
          f"{numero(a['punti'] * 100, 1)}.")
    frasi = {"tetto": "a decidere i punti è il tetto, non lo scarto",
             "atterraggio": f"almeno un obiettivo è fermo alla quota di atterraggio ({pct(atterraggio)})",
             "massimo": "almeno un obiettivo è fermo al 100% di azioni"}
    for limite in a["limiti_scattati"]:
        print(f"  Limite scattato: {frasi[limite]}.")
    if not a["limiti_scattati"]:
        print("  Nessun limite scattato.")
    print(f"  Scarto che resta scoperto: {euro(a['euro_scoperti'])}.")


def _paragrafo(testo, inizio="  ", seguito="  "):
    """Testo lungo mandato a capo; i trattini non spezzano le parole."""
    print(textwrap.fill(testo, width=112, initial_indent=inizio, subsequent_indent=seguito, break_on_hyphens=False,
                        break_long_words=False))


def stampa_avvisi(testi):
    print("\nAVVISI")
    for testo in testi:
        _paragrafo(testo, "  - ", "    ")


def stampa_sensibilita(varianti, scarti, base):
    """La tabella con il caso base in testa; una frase se una variante cambia verso, annulla lo scarto o si ferma prima
    dei 10 punti."""
    totale = scarto_totale(scarti)
    nomi = {"meno_azioni": "meno azioni", "piu_azioni": "più azioni", "nessuno": "nessuno"}

    def riga(nome, scarto, prima, punti):
        if prima is None:
            chiuso = not gate(verso(scarto), AGGIUSTA_IN_AUMENTO, 0)["aperto"]
            coda = "verso chiuso, punti non mostrati" if chiuso else "nessun ammesso"
        else:
            coda = f"{numero(prima * 100, 1):>21}  {numero(punti * 100, 1):>20}"
        print(f"  {nome:<22}  {euro(scarto):>11}  {nomi[verso(scarto)]:<11}  {coda}")
    print("\nSENSIBILITÀ: la quota azionaria del lavoro spostata di 10 punti, una persona alla volta")
    print("  Le due colonne dei punti sono l'aggiustamento per obiettivo ammesso, non la quota del lavoro.")
    print(f"  {'':<22}  {'scarto':>11}  {'verso':<11}  {'punti prima del tetto':>21}  {'punti dopo il tetto':>20}")
    riga("caso base", totale, *base)
    for r in varianti:
        riga(f"persona {r['persona']}, {r['variante']}", r["scarto"], r["punti_prima_del_tetto"], r["punti"])
    for p in scarti:
        for segno in (1, -1):
            s = quota_variata(p["s"], segno)
            if p["HC"] > 0 and abs(s - p["s"]) < _VARIAZIONE - _SCATTO:
                _paragrafo(f"Persona {p['persona']}, {nome_variante(segno)}: la quota azionaria del lavoro è {pct(p['s'])} e si "
                           f"ferma a {pct(s, 0)}, quindi si sposta solo di {numero(abs(s - p['s']) * 100, 1)} punti.")
    for r in varianti:
        chi = f"Con la persona {r['persona']} a {r['variante']} lo scarto"
        if r["verso"] == verso(totale):
            continue
        if r["verso"] == "nessuno":
            _paragrafo(f"{chi} va a zero: è grande quanto l'incertezza dichiarata sulla quota del lavoro.")
        elif verso(totale) == "nessuno":
            _paragrafo(f"{chi} non è più zero: verso {nomi[r['verso']]}.")
        else:
            _paragrafo(f"{chi} cambia verso: {nomi[r['verso']]} invece di {nomi[verso(totale)]}.")


def _quote_in_corso(q):
    """Dopo l'anno 0, che cosa sono le due percentuali della riga «Portafoglio» rispetto al target del calendario. Il
    confronto è tra le cifre stampate: due quote uguali a schermo non si dicono diverse."""
    originale, aggiustata, calendario = (pct(q[k]) for k in ("originale", "aggiustata", "calendario"))
    if originale == calendario:
        seguito = "la prima coincide con il target del calendario, la seconda non si ricopia lo stesso."
    elif aggiustata == calendario:
        seguito = (f"la prima non è il target del calendario, che è {calendario}; la seconda ha la stessa cifra, ma è già "
                   "aggiustata e non si ricopia.")
    else:
        seguito = f"nessuna delle due è il target del calendario, che è {calendario}."
    return (f" Dopo l'anno 0 le percentuali della riga «Portafoglio» ({originale} e {aggiustata}) sono pesate sul già "
            f"accantonato: {seguito}")


def stampa_uso(aggiustamento, totale, distanti):
    """Che cosa si ricopia, che cosa non si somma, che cosa costa, quando si rifà. `distanti`: da confronto_capitale."""
    print("\nCOME USARLO")
    rifarlo = ("Alla prossima revisione si rifà, rigenerando insieme i due JSON (glidepath-obiettivi.py e capitale-umano.py) "
               "dopo avere aggiornato già accantonato, dati della persona e ANNO_PIANO; gli orizzonti del pianificatore restano "
               "quelli originali, altrimenti gli anni passati si conterebbero due volte.")
    if not aggiustamento:
        _paragrafo("Nessuna differenza da applicare: valgono i target del piano.")
        _paragrafo(rifarlo)
        return
    aumento, q = verso(totale) == "piu_azioni", aggiustamento["quota_complessiva"]
    in_corso = _quote_in_corso(q) if ANNO_PIANO else ""
    altro_capitale = (f" Qui però i punti valgono per i {euro(distanti[0])} scritti nel pianificatore, non per i "
                      f"{euro(distanti[1])} del portafoglio: {effetto_capitale(*distanti)}. Se il pianificatore non è aggiornato, "
                      "prima si corregge il già accantonato e si rilancia.") if distanti else ""
    for i, testo in enumerate((
            "Che cosa si ricopia, se si decide di farlo: la differenza in punti. Per tutto il portafoglio sono i punti della "
            f"riga «Portafoglio» ({_punti(q['differenza'])}), applicati al target del calendario che il ribilanciamento usa; i punti "
            "di un obiettivo valgono solo per il capitale di quell'obiettivo. Le altre classi si riproporzionano perché la somma "
            f"resti 100%. Le percentuali «con l'aggiustamento» non si ricopiano.{altro_capitale}{in_corso}",
            "Mai nelle quote dei profili del pianificatore: al lancio successivo lo script partirebbe da una quota già aggiustata "
            "e la aggiusterebbe di nuovo, senza potersene accorgere.",
            "Non si somma alla «OPZIONE» del Monte Carlo: sono due modi di spostare la stessa quota."
            + (" Verso più azioni guarda prima il Monte Carlo: se l'obiettivo è già in linea, più rischio non serve." if aumento else ""),
            ("Che cosa costa: più azioni vuol dire un caso brutto più severo, e la probabilità di riuscita cambia." if aumento else
             "Che cosa costa: meno azioni vuol dire un rendimento atteso più basso, quindi il versamento necessario sale e la "
             "probabilità di riuscita cambia.")
            + " L'effetto si guarda con il Monte Carlo su una copia del pianificatore, fatta solo per la prova. Ogni vendita è un "
              "evento fiscale.",
            rifarlo), 1):
        _paragrafo(testo, f"  {i}. ", "     ")


def main():
    # cli() vede solo le costanti: --set con il nome di una funzione o di un modulo è rifiutato come un refuso, prima di
    # applicare qualsiasi valore
    costanti = {nome: globals()[nome] for nome in costanti_sovrascrivibili(globals())}
    descrizione = " ".join(__doc__.strip().split("\n\n")[0].split("— ", 1)[1].split())
    args = cli(descrizione[0].upper() + descrizione[1:], spazio=costanti, json="stdout",
               argomenti=[(("--from",), {"dest": "da", "action": "append", "default": [], "metavar": "FILE",
                                         "help": "JSON di glidepath-obiettivi.py e di capitale-umano.py (servono entrambi)"})])
    globals().update(costanti)
    controlla_destinazione(args.json, args.da)
    glide, lente = leggi_da(args.da)
    valida_costanti(glide)
    neutro = quota_neutro()
    scarti = scarti_persone(lente["persone"], neutro)
    totale = scarto_totale(scarti)
    stato_gate = gate(verso(totale), AGGIUSTA_IN_AUMENTO, sum(p["HC"] for p in scarti))
    aggiustamento = aggiusta(glide, totale, ANNO_PIANO, TETTO_RIDUZIONE) if stato_gate["aperto"] else None
    varianti = sensibilita(glide, lente, neutro, ANNO_PIANO, TETTO_RIDUZIONE, AGGIUSTA_IN_AUMENTO)
    testi_avvisi = avvisi(glide, lente, ANNO_PIANO)
    ipotesi, default_lente = ipotesi_lente(lente)
    risultati = costruisci_json(glide, neutro, scarti, stato_gate, aggiustamento, varianti, testi_avvisi, ipotesi)
    if args.json == "-":
        print(json.dumps(risultati, ensure_ascii=False, indent=2))
        return

    stampa_testata(risultati["dati_esempio"])
    stampa_scarto(scarti, neutro, ipotesi, default_lente)
    stampa_gate(stato_gate, totale)
    if testi_avvisi:
        stampa_avvisi(testi_avvisi)
    if aggiustamento:
        stampa_aggiustamento(aggiustamento, totale, glide["atterraggio"])
    elif stato_gate["aperto"] and verso(totale) != "nessuno":
        stampa_esclusi(glide, totale)
    if varianti:
        stampa_sensibilita(varianti, scarti, punti_scarto(glide, totale, ANNO_PIANO, TETTO_RIDUZIONE, AGGIUSTA_IN_AUMENTO))
    stampa_uso(aggiustamento, totale, confronto_capitale(glide, lente))
    print(f"\n{_DISCLAIMER}")
    if args.json:
        scrivi_json(args.json, risultati)


if __name__ == "__main__":
    main()
