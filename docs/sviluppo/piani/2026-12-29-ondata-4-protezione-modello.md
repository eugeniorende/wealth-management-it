# Ondata 4, protezione — modello, script, reference e comando: piano di implementazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `fabbisogno-protezione.py` legge il JSON del capitale umano e stima, per ciascun reddito del nucleo, il fabbisogno in caso di morte e di invalidità totale (due misure), la sua forma nel tempo e il conto della detrazione dei premi; con tre reference, il comando `/protezione` e lo Step 9 della skill.

**Architecture:** Uno script nuovo in `skills/it-pianificazione-obiettivi/assets/`, fatto di funzioni pure (una per grandezza della spec) e di un `main()` che stampa e scrive il JSON. Non importa `capitale-umano.py`: ricalcola i valori attuali dai flussi che la lente scrive nel suo JSON (Task 1) e porta copie delle costanti previdenziali e fiscali, legate agli originali da test di coerenza. Il cruscotto e `it-revisione` sono nel secondo piano (`2026-12-29-ondata-4-protezione-cruscotto.md`).

**Tech Stack:** Python ≥ 3.11, sola libreria standard più `motore_bootstrap` (`cli`, `errore`, `numero`, `euro`, `pct`, `scrivi_json`); runner `tests/run_tests.py` (decoratore `@test`).

**Spec:** `docs/sviluppo/specs/2026-12-29-ondata-4-protezione-design.md` (sotto «spec §N»). Gli esecutori leggono la spec insieme al piano: formule e regole stanno lì, qui ci sono file, nomi, firme, valori dei test.

## Global Constraints

- **La lente non cambia**: nessun numero delle cinque diagnosi, nessuna riga del report di `capitale-umano.py`; nel JSON solo campi aggiunti. I test T15 e O2 esistenti non si toccano.
- **Mai un prodotto, una compagnia, un premio stimato, una raccomandazione**: nessuna uscita contiene «compra», «sottoscrivi», «devi assicurar», «ti consigliamo», «conviene stipulare», né nomi di compagnie o comparatori. Un test di igiene lo vincola (Task 8).
- **Disclaimer** in fondo al report e nel campo `disclaimer` del JSON: «Strumento educativo: non è consulenza finanziaria, assicurativa o fiscale. Il fabbisogno è una stima su ipotesi dichiarate, non l'indicazione di un capitale da assicurare.»
- **Anni da oggi, mai di calendario**: lo script non chiama `datetime`; un test lo vincola (Task 2).
- **Euro di oggi, termini reali, netti.** Flussi a fine anno come nella lente: il flusso dell'anno *k* (da oggi) si sconta di *k* − *t* anni per un evento all'inizio dell'anno *t*.
- **Interfaccia comune**: errori con `errore()` (rc 1), flag ignoto rc 2, formati con `numero()`, `euro()`, `pct()`; tutti i calcoli prima di stampare; persone sempre «persona 1» e «persona 2».
- **Dati normativi**: ogni costante normativa dello script ha la norma nel commento, sta sotto il marcatore `Verificato: 2026-12` solo se riletta sulla fonte primaria durante il Task 9, ed è uguale in ogni copia (test di coerenza). Citazione doppia per ciò che cambia dal 1/1/2027 (spec, Appendice A).
- **Test.** Un gruppo: `python3 -B tests/run_tests.py --only "O4"`. Suite completa: `PLAYWRIGHT_CHROMIUM_EXECUTABLE=/opt/pw-browsers/chromium RICHIEDI_BROWSER=1 RICHIEDI_LIBREOFFICE=1 python3 -B tests/run_tests.py --skip freshness`. Mutanti con `python3 -B`.
- **README dopo ogni test nuovo**: conteggio (`grep -c '^@test' tests/run_tests.py`) e `python3 tests/run_tests.py --tabella-test`.
- **Commit** in italiano, con le due righe di attribuzione della sessione in coda; un commit per task. Branch `claude/dazzling-fermi-p2llx1`; nessuna pull request senza richiesta del proprietario.

## Review Focus

1. **JSON del capitale umano della 0.14.0** (senza `costanti` e senza `proiezione[].persone`): rc 1 con «rigenera il file con `capitale-umano.py --json`», mai un `KeyError`. Test nel Task 2.
2. **Nucleo monoreddito**: una persona nella lente e un `partner` tra le persone a carico; l'orizzonte è l'età finale del partner, la pensione ai superstiti spetta con `legame: coniugi`. Test nei Task 2 e 4.
3. **Persona già in pensione o a un anno dalla pensione**: serie vuota con la riga che lo dice, oppure di un solo anno; nessun indice negativo. Test nel Task 3.
4. **Senza dati previdenziali** (`montante_contributivo` assente): prestazioni a zero, dichiarato in testa, fabbisogno marcato «al lordo delle prestazioni INPS»; nessun errore. Test nel Task 4.
5. **Patrimonio che copre già tutto**: fabbisogno 0 a ogni anno, valore con il segno nel JSON, gate chiuso «sotto la soglia», forma con picco 0 e nessuna divisione per zero. Test nel Task 6.
6. **Premio senza reddito dichiarato**, o reddito 0: il conto fiscale dice che manca `reddito_complessivo` e non stampa una detrazione; nessun `ZeroDivisionError` nel riparto del tetto alle spese. Test nel Task 7.

## File

| File | Responsabilità |
|---|---|
| `skills/it-pianificazione-obiettivi/assets/capitale-umano.py` (modifica) | Campi nuovi del JSON |
| `skills/it-pianificazione-obiettivi/assets/fabbisogno-protezione.py` (nuovo) | Tutto il calcolo e il report |
| `skills/it-pianificazione-obiettivi/assets/esempio-protezione.json` (nuovo) | Dati d'esempio del nucleo di due redditi con un figlio |
| `skills/it-pianificazione-obiettivi/references/fabbisogno-protezione.md` (nuovo) | Metodo |
| `skills/it-pianificazione/references/superstiti-e-invalidita.md` (nuovo) | Norme previdenziali |
| `skills/it-tax-optimization/references/polizze-rischio.md` (nuovo) | Norme fiscali |
| `skills/it-tax-optimization/references/mappa-nuovo-tuir.md` (modifica) | Righe nuove |
| `commands/protezione.md` (nuovo), `skills/it-pianificazione-obiettivi/SKILL.md` (modifica) | Comando e Step 9 |
| `tests/run_tests.py` (modifica) | Test «O4 …», `OBBLIGATI_FRESHNESS` |

Nei test, `FP = asset("it-pianificazione-obiettivi", "fabbisogno-protezione.py")` è una costante di modulo definita in testa ai test O4, accanto a `_cu_sintetico()`.

### Il nucleo sintetico dei test

Quasi tutti i test usano un JSON del capitale umano scritto a mano, a tassi zero, così i valori attesi si ricalcolano a mente. Va in testa ai test O4:

```python
def _cu_sintetico(due=True):
    """JSON del capitale umano a tassi zero: persona 1 di 40 anni, pensione a 45, fine a 50, reddito 30.000 (netto 28.000),
    pensione 10.000; persona 2 uguale con reddito 20.000 (netto 19.000) e pensione 8.000. Portafoglio 20.000 oggi, +10.000 l'anno."""
    def persona(reddito, netto, pensione):
        return {"eta": 40, "eta_pensione": 45, "eta_fine": 50, "pensione_netta": pensione, "netto_annuo": netto,
                "crescita_reale": 0.0, "nu": 0.0, "frazione_lavorata": 1.0, "_reddito": reddito}
    pp = [persona(30_000, 28_000, 10_000)] + ([persona(20_000, 19_000, 8_000)] if due else [])
    righe = []
    for k in range(11):
        righe.append({"eta": 40 + k, "portafoglio": 20_000 + 10_000 * k, "persone": [
            {"HC": p["_reddito"] * max(5 - k, 0), "PP": p["pensione_netta"] * min(5, 10 - k),
             "reddito": p["_reddito"] if 1 <= k <= 5 else 0, "fondo": 5_000, "tfr": 5_000} for p in pp]})
    return {"dati_esempio": False, "costanti": {"R_F": 0.0, "NU_PENSIONE": 0.0}, "n_persone": len(pp),
            "persone": [{k: v for k, v in p.items() if k != "_reddito"} for p in pp],
            "bilancio": {}, "esposizione_totale": 0.0, "proiezione": righe}
```

Valori che ne discendono per la persona 1 con `legame: coniugi`, senza dati previdenziali, `c = 0,25`: perso in caso di morte `0,75 × (30.000 × (5 − t) + 50.000)`; patrimonio disponibile `20.000 + 10.000 t + 10.000`; **serie della morte, t = 0…4: 120.000, 87.500, 55.000, 22.500, −10.000**; **serie dell'invalidità: 170.000, 130.000, 90.000, 50.000, 10.000**.

---

### Task 1: La lente scrive nel JSON i campi che servono

**Files:**
- Modify: `skills/it-pianificazione-obiettivi/assets/capitale-umano.py` (`proiezione`, costruzione del JSON in `main()`)
- Test: `tests/run_tests.py`

**Interfaces:**
- Produces (spec §8.1), nel JSON di `capitale-umano.py`: `costanti: {"R_F": float, "NU_PENSIONE": float}`; in ogni elemento di `persone`: `eta`, `eta_pensione`, `eta_fine`, `pensione_netta`, `netto_annuo`, `crescita_reale`, `nu`, `frazione_lavorata`; in ogni riga di `proiezione`: `persone`, lista di `{"HC", "PP", "reddito", "fondo", "tfr"}`, dove `reddito` alla riga *k* è `(netto + TFR + contributo del datore) × (1 + g)^k × frazione_lavorata` per 1 ≤ *k* ≤ anni alla pensione e 0 altrimenti (anche alla riga 0).

- [ ] **Step 1: test che fallisce**

```python
@test("O4 lente: il JSON porta costanti, dati per persona e flussi annui; report e numeri di prima invariati")
def t_o4_lente_campi():
    CU = asset("it-pianificazione-obiettivi", "capitale-umano.py")
    m = carica_modulo(CU)
    for esempio, n in (("esempio-capitale-umano.json", 1), ("esempio-capitale-umano-nucleo.json", 2)):
        tmp = tempfile.mkdtemp()
        rc, out = run_script(CU, "--dati", asset("it-pianificazione-obiettivi", esempio), "--json", "cu.json", cwd=tmp)
        assert rc == 0, out[-300:]
        d = json.load(open(os.path.join(tmp, "cu.json"), encoding="utf-8"))
        assert d["costanti"] == {"R_F": m.R_F, "NU_PENSIONE": m.NU_PENSIONE}
        assert len(d["persone"]) == n
        for i, p in enumerate(d["persone"]):
            for k in ("eta", "eta_pensione", "eta_fine", "pensione_netta", "netto_annuo", "crescita_reale", "nu", "frazione_lavorata"):
                assert k in p, k
            N = p["eta_pensione"] - p["eta"]
            flussi = [r["persone"][i]["reddito"] for r in d["proiezione"]]
            assert flussi[0] == 0 and all(f > 0 for f in flussi[1:N + 1]) and all(f == 0 for f in flussi[N + 1:])
            # i flussi, scontati come nella lente, ridanno il capitale umano del bilancio
            hc = sum(f / (1 + m.R_F + p["nu"]) ** k for k, f in enumerate(flussi))
            assert abs(hc - d["bilancio"]["persone"][i]["HC"]) < 0.01, (hc, d["bilancio"]["persone"][i]["HC"])
            assert d["proiezione"][0]["persone"][i]["HC"] == d["bilancio"]["persone"][i]["HC"]
        assert all(abs(sum(x["HC"] for x in r["persone"]) - r["HC"]) < 0.01 for r in d["proiezione"])
```

- [ ] **Step 2:** `python3 -B tests/run_tests.py --only "O4 lente"` → FAIL con `KeyError: 'costanti'`.
- [ ] **Step 3:** aggiungere i campi in `proiezione()` e nel dizionario del JSON in `main()`, senza toccare le chiavi esistenti né le righe stampate.
- [ ] **Step 4:** `python3 -B tests/run_tests.py --only "O4 lente"` → PASS; `--only T15` e `--only "O2"` → tutti PASS (la lente non è cambiata); `--only cruscotto` → PASS (il cruscotto ignora i campi nuovi).
- [ ] **Step 5:** commit `feat: la lente del capitale umano scrive nel JSON costanti e flussi per persona (ondata 4)`.

---

### Task 2: Ingresso, perimetro e orizzonte di dipendenza

**Files:**
- Create: `skills/it-pianificazione-obiettivi/assets/fabbisogno-protezione.py`, `skills/it-pianificazione-obiettivi/assets/esempio-protezione.json`
- Test: `tests/run_tests.py`

**Interfaces:**
- Consumes: il JSON del Task 1.
- Produces:
  - costanti di scenario (`--set`): `QUOTA_CONSUMO_PROPRIO = 0.25`, `ETA_AUTONOMIA = 26`, `QUOTA_PATRIMONIO_DISPONIBILE = 1.0`, `SOGLIA_FABBISOGNO = None` (None: un anno di `netto_annuo` della persona), `ETA_FINE_A_CARICO = 90`;
  - `leggi_capitale_umano(d: dict) -> dict`: valida la presenza dei campi del Task 1 e ritorna `d`; se mancano, `errore()` con «rigenera il file con capitale-umano.py --json»;
  - `leggi_dati(path: str | None) -> dict`: il JSON di `--dati` validato; chiavi ammesse al primo livello `legame`, `a_carico`, `persone`, `bisogni`, `coperture` (spec §5.1, §5.3, §6, §7); `persone[i]` con `consumo_proprio`, `montante_contributivo`, `anzianita_contributiva`, `ral`, `gestione`, `contributi_solo_dal_1996`, `reddito_imponibile`, `reddito_complessivo`, `figli_a_carico`, `figlio_con_disabilita`, `altri_oneri_detraibili`, `costi_assistenza_annui`;
  - `chiavi_sconosciute(dati: dict) -> list[str]`;
  - `nucleo(cu: dict, dati: dict) -> dict`: `{"persone": [...], "legame": str | None, "a_carico": [...], "partner_di": {i: dict | None}}`, dove il partner della persona *i* è l'altra persona della lente oppure il `partner` a carico, con `eta`, `eta_fine`, `reddito_imponibile`;
  - `orizzonte_morte(i: int, n: dict) -> int | None`: anni da oggi fino alla fine della dipendenza dal reddito *i* (spec §5.1); `None` se nessuno dipende.
- Errori (rc 1): `legame` assente con un partner; `legame` presente senza partner; due `partner`; un `partner` con due persone nella lente; `tipo` fuori da `partner`, `figlio`, `altro`; `studi` fuori da `scuola`, `universita`, `nessuno`; età negative o non numeriche; `persone` di `--dati` più lunga delle persone della lente.

- [ ] **Step 1: test che falliscono**

```python
def _n(mod, a_carico=(), legame=None, due=False, persone=None):
    dati = {"a_carico": list(a_carico)} | ({"legame": legame} if legame else {}) | ({"persone": persone} if persone else {})
    return mod.nucleo(mod.leggi_capitale_umano(_cu_sintetico(due)), dati)

@test("O4 protezione: orizzonte di dipendenza per partner, figli, inabile, altro; nessuno a carico")
def t_o4_orizzonte():
    mod = carica_modulo(FP)
    assert mod.orizzonte_morte(0, _n(mod)) is None                                              # sola, nessuno a carico
    assert mod.orizzonte_morte(0, _n(mod, due=True, legame="coniugi")) == 10                    # partner della lente: 50 − 40
    assert mod.orizzonte_morte(0, _n(mod, [{"tipo": "partner", "eta": 38}], "conviventi")) == 52  # 90 − 38
    assert mod.orizzonte_morte(0, _n(mod, [{"tipo": "partner", "eta": 38, "eta_fine": 60}], "coniugi")) == 22
    assert mod.orizzonte_morte(0, _n(mod, [{"tipo": "figlio", "eta": 20}, {"tipo": "figlio", "eta": 10}])) == 16
    assert mod.orizzonte_morte(0, _n(mod, [{"tipo": "figlio", "eta": 30}])) == 0                # già autonomo
    assert mod.orizzonte_morte(0, _n(mod, [{"tipo": "figlio", "eta": 30, "inabile": True}])) == 60
    assert mod.orizzonte_morte(0, _n(mod, [{"tipo": "altro", "eta": 70, "fino_a_eta": 85}])) == 15
    assert mod.orizzonte_morte(0, _n(mod, [{"tipo": "altro", "eta": 70}])) == 20

@test("O4 protezione: ingresso validato, JSON della lente di prima rifiutato con il rimedio, nessuna data di oggi")
def t_o4_ingresso():
    tmp = tempfile.mkdtemp()
    cu = _scrivi_json(os.path.join(tmp, "cu.json"), _cu_sintetico())
    vecchio = _cu_sintetico(); del vecchio["costanti"]
    for r in vecchio["proiezione"]:
        del r["persone"]
    rc, out = run_script(FP, "--from", _scrivi_json(os.path.join(tmp, "v.json"), vecchio), cwd=tmp)
    assert rc == 1 and "ERRORE:" in out and "capitale-umano.py --json" in out and "Traceback" not in out, out[-300:]
    for cattivo, atteso in (({"a_carico": []}, "legame"),                                       # due persone senza legame
                            ({"legame": "sposati"}, "legame"),
                            ({"legame": "coniugi", "a_carico": [{"tipo": "partner", "eta": 40}]}, "partner"),
                            ({"legame": "coniugi", "a_carico": [{"tipo": "nonno", "eta": 80}]}, "tipo"),
                            ({"legame": "coniugi", "a_carico": [{"tipo": "figlio", "eta": 5, "studi": "liceo"}]}, "studi"),
                            ({"legame": "coniugi", "persone": [{}, {}, {}]}, "persone")):
        rc, out = run_script(FP, "--from", cu, "--dati", _scrivi_json(os.path.join(tmp, "d.json"), cattivo), cwd=tmp)
        assert rc == 1 and "ERRORE:" in out and atteso in out and "Traceback" not in out, (cattivo, out[-300:])
    rc, out = run_script(FP, "--from", cu, "--dati", _scrivi_json(os.path.join(tmp, "d.json"), {"legame": "coniugi", "polizze": []}), cwd=tmp)
    assert rc == 0 and "polizze" in out and "non riconosciut" in out, out[-400:]
    assert run_script(FP, "--help")[0] == 0 and run_script(FP, "--boh")[0] == 2
    sorgente = open(FP, encoding="utf-8").read()
    assert "datetime" not in sorgente
```

- [ ] **Step 2:** `--only "O4 protezione"` → FAIL (file assente).
- [ ] **Step 3:** scrivere lo script con docstring nello stile di `capitale-umano.py` (cosa fa, formule della spec §5.2, uso, «ONESTÀ METODOLOGICA» con i limiti della spec §13), le costanti, le funzioni dell'Interfaces e un `main()` che per ora stampa il perimetro: persone, legame, persone a carico, orizzonte per ciascun reddito, la riga «nessuna persona dipende da questo reddito: nessun fabbisogno in caso di morte» quando l'orizzonte è `None`, gli avvisi sulle chiavi non riconosciute. `cli()` con `json=True` e l'argomento `--dati`; `--from` riconosce il JSON della lente dalla chiave `proiezione` e quello di `importa-previdenza.py` dalle chiavi `montante_attuale`, `ral_attuale`, `anzianita_contributiva`, che valgono per la persona 1 come `montante_contributivo`, `ral`, `anzianita_contributiva` (precedenza `--dati` > `--from`). Senza `--from` e senza `--dati`: genera il JSON della lente lanciando `capitale-umano.py --dati esempio-capitale-umano-nucleo.json --json` in una cartella temporanea, legge `esempio-protezione.json` e marca `dati_esempio`.
- [ ] **Step 4:** `esempio-protezione.json`: `_nota` che dichiara i dati di fantasia; `legame: "coniugi"`; un figlio di 6 anni con `studi: "universita"`; per le due persone montante, anzianità, RAL, gestione `fpld`, redditi; `bisogni` con spese 36.000, un debito di 120.000 per 20 anni, una tantum 10.000; una copertura per la persona 1 (`morte`, capitale 150.000, 15 anni residui, premio 420, stipulata dal 2025) e una intestata alla persona 2 sulla vita della persona 1 (premio 300), che mostra l'intestazione senza detrazione.
- [ ] **Step 5:** `--only "O4 protezione"` → PASS. Commit `feat: fabbisogno-protezione.py, ingresso, perimetro e orizzonte di dipendenza (ondata 4)`.

---

### Task 3: Reddito perso e patrimonio disponibile, anno per anno

**Files:** Modify `fabbisogno-protezione.py`; Test `tests/run_tests.py`

**Interfaces:**
- Consumes: `nucleo()`, `orizzonte_morte()`.
- Produces:
  - `flussi_persona(p: dict, righe: list) -> tuple[list[float], list[float]]`: redditi da lavoro e pensioni per anno da oggi, indice 0 … `eta_fine − eta`; i redditi vengono da `proiezione[k].persone[i].reddito`, le pensioni da `pensione_netta` per *k* da anni alla pensione + 1 fino a `eta_fine − eta`;
  - `valore_da(flussi: list[float], t: int, tasso: float, fino_a: int | None = None) -> float`: `Σ_{k=t+1..min(len−1, fino_a)} flussi[k] / (1 + tasso)^(k−t)`;
  - `patrimonio_disponibile(i: int, t: int, cu: dict, quota: float) -> float`: `quota × proiezione[t].portafoglio + fondo_i + tfr_i` (spec §5.4);
  - `serie_reddito_perso(i: int, evento: str, n: dict, cu: dict, c: dict, prestazioni=None) -> list[dict]`, `evento` in `("morte", "invalidita")`: una riga per *t* = 0 … anni alla pensione − 1 con `t`, `eta`, `perso` (per la morte già moltiplicato per 1 − c e tagliato all'orizzonte; per l'invalidità intero, più i costi di assistenza), `prestazioni` (0 finché `prestazioni` è `None`: lo riempie il Task 4), `patrimonio`, `fabbisogno_segno`, `fabbisogno` (`max(0, …)`). Lista vuota per chi è già in pensione, e per la morte quando l'orizzonte è `None`. `c` è il dizionario delle costanti risolte (`--set` e `consumo_proprio` per persona).
- Sconti: redditi a `R_F + nu` della persona, pensioni a `R_F + NU_PENSIONE`, costi di assistenza a `R_F`.

- [ ] **Step 1: test che falliscono**

```python
@test("O4 protezione: reddito perso e patrimonio a tassi zero, valori chiusi; taglio all'orizzonte; pensionati; tassi veri uguali alla lente")
def t_o4_reddito_perso():
    mod = carica_modulo(FP)
    cu = mod.leggi_capitale_umano(_cu_sintetico())
    n = mod.nucleo(cu, {"legame": "coniugi"})
    c = {"QUOTA_CONSUMO_PROPRIO": 0.25, "QUOTA_PATRIMONIO_DISPONIBILE": 1.0, "ETA_AUTONOMIA": 26}
    m = mod.serie_reddito_perso(0, "morte", n, cu, c)
    assert [r["fabbisogno_segno"] for r in m] == [120_000, 87_500, 55_000, 22_500, -10_000]
    assert [r["fabbisogno"] for r in m][-1] == 0 and [r["eta"] for r in m] == [40, 41, 42, 43, 44]
    assert m[0]["perso"] == 150_000 and m[0]["patrimonio"] == 30_000 and m[0]["prestazioni"] == 0
    v = mod.serie_reddito_perso(0, "invalidita", n, cu, c)
    assert [r["fabbisogno_segno"] for r in v] == [170_000, 130_000, 90_000, 50_000, 10_000]
    assert mod.serie_reddito_perso(0, "morte", n, cu, dict(c, QUOTA_PATRIMONIO_DISPONIBILE=0.5))[0]["patrimonio"] == 20_000
    assert mod.serie_reddito_perso(0, "morte", n, cu, dict(c, QUOTA_CONSUMO_PROPRIO=1.0))[0]["perso"] == 0
    # soli figli: un figlio di 23 anni tiene l'orizzonte a 3 anni, quindi si perdono 3 anni di reddito e nessuna pensione
    solo = mod.leggi_capitale_umano(_cu_sintetico(due=False))
    nf = mod.nucleo(solo, {"a_carico": [{"tipo": "figlio", "eta": 23}]})
    assert mod.serie_reddito_perso(0, "morte", nf, solo, c)[0]["perso"] == 0.75 * 90_000
    assert mod.serie_reddito_perso(0, "morte", nf, solo, c)[3]["perso"] == 0          # dal terzo anno nessuno dipende più
    # invariante: un figlio in più non riduce il reddito perso al lordo delle prestazioni
    n2 = mod.nucleo(solo, {"a_carico": [{"tipo": "figlio", "eta": 23}, {"tipo": "figlio", "eta": 12}]})
    assert mod.serie_reddito_perso(0, "morte", n2, solo, c)[0]["perso"] >= mod.serie_reddito_perso(0, "morte", nf, solo, c)[0]["perso"]
    # nessuno a carico: niente morte, invalidità sull'intera vita
    n0 = mod.nucleo(solo, {})
    assert mod.serie_reddito_perso(0, "morte", n0, solo, c) == []
    assert mod.serie_reddito_perso(0, "invalidita", n0, solo, c)[0]["perso"] == 200_000
    # costi di assistenza: 2.000 l'anno per 10 anni, a tasso zero
    na = mod.nucleo(solo, {"persone": [{"costi_assistenza_annui": 2_000}]})
    assert mod.serie_reddito_perso(0, "invalidita", na, solo, c)[0]["perso"] == 220_000
    # già in pensione, e a un anno dalla pensione
    vecchia = _cu_sintetico(due=False); vecchia["persone"][0]["eta_pensione"] = 40
    assert mod.serie_reddito_perso(0, "invalidita", mod.nucleo(vecchia, {}), vecchia, c) == []
    quasi = _cu_sintetico(due=False); quasi["persone"][0]["eta_pensione"] = 41
    assert len(mod.serie_reddito_perso(0, "invalidita", mod.nucleo(quasi, {}), quasi, c)) == 1

@test("O4 protezione: sul JSON vero della lente, senza taglio, capitale umano e pensione all'anno 0 sono quelli del bilancio")
def t_o4_coerenza_lente():
    mod = carica_modulo(FP)
    tmp = tempfile.mkdtemp()
    rc, out = run_script(asset("it-pianificazione-obiettivi", "capitale-umano.py"), "--dati",
                         asset("it-pianificazione-obiettivi", "esempio-capitale-umano-nucleo.json"), "--json", "cu.json", cwd=tmp)
    assert rc == 0, out[-300:]
    cu = mod.leggi_capitale_umano(json.load(open(os.path.join(tmp, "cu.json"), encoding="utf-8")))
    for i, p in enumerate(cu["persone"]):
        lav, pens = mod.flussi_persona(p, cu["proiezione"])
        b = cu["bilancio"]["persone"][i]
        assert abs(mod.valore_da(lav, 0, cu["costanti"]["R_F"] + p["nu"]) - b["HC"]) < 0.01
        assert abs(mod.valore_da(pens, 0, cu["costanti"]["R_F"] + cu["costanti"]["NU_PENSIONE"]) - b["PP"]) < 0.01
```

- [ ] **Step 2:** `--only "O4 protezione"` → i due test FAIL con `AttributeError`.
- [ ] **Step 3:** implementare le quattro funzioni.
- [ ] **Step 4:** `--only "O4 protezione"` → PASS. Commit `feat: reddito perso e patrimonio disponibile anno per anno (ondata 4)`.

---

### Task 4: Pensione ai superstiti e pensione di inabilità

**Files:** Modify `fabbisogno-protezione.py`; Test `tests/run_tests.py`

**Interfaces:**
- Costanti normative, ciascuna con la norma nel commento (spec, Appendice A.1): `TRATTAMENTO_MINIMO_ANNUO = 7_954.05`; `FASCE_CUMULO = ((3, 0.25), (4, 0.40), (5, 0.50))`; `ETA_COEFF_MINIMA = 57`; `ANNI_REQUISITO = 5`; `ETA_MAGGIORAZIONE = 60`; `ANZIANITA_MASSIMA = 40`; `SOGLIA_QUOTA_FIGLIO = 8_500`; copie da `proiezione-inps.py`: `COEFF_VIGENTI`, `PIL_REALE`, `RIDUZIONE_COEFF_ANNUA`, `MASSIMALE_CONTRIBUTIVO`, `ALIQUOTA_COMPUTO` (per `fpld`) e l'aliquota della Gestione Separata citata nel suo commento (`ALIQUOTA_COMPUTO_SEPARATA`); copie da `netto-pensione.py`: `SCAGLIONI`, `ADDIZIONALE_REGIONALE`, `ADDIZIONALE_COMUNALE`, `irpef_lorda`, `detrazione_pensione`, `detrazione_lavoro`.
- Produces:
  - `figlio_avente_diritto(eta: float, studi: str, inabile: bool) -> bool`: minorenne; fino a 21 con `scuola`; fino a 26 con `universita`; sempre se inabile;
  - `aliquota_superstiti(coniuge: bool, n_figli: int) -> float`;
  - `montante_a(p: dict, t: int) -> float`: formula di `proietta()` di `proiezione-inps.py` con la `crescita_reale` della persona;
  - `coefficiente_a(eta: float, t: int) -> float`: coefficiente vigente all'età `max(eta, 57)`, ridotto per *t* anni come fa `proiezione-inps.py`;
  - `riduzione_cumulo(pensione: float, reddito: float) -> float`: la riduzione della Tabella F su una pensione annua lorda, dato il reddito del superstite; applica nell'ordine la fascia, il tetto «non oltre il reddito» (Corte cost. 162/2022) e la salvaguardia: la pensione ridotta non scende sotto `soglia della fascia + pensione alla percentuale della fascia precedente − reddito`;
  - `netto_pensione(lorda: float, altro_reddito: float = 0.0) -> float`: differenza d'imposta (IRPEF con detrazioni e addizionali) tra `altro_reddito + lorda` e `altro_reddito`; con `altro_reddito == 0` coincide con `netto_pensionato()` di `netto-pensione.py`;
  - `flussi_superstiti(i: int, t: int, n: dict) -> list[float]`: i netti annui dall'anno *t* + 1 all'orizzonte, ricalcolando ogni anno figli aventi diritto, aliquota, cumulo (nessuno finché c'è un figlio avente diritto), quota del coniuge al netto e quote dei figli al lordo (spec §6.1); lista di zeri se mancano i dati previdenziali, se l'anzianità all'anno *t* è sotto `ANNI_REQUISITO`, o se ci sono solo `altro`;
  - `pensione_inabilita(i: int, t: int, n: dict) -> tuple[float, float]`: lorda e netta annua (spec §6.2); `(0.0, 0.0)` senza dati o sotto il requisito;
  - `prestazioni(i: int, evento: str, t: int, n: dict, cu: dict) -> float`: valore attuale a `R_F + NU_PENSIONE` (superstiti fino all'orizzonte; inabilità fino a `eta_fine`), da passare a `serie_reddito_perso`;
  - `avvisi_prestazioni(n: dict) -> list[str]`: dati mancanti, requisito non raggiunto, quota di un figlio oltre `SOGLIA_QUOTA_FIGLIO`, conviventi, indennità una tantum non calcolata, maggiorazione fuori dal marcatore se l'aliquota non è verificata (Task 9).

- [ ] **Step 1: test che falliscono**

```python
@test("O4 superstiti: aliquote, figli aventi diritto, cumulo con salvaguardia e tetto della Corte, conviventi, requisito")
def t_o4_superstiti():
    mod = carica_modulo(FP)
    al = mod.aliquota_superstiti
    assert [al(True, 0), al(True, 1), al(True, 2), al(True, 5)] == [0.60, 0.80, 1.00, 1.00]
    assert [al(False, 0), al(False, 1), al(False, 2), al(False, 3)] == [0.0, 0.70, 0.80, 1.00]
    f = mod.figlio_avente_diritto
    assert f(17, "nessuno", False) and not f(18, "nessuno", False)
    assert f(20, "scuola", False) and not f(21, "scuola", False)
    assert f(25, "universita", False) and not f(26, "universita", False) and f(40, "nessuno", True)
    rc = mod.riduzione_cumulo
    P = 2_491.80
    assert rc(P, 20_000) == 0
    assert abs(rc(P, 25_000) - 622.95) < 0.01                                # 25% oltre 23.862,15
    assert abs(rc(P, 23_900) - 37.85) < 0.01                                 # salvaguardia: 23.862,15 + P − 23.900 = 2.453,95
    assert abs(rc(100_000, 40_000) - 40_000) < 0.01                          # 50% sarebbe 50.000: non oltre il reddito
    assert abs(rc(P, 33_000) - 0.40 * P) < 0.01 and abs(rc(P, 45_000) - 0.50 * P) < 0.01
    # coefficiente dei 57 anni sotto quell'età, senza riduzione all'anno 0
    assert mod.coefficiente_a(40, 0) == mod.COEFF_VIGENTI[57] == 0.04153
    cu = mod.leggi_capitale_umano(_cu_sintetico())
    prev = {"montante_contributivo": 100_000, "anzianita_contributiva": 15, "ral": 30_000, "gestione": "fpld", "reddito_imponibile": 0}
    def flussi(legame, a_carico=(), reddito2=0, **altro):
        d = {"legame": legame, "a_carico": list(a_carico), "persone": [dict(prev, **altro), {"reddito_imponibile": reddito2}]}
        return mod.flussi_superstiti(0, 0, mod.nucleo(cu, d))
    lorda = 100_000 * 0.04153
    assert abs(flussi("coniugi")[0] - mod.netto_pensione(0.60 * lorda)) < 0.01
    assert abs(flussi("coniugi", reddito2=25_000)[0]
               - mod.netto_pensione(0.60 * lorda - mod.riduzione_cumulo(0.60 * lorda, 25_000), 25_000)) < 0.01
    con_figlio = flussi("coniugi", [{"tipo": "figlio", "eta": 15}], reddito2=25_000)
    assert abs(con_figlio[0] - (mod.netto_pensione(0.60 * lorda, 25_000) + 0.20 * lorda)) < 0.01   # nessun cumulo, quota del figlio al lordo
    assert con_figlio[1] > con_figlio[2]                                     # il terzo anno il figlio ha 18 anni ed esce: da 80% a 60%, torna il cumulo
    assert flussi("conviventi") == [0.0] * 10
    assert abs(flussi("conviventi", [{"tipo": "figlio", "eta": 15}])[0] - 0.70 * lorda) < 0.01
    assert flussi("coniugi", anzianita_contributiva=3)[0] == 0               # sotto i 5 anni
    assert mod.flussi_superstiti(0, 0, mod.nucleo(cu, {"legame": "coniugi"})) == [0.0] * 10        # senza dati previdenziali

@test("O4 inabilità: maggiorazione fino ai 60 anni entro 40 di anzianità, coefficiente dei 57, netto come netto-pensione.py")
def t_o4_inabilita():
    mod = carica_modulo(FP)
    cu = mod.leggi_capitale_umano(_cu_sintetico(due=False))
    def inab(**altro):
        p = dict({"montante_contributivo": 100_000, "anzianita_contributiva": 15, "ral": 30_000, "gestione": "fpld"}, **altro)
        return mod.pensione_inabilita(0, 0, mod.nucleo(cu, {"persone": [p]}))
    lorda, netta = inab()
    assert abs(lorda - (100_000 + 20 * 0.33 * 30_000) * 0.04153) < 0.01      # 20 anni ai 60: 12.375,94
    assert abs(inab(anzianita_contributiva=30)[0] - (100_000 + 10 * 0.33 * 30_000) * 0.04153) < 0.01   # tetto dei 40 anni
    assert inab(anzianita_contributiva=4) == (0.0, 0.0)
    N = carica_modulo(asset("it-pianificazione", "netto-pensione.py"))
    assert abs(netta - N.netto_pensionato(lorda, N.ADDIZIONALE_REGIONALE, N.ADDIZIONALE_COMUNALE)[0]) < 0.01

@test("O4 coerenza: coefficienti, massimale, PIL, scaglioni e detrazioni dello script uguali a proiezione-inps.py e netto-pensione.py")
def t_o4_coerenza_costanti():
    mod = carica_modulo(FP)
    I, N = carica_modulo(asset("it-pianificazione", "proiezione-inps.py")), carica_modulo(asset("it-pianificazione", "netto-pensione.py"))
    for nome in ("COEFF_VIGENTI", "PIL_REALE", "RIDUZIONE_COEFF_ANNUA", "MASSIMALE_CONTRIBUTIVO", "ALIQUOTA_COMPUTO"):
        assert getattr(mod, nome) == getattr(I, nome), nome
    for nome in ("SCAGLIONI", "ADDIZIONALE_REGIONALE", "ADDIZIONALE_COMUNALE"):
        assert getattr(mod, nome) == getattr(N, nome), nome
    for r in (0, 8_000, 20_000, 40_000, 80_000):
        assert mod.irpef_lorda(r) == N.irpef_lorda(r) and mod.detrazione_pensione(r) == N.detrazione_pensione(r)
    assert abs(mod.montante_a({"montante_contributivo": 50_000, "ral": 30_000, "crescita_reale": I.CRESCITA_REALE_RAL, "gestione": "fpld"}, 10)
               - I.proietta(50_000, 30_000, I.CRESCITA_REALE_RAL, I.PIL_REALE, 10, 1)[0]) < 0.01
```

Se `netto_pensionato` ritorna una tupla diversa da quella usata qui, adattare l'indice nel test, non la funzione.

- [ ] **Step 2:** `--only "O4"` → i tre test FAIL con `AttributeError`.
- [ ] **Step 3:** implementare costanti e funzioni; `main()` passa `prestazioni` a `serie_reddito_perso` e stampa gli avvisi; senza dati previdenziali la testata dice «fabbisogno al lordo delle prestazioni INPS».
- [ ] **Step 4:** aggiungere a `t_o4_reddito_perso` le due asserzioni di integrazione: con i dati previdenziali `m[0]["prestazioni"] > 0` e `m[0]["fabbisogno_segno"] == 120_000 − m[0]["prestazioni"]`; con `conviventi` il fabbisogno all'anno 0 è maggiore che con `coniugi`.
- [ ] **Step 5:** `--only "O4"` → PASS. Commit `feat: pensione ai superstiti e di inabilità nel fabbisogno (ondata 4)`.

---

### Task 5: Misura di controllo, i bisogni di chi resta

**Files:** Modify `fabbisogno-protezione.py`; Test `tests/run_tests.py`

**Interfaces:**
- Produces: `serie_bisogni(i: int, evento: str, n: dict, cu: dict, c: dict, bisogni: dict, prestazioni=None) -> list[dict]`, stesse righe di `serie_reddito_perso` con in più `spese`, `debiti`, `una_tantum`, `redditi_di_chi_resta` (spec §5.3). `debiti_residui(debiti: list, t: int) -> float` in linea retta. Componenti del nucleo = persone della lente + persone a carico; `quota_spese_persona` default `1 / (componenti + 1)`; la quota di un figlio esce a `ETA_AUTONOMIA`. Spese e debiti scontati a `R_F`.
- `confronto_misure(f1: float, f2: float) -> str | None`: la frase della spec §5.3 se le due differiscono di oltre il 30% della più alta.

- [ ] **Step 1: test che fallisce**

```python
@test("O4 protezione: bisogni di chi resta a tassi zero, debiti in linea retta, figli che escono, confronto tra le misure")
def t_o4_bisogni():
    mod = carica_modulo(FP)
    cu = mod.leggi_capitale_umano(_cu_sintetico())
    n = mod.nucleo(cu, {"legame": "coniugi"})
    c = {"QUOTA_CONSUMO_PROPRIO": 0.25, "QUOTA_PATRIMONIO_DISPONIBILE": 1.0, "ETA_AUTONOMIA": 26}
    b = {"spese_annue": 24_000, "debiti": [{"residuo": 50_000, "anni_residui": 10}], "spese_una_tantum": 5_000}
    r = mod.serie_bisogni(0, "morte", n, cu, c, b)[0]
    # spese 24.000 × 2/3 × 10 anni; redditi di chi resta 5 × 20.000 + 5 × 8.000; patrimonio 30.000
    assert (r["spese"], r["debiti"], r["una_tantum"], r["redditi_di_chi_resta"], r["patrimonio"]) == (160_000, 50_000, 5_000, 140_000, 30_000)
    assert r["fabbisogno_segno"] == 45_000
    assert mod.debiti_residui(b["debiti"], 4) == 30_000 and mod.debiti_residui(b["debiti"], 12) == 0
    v = mod.serie_bisogni(0, "invalidita", n, cu, c, b)[0]
    assert v["spese"] == 240_000                                           # spese intere fino all'età finale della persona
    assert mod.serie_bisogni(0, "morte", n, cu, c, dict(b, quota_spese_persona=0.5))[0]["spese"] == 120_000
    assert "30%" in mod.confronto_misure(120_000, 45_000) and mod.confronto_misure(100_000, 90_000) is None
    assert mod.confronto_misure(0, 0) is None
```

- [ ] **Step 2:** FAIL. **Step 3:** implementare; `main()` calcola la misura solo se `--dati` ha `bisogni`, altrimenti stampa «misura dei bisogni non calcolata: servono le spese annue del nucleo (blocco `bisogni`)». **Step 4:** PASS. **Step 5:** commit `feat: misura dei bisogni di chi resta (ondata 4)`.

---

### Task 6: Forma della copertura, scoperto, gate e sensibilità

**Files:** Modify `fabbisogno-protezione.py`; Test `tests/run_tests.py`

**Interfaces:**
- Produces:
  - `capitale_coperto(i: int, evento: str, t: int, coperture: list) -> float`: somma dei capitali delle coperture con `assicurato == i + 1`, evento compatibile (`morte_e_invalidita` vale per entrambi; `non_autosufficienza` per nessuno) e `anni_residui` assente o maggiore di *t*;
  - `forma(serie: list[dict], coperture_per_t: list[float]) -> dict`: `{"picco", "anno_picco", "eta_picco", "esaurimento" (int | None), "eta_esaurimento", "andamento" in ("decrescente", "crescente poi decrescente", "irregolare", "nessuno"), "scoperto": [...], "primo_anno_scoperto", "scadenza_prima_dell_esaurimento"}` (spec §5.5); `esaurimento` è `None` quando alla fine della serie il fabbisogno è ancora positivo («fino alla pensione»); con picco 0 l'andamento è `nessuno`;
  - `gate(serie, forma_: dict, evento: str, orizzonte, dati_esempio: bool, soglia: float) -> dict`: `{"aperto": bool, "motivi": [str]}` con i motivi «dati d'esempio», «nessuna persona a carico», «fabbisogno sotto la soglia»;
  - `lettura(forma_: dict, gate_: dict) -> str | None`: la frase della spec §5.5, solo a gate aperto;
  - `sensibilita(i: int, n: dict, cu: dict, c: dict) -> list[dict]`: righe `{"parametro", "variante", "picco", "delta"}` per `QUOTA_CONSUMO_PROPRIO` ±0,10, `R_F` ±0,01, `QUOTA_PATRIMONIO_DISPONIBILE` 0,5 e, con un partner, `legame` scambiato (spec §5.6).

- [ ] **Step 1: test che fallisce**

```python
@test("O4 protezione: picco, esaurimento, andamento, scoperto con le coperture; gate nei tre stati; sensibilità")
def t_o4_forma_gate():
    mod = carica_modulo(FP)
    cu = mod.leggi_capitale_umano(_cu_sintetico())
    n = mod.nucleo(cu, {"legame": "coniugi"})
    c = {"QUOTA_CONSUMO_PROPRIO": 0.25, "QUOTA_PATRIMONIO_DISPONIBILE": 1.0, "ETA_AUTONOMIA": 26}
    serie = mod.serie_reddito_perso(0, "morte", n, cu, c)
    cop = [{"evento": "morte", "capitale": 60_000, "anni_residui": 2, "assicurato": 1},
           {"evento": "invalidita", "capitale": 99_000, "assicurato": 1}, {"evento": "morte", "capitale": 99_000, "assicurato": 2}]
    coperto = [mod.capitale_coperto(0, "morte", t, cop) for t in range(5)]
    assert coperto == [60_000, 60_000, 0, 0, 0]
    f = mod.forma(serie, coperto)
    assert (f["picco"], f["anno_picco"], f["esaurimento"], f["eta_esaurimento"], f["andamento"]) == (120_000, 0, 4, 44, "decrescente")
    assert f["scoperto"] == [60_000, 27_500, 55_000, 22_500, 0] and f["primo_anno_scoperto"] == 0
    assert f["scadenza_prima_dell_esaurimento"] == 2
    inv = mod.forma(mod.serie_reddito_perso(0, "invalidita", n, cu, c), [0] * 5)
    assert inv["esaurimento"] is None                                       # ancora positivo alla pensione
    gobba = [{"t": t, "eta": 40 + t, "fabbisogno": x} for t, x in enumerate([10, 50, 30, 0])]
    assert mod.forma(gobba, [0] * 4)["andamento"] == "crescente poi decrescente"
    zero = [{"t": t, "eta": 40 + t, "fabbisogno": 0} for t in range(3)]
    fz = mod.forma(zero, [0] * 3)
    assert fz["picco"] == 0 and fz["andamento"] == "nessuno" and fz["esaurimento"] == 0
    g = mod.gate
    assert g(serie, f, "morte", 10, False, 28_000) == {"aperto": True, "motivi": []}
    assert g(serie, f, "morte", 10, True, 28_000)["motivi"] == ["dati d'esempio"]
    assert "fabbisogno sotto la soglia" in g(zero, fz, "morte", 10, False, 28_000)["motivi"]
    assert g(serie, f, "invalidita", None, False, 28_000)["aperto"] is True  # l'invalidità non chiede persone a carico
    assert mod.lettura(f, {"aperto": False, "motivi": ["dati d'esempio"]}) is None
    testo = mod.lettura(f, {"aperto": True, "motivi": []})
    assert "44" in testo and "non è consulenza" in testo and "€" not in testo  # rimanda alla tabella, nessun capitale
    s = {(r["parametro"], r["variante"]): r for r in mod.sensibilita(0, n, cu, c)}
    assert s[("QUOTA_CONSUMO_PROPRIO", "+10 punti")]["picco"] == 100_000     # 0,65 × 200.000 − 30.000
    assert s[("QUOTA_PATRIMONIO_DISPONIBILE", "0,5")]["picco"] == 130_000
    assert ("legame", "conviventi") in s
```

- [ ] **Step 2:** FAIL. **Step 3:** implementare. **Step 4:** PASS. **Step 5:** commit `feat: forma della copertura, scoperto, gate e sensibilità (ondata 4)`.

---

### Task 7: Il fisco della copertura

> **Nota di esecuzione (29/12/2026).** I valori del test sotto per il tetto alle spese oltre 75.000 euro (93,61 e 74,89) sono superati: la circolare AdE 6/E/2025 lascia al contribuente la scelta delle spese, e lo script conta i premi per ultimi (spec §7.1 e §14, «Scelte prese in esecuzione»). Fanno fede i test in `tests/run_tests.py`. Vale lo stesso per il reddito a zero: il conto espone `detrazione_utilizzabile`.

**Files:** Modify `fabbisogno-protezione.py`; Test `tests/run_tests.py`

**Interfaces:**
- Costanti normative con la norma doppia nel commento (spec, Appendice A.2): `ALIQUOTA_DETRAZIONE = 0.19`; `TETTO_MORTE_INVALIDITA = 530.0`; `TETTO_DISABILITA_GRAVE = 750.0`; `TETTO_NON_AUTOSUFFICIENZA = 1_291.14`; `INVALIDITA_MINIMA = 5`; `SOGLIA_RIDUZIONE = 120_000`; `AZZERAMENTO = 240_000`; `SOGLIA_TETTO_SPESE = 75_000`; `BASE_TETTO_SPESE = ((100_000, 14_000), (float("inf"), 8_000))`; `COEFF_FIGLI = {0: 0.50, 1: 0.70, 2: 0.85}` (più di due, o un figlio con disabilità: 1); `SOGLIA_RIDUZIONE_440 = 200_000`.
- Produces: `conto_fiscale(k: int, n: dict, coperture: list) -> dict` per il contribuente *k* (0 o 1), spec §7.1 nell'ordine di legge: `{"premi": [{"indice", "premio", "ammesso": bool, "motivo"}], "premio_pagato", "premio_ammesso", "premio_nel_tetto", "premio_dopo_tetto_spese", "detrazione", "premio_netto", "tetto_residuo", "avvisi": [str], "letture": [str]}`; `None` in `detrazione` e l'avviso «manca reddito_complessivo» se il reddito non è dichiarato. Chi detrae è il `contraente`. Motivi di non ammissione: «pagamento non tracciabile», «invalidità permanente coperta sotto il 5%», «contraente e assicurato diversi e l'altro non è a carico». Il premio ammesso è `premio_annuo × quota_premio_rischio`. Il tetto residuo è quello dei 530 euro (o dei 750, o dei 1.291,14 se il contribuente ha premi di quel tipo).

- [ ] **Step 1: test che fallisce**

```python
@test("O4 fisco: tetti che si assorbono, premi del datore, intestazione, tracciabilità, tetto alle spese, riduzioni per reddito, capienza")
def t_o4_fisco():
    mod = carica_modulo(FP)
    cu = mod.leggi_capitale_umano(_cu_sintetico())
    def conto(coperture, reddito=40_000, k=0, **contribuente):
        p = dict({"reddito_complessivo": reddito}, **contribuente)
        n = mod.nucleo(cu, {"legame": "coniugi", "persone": [p, {"reddito_complessivo": 30_000}]})
        return mod.conto_fiscale(k, n, coperture)
    def cop(premio, evento="morte", **altro):
        return dict({"evento": evento, "capitale": 100_000, "premio_annuo": premio, "contraente": 1, "assicurato": 1,
                     "stipulata_dal_2025": False}, **altro)
    r = conto([cop(800)])
    assert (r["premio_nel_tetto"], round(r["detrazione"], 2), round(r["premio_netto"], 2), r["tetto_residuo"]) == (530, 100.70, 699.30, 0)
    assert any("270" in x for x in r["letture"])                             # euro di premio senza detrazione
    assert round(conto([cop(400), cop(700, tutela_disabilita_grave=True)])["detrazione"], 2) == 142.50     # 750 assorbe i 530
    assert round(conto([cop(530), cop(1_000, "non_autosufficienza")])["detrazione"], 2) == 245.32          # 1.291,14 assorbe tutto
    assert round(conto([cop(400, premio_detratto_dal_datore=300)])["detrazione"], 2) == 43.70             # restano 230 di tetto
    assert round(conto([cop(1_000, quota_premio_rischio=0.3)])["detrazione"], 2) == 57.00                  # polizza mista: 300 ammessi
    for non_ammessa, motivo in ((cop(400, pagamento_tracciabile=False), "tracciabile"),
                                (cop(400, "invalidita", invalidita_minima=3), "5%"),
                                (cop(400, assicurato=2), "a carico")):
        r = conto([non_ammessa])
        assert r["detrazione"] == 0 and motivo in r["premi"][0]["motivo"], r["premi"]
    assert round(conto([cop(400, assicurato="familiare_a_carico")])["detrazione"], 2) == 76.00
    assert any("a carico" in x for x in conto([cop(400, assicurato=2)])["letture"])                         # la regola, detta
    assert conto([cop(400, contraente=2, assicurato=2)])["premio_pagato"] == 0                             # detrae l'altro contribuente
    # tetto alle spese oltre 75.000: 14.000 × 0,50 = 7.000 (Tabella 11 delle istruzioni del 730/2026)
    assert round(conto([cop(530, stipulata_dal_2025=True)], 80_000, altri_oneri_detraibili=7_000)["detrazione"], 2) == 93.61   # 530 × 7.000/7.530
    assert round(conto([cop(530)], 80_000, altri_oneri_detraibili=7_000)["detrazione"], 2) == 100.70       # contratto del 2024: fuori
    assert round(conto([cop(530, stipulata_dal_2025=True)], 80_000, altri_oneri_detraibili=7_000, figli_a_carico=3)["detrazione"], 2) == 100.70
    assert round(conto([cop(530, stipulata_dal_2025=True)], 110_000, altri_oneri_detraibili=7_000, figli_a_carico=1)["detrazione"], 2) == 74.89  # 8.000 × 0,70 = 5.600
    assert round(conto([cop(530)], 180_000)["detrazione"], 2) == 50.35 and conto([cop(530)], 240_000)["detrazione"] == 0
    assert any("440" in a for a in conto([cop(530)], 210_000)["avvisi"])
    assert any("capienza" in a for a in conto([cop(530)], 400)["avvisi"])    # IRPEF lorda 92 euro
    senza = mod.conto_fiscale(0, mod.nucleo(cu, {"legame": "coniugi"}), [cop(530)])
    assert senza["detrazione"] is None and any("reddito_complessivo" in a for a in senza["avvisi"])
    assert round(conto([cop(530, stipulata_dal_2025=True)], 80_000)["detrazione"], 2) == 100.70             # altri oneri a zero: nessuna divisione per zero
```

- [ ] **Step 2:** FAIL. **Step 3:** implementare `conto_fiscale`; le letture della spec §7.2 escono solo se i dati non sono d'esempio e c'è almeno un premio. **Step 4:** PASS. **Step 5:** commit `feat: conto della detrazione dei premi nell'ordine di legge (ondata 4)`.

---

### Task 8: Report, JSON e igiene delle uscite

**Files:** Modify `fabbisogno-protezione.py`; Test `tests/run_tests.py`

**Interfaces:**
- Produces: il report a terminale della spec §8.2, in quest'ordine: testata con perimetro e dati mancanti; per persona ed evento il fabbisogno oggi nelle due misure con la scomposizione; tabella degli anni 0, 5, 10, … più l'anno del picco e l'ultimo; forma, scoperto e lettura (o i motivi del gate chiuso); sensibilità; fisco per contribuente; nota all'incasso (spec §7.2, testo fisso); disclaimer.
- JSON (`--json`), che il secondo piano legge: `{"dati_esempio": bool, "perimetro": {"n_persone", "legame", "a_carico": int, "prestazioni_inps": bool, "bisogni": bool}, "persone": [{"persona": 1, "eta", "netto_annuo", "morte": E | None, "invalidita": E | None}], "sensibilita": [...], "fisco": {"contribuenti": [...]}, "avvisi": [str], "disclaimer": str}` con `E = {"oggi": {"reddito_perso": {"perso", "prestazioni", "patrimonio", "fabbisogno", "fabbisogno_segno"}, "bisogni": {...} | None}, "serie": [{"t", "eta", "fabbisogno", "fabbisogno_bisogni", "coperto", "scoperto"}], "forma": {...}, "gate": {...}, "lettura": str | None}`. `morte` è `None` quando nessuno dipende dal reddito; entrambi `None` per chi è già in pensione.

- [ ] **Step 1: test che falliscono**

```python
@test("O4 protezione: report e JSON sull'esempio e sul nucleo sintetico; la serie all'anno 0 è il fabbisogno di oggi; disclaimer")
def t_o4_report_json():
    tmp = tempfile.mkdtemp()
    rc, out = run_script(FP, "--json", "p.json", cwd=tmp)                    # senza argomenti: l'esempio
    assert rc == 0 and "dati d'esempio" in out and "Traceback" not in out, out[-400:]
    d = json.load(open(os.path.join(tmp, "p.json"), encoding="utf-8"))
    assert d["dati_esempio"] is True and len(d["persone"]) == 2 and d["perimetro"]["bisogni"] is True
    for p in d["persone"]:
        for ev in ("morte", "invalidita"):
            e = p[ev]
            assert e["serie"][0]["fabbisogno"] == e["oggi"]["reddito_perso"]["fabbisogno"]
            assert e["gate"] == {"aperto": False, "motivi": ["dati d'esempio"]} and e["lettura"] is None
    assert "non è consulenza" in d["disclaimer"] and d["disclaimer"] in out
    assert d["fisco"]["contribuenti"][1]["premi"][0]["ammesso"] is False      # la polizza incrociata dell'esempio
    cu = _scrivi_json(os.path.join(tmp, "cu.json"), _cu_sintetico())
    dati = _scrivi_json(os.path.join(tmp, "d.json"), {"legame": "coniugi"})
    rc, out = run_script(FP, "--from", cu, "--dati", dati, "--json", "s.json", cwd=tmp)
    s = json.load(open(os.path.join(tmp, "s.json"), encoding="utf-8"))
    assert rc == 0 and [r["fabbisogno"] for r in s["persone"][0]["morte"]["serie"]] == [120_000, 87_500, 55_000, 22_500, 0]
    assert s["persone"][0]["morte"]["gate"]["aperto"] is True and "€120.000" in out
    assert "al lordo delle prestazioni INPS" in out and "misura dei bisogni non calcolata" in out
    rc, out = run_script(FP, "--from", cu, "--dati", dati, "--set", "QUOTA_CONSUMO_PROPRIO=0.35", "--json", "s2.json", cwd=tmp)
    assert rc == 0 and json.load(open(os.path.join(tmp, "s2.json"), encoding="utf-8"))["persone"][0]["morte"]["serie"][0]["fabbisogno"] == 100_000
    solo = _scrivi_json(os.path.join(tmp, "solo.json"), _cu_sintetico(due=False))
    rc, out = run_script(FP, "--from", solo, "--json", "s3.json", cwd=tmp)
    s3 = json.load(open(os.path.join(tmp, "s3.json"), encoding="utf-8"))
    assert rc == 0 and s3["persone"][0]["morte"] is None and "nessuna persona dipende da questo reddito" in out

@test("igiene O4: nessuna uscita di fabbisogno-protezione.py raccomanda, nomina compagnie o stima un premio")
def t_o4_igiene_uscite():
    tmp = tempfile.mkdtemp()
    cu = _scrivi_json(os.path.join(tmp, "cu.json"), _cu_sintetico())
    dati = _scrivi_json(os.path.join(tmp, "d.json"), json.load(open(asset("it-pianificazione-obiettivi", "esempio-protezione.json"), encoding="utf-8")))
    rc, out = run_script(FP, "--from", cu, "--dati", dati, "--json", "p.json", cwd=tmp)   # gate aperto: il caso peggiore
    assert rc == 0, out[-300:]
    testo = (out + open(os.path.join(tmp, "p.json"), encoding="utf-8").read() + open(FP, encoding="utf-8").read()).lower()
    for vietato in ("compra", "sottoscriv", "devi assicurar", "ti consigli", "conviene stipular", "preventivo", "premio stimato"):
        assert vietato not in testo, vietato
```

- [ ] **Step 2:** FAIL. **Step 3:** completare `main()`. **Step 4:** `--only "O4"` → tutti PASS; poi la suite completa (comando nei Global Constraints) → tutti PASS, salvo i test di README e freshness che il Task 10 e il Task 9 chiudono: annotare quali. **Step 5:** commit `feat: report e JSON del fabbisogno di protezione (ondata 4)`.

---

### Task 9: Reference, fonti primarie, marcatori e mappa del testo unico

**Files:**
- Create: `skills/it-pianificazione-obiettivi/references/fabbisogno-protezione.md`, `skills/it-pianificazione/references/superstiti-e-invalidita.md`, `skills/it-tax-optimization/references/polizze-rischio.md`
- Modify: `skills/it-tax-optimization/references/mappa-nuovo-tuir.md`, `fabbisogno-protezione.py` (marcatore), `tests/run_tests.py` (`OBBLIGATI_FRESHNESS`), README (tabella della freshness)

- [ ] **Step 1: rileggere ogni dato alla fonte primaria.** Per ogni riga della spec, Appendice A, aprire la norma su Normattiva (per il TUIR vigente nel 2026 aggiungere `!vig=2026-12-29` all'indirizzo), la Gazzetta Ufficiale, le schede e le circolari INPS, le istruzioni del 730 e la guida dell'Agenzia delle Entrate. Chiudere gli otto punti aperti della spec §12. Scrivere il verbale in `docs/sviluppo/revisioni/verifica-fonti-ondata-4.md`: dato, valore, norma, indirizzo letto, data, esito.
- [ ] **Step 2: regola per ciò che non si chiude.** Un dato non confermato su fonte primaria resta fuori dal marcatore, è dichiarato «da verificare» nella reference e, se è una costante dello script, il report lo segnala come stima. Vale in particolare per l'aliquota della maggiorazione di inabilità, il convivente, le soglie 2026 della Tabella F (se l'Allegato 2 della circolare 153/2025 non si apre, restano «ricalcolate dal trattamento minimo»). Se una fonte smentisce la spec, si corregge lo script con il suo test e si annota nel verbale e nel CHANGELOG.
- [ ] **Step 3: test che falliscono**

```python
@test("O4 reference: numeri uguali allo script, doppia citazione dal 2027, file nuovi obbligati al marcatore")
def t_o4_reference():
    mod = carica_modulo(FP)
    R = lambda skill, nome: open(os.path.join(SKILLS, skill, "references", nome), encoding="utf-8").read()
    fisco, prev, metodo = R("it-tax-optimization", "polizze-rischio.md"), R("it-pianificazione", "superstiti-e-invalidita.md"), \
        R("it-pianificazione-obiettivi", "fabbisogno-protezione.md")
    for valore in ("19%", "530", "750", "1.291,14", "120.000", "240.000", "75.000", "14.000", "8.000", "0,50", "0,70", "0,85", "5%"):
        assert valore in fisco, valore
    for vecchia, nuova in (("art. 15 c. 1 lett. f)", "art. 14 c. 1 lett. o)"), ("art. 15 c. 2", "art. 14 c. 6"),
                           ("art. 15 c. 3-bis", "art. 14 c. 8"), ("art. 16-ter", "art. 18"),
                           ("art. 12 c. 1 lett. c) D.Lgs. 346/1990", "art. 97 c. 1 lett. c) D.Lgs. 123/2025")):
        assert vecchia in fisco and nuova in fisco, (vecchia, nuova)
    mappa = R("it-tax-optimization", "mappa-nuovo-tuir.md")
    for riga in ("art. 14 c. 1 lett. o)", "art. 14 c. 6", "art. 14 c. 8", "art. 18 c. 5", "art. 51 c. 2 lett. a)"):
        assert riga in mappa, riga
    for valore in ("60%", "80%", "100%", "70%", "7.954,05", "57 anni", "60 anni", "40 anni", "162/2022"):
        assert valore in prev, valore
    assert _euro_it(mod.TRATTAMENTO_MINIMO_ANNUO) in prev or "7.954,05" in prev
    for parola in ("QUOTA_CONSUMO_PROPRIO", "ETA_AUTONOMIA", "QUOTA_PATRIMONIO_DISPONIBILE", "Chen", "non è consulenza"):
        assert parola in metodo, parola
    for rel in ("it-tax-optimization/references/polizze-rischio.md", "it-pianificazione/references/superstiti-e-invalidita.md",
                "it-pianificazione-obiettivi/assets/fabbisogno-protezione.py"):
        assert rel in OBBLIGATI_FRESHNESS, rel
```

- [ ] **Step 4:** scrivere le tre reference (contenuto: spec §9; indice in testa se superano le 100 righe, come chiede il test esistente sugli indici; i limiti della spec §13 nella reference del metodo; i regimi fuori perimetro nella previdenziale; righi e codici del 730 nella fiscale), le righe della mappa, i marcatori `Verificato: 2026-12` circoscritti a ciò che il verbale conferma, `OBBLIGATI_FRESHNESS`, e rigenerare la tabella del README con `python3 tests/run_tests.py --tabella-freshness`.
- [ ] **Step 5:** `--only "O4 reference"`, `--only freshness`, `--only igiene` → PASS. Commit `docs: reference su fabbisogno, superstiti e invalidità, polizze di rischio; fonti verificate (ondata 4)`.

---

### Task 10: Comando, Step 9 della skill, README, CHANGELOG, ROADMAP e versioni

**Files:**
- Create: `commands/protezione.md`
- Modify: `skills/it-pianificazione-obiettivi/SKILL.md`, `skills/it-pianificazione/SKILL.md`, `skills/it-tax-optimization/SKILL.md`, `skills/it-pianificazione-obiettivi/references/capitale-umano.md`, `README.md`, `CHANGELOG.md`, `ROADMAP.md`, `tests/run_tests.py`

- [ ] **Step 1: test che fallisce**

```python
@test("O4 documentazione: comando, Step 9, schema dei dati, rimandi, README, CHANGELOG e ROADMAP allineati")
def t_o4_documentazione():
    L = lambda *p: open(os.path.join(ROOT, *p), encoding="utf-8").read()
    comando = L("commands", "protezione.md")
    assert "disable-model-invocation" in comando and "$ARGUMENTS" in comando and "non è consulenza" in comando
    skill = L("skills", "it-pianificazione-obiettivi", "SKILL.md")
    for atteso in ("Step 9", "fabbisogno-protezione.py", "${CLAUDE_SKILL_DIR}", "protezione.json", "legame", "a_carico", "bisogni",
                   "coperture", "references/fabbisogno-protezione.md", "mai un prodotto"):
        assert atteso in skill, atteso
    assert "superstiti-e-invalidita.md" in L("skills", "it-pianificazione", "SKILL.md")
    assert "polizze-rischio.md" in L("skills", "it-tax-optimization", "SKILL.md")
    cu = L("skills", "it-pianificazione-obiettivi", "references", "capitale-umano.md")
    assert "Sono sviluppi futuri: polizza vita" not in cu and "fabbisogno-protezione.md" in cu
    readme, changelog, roadmap = L("README.md"), L("CHANGELOG.md"), L("ROADMAP.md")
    assert "/protezione" in readme and "fabbisogno-protezione.py" in readme
    assert "fabbisogno-protezione.py" in changelog.split("## v0.14.0")[0]
    assert re.search(r"\[x\][^\n]*[Pp]olizza vita[^\n]*fabbisogno-protezione\.py|\[x\][^\n]*fabbisogno-protezione\.py", roadmap), "ROADMAP: voce della polizza vita non spuntata"
```

- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** scrivere: `commands/protezione.md` sul modello di `commands/capitale-umano.md` (frontmatter, alias dello Step 9, disclaimer); lo Step 9 della skill con «Dove lavorare», la catena `capitale-umano.py --json cu.json` → `fabbisogno-protezione.py --from cu.json --dati protezione.json --json protezione-esito.json`, lo schema completo di `protezione.json` (ogni chiave della spec §5.1, §5.3, §6, §7 con default e significato), come leggere le due misure, il gate, la frase «mai un prodotto, una compagnia, un premio stimato»; i rimandi nelle altre due skill; nella reference del capitale umano la riga dei limiti aggiornata con il rimando; README (comandi, «Input richiesto», glossario con «fabbisogno» e «pensione indiretta», conteggio dei test, tabella strumenti ↔ test); CHANGELOG «Non rilasciato» con la voce dell'ondata e la riga «Output cambiati: nessuno; il JSON di `capitale-umano.py` ha campi in più»; ROADMAP con la voce 4.1 fatta e il rimando a spec e piani; `metadata.version` di it-pianificazione-obiettivi, it-pianificazione e it-tax-optimization alzate di un minore, con le righe in «Storia delle skill» del CHANGELOG e la tabella delle versioni che il test esistente confronta.
- [ ] **Step 4:** suite completa → tutti PASS. `claude plugin validate . --strict` se disponibile.
- [ ] **Step 5:** commit `docs: comando /protezione, Step 9, README, CHANGELOG e ROADMAP (ondata 4)`.

---

### Task 11: Mutanti e revisione del piano

- [ ] **Step 1: mutanti**, uno alla volta con `python3 -B tests/run_tests.py --only "O4"`, ripristinando dopo ciascuno; ognuno deve far fallire almeno un test: (1) `− patrimonio` diventa `+ patrimonio`; (2) `(1 − c)` diventa `1`; (3) `ETA_COEFF_MINIMA = 56`; (4) una fascia di `FASCE_CUMULO` da 0,40 a 0,30; (5) il tetto di 750 sommato ai 530 invece di assorbirli; (6) la riduzione oltre 120.000 applicata prima del tetto alle spese con arrotondamento diverso, cioè scambiare l'ordine dei passi 3 e 4 della spec §7.1 dove cambia il risultato: se nessun test lo distingue, aggiungere un caso con reddito 180.000 e tetto alle spese superato; (7) `anni_residui` confrontato con `>=` invece di `>`; (8) l'orizzonte del partner calcolato sull'età finale della persona colpita.
- [ ] **Step 2:** verbale in `docs/sviluppo/revisioni/esito-ondata-4-protezione.json` (chiave `mutanti`: nome, test che lo uccide).
- [ ] **Step 3:** commit `test: verbale dei mutanti del fabbisogno di protezione (ondata 4)`.

La revisione avversariale dell'intero branch (`docs/sviluppo/workflows/review-tema-roadmap.js`) e l'HANDOFF si fanno alla fine del secondo piano.
