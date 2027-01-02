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

Il report dà, nell'ordine: perimetro del nucleo e dati mancanti; per persona ed evento il fabbisogno di oggi
nelle due misure con la scomposizione; la tabella anno per anno (ogni cinque anni, il picco, l'esaurimento e l'ultimo); forma
(picco, anno di esaurimento, andamento), scoperto rispetto alle coperture dichiarate e lettura in durata e forma,
o i motivi per cui non è mostrata; sensibilità del picco alle ipotesi; per chi paga i premi il conto della
detrazione IRPEF, nell'ordine di legge; una nota sul trattamento all'incasso. Senza dati previdenziali le
prestazioni INPS valgono zero e il fabbisogno è al lordo. Con --json scrive gli stessi risultati (--json - li
manda su stdout, senza report).

Uso:
    python fabbisogno-protezione.py --from cu.json [--from previdenza.json] [--dati protezione.json]
                                    [--set NOME=VALORE ...] [--json FILE]
    (senza --from e senza --dati gira sull'esempio del nucleo di due redditi e lo dichiara; --from legge il
     JSON di capitale-umano.py e, per la persona 1, quello di importa-previdenza.py; precedenza --dati > --from)

ONESTÀ METODOLOGICA
- Stima sul percorso atteso della lente, senza Monte Carlo; invalidità parziale, inabilità temporanea e non
  autosufficienza in età anziana non sono eventi del modello.
- La quota di consumo proprio è una convenzione, non una stima.
- Prestazioni INPS stimate dal montante con una carriera continua: del requisito si controlla la sola anzianità
  (5 anni); indennità una tantum e integrazione al minimo non sono calcolate. L'imponibile di chi resta è fermo
  in euro di oggi e le quote dei figli sono contate al lordo.
- La serie di ciascuna persona finisce prima della sua pensione, e mai oltre la sua età finale: quello che accade
  dopo è fuori dal modello.
- Oltre l'ultima riga della proiezione della lente il patrimonio resta fermo; il capitale residuo dei debiti non è
  scontato.
- Non è l'ottimizzazione congiunta di copertura e portafoglio di Chen, Ibbotson, Milevsky e Zhu (2006):
  se ne usano le grandezze, non la funzione di utilità.
- Il conto della detrazione vale per l'anno in corso, sui premi e sui redditi dichiarati; la riduzione di 440 euro
  oltre 200.000 euro di reddito è segnalata, non calcolata.
- Casse professionali, invalidità civile, rendite INAIL e polizze di investimento sono fuori perimetro.
"""
import json
import math
import os
import subprocess
import sys
import tempfile

from motore_bootstrap import cli, e_un_esempio, errore, euro, scrivi_json

# ── Costanti di scenario (sovrascrivibili con --set) ────────────────────────
QUOTA_CONSUMO_PROPRIO = 0.25        # quota del proprio reddito consumata per sé: convenzione
ETA_AUTONOMIA = 26                  # età a cui un figlio non dipende più dal reddito
QUOTA_PATRIMONIO_DISPONIBILE = 1.0  # quota del portafoglio contata contro il fabbisogno
SOGLIA_FABBISOGNO = None            # None: un anno di reddito netto della persona
ETA_FINE_A_CARICO = 90              # età finale di chi è a carico, se non dichiarata

# ── Pensione ai superstiti e pensione di inabilità ──────────────────────────
# Norme lette su Normattiva e circolari INPS 180/1996, 185/2015, 153/2025 e 8/2026, per i valori di questo blocco e
# l'aliquota di computo della Gestione Separata — Verificato: 2026-12
TRATTAMENTO_MINIMO_ANNUO = 7_954.05  # 611,85 € × 13, anno 2026 (circolare INPS 153/2025, Allegato 2)
# cumulo con i redditi del superstite: (volte il trattamento minimo, riduzione) (art. 1 c. 41 e Tabella F L. 335/1995)
FASCE_CUMULO = ((3, 0.25), (4, 0.40), (5, 0.50))
ETA_COEFF_MINIMA = 57               # sotto quest'età vale il coefficiente dei 57 anni (art. 1 c. 14 e 15 L. 335/1995)
ANNI_REQUISITO = 5                  # anni di contributi, di cui 3 nell'ultimo quinquennio: superstiti circolare INPS
                                    # 185/2015, inabilità artt. 2 e 4 L. 222/1984
ETA_MAGGIORAZIONE = 60              # la maggiorazione dell'inabilità copre gli anni fino a quest'età…
ANZIANITA_MASSIMA = 40              # …entro questa anzianità complessiva (art. 1 c. 15 L. 335/1995)
SOGLIA_QUOTA_FIGLIO = 8_500         # no tax area dei pensionati (art. 13 c. 3 TUIR, dal 2027 art. 13 c. 3 D.Lgs.
                                    # 117/2026): oltre, la quota di un figlio contata al lordo è sovrastimata

# Copie da it-pianificazione/assets/proiezione-inps.py, che ne porta le fonti (un test ne vincola l'uguaglianza)
ALIQUOTA_COMPUTO = 0.33             # computo IVS dei dipendenti (fpld)
ALIQUOTA_COMPUTO_SEPARATA = 0.25    # Gestione Separata, professionisti con partita IVA (circolare INPS 8/2026); i
                                    # collaboratori senza altra copertura hanno il 33%, chi ne ha un'altra il 24%
PIL_REALE = 0.005                   # rendimento reale del montante
MASSIMALE_CONTRIBUTIVO = 122_295.0  # retribuzione massima con contributi (circolare INPS 6/2026)
RIDUZIONE_COEFF_ANNUA = 0.007       # riduzione relativa annua attesa dei coefficienti
# coefficienti di trasformazione 2027-2028 (decreto direttoriale Min. Lavoro-MEF del 16/10/2026)
COEFF_VIGENTI = {
    57: 0.04153, 58: 0.04254, 59: 0.04361, 60: 0.04475, 61: 0.04596,
    62: 0.04725, 63: 0.04863, 64: 0.05009, 65: 0.05166, 66: 0.05334,
    67: 0.05514, 68: 0.05707, 69: 0.05914, 70: 0.06139, 71: 0.06382,
}

# Copie da it-pianificazione/assets/netto-pensione.py, che ne porta le fonti (un test ne vincola l'uguaglianza)
SCAGLIONI = [(28_000, 0.23), (50_000, 0.33), (float("inf"), 0.43)]   # IRPEF 2026 (L. 199/2025)
ADDIZIONALE_REGIONALE = 0.0173      # media nazionale indicativa
ADDIZIONALE_COMUNALE = 0.005        # media indicativa

# ── Detrazione dei premi: TUIR fino al 2026 → D.Lgs. 117/2026 (nuovo testo unico) dal 1/1/2027 ──
# Norme di questo blocco lette su Normattiva; istruzioni del 730/2026 e circolare AdE 6/E/2025 — Verificato: 2026-12
ALIQUOTA_DETRAZIONE = 0.19          # art. 15 c. 1 TUIR → art. 14 c. 1 D.Lgs. 117/2026
# tetti annui di premio per contribuente, compresi i premi già detratti dal datore; ciascuno assorbe i precedenti
# (art. 15 c. 1 lett. f TUIR → art. 14 c. 1 lett. o D.Lgs. 117/2026)
TETTO_MORTE_INVALIDITA = 530.0
TETTO_DISABILITA_GRAVE = 750.0      # rischio di morte a tutela di persone con disabilità grave
TETTO_NON_AUTOSUFFICIENZA = 1_291.14
INVALIDITA_MINIMA = 5               # % di invalidità permanente (stessa lett. f → stessa lett. o)
SOGLIA_RIDUZIONE = 120_000          # oltre, la detrazione scende in proporzione… (art. 15 c. 3-bis, 3-ter e 3-quater
AZZERAMENTO = 240_000               # …fino a zero                 TUIR → art. 14 c. 8-10 D.Lgs. 117/2026)
# tetto alle spese detraibili (art. 16-ter c. 1-5 TUIR → art. 18 c. 1-5 D.Lgs. 117/2026): dei premi contano solo quelli
# dei contratti stipulati dal 1/1/2025
SOGLIA_TETTO_SPESE = 75_000
BASE_TETTO_SPESE = ((100_000, 14_000), (float("inf"), 8_000))   # (reddito fino a, importo base)
COEFF_FIGLI = {0: 0.50, 1: 0.70, 2: 0.85}   # figli a carico; con più di due, o uno con disabilità, il coefficiente è 1
SOGLIA_RIDUZIONE_440 = 200_000      # art. 16-ter c. 5-bis TUIR → art. 18 c. 6 D.Lgs. 117/2026

# con «_»: sono testi fissi del report, --set non li può riscrivere
_DISCLAIMER = ("Strumento educativo: non è consulenza finanziaria, assicurativa o fiscale. Il fabbisogno è una stima "
              "su ipotesi dichiarate, non l'indicazione di un capitale da assicurare.")
_NOTA_INCASSO = ("capitale in caso di morte: esente da IRPEF per la parte a copertura del rischio demografico e fuori "
                "dall'attivo ereditario",
                "indennizzo per invalidità permanente: non è reddito",
                "diaria per inabilità temporanea che sostituisce reddito: è imponibile")
# nel report e in --help
_IPOTESI = ("patrimonio disponibile: oltre l'ultima riga della proiezione della lente resta fermo al valore di quella riga",
            "debiti dei bisogni: si conta il capitale residuo, ammortizzato in linea retta; non è scontato")
# i soli motivi per cui la lettura non è mostrata. Arrivano così come sono nella pagina anonimizzata del cruscotto: testi
# fissi, senza cifre né importi
_MOTIVI_GATE = {"esempio": "dati d'esempio", "a_carico": "nessuna persona a carico",
                "soglia": "fabbisogno sotto la soglia"}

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
                 "anzianita_contributiva": "anzianita_contributiva",
                 "contributi_solo_dal_1996": "contributi_solo_dal_1996"}

LEGAMI = ("coniugi", "conviventi")
TIPI = ("partner", "figlio", "altro")
STUDI = ("scuola", "universita", "nessuno")
GESTIONI = ("fpld", "separata")
EVENTI_COPERTURA = ("morte", "invalidita", "morte_e_invalidita", "non_autosufficienza")
FAMILIARE_A_CARICO = "familiare_a_carico"
TOLLERANZA_ANDAMENTO = 0.05         # risalita o discesa, in quota del picco, che non cambia l'andamento

# senza uno di questi dati le prestazioni INPS della persona non si stimano
DATI_PRESTAZIONI = ("montante_contributivo", "anzianita_contributiva", "ral")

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


def _booleano(nome, valore):
    if not isinstance(valore, bool):
        errore(f"{nome} = {valore!r}: serve true o false")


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
        _booleano(f"{nome}.inabile", a.get("inabile", False))


def _valida_bisogni(b):
    if not isinstance(b, dict):
        errore("--dati: «bisogni» è un oggetto")
    if "spese_annue" not in b:
        errore("--dati: manca «bisogni.spese_annue»")
    for k in ("spese_annue", "spese_una_tantum"):
        if k in b:
            _non_negativo(f"bisogni.{k}", b[k])
    if "quota_spese_persona" in b:
        _quota("bisogni.quota_spese_persona", b["quota_spese_persona"])
    for i, d in enumerate(_oggetti(b.get("debiti", []), "bisogni.debiti")):
        for k in CHIAVI_DEBITO:
            if k not in d:
                errore(f"--dati: manca «bisogni.debiti[{i}].{k}»")
            _non_negativo(f"bisogni.debiti[{i}].{k}", d[k])
        if d["anni_residui"] == 0:
            errore(f"bisogni.debiti[{i}].anni_residui = 0: serve un numero di anni maggiore di zero")


def _valida_coperture(lista):
    """I campi che servono allo scoperto e al conto della detrazione."""
    for i, x in enumerate(_oggetti(lista, "coperture")):
        nome = f"coperture[{i}]"
        if x.get("evento") not in EVENTI_COPERTURA:
            errore(f"{nome}.evento = {x.get('evento')!r}: usa uno di {', '.join(EVENTI_COPERTURA)}")
        if "capitale" not in x:
            errore(f"--dati: manca «{nome}.capitale»")
        _non_negativo(f"{nome}.capitale", x["capitale"])
        if "anni_residui" in x:
            _non_negativo(f"{nome}.anni_residui", x["anni_residui"])
            if x["anni_residui"] == 0:
                errore(f"{nome}.anni_residui = 0: serve un numero di anni maggiore di zero (assente: a vita intera)")
        assicurato = x.get("assicurato")
        if isinstance(assicurato, bool) or assicurato not in (1, 2, FAMILIARE_A_CARICO):
            errore(f"{nome}.assicurato = {assicurato!r}: usa 1, 2 o {FAMILIARE_A_CARICO}")
        for k in ("premio_annuo", "premio_detratto_dal_datore", "invalidita_minima"):
            _non_negativo(f"{nome}.{k}", x.get(k, 0))
        if x.get("invalidita_minima", 0) > 100:
            errore(f"{nome}.invalidita_minima = {x['invalidita_minima']}: serve una percentuale tra 0 e 100")
        _quota(f"{nome}.quota_premio_rischio", x.get("quota_premio_rischio", 1))
        for k in ("stipulata_dal_2025", "pagamento_tracciabile", "tutela_disabilita_grave"):
            _booleano(f"{nome}.{k}", x.get(k, False))
        if "contraente" in x:
            if isinstance(x["contraente"], bool) or x["contraente"] not in (1, 2):
                errore(f"{nome}.contraente = {x['contraente']!r}: usa 1 o 2")
        elif assicurato == FAMILIARE_A_CARICO and (x.get("premio_annuo") or x.get("premio_detratto_dal_datore")):
            errore(f"--dati: manca «{nome}.contraente» (1 o 2): con un familiare a carico assicurato non si sa chi detrae")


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
        if not isinstance(p.get("figli_a_carico", 0), int):
            errore(f"persone[{i}].figli_a_carico = {p['figli_a_carico']}: serve un numero intero")
        for k in BOOLEANI_PERSONA:
            _booleano(f"persone[{i}].{k}", p.get(k, False))
        if p.get("gestione", "fpld") not in GESTIONI:
            errore(f"persone[{i}].gestione = {p['gestione']!r}: usa uno di {', '.join(GESTIONI)}")
    if "bisogni" in d:
        _valida_bisogni(d["bisogni"])
    _valida_coperture(d.get("coperture", []))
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
    # solo le chiavi note: da --dati non si cambiano i valori della lente (nu, eta_fine, pensione_netta…)
    noti = [{k: v for k, v in x.items() if k in CHIAVI_PERSONA} for x in extra]
    persone = [{**p, **(noti[i] if i < len(noti) else {}), "indice": i} for i, p in enumerate(lente)]
    for i, x in enumerate(dati.get("coperture", [])):
        for k in ("assicurato", "contraente"):
            if x.get(k) == 2 and len(persone) < 2:
                errore(f"coperture[{i}].{k} = 2: nel JSON del capitale umano c'è una sola persona")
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


def anni_a_carico_figlio(figlio, eta_autonomia):
    """Anni da oggi per cui il figlio dipende: fino a `eta_autonomia`, se inabile fino alla sua età finale."""
    return (figlio["eta_fine"] if figlio["inabile"] else eta_autonomia) - figlio["eta"]


def orizzonte_morte(i, n, c=None):
    """Anni da oggi fino a che qualcuno dipende dal reddito della persona i (il più lungo tra le persone che ne
    dipendono): il partner fino alla sua età finale, un figlio fino a ETA_AUTONOMIA (se inabile fino alla sua
    età finale), un «altro» fino a `fino_a_eta` o alla sua età finale. None se nessuno dipende. `c` sono le
    costanti risolte (senza, quelle dello script)."""
    eta_autonomia = c["ETA_AUTONOMIA"] if c else ETA_AUTONOMIA
    anni = []
    partner = n["partner_di"][i]
    if partner:
        anni.append(partner["eta_fine"] - partner["eta"])
    for a in n["a_carico"]:
        if a["tipo"] == "figlio":
            anni.append(anni_a_carico_figlio(a, eta_autonomia))
        elif a["tipo"] == "altro":
            anni.append((a["eta_fine"] if a["fino_a_eta"] is None else a["fino_a_eta"]) - a["eta"])
    return int(max(max(anni), 0)) if anni else None


def anni_della_serie(p):
    """Quanti anni ha la serie del fabbisogno: da oggi alla pensione, mai oltre l'età finale; zero o meno per chi è già
    in pensione."""
    return int(min(p["eta_pensione"], p["eta_fine"]) - p["eta"])


def flussi_persona(p, righe):
    """Redditi da lavoro e pensioni della persona per anno da oggi, indice 0 … eta_fine − eta: i redditi dalle
    righe della proiezione (dove mancano valgono zero), la pensione dall'anno dopo il pensionamento.
    La proiezione della lente si ferma a eta_fine − 1: a chi lavora fino all'età finale mancherebbe il reddito dell'ultimo
    anno, che qui è quello dell'anno prima con la crescita della persona."""
    anni = range(int(p["eta_fine"] - p["eta"]) + 1)
    al_pensionamento = int(p["eta_pensione"] - p["eta"])
    lavoro = [righe[k]["persone"][p["indice"]]["reddito"] if k < len(righe) else 0 for k in anni]
    ultimo = anni[-1] if anni else 0
    if 0 < ultimo <= al_pensionamento and len(righe) == ultimo:
        # con una riga sola (l'anno 0) il reddito dell'anno prima non c'è: si parte dal netto di oggi
        lavoro[ultimo] = (1 + p["crescita_reale"]) * (lavoro[ultimo - 1] if ultimo > 1 else
                                                      p["netto_annuo"] * p["frazione_lavorata"])
    pensioni = [p["pensione_netta"] if k > al_pensionamento else 0 for k in anni]
    return lavoro, pensioni


def valore_da(flussi, t, tasso, fino_a=None):
    """Valore all'inizio dell'anno t dei flussi degli anni successivi (flussi[k] a fine anno k), fino all'anno
    `fino_a` compreso."""
    ultimo = len(flussi) - 1 if fino_a is None else min(len(flussi) - 1, fino_a)
    return sum(flussi[k] / (1 + tasso) ** (k - t) for k in range(t + 1, ultimo + 1))


def patrimonio_disponibile(i, t, cu, quota):
    """Patrimonio all'anno t contro il fabbisogno: la quota del portafoglio del nucleo, più fondo pensione e TFR
    della persona colpita; oltre l'ultima riga della proiezione resta quello dell'ultima."""
    riga = cu["proiezione"][min(t, len(cu["proiezione"]) - 1)]
    return quota * riga["portafoglio"] + riga["persone"][i]["fondo"] + riga["persone"][i]["tfr"]


def figlio_avente_diritto(eta, studi, inabile):
    """Un figlio ha diritto alla pensione ai superstiti finché è minorenne, fino a 21 anni se studia a scuola,
    fino a 26 all'università, senza limite se inabile (art. 22 L. 903/1965)."""
    return inabile or eta < {"scuola": 21, "universita": 26}.get(studi, 18)


def aliquota_superstiti(coniuge, n_figli):
    """Quota della pensione del defunto che va ai superstiti (art. 22 L. 903/1965; art. 1 c. 41 L. 335/1995)."""
    if coniuge:
        return (0.60, 0.80, 1.00)[min(n_figli, 2)]
    return (0.0, 0.70, 0.80, 1.00)[min(n_figli, 3)]


def aliquota_computo(p):
    return ALIQUOTA_COMPUTO_SEPARATA if p.get("gestione") == "separata" else ALIQUOTA_COMPUTO


def montante_a(p, t):
    """Montante contributivo della persona tra t anni, in euro di oggi: la formula di proietta() di
    proiezione-inps.py, con la crescita del reddito che la persona ha nella lente."""
    contributi = sum(min(p["ral"] * (1 + p["crescita_reale"]) ** k, MASSIMALE_CONTRIBUTIVO) * aliquota_computo(p)
                     * (1 + PIL_REALE) ** (t - 1 - k) for k in range(t))
    return p["montante_contributivo"] * (1 + PIL_REALE) ** t + contributi


def coefficiente_a(eta, t):
    """Coefficiente di trasformazione a quell'età (mai sotto quello dei 57 anni) per una pensione che decorre tra
    t anni: tabella vigente interpolata, ridotta ogni anno come in proiezione-inps.py."""
    e = min(max(eta, ETA_COEFF_MINIMA), max(COEFF_VIGENTI))
    base = int(e)
    vigente = COEFF_VIGENTI[base]
    if e > base:
        vigente += (e - base) * (COEFF_VIGENTI[base + 1] - COEFF_VIGENTI[base])
    return vigente * (1 - RIDUZIONE_COEFF_ANNUA) ** t


def riduzione_cumulo(pensione, reddito):
    """Riduzione della pensione ai superstiti (lorda annua) per il reddito di chi la riceve (Tabella F L. 335/1995):
    la percentuale della fascia, mai oltre il reddito (Corte cost. 162/2022), e la salvaguardia tra le fasce: chi
    supera di poco una soglia non resta con meno di chi è al limite della fascia precedente."""
    soglia, percentuale, precedente = 0, 0, 0
    for volte, quota in FASCE_CUMULO:
        if reddito > volte * TRATTAMENTO_MINIMO_ANNUO:
            soglia, percentuale, precedente = volte * TRATTAMENTO_MINIMO_ANNUO, quota, percentuale
    if not percentuale:
        return 0.0
    ridotta = pensione - min(percentuale * pensione, reddito)
    garantita = soglia + (1 - precedente) * pensione - reddito
    return pensione - max(ridotta, garantita)


def irpef_lorda(imponibile):
    imposta, prec = 0.0, 0.0
    for lim, aliq in SCAGLIONI:
        if imponibile > prec:
            imposta += (min(imponibile, lim) - prec) * aliq
        prec = lim
    return imposta


def detrazione_pensione(reddito):
    """Art. 13 co. 3 TUIR, dal 2027 art. 13 c. 3 D.Lgs. 117/2026 (redditi da pensione)."""
    if reddito <= 8_500:
        return 1_955.0
    if reddito <= 28_000:
        return 700.0 + 1_255.0 * (28_000 - reddito) / 19_500
    if reddito <= 50_000:
        return 700.0 * (50_000 - reddito) / 22_000
    return 0.0


def detrazione_lavoro(reddito):
    """Art. 13 co. 1 TUIR, dal 2027 art. 13 c. 1 D.Lgs. 117/2026 (lavoro dipendente)."""
    if reddito <= 15_000:
        return 1_955.0
    if reddito <= 28_000:
        return 1_910.0 + 1_190.0 * (28_000 - reddito) / 13_000
    if reddito <= 50_000:
        return 1_910.0 * (50_000 - reddito) / 22_000
    return 0.0


def netto_pensione(lorda, altro_reddito=0.0):
    """La pensione al netto dell'imposta in più (IRPEF e addizionali) che paga chi ha già `altro_reddito`. Le due
    detrazioni non si sommano: con un altro reddito, trattato come da lavoro, vale la sua, mai più bassa dell'altra."""
    def imposta(reddito, detrazione):
        irpef = max(0.0, irpef_lorda(reddito) - detrazione)
        return irpef + (reddito * (ADDIZIONALE_REGIONALE + ADDIZIONALE_COMUNALE) if irpef > 0 else 0.0)

    totale = altro_reddito + lorda
    detrazione = detrazione_pensione(totale)
    if altro_reddito > 0:
        # la pensione non alza la detrazione: il salto oltre 15.000 euro compensa il trattamento integrativo, qui assente
        detrazione = min(detrazione_lavoro(totale), detrazione_lavoro(altro_reddito))
    # mai sotto zero: vicino alla soglia d'imposta le addizionali sull'intero reddito possono superare la pensione
    return max(0.0, lorda - (imposta(totale, detrazione) - imposta(altro_reddito, detrazione_lavoro(altro_reddito))))


def dati_mancanti(p):
    return [k for k in DATI_PRESTAZIONI if k not in p]


def requisito_raggiunto(p, t):
    """I dati previdenziali ci sono e tra t anni l'anzianità basta (carriera continua)."""
    return not dati_mancanti(p) and p["anzianita_contributiva"] + t >= ANNI_REQUISITO


def quote_superstiti(i, t, n, c=None):
    """Le quote lorde annue della pensione ai superstiti per la morte della persona i all'inizio dell'anno t: una
    coppia (coniuge, figli) e il numero di figli aventi diritto per ogni anno da t + 1 all'orizzonte.
    Il flusso dell'anno k (da oggi) è a fine anno, quindi conta l'età che ciascuno ha allora, età di oggi + k: un
    figlio di 15 anni conta per gli anni 1 e 2 ed esce dal terzo, quando ne ha 18."""
    p = n["persone"][i]
    anni = range(t + 1, (orizzonte_morte(i, n, c) or 0) + 1)
    if not requisito_raggiunto(p, t):
        return [(0.0, 0.0, 0) for _ in anni]
    lorda = montante_a(p, t) * coefficiente_a(p["eta"] + t, t)
    partner = n["partner_di"][i] if n["legame"] == "coniugi" else None
    quote = []
    for k in anni:
        coniuge = partner is not None and partner["eta"] + k <= partner["eta_fine"]
        figli = sum(a["tipo"] == "figlio" and a["eta"] + k <= a["eta_fine"]
                    and figlio_avente_diritto(a["eta"] + k, a["studi"], a["inabile"]) for a in n["a_carico"])
        del_coniuge = aliquota_superstiti(coniuge, 0)
        quote.append((del_coniuge * lorda, (aliquota_superstiti(coniuge, figli) - del_coniuge) * lorda, figli))
    return quote


def flussi_superstiti(i, t, n, c=None):
    """I netti annui della pensione ai superstiti dall'anno t + 1 all'orizzonte: la quota del coniuge ridotta per il
    cumulo (solo senza figli aventi diritto) e al netto dell'imposta, le quote dei figli al lordo."""
    partner = n["partner_di"][i]
    reddito = partner["reddito_imponibile"] if partner else 0
    flussi = []
    for coniuge, figli, n_figli in quote_superstiti(i, t, n, c):
        if not n_figli:
            coniuge -= riduzione_cumulo(coniuge, reddito)
        flussi.append((netto_pensione(coniuge, reddito) if coniuge else 0.0) + figli)
    return flussi


def pensione_inabilita(i, t, n):
    """Pensione di inabilità annua, lorda e netta, per un evento all'inizio dell'anno t: montante più la
    maggiorazione per gli anni mancanti ai 60, entro 40 di anzianità (art. 2 L. 222/1984; art. 1 c. 15 L. 335/1995).
    La RAL dichiarata sta al posto della media delle basi degli ultimi cinque anni."""
    p = n["persone"][i]
    if not requisito_raggiunto(p, t):
        return 0.0, 0.0
    anni = max(0, min(ETA_MAGGIORAZIONE - (p["eta"] + t), ANZIANITA_MASSIMA - (p["anzianita_contributiva"] + t)))
    maggiorazione = anni * aliquota_computo(p) * min(p["ral"], MASSIMALE_CONTRIBUTIVO)
    lorda = (montante_a(p, t) + maggiorazione) * coefficiente_a(p["eta"] + t, t)
    return lorda, netto_pensione(lorda)


def prestazioni(i, evento, t, n, cu, c=None):
    """Valore all'inizio dell'anno t delle prestazioni INPS nette, fino all'età finale della persona: ai
    superstiti (non oltre l'orizzonte) o di inabilità."""
    p = n["persone"][i]
    anni = max(0, int(p["eta_fine"] - p["eta"]) - t)
    if evento == "morte":
        # oltre l'età finale della persona il partner avrebbe avuto comunque la reversibilità: non riduce il fabbisogno
        flussi = flussi_superstiti(i, t, n, c)[:anni]
    else:
        flussi = [pensione_inabilita(i, t, n)[1]] * anni
    return valore_da([0, *flussi], 0, cu["costanti"]["R_F"] + cu["costanti"]["NU_PENSIONE"])


def prestazioni_del_nucleo(n, cu, c):
    """`prestazioni` per le serie di un nucleo: la funzione di (persona, evento, anno)."""
    def valore(i, evento, t):
        return prestazioni(i, evento, t, n, cu, c)
    return valore


def avvisi_prestazioni(n, c=None):
    """Cosa manca o è approssimato nella stima del fabbisogno (assistenza e prestazioni INPS), per chi non è già in
    pensione."""
    avvisi, stimate = [], False
    for i, p in enumerate(n["persone"]):
        anni = anni_della_serie(p)
        if anni <= 0:
            continue
        nome, mancano = f"persona {i + 1}", dati_mancanti(p)
        if p["eta_pensione"] > p["eta_fine"]:
            avvisi.append(f"{nome}: l'età di pensione ({int(p['eta_pensione'])}) è oltre l'età finale ({int(p['eta_fine'])}): "
                          "redditi e serie si fermano all'età finale, senza pensione")
        partner = n["partner_di"][i]
        # un partner a carico (in `persone` c'è solo chi porta i suoi redditi): vale con o senza prestazioni INPS
        partner_a_carico = bool(partner) and len(n["persone"]) == 1 and partner["reddito_imponibile"] > 0
        if partner_a_carico:
            avvisi.append(f"{nome}: il reddito_imponibile del partner a carico non entra nei redditi di chi resta")
        if not p.get("costi_assistenza_annui"):
            avvisi.append(f"{nome}: costi_assistenza_annui assente o a zero: i costi di assistenza non sono contati nel "
                          "fabbisogno in caso di invalidità")
        if mancano:
            avvisi.append(f"{nome}: senza {', '.join(mancano)} le prestazioni INPS valgono zero: fabbisogno al lordo "
                          "delle prestazioni INPS")
            continue
        stimate = True
        if not requisito_raggiunto(p, 0):
            avvisi.append(f"{nome}: oggi ha meno di {ANNI_REQUISITO} anni di contributi: nessuna pensione finché non li "
                          "raggiunge; l'indennità una tantum ai superstiti non è calcolata")
        if p.get("gestione") == "separata":
            avvisi.append(f"{nome}: Gestione Separata con il 25% dei professionisti con partita IVA; per i collaboratori "
                          "senza altra copertura è il 33% (prestazioni sottostimate), per chi ha un'altra copertura o una "
                          "pensione il 24%")
        if p.get("contributi_solo_dal_1996"):
            avvisi.append(f"{nome}: ci sono retribuzioni prima del 1996 e il montante conta solo i contributi "
                          "successivi: le prestazioni INPS sono sottostimate")
        if partner and n["legame"] == "conviventi":
            avvisi.append(f"{nome}: al convivente la pensione ai superstiti non spetta; restano le quote dei figli")
        elif partner and len(n["persone"]) == 2 and "reddito_imponibile" not in n["persone"][1 - i]:
            avvisi.append(f"{nome}: manca il reddito_imponibile della persona {2 - i}: contato zero, la pensione ai "
                          "superstiti può essere sovrastimata (imposta e riduzione per cumulo)")
        if partner and n["legame"] == "coniugi" and 0 < partner["reddito_imponibile"] < 15_000:
            avvisi.append(f"{nome}: chi resta ha un reddito sotto 15.000 euro: il netto della pensione ai superstiti è "
                          "stimato senza il trattamento integrativo")
        if partner_a_carico and n["legame"] == "coniugi":
            avvisi.append(f"{nome}: il reddito_imponibile del partner a carico riduce la pensione ai superstiti (imposta e "
                          "riduzione per cumulo)")
        if not partner and n["a_carico"] and all(a["tipo"] == "altro" for a in n["a_carico"]):
            avvisi.append(f"{nome}: a carico non ci sono né coniuge né figli: nessuna pensione ai superstiti nel calcolo")
        if any(figli and quota / figli > SOGLIA_QUOTA_FIGLIO
               for t in range(anni) for _, quota, figli in quote_superstiti(i, t, n, c)):
            avvisi.append(f"{nome}: la quota di un figlio nella pensione ai superstiti supera {euro(SOGLIA_QUOTA_FIGLIO)} "
                          "l'anno: contata al lordo, è sovrastimata")
    if stimate:
        avvisi.append("prestazioni INPS stimate con una carriera continua: del requisito si controlla la sola anzianità")
        avvisi.append("pensione di inabilità: la maggiorazione per gli anni mancanti è una stima (RAL "
                      "dichiarata al posto della media degli ultimi cinque anni)")
    return avvisi


def serie_reddito_perso(i, evento, n, cu, c, prestazioni=None):
    """Il fabbisogno della persona i per `evento` («morte» o «invalidita») all'inizio di ogni anno t prima della
    sua pensione. Per la morte si perdono redditi e pensione finché qualcuno ne dipende, al netto del consumo
    proprio (lista vuota se nessuno dipende); per l'invalidità tutto, più i costi di assistenza.
    `prestazioni(i, evento, t)` è il valore delle prestazioni INPS all'anno t (senza, zero)."""
    p = n["persone"][i]
    morte = evento == "morte"
    orizzonte = orizzonte_morte(i, n, c) if morte else None
    if morte and not orizzonte:
        return []
    r_f = cu["costanti"]["R_F"]
    lavoro, pensioni = flussi_persona(p, cu["proiezione"])
    assistenza = [0 if morte else p.get("costi_assistenza_annui", 0)] * len(lavoro)
    resta = 1 - p.get("consumo_proprio", c["QUOTA_CONSUMO_PROPRIO"]) if morte else 1
    serie = []
    for t in range(anni_della_serie(p)):
        perso = resta * (valore_da(lavoro, t, r_f + p["nu"], orizzonte)
                         + valore_da(pensioni, t, r_f + cu["costanti"]["NU_PENSIONE"], orizzonte))
        perso += valore_da(assistenza, t, r_f)
        inps = prestazioni(i, evento, t) if prestazioni else 0
        patrimonio = patrimonio_disponibile(i, t, cu, c["QUOTA_PATRIMONIO_DISPONIBILE"])
        segno = perso - inps - patrimonio
        serie.append({"t": t, "eta": int(p["eta"]) + t, "perso": perso, "prestazioni": inps,
                      "patrimonio": patrimonio, "fabbisogno_segno": segno, "fabbisogno": max(0, segno)})
    return serie


def debiti_residui(debiti, t):
    """Capitale ancora da rimborsare all'inizio dell'anno t, con ammortamento in linea retta."""
    return sum(d["residuo"] * max(0, d["anni_residui"] - t) / d["anni_residui"] for d in debiti)


def componenti_a_carico(n, c):
    """Le persone a carico che oggi sono componenti del nucleo: un figlio già autonomo (e non inabile) non lo è."""
    return [a for a in n["a_carico"] if a["tipo"] != "figlio" or a["inabile"] or a["eta"] < c["ETA_AUTONOMIA"]]


def uscite_dei_figli(n, c):
    """Anni da oggi dopo i quali ciascun figlio componente del nucleo ne esce: autonomo o, se inabile, alla sua età finale."""
    return [anni_a_carico_figlio(a, c["ETA_AUTONOMIA"]) for a in componenti_a_carico(n, c) if a["tipo"] == "figlio"]


def avvisi_bisogni(n, c, bisogni):
    """La quota di spese per persona che, dopo una morte, azzera le spese mentre qualcuno dipende ancora da quel reddito:
    da subito, o quando escono i figli. La quota di default sta sempre sotto: succede solo con una quota dichiarata."""
    quota = bisogni.get("quota_spese_persona", 0)
    orizzonte = max(orizzonte_morte(i, n, c) or 0 for i in range(len(n["persone"])))
    if not orizzonte:
        return []
    if quota >= 1:
        return ["bisogni.quota_spese_persona al 100%: dopo la morte le spese di chi resta valgono zero da subito"]
    if quota * (1 + sum(u < orizzonte for u in uscite_dei_figli(n, c))) >= 1:
        return ["bisogni.quota_spese_persona × (1 + figli a carico) arriva al 100%: dopo la morte le spese si azzerano "
                "quando escono i figli (autonomi o, se inabili, alla loro età finale), anche se qualcuno dipende ancora "
                "da quel reddito"]
    return []


def serie_bisogni(i, evento, n, cu, c, bisogni, prestazioni=None):
    """La misura di controllo, con le righe di `serie_reddito_perso`: spese del nucleo dopo l'evento, debiti
    residui e spese una tantum, al netto dei redditi e delle pensioni dell'altra persona della lente, delle
    prestazioni INPS e del patrimonio. Dopo la morte le spese si contano fino all'orizzonte di dipendenza (lista
    vuota se nessuno dipende), senza la quota di chi muore; dopo l'invalidità fino all'età finale della persona,
    intere più l'assistenza. In entrambi i casi la quota di un figlio esce quando diventa autonomo; un figlio già
    autonomo oggi (e non inabile) non è più un componente del nucleo."""
    p = n["persone"][i]
    morte = evento == "morte"
    orizzonte = orizzonte_morte(i, n, c) if morte else int(p["eta_fine"] - p["eta"])
    if morte and not orizzonte:
        return []
    r_f = cu["costanti"]["R_F"]
    a_carico = componenti_a_carico(n, c)
    quota = bisogni.get("quota_spese_persona", 1 / (len(n["persone"]) + len(a_carico) + 1))
    uscite = uscite_dei_figli(n, c)
    assistenza = 0 if morte else p.get("costi_assistenza_annui", 0)
    oggi = bisogni["spese_annue"]
    spese = [max(0, oggi - oggi * quota * (morte + sum(k > u for u in uscite))) + assistenza
             for k in range(orizzonte + 1)]
    altri = [(x, *flussi_persona(x, cu["proiezione"])) for j, x in enumerate(n["persone"]) if j != i]
    una_tantum = bisogni.get("spese_una_tantum", 0)
    serie = []
    for t in range(anni_della_serie(p)):
        riga = {"t": t, "eta": int(p["eta"]) + t, "spese": valore_da(spese, t, r_f),
                "debiti": debiti_residui(bisogni.get("debiti", []), t), "una_tantum": una_tantum,
                "redditi_di_chi_resta": sum(
                    valore_da(lavoro, t, r_f + x["nu"], orizzonte)
                    + valore_da(pensioni, t, r_f + cu["costanti"]["NU_PENSIONE"], orizzonte)
                    for x, lavoro, pensioni in altri),
                "prestazioni": prestazioni(i, evento, t) if prestazioni else 0,
                "patrimonio": patrimonio_disponibile(i, t, cu, c["QUOTA_PATRIMONIO_DISPONIBILE"])}
        segno = (riga["spese"] + riga["debiti"] + riga["una_tantum"] - riga["redditi_di_chi_resta"]
                 - riga["prestazioni"] - riga["patrimonio"])
        serie.append({**riga, "fabbisogno_segno": segno, "fabbisogno": max(0, segno)})
    return serie


def confronto_misure(f1, f2):
    """La frase da stampare se il fabbisogno di oggi delle due misure differisce di oltre il 30% del più alto; None
    se no."""
    alto = max(f1, f2)
    if alto <= 0 or abs(f1 - f2) <= 0.30 * alto:
        return None
    return ("sul fabbisogno di oggi le due misure differiscono di oltre il 30% della più alta: di solito perché il "
            "reddito perso protegge il tenore di vita costruito su quel reddito, i bisogni le spese dichiarate")


def capitale_coperto(i, evento, t, coperture):
    """Capitale delle coperture sulla persona i che pagano per `evento` («morte» o «invalidita») all'inizio dell'anno
    t: una copertura vale il suo capitale fino a `anni_residui` (assente: a vita intera) e zero dopo."""
    return sum(x["capitale"] for x in coperture
               if x["assicurato"] == i + 1 and x["evento"] in (evento, "morte_e_invalidita")
               and ("anni_residui" not in x or x["anni_residui"] > t))


def _andamento(valori, anno_picco):
    """La forma di una serie con picco positivo: «decrescente» se non risale mai oltre la tolleranza, «crescente poi
    decrescente» se sale fino a un solo picco e poi scende, «irregolare» negli altri casi."""
    tolleranza = TOLLERANZA_ANDAMENTO * valori[anno_picco]

    def risalita(v):
        return max(x - min(v[:k + 1]) for k, x in enumerate(v))

    if risalita(valori) <= tolleranza:
        return "decrescente"
    salita, discesa = valori[:anno_picco + 1], valori[anno_picco:]
    if (risalita([-x for x in salita]) <= tolleranza and risalita(discesa) <= tolleranza
            and valori[anno_picco] - valori[-1] > tolleranza):
        return "crescente poi decrescente"
    return "irregolare"


def forma(serie, coperture_per_t):
    """La forma del fabbisogno di una serie annua: picco, anno da cui resta a zero (None se alla fine della serie è
    ancora positivo), andamento, e lo scoperto rispetto al capitale coperto di ogni anno."""
    valori = [r["fabbisogno"] for r in serie]
    picco = max(valori, default=0)
    anno_picco = valori.index(picco) if valori else None
    positivi = [t for t, x in enumerate(valori) if x > 0]
    esaurimento = (positivi[-1] + 1 if positivi else 0) if valori else None
    if esaurimento == len(valori):
        esaurimento = None
    scoperto = [max(0, x - coperto) for x, coperto in zip(valori, coperture_per_t)]
    fine = len(valori) if esaurimento is None else esaurimento
    costante = picco > 0 and picco - min(valori[:fine]) <= TOLLERANZA_ANDAMENTO * picco
    return {"picco": picco, "anno_picco": anno_picco,
            "eta_picco": None if anno_picco is None else serie[anno_picco]["eta"],
            "esaurimento": esaurimento,
            "eta_esaurimento": None if esaurimento is None else serie[esaurimento]["eta"],
            "andamento": _andamento(valori, anno_picco) if picco > 0 else "nessuno",
            "costante": costante,
            "scoperto": scoperto,
            "primo_anno_scoperto": next((t for t, x in enumerate(scoperto) if x > 0), None),
            "scadenza_prima_dell_esaurimento": next(
                (t for t in range(1, fine) if coperture_per_t[t] < coperture_per_t[t - 1]), None)}


def gate(serie, forma_, evento, orizzonte, dati_esempio, soglia):
    """La lettura operativa esce solo con dati veri, qualcuno a carico (per la morte) e un picco oltre la soglia:
    altrimenti i motivi che mancano."""
    motivi = []
    if dati_esempio:
        motivi.append(_MOTIVI_GATE["esempio"])
    if evento == "morte" and not orizzonte:
        motivi.append(_MOTIVI_GATE["a_carico"])
    if not serie or forma_["picco"] <= soglia:
        motivi.append(_MOTIVI_GATE["soglia"])
    return {"aperto": not motivi, "motivi": motivi}


def _anni(k):
    return "1 anno" if k == 1 else f"{k} anni"


def lettura(forma_, gate_):
    """La serie tradotta in durata e forma, solo a gate aperto: età e anni, mai importi."""
    if not gate_["aperto"]:
        return None
    capitale = {"decrescente": "un capitale che cala nel tempo",
                "crescente poi decrescente": f"un capitale che cresce fino ai {forma_['eta_picco']} anni e poi cala",
                "irregolare": "un capitale che segue un andamento irregolare"}[forma_["andamento"]]
    if forma_["costante"]:
        capitale = "un capitale all'incirca costante"
    if forma_["esaurimento"] is None:
        frase = (f"il fabbisogno resta positivo fino alla pensione: una copertura che lo segue dura fino ad allora e ha "
                 f"{capitale}")
    else:
        frase = (f"il fabbisogno si esaurisce verso i {forma_['eta_esaurimento']} anni: una copertura che lo segue dura "
                 f"circa {_anni(forma_['esaurimento'])} e ha {capitale}")
    scadenza = forma_["scadenza_prima_dell_esaurimento"]
    if scadenza is not None:
        frase += f". Una copertura dichiarata scade tra {_anni(scadenza)}, mentre il fabbisogno è ancora positivo"
    return f"{frase}. Gli importi sono nella tabella; è la lettura di una stima, non è consulenza."


def sensibilita(i, n, cu, c):
    """Il picco del reddito perso della persona i al variare di un'ipotesi per volta: per la morte, o per
    l'invalidità se nessuno dipende da quel reddito. Con R_F cambiano gli sconti, non il patrimonio proiettato, che
    resta quello del percorso base (la lente non si riesegue). Lista vuota per chi è già in pensione."""
    evento = "morte" if orizzonte_morte(i, n, c) else "invalidita"

    def serie(n_, cu_, c_):
        return serie_reddito_perso(i, evento, n_, cu_, c_, prestazioni_del_nucleo(n_, cu_, c_))

    base = serie(n, cu, c)
    if not base:
        return []
    picco_base = max(r["fabbisogno"] for r in base)
    quota = n["persone"][i].get("consumo_proprio", c["QUOTA_CONSUMO_PROPRIO"])
    varianti = []
    # la quota di consumo proprio non entra nell'invalidità: nessuna variante
    for nome, passo in (("+10 punti", 0.10), ("−10 punti", -0.10)) if evento == "morte" else ():
        persone = list(n["persone"])
        persone[i] = {**persone[i], "consumo_proprio": min(1, max(0, quota + passo))}
        varianti.append(("QUOTA_CONSUMO_PROPRIO", nome, {**n, "persone": persone}, cu, c))
    for nome, passo in (("+1 punto", 0.01), ("−1 punto", -0.01)):
        costanti = {**cu["costanti"], "R_F": cu["costanti"]["R_F"] + passo}
        varianti.append(("R_F", nome, n, {**cu, "costanti": costanti}, c))
    varianti.append(("QUOTA_PATRIMONIO_DISPONIBILE", "0,5", n, cu, {**c, "QUOTA_PATRIMONIO_DISPONIBILE": 0.5}))
    if evento == "morte" and n["partner_di"][i]:
        altro = LEGAMI[1 - LEGAMI.index(n["legame"])]
        varianti.append(("legame", altro, {**n, "legame": altro}, cu, c))
    righe = []
    for parametro, variante, n_, cu_, c_ in varianti:
        picco = max(r["fabbisogno"] for r in serie(n_, cu_, c_))
        righe.append({"parametro": parametro, "variante": variante, "evento": evento, "picco": picco,
                      "delta": picco - picco_base})
    return righe


def _contraente(x):
    """Chi paga il premio, e quindi chi lo detrae: senza `contraente`, l'assicurato."""
    return x.get("contraente", x["assicurato"])


def motivo_non_ammesso(x):
    """Perché il premio della copertura non dà detrazione; None se è ammesso. Tracciabilità: art. 1 c. 679-680 L. 160/2019
    → art. 14 c. 2-3 D.Lgs. 117/2026; familiari a carico: art. 15 c. 2 TUIR → art. 14 c. 6 D.Lgs. 117/2026."""
    if not x.get("pagamento_tracciabile", True):
        return "pagamento non tracciabile"
    if (x["evento"] in ("invalidita", "morte_e_invalidita")
            and x.get("invalidita_minima", INVALIDITA_MINIMA) < INVALIDITA_MINIMA):
        return f"invalidità permanente coperta sotto il {INVALIDITA_MINIMA}%"
    if x["assicurato"] not in (_contraente(x), FAMILIARE_A_CARICO):
        return "contraente e assicurato diversi e l'altro non è a carico"
    return None


def tetto_del_premio(x):
    """Quale dei tre tetti annidati di `premi_nel_tetto` vale per la copertura (0, 1 o 2)."""
    if x["evento"] == "non_autosufficienza":
        return 2
    return 1 if x["evento"] == "morte" and x.get("tutela_disabilita_grave") else 0


def riempi_tetti(premi, datore, tetti):
    """Quanta parte dei premi (per tipo, dal tetto più basso) entra nei tetti annidati, dopo quelli del datore."""
    occupato, dentro = list(datore), []
    for tipo, premio in enumerate(premi):
        posto = max(0, min(tetti[j] - sum(occupato[:j + 1]) for j in range(tipo, len(tetti))))
        dentro.append(min(premio, posto))
        occupato[tipo] += dentro[-1]
    return dentro


def premi_nel_tetto(k, coperture):
    """Ammissibilità e tetti di premio del contribuente k (primi due passi del conto). I tetti sono annidati: i premi
    di un tipo contano anche nei tetti più alti, e quelli già detratti dal datore occupano posto per primi. La norma
    non dice quali premi entrano prima: qui quelli con il tetto più basso e, sotto lo stesso tetto, i contratti di prima
    e dal 2025 in proporzione ai premi; `dal_2025_min` e `dal_2025_max` sono la parte dal 2025 se quei contratti
    entrassero per ultimi o per primi."""
    tetti = (TETTO_MORTE_INVALIDITA, TETTO_DISABILITA_GRAVE, TETTO_NON_AUTOSUFFICIENZA)
    premi, datore = [], [0.0, 0.0, 0.0]
    ammessi, dal_2025 = [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
    for indice, x in enumerate(coperture):
        if _contraente(x) != k + 1:
            continue
        tipo, premio, motivo = tetto_del_premio(x), x.get("premio_annuo", 0), motivo_non_ammesso(x)
        premi.append({"indice": indice, "premio": premio, "ammesso": motivo is None, "motivo": motivo})
        datore[tipo] += x.get("premio_detratto_dal_datore", 0)
        if motivo is None:
            ammesso = premio * x.get("quota_premio_rischio", 1)
            ammessi[tipo] += ammesso
            dal_2025[tipo] += ammesso if x.get("stipulata_dal_2025", False) else 0
    # oltre il tetto del suo tipo il premio del datore non toglie posto agli altri tipi
    datore_oltre = [tetti[j] for j in range(3) if datore[j] > tetti[j]]
    datore = [min(d, tetto) for d, tetto in zip(datore, tetti)]
    tipi = [j for j in range(3) if ammessi[j] or datore[j]]
    piu_alto = max(tipi, default=0)
    dentro = riempi_tetti(ammessi, datore, tetti)
    # quanto posto resta ai premi di ciascun tipo: conta il più stretto tra il suo tetto e quelli più alti
    posto = [max(0, min(tetti[j] - sum(datore[:j + 1]) - sum(dentro[:j + 1]) for j in range(tipo, 3))) for tipo in range(3)]
    di_prima = [a - nuovi for a, nuovi in zip(ammessi, dal_2025)]
    return {"premi": premi, "premio_pagato": sum(x["premio"] for x in premi), "premio_ammesso": sum(ammessi),
            "premio_nel_tetto": sum(dentro),
            "nel_tetto_dal_2025": sum(d * nuovi / a for d, nuovi, a in zip(dentro, dal_2025, ammessi) if a),
            "dal_2025_min": sum(dentro) - sum(riempi_tetti(di_prima, datore, tetti)),
            "dal_2025_max": sum(riempi_tetti(dal_2025, datore, tetti)), "tetto": tetti[piu_alto],
            "tetto_residuo": posto[piu_alto], "tipi": tipi, "posto": posto, "datore_oltre": datore_oltre}


def vale_per(tipi, posto):
    """Con premi di tipi diversi, a quali premi va il tetto residuo (quello del tetto più alto); «» con un tipo solo."""
    if len(tipi) < 2:
        return ""
    nomi = ("ordinari", "per il rischio di morte a tutela di persone con disabilità grave", "per la non autosufficienza")
    piu_alto = tipi[-1]
    altri = ", ".join(f"{nomi[j]}: {euro(posto[j], 2)}" for j in tipi[:-1])
    return f"; vale per i premi {nomi[piu_alto]} (di questo, resta ai premi {altri})"


def tetto_spese(p):
    """Il tetto alle spese detraibili della persona; None se il reddito non supera la soglia."""
    reddito, figli = p["reddito_complessivo"], p.get("figli_a_carico", 0)
    if reddito <= SOGLIA_TETTO_SPESE:
        return None
    base = next(importo for limite, importo in BASE_TETTO_SPESE if reddito <= limite)
    return base * (1 if p.get("figlio_con_disabilita") else COEFF_FIGLI.get(figli, 1))


def conto_fiscale(k, n, coperture):
    """La detrazione dei premi del contribuente k (0 o 1), nell'ordine di legge: ammissibilità, tetti di premio, tetto
    alle spese, 19% ridotto per reddito, avvisi sui 440 euro e sulla capienza. `detrazione` è quella teorica,
    `detrazione_utilizzabile` non supera l'IRPEF lorda e riduce il premio netto; senza reddito_complessivo sono None (un
    reddito dichiarato a zero è un dato). Le letture sono fatti sui premi dichiarati; con i dati d'esempio non vanno
    mostrate (`main`)."""
    p = n["persone"][k]
    conto = premi_nel_tetto(k, coperture)
    tetto, dal_2025 = conto.pop("tetto"), conto.pop("nel_tetto_dal_2025")
    tipi, posto, datore_oltre = conto.pop("tipi"), conto.pop("posto"), conto.pop("datore_oltre")
    dal_2025_min, dal_2025_max = conto.pop("dal_2025_min"), conto.pop("dal_2025_max")
    pagato, nel_tetto, reddito = conto["premio_pagato"], conto["premio_nel_tetto"], p.get("reddito_complessivo")
    proprie = [coperture[x["indice"]] for x in conto["premi"]]
    avvisi, limite = [], None
    if any(x.get("tutela_disabilita_grave") and x["evento"] != "morte" for x in proprie):
        avvisi.append(f"il tetto di {euro(TETTO_DISABILITA_GRAVE)} vale per il solo rischio di morte: le altre coperture con "
                      "tutela_disabilita_grave seguono il tetto del loro evento")
    for massimo in datore_oltre:
        avvisi.append(f"premio_detratto_dal_datore oltre il tetto di {euro(massimo, 2)}: per il posto residuo è contato "
                      "fino al tetto")
    if any(x["evento"] == "non_autosufficienza" for x in proprie):
        avvisi.append("non autosufficienza: il premio è contato supponendo che l'impresa non possa recedere dal contratto "
                      "e che la copertura abbia la durata chiesta dal decreto 22/12/2000 (di regola l'intera vita), condizioni della "
                      "detrazione")
    # senza la data un contratto vale «fino al 2024», fuori dal tetto alle spese: oltre la soglia è il caso non prudente
    if (reddito is not None and reddito > SOGLIA_TETTO_SPESE
            and any(x.get("premio_annuo", 0) > 0 and "stipulata_dal_2025" not in x for x in proprie)):
        avvisi.append("manca stipulata_dal_2025 su un premio: contato come contratto stipulato fino al 2024, fuori dal "
                      "tetto alle spese; se è dal 2025 la detrazione può essere più bassa")
    dopo_spese = detrazione = utilizzabile = None
    if reddito is None:
        if pagato:
            avvisi.append("manca reddito_complessivo: detrazione non calcolata")
    else:
        dopo_spese, limite = nel_tetto, tetto_spese(p)
        riduzione = min(1, max(0, (AZZERAMENTO - reddito) / (AZZERAMENTO - SOGLIA_RIDUZIONE)))
        if limite is not None and dal_2025:
            altri = p.get("altri_oneri_detraibili", 0)
            if altri + dal_2025 > limite:
                # quali spese stanno nel tetto lo sceglie il contribuente (circolare AdE 6/E/2025): qui i premi vanno
                # dopo le altre, quindi la detrazione è quanto il premio aggiunge; l'avviso dà l'altro estremo
                di_prima = nel_tetto - dal_2025
                dopo_spese = di_prima + max(0, min(dal_2025, limite - altri))
                if riduzione:
                    primi = (di_prima + min(dal_2025, limite)) * ALIQUOTA_DETRAZIONE * riduzione
                    avvisi.append("spese oltre il tetto: quali contare lo sceglie il contribuente (circolare AdE 6/E/2025); "
                                  "qui i premi dei contratti dal 2025 sono contati per ultimi, dopo altri_oneri_detraibili: "
                                  f"contati per primi la detrazione sarebbe {euro(primi, 2)}")
            if not altri:
                avvisi.append("tetto alle spese calcolato con altri_oneri_detraibili a zero: con altre spese che "
                              "entrano nel tetto (non le sanitarie, gli investimenti in start-up e PMI innovative, le "
                              "detrazioni forfetarie, i mutui e le rate fino al 2024) la detrazione può essere più bassa")
        if (limite is not None and riduzione and dal_2025_max - dal_2025_min > 0.005
                and p.get("altri_oneri_detraibili", 0) + dal_2025_max > limite):
            avvisi.append("premi oltre il tetto con contratti di prima e dal 2025: la norma non fissa un ordine; qui entrano "
                          "prima quelli con il tetto più basso e, a parità di tetto, in proporzione ai premi. Con un altro "
                          "ordine la detrazione può cambiare")
        detrazione = dopo_spese * ALIQUOTA_DETRAZIONE * riduzione
        if detrazione and reddito > SOGLIA_RIDUZIONE_440:
            avvisi.append(f"reddito oltre {euro(SOGLIA_RIDUZIONE_440)}: il totale delle detrazioni al 19%, spese sanitarie "
                          "escluse, è ridotto di €440, qui non calcolati")
        lorda = irpef_lorda(reddito)
        utilizzabile = min(detrazione, lorda)
        if utilizzabile < detrazione:
            avvisi.append(f"capienza: l'IRPEF lorda è {euro(lorda, 2)}, inferiore alla detrazione, che "
                          + (f"si usa solo per {euro(utilizzabile, 2)}" if utilizzabile else "non si usa"))
        # l'IRPEF lorda non è la capienza: prima dei premi vengono le detrazioni per lavoro o pensione, 1.955 euro ai
        # redditi bassi (lettere a) (art. 13 c. 1 lett. a) e c. 3 lett. a) TUIR → art. 13 D.Lgs. 117/2026; la cifra è
        # in detrazione_lavoro).
        # Lo script non sa il tipo di reddito: avvisa quando possono togliere posto, il numero non cambia. Oltre 15.000 euro
        # conta la detrazione da lavoro a quel reddito, la più alta delle due. altri_oneri_detraibili è una spesa, non una
        # detrazione: nel controllo vale il 19%, come i premi, e solo per la parte dentro il tetto alle spese
        altri = p.get("altri_oneri_detraibili", 0)
        oneri = ALIQUOTA_DETRAZIONE * (altri if limite is None else min(altri, limite))
        if detrazione and lorda - detrazione_lavoro(reddito) - oneri < detrazione:
            avvisi.append("capienza controllata sulla sola IRPEF lorda. Le detrazioni per lavoro o pensione vengono prima di "
                          "quella dei premi: con un reddito basso la detrazione dei premi può essere in tutto o in parte "
                          "inutilizzabile e il premio netto può essere pari al premio pagato"
                          + (". Nel controllo altri_oneri_detraibili sono contati al 19%, come i premi" if oneri else "")
                          + (". Prima vengono anche le detrazioni per familiari a carico, qui non calcolate"
                             if n["a_carico"] or p.get("figli_a_carico") else ""))

    letture = []
    if pagato:
        fuori = conto["premio_ammesso"] - nel_tetto
        if fuori > 0.005:
            letture.append(f"{euro(fuori, 2)} di premio sono oltre il tetto annuo e non danno detrazione")
        incrociati = sum(x.get("premio_annuo", 0) for x in proprie if x["assicurato"] not in (k + 1, FAMILIARE_A_CARICO))
        if incrociati:
            letture.append(f"{euro(incrociati, 2)} di premio sono su una polizza con contraente e assicurato diversi: la "
                           "detrazione spetta se coincidono o se l'altro è un familiare fiscalmente a carico")
        letture.append(f"tetto residuo della persona {k + 1}: {euro(conto['tetto_residuo'], 2)} su {euro(tetto, 2)}"
                       + vale_per(tipi, posto))
        if len(n["persone"]) == 2:
            altro = premi_nel_tetto(1 - k, coperture)
            letture.append(f"il tetto è per ciascun contribuente: tetto residuo della persona {2 - k}: "
                           f"{euro(altro['tetto_residuo'], 2)} su {euro(altro['tetto'], 2)}"
                           + vale_per(altro["tipi"], altro["posto"]))
        if limite is not None and dal_2025:
            letture.append(f"{euro(dal_2025, 2)} di premio vengono da contratti stipulati dal 2025: con un reddito oltre "
                           f"{euro(SOGLIA_TETTO_SPESE)} entrano nel tetto alle spese, qui {euro(limite, 2)}")
    return {**conto, "premio_dopo_tetto_spese": dopo_spese, "detrazione": detrazione,
            "detrazione_utilizzabile": utilizzabile,
            "premio_netto": None if utilizzabile is None else pagato - utilizzabile, "avvisi": avvisi, "letture": letture}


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
                    valida = _booleano if nome in BOOLEANI_PERSONA else _non_negativo
                    valida(f"--from: {chiave}", d[chiave])
                    previdenza[nome] = d[chiave]
        else:
            errore(f"--from: {path} non è il JSON di capitale-umano.py né quello di importa-previdenza.py")
    return cu, previdenza


def unisci_previdenza(dati, previdenza):
    """I dati previdenziali di --from nella persona 1 di --dati, che prevale chiave per chiave."""
    if not previdenza:
        return dati
    persone = dati.get("persone") or [{}]
    return {**dati, "persone": [{**previdenza, **persone[0]}, *persone[1:]]}


def capitale_umano_esempio():
    """Il JSON della lente sul nucleo d'esempio, generato al volo in una cartella temporanea."""
    with tempfile.TemporaryDirectory() as cartella:
        path = os.path.join(cartella, "cu.json")
        r = subprocess.run([sys.executable, os.path.join(CARTELLA, "capitale-umano.py"), "--dati", ESEMPIO_NUCLEO,
                            "--json", path], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            errore(f"capitale-umano.py sull'esempio non è riuscito: {r.stderr.strip()[-500:]}")
        return leggi_capitale_umano(_leggi_json(path, "--from"))


def nome_caso(i, evento):
    return f"persona {i + 1}, {'morte' if evento == 'morte' else 'invalidità'}"


def stampa_testata(dati_esempio, avvisi):
    print("=" * 74)
    print("FABBISOGNO DI PROTEZIONE — chi dipende da ciascun reddito")
    print("=" * 74)
    if dati_esempio:
        print("   (dati d'esempio: passa i tuoi con --from e --dati)")
    for a in avvisi:
        print(f"   ⚠️  {a}")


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
            print(f"   persona {i + 1}: dipendenza dal reddito per {_anni(anni)} da oggi (caso di morte)")


def scomposizione_reddito_perso(riga, coperto, assistenza=""):
    """Da dove viene il fabbisogno di oggi, e quanto ne coprono le coperture dichiarate. `assistenza` è « e
    assistenza» quando i costi di assistenza sono dentro il primo addendo."""
    return (f"perso{assistenza} {euro(riga['perso'])} − INPS {euro(riga['prestazioni'])} − patrimonio {euro(riga['patrimonio'])} "
            f"= {euro(riga['fabbisogno_segno'])}; coperture dichiarate {euro(coperto)}")


def scomposizione_bisogni(riga, coperto, assistenza=""):
    return (f"spese{assistenza} {euro(riga['spese'])} + debiti {euro(riga['debiti'])} + una tantum {euro(riga['una_tantum'])} "
            f"− redditi di chi resta {euro(riga['redditi_di_chi_resta'])} − INPS {euro(riga['prestazioni'])} "
            f"− patrimonio {euro(riga['patrimonio'])} = {euro(riga['fabbisogno_segno'])}; "
            f"coperture dichiarate {euro(coperto)}")


def stampa_fabbisogni(serie, n, coperture, titolo="FABBISOGNO", misura="reddito perso",
                      scomposizione=scomposizione_reddito_perso):
    """Per persona ed evento il fabbisogno di oggi, il picco e la scomposizione di oggi. Il titolo dice se le
    prestazioni INPS sono contate; se lo sono solo per una delle due persone, lo dice la riga dell'altra."""
    senza = [bool(dati_mancanti(p)) for p in n["persone"]]
    print(f"\n{titolo} ({misura}, al {'lordo' if all(senza) else 'netto'} delle prestazioni INPS)")
    for i, evento, righe in serie:
        if not righe:
            print(f"   {nome_caso(i, evento)}: già in pensione, nessun fabbisogno calcolato")
            continue
        picco = max(righe, key=lambda r: r["fabbisogno"])
        quando = "oggi" if picco["t"] == 0 else f"tra {_anni(picco['t'])}"
        print(f"   {nome_caso(i, evento)}: fabbisogno oggi {euro(righe[0]['fabbisogno'])}, "
              f"picco {euro(picco['fabbisogno'])} ({quando})"
              + (", al lordo delle prestazioni INPS" if senza[i] and not all(senza) else ""))
        assiste = evento == "invalidita" and n["persone"][i].get("costi_assistenza_annui", 0) > 0
        print(f"      {scomposizione(righe[0], capitale_coperto(i, evento, 0, coperture), ' e assistenza' if assiste else '')}")


def stampa_confronto(perso, bisogni):
    """La frase sulle due misure, una volta sola, con i casi in cui il fabbisogno di oggi diverge."""
    frasi = {}
    for (i, evento, righe), (_, _, altre) in zip(perso, bisogni):
        frase = confronto_misure(righe[0]["fabbisogno"], altre[0]["fabbisogno"]) if righe else None
        if frase:
            frasi.setdefault(frase, []).append(nome_caso(i, evento).replace(",", ""))
    for frase, casi in frasi.items():
        print(f"   {', '.join(casi)}: {frase}")


def calcola_forme(serie, n, orizzonti, coperture, dati_esempio):
    """Per ogni serie (persona, evento, righe) la sua forma, il gate e la lettura."""
    forme = []
    for i, evento, righe in serie:
        f = forma(righe, [capitale_coperto(i, evento, r["t"], coperture) for r in righe])
        soglia = n["persone"][i]["netto_annuo"] if SOGLIA_FABBISOGNO is None else SOGLIA_FABBISOGNO
        g = gate(righe, f, evento, orizzonti[i], dati_esempio, soglia)
        forme.append((i, evento, f, g, lettura(f, g)))
    return forme


def stampa_tabella(serie, forme, controllo, coperture):
    """Il fabbisogno anno per anno: ogni cinque anni, più gli anni del picco e dell'esaurimento e l'ultimo. Coperto
    e scoperto sono quelli della misura del reddito perso."""
    print("\nANNO PER ANNO (fabbisogno del reddito perso; coperto e scoperto riferiti a questa misura)")
    for j, ((i, evento, righe), (_, _, f, _, _)) in enumerate(zip(serie, forme)):
        if not righe:
            continue
        print(f"   {nome_caso(i, evento)}")
        print(f"      {'Anni':>4}{'Età':>6}{'Fabbisogno':>14}" + (f"{'Bisogni':>14}" if controllo else "")
              + f"{'Coperto':>14}{'Scoperto':>14}")
        anni = {*range(0, len(righe), 5), f["anno_picco"], f["esaurimento"], len(righe) - 1}
        for t in sorted(anni - {None}):
            r = righe[t]
            bisogni = f"{euro(controllo[j][2][t]['fabbisogno']):>14}" if controllo else ""
            print(f"      {t:>4}{r['eta']:>6}{euro(r['fabbisogno']):>14}{bisogni}"
                  f"{euro(capitale_coperto(i, evento, t, coperture)):>14}{euro(f['scoperto'][t]):>14}")


def stampa_forme(forme, titolo, con_lettura=True):
    print(f"\n{titolo}")
    for i, evento, f, g, testo in forme:
        if f["anno_picco"] is None:       # già in pensione: lo dice la riga del fabbisogno
            continue
        nome = nome_caso(i, evento)
        if not f["picco"]:
            print(f"   {nome}: nessun fabbisogno in nessun anno" + ("" if not con_lettura else
                  f"\n      lettura non mostrata: {', '.join(g['motivi'])}"))
            continue
        fine = ("fino alla pensione" if f["esaurimento"] is None else
                f"si esaurisce a {f['eta_esaurimento']} anni")
        andamento = "all'incirca costante" if f["costante"] else f["andamento"]
        print(f"   {nome}: picco a {f['eta_picco']} anni, {fine}, andamento {andamento}")
        primo = f["primo_anno_scoperto"]
        if primo is None:
            print("      nessuno scoperto con le coperture dichiarate")
        else:
            quando = "da oggi" if primo == 0 else f"tra {_anni(primo)}"
            print(f"      scoperto con le coperture dichiarate: {quando} ({euro(f['scoperto'][primo])})")
        if f["scadenza_prima_dell_esaurimento"] is not None:
            print(f"      una copertura dichiarata scade tra {_anni(f['scadenza_prima_dell_esaurimento'])}, prima che "
                  "il fabbisogno si esaurisca")
        if con_lettura:
            print(f"      {testo}" if testo else f"      lettura non mostrata: {', '.join(g['motivi'])}")


def stampa_sensibilita(tabelle):
    print("\nSENSIBILITÀ (picco del reddito perso; con R_F cambiano gli sconti, il patrimonio resta quello del percorso "
          "base: la lente non si riesegue)")
    for i, righe in enumerate(tabelle):
        if not righe:
            continue
        print(f"   {nome_caso(i, righe[0]['evento'])}")
        for r in righe:
            segno = "+" if r["delta"] > 0 else ""
            print(f"      {r['parametro']} {r['variante']}: picco {euro(r['picco'])} ({segno}{euro(r['delta'])})")


def stampa_fisco(conti):
    """Il conto dei contribuenti che pagano un premio."""
    if not any(conto["premio_pagato"] for conto in conti):
        return
    print("\nDETRAZIONE DEI PREMI (per chi li paga, sull'anno)")
    for i, conto in enumerate(conti):
        if not conto["premio_pagato"]:
            continue
        print(f"   persona {i + 1}: pagato {euro(conto['premio_pagato'], 2)}, ammesso {euro(conto['premio_ammesso'], 2)}, "
              f"nel tetto {euro(conto['premio_nel_tetto'], 2)}, tetto residuo {euro(conto['tetto_residuo'], 2)}")
        if conto["detrazione"] is not None:
            teorica, utilizzabile = conto["detrazione"], conto["detrazione_utilizzabile"]
            print(f"      detrazione {euro(teorica, 2)}"
                  + (f", utilizzabile {euro(utilizzabile, 2)}" if utilizzabile < teorica else "")
                  + f", premio al netto {euro(conto['premio_netto'], 2)}")
        for x in conto["premi"]:
            if x["premio"] and not x["ammesso"]:
                print(f"      copertura {x['indice'] + 1}: premio non ammesso: {x['motivo']}")
        for a in conto["avvisi"]:
            print(f"      ⚠️  {a}")
        for x in conto["letture"]:
            print(f"      {x}")


def stampa_ipotesi():
    print("\nIPOTESI")
    for riga in _IPOTESI:
        print(f"   {riga}")


def stampa_nota_incasso():
    print("\nALL'INCASSO")
    for riga in _NOTA_INCASSO:
        print(f"   {riga}")


def evento_json(serie, controllo, forma_, gate_, testo, coperto):
    """Un evento di una persona nel JSON; None senza serie (nessuno a carico, o già in pensione)."""
    if not serie:
        return None
    campi = ("perso", "prestazioni", "patrimonio", "fabbisogno", "fabbisogno_segno")
    return {"oggi": {"reddito_perso": {k: serie[0][k] for k in campi},
                     "bisogni": {k: v for k, v in controllo[0].items() if k not in ("t", "eta")} if controllo else None},
            "serie": [{"t": r["t"], "eta": r["eta"], "fabbisogno": r["fabbisogno"],
                       "fabbisogno_segno": r["fabbisogno_segno"],
                       "fabbisogno_bisogni": controllo[r["t"]]["fabbisogno"] if controllo else None,
                       "coperto": coperto[r["t"]], "scoperto": forma_["scoperto"][r["t"]]} for r in serie],
            "forma": forma_, "gate": gate_, "lettura": testo}


def costruisci_json(n, dati_esempio, serie, forme, controllo, coperture, tabelle, conti, avvisi):
    """Il contenuto di --json."""
    altre = {(i, evento): righe for i, evento, righe in controllo or []}
    eventi = {(i, evento): evento_json(righe, altre.get((i, evento)), f, g, testo,
                                       [capitale_coperto(i, evento, r["t"], coperture) for r in righe])
              for (i, evento, righe), (_, _, f, g, testo) in zip(serie, forme)}
    attive = [p for p in n["persone"] if anni_della_serie(p) > 0]
    return {
        "dati_esempio": dati_esempio,
        "perimetro": {"n_persone": len(n["persone"]), "legame": n["legame"], "a_carico": len(n["a_carico"]),
                      # vero solo se le prestazioni sono stimate per tutti quelli che hanno un fabbisogno
                      "prestazioni_inps": bool(attive) and not any(dati_mancanti(p) for p in attive),
                      "bisogni": controllo is not None},
        "persone": [{"persona": i + 1, "eta": p["eta"], "netto_annuo": p["netto_annuo"],
                     "morte": eventi.get((i, "morte")), "invalidita": eventi.get((i, "invalidita"))}
                    for i, p in enumerate(n["persone"])],
        "sensibilita": [{"persona": i + 1, **r} for i, righe in enumerate(tabelle) for r in righe],
        "fisco": {"contribuenti": [{"persona": k + 1, **conto} for k, conto in enumerate(conti)]},
        "avvisi": avvisi,
        "disclaimer": _DISCLAIMER,
    }


def main():
    args = cli(__doc__.strip().splitlines()[0].split("— ", 1)[1] + "\n\nipotesi:\n  " + "\n  ".join(_IPOTESI),
               spazio=globals(), json="stdout",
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
    n = nucleo(cu, unisci_previdenza(dati, previdenza))
    c = {k: globals()[k] for k in ("QUOTA_CONSUMO_PROPRIO", "QUOTA_PATRIMONIO_DISPONIBILE", "ETA_AUTONOMIA")}
    avvisi += avvisi_prestazioni(n, c)
    if "bisogni" in dati:
        avvisi += avvisi_bisogni(n, c, dati["bisogni"])
    orizzonti = [orizzonte_morte(i, n, c) for i in range(len(n["persone"]))]
    # anche con i file d'esempio passati per percorso: la lente scrive dati_esempio nel suo JSON, qui si guarda --dati
    dati_esempio = bool(cu.get("dati_esempio")) or e_un_esempio(dati, ESEMPIO)
    inps = prestazioni_del_nucleo(n, cu, c)
    serie = [(i, evento, serie_reddito_perso(i, evento, n, cu, c, inps))
             for i in range(len(n["persone"])) for evento in ("morte", "invalidita")
             if evento == "invalidita" or orizzonti[i]]
    coperture = dati.get("coperture", [])
    forme = calcola_forme(serie, n, orizzonti, coperture, dati_esempio)
    controllo = forme_controllo = None
    if "bisogni" in dati:
        controllo = [(i, evento, serie_bisogni(i, evento, n, cu, c, dati["bisogni"], inps)) for i, evento, _ in serie]
        forme_controllo = calcola_forme(controllo, n, orizzonti, coperture, dati_esempio)
    tabelle = [sensibilita(i, n, cu, c) for i in range(len(n["persone"]))]
    conti = [conto_fiscale(k, n, coperture) for k in range(len(n["persone"]))]
    if dati_esempio:
        conti = [{**conto, "letture": []} for conto in conti]

    risultati = costruisci_json(n, dati_esempio, serie, forme, controllo, coperture, tabelle, conti, avvisi)
    if args.json == "-":
        print(json.dumps(risultati, ensure_ascii=False, indent=2))
        return

    stampa_testata(dati_esempio, avvisi)
    stampa_perimetro(n, orizzonti)
    stampa_fabbisogni(serie, n, coperture)
    if controllo is not None:
        stampa_fabbisogni(controllo, n, coperture, "BISOGNI DI CHI RESTA", "misura di controllo", scomposizione_bisogni)
        stampa_confronto(serie, controllo)
    else:
        print("\nmisura dei bisogni non calcolata: servono le spese annue del nucleo (blocco `bisogni`)")
    if any(righe for _, _, righe in serie):
        stampa_tabella(serie, forme, controllo, coperture)
        stampa_forme(forme, "FORMA DEL FABBISOGNO (reddito perso)")
        if forme_controllo is not None:
            stampa_forme(forme_controllo, "FORMA DEL FABBISOGNO (bisogni di chi resta, misura di controllo)", False)
        stampa_sensibilita(tabelle)
        stampa_ipotesi()
    else:
        print("\nnessuna tabella, forma o sensibilità: la serie finisce prima della pensione, e qui sono tutti già in pensione")
    stampa_fisco(conti)
    stampa_nota_incasso()
    print(f"\n{_DISCLAIMER}")

    if args.json:
        scrivi_json(args.json, risultati)


if __name__ == "__main__":
    main()
