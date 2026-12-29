# Ondata 4, protezione — cruscotto e revisione annuale: piano di implementazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Il cruscotto riconosce il JSON di `fabbisogno-protezione.py` e disegna la sezione «Protezione», anche nella versione anonimizzata e nel confronto tra revisioni; `it-revisione` legge il fabbisogno nel contratto di input e nel template.

**Architecture:** Come per ponte e riscatto: una firma in `FIRME`, un estrattore che porta nel bundle solo ciò che la pagina disegna, ogni campo classificato per la versione anonimizzata, una sezione nuova nel template in SVG senza risorse esterne. Nessun ricalcolo nella pagina.

**Tech Stack:** Python ≥ 3.11; `cruscotto.html` (HTML, CSS e JavaScript in un file, SVG disegnato a mano); Playwright con Chromium per i test della pagina.

**Spec:** `docs/sviluppo/specs/2026-12-29-ondata-4-protezione-design.md`, §8.3. **Viene dopo** `docs/sviluppo/piani/2026-12-29-ondata-4-protezione-modello.md`, di cui usa il JSON (Task 8 di quel piano) e i helper dei test (`FP`, `_cu_sintetico()`).

## Global Constraints

- **La pagina non porta testi scritti dall'utente** né descrizioni delle coperture: dal JSON passano numeri, età, eventi, stati del gate. Gli avvisi dello script non entrano nel bundle; ne passa solo il numero (`avvisi_omessi`).
- **Versione anonimizzata**: ogni campo numerico nuovo del bundle sta in `CAMPI_EURO` o in `CAMPI_NON_EURO`, altrimenti la guardia esistente lo scarta e il suo test fallisce. Gli importi diventano indice; età e anni restano. Il conto fiscale esce dalla versione anonimizzata: con i tetti di legge noti, premio e detrazione ridarebbero la scala in euro.
- **Mai un prodotto, una compagnia, una raccomandazione** nel template: stesse parole vietate del primo piano; la sezione chiude con il disclaimer del JSON.
- **Bundle**: la versione resta quella attuale; la sezione è `protezione`, `null` quando il JSON non c'è. Una pagina o un archivio di prima, senza la sezione, si legge come sempre.
- **Template**: tema chiaro e scuro, 375 px, nessuna risorsa esterna, numeri in italiano; le regole e le classi sono quelle delle sezioni esistenti.
- **Test.** `python3 -B tests/run_tests.py --only "O4 cruscotto"`; suite completa con `PLAYWRIGHT_CHROMIUM_EXECUTABLE=/opt/pw-browsers/chromium RICHIEDI_BROWSER=1 RICHIEDI_LIBREOFFICE=1 python3 -B tests/run_tests.py --skip freshness`.
- **README dopo ogni test nuovo** (conteggio e `--tabella-test`); **commit** in italiano con le righe di attribuzione, uno per task.

## Review Focus

1. **Due JSON di protezione passati insieme**: errore esplicito come per gli altri tipi doppi, non l'ultimo che vince in silenzio. Test nel Task 1.
2. **Persona senza fabbisogno in caso di morte** (`morte: null`) o già in pensione (entrambi `null`): la pagina scrive perché manca la curva, senza `NaN`, `null` o `undefined` nel testo. Test nel Task 2.
3. **Serie di un solo anno** (a un anno dalla pensione): il grafico a linea non divide per zero e mostra un punto. Test nel Task 2.
4. **Revisione precedente senza la sezione** (archivio della 0.14.0): il confronto non elenca voci di protezione e non segna «non più presente». Test nel Task 3.
5. **Versione anonimizzata con il gate aperto**: la lettura operativa resta, senza importi; nessun euro né premio nella pagina. Test nel Task 1.

## File

| File | Responsabilità |
|---|---|
| `skills/it-revisione/assets/genera-cruscotto.py` (modifica) | Firma, estrattore, classificazione, confronto |
| `skills/it-revisione/assets/cruscotto.html` (modifica) | Sezione «Protezione» |
| `skills/it-revisione/SKILL.md`, `assets/template-revisione.md`, `commands/cruscotto.md` (modifica) | Contratto di input, template, passo 6 |
| `tests/run_tests.py` (modifica) | Test «O4 cruscotto …», `_json_esempio()` |

---

### Task 1: Firma, bundle e versione anonimizzata

**Files:** Modify `skills/it-revisione/assets/genera-cruscotto.py`, `tests/run_tests.py`

**Interfaces:**
- Consumes: il JSON di `fabbisogno-protezione.py` (primo piano, Task 8).
- Produces:
  - in `FIRME`: `("protezione", lambda d: _ha(d, "perimetro", "persone", "fisco", "disclaimer"))`, messa prima di ogni firma che potrebbe riconoscere lo stesso file;
  - nel bundle: `protezione = {"dati_esempio": bool, "legame": str | None, "n_a_carico": int, "prestazioni_inps": bool, "persone": [{"persona": int, "eta": int, "morte": E | None, "invalidita": E | None}], "fisco": [{"persona": int, "premio_pagato", "premio_nel_tetto", "detrazione", "detrazione_utilizzabile", "premio_netto", "tetto_residuo", "n_premi_non_ammessi": int}] | None, "avvisi_omessi": int, "disclaimer": str}`, con `E = {"oggi": float, "oggi_bisogni": float | None, "picco": float, "eta_picco": int, "eta_esaurimento": int | None, "andamento": str, "gate_aperto": bool, "motivi_gate": [str], "serie": [{"eta": int, "fabbisogno": float, "coperto": float}]}`;
  - classificazione: in `CAMPI_EURO` `protezione.persone[].morte.oggi`, `.oggi_bisogni`, `.picco`, `.serie[].fabbisogno`, `.serie[].coperto` e gli stessi sotto `invalidita`; in `CAMPI_NON_EURO` età, `persona`, `n_a_carico`, `avvisi_omessi`; `anonimizza()` pone `protezione.fisco` a `None`;
  - in `_json_esempio()` dei test: `("protezione.json", OB("fabbisogno-protezione.py"), [])` (senza argomenti lo script gira sul suo esempio: due persone, coperture, `dati_esempio` vero), fuori da `_tutti_i_json()` se questo cambia valori chiusi dei test esistenti (in tal caso dirlo nel commento, come per `mc-uscita.json`).

- [ ] **Step 1: test che falliscono**

```python
@test("O4 cruscotto: il JSON di protezione riconosciuto con una firma sola, bundle con i valori di origine e senza testi dell'utente")
def t_o4_cruscotto_bundle():
    mod, js = carica_modulo(asset("it-revisione", "genera-cruscotto.py")), _json_esempio()
    p = json.load(open(js["protezione.json"], encoding="utf-8"))
    assert mod.riconosci(p) == "protezione" and sum(1 for _, f in mod.FIRME if f(p)) == 1
    for nome in js:                                                           # nessun altro JSON del plugin ha questa firma
        if nome != "protezione.json":
            assert mod.riconosci(json.load(open(js[nome], encoding="utf-8"))) != "protezione", nome
    rc, so, se, b, html = _cruscotto(js["protezione.json"])
    assert rc == 0 and "protezione" in so.split("Sezioni:")[1], se[-300:]
    pr = b["protezione"]
    assert pr["dati_esempio"] is True and len(pr["persone"]) == 2 and pr["disclaimer"] == p["disclaimer"]
    e, o = pr["persone"][0]["morte"], p["persone"][0]["morte"]
    assert e["oggi"] == o["oggi"]["reddito_perso"]["fabbisogno"] and e["picco"] == o["forma"]["picco"]
    assert [r["fabbisogno"] for r in e["serie"]] == [r["fabbisogno"] for r in o["serie"]]
    assert e["gate_aperto"] is False and e["motivi_gate"] == ["dati d'esempio"]
    assert pr["avvisi_omessi"] == len(p["avvisi"]) and all(a not in html for a in p["avvisi"])
    assert pr["fisco"][1]["n_premi_non_ammessi"] == 1
    rc, _, se, _, _ = _cruscotto(js["protezione.json"], _json_variante("protezione.json", lambda d: None))
    assert rc == 1 and "protezione" in se and "Traceback" not in se, se[-300:]   # due JSON dello stesso tipo
    def monco(d):
        del d["fisco"]
    assert mod.riconosci(json.load(open(_json_variante("protezione.json", monco), encoding="utf-8"))) != "protezione"

@test("O4 cruscotto: versione anonimizzata, importi in indice, conto fiscale assente, ogni campo classificato")
def t_o4_cruscotto_anonimo():
    mod, js = carica_modulo(asset("it-revisione", "genera-cruscotto.py")), _json_esempio()
    tmp = os.path.dirname(js["cu.json"])
    cu = _scrivi_json(os.path.join(tmp, "cu-sint.json"), _cu_sintetico())
    dati = _scrivi_json(os.path.join(tmp, "prot-dati.json"), {"legame": "coniugi"})
    rc, out = run_script(FP, "--from", cu, "--dati", dati, "--json", "prot-sint.json", cwd=tmp)
    assert rc == 0, out[-300:]
    rc, so, se, b, html = _cruscotto(os.path.join(tmp, "prot-sint.json"), extra=("--anonimo",))
    assert rc == 0, se[-300:]
    pr = b["protezione"]
    assert pr["fisco"] is None and pr["persone"][0]["morte"]["gate_aperto"] is True
    assert pr["persone"][0]["morte"]["oggi"] != 120_000 and pr["persone"][0]["morte"]["eta_esaurimento"] == 44
    assert "€" not in html.split('id="sez-protezione"')[1].split("</section>")[0]
    for percorso in ("protezione.persone[].morte.oggi", "protezione.persone[].invalidita.serie[].coperto"):
        assert percorso in mod.CAMPI_EURO, percorso
    assert "protezione.persone[].morte.eta_picco" in mod.CAMPI_NON_EURO
```

Se `_cruscotto` passa `--anonimo` in altro modo nei test esistenti, usare quello.

- [ ] **Step 2:** `--only "O4 cruscotto"` → FAIL (`KeyError: 'protezione.json'`, poi firma assente).
- [ ] **Step 3:** aggiungere il lancio a `_json_esempio()`, la firma, l'estrattore nello stile di quelli di ponte e riscatto (campo mancante → «manca …», rc 1), le classificazioni, il ramo di `anonimizza()`.
- [ ] **Step 4:** `--only "O4 cruscotto"` e `--only cruscotto` → PASS (la guardia sui campi non classificati e quella sui «lordi» restano verdi).
- [ ] **Step 5:** commit `feat: il cruscotto riconosce il fabbisogno di protezione, anche anonimizzato (ondata 4)`.

---

### Task 2: La sezione «Protezione» nella pagina

**Files:** Modify `skills/it-revisione/assets/cruscotto.html`, `tests/run_tests.py`

**Interfaces:**
- Consumes: `bundle.protezione` del Task 1.
- Produces: `<section id="sez-protezione">`, dopo la sezione del capitale umano, assente quando `protezione` è `null`. Contenuto: una riga di perimetro (legame, numero delle persone a carico, «al lordo delle prestazioni INPS» se `prestazioni_inps` è falso, «dati d'esempio» se lo sono); per ogni persona ed evento un riquadro con fabbisogno oggi (le due misure se c'è `oggi_bisogni`), picco ed età, «si esaurisce verso i NN anni» o «fino alla pensione», andamento, e un grafico a linee per età con due serie, fabbisogno e capitale coperto; dove l'evento è `null`, la frase «nessuna persona dipende da questo reddito» (morte) o «già in pensione»; lo stato del gate con i motivi quando è chiuso; la tabella del fisco per contribuente se `fisco` non è `null`; il disclaimer.

- [ ] **Step 1: test che fallisce**

```python
@test("O4 cruscotto nel browser: sezione Protezione con le curve, numeri in italiano, casi senza curva, anonimizzata senza euro")
def t_o4_cruscotto_pagina():
    js = _json_esempio()
    tmp = os.path.dirname(js["cu.json"])
    def pagina(cu, dati, *extra):
        c = _scrivi_json(os.path.join(tmp, "cu-p.json"), cu)
        d = _scrivi_json(os.path.join(tmp, "prot-p.json"), dati)
        rc, out = run_script(FP, "--from", c, "--dati", d, "--json", "prot-out.json", cwd=tmp)
        assert rc == 0, out[-300:]
        rc, _, se, b, html = _cruscotto(os.path.join(tmp, "prot-out.json"), extra=extra)
        assert rc == 0, se[-300:]
        return html
    quasi = _cu_sintetico(due=False); quasi["persone"][0]["eta_pensione"] = 41
    sync_playwright, lancia = browser()
    with sync_playwright() as pw:
        br = lancia(pw)
        try:
            page, errori, eccezioni, _ = _apri_cruscotto(br, pagina(_cu_sintetico(), {"legame": "coniugi"}))
            assert errori == [] and eccezioni == [], (errori, eccezioni)
            testo = page.inner_text("#sez-protezione")
            assert page.locator("#sez-protezione svg").count() == 4          # due persone, due eventi
            assert "€120.000" in testo and "44 anni" in testo and "fino alla pensione" in testo, testo[:900]
            assert "al lordo delle prestazioni INPS" in testo and "non è consulenza" in testo
            for brutto in ("NaN", "undefined", "null"):
                assert brutto not in testo, brutto
            page, errori, eccezioni, _ = _apri_cruscotto(br, pagina(_cu_sintetico(due=False), {}))
            testo = page.inner_text("#sez-protezione")
            assert errori == [] and "nessuna persona dipende da questo reddito" in testo and page.locator("#sez-protezione svg").count() == 1
            page, errori, eccezioni, _ = _apri_cruscotto(br, pagina(quasi, {}))   # serie di un anno
            assert errori == [] and eccezioni == [] and "NaN" not in page.inner_html("#sez-protezione")
            page, errori, eccezioni, _ = _apri_cruscotto(br, pagina(_cu_sintetico(), {"legame": "coniugi"}, "--anonimo"))
            testo = page.inner_text("#sez-protezione")
            assert errori == [] and "€" not in testo and "44 anni" in testo and "detrazione" not in testo.lower()
            page.set_viewport_size({"width": 375, "height": 800})
            assert page.evaluate("document.documentElement.scrollWidth <= 375")
        finally:
            br.close()
    rc, _, _, b, html = _cruscotto(js["alloc.json"])
    assert b["protezione"] is None and 'id="sez-protezione"' not in html.split("<script")[0]
```

Adattare l'ultima asserzione al modo in cui il template nasconde le sezioni vuote (le sezioni esistenti fanno da modello); il resto è vincolante.

- [ ] **Step 2:** FAIL (sezione assente). **Step 3:** disegnare la sezione con le funzioni di grafico già nel template (linee per età come nella proiezione del capitale umano). **Step 4:** `--only "O4 cruscotto"` e `--only "cruscotto nel browser"` → PASS. **Step 5:** commit `feat: sezione Protezione del cruscotto (ondata 4)`.

---

### Task 3: Confronto tra revisioni e `it-revisione`

**Files:** Modify `skills/it-revisione/assets/genera-cruscotto.py`, `skills/it-revisione/SKILL.md`, `skills/it-revisione/assets/template-revisione.md`, `commands/cruscotto.md`, `tests/run_tests.py`

**Interfaces:**
- Produces: in `CONFRONTI`, per ogni persona, le voci `protezione_picco_morte_N` e `protezione_picco_invalidita_N` (formato euro, etichette «Fabbisogno in caso di morte, persona N (picco)» e simile); escono dal confronto, con una riga che lo dice, se tra le due revisioni cambia `legame`, il numero delle persone a carico o `prestazioni_inps`, come fa `nucleo_cambiato` per il capitale umano (campo `confronto.protezione_cambiata`, classificato).
- In `it-revisione/SKILL.md`: una riga del «Contratto di input» (dominio «Protezione» → `fabbisogno-protezione.py --json` → `persone[].morte.oggi.reddito_perso.fabbisogno`, `persone[].invalidita…`, `forma.eta_esaurimento`, `forma.primo_anno_scoperto`, `fisco.contribuenti[].detrazione` → sezione del report, non una cella dell'Excel) e il JSON nell'elenco del passo 6; in `template-revisione.md` il paragrafo «Protezione» con le stesse grandezze e il disclaimer; in `commands/cruscotto.md` il file nell'elenco.

- [ ] **Step 1: test che fallisce**

```python
@test("O4 cruscotto: confronto del picco tra due revisioni, fuori se cambia il perimetro, archivio di prima senza la sezione; contratto di it-revisione")
def t_o4_cruscotto_confronto():
    mod, js = carica_modulo(asset("it-revisione", "genera-cruscotto.py")), _json_esempio()
    ora = mod.costruisci_bundle([js["protezione.json"]]) if hasattr(mod, "costruisci_bundle") else _cruscotto(js["protezione.json"])[3]
    prima = copy.deepcopy(ora)
    prima["protezione"]["persone"][0]["morte"]["picco"] = ora["protezione"]["persone"][0]["morte"]["picco"] + 10_000
    voci = {v["id"]: v for v in mod.confronta(prima, ora)["voci"]}
    assert voci["protezione_picco_morte_1"]["delta"] == -10_000
    cambiato = copy.deepcopy(prima); cambiato["protezione"]["n_a_carico"] += 1
    c = mod.confronta(cambiato, ora)
    assert c["protezione_cambiata"] is True and not any(v["id"].startswith("protezione_") for v in c["voci"])
    senza = copy.deepcopy(ora); senza["protezione"] = None                    # archivio di prima dell'ondata 4
    c = mod.confronta(senza, ora)
    assert not any(v["id"].startswith("protezione_") for v in c["voci"]) and c.get("protezione_cambiata") in (False, None)
    skill = open(os.path.join(SKILLS, "it-revisione", "SKILL.md"), encoding="utf-8").read()
    for atteso in ("fabbisogno-protezione.py", "protezione", "eta_esaurimento"):
        assert atteso in skill, atteso
    assert "Protezione" in open(asset("it-revisione", "template-revisione.md"), encoding="utf-8").read()
    assert "protezione" in open(os.path.join(ROOT, "commands", "cruscotto.md"), encoding="utf-8").read()
```

Il modo di ottenere il bundle (prima riga del test) segue quello dei test di confronto esistenti (`t_t17_*` sul confronto): riusarne il helper.

- [ ] **Step 2:** FAIL. **Step 3:** implementare voci, campo `protezione_cambiata` con la sua riga nella pagina e nello stdout, testi della skill, del template e del comando. **Step 4:** `--only "O4"` e `--only cruscotto` → PASS. **Step 5:** commit `feat: confronto del fabbisogno tra revisioni e contratto di it-revisione (ondata 4)`.

---

### Task 4: Documentazione, revisione finale e passaggio

**Files:** Modify `README.md`, `CHANGELOG.md`, `ROADMAP.md`, `docs/sviluppo/HANDOFF.md`, `skills/it-revisione/SKILL.md` (versione); Create `docs/sviluppo/revisioni/esito-ondata-4-protezione.json` (completa il verbale dei mutanti del primo piano)

- [ ] **Step 1:** README (sezione del cruscotto, «Dove vanno i tuoi dati»: la pagina non porta le coperture né i premi nella versione anonimizzata; conteggio dei test; tabella strumenti ↔ test), CHANGELOG «Non rilasciato», `metadata.version` di it-revisione alzata di un minore con la riga in «Storia delle skill».
- [ ] **Step 2:** suite completa → tutti PASS; `python3 -B tests/run_tests.py --only freshness` → PASS.
- [ ] **Step 3: revisione avversariale dell'intero branch** con `docs/sviluppo/workflows/review-tema-roadmap.js` (args `{repo, scratch, python, branch, base: "develop", tema: "ondata-4-protezione", finding: []}`), poi una sola passata di correzioni con un riesame mirato; esito in `docs/sviluppo/revisioni/esito-ondata-4-protezione.json` (`confermati`, `contesi`, `non_verificati`, `applicati`, `rimandati`).
- [ ] **Step 4:** ROADMAP (voce 4.1 spuntata con data, spec e piani; milestone 0.16.0) e HANDOFF riscritto nel §1 con lo stato di fine ondata, i rilievi minori rimandati e ciò che resta al proprietario: provare `/protezione` sul proprio caso, controllare le venti scelte della spec §14, le fonti rimaste «da verificare» nel verbale, la pubblicazione della pagina come Artifact.
- [ ] **Step 5:** commit `docs: README, CHANGELOG, ROADMAP e HANDOFF a fine ondata 4 (protezione)`; push sul branch di sessione. La pull request su `develop` si apre quando il proprietario la chiede.
