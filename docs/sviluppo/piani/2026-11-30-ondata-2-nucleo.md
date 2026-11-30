# Ondata 2, secondo reddito del nucleo: piano di implementazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `capitale-umano.py` accetta `persone` (una o due) e produce le cinque diagnosi sul nucleo, con la riga di sensibilità «il reddito si ferma»; cruscotto e `it-revisione` leggono il JSON del nucleo senza cambiare la forma del bundle.

**Architecture:** Un solo percorso di calcolo su una lista di persone. Una funzione nuova, `vista_nucleo()`, porta le due forme d'ingresso (`persona` di oggi, `persone` nuova) alla stessa vista interna; `bilancio`, `proiezione` e `sensibilita` la chiamano in testa e tengono la firma di oggi, così i test T15 che le chiamano direttamente restano la prova che con una persona non cambia nulla. Nel cruscotto entrano due soli campi (`capitale_umano.n_persone`, `confronto.nucleo_cambiato`).

**Tech Stack:** Python ≥ 3.11, numpy; runner `tests/run_tests.py` (decoratore `@test`); Playwright con Chromium per i test della pagina.

**Spec:** `docs/sviluppo/specs/2026-11-30-ondata-2-capitale-umano-design.md`, §6 (citata sotto come «spec §N»).

## Global Constraints

- **Con `persona` nulla cambia**: report identico carattere per carattere; nel JSON tutte le chiavi di oggi con i valori di oggi, più le chiavi nuove della spec §6.7. I test T15 esistenti non si toccano, salvo il caso che pretende il rifiuto di `persone` (Task 1).
- **Nessun nome proprio**: le persone sono «persona 1» e «persona 2» in report, JSON, fixture ed esempi.
- **Lente, non target**: nessuna modifica ai disclaimer né a `ETICHETTA_EQUIVALENZA`.
- **Interfaccia comune**: errori con `errore()` (rc 1), formati con `numero()`, `euro()`, `pct()`; tutti i calcoli prima di stampare.
- **Numeri casuali**: la persona 1 usa il generatore `default_rng(seed)` e l'ordine di estrazione di oggi; la parte propria della persona 2 viene da `default_rng(seed + 1)`.
- **Versione anonimizzata del cruscotto**: ogni campo nuovo del bundle va classificato in `genera-cruscotto.py`, altrimenti la guardia lo scarta. La versione del bundle resta 2.
- **Test.** Un gruppo: `python3 tests/run_tests.py --only "sottostringa"`. Suite completa: `PLAYWRIGHT_CHROMIUM_EXECUTABLE=/opt/pw-browsers/chromium RICHIEDI_BROWSER=1 RICHIEDI_LIBREOFFICE=1 python3 tests/run_tests.py`. Mutanti con `python3 -B`.
- **README dopo ogni test nuovo**: conteggio (`grep -c '^@test' tests/run_tests.py`) e `python3 tests/run_tests.py --tabella-test`.
- **Commit** in italiano, con le due righe di attribuzione della sessione in coda; un commit per task.

## Review Focus

1. **Il JSON vecchio trasformato a mano**: chi cambia `persona` in `persone` lasciando `pensione`, `fondo_pensione` o `tfr_maturato_azienda` al primo livello deve leggere dove spostarli, non avere una pensione a zero in silenzio. Test nel Task 1.
2. **Una persona del nucleo è già in pensione** (reddito zero, `eta ≥ eta_pensione`): il nucleo si calcola, l'orizzonte non è negativo, la sua riga «il reddito si ferma» ha differenza zero. Test nei Task 3 e 4.
3. **Nessuno dei due lavora**: `Σ h_i(0) = 0`, risparmio a zero, nessuna divisione per zero. Test nel Task 3.
4. **Archivio della 0.13.0 come revisione precedente**: senza `n_persone` vale 1; con il nucleo di oggi a due le voci del capitale umano escono dal confronto e la pagina lo scrive, anche nella versione anonimizzata. Test nel Task 5.
5. **`correlazione_redditi` con un profilo a `rho = ±1`** (da override): nessun `ZeroDivisionError`; ammesso solo il valore `ρ_1·ρ_2`. Test nel Task 3.
6. **Età non intere per una delle due persone**: arrotondate per difetto con la nota che dice di chi. Test nel Task 1.

---

### Task 1: Ingresso con `persone`, vista del nucleo e costanti per persona

**Files:**
- Modify: `skills/it-pianificazione-obiettivi/assets/capitale-umano.py` (`leggi_dati`, `CHIAVI_NOTE`, `chiavi_sconosciute`, `verifica_eta`, `risolvi_costanti`, `main()`)
- Create: `skills/it-pianificazione-obiettivi/assets/esempio-capitale-umano-nucleo.json`
- Test: `tests/run_tests.py` (dopo i test «T15 capitale umano»)

**Interfaces:**
- Produces:
  - `leggi_dati(path) -> dict` — accetta le due forme e ritorna il JSON com'è, validato. Con `persone`: lista di 1 o 2 oggetti, ognuno con le chiavi di `persona` più `pensione`, `fondo_pensione`, `tfr_maturato_azienda`; al primo livello `nucleo` (facoltativo, sola chiave `correlazione_redditi`: `null` o numero in [−1, 1]).
  - `vista_nucleo(dati, profilo, c) -> dict` — la vista interna, uguale per le due forme:
    ```python
    {"persone": [{"n": 1, "persona": {...}, "profilo": {...}, "eta_pensione": int, "pensione_netta": float,
                  "eta_fine": int, "fondo": {"valore": float, "quota_azionaria": float}, "tfr": float}, ...],
     "R_F": float, "NU_PENSIONE": float, "correlazione": float | None}
    ```
    Forma di oggi: `dati["persona"]`, `profilo` un dizionario, `c` con `ETA_PENSIONE`, `PENSIONE_NETTA`, `ETA_FINE`, fondo e TFR dal primo livello. Forma nuova: `dati["persone"]`, `profilo` una **lista** di profili, `c = {"R_F", "NU_PENSIONE", "persone": [{"ETA_PENSIONE", "PENSIONE_NETTA", "ETA_FINE"}, ...]}`.
  - `risolvi_costanti(dati, nomi_set, note) -> (c, origine)` — con `persona` come oggi. Con `persone`: `c` nella forma nuova, `origine` una lista (una voce per persona); per ogni persona `eta_pensione` e `pensione.netta_annua` sono obbligatori in `--dati`; `ETA_FINE`: `--set` > `persone[i].pensione.eta_fine` > 90.
  - `esempio-capitale-umano-nucleo.json`: il JSON della spec §6.1, con la persona 1 uguale all'esempio di oggi (compresi `quota_reddito_azioni_datore: 0` e `"override": {"p_u": 0.08}`) e le `posizioni` dell'esempio di oggi; `_nota` che dice che sono due persone di fantasia.

**Messaggi d'errore (rc 1), con la sottostringa che i test cercano:**

| Caso | Sottostringa |
|---|---|
| `persona` e `persone` insieme | `insieme` |
| `persone` non lista, vuota o con più di due elementi | `una o due` |
| con `persone`: `pensione`, `fondo_pensione` o `tfr_maturato_azienda` al primo livello | `dentro ciascuna persona` |
| con `persone`: `ETA_PENSIONE` o `PENSIONE_NETTA` da `--from` o `--set` | `dentro ciascuna persona` |
| `persone[i]` senza `eta_pensione` o senza `pensione.netta_annua` | `persone[i].eta_pensione` / `persone[i].pensione.netta_annua` (indice da 0, come `posizioni[i]`) |
| `nucleo.correlazione_redditi` con una sola persona o con `persona` | `due persone` |
| `nucleo.correlazione_redditi` non numero o fuori da [−1, 1] | `tra -1 e 1` |

I controlli di oggi valgono per ciascuna persona, con il prefisso `persone[i].` al posto di `persona.`. Le note sulle età arrotondate dicono «(persona N)» quando le persone sono due.

- [ ] **Step 1: test che falliscono**

```python
def _cu_nucleo():
    return json.load(open(asset("it-pianificazione-obiettivi", "esempio-capitale-umano-nucleo.json"), encoding="utf-8"))


def _cu_come_persone(d):
    """L'esempio di una persona riscritto nella forma `persone`: pensione, fondo e TFR dentro la persona."""
    d = copy.deepcopy(d)
    p = d.pop("persona")
    for k in ("pensione", "fondo_pensione", "tfr_maturato_azienda"):
        if k in d:
            p[k] = d.pop(k)
    d["persone"] = [p]
    return d


@test("O2 nucleo: `persone` con una persona dà lo stesso JSON di `persona`; l'esempio del nucleo gira")
def t_o2_nucleo_ingresso():
    tmp = tempfile.mkdtemp()
    try:
        uno = _scrivi_json(os.path.join(tmp, "uno.json"), _cu_esempio())
        lista = _scrivi_json(os.path.join(tmp, "lista.json"), _cu_come_persone(_cu_esempio()))
        ja, jb = os.path.join(tmp, "a.json"), os.path.join(tmp, "b.json")
        rc, so_a, se = _cu("--dati", uno, "--json", ja, cwd=tmp); assert rc == 0, se
        rc, so_b, se = _cu("--dati", lista, "--json", jb, cwd=tmp); assert rc == 0, se
        assert so_a == so_b
        assert json.load(open(ja, encoding="utf-8")) == json.load(open(jb, encoding="utf-8"))
        rc, so, se = _cu("--dati", asset("it-pianificazione-obiettivi", "esempio-capitale-umano-nucleo.json"), cwd=tmp)
        assert rc == 0 and "persona 1" in so and "persona 2" in so, se
        # età non intera di una delle due: arrotondata dicendo di chi
        d = _cu_nucleo(); d["persone"][1]["eta"] = 38.6
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "eta.json"), d), cwd=tmp)
        assert rc == 0 and "38,6" in so and "persona 2" in so
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O2 nucleo: ingressi incoerenti respinti con rc 1 e il messaggio che dice dove correggere")
def t_o2_nucleo_errori():
    tmp = tempfile.mkdtemp()
    try:
        def prova(d, atteso, *args):
            rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "d.json"), d), *args, cwd=tmp)
            assert rc == 1 and se.lstrip().startswith("ERRORE:") and atteso in se, (atteso, rc, se[-300:])
        n = _cu_nucleo
        d = n(); d["persona"] = d["persone"][0]; prova(d, "insieme")
        d = n(); d["persone"] = []; prova(d, "una o due")
        d = n(); d["persone"] = d["persone"] * 2; prova(d, "una o due")
        for chiave, valore in (("pensione", {"netta_annua": 1}), ("fondo_pensione", {"valore": 1}), ("tfr_maturato_azienda", 1)):
            d = n(); d[chiave] = valore; prova(d, "dentro ciascuna persona")
        d = _cu_esempio(); d["persone"] = [d.pop("persona")]; prova(d, "dentro ciascuna persona")   # il JSON vecchio trasformato a mano
        prova(n(), "dentro ciascuna persona", "--set", "ETA_PENSIONE=67")
        prova(n(), "dentro ciascuna persona", "--set", "PENSIONE_NETTA=18000")
        d = n(); del d["persone"][1]["eta_pensione"]; prova(d, "persone[1].eta_pensione")
        d = n(); del d["persone"][1]["pensione"]; prova(d, "persone[1].pensione.netta_annua")
        d = n(); d["persone"][1]["eta"] = 95; prova(d, "eta_fine")
        d = n(); d["persone"][1]["fondo_pensione"]["quota_azionaria"] = 60; prova(d, "persone[1].fondo_pensione.quota_azionaria")
        d = n(); d["nucleo"] = {"correlazione_redditi": 1.5}; prova(d, "tra -1 e 1")
        d = n(); d["persone"] = d["persone"][:1]; d["nucleo"] = {"correlazione_redditi": 0.3}; prova(d, "due persone")
        d = _cu_esempio(); d["nucleo"] = {"correlazione_redditi": 0.3}; prova(d, "due persone")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
```

Nel test esistente «T15 capitale umano: dati incoerenti respinti…» la riga `(lambda d: d.update(persone=[d.pop("persona")]), "persona")` diventa `…, "dentro ciascuna persona")`. `copy` va importato nel runner se non lo è.

- [ ] **Step 2: verifica che falliscano** — `python3 tests/run_tests.py --only "O2 nucleo"`.
- [ ] **Step 3: implementa** validazione, `vista_nucleo`, `risolvi_costanti` per le due forme, il file d'esempio, e in `main()` il passaggio della lista dei profili (`[profilo_effettivo(p, profili) for p in persone]`) e delle costanti nuove. Con **una** persona nella forma `persone` il percorso è completo già qui (la vista è la stessa di `persona`). Con **due** persone i calcoli arrivano nei Task 2-4: fino ad allora `main()`, dopo tutta la validazione (età comprese), termina con `errore("due redditi: il calcolo del nucleo arriva con il resto dell'ondata 2")`, che il Task 4 toglie. Per questo in questo task si registrano `t_o2_nucleo_errori` e, al posto di `t_o2_nucleo_ingresso`, un test provvisorio `t_o2_nucleo_una_persona` con le sole prime due uguaglianze (stesso report e stesso JSON tra `persona` e `persone` di uno); il Task 4 lo sostituisce con `t_o2_nucleo_ingresso` intero.
- [ ] **Step 4: verifica** — `--only "O2 nucleo"` e `--only "T15 capitale umano"`: tutti superati.
- [ ] **Step 5: README e commit** — `git commit -m "feat: capitale-umano.py legge persone, con pensione, fondo e TFR dentro ciascuna (ondata 2)"`.

---

### Task 2: Bilancio, esposizione ed equivalenza del nucleo

**Files:**
- Modify: `skills/it-pianificazione-obiettivi/assets/capitale-umano.py` (`bilancio`, `stampa_bilancio`)
- Test: `tests/run_tests.py`

**Interfaces:**
- Consumes: `vista_nucleo()`.
- Produces: `bilancio(dati, profilo, c) -> dict` — chiavi di oggi con i valori del nucleo (spec §6.2): `HC`, `HC_az`, `PP` sono somme; `s = HC_az / HC` con due persone (`None` se `HC = 0`), il valore del profilo con una; `F_az_fondo = Σ fondo_i × quota_i`. In più `n_persone` e `persone`: lista di `{"persona": n, "HC", "HC_az", "s", "PP", "fondo", "tfr"}`.
- `voci` con due persone, in quest'ordine: `Portafoglio`; `Fondo pensione (persona 1)`, `… (persona 2)`; `TFR maturato in azienda (persona 1)`, `… (persona 2)`; `Liquidità`; `Capitale umano, parte azionaria (persona 1)`, `… (persona 2)`; `Capitale umano, parte obbligazionaria (persona 1)`, `… (persona 2)`; `Capitale pensionistico (INPS) (persona 1)`, `… (persona 2)`. Con una persona i sette nomi di oggi.
- `stampa_bilancio`: con due persone la frase «sua quota azionaria» usa `s` aggregato; il resto com'è.

- [ ] **Step 1: test che falliscono**

```python
def _cu_calcola(d):
    """bilancio/proiezione/sensibilità su un JSON `persone`, con profili e costanti come li prepara main()."""
    m = _modulo_obiettivi("capitale-umano.py")
    profili = [m.profilo_effettivo(p, m.carica_profili()) for p in d["persone"]]
    c = {"R_F": 0.01, "NU_PENSIONE": 0.0075,
         "persone": [{"ETA_PENSIONE": p["eta_pensione"], "PENSIONE_NETTA": p["pensione"]["netta_annua"],
                      "ETA_FINE": p["pensione"].get("eta_fine", 90)} for p in d["persone"]]}
    return m, profili, c


@test("O2 nucleo: bilancio ed esposizione sono la somma, ricalcolata dalle funzioni chiuse; scambiare le persone non cambia nulla")
def t_o2_nucleo_bilancio():
    d = _cu_nucleo()
    m, prof, c = _cu_calcola(d)
    b = m.bilancio(d, prof, c)
    HC, HC_az, PP, fondo, fondo_az, tfr = [], [], [], 0, 0, 0
    for p, pr, cc in zip(d["persone"], prof, c["persone"]):
        h0 = p.get("netto_annuo", 0) + p.get("tfr_annuo", 0) + p.get("contributo_datore_fp", 0)
        fr = m.frazione_lavorata(pr["p_u"], pr["durata_anni"], pr["sostituzione_naspi"])
        hc = m.valore_capitale_umano(h0, p.get("crescita_reale", 0.01), cc["ETA_PENSIONE"] - p["eta"], 0.01, pr["nu"], fr)
        HC.append(hc); HC_az.append(hc * m.quota_azionaria_effettiva(pr["quota_azionaria_hc"], p.get("quota_reddito_azioni_datore", 0)))
        PP.append(m.valore_pensione(cc["PENSIONE_NETTA"], cc["ETA_PENSIONE"] - p["eta"], cc["ETA_FINE"] - p["eta"], 0.01, 0.0075))
        fondo += p["fondo_pensione"]["valore"]; fondo_az += p["fondo_pensione"]["valore"] * p["fondo_pensione"]["quota_azionaria"]
        tfr += p["tfr_maturato_azienda"]
    pos = sum(x["valore"] for x in d["posizioni"]); pos_az = sum(x["valore"] for x in d["posizioni"] if x["asset_class"] == "azionario")
    F = pos + d["liquidita"] + fondo + tfr
    W = F + sum(HC) + sum(PP)
    assert abs(b["W"] - W) < 0.01 and abs(b["F"] - F) < 0.01 and abs(b["HC"] - sum(HC)) < 0.01 and abs(b["PP"] - sum(PP)) < 0.01
    assert abs(b["esposizione_totale"] - (pos_az + fondo_az + sum(HC_az)) / W) < 1e-12
    assert abs(b["s"] - sum(HC_az) / sum(HC)) < 1e-12 and b["n_persone"] == 2
    assert [x["persona"] for x in b["persone"]] == [1, 2] and abs(b["persone"][1]["HC"] - HC[1]) < 0.01
    nomi = [v["nome"] for v in b["voci"]]
    assert nomi[:3] == ["Portafoglio", "Fondo pensione (persona 1)", "Fondo pensione (persona 2)"] and len(nomi) == 12
    assert nomi[-1] == "Capitale pensionistico (INPS) (persona 2)" and abs(sum(v["valore"] for v in b["voci"]) - W) < 0.01
    inv = copy.deepcopy(d); inv["persone"].reverse()
    m2, prof2, c2 = _cu_calcola(inv)
    b2 = m2.bilancio(inv, prof2, c2)
    assert abs(b2["W"] - b["W"]) < 1e-6 and abs(b2["esposizione_totale"] - b["esposizione_totale"]) < 1e-12
    eq = m.equivalenza(0.30, b)
    fermo = sum(HC_az) + fondo_az
    assert abs(eq["x"] - (0.30 * W - fermo) / (pos + d["liquidita"])) < 1e-9 or eq["limite"] in ("min", "max")
    # una persona: le chiavi nuove ci sono, con i valori di oggi
    uno = _cu_esempio()
    pr1 = m.profilo_effettivo(uno["persona"], m.carica_profili())
    b1 = m.bilancio(uno, pr1, {"R_F": 0.01, "NU_PENSIONE": 0.0075, "ETA_FINE": 90, "ETA_PENSIONE": 67, "PENSIONE_NETTA": 18000})
    assert b1["n_persone"] == 1 and len(b1["persone"]) == 1 and len(b1["voci"]) == 7 and b1["s"] == pr1["quota_azionaria_hc"]
```

- [ ] **Step 2: verifica che fallisca** — `--only "O2 nucleo: bilancio"`.
- [ ] **Step 3: implementa** `bilancio` sulla vista e l'impaginazione di `stampa_bilancio`.
- [ ] **Step 4: verifica** — `--only "O2 nucleo"` e `--only "T15 capitale umano"` superati.
- [ ] **Step 5: mutante**: `F_az_fondo` con la quota della sola persona 1 → cade il test. **README e commit** — `git commit -m "feat: bilancio ed esposizione del nucleo in capitale-umano.py (ondata 2)"`.

---

### Task 3: Proiezione e Monte Carlo del nucleo

**Files:**
- Modify: `skills/it-pianificazione-obiettivi/assets/capitale-umano.py` (`proiezione`, `stampa_proiezione`)
- Test: `tests/run_tests.py`

**Interfaces:**
- Consumes: `vista_nucleo()`, `bilancio()`.
- Produces: `proiezione(dati, profilo, c, quote_glide, n_sim, seed) -> dict` — chiavi di oggi; ogni riga di `anni` ha i campi di oggi (somme sul nucleo) e, con due persone, `eta_2`. In più `eta_sorpasso_2` (età della persona 2 al sorpasso, `None` con una persona o senza sorpasso).

**Regole (spec §6.3-6.4):**

```
t_max      = max(min(max_i(max(ep_i, eta_i) + 5 − eta_i), max_i(eta_fine_i − 1 − eta_i)), 0)
risparmio  al passo t → P += risparmio × Σ_{i che lavora} h_i(t) / Σ_i h_i(0)        (0 se Σ_i h_i(0) = 0)
            nel Monte Carlo: risparmio × Σ_{i che lavora} h_sim_i / Σ_i h_i(0)
shock      z_1 = ρ_1·z_S + √(1−ρ_1²)·e_1          z_S, e_1 = rng.standard_normal(n), rng.standard_normal(n)   (come oggi)
           e_2 = c·e_1 + √(1−c²)·w                w = rng2.standard_normal(n),  rng2 = default_rng(seed + 1)
           z_2 = ρ_2·z_S + √(1−ρ_2²)·e_2
c          = 0 se correlazione è None; altrimenti (corr − ρ_1ρ_2) / √((1−ρ_1²)(1−ρ_2²))
```

- L'orizzonte si ferma quando l'**ultima** persona arriva alla sua età finale meno uno; chi l'ha già passata resta nel nucleo con capitale umano e pensione a zero (`valore_pensione` dà già zero).
- «Lavora» per la persona `i`: `eta_i + t < ep_i` e `h_i(0) > 0`, come oggi. Fondo e TFR sono contenitori per persona; `q_fondo` è quello di ciascuno.
- Correlazione: se il denominatore è zero (un `ρ_i = ±1`) è ammesso solo `corr = ρ_1ρ_2` (entro 1e-9), con `c = 0`. Se `c` esce da [−1, 1] (o il caso precedente non è rispettato): `errore()` con il testo «correlazione_redditi = X: con questi due profili sta tra A e B», dove `A, B = ρ_1ρ_2 ∓ √((1−ρ_1²)(1−ρ_2²))`. Il controllo sta in una funzione `correlazione_propria(corr, rho_1, rho_2) -> float`, chiamata anche da `main()` prima di stampare.
- `stampa_proiezione`: con due persone la colonna «Età» mostra `35/38`, e la riga del sorpasso dice «a N anni della persona 1 (M della persona 2)».

- [ ] **Step 1: test che falliscono**

```python
@test("O2 nucleo: proiezione con due pensioni in anni diversi, risparmio in proporzione ai redditi in corso, seconda persona vuota uguale alla persona sola")
def t_o2_nucleo_proiezione():
    d = _cu_nucleo()
    m, prof, c = _cu_calcola(d)
    p = m.proiezione(d, prof, c, None, 300, 7)
    righe = p["anni"]
    e1, e2 = d["persone"][0]["eta"], d["persone"][1]["eta"]
    assert righe[0]["eta"] == e1 and righe[0]["eta_2"] == e2
    assert righe[-1]["eta"] - e1 == max(67 + 5 - e1, 67 + 5 - e2)              # cinque anni dopo la pensione più lontana
    b = m.bilancio(d, prof, c)
    assert abs(righe[0]["esposizione"] - b["esposizione_totale"]) < 1e-12 and abs(righe[0]["HC"] - b["HC"]) < 0.01
    assert p == m.proiezione(d, prof, c, None, 300, 7)
    # il risparmio scende quando la persona 2 (più vecchia di 3 anni) va in pensione: la crescita del portafoglio
    # al netto dei rendimenti passa da risparmio × (h1+h2)/(h1(0)+h2(0)) a risparmio × h1/(h1(0)+h2(0))
    def versato(t):
        q = righe[t]["az_portafoglio"] / righe[t]["portafoglio"]
        return righe[t + 1]["portafoglio"] - righe[t]["portafoglio"] * (1 + q * m.REND_AZ_REALE + (1 - q) * m.REND_OBB_REALE)
    h0 = [x.get("netto_annuo", 0) + x.get("tfr_annuo", 0) + x.get("contributo_datore_fp", 0) for x in d["persone"]]
    g = [x.get("crescita_reale", 0.01) for x in d["persone"]]
    t_prima, t_dopo = 67 - e2 - 1, 67 - e2
    atteso = lambda t, chi: d["risparmio_annuo"] * sum(h0[i] * (1 + g[i]) ** t for i in chi) / sum(h0)   # noqa: E731
    assert abs(versato(t_prima) - atteso(t_prima, (0, 1))) < 0.01 and abs(versato(t_dopo) - atteso(t_dopo, (0,))) < 0.01
    # seconda persona senza reddito, pensione, fondo e TFR, con le stesse età: gli stessi numeri della persona sola, fascia compresa
    solo = _cu_come_persone(_cu_esempio())
    vuota = {"profilo": "pubblico", "eta": solo["persone"][0]["eta"], "eta_pensione": solo["persone"][0]["eta_pensione"],
             "netto_annuo": 0, "pensione": {"netta_annua": 0}, "fondo_pensione": {"valore": 0, "quota_azionaria": 0},
             "tfr_maturato_azienda": 0}
    due = copy.deepcopy(solo); due["persone"].append(vuota)
    ma, pa, ca = _cu_calcola(solo); mb, pb, cb = _cu_calcola(due)
    ra, rb = ma.proiezione(solo, pa, ca, None, 300, 7)["anni"], mb.proiezione(due, pb, cb, None, 300, 7)["anni"]
    assert len(ra) == len(rb)
    for x, y in zip(ra, rb):
        assert all(abs(x[k] - y[k]) < 1e-9 for k in ("F", "HC", "PP", "esposizione", "p10", "p50", "p90")), (x, y)
    # nessuno dei due lavora: nessuna divisione per zero, risparmio a zero
    fermi = copy.deepcopy(d)
    for x in fermi["persone"]:
        x.update(netto_annuo=0, tfr_annuo=0, contributo_datore_fp=0, eta=70, eta_pensione=67)
    mf, pf, cf = _cu_calcola(fermi)
    rf = mf.proiezione(fermi, pf, cf, None, 50, 1)["anni"]
    assert len(rf) >= 1 and all(r["HC"] == 0 for r in rf)
    # una è già in pensione: orizzonte guidato dall'altra
    mista = copy.deepcopy(d); mista["persone"][1].update(netto_annuo=0, tfr_annuo=0, eta=70, eta_pensione=67)
    mm, pm, cm = _cu_calcola(mista)
    rm = mm.proiezione(mista, pm, cm, None, 50, 1)["anni"]
    assert rm[-1]["eta"] == 67 + 5 and rm[-1]["eta_2"] == 70 + (67 + 5 - e1)   # oltre l'età finale della persona 2: resta con pensione a zero
    solo1 = copy.deepcopy(mista); solo1["persone"][1]["pensione"]["netta_annua"] = 0
    ms, ps, cs = _cu_calcola(solo1)
    assert abs(rm[-1]["PP"] - ms.proiezione(solo1, ps, cs, None, 50, 1)["anni"][-1]["PP"]) < 1e-9


@test("O2 nucleo: correlazione tra i redditi, default attraverso la borsa, fascia più larga con due redditi uguali e correlazione 1, intervallo ammesso")
def t_o2_nucleo_correlazione():
    m = _modulo_obiettivi("capitale-umano.py")
    assert m.correlazione_propria(None, 0.3, 0.5) == 0
    assert abs(m.correlazione_propria(0.15, 0.3, 0.5)) < 1e-12                  # 0,3 × 0,5: solo la borsa
    assert abs(m.correlazione_propria(1.0, 0.3, 0.3) - 1) < 1e-12
    assert m.correlazione_propria(1.0, 1.0, 1.0) == 0                           # rho = 1: nessuna divisione per zero
    d = _cu_nucleo()
    d["persone"][0]["override"] = {"p_u": 0.08, "sigma_h": 0.30}                # reddito molto volatile: lo shock proprio pesa sulla fascia
    d["persone"][1] = copy.deepcopy(d["persone"][0])                            # due redditi uguali
    larghezze = {}
    for corr in (None, 1.0):
        d["nucleo"] = {"correlazione_redditi": corr}
        mm, prof, c = _cu_calcola(d)
        r = mm.proiezione(d, prof, c, None, 2000, 42)["anni"][20]
        larghezze[corr] = r["p90"] - r["p10"]
    assert larghezze[1.0] > larghezze[None] * 1.02, larghezze
    tmp = tempfile.mkdtemp()
    try:
        d = _cu_nucleo(); d["nucleo"] = {"correlazione_redditi": -0.99}
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "c.json"), d), cwd=tmp)
        assert rc == 1 and "con questi due profili sta tra" in se and so == "", se
        d = _cu_nucleo(); d["persone"][0]["override"]["rho"] = 1; d["nucleo"] = {"correlazione_redditi": 0.5}
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "r.json"), d), cwd=tmp)
        assert rc == 1 and "ZeroDivisionError" not in se and "con questi due profili sta tra" in se
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
```

(`_cu_calcola` legge la correlazione da `dati["nucleo"]` attraverso `vista_nucleo`: nessun parametro in più.)

- [ ] **Step 2: verifica che falliscano** — `--only "O2 nucleo"`.
- [ ] **Step 3: implementa** `correlazione_propria`, `proiezione` sulla vista, `stampa_proiezione`.
- [ ] **Step 4: verifica** — `--only "O2 nucleo"` e `--only "T15 capitale umano"` superati (i T15 fissano che con una persona fascia e righe non si spostano di un decimale).
- [ ] **Step 5: mutanti**: `rng2` sostituito da `rng` (cade «seconda persona vuota»); risparmio sempre intero finché uno lavora (cade `versato(t_dopo)`); `c` ignorato (cade la larghezza). **README e commit** — `git commit -m "feat: proiezione e Monte Carlo del nucleo, con la correlazione tra i redditi (ondata 2)"`.

---

### Task 4: Sovrapposizione per settore, sensibilità per persona, «il reddito si ferma», report e JSON

**Files:**
- Modify: `skills/it-pianificazione-obiettivi/assets/capitale-umano.py` (`sovrapposizione`, `stampa_settore`, `sensibilita`, `stampa_sensibilita`, `NOMI_PARAMETRI`, `main()`, docstring)
- Test: `tests/run_tests.py`

**Interfaces:**
- Produces:
  - `sovrapposizione(posizioni, composizione, settore, F_az, HC_az, pesi_mondo, HC_az_totale=None)` — come oggi; con `HC_az_totale` il denominatore dell'esposizione combinata è `F_az + HC_az_totale` (default: `HC_az`).
  - `sovrapposizione_nucleo(posizioni, composizione, vista, bilancio, pesi_mondo) -> tuple[list[dict], list[int]]` — una voce per settore distinto, nell'ordine in cui compare, ognuna con le chiavi di `sovrapposizione` più `persone` (i numeri di chi è in quel settore); secondo valore: le persone senza settore. Settore di una persona: `persona.settore` o `profilo.settore_default`.
  - `sensibilita(dati, profilo, c) -> list[dict]` — ogni riga ha in più `persona` (1, 2 o `None` per `r_f`). Con due persone: `s`, `nu`, `g`, `p_u` per ciascuna, `r_f` comune, e il parametro nuovo `reddito_fermo` (variante `"da oggi"`) per ciascuna: `netto_annuo`, `tfr_annuo`, `contributo_datore_fp` di quella persona a zero. Ordine: per ampiezza del gruppo (parametro, persona). Con una persona le nove righe di oggi, con `persona: 1`, e nessun `reddito_fermo`.
  - `NOMI_PARAMETRI["reddito_fermo"] = "il reddito si ferma"`.
- JSON di `--json` (spec §6.7): chiavi di oggi più `n_persone`, `persone` (le voci di `bilancio["persone"]`, ciascuna con il suo `profilo_usato`), `settori` (lista, vuota senza `--composizione`), `eta_sorpasso_2`. `settore` è la voce di `settori` con il `rapporto` più alto (`None` se la lista è vuota o nessuna ha un rapporto: allora la prima); `profilo_usato` al primo livello è quello della persona 1.
- Report con due persone: intestazione `   Nucleo di due redditi` seguita da una riga per persona (`   persona 1: profilo …, 35 anni, pensione a 67, netto € … l'anno`); nella sensibilità la colonna del parametro porta «(persona N)»; sotto la tabella della sensibilità: `   «Il reddito si ferma»: capitale umano di quella persona a zero da oggi; la sua pensione resta quella dichiarata, nella realtà sarebbe più bassa.`; nella diagnosi 4 una sezione per settore e, se serve, `   Senza settore, fuori da questa diagnosi: persona N.`
- Errore di oggi mantenuto: con `--composizione`, se **nessuna** persona ha un settore.
- Si toglie da `main()` l'errore provvisorio del Task 1.

- [ ] **Step 1: test che falliscono**

```python
@test("O2 nucleo: sovrapposizione per settore distinto, stesso settore sommato, persona senza settore nel denominatore")
def t_o2_nucleo_settori():
    d = _cu_nucleo()
    m, prof, c = _cu_calcola(d)
    comp = {"IE00B4L5Y983": {"Information Technology": 0.25, "Financials": 0.15, "Health Care": 0.60}}
    b = m.bilancio(d, prof, c)
    A = 60000
    HC_az = [x["HC_az"] for x in b["persone"]]
    righe, senza = m.sovrapposizione_nucleo(d["posizioni"], comp, m.vista_nucleo(d, prof, c), b, m.PESI_MONDO)
    assert [r["settore"] for r in righe] == ["Information Technology"] and senza == [2]      # il pubblico non ha settore
    assert abs(righe[0]["esposizione_combinata"] - (A * 0.25 + HC_az[0]) / (A + sum(HC_az))) < 1e-12
    d["persone"][1]["settore"] = "Financials"
    righe, senza = m.sovrapposizione_nucleo(d["posizioni"], comp, m.vista_nucleo(d, prof, c), b, m.PESI_MONDO)
    assert [(r["settore"], r["persone"]) for r in righe] == [("Information Technology", [1]), ("Financials", [2])] and senza == []
    assert abs(righe[1]["esposizione_combinata"] - (A * 0.15 + HC_az[1]) / (A + sum(HC_az))) < 1e-12
    d["persone"][1]["settore"] = "Information Technology"
    righe, _ = m.sovrapposizione_nucleo(d["posizioni"], comp, m.vista_nucleo(d, prof, c), b, m.PESI_MONDO)
    assert len(righe) == 1 and righe[0]["persone"] == [1, 2]
    assert abs(righe[0]["esposizione_combinata"] - (A * 0.25 + sum(HC_az)) / (A + sum(HC_az))) < 1e-12


@test("O2 nucleo: sensibilità per persona e «il reddito si ferma» uguale al bilancio ricalcolato; assente con una persona")
def t_o2_nucleo_sensibilita():
    d = _cu_nucleo()
    m, prof, c = _cu_calcola(d)
    righe = m.sensibilita(d, prof, c)
    base = m.bilancio(d, prof, c)
    assert {(r["parametro"], r["persona"]) for r in righe} == {(p, n) for p in ("s", "nu", "g", "p_u", "reddito_fermo") for n in (1, 2)} | {("r_f", None)}
    assert len(righe) == 2 * 7 + 2 + 2
    for n in (1, 2):
        fermo = copy.deepcopy(d)
        fermo["persone"][n - 1].update(netto_annuo=0, tfr_annuo=0, contributo_datore_fp=0)
        atteso = m.bilancio(fermo, prof, c)
        r = next(x for x in righe if x["parametro"] == "reddito_fermo" and x["persona"] == n)
        assert abs(r["HC"] - atteso["HC"]) < 0.01 and abs(r["delta"] - (atteso["esposizione_totale"] - base["esposizione_totale"])) < 1e-12
        assert abs(r["HC"] - base["persone"][2 - n]["HC"]) < 0.01                # resta il capitale umano dell'altra
    gruppi = [(r["parametro"], r["persona"]) for r in righe]
    assert all(gruppi.index(g) + gruppi.count(g) - 1 == len(gruppi) - 1 - gruppi[::-1].index(g) for g in set(gruppi))   # varianti vicine
    # una persona già in pensione: la sua riga «il reddito si ferma» ha differenza zero
    mista = copy.deepcopy(d); mista["persone"][1].update(netto_annuo=0, tfr_annuo=0, eta=70, eta_pensione=67)
    mm, pm, cm = _cu_calcola(mista)
    r = next(x for x in mm.sensibilita(mista, pm, cm) if x["parametro"] == "reddito_fermo" and x["persona"] == 2)
    assert r["delta"] == 0
    uno = _cu_esempio()
    pr1 = m.profilo_effettivo(uno["persona"], m.carica_profili())
    r1 = m.sensibilita(uno, pr1, {"R_F": 0.01, "NU_PENSIONE": 0.0075, "ETA_FINE": 90, "ETA_PENSIONE": 67, "PENSIONE_NETTA": 18000})
    assert len(r1) == 9 and all(r["parametro"] != "reddito_fermo" for r in r1)


@test("O2 nucleo: report e JSON dell'esempio del nucleo, con e senza composizione")
def t_o2_nucleo_report():
    tmp = tempfile.mkdtemp()
    try:
        N = asset("it-pianificazione-obiettivi", "esempio-capitale-umano-nucleo.json")
        comp = os.path.join(tmp, "composizione.csv")
        open(comp, "w", encoding="utf-8").write("strumento;settore;peso\nIE00B4L5Y983;Information Technology;25\n"
                                                "IE00B4L5Y983;Financials;15\nIE00B4L5Y983;Health Care;60\n")
        out = os.path.join(tmp, "o.json")
        rc, so, se = _cu("--dati", N, "--composizione", comp, "--json", out, cwd=tmp)
        assert rc == 0, se
        for testo in ("Nucleo di due redditi", "persona 1: profilo privato_ciclico", "persona 2: profilo pubblico",
                      "Fondo pensione (persona 2)", "il reddito si ferma", "nella realtà sarebbe più bassa",
                      "Senza settore, fuori da questa diagnosi: persona 2", "non modifica i target"):
            assert testo in so, testo
        j = json.load(open(out, encoding="utf-8"))
        assert j["n_persone"] == 2 and [p["persona"] for p in j["persone"]] == [1, 2]
        assert j["persone"][1]["profilo_usato"]["nome"] == "pubblico" and j["profilo_usato"]["nome"] == "privato_ciclico"
        assert len(j["settori"]) == 1 and j["settore"] == j["settori"][0] and "eta_2" in j["proiezione"][0]
        assert all("persona" in r for r in j["sensibilita"]) and j["bilancio"]["n_persone"] == 2
        rc, so, se = _cu("--dati", N, "--json", out, cwd=tmp)
        j = json.load(open(out, encoding="utf-8"))
        assert rc == 0 and j["settori"] == [] and j["settore"] is None
        # con --composizione e nessun settore nel nucleo: l'errore di oggi
        d = _cu_nucleo(); d["persone"][0].pop("settore"); d["persone"][0]["profilo"] = "privato_stabile"
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "s.json"), d), "--composizione", comp, cwd=tmp)
        assert rc == 1 and "settore" in se
        # --set ETA_FINE vale per tutti; chiavi sconosciute dentro una persona segnalate
        d = _cu_nucleo(); d["persone"][0]["etaa"] = 1
        rc, so, se = _cu("--dati", _scrivi_json(os.path.join(tmp, "k.json"), d), "--set", "ETA_FINE=88", "--json", out, cwd=tmp)
        assert rc == 0 and "persone[0].etaa" in so, se
        assert [p["profilo_usato"]["eta_fine"] for p in json.load(open(out, encoding="utf-8"))["persone"]] == [88, 88]
        # una persona: chiavi nuove con i valori di oggi
        rc, so, se = _cu("--json", out, cwd=tmp)
        j = json.load(open(out, encoding="utf-8"))
        assert rc == 0 and j["n_persone"] == 1 and len(j["persone"]) == 1 and j["settori"] == [] and j["eta_sorpasso_2"] is None
        assert "eta_2" not in j["proiezione"][0] and "Nucleo" not in so
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
```

Qui si registra anche `t_o2_nucleo_ingresso` del Task 1 per intero, al posto del test provvisorio.

- [ ] **Step 2: verifica che falliscano** — `--only "O2 nucleo"`.
- [ ] **Step 3: implementa.** Per il report di una persona: salva prima l'output di oggi (`python3 skills/it-pianificazione-obiettivi/assets/capitale-umano.py > /tmp/prima.txt`, e lo stesso con `--composizione skills/it-pianificazione-obiettivi/assets/esempio-composizione.csv`), poi confrontalo con `diff` dopo le modifiche: nessuna differenza.
- [ ] **Step 4: verifica** — `--only "O2 nucleo"`, `--only "T15"`, `--only "capitale umano"`, `--only "look-through"` superati.
- [ ] **Step 5: mutanti**: denominatore della sovrapposizione senza la persona fuori settore; `reddito_fermo` che azzera anche la pensione; `settore` del JSON = primo invece del più sovrappesato (aggiungere al test dei settori un caso con due settori in cui il secondo ha il rapporto più alto, e asserire sul JSON, se il mutante sopravvive). **README e commit** — `git commit -m "feat: sovrapposizione per settore, sensibilità per persona e «il reddito si ferma» nel nucleo (ondata 2)"`.

---

### Task 5: Cruscotto e `it-revisione`

**Files:**
- Modify: `skills/it-revisione/assets/genera-cruscotto.py` (`_capitale_umano`, la docstring del bundle, `CAMPI_NON_EURO`, `confronta`, la classificazione di `confronto.nucleo_cambiato` accanto a `versioni_diverse`, l'avviso a terminale accanto a quello delle versioni diverse)
- Modify: `skills/it-revisione/assets/cruscotto.html` (`sezioneCapitaleUmano`, la tabella del confronto accanto alla nota `versioni_diverse`)
- Modify: `skills/it-revisione/SKILL.md` (riga «Capitale umano» della tabella del contratto, passo che la usa; `version: "0.11"`)
- Test: `tests/run_tests.py` (accanto ai test «T17 cruscotto»)

**Interfaces:**
- Consumes: il JSON di `capitale-umano.py --json` con `n_persone`.
- Produces nel bundle: `capitale_umano.n_persone` (1 o 2; 1 se il JSON non ha la chiave; altri valori: l'errore che il generatore dà già per un campo fuori forma), in `CAMPI_NON_EURO`; `confronto.nucleo_cambiato` (booleano), trattato dalla versione anonimizzata come `versioni_diverse`.
- `confronta(prima, ora)`: `nucleo_cambiato` è vero se entrambi i bundle hanno la sezione `capitale_umano` e il loro `n_persone` (1 se manca) è diverso; quando è vero, le righe con sezione `capitale_umano` non entrano in `voci`.
- Pagina: con `n_persone == 2` una nota sotto l'introduzione della sezione, `Nucleo di due redditi: i valori sono la somma; l'asse dei grafici è l'età della persona 1.`, e le etichette accessibili dei due grafici dicono «per età della persona 1». Con `confronto.nucleo_cambiato` una nota sotto la tabella del confronto: `Capitale umano: non confrontato, perché tra le due revisioni è cambiato il numero dei redditi del nucleo.` Lo stesso testo esce a terminale dal generatore.
- `SKILL.md`: nella riga del contratto, «i valori sono del nucleo quando `n_persone` è 2»; nel passo del confronto, che il capitale umano non si confronta se `confronto.nucleo_cambiato` è vero.

- [ ] **Step 1: test che falliscono.** Si scrivono sul modello dei test T17 esistenti (stessi helper per generare bundle e pagina; leggere `grep -n '^@test("T17' tests/run_tests.py` e i tre test più vicini a «confronto» e «anonimizzata»). Nomi e asserzioni:

  - `@test("O2 cruscotto: n_persone nel bundle e classificato; un JSON senza la chiave vale 1")` — bundle dal JSON del nucleo: `bundle["capitale_umano"]["n_persone"] == 2` e 12 voci; dal JSON di una persona senza la chiave (tolta a mano): `== 1`; `"capitale_umano.n_persone" in mod.CAMPI_NON_EURO`; la versione anonimizzata del bundle del nucleo conserva `n_persone == 2`, le 12 etichette delle voci invariate e nessun importo in chiaro (lo stesso controllo dei test T17 sulla versione anonimizzata).
  - `@test("O2 cruscotto: se cambia il numero dei redditi il capitale umano esce dal confronto e la pagina lo dice, anche anonimizzata")` — `c = mod.confronta(bundle_una_persona, bundle_nucleo)`: `c["nucleo_cambiato"] is True`, nessuna voce con `sezione == "capitale_umano"`, le voci delle altre sezioni presenti; `mod.confronta(bundle_nucleo, bundle_nucleo)["nucleo_cambiato"] is False` con le quattro voci del capitale umano; un bundle precedente senza `n_persone` (com'è un archivio della 0.13.0) contro il nucleo: `True`; contro una persona: `False`; con un bundle senza sezione `capitale_umano`: `False`. Guardia: ogni riga di `mod.CONFRONTI` e di `_confronti_generati` con sezione `capitale_umano` è esclusa (il test costruisce l'elenco dalle strutture del modulo, non lo ricopia). Dopo `anonimizza`: `nucleo_cambiato` ancora vero e nessuna voce del capitale umano.
  - `@test("O2 cruscotto: pagina con il nucleo nel browser, normale e anonimizzata")` (Playwright, come i test T17 della pagina) — la sezione Capitale umano contiene «Nucleo di due redditi», 12 barre nel bilancio, nessun errore in console; con il confronto e `nucleo_cambiato`, la sezione del confronto contiene «è cambiato il numero dei redditi»; la pagina di una persona non contiene «Nucleo di due redditi».

- [ ] **Step 2: verifica che falliscano** — `PLAYWRIGHT_CHROMIUM_EXECUTABLE=/opt/pw-browsers/chromium RICHIEDI_BROWSER=1 python3 tests/run_tests.py --only "O2 cruscotto"`.
- [ ] **Step 3: implementa.**
- [ ] **Step 4: verifica** — `--only "O2 cruscotto"` e `--only "cruscotto"` (tutti i T17) superati, con il browser.
- [ ] **Step 5: mutanti**: `nucleo_cambiato` sempre falso; voci del capitale umano non tolte; `n_persone` tolto da `CAMPI_NON_EURO` (deve cadere il test sulla versione anonimizzata). **README e commit** — `git commit -m "feat: il cruscotto legge il nucleo e non confronta il capitale umano quando cambia il numero dei redditi (ondata 2)"`.

---

### Task 6: Documentazione, esempi, ROADMAP e versioni

**Files:**
- Modify: `skills/it-pianificazione-obiettivi/references/capitale-umano.md` — indice; in «Il modello» la somma del nucleo; sezione nuova «Due redditi: il nucleo» (schema `persone`, cosa sta nella persona e cosa nel nucleo, risparmio in proporzione ai redditi in corso, asse della proiezione, correlazione tra i redditi con l'indicazione d'uso, «il reddito si ferma» e il suo limite, sovrapposizione per settore); sezione nuova «La volatilità personale dall'estratto INPS» (cosa stampa `importa-previdenza.py`, l'ipotesi del 20%, come usarla con `override.sigma_h`, che muove solo la fascia, i limiti della spec §5.6); «I dati e come lanciarlo» con l'esempio del nucleo e le regole su `--from`/`--set`; «Limiti» (cade «un solo reddito», entrano i limiti della spec §12); bibliografia con Carroll e Samwick (1997), JME 40(1), pp. 41-71.
- Modify: `skills/it-pianificazione-obiettivi/SKILL.md` (Step 8: una frase sul nucleo e una sulla volatilità personale; elenco dei file con `esempio-capitale-umano-nucleo.json`; `version: "0.26"`; restare sotto le 500 righe)
- Modify: `commands/capitale-umano.md` (description e testo: uno o due redditi)
- Modify: `README.md` (versioni delle skill; dove descrive la lente; conteggio e tabelle dei test)
- Modify: `CHANGELOG.md` («Non rilasciato»: la voce 2.2; chiavi aggiunte al JSON di `capitale-umano.py`; i due campi del bundle; «Output cambiati: nessuno per chi usa `persona`»; blocchi `#### v0.26` e `#### v0.11` delle due skill)
- Modify: `ROADMAP.md` (ondata 2 spuntata nel programma di completamento; i due sviluppi di T15 tolti dall'elenco degli sviluppi successivi, restano aggiustamento dei target e polizza vita)
- Test: `tests/run_tests.py`

- [ ] **Step 1: test che fallisce**

```python
@test("O2 nucleo: il look-through legge le posizioni dal file del nucleo; reference, skill e comando parlano di due redditi")
def t_o2_nucleo_documenti():
    LT = asset("it-pianificazione-obiettivi", "look-through-portafoglio.py")
    N = asset("it-pianificazione-obiettivi", "esempio-capitale-umano-nucleo.json")
    rc, out = run_script(LT, "--dati", N, "--composizione", asset("it-pianificazione-obiettivi", "esempio-composizione.csv"))
    assert rc == 0, out[-400:]
    ref = open(os.path.join(SKILLS, "it-pianificazione-obiettivi", "references", "capitale-umano.md"), encoding="utf-8").read()
    for testo in ("persone", "correlazione_redditi", "il reddito si ferma", "override.sigma_h", "Carroll", "esempio-capitale-umano-nucleo.json"):
        assert testo in ref, testo
    assert "Un solo reddito" not in ref
    skill = open(os.path.join(SKILLS, "it-pianificazione-obiettivi", "SKILL.md"), encoding="utf-8").read()
    assert "esempio-capitale-umano-nucleo.json" in skill and "nucleo" in skill
    assert "due redditi" in open(os.path.join(RADICE, "commands", "capitale-umano.md"), encoding="utf-8").read()
```

(Gli argomenti di `look-through-portafoglio.py` e i nomi `SKILLS`/`RADICE` vanno presi dai test esistenti del look-through: se l'opzione delle posizioni ha un altro nome, si usa quello.)

- [ ] **Step 2:** verifica che fallisca; **Step 3:** scrivi i testi, sul modello dei commit di documentazione dell'ondata 1 (`git show a9852f4 --stat`); l'esempio svolto della reference resta quello di una persona.
- [ ] **Step 4:** suite completa con il comando delle Global Constraints: tutta verde. Poi `claude plugin validate --strict .` se il comando c'è nella sessione (altrimenti lo fa la CI).
- [ ] **Step 5:** `git commit -m "docs: nucleo e volatilità personale in reference, skill, comando, README, CHANGELOG e ROADMAP; it-pianificazione-obiettivi 0.26, it-revisione 0.11 (ondata 2)"`.
