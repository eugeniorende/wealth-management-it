#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
importa-rendimenti.py — rendimenti azionari non USA dalla Kenneth French Data Library, nel formato di rendimenti-storici.csv.

Legge il file che l'utente scarica dalla libreria (lo zip o il CSV estratto) di uno dei file «3 Factors» regionali:
Developed_ex_US_3_Factors (mondo sviluppato senza gli USA), Europe_3_Factors, Developed_3_Factors. Nessuna rete:
il file lo scarica l'utente. Della sezione «Annual Factors: January-December» usa due colonne:

    azionario = Mkt-RF + RF

Scrive un CSV con le colonne anno,azionario,obbligazionario,inflazione, che gli script con FILE_STORICO leggono,
e stampa in coda i --set pronti.

Natura della serie scritta:
  - azionario: rendimenti nominali in dollari USA, con dividendi, visti da un investitore USA (come la serie di default);
  - obbligazionario e inflazione: USA, presi anno per anno da rendimenti-storici.csv del plugin, perché la libreria
    non ha serie non USA. La serie importata è «azioni della regione scelta, obbligazioni e prezzi USA, tutto in dollari».

Limiti:
  - niente cambio: i rendimenti sono in dollari. Chi ricentra la media (i due Monte Carlo) ne usa solo la forma;
    il decumulo e il ponte, che usano la serie grezza, leggono rendimenti reali in dollari;
  - la serie è molto più corta di quella di default (dal 1991 invece che dal 1928): pochi blocchi indipendenti, niente
    anni '30 né anni '70. Non sostituisce la serie di default, la affianca come prova di robustezza;
  - gli anni che la serie del plugin non ha ancora escono, con una riga che lo dice; un anno con -99.99 in testa o in
    coda alla serie esce, in mezzo alla serie è un errore.

Uso:
    python importa-rendimenti.py <file.zip|file.csv> [--out percorso] [--set NOME=VALORE] [--json FILE]
    (senza --out scrive rendimenti-<nome del file di French>.csv nella cartella corrente; con --json - su stdout va solo il JSON)
"""

import datetime
import io
import json
import math
import os
import re
import zipfile
import zlib

from motore_bootstrap import _righe_storico, cli, errore, scrivi_json, verifica_destinazione

ANNI_MINIMI = 20                       # sotto questa lunghezza la serie non si scrive
MANCANTE = -99.99                      # dato mancante nei file di French
FILE_PLUGIN = "rendimenti-storici.csv"  # da qui obbligazionario e inflazione, anno per anno

COLONNE_FRENCH = ["", "Mkt-RF", "SMB", "HML", "RF"]
_ALTERATO = ("il file è probabilmente stato modificato o risalvato (per esempio da un foglio di calcolo): "
             "serve quello originale scaricato dalla libreria")
_QUI = os.path.dirname(os.path.abspath(__file__))
# le due copie della serie del plugin, su cui --out e --json non possono scrivere
_SERIE_PLUGIN = (os.path.join(_QUI, "rendimenti-storici.csv"),
                 os.path.join(_QUI, "..", "..", "it-pianificazione", "assets", "rendimenti-storici.csv"))


def leggi_file(path):
    """(nome del CSV di French, righe senza spazi ai lati) dal CSV o dallo zip che lo contiene."""
    if not os.path.isfile(path):
        errore(f"file non trovato: {path}")
    nome = os.path.basename(path)
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                membri = [m for m in z.namelist() if m.lower().endswith(".csv")]
                if len(membri) != 1:
                    errore(f"lo zip {nome} deve contenere un solo file .csv (ne ha {len(membri)})")
                grezzo, nome = z.read(membri[0]), re.split(r"[/\\]", membri[0])[-1]
        elif nome.lower().endswith(".zip"):
            errore(f"{nome} non è un file zip leggibile: scaricalo di nuovo dalla libreria")
        else:
            with open(path, "rb") as f:
                grezzo = f.read()
    except (OSError, RuntimeError, NotImplementedError, zipfile.BadZipFile, zlib.error) as e:
        errore(f"impossibile leggere lo zip o il CSV {path} ({type(e).__name__}: {e})")
    nome = "".join(c if c.isprintable() else "_" for c in nome)   # finisce nei commenti del file scritto
    testo = grezzo.decode("utf-8-sig", errors="replace")
    return nome, [r.strip() for r in io.StringIO(testo, newline=None)]


def sezione_annuale(righe):
    """[(anno, azionario in %)] dalla sezione annuale; None al posto del valore se Mkt-RF o RF mancano."""
    inizio = next((i for i, r in enumerate(righe) if "Annual Factors" in r), None)
    if inizio is None:
        errore("manca la sezione «Annual Factors: January-December»: serve uno dei file «3 Factors» regionali "
               "della libreria di French (non quello giornaliero)")
    dati = righe[inizio + 1:]
    while dati and not dati[0]:
        del dati[0]
    intestazione = [c.strip() for c in dati[0].split(",")] if dati else []
    if intestazione != COLONNE_FRENCH:
        errore(f"la sezione annuale non ha le colonne attese Mkt-RF,SMB,HML,RF (trovato: {','.join(intestazione)!r}); "
               f"{_ALTERATO}, oppure non è un file «3 Factors»")
    anni = []
    for j, riga in enumerate(dati[1:], 1):
        if not re.match(r"\d{4}", riga):
            # la sezione finisce qui: se dopo ci sono altri anni, la riga l'ha spezzata e la serie sarebbe troncata
            oltre = next((r for r in dati[j + 1:] if re.match(r"\d{4}", r)), None)
            if oltre is not None:
                errore(f"la sezione annuale si interrompe alla riga {len(righe) - len(dati) + j + 1} ({riga!r}), ma "
                       f"dopo ci sono altre righe di dati (la prima: {oltre!r}): {_ALTERATO}")
            break
        celle = [c.strip() for c in riga.split(",")]
        if len(celle) != len(COLONNE_FRENCH) or not re.fullmatch(r"\d{4}", celle[0]):
            errore(f"riga annuale non riconosciuta: {riga!r}; {_ALTERATO}")
        valori = []
        for colonna in (1, 4):   # Mkt-RF e RF
            try:
                x = float(celle[colonna])
            except ValueError:
                x = math.nan
            if not math.isfinite(x):
                errore(f"{COLONNE_FRENCH[colonna]} del {celle[0]} non è un numero: {celle[colonna]!r}")
            valori.append(x)
        anni.append((int(celle[0]), None if min(valori) <= MANCANTE else round(sum(valori), 2)))
    if not anni:
        errore("la sezione annuale non ha righe di dati")
    return anni


def componi(anni):
    """Allinea la serie di French a quella del plugin: ([(anno, azionario, obbligazionario, inflazione)], esclusi)."""
    try:
        plugin = {int(p[0]): (p[2].strip(), p[3].strip()) for p in _righe_storico(FILE_PLUGIN)}
    except (OSError, ValueError, IndexError) as e:
        errore(f"la serie del plugin {FILE_PLUGIN} non si legge con quattro colonne ({type(e).__name__}: {e})")
    esclusi = [(a, "la serie del plugin non ha ancora obbligazionario e inflazione di questo anno")
               for a, _ in anni if a not in plugin]
    serie = [(a, az) for a, az in anni if a in plugin]
    mancante = f"{MANCANTE} (dato mancante) in testa o in coda alla serie"
    while serie and serie[0][1] is None:
        esclusi.append((serie.pop(0)[0], mancante))
    while serie and serie[-1][1] is None:
        esclusi.append((serie.pop()[0], mancante))
    for i, (anno, az) in enumerate(serie):
        if az is None:
            errore(f"{MANCANTE} nel {anno}, in mezzo alla serie: un buco spezzerebbe i blocchi del bootstrap")
        if i and anno != serie[i - 1][0] + 1:
            prima = serie[i - 1][0]
            errore(f"anni non consecutivi nella sezione annuale: dopo il {prima} viene il {anno}, "
                   f"atteso il {prima + 1}")
    if len(serie) < ANNI_MINIMI:
        errore(f"la serie ha {len(serie)} anni utili: ne servono almeno {ANNI_MINIMI}")
    return [(a, az, *plugin[a]) for a, az in serie], sorted(esclusi)


def stesso_file(a, b):
    """Vero se i due percorsi portano allo stesso file (collegamenti, percorsi relativi, maiuscole su Windows)."""
    def forma(p):
        return os.path.normcase(os.path.realpath(p))
    return forma(a) == forma(b) or (os.path.exists(a) and os.path.exists(b) and os.path.samefile(a, b))


def scrivi_serie(path, serie, origine):
    primo, ultimo = serie[0][0], serie[-1][0]
    testa = [
        "# Rendimenti annuali NOMINALI in dollari USA, di un investitore USA: nessuna componente di cambio. Valori in %.",
        f"# Fonte dell'azionario: Kenneth French Data Library, file {origine}, sezione «Annual Factors».",
        f"# Importato il {datetime.date.today():%d/%m/%Y} con importa-rendimenti.py. Anni: {primo}-{ultimo} "
        f"({len(serie)} anni).",
        "# azionario = Mkt-RF + RF (con dividendi), della regione del file di French.",
        f"# obbligazionario e inflazione: USA, dalla serie del plugin ({FILE_PLUGIN}), anno per anno.",
        "anno,azionario,obbligazionario,inflazione",
    ]
    righe = [f"{anno},{format(az, '.2f')},{ob},{infl}" for anno, az, ob, infl in serie]
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(testa + righe) + "\n")
    except OSError as e:
        errore(f"impossibile scrivere {path}: {e.strerror}")


def riga_set(path, *prima):
    """La riga «--set …» pronta; tra virgolette il percorso che la console spezzerebbe (spazi, «\\»)."""
    valore = f"FILE_STORICO={path}"
    if re.search(r"[^\w./:=-]", valore):
        valore = f'"{valore}"'
    return " ".join([f"--set {v}" for v in (*prima, valore)])


def main():
    args = cli("Importa i rendimenti azionari non USA dalla Kenneth French Data Library (file «3 Factors»).", globals(),
               argomenti=((("file",), {"help": "zip o CSV scaricato dalla libreria di French"}),
                          (("--out",), {"help": "CSV da scrivere (default: rendimenti-<nome del file>.csv qui)"})),
               json="stdout")
    nome, righe = leggi_file(args.file)
    serie, esclusi = componi(sezione_annuale(righe))
    out = os.path.abspath(args.out or f"rendimenti-{os.path.splitext(nome)[0]}.csv")
    if any(stesso_file(out, s) for s in _SERIE_PLUGIN):
        errore(f"--out punta alla serie del plugin ({out}): scegli un altro percorso, nella tua cartella di lavoro")
    if stesso_file(out, args.file):
        errore(f"--out punta al file da importare ({out}), che andrebbe perso: scegli un altro percorso")
    if args.out == "-":
        errore("--out «-»: la serie va in un file, che gli script leggono; su stdout va solo il JSON, con --json -")
    verifica_destinazione(out, "--out")
    if args.json and args.json != "-":   # prima di scrivere: --json arriva per ultimo, coprirebbe il file o fallirebbe
        verifica_destinazione(args.json, "--json")
        for altro, cosa in ((args.file, "al file da importare"), (out, "allo stesso file di --out, la serie"),
                            *((s, "alla serie del plugin") for s in _SERIE_PLUGIN)):
            if stesso_file(args.json, altro):
                errore(f"--json punta {cosa} ({args.json}), che andrebbe perso: scegli un altro percorso")
    scrivi_serie(out, serie, nome)
    out = os.path.realpath(out)
    primo, ultimo = serie[0][0], serie[-1][0]
    risultato = {"file_origine": os.path.basename(args.file), "out": out, "anni": len(serie), "primo": primo,
                 "ultimo": ultimo, "anni_esclusi": [{"anno": a, "motivo": m} for a, m in esclusi]}
    if args.json == "-":                 # su stdout solo il JSON
        print(json.dumps(risultato, ensure_ascii=False, indent=2))
        return
    print(f"Serie scritta in {out}")
    print(f"  {len(serie)} anni ({primo}-{ultimo}) da {nome}")
    print("  azionario = Mkt-RF + RF, in dollari; obbligazionario e inflazione: USA, dalla serie del plugin")
    for anno, motivo in esclusi:
        print(f"  Escluso il {anno}: {motivo}.")
    print("Serie più corta di quella di default: usala come prova di robustezza, la volatilità e le code cambiano.")
    if args.json:
        scrivi_json(args.json, risultato)
    print("Questo strumento è educativo e non costituisce consulenza finanziaria.")
    print("\nPer usarla: la prima riga per decumulo, ponte e Monte Carlo pensione; la seconda per "
          "montecarlo-obiettivi.py, che di default non legge la serie.")
    print(riga_set(out))
    print(riga_set(out, "MODELLO=bootstrap"))


if __name__ == "__main__":
    main()
