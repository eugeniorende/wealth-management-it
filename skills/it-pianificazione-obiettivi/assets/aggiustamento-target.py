#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
aggiustamento-target.py — di quanto il capitale umano è più o meno azionario di quello di un lavoro neutro.

Legge i due JSON già scritti dagli altri script, il calendario di glidepath-obiettivi.py e la lente di
capitale-umano.py, e misura lo scarto in euro di oggi tra il capitale umano di ciascuna persona e quello di un
lavoro neutro (il profilo «privato_stabile» di profili-capitale-umano.csv) dello stesso valore:

    scarto = Σ (s − s_neutro) × HC

HC è il capitale umano della persona e s la sua quota azionaria effettiva, come li calcola la lente. Scarto
positivo: lavoro più azionario del neutro, verso meno azioni nel portafoglio; negativo: il contrario; sotto un
euro vale zero. In un nucleo gli scarti si sommano con il segno.

Non modifica niente: non scrive il pianificatore, l'IPS né i target del ribilanciamento, e il suo JSON non è un
calendario. Vale per l'anno del piano indicato e si rifà a ogni revisione, rigenerando insieme i due JSON.

Uso:
    python glidepath-obiettivi.py pianificatore.xlsx --json glide.json
    python capitale-umano.py --dati persona.json --json cu.json
    python aggiustamento-target.py --from glide.json --from cu.json [--set NOME=VALORE ...] [--json FILE|-]
    (i due --from servono entrambi, in qualunque ordine: ogni file si riconosce dalle sue chiavi. --json - manda
     il solo JSON su stdout, senza report)

NON è consulenza di investimento. Lo scarto guarda il tipo di lavoro, non quanto capitale umano resta, e il
profilo neutro è un giudizio dichiarato, non una stima.
"""
import importlib.util
import json
import math
import os

from motore_bootstrap import cli, errore, euro, pct, scrivi_json

# ── Costanti di scenario (sovrascrivibili con --set) ────────────────────────
ANNO_PIANO = 0                # riga del calendario da leggere: 0 per un piano che parte oggi, 3 per uno di tre anni fa
TETTO_RIDUZIONE = 0.20        # verso meno azioni, massimo spostamento della quota di un obiettivo (0,20 = 20 punti)
AGGIUSTA_IN_AUMENTO = False   # True: mostra anche l'aggiustamento verso più azioni

# ── Fisse: il nome che inizia con «_» fa sì che --set le rifiuti ────────────
_TETTO_AUMENTO = 0.10         # verso più azioni, massimo spostamento: metà del precedente
_ORIZZONTE_MINIMO = 10        # verso più azioni, anni che devono mancare almeno alla scadenza
_PROFILO_NEUTRO = "privato_stabile"   # la sua quota azionaria si legge dal CSV dei profili
_TOLLERANZA = 1.0             # euro: sotto, uno scarto vale zero

_DISCLAIMER = ("Strumento educativo, non consulenza finanziaria: un calcolo su ipotesi dichiarate, non un'indicazione "
               "di investimento.")
_VALIDITA = "Vale per quest'anno; i target del piano non sono cambiati."

_CAPITALE_UMANO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "capitale-umano.py")
_SCRIVE_GLIDE = "glidepath-obiettivi.py --json FILE"
_SCRIVE_LENTE = "capitale-umano.py --json FILE"

# le chiavi da cui si riconosce ciascun file
_FIRMA_GLIDE = ("anni", "portafoglio", "finestra", "obiettivi")
_FIRMA_LENTE = ("bilancio", "proiezione")


def _numero(valore):
    return isinstance(valore, (int, float)) and not isinstance(valore, bool) and math.isfinite(valore)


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
    except ValueError:      # JSON non valido o testo non UTF-8 (il «>» di PowerShell scrive in UTF-16)
        errore(f"--from: {path} non è un JSON leggibile (vuoto, troncato o non in UTF-8): riscrivilo con l'opzione "
               "--json FILE dello script, senza «>»")


def _controlla_glide(d, path):
    """I campi del calendario che servono al calcolo; un file che non li ha va rigenerato."""
    def manca(che_cosa):
        errore(f"--from: in {path} manca o non è valido {che_cosa}: rigenera il file con {_SCRIVE_GLIDE}")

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
            manca(f"«{k}»")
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
                manca(f"«{dove}.{k}»")
        # senza target («il più possibile») il valore è null, ma la chiave c'è
        if "target_oggi" not in g or not (g["target_oggi"] is None or _numero(g["target_oggi"])):
            manca(f"«{dove}.target_oggi»")


def _controlla_lente(d, path):
    """I campi della lente che servono al calcolo; un file che non li ha va rigenerato."""
    def manca(che_cosa):
        errore(f"--from: in {path} manca o non è valido {che_cosa}: rigenera il file con {_SCRIVE_LENTE}")

    if not isinstance(d.get("dati_esempio"), bool):
        manca("«dati_esempio»")
    if not isinstance(d["bilancio"], dict) or not _numero(d["bilancio"].get("F_portafoglio")):
        manca("«bilancio.F_portafoglio»")
    if not isinstance(d.get("persone"), list) or not d["persone"]:
        manca("«persone»")
    for i, p in enumerate(d["persone"]):
        if not isinstance(p, dict):
            manca(f"«persone[{i}]»")
        for k, valido in (("persona", _intero), ("HC", _numero), ("s", _numero)):
            if not valido(p.get(k)):
                manca(f"«persone[{i}].{k}»")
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
        path, rimedio = ((path_glide, "compila il pianificatore e rilancia glidepath-obiettivi.py") if glide["dati_esempio"]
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
def quota_neutro():
    """La quota azionaria del capitale umano del profilo neutro, dal CSV dei profili con il lettore di capitale-umano.py."""
    spec = importlib.util.spec_from_file_location("capitale_umano", _CAPITALE_UMANO)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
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


# ── Uscite ──────────────────────────────────────────────────────────────────
def _in_euro(x):
    """Importo per il JSON, a 2 decimali; la somma con zero toglie il segno a «-0.0»."""
    return round(x, 2) + 0.0


def _in_quota(x):
    """Quota o punti per il JSON: frazione a 4 decimali."""
    return round(x, 4) + 0.0


def costruisci_json(glide, neutro, scarti):
    totale = scarto_totale(scarti)
    return {
        "dati_esempio": glide["dati_esempio"],      # i due ingressi hanno lo stesso valore: lo pretende leggi_da
        "anno_piano": ANNO_PIANO,
        "neutro": {"profilo": _PROFILO_NEUTRO, "quota": _in_quota(neutro)},
        "scarto": {"euro": _in_euro(totale), "verso": verso(totale),
                   "persone": [{**p, "HC": _in_euro(p["HC"]), "s": _in_quota(p["s"]), "scarto": _in_euro(p["scarto"])}
                               for p in scarti]},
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


def stampa_scarto(scarti, neutro):
    lettura = {"meno_azioni": "più azionario del neutro, verso meno azioni nel portafoglio",
               "piu_azioni": "più obbligazionario del neutro, verso più azioni nel portafoglio",
               "nessuno": "nessuno scarto dal neutro"}
    print(f"\nSCARTO DAL LAVORO NEUTRO ({_PROFILO_NEUTRO}, quota azionaria {pct(neutro)}), euro di oggi")
    for p in scarti:
        print(f"  persona {p['persona']}, {p['profilo']}: capitale umano {euro(p['HC'])}, quota azionaria {pct(p['s'])}, "
              f"scarto {euro(p['scarto'])}")
    totale = scarto_totale(scarti)
    print(f"  Totale: {euro(totale)} ({lettura[verso(totale)]})")


def main():
    args = cli(__doc__.strip().splitlines()[0].split("— ", 1)[1], spazio=globals(), json="stdout",
               argomenti=[(("--from",), {"dest": "da", "action": "append", "default": [], "metavar": "FILE",
                                         "help": "JSON di glidepath-obiettivi.py e di capitale-umano.py (servono entrambi)"})])
    glide, lente = leggi_da(args.da)
    valida_costanti(glide)
    neutro = quota_neutro()
    scarti = scarti_persone(lente["persone"], neutro)
    risultati = costruisci_json(glide, neutro, scarti)
    if args.json == "-":
        print(json.dumps(risultati, ensure_ascii=False, indent=2))
        return

    stampa_testata(risultati["dati_esempio"])
    stampa_scarto(scarti, neutro)
    print(f"\n{_DISCLAIMER}")
    if args.json:
        scrivi_json(args.json, risultati)


if __name__ == "__main__":
    main()
