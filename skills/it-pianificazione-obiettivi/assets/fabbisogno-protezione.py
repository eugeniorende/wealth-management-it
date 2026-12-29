#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fabbisogno-protezione.py — quanto manca a chi dipende da un reddito in caso di morte o di invalidità totale.

Legge il JSON di capitale-umano.py (i flussi annui della lente) e stima, per ciascun reddito del nucleo, il
fabbisogno nei due eventi, anno per anno da oggi (l'evento si suppone all'inizio dell'anno t), in euro di oggi.

Misura principale, il reddito perso (persona i, anno t):

    morte:       F1_m(i,t) = (1 − c_i) × [HC_i(t) + PP_i(t)] − S_i(t) − D_m(i,t)
    invalidità:  F1_v(i,t) =            HC_i(t) + PP_i(t)   − I_i(t) − D_v(i,t) + A_i(t)

HC e PP sono il capitale umano e pensionistico della lente, c la quota del proprio reddito che la persona
consumava per sé, S la pensione ai superstiti, I la pensione di inabilità, D il patrimonio disponibile,
A i costi di assistenza. Il fabbisogno è max(0, F1). La misura di controllo (i bisogni di chi resta: spese,
debiti e spese una tantum al netto di redditi, pensioni e patrimonio) richiede il blocco «bisogni».
Per la morte redditi e pensione persi si contano solo finché qualcuno dipende da quel reddito.

Questa versione legge e valida i dati, stampa il perimetro del nucleo (persone, legame, persone a carico e
anni di dipendenza da ciascun reddito) e, per ogni persona ed evento, il fabbisogno di oggi e il picco della
misura del reddito perso, ancora al lordo delle prestazioni INPS.

Uso:
    python fabbisogno-protezione.py --from cu.json [--from previdenza.json] [--dati protezione.json]
                                    [--set NOME=VALORE ...] [--json FILE]
    (senza --from e senza --dati gira sull'esempio del nucleo di due redditi e lo dichiara; --from legge il
     JSON di capitale-umano.py e, per la persona 1, quello di importa-previdenza.py; precedenza --dati > --from)

ONESTÀ METODOLOGICA
- Stima sul percorso atteso della lente, senza Monte Carlo; invalidità parziale, inabilità temporanea e non
  autosufficienza in età anziana non sono eventi del modello.
- La quota di consumo proprio è una convenzione, non una stima.
- La serie di ciascuna persona finisce prima della sua pensione: quello che accade dopo è fuori dal modello.
- Non è l'ottimizzazione congiunta di copertura e portafoglio di Chen, Ibbotson, Milevsky e Zhu (2006):
  se ne usano le grandezze, non la funzione di utilità.
- Casse professionali, invalidità civile, rendite INAIL e polizze di investimento sono fuori perimetro.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

from motore_bootstrap import cli, errore, euro, scrivi_json

# ── Costanti di scenario (sovrascrivibili con --set) ────────────────────────
QUOTA_CONSUMO_PROPRIO = 0.25        # quota del proprio reddito consumata per sé: convenzione
ETA_AUTONOMIA = 26                  # età a cui un figlio non dipende più dal reddito
QUOTA_PATRIMONIO_DISPONIBILE = 1.0  # quota del portafoglio contata contro il fabbisogno
SOGLIA_FABBISOGNO = None            # None: un anno di reddito netto della persona
ETA_FINE_A_CARICO = 90              # età finale di chi è a carico, se non dichiarata

DISCLAIMER = ("Strumento educativo: non è consulenza finanziaria, assicurativa o fiscale. Il fabbisogno è una stima "
              "su ipotesi dichiarate, non l'indicazione di un capitale da assicurare.")

CARTELLA = os.path.dirname(os.path.abspath(__file__))
ESEMPIO = os.path.join(CARTELLA, "esempio-protezione.json")
ESEMPIO_NUCLEO = os.path.join(CARTELLA, "esempio-capitale-umano-nucleo.json")
RIGENERA = "rigenera il file con capitale-umano.py --json"

# campi del JSON della lente che servono al calcolo
CAMPI_COSTANTI = ("R_F", "NU_PENSIONE")
CAMPI_PERSONA_LENTE = ("eta", "eta_pensione", "eta_fine", "pensione_netta", "netto_annuo", "crescita_reale", "nu",
                       "frazione_lavorata")
CAMPI_FLUSSO = ("HC", "PP", "reddito", "fondo", "tfr")
# chiavi del JSON di importa-previdenza.py, per la persona 1, con il nome che hanno in --dati
DA_PREVIDENZA = {"montante_attuale": "montante_contributivo", "ral_attuale": "ral",
                 "anzianita_contributiva": "anzianita_contributiva"}

LEGAMI = ("coniugi", "conviventi")
TIPI = ("partner", "figlio", "altro")
STUDI = ("scuola", "universita", "nessuno")
GESTIONI = ("fpld", "separata")

NUMERI_PERSONA = ("consumo_proprio", "montante_contributivo", "anzianita_contributiva", "ral", "reddito_imponibile",
                  "reddito_complessivo", "figli_a_carico", "altri_oneri_detraibili", "costi_assistenza_annui")
BOOLEANI_PERSONA = ("contributi_solo_dal_1996", "figlio_con_disabilita")

# le chiavi che lo script legge, per blocco
CHIAVI_DATI = ("legame", "a_carico", "persone", "bisogni", "coperture")
CHIAVI_A_CARICO = ("tipo", "eta", "eta_fine", "studi", "inabile", "fino_a_eta", "reddito_imponibile")
CHIAVI_PERSONA = NUMERI_PERSONA + BOOLEANI_PERSONA + ("gestione",)
CHIAVI_BISOGNI = ("spese_annue", "quota_spese_persona", "debiti", "spese_una_tantum")
CHIAVI_DEBITO = ("residuo", "anni_residui")
CHIAVI_COPERTURA = ("evento", "capitale", "anni_residui", "premio_annuo", "contraente", "assicurato",
                    "stipulata_dal_2025", "pagamento_tracciabile", "tutela_disabilita_grave", "invalidita_minima",
                    "premio_detratto_dal_datore", "quota_premio_rischio")


def _numero(valore):
    return isinstance(valore, (int, float)) and not isinstance(valore, bool) and math.isfinite(valore)


def _non_negativo(nome, valore):
    if not _numero(valore):
        errore(f"{nome} = {valore!r}: serve un numero")
    if valore < 0:
        errore(f"{nome} = {valore}: valore negativo")


def _quota(nome, valore):
    if not _numero(valore) or not 0 <= valore <= 1:
        errore(f"{nome} = {valore!r}: serve una quota tra 0 e 1")


def _leggi_json(path, opzione):
    if not os.path.exists(path):
        errore(f"{opzione}: file non trovato: {path}")
    try:
        with open(path, encoding="utf-8-sig") as f:
            d = json.load(f)
    except ValueError as e:
        errore(f"{opzione}: {path} non è un JSON valido ({e})")
    if not isinstance(d, dict):
        errore(f"{opzione}: {path} deve contenere un oggetto JSON")
    return d


def leggi_capitale_umano(d):
    """Il JSON di capitale-umano.py con i campi che servono qui (costanti, dati per persona, flussi annui per
    persona e portafoglio in ogni anno della proiezione); un file che non li ha va rigenerato."""
    def manca(che_cosa):
        errore(f"--from: nel JSON del capitale umano manca {che_cosa}: {RIGENERA}")

    costanti = d.get("costanti")
    if not isinstance(costanti, dict) or not all(_numero(costanti.get(k)) for k in CAMPI_COSTANTI):
        manca("«costanti» (R_F, NU_PENSIONE)")
    persone = d.get("persone")
    if not isinstance(persone, list) or not 1 <= len(persone) <= 2:
        manca("«persone» (una o due)")
    for i, p in enumerate(persone):
        for k in CAMPI_PERSONA_LENTE:
            if not isinstance(p, dict) or not _numero(p.get(k)):
                manca(f"«persone[{i}].{k}»")
    righe = d.get("proiezione")
    if not isinstance(righe, list) or not righe:
        manca("«proiezione»")
    for t, riga in enumerate(righe):
        if not isinstance(riga, dict) or not _numero(riga.get("portafoglio")):
            manca(f"«proiezione[{t}].portafoglio»")
        flussi = riga.get("persone")
        if not isinstance(flussi, list) or len(flussi) != len(persone) or not all(
                isinstance(x, dict) and all(_numero(x.get(k)) for k in CAMPI_FLUSSO) for x in flussi):
            manca(f"«proiezione[{t}].persone»")
    for i, p in enumerate(persone):
        p["indice"] = i          # la posizione della persona nelle righe della proiezione
    return d


def _oggetti(blocco, nome):
    if not isinstance(blocco, list) or not all(isinstance(x, dict) for x in blocco):
        errore(f"--dati: «{nome}» è una lista di oggetti")
    return blocco


def _valida_a_carico(lista):
    for i, a in enumerate(_oggetti(lista, "a_carico")):
        nome = f"a_carico[{i}]"
        if a.get("tipo") not in TIPI:
            errore(f"{nome}.tipo = {a.get('tipo')!r}: usa uno di {', '.join(TIPI)}")
        if "eta" not in a:
            errore(f"--dati: manca «{nome}.eta»")
        for k in ("eta", "eta_fine", "fino_a_eta", "reddito_imponibile"):
            if k in a:
                _non_negativo(f"{nome}.{k}", a[k])
        if a.get("studi", "nessuno") not in STUDI:
            errore(f"{nome}.studi = {a['studi']!r}: usa uno di {', '.join(STUDI)}")
        if not isinstance(a.get("inabile", False), bool):
            errore(f"{nome}.inabile = {a['inabile']!r}: serve true o false")


def leggi_dati(path):
    """Il JSON di --dati, validato ({} senza file): legame, persone a carico, dati per persona, bisogni e
    coperture. Le regole che dipendono dal numero di persone della lente stanno in `nucleo`."""
    if path is None:
        return {}
    d = _leggi_json(path, "--dati")
    if d.get("legame") is not None and d["legame"] not in LEGAMI:
        errore(f"legame = {d['legame']!r}: usa uno di {', '.join(LEGAMI)}")
    _valida_a_carico(d.get("a_carico", []))
    for i, p in enumerate(_oggetti(d.get("persone", []), "persone")):
        for k in NUMERI_PERSONA:
            if k in p:
                _non_negativo(f"persone[{i}].{k}", p[k])
        if "consumo_proprio" in p:
            _quota(f"persone[{i}].consumo_proprio", p["consumo_proprio"])
        for k in BOOLEANI_PERSONA:
            if not isinstance(p.get(k, False), bool):
                errore(f"persone[{i}].{k} = {p[k]!r}: serve true o false")
        if p.get("gestione", "fpld") not in GESTIONI:
            errore(f"persone[{i}].gestione = {p['gestione']!r}: usa uno di {', '.join(GESTIONI)}")
    if not isinstance(d.get("bisogni", {}), dict):
        errore("--dati: «bisogni» è un oggetto")
    _oggetti(d.get("bisogni", {}).get("debiti", []), "bisogni.debiti")
    _oggetti(d.get("coperture", []), "coperture")
    return d


def chiavi_sconosciute(dati):
    """Le chiavi di --dati che lo script non legge (un refuso vale zero in silenzio); quelle che iniziano con
    «_» sono note libere."""
    bisogni = dati.get("bisogni", {})
    blocchi = [("", dati, CHIAVI_DATI), ("bisogni.", bisogni, CHIAVI_BISOGNI)]
    for nome, lista, note in (("a_carico", dati.get("a_carico", []), CHIAVI_A_CARICO),
                              ("persone", dati.get("persone", []), CHIAVI_PERSONA),
                              ("bisogni.debiti", bisogni.get("debiti", []), CHIAVI_DEBITO),
                              ("coperture", dati.get("coperture", []), CHIAVI_COPERTURA)):
        blocchi += [(f"{nome}[{i}].", x, note) for i, x in enumerate(lista)]
    return [prefisso + k for prefisso, blocco, note in blocchi for k in blocco
            if k not in note and not k.startswith("_")]


def nucleo(cu, dati):
    """Il perimetro del nucleo: le persone della lente (con i loro dati di --dati), il legame, le persone a
    carico con i default, e per ciascuna persona il suo partner: l'altra persona della lente, il «partner» a
    carico o nessuno."""
    lente, extra = cu["persone"], dati.get("persone", [])
    if len(extra) > len(lente):
        errore(f"--dati: «persone» ha {len(extra)} voci, il JSON del capitale umano ne ha {len(lente)}")
    persone = [{**p, **(extra[i] if i < len(extra) else {}), "indice": i} for i, p in enumerate(lente)]
    a_carico = [{"studi": "nessuno", "inabile": False, "fino_a_eta": None, "eta_fine": ETA_FINE_A_CARICO, **a}
                for a in dati.get("a_carico", [])]
    partner = [a for a in a_carico if a["tipo"] == "partner"]
    for a in partner:
        a.setdefault("reddito_imponibile", 0)
    if len(partner) > 1:
        errore("--dati: in «a_carico» c'è più di un partner")
    if partner and len(persone) == 2:
        errore("--dati: con due persone nella lente il partner è l'altra persona: togli il «partner» da «a_carico»")
    legame = dati.get("legame")
    con_partner = bool(partner) or len(persone) == 2
    if con_partner and legame is None:
        errore(f"--dati: manca «legame» ({' o '.join(LEGAMI)}): nel nucleo c'è un partner")
    if legame is not None and not con_partner:
        errore("--dati: «legame» indicato ma nel nucleo non c'è un partner (né una seconda persona nella lente "
               "né un «partner» in «a_carico»)")

    def partner_di(i):
        if len(persone) == 2:
            altra = persone[1 - i]
            return {"eta": altra["eta"], "eta_fine": altra["eta_fine"],
                    "reddito_imponibile": altra.get("reddito_imponibile", 0)}
        if partner:
            return {k: partner[0][k] for k in ("eta", "eta_fine", "reddito_imponibile")}
        return None

    return {"persone": persone, "legame": legame, "a_carico": a_carico,
            "partner_di": {i: partner_di(i) for i in range(len(persone))}}


def orizzonte_morte(i, n):
    """Anni da oggi fino a che qualcuno dipende dal reddito della persona i (il più lungo tra le persone che ne
    dipendono): il partner fino alla sua età finale, un figlio fino a ETA_AUTONOMIA (se inabile fino alla sua
    età finale), un «altro» fino a `fino_a_eta` o alla sua età finale. None se nessuno dipende."""
    anni = []
    partner = n["partner_di"][i]
    if partner:
        anni.append(partner["eta_fine"] - partner["eta"])
    for a in n["a_carico"]:
        if a["tipo"] == "figlio":
            anni.append((a["eta_fine"] if a["inabile"] else ETA_AUTONOMIA) - a["eta"])
        elif a["tipo"] == "altro":
            anni.append((a["eta_fine"] if a["fino_a_eta"] is None else a["fino_a_eta"]) - a["eta"])
    return int(max(max(anni), 0)) if anni else None


def flussi_persona(p, righe):
    """Redditi da lavoro e pensioni della persona per anno da oggi, indice 0 … eta_fine − eta: i redditi dalle
    righe della proiezione (dove mancano valgono zero), la pensione dall'anno dopo il pensionamento."""
    anni = range(int(p["eta_fine"] - p["eta"]) + 1)
    al_pensionamento = int(p["eta_pensione"] - p["eta"])
    lavoro = [righe[k]["persone"][p["indice"]]["reddito"] if k < len(righe) else 0 for k in anni]
    pensioni = [p["pensione_netta"] if k > al_pensionamento else 0 for k in anni]
    return lavoro, pensioni


def valore_da(flussi, t, tasso, fino_a=None):
    """Valore all'inizio dell'anno t dei flussi degli anni successivi (flussi[k] a fine anno k), fino all'anno
    `fino_a` compreso."""
    ultimo = len(flussi) - 1 if fino_a is None else min(len(flussi) - 1, fino_a)
    return sum(flussi[k] / (1 + tasso) ** (k - t) for k in range(t + 1, ultimo + 1))


def patrimonio_disponibile(i, t, cu, quota):
    """Patrimonio all'anno t contro il fabbisogno: la quota del portafoglio del nucleo, più fondo pensione e TFR
    della persona colpita; zero se la proiezione non arriva all'anno t."""
    if t >= len(cu["proiezione"]):
        return 0
    riga = cu["proiezione"][t]
    return quota * riga["portafoglio"] + riga["persone"][i]["fondo"] + riga["persone"][i]["tfr"]


def serie_reddito_perso(i, evento, n, cu, c, prestazioni=None):
    """Il fabbisogno della persona i per `evento` («morte» o «invalidita») all'inizio di ogni anno t prima della
    sua pensione. Per la morte si perdono redditi e pensione finché qualcuno ne dipende, al netto del consumo
    proprio (lista vuota se nessuno dipende); per l'invalidità tutto, più i costi di assistenza.
    `prestazioni(i, evento, t)` è il valore delle prestazioni INPS all'anno t (senza, zero)."""
    p = n["persone"][i]
    morte = evento == "morte"
    orizzonte = orizzonte_morte(i, n) if morte else None
    if morte and not orizzonte:
        return []
    r_f = cu["costanti"]["R_F"]
    lavoro, pensioni = flussi_persona(p, cu["proiezione"])
    assistenza = [0 if morte else p.get("costi_assistenza_annui", 0)] * len(lavoro)
    resta = 1 - p.get("consumo_proprio", c["QUOTA_CONSUMO_PROPRIO"]) if morte else 1
    serie = []
    for t in range(int(p["eta_pensione"] - p["eta"])):
        perso = resta * (valore_da(lavoro, t, r_f + p["nu"], orizzonte)
                         + valore_da(pensioni, t, r_f + cu["costanti"]["NU_PENSIONE"], orizzonte))
        perso += valore_da(assistenza, t, r_f)
        inps = prestazioni(i, evento, t) if prestazioni else 0
        patrimonio = patrimonio_disponibile(i, t, cu, c["QUOTA_PATRIMONIO_DISPONIBILE"])
        segno = perso - inps - patrimonio
        serie.append({"t": t, "eta": int(p["eta"]) + t, "perso": perso, "prestazioni": inps,
                      "patrimonio": patrimonio, "fabbisogno_segno": segno, "fabbisogno": max(0, segno)})
    return serie


def leggi_da(percorsi):
    """I file di --from, riconosciuti dal contenuto: il JSON di capitale-umano.py (chiave «proiezione») e quello
    di importa-previdenza.py, i cui valori diventano i dati previdenziali della persona 1."""
    cu, previdenza = None, {}
    for path in percorsi:
        d = _leggi_json(path, "--from")
        if "proiezione" in d:
            cu = leggi_capitale_umano(d)
        elif any(k in d for k in DA_PREVIDENZA):
            for chiave, nome in DA_PREVIDENZA.items():
                if d.get(chiave) is not None:
                    _non_negativo(f"--from: {chiave}", d[chiave])
                    previdenza[nome] = d[chiave]
        else:
            errore(f"--from: {path} non è il JSON di capitale-umano.py né quello di importa-previdenza.py")
    return cu, previdenza


def capitale_umano_esempio():
    """Il JSON della lente sul nucleo d'esempio, generato al volo in una cartella temporanea."""
    with tempfile.TemporaryDirectory() as cartella:
        path = os.path.join(cartella, "cu.json")
        r = subprocess.run([sys.executable, os.path.join(CARTELLA, "capitale-umano.py"), "--dati", ESEMPIO_NUCLEO,
                            "--json", path], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            errore(f"capitale-umano.py sull'esempio non è riuscito: {r.stderr.strip()[-500:]}")
        return leggi_capitale_umano(_leggi_json(path, "--from"))


def stampa_perimetro(n, orizzonti):
    print("\nPERIMETRO")
    for i, p in enumerate(n["persone"]):
        print(f"   persona {i + 1}: {int(p['eta'])} anni, pensione a {int(p['eta_pensione'])}, "
              f"netto {euro(p['netto_annuo'])} l'anno")
    print(f"   Legame: {n['legame'] or 'nessun partner'}")
    if not n["a_carico"]:
        print("   Persone a carico: nessuna")
    for a in n["a_carico"]:
        inabile = ", inabile" if a["inabile"] else ""
        print(f"   A carico: {a['tipo']}, {int(a['eta'])} anni{inabile}")
    for i, anni in enumerate(orizzonti):
        if not anni:                   # anche 0: chi c'è è già autonomo
            print(f"   persona {i + 1}: nessuna persona dipende da questo reddito: nessun fabbisogno in caso di morte")
        else:
            print(f"   persona {i + 1}: dipendenza dal reddito per {anni} anni da oggi (caso di morte)")


def stampa_fabbisogni(serie):
    """Una riga per persona ed evento: il fabbisogno di oggi e il picco."""
    print("\nFABBISOGNO (reddito perso, al lordo delle prestazioni INPS)")
    for i, evento, righe in serie:
        nome = f"persona {i + 1}, {'morte' if evento == 'morte' else 'invalidità'}"
        if not righe:
            print(f"   {nome}: già in pensione, nessun fabbisogno calcolato")
            continue
        picco = max(righe, key=lambda r: r["fabbisogno"])
        quando = "oggi" if picco["t"] == 0 else f"tra {picco['t']} anni"
        print(f"   {nome}: fabbisogno oggi {euro(righe[0]['fabbisogno'])}, "
              f"picco {euro(picco['fabbisogno'])} ({quando})")


def main():
    args = cli(__doc__.strip().splitlines()[0].split("— ", 1)[1], spazio=globals(), json=True,
               argomenti=[(("--from",), {"dest": "da", "action": "append", "default": [], "metavar": "FILE",
                                         "help": "JSON di capitale-umano.py o di importa-previdenza.py (ripetibile)"}),
                          (("--dati",), {"metavar": "FILE",
                                         "help": "JSON di legame, persone a carico, bisogni e coperture"})])
    _quota("QUOTA_CONSUMO_PROPRIO", QUOTA_CONSUMO_PROPRIO)
    _non_negativo("ETA_AUTONOMIA", ETA_AUTONOMIA)
    _quota("QUOTA_PATRIMONIO_DISPONIBILE", QUOTA_PATRIMONIO_DISPONIBILE)
    _non_negativo("ETA_FINE_A_CARICO", ETA_FINE_A_CARICO)
    if SOGLIA_FABBISOGNO is not None:
        _non_negativo("SOGLIA_FABBISOGNO", SOGLIA_FABBISOGNO)
    esempio = not args.da and args.dati is None
    if esempio:
        cu, previdenza, dati = capitale_umano_esempio(), {}, leggi_dati(ESEMPIO)
    else:
        cu, previdenza = leggi_da(args.da)
        if cu is None:
            errore("manca il JSON del capitale umano: passalo con --from (lo scrive capitale-umano.py --json)")
        dati = leggi_dati(args.dati)

    ignote = chiavi_sconosciute(dati)
    avvisi = [f"chiavi non riconosciute, ignorate (refusi?): {', '.join(ignote)}"] if ignote else []
    if previdenza:   # --dati prevale su --from
        persone = dati.get("persone") or [{}]
        dati = {**dati, "persone": [{**previdenza, **persone[0]}, *persone[1:]]}
    n = nucleo(cu, dati)
    orizzonti = [orizzonte_morte(i, n) for i in range(len(n["persone"]))]
    dati_esempio = esempio or bool(cu.get("dati_esempio"))
    c = {k: globals()[k] for k in ("QUOTA_CONSUMO_PROPRIO", "QUOTA_PATRIMONIO_DISPONIBILE", "ETA_AUTONOMIA")}
    serie = [(i, evento, serie_reddito_perso(i, evento, n, cu, c))
             for i in range(len(n["persone"])) for evento in ("morte", "invalidita")
             if evento == "invalidita" or orizzonti[i]]

    print("=" * 74)
    print("FABBISOGNO DI PROTEZIONE — chi dipende da ciascun reddito")
    print("=" * 74)
    if dati_esempio:
        print("   (dati d'esempio: passa i tuoi con --from e --dati)")
    for a in avvisi:
        print(f"   ⚠️  {a}")
    stampa_perimetro(n, orizzonti)
    stampa_fabbisogni(serie)
    print(f"\n{DISCLAIMER}")

    if args.json:
        scrivi_json(args.json, {
            "dati_esempio": dati_esempio,
            "perimetro": {"legame": n["legame"], "n_persone": len(n["persone"]), "a_carico": n["a_carico"],
                          "orizzonte_morte": orizzonti},
            "avvisi": avvisi,
            "disclaimer": DISCLAIMER,
        })


if __name__ == "__main__":
    main()
