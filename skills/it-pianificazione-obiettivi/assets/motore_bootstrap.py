#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
motore_bootstrap.py — motore comune dei Monte Carlo del plugin (block bootstrap).

⚠ COPIA SINCRONIZZATA: questo file esiste identico in
    skills/it-pianificazione/assets/  e  skills/it-pianificazione-obiettivi/assets/
  perché ogni skill resta autosufficiente (script + motore + rendimenti-storici.csv
  si copiano insieme). Se lo modifichi, replica la modifica nell'altra skill:
  tests/run_tests.py verifica l'identità delle due copie e fallisce se divergono.

Contenuto:
  - carica_storico(path_csv): serie annuali NOMINALI in dollari USA (azionario,
    obbligazionario); un percorso relativo si risolve rispetto a questa cartella, non alla cwd
  - carica_inflazione(path_csv) / deflaziona(rendimenti, inflazione): inflazione USA
    storica (CPI-U dicembre su dicembre) e rendimenti reali anno per anno
  - inflazione_serie(path_csv, costante, ripiego): l'inflazione per deflazionare la serie e la sua descrizione
  - e_serie_default(path_csv): se la serie è quella del plugin, anche copiata altrove (contano i dati)
  - serie_propria(path_csv) / righe_serie_propria(info): nome, anni e periodo di una serie diversa da
    quella del plugin, e le righe del report che la dichiarano (None e nessuna riga sulla serie del plugin);
    riga_serie_a_monte(info, che_cosa): lo stesso, quando la serie l'ha letta il Monte Carlo a monte (--from)
  - indici_bootstrap(n_hist, n_sim, anni, blocco): campionamento a blocchi circolari
  - blocchi_bootstrap(port, n_sim, anni, blocco): rendimenti di portafoglio campionati
  - pctl(a, p): percentile come float
  - cli(descrizione, spazio, argomenti, json, da_json): riga di comando comune (--help, argomenti
    dichiarati, --set, --json, --from, codici d'uscita 0/1/2), UTF-8 su stdout; errore(msg, codice)
  - carica_da_json(spazio, path, mappa): le costanti dal JSON scritto a monte da un altro script
    (la catena --json → --from; --set prevale su --from, che prevale sui default)
  - numero / euro / pct: numeri in formato italiano (punto per le migliaia, virgola per i decimali)
  - applica_override(spazio): override '--set NOME=VALORE' delle costanti da riga di comando
  - scrivi_json: i risultati chiave su file JSON (il flag --json lo dà cli()); verifica_destinazione(path, opzione):
    il controllo da fare prima, per gli script che scrivono anche un altro file
  - verifica_intestazioni_obiettivi(ws): guardia sul layout del pianificatore Excel
  - leggi_pianificatore(path): l'unico lettore del pianificatore compilato (parametri, profili,
    obiettivi), con le stesse regole per i quattro script degli obiettivi
  - quota_glide / frazioni_glide / pmt_glide / crescita_glide / leggi_finestra_derisk /
    finestra_nel_foglio / scarti_dal_foglio: il glide path del pianificatore obiettivi, unica
    definizione per foglio, Monte Carlo, glide path e allocatore

Natura della serie (rendimenti-storici.csv): rendimenti NOMINALI in dollari USA di un
investitore USA (S&P 500 con dividendi, T-Bond decennale), senza componente di cambio. Chi
ricentra la media su un rendimento atteso (Monte Carlo obiettivi e pensione) ne usa solo la
forma; chi usa la serie grezza contro spese o target in euro di oggi deve deflazionarla anno
per anno con la colonna inflazione (carica_inflazione + deflaziona), non con un'inflazione
costante che cancellerebbe gli anni '70 (lo fa decumulo-obiettivi.py).

Il campionamento usa np.random (generatore legacy): il seed fissato dagli script
con np.random.seed(...) governa anche il motore. La sequenza di chiamate random è
UNA randint per blocco — invariante da preservare nei refactor (i risultati con seed
devono restare riproducibili).

Nota di perimetro: decumulo-obiettivi.py usa da qui il caricamento e la deflazione della
serie, ma una variante propria del campionamento (Generator con blocchi non circolari);
unificarla cambierebbe i suoi percorsi simulati, quindi resta deliberatamente fuori.
Le funzioni del glide path non usano numeri casuali: non toccano l'invariante sopra.
"""

import argparse
import ast
import math
import os
import sys
import types

import numpy as np


# ── Riga di comando comune ──────────────────────────────────────────────────
# Convenzione dei codici d'uscita di tutti gli script del plugin:
#   0  riuscito
#   1  errore nei dati o nei parametri: file mancante o illeggibile, valori incoerenti,
#      costante --set sconosciuta (il messaggio inizia con «ERRORE:» su stderr)
#   2  riga di comando non riconosciuta: flag ignoto, argomento obbligatorio mancante (argparse)

def configura_stdout():
    """UTF-8 su stdout e stderr qualunque sia la console: su Windows con cp1252 i simboli €, →, ≈
    farebbero crashare la stampa; i caratteri che la console non sa mostrare diventano «?»."""
    for flusso in (sys.stdout, sys.stderr):
        try:
            flusso.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):   # flusso sostituito (test, pipe chiusa): si lascia com'è
            pass


def errore(messaggio, codice=1):
    """Stampa «ERRORE: …» su stderr ed esce con il codice indicato (1 = dati, 2 = riga di comando)."""
    print(f"ERRORE: {messaggio}", file=sys.stderr)
    raise SystemExit(codice)


def costanti_sovrascrivibili(spazio):
    """Le costanti in testa allo script che --set può sovrascrivere: nomi MAIUSCOLI non callable, escluse le
    coordinate del foglio Excel (…_ROW, …_START, …_N) e le tabelle (dict), che non sono parametri di scenario."""
    return [k for k, v in spazio.items()
            if k.isupper() and not k.startswith("_") and not callable(v) and not hasattr(v, "__file__")
            and not k.endswith(("_ROW", "_START", "_N")) and not isinstance(v, dict)]


_MANCA = object()


def carica_da_json(spazio, path, mappa, serie=None):
    """Costanti dal JSON scritto a monte da un altro script con --json (il flag --from).

    `mappa`: {chiave del JSON (anche annidata, «montante_fp.mediana»): COSTANTE, oppure (COSTANTE, trasforma)}.
    Le chiavi assenti dal file si saltano, perché il JSON di uno script a monte non le ha tutte; se nessuna
    chiave attesa è nel file è un errore (rc 1): quasi certamente è il JSON di un altro script. Le costanti
    applicate vengono stampate, come gli override; --set, applicato dopo, prevale.
    `serie`, se dato, è un dizionario che riceve per ogni costante applicata la chiave serie_storica del file (None
    se non c'è): così chi dipende da un Monte Carlo sa se è stato fatto con una serie propria.
    """
    import json as _json
    if not os.path.exists(path):
        errore(f"--from: file non trovato: {path}")
    try:
        with open(path, encoding="utf-8") as f:
            dati = _json.load(f)
    except ValueError as e:
        errore(f"--from: {path} non è un JSON valido ({e})")
    applicati = []
    for chiave, destinazione in mappa.items():
        valore = dati
        for parte in chiave.split("."):
            valore = valore.get(parte, _MANCA) if isinstance(valore, dict) else _MANCA
            if valore is _MANCA:
                break
        if valore is _MANCA:
            continue
        nome, trasforma = destinazione if isinstance(destinazione, tuple) else (destinazione, None)
        if nome not in spazio:
            raise KeyError(f"carica_da_json: {nome} non è una costante dello script")
        spazio[nome] = trasforma(valore) if trasforma else valore
        applicati.append(f"{nome}={spazio[nome]!r}")
        if serie is not None:
            serie[nome] = dati.get("serie_storica")
    if not applicati:
        errore(f"--from: in {path} nessuna delle chiavi attese ({', '.join(mappa)}): è il JSON di un altro script?")
    print(f"[from] {os.path.basename(path)}: " + ", ".join(applicati))
    return applicati


_NO_STDOUT = "--json -: questo script non scrive il JSON su stdout, serve il nome di un file"


def cli(descrizione, spazio=None, argomenti=(), json=False, da_json=None, argv=None, epilogo=None):
    """Riga di comando comune degli script del plugin.

    - `--help` con descrizione, argomenti e, se `spazio` è dato, l'elenco delle costanti sovrascrivibili
    - `argomenti`: sequenza di (nomi, opzioni) passati a ArgumentParser.add_argument, per esempio
      (("excel",), {"nargs": "?", "help": "pianificatore compilato"})
    - `spazio` (di norma globals()): abilita `--set NOME=VALORE`, ripetibile, applicato con applica_override
      (refuso → rc 1); gli override applicati vengono stampati
    - `json=True`: aggiunge `--json FILE`; il percorso è in `.json` (None se assente). `--json -` è un errore, rc 1:
      lo accetta solo chi passa json="stdout", e allora è lo script a stampare il solo JSON su stdout
    - `da_json`: la mappa di carica_da_json; abilita `--from FILE`, ripetibile, letto prima di --set
      (precedenza: --set > --from > default). `.serie_da_json` dà, per ogni costante che viene da --from, la
      serie_storica di quel file (None se non c'è); chi usa numeri di un Monte Carlo la riporta nel suo JSON
    - argomento o flag non riconosciuto → usage su stderr e rc 2 (argparse)
    Ritorna il Namespace di argparse, con `.parser` per segnalare errori d'uso (`args.parser.error(...)`).
    Chiama configura_stdout(), quindi va invocata prima di qualsiasi stampa.
    """
    configura_stdout()
    if spazio is not None and epilogo is None:
        epilogo = ("costanti sovrascrivibili con --set NOME=VALORE (valori Python: 0.02, 10_000, None, "
                   "'bootstrap'):\n  " + ", ".join(costanti_sovrascrivibili(spazio)))
        if da_json:
            epilogo += "\n\nchiavi lette da --from FILE (JSON scritto con --json da un altro script):\n  " + \
                ", ".join(f"{k} → {v[0] if isinstance(v, tuple) else v}" for k, v in da_json.items())
    ap = argparse.ArgumentParser(description=descrizione, epilog=epilogo, allow_abbrev=False,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    for nomi, opzioni in argomenti:
        ap.add_argument(*nomi, **opzioni)
    if da_json:
        ap.add_argument("--from", dest="da", action="append", default=[], metavar="FILE",
                        help="legge le costanti dal JSON di un altro script (ripetibile; --set prevale)")
    if spazio is not None:
        ap.add_argument("--set", action="append", default=[], metavar="NOME=VALORE",
                        help="sovrascrive una costante in testa allo script (ripetibile, vedi in fondo)")
    if json:
        ap.add_argument("--json", metavar="FILE", help="scrive i risultati chiave anche in un file JSON")
    args = ap.parse_args(argv)
    args.parser = ap
    if json and json != "stdout" and args.json == "-":
        errore(_NO_STDOUT)
    args.serie_da_json = {}
    if da_json:
        for percorso in args.da:
            carica_da_json(spazio, percorso, da_json, args.serie_da_json)
    if spazio is not None:
        finti_argv = [ap.prog]
        for espr in args.set:
            finti_argv += ["--set", espr]
            args.serie_da_json.pop(espr.partition("=")[0].strip(), None)   # il valore non viene più da quel file
        # con --json - stdout è il JSON: l'elenco degli override va su stderr
        applica_override(spazio, finti_argv, sys.stderr if json and args.json == "-" else None)
    return args


# ── Formati italiani ────────────────────────────────────────────────────────

def numero(x, decimali=0, segno=False):
    """Numero in formato italiano: punto per le migliaia, virgola per i decimali (1.234,5).
    Con segno=True il «+» compare anche sui positivi."""
    testo = f"{x:{'+' if segno else ''},.{decimali}f}"
    return testo.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def euro(x, decimali=0):
    """Importo in euro in formato italiano, col segno davanti al simbolo: €1.234 oppure -€1.234."""
    testo = numero(abs(x), decimali)
    return f"-€{testo}" if x < 0 and testo.strip("0.,") else f"€{testo}"


def pct(frazione, decimali=1, segno=False):
    """Percentuale in formato italiano da una frazione: pct(0.125) → «12,5%»."""
    return numero(frazione * 100, decimali, segno) + "%"


def percorso_serie(path_csv):
    """Percorso del CSV di una serie: un percorso relativo si risolve rispetto alla cartella del motore, dove stanno
    anche gli script e rendimenti-storici.csv, così gli script funzionano lanciati dalla cartella di lavoro
    dell'utente. Per una serie propria, passare un percorso assoluto. Un valore che non è testo → ERRORE (rc 1)."""
    if not isinstance(path_csv, str):
        raise SystemExit(f"ERRORE: FILE_STORICO={path_csv!r} non è un percorso: serve il percorso assoluto di un file CSV "
                         f"con le colonne anno,azionario,obbligazionario[,inflazione]")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), path_csv)   # un percorso assoluto resta com'è


def _decimale_col_punto(cella):
    try:
        return "." in cella and math.isfinite(float(cella))
    except ValueError:
        return False


def _leggi_serie(path_csv):
    """Righe di dati del CSV (commenti e intestazione esclusi): (numero della riga nel file, testo com'è nel file,
    celle con il punto decimale).

    Il separatore lo dice la prima riga che non è un commento: la virgola (la serie del plugin e quelle di
    importa-rendimenti.py, con il punto decimale) oppure il punto e virgola di un Excel italiano, con la virgola
    decimale (vale anche il punto, se è lo stesso in tutto il file). Convenzioni mescolate → ValueError: indovinare
    darebbe numeri sbagliati in silenzio. Con la virgola come separatore il segno di una virgola anche decimale sono le
    colonne in più, se nessun numero del file ha il punto: «1991,9,45,3» in quattro colonne non si può riconoscere.
    utf-8-sig: il «CSV UTF-8» di Excel comincia con un BOM. errors="replace": il «CSV» semplice di Excel non è UTF-8,
    ma gli accenti stanno solo nei commenti; un carattere illeggibile tra i dati resta una riga non valida.
    """
    with open(percorso_serie(path_csv), encoding="utf-8-sig", errors="replace") as f:
        testo = f.read()
    if "\0" in testo:
        raise ValueError("non è un file di testo (un foglio Excel va prima salvato come CSV)")
    # Excel mette tra virgolette un commento che contiene il separatore
    righe = [(n, r) for n, r in enumerate((riga.strip() for riga in testo.split("\n")), 1)
             if r and not r.lstrip('"').startswith("#")]
    prima = righe[0][1] if righe else ""
    separatore = ";" if ";" in prima else ","
    for n, riga in righe:
        if (";" in riga) != (separatore == ";"):
            raise ValueError(f"il separatore non è lo stesso in tutto il file: la prima riga usa «{separatore}», non così "
                             f"la riga {n}: {riga!r}")
    colonne = len(prima.split(separatore)) if prima.lower().startswith("anno") else 4
    dati = [(n, riga, riga.split(separatore)) for n, riga in righe if not riga.lower().startswith("anno")]
    if separatore == ",":
        if any(_decimale_col_punto(c) for _, _, celle in dati for c in celle):
            return dati
        for n, riga, celle in dati:
            if any(c.strip() for c in celle[colonne:]):
                raise ValueError(f"la riga {n} ha più colonne del previsto: {riga!r}. Se la virgola fa sia da "
                                 f"separatore sia da decimale i numeri non si distinguono: usa il punto decimale, oppure "
                                 f"il punto e virgola come separatore")
        return dati
    dati = [d for d in dati if any(c.strip() for c in d[2])]   # Excel riempie di «;» le righe vuote
    segni = {s for _, _, celle in dati for c in celle[1:4] for s in ",." if s in c}
    if len(segni) > 1:
        raise ValueError("i decimali sono scritti in parte con la virgola e in parte con il punto (o con il punto delle "
                         "migliaia): usa solo la virgola o solo il punto")
    return [(n, riga, celle[:1] + [c.replace(",", ".") for c in celle[1:4]] + celle[4:]) for n, riga, celle in dati]


def _righe_storico(path_csv):
    """Le sole celle di _leggi_serie."""
    return [celle for _, _, celle in _leggi_serie(path_csv)]


def carica_storico(path_csv):
    """Carica la serie annuale (azionario, obbligazionario) dal CSV. Valori in % → frazioni.

    Sono rendimenti NOMINALI in dollari USA (vedi l'intestazione del CSV): per ragionare in
    termini reali usare carica_inflazione + deflaziona.
    """
    righe = _righe_storico(path_csv)
    return (np.array([float(p[1]) / 100.0 for p in righe]),
            np.array([float(p[2]) / 100.0 for p in righe]))


def carica_inflazione(path_csv):
    """Colonna 'inflazione' del CSV (CPI USA dicembre su dicembre), in frazioni; None se la
    serie non la ha (una serie propria può fermarsi a due colonne)."""
    righe = _righe_storico(path_csv)
    if not righe or any(len(p) < 4 or not p[3].strip() for p in righe):
        return None
    return np.array([float(p[3]) / 100.0 for p in righe])


SERIE_DEFAULT = "rendimenti-storici.csv"   # la serie del plugin, il default di FILE_STORICO nei quattro script
SOGLIA_SERIE_CORTA = 50                    # sotto questi anni il report avvisa che la serie è corta


def _numeri_serie(path_csv):
    return [[float(c) if c.strip() else None for c in celle[:4]] for celle in _righe_storico(path_csv)]


def e_serie_default(path_csv):
    """Vero se FILE_STORICO è la serie del plugin: il valore di default, oppure un altro percorso o una copia con gli
    stessi dati (contano i numeri, non i commenti né il separatore). È l'unico punto che lo decide, per tutti gli script.
    Un file che non si legge non è la serie del plugin: l'errore lo dà serie_propria."""
    if path_csv == SERIE_DEFAULT:
        return True
    if not isinstance(path_csv, str):
        return False
    try:
        return _numeri_serie(path_csv) == _numeri_serie(SERIE_DEFAULT)
    except (OSError, ValueError):
        return False


def serie_propria(path_csv):
    """Che serie si sta leggendo, quando FILE_STORICO non è quella del plugin (sulla serie del plugin, anche copiata: None).

    Ritorna {"file": nome senza cartella, "anni", "primo", "ultimo"}: il nome senza cartella perché finisce
    nel report e nel JSON, che si condividono. Controlla ogni riga prima delle simulazioni: file che non si
    legge, senza righe o con valori che non sono numeri → ERRORE (rc 1) invece di un traceback a metà report.
    Gli anni devono essere consecutivi e in ordine: un anno ripetuto, mancante o fuori posto falserebbe i blocchi.
    """
    if e_serie_default(path_csv):
        return None
    try:
        righe = _leggi_serie(path_csv)
    except (OSError, ValueError) as e:   # inesistente, cartella, non testo, separatori mescolati
        raise SystemExit(f"ERRORE: la serie storica {path_csv} non si legge ({getattr(e, 'strerror', None) or e}). "
                         f"FILE_STORICO vuole il percorso assoluto di un CSV anno,azionario,obbligazionario[,inflazione]")
    if not righe:
        raise SystemExit(f"ERRORE: la serie storica {path_csv} non ha righe di dati "
                         f"(anno,azionario,obbligazionario[,inflazione])")
    anni = []
    for n, riga, celle in righe:
        try:
            anni.append(int(celle[0]))
            valori = [float(celle[1]), float(celle[2])] + [float(c) for c in celle[3:4] if c.strip()]
            valida = all(math.isfinite(v) for v in valori)
        except (IndexError, ValueError):
            valida = False
        if not valida:
            raise SystemExit(f"ERRORE: riga non valida nella serie storica {path_csv}, riga {n}: {riga!r} "
                             f"(attesi anno,azionario,obbligazionario[,inflazione], in numeri)")
    for prima, anno in zip(anni, anni[1:]):
        if anno != prima + 1:
            raise SystemExit(f"ERRORE: anni non consecutivi nella serie storica {path_csv}: dopo il {prima} viene il "
                             f"{anno}, atteso il {prima + 1} (una riga per anno, in ordine e senza buchi)")
    return {"file": os.path.basename(path_csv), "anni": len(anni), "primo": min(anni), "ultimo": max(anni)}


def righe_serie_propria(info):
    """Le righe del report per una serie propria: la dichiarazione e, sotto SOGLIA_SERIE_CORTA anni, un avviso.
    Dei decenni con le code peggiori della serie di default l'avviso nomina quelli che il periodo non tocca."""
    righe = [f"Serie storica: {info['file']} ({info['anni']} anni, {info['primo']}-{info['ultimo']}), serie propria"]
    if info["anni"] < SOGLIA_SERIE_CORTA:
        avviso = f"⚠️  Solo {info['anni']} anni: pochi blocchi indipendenti per il bootstrap."
        mancano = [f"gli anni '{d % 100}" for d in (1930, 1970) if info["ultimo"] < d or info["primo"] > d + 9]
        if mancano:
            avviso += (f" Il periodo non contiene {' né '.join(mancano)}: code di norma meno severe di quelle "
                       f"della serie di default.")
        righe.append(avviso)
    return righe


def riga_serie_a_monte(info, che_cosa):
    """La riga del report quando `che_cosa` viene, con --from, da un Monte Carlo fatto con una serie propria."""
    return (f"⚠️  {che_cosa} da un Monte Carlo con una serie storica propria ({info['file']}, {info['anni']} anni, "
            f"{info['primo']}-{info['ultimo']}): prova di robustezza, non un numero del piano.")


def deflaziona(rendimenti, inflazione):
    """Rendimenti reali anno per anno: (1 + nominale) / (1 + inflazione) − 1.
    `inflazione` è un array allineato alla serie (storica) o una costante."""
    return (1.0 + np.asarray(rendimenti)) / (1.0 + np.asarray(inflazione)) - 1.0


def inflazione_serie(path_csv, costante, ripiego):
    """Inflazione con cui deflazionare la serie, per gli script che la usano grezza (decumulo e ponte): `costante` se non
    è None, altrimenti la colonna del CSV, o `ripiego` se la serie non la ha. Ritorna (inflazione, descrizione)."""
    if costante is not None:
        return costante, f"inflazione costante {numero(costante*100, 1)}%"
    storica = carica_inflazione(path_csv)
    if storica is None:
        return ripiego, f"inflazione costante {numero(ripiego*100, 1)}% (la serie non ha la colonna inflazione)"
    if not e_serie_default(path_csv):
        return storica, "inflazione anno per anno della serie (colonna inflazione)"
    return storica, "inflazione USA storica anno per anno (CPI dicembre su dicembre)"


def indici_bootstrap(n_hist, n_sim, anni, blocco):
    """Matrice (n_sim, anni) di INDICI nella serie storica, a blocchi consecutivi circolari.

    Ogni blocco parte da un anno storico casuale e prosegue in sequenza (wrap sul fondo
    della serie): preserva l'autocorrelazione di breve periodo dei rendimenti storici.
    Restituire gli indici (e non i valori) permette di condividere la STESSA estrazione
    di anni tra più serie/obiettivi (shock di mercato comuni, per il rischio congiunto).
    """
    idx = np.empty((n_sim, anni), dtype=int)
    riempiti = 0
    while riempiti < anni:
        L = min(blocco, anni - riempiti)
        start = np.random.randint(0, n_hist, size=n_sim)
        for k in range(L):
            idx[:, riempiti + k] = (start + k) % n_hist
        riempiti += L
    return idx


def blocchi_bootstrap(port, n_sim, anni, blocco):
    """Matrice (n_sim, anni) di RENDIMENTI del portafoglio, campionati a blocchi dalla serie."""
    return port[indici_bootstrap(len(port), n_sim, anni, blocco)]


def pctl(a, p):
    return float(np.percentile(a, p))


def applica_override(spazio, argv=None, flusso=None):
    """Override '--set NOME=VALORE' delle costanti top-level, senza modificare il file.

    Mantiene il pattern "costanti in testa allo script" aggiungendo la via non
    distruttiva e riproducibile:
        python script.py --set N_SIM=2000 --set MODELLO=bootstrap [altri argomenti]
    - NOME deve già esistere nello script (protegge dai refusi), non iniziare con «_» (quelli sono fissi)
      e non essere una funzione, una classe o un modulo
    - VALORE è interpretato con ast.literal_eval (numeri, liste, None, True/False);
      se non interpretabile resta stringa (comodo per MODELLO=bootstrap), ma una
      costante numerica non accetta una stringa (RAL_ATTUALE=abc → ERRORE, rc 1)
    - dagli script si usa tramite cli(), che raccoglie i --set con argparse e li passa
      qui; chiamato da solo legge e RIMUOVE i --set da argv
    Gli override applicati vengono stampati: il run resta documentato e ripetibile. Su stdout, o su `flusso`:
    cli() passa stderr quando stdout è riservato al JSON (`--json -`).
    """
    if argv is None:
        argv = sys.argv
    applicati = []
    i = 1
    while i < len(argv):
        if argv[i] == "--set" and i + 1 < len(argv):
            espr = argv[i + 1]
            del argv[i:i + 2]
        elif argv[i].startswith("--set="):
            espr = argv[i][len("--set="):]
            del argv[i]
        else:
            i += 1
            continue
        nome, sep, val = espr.partition("=")
        nome = nome.strip()
        # una funzione, una classe o un modulo dello script non è una costante: stesso rifiuto di un refuso
        if (not sep or nome.startswith("_") or nome not in spazio
                or callable(spazio[nome]) or isinstance(spazio[nome], types.ModuleType)):
            raise SystemExit(f"ERRORE: --set: costante sconosciuta o malformata '{espr}' "
                             f"(i nomi validi sono le costanti in testa allo script)")
        try:
            nuovo = ast.literal_eval(val)
        except (ValueError, SyntaxError):
            nuovo = val
        vecchio = spazio[nome]
        if isinstance(vecchio, (int, float)) and not isinstance(vecchio, bool) and isinstance(nuovo, str):
            raise SystemExit(f"ERRORE: --set {nome}={val}: non è un numero (il default è {vecchio!r})")
        spazio[nome] = nuovo
        applicati.append(f"{nome}={spazio[nome]!r}")
    if applicati:
        print("[override] " + ", ".join(applicati), file=flusso or sys.stdout)
    return applicati


def e_un_esempio(dati, *percorsi):
    """Vero se `dati` (un oggetto JSON già letto) è uno dei file d'esempio degli script, anche passato per percorso o
    copiato: i suoi importi sono pubblici. Le note libere (chiavi con «_»), a qualunque livello, non contano."""
    import json

    def senza_note(d):
        if isinstance(d, dict):
            return {k: senza_note(v) for k, v in d.items() if not k.startswith("_")}
        return [senza_note(v) for v in d] if isinstance(d, list) else d
    for percorso in percorsi:
        with open(percorso, encoding="utf-8") as f:
            if senza_note(dati) == senza_note(json.load(f)):
                return True
    return False


def verifica_destinazione(path, opzione):
    """Prima di leggere o scrivere qualsiasi cosa: la destinazione è un file in una cartella che esiste ed è
    scrivibile. Così un --json sbagliato non lascia il file di --out già riscritto, né un --out sbagliato il JSON."""
    if os.path.isdir(path):
        errore(f"{opzione} {path}: è una cartella, serve il percorso di un file")
    cartella = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(cartella):
        errore(f"impossibile scrivere {path}: la cartella {cartella} non esiste")
    if not os.access(path if os.path.exists(path) else cartella, os.W_OK):
        errore(f"impossibile scrivere {path}: permesso negato")


def scrivi_json(path, dati):
    """Scrive i risultati chiave su file JSON (UTF-8, leggibile); percorso non scrivibile → ERRORE, rc 1."""
    import json
    if path == "-":
        errore(_NO_STDOUT)
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(dati, f, ensure_ascii=False, indent=2)
    except OSError as e:
        errore(f"impossibile scrivere {path}: {e.strerror}")
    print(f"[json] risultati scritti in {path}")


# Il pianificatore Excel viene letto PER POSIZIONE (colonne A,B,C,D,F,G,N): se le
# colonne vengono spostate, senza guardia gli script leggerebbero dati sbagliati
# in silenzio. Questa mappa fissa le keyword attese nelle intestazioni (riga 4).
INTESTAZIONI_OBIETTIVI = {
    "A": "obiettivo", "B": "target", "C": "orizzonte",
    "D": "profilo", "F": "accantonato", "G": "priorit", "N": "tipo",
}


def verifica_intestazioni_obiettivi(ws, riga=4):
    """Guardia sul layout: errore ESPLICITO invece di dati sbagliati in silenzio."""
    for col, kw in INTESTAZIONI_OBIETTIVI.items():
        val = str(ws[f"{col}{riga}"].value or "").replace("\n", " ").lower()
        if kw not in val:
            raise SystemExit(
                f"Struttura del pianificatore NON riconosciuta: in colonna {col} (riga {riga}) "
                f"attendevo un'intestazione contenente '{kw}', trovato {val!r}. Gli script leggono "
                f"le colonne per posizione: se il layout è stato modificato, ripristinalo.")


# ── Lettore unico del pianificatore ─────────────────────────────────────────
# Layout del pianificatore-obiettivi.xlsx (letto per posizione, con la guardia sulle intestazioni):
#   Parametri!B5 capacità di risparmio mensile, B6 inflazione, A7:B7 finestra di de-risking,
#   A10:D15 profili (nome, rendimento, volatilità, % azionario); Obiettivi, righe 5-14:
#   A nome, B target in euro di oggi, C orizzonte in anni, D profilo, F già accantonato,
#   G priorità, N tipo (terminante / permanente).
RIGA_CAPACITA, RIGA_INFLAZIONE = 5, 6
PROFILI_PRIMA_RIGA, PROFILI_N = 10, 6
OBIETTIVI_PRIMA_RIGA, OBIETTIVI_N = 5, 10


def _numero_cella(valore, dove, cosa):
    """Numero da una cella del pianificatore. Una cella di testo è sempre un errore esplicito, anche
    quando sembra un numero: «40.000», «1.5» e «0.02» non si possono convertire senza indovinare se il
    punto separa le migliaia o i decimali (prima «1.5» diventava 15 anni e «0.02» un 200%)."""
    if valore is None or valore == "":
        return None
    if isinstance(valore, bool) or not isinstance(valore, (int, float)):
        errore(f"{cosa} in {dove} è testo: {valore!r} (riscrivi la cella come numero)")
    return float(valore)


def leggi_pianificatore(path, avvisa=print):
    """Legge il pianificatore compilato e ritorna un dizionario con capacita, inflazione, finestra,
    finestra_nel_foglio, profili e obiettivi: l'unico lettore dei quattro script degli obiettivi, così
    gli errori di compilazione più comuni danno lo stesso esito ovunque.

    - foglio Parametri o Obiettivi mancante, celle numeriche scritte come testo (anche «40.000» o «1.5»),
      profilo che non è nella tabella,
      orizzonte non intero → ERRORE esplicito (rc 1), mai un KeyError o un numero sbagliato in silenzio
    - il profilo si confronta senza maiuscole e spazi, come il CERCA.VERT del foglio: «crescita» → «Crescita»
    - target vuoto → None, cioè «il più possibile»: ogni script decide se usarlo (il glide path e
      l'asset location sì, l'asset location perché il target non gli serve; Monte Carlo e allocatore
      no, e lo dicono)
    - riga con il nome ma senza orizzonte o profilo → scartata con un avviso che dice il motivo
    - due obiettivi con lo stesso nome (maiuscole e spazi a parte) → ERRORE con le due righe
    - priorità e tipo in minuscolo; tipo mancante = terminante; coperto = il già accantonato copre il target
    - un avviso se il file è il modello dentro il plugin: i dati vanno in una copia nella cartella di lavoro
    profili: {nome: {"rendimento", "volatilita", "azionario"}}; obiettivi: lista di dizionari con nome,
    target_oggi, orizzonte, profilo (il nome canonico della tabella), gia, priorita, tipo, permanente, coperto.
    """
    from openpyxl import load_workbook
    if not os.path.exists(path):
        errore(f"file non trovato: {path}")
    if os.path.dirname(os.path.abspath(path)) == os.path.dirname(os.path.abspath(__file__)):
        avvisa("⚠️  Stai leggendo il pianificatore d'esempio dentro il plugin: copia il file nella tua cartella "
               "di lavoro, compilalo lì e passane il percorso allo script.")
    try:
        wb = load_workbook(path, data_only=True)
    except Exception as e:   # zipfile.BadZipFile, InvalidFileException, OSError: non è un xlsx leggibile
        errore(f"{path} non è un pianificatore xlsx leggibile ({type(e).__name__}: {e})")
    for foglio in ("Parametri", "Obiettivi"):
        if foglio not in wb.sheetnames:
            errore(f"foglio «{foglio}» mancante in {os.path.basename(path)} (fogli presenti: "
                   f"{', '.join(wb.sheetnames)}): non è un pianificatore-obiettivi.xlsx")
    par, obj = wb["Parametri"], wb["Obiettivi"]
    verifica_intestazioni_obiettivi(obj)

    profili = {}
    for r in range(PROFILI_PRIMA_RIGA, PROFILI_PRIMA_RIGA + PROFILI_N):
        nome = par.cell(row=r, column=1).value
        if nome is None or str(nome).strip() == "":
            continue
        nome = str(nome).strip()
        rend = _numero_cella(par.cell(row=r, column=2).value, f"Parametri!B{r}", f"rendimento del profilo «{nome}»")
        if rend is None:
            errore(f"profilo «{nome}» senza rendimento in Parametri!B{r}")
        profili[nome] = {
            "rendimento": rend,
            "volatilita": _numero_cella(par.cell(row=r, column=3).value, f"Parametri!C{r}", "volatilità") or 0.0,
            "azionario": _numero_cella(par.cell(row=r, column=4).value, f"Parametri!D{r}", "% azionario") or 0.0,
        }
    if not profili:
        errore(f"nessun profilo in Parametri!A{PROFILI_PRIMA_RIGA}:A{PROFILI_PRIMA_RIGA + PROFILI_N - 1}")
    canonici = {n.casefold(): n for n in profili}

    obiettivi = []
    righe_dei_nomi = {}
    for r in range(OBIETTIVI_PRIMA_RIGA, OBIETTIVI_PRIMA_RIGA + OBIETTIVI_N):
        celle = {col: obj.cell(row=r, column=c).value for col, c in
                 (("nome", 1), ("target", 2), ("orizzonte", 3), ("profilo", 4), ("gia", 6), ("priorita", 7), ("tipo", 14))}
        vuote = all(v is None or str(v).strip() == "" for v in celle.values())
        if vuote:
            continue
        nome = str(celle["nome"] or "").strip()
        if not nome:
            avvisa(f"⚠️  Obiettivi!riga {r}: riga senza nome scartata (compilata solo in parte)")
            continue
        # il nome identifica l'obiettivo negli output (calendari, JSON): due uguali si mescolerebbero
        if nome.casefold() in righe_dei_nomi:
            errore(f"obiettivo «{nome}» ripetuto in Obiettivi!A{r} (già in Obiettivi!A{righe_dei_nomi[nome.casefold()]}): "
                   f"dai a ogni obiettivo un nome diverso")
        righe_dei_nomi[nome.casefold()] = r
        mancanti = [c for c in ("orizzonte", "profilo") if celle[c] is None or str(celle[c]).strip() == ""]
        if mancanti:
            avvisa(f"⚠️  Obiettivi!riga {r}: «{nome}» scartato, manca {' e '.join(mancanti)}")
            continue
        oriz = _numero_cella(celle["orizzonte"], f"Obiettivi!C{r}", f"orizzonte di «{nome}»")
        if oriz is None or oriz <= 0 or not float(oriz).is_integer():
            errore(f"orizzonte di «{nome}» in Obiettivi!C{r} non valido: {celle['orizzonte']!r} "
                   f"(il pianificatore ragiona per anni interi, da 1 in su)")
        profilo = canonici.get(str(celle["profilo"]).strip().casefold())
        if profilo is None:
            errore(f"profilo «{celle['profilo']}» di «{nome}» (Obiettivi!D{r}) non è nella tabella dei profili: "
                   f"{', '.join(profili)}")
        target = _numero_cella(celle["target"], f"Obiettivi!B{r}", f"target di «{nome}»")
        gia = _numero_cella(celle["gia"], f"Obiettivi!F{r}", f"già accantonato di «{nome}»") or 0.0
        tipo = str(celle["tipo"] or "terminante").strip().casefold() or "terminante"
        obiettivi.append({
            "nome": nome, "target_oggi": target, "orizzonte": int(oriz), "profilo": profilo, "gia": gia,
            "priorita": str(celle["priorita"] or "").strip().casefold(), "tipo": tipo,
            "permanente": tipo.startswith("perman"),
            "coperto": target is not None and gia >= target - 1e-6,
        })

    return {
        "capacita": _numero_cella(par.cell(row=RIGA_CAPACITA, column=2).value, f"Parametri!B{RIGA_CAPACITA}",
                                  "capacità di risparmio") or 0.0,
        "inflazione": _numero_cella(par.cell(row=RIGA_INFLAZIONE, column=2).value, f"Parametri!B{RIGA_INFLAZIONE}",
                                    "inflazione") or 0.0,
        "finestra": leggi_finestra_derisk(par),
        "finestra_nel_foglio": finestra_nel_foglio(par),
        "profili": profili,
        "obiettivi": obiettivi,
    }


# ── Glide path del pianificatore obiettivi ──────────────────────────────────
# Un'unica definizione per il foglio Excel (Obiettivi, colonne O, P e I), il Monte Carlo, il
# calendario del glide path e l'allocatore. Gli obiettivi TERMINANTI tengono la quota del
# profilo finché mancano più di `finestra` anni alla scadenza, poi scendono fino alla quota di
# atterraggio. Il calendario è annuale: nell'anno y (da 0) vale la quota a inizio anno, con
# anni residui = anni − y, tenuta per tutto l'anno (it-rebalance riallinea i target una volta
# l'anno). Durante la rampa il secchiello è una miscela del portafoglio del profilo e di quello
# di atterraggio: rendimento atteso e volatilità sono lineari nella frazione trattenuta.

FINESTRA_DERISK_DEFAULT = 7


def quota_glide(anni_residui, quota_partenza, finestra, atterraggio=0.0, curvatura=1.0):
    """Quota azionaria target dato il tempo residuo all'obiettivo."""
    if quota_partenza <= atterraggio:
        return quota_partenza                  # già conservativo: niente da de-riskare
    if anni_residui <= 0:
        return atterraggio
    if anni_residui >= finestra:
        return quota_partenza                  # ancora lontano: tiene la quota piena
    frazione = (anni_residui / finestra) ** curvatura
    return atterraggio + (quota_partenza - atterraggio) * frazione


def frazioni_glide(anni, finestra, curvatura=1.0):
    """Per ogni anno y = 0..anni−1 la frazione trattenuta della distanza tra la quota del profilo
    e l'atterraggio (1 = quota piena, 0 = atterraggio), con finestra effettiva min(finestra, anni)."""
    w = min(finestra, anni)
    return np.array([quota_glide(anni - y, 1.0, w, 0.0, curvatura) for y in range(anni)])


def _fattore_versamenti(r, anni):
    """Valore a fine periodo di un versamento mensile unitario (fine mese) per `anni` anni."""
    if anni <= 0:
        return 0.0
    if r == 0:
        return 12.0 * anni
    return ((1 + r) ** anni - 1) / ((1 + r) ** (1 / 12) - 1)


def pmt_glide(target_nom, gia, rend, rend_atterraggio, anni, finestra, curvatura=1.0):
    """Versamento mensile per arrivare a target_nom lungo il glide path: la formula del foglio
    (Obiettivi!I). Due fasi: gli anni a quota piena al rendimento del profilo, poi gli anni di
    rampa al loro rendimento medio (con rampa lineare, la media tra profilo e atterraggio:
    Obiettivi!P). Con rend_atterraggio = rend (permanenti, profili senza azionario) è la formula
    classica del valore futuro di una rendita.

    Rispetto al calcolo anno per anno sbaglia per difetto, di più quanto più azionario ha il
    profilo e quanto più lunga è la finestra; il caso peggiore è un orizzonte pari alla finestra.
    Con la finestra di 7 anni l'errore resta sotto l'1% con Moderato e arriva all'1,4% con
    Crescita e all'1,8% con Azionario totale; con una finestra di 10 anni arriva al 2,8% con
    Crescita massima e al 3,0% con Azionario totale. È misurato sul versamento senza capitale già
    accantonato: se il già accantonato copre quasi tutto il target l'errore relativo sale, ma su un
    versamento piccolo."""
    f = frazioni_glide(anni, finestra, curvatura)
    m = int(np.sum(f < 1.0))               # anni di rampa
    k = anni - m                           # anni a quota piena
    r2 = (rend_atterraggio + (rend - rend_atterraggio) * float(np.mean(f[k:]))) if m else rend
    crescita_rampa = (1 + r2) ** m
    return ((target_nom - gia * (1 + rend) ** k * crescita_rampa)
            / (_fattore_versamenti(rend, k) * crescita_rampa + _fattore_versamenti(r2, m)))


def crescita_glide(rend, rend_atterraggio, anni, finestra, curvatura=1.0):
    """Fattore di crescita lungo il glide path di un capitale investito oggi: Π(1 + r_y)."""
    f = frazioni_glide(anni, finestra, curvatura)
    return float(np.prod(1 + rend_atterraggio + (rend - rend_atterraggio) * f))


def finestra_nel_foglio(ws_parametri):
    """True se il foglio Parametri porta la finestra di de-risking (A7:B7): i pianificatori dalla
    0.10.0, la cui colonna I sconta il glide path."""
    etichetta = str(ws_parametri["A7"].value or "").lower()
    valore = ws_parametri["B7"].value
    return "finestra" in etichetta and isinstance(valore, (int, float)) and valore >= 0


def leggi_finestra_derisk(ws_parametri, default=FINESTRA_DERISK_DEFAULT):
    """Finestra di de-risking dal foglio Parametri del pianificatore (A7:B7). Un pianificatore
    compilato prima della 0.10.0 non la porta: si usa il default e lo si dice, perché la colonna I
    di quel foglio è a quota fissa, più bassa del versamento col glide path degli script."""
    if finestra_nel_foglio(ws_parametri):
        return int(ws_parametri["B7"].value)
    print(f"⚠️  Pianificatore senza la finestra di de-risking (Parametri!A7:B7), compilato prima della "
          f"0.10.0: uso {default} anni. La sua colonna I è a quota fissa e non sconta il glide path, "
          f"quindi è più bassa dei versamenti calcolati qui. Ricopia gli obiettivi nel "
          f"pianificatore-obiettivi.xlsx aggiornato.")
    return default


def scarti_dal_foglio(finestra, finestra_foglio, atterraggio, quota_minima, curvatura):
    """Dove il glide path di uno script si discosta da quello del foglio (Obiettivi, colonne I, O, P:
    finestra di Parametri!B7, rampa lineare, atterraggio sul profilo a quota azionaria minima).
    finestra_foglio = None se il foglio non la porta. Lista vuota = il versamento dello script è
    quello della colonna I."""
    scarti = []
    if finestra_foglio is None:
        scarti.append("pianificatore precedente alla 0.10.0, colonna I a quota fissa")
    elif finestra != finestra_foglio:
        scarti.append(f"finestra {finestra} anni invece dei {finestra_foglio} di Parametri!B7")
    if abs(atterraggio - quota_minima) > 1e-9:
        scarti.append(f"atterraggio al {atterraggio * 100:.0f}% invece del {quota_minima * 100:.0f}% azionario")
    if curvatura != 1:
        scarti.append(f"curvatura {curvatura} invece della rampa lineare")
    return scarti
