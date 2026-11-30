# Ondata 2, volatilità personale del reddito: piano di implementazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `importa-previdenza.py` ricava dalle retribuzioni annue dell'estratto INPS la volatilità osservata del reddito reale e un'indicazione per `sigma_h`, con il suo intervallo, e la scrive nel report e nel JSON.

**Architecture:** Tutto in `importa-previdenza.py`, con la sola libreria standard. Una tabella nuova (variazione annua del FOI senza tabacchi) dà il livello dei prezzi e, con il valore di legge del 1996, il massimale di ogni anno. Tre funzioni pure (anni validi, volatilità osservata, stima con intervallo) e una sezione nuova in `main()`. Nessuno script a valle legge i campi nuovi.

**Tech Stack:** Python ≥ 3.11, libreria standard (`math`, `random`, `statistics`); runner `tests/run_tests.py` (decoratore `@test`, nessun pytest).

**Spec:** `docs/sviluppo/specs/2026-11-30-ondata-2-capitale-umano-design.md`, §5 e appendici A-C (citata sotto come «spec §N»).

## Global Constraints

- **Fonti primarie.** Prima di scrivere i valori della tabella dei prezzi si rilegge la tavola ISTAT «FOI(nt) 3.3» di Rivaluta (`https://rivaluta.istat.it`, tavole, media annua); se un valore differisce dall'appendice A della spec vale la tavola, e lo si annota nel commit. Se il sito non si raggiunge dalla sessione, si usano i valori dell'appendice A e il commento dice «letti il 30/11/2026». Marcatore `Verificato: 2026-11` (o il mese della rilettura) solo sulla tabella.
- **Nessuna rete negli script. Nessun dato reale** nelle fixture: nomi di fantasia già usati dalle fixture esistenti, importi inventati.
- **Interfaccia comune**: errori con `errore()` (rc 1, `ERRORE:` su stderr), formati italiani con `numero()` e `pct()`, costanti di scenario sovrascrivibili con `--set`.
- **Output di oggi invariato**: tutto ciò che lo script stampa e scrive oggi resta uguale; la sezione nuova e le chiavi nuove si aggiungono.
- **Test.** Un gruppo: `python3 tests/run_tests.py --only "sottostringa del nome"`. Suite completa: `PLAYWRIGHT_CHROMIUM_EXECUTABLE=/opt/pw-browsers/chromium RICHIEDI_BROWSER=1 RICHIEDI_LIBREOFFICE=1 python3 tests/run_tests.py`. Con i mutanti usare `python3 -B`.
- **README dopo ogni test nuovo.** Il numero dei test nella sezione «Test» è `grep -c '^@test' tests/run_tests.py`; la tabella «Copertura degli strumenti» è l'output di `python3 tests/run_tests.py --tabella-test`; la tabella dei dati normativi è `--tabella-freshness`. Ogni task che aggiunge un test o un marcatore li aggiorna prima del commit.
- **Commit** in italiano, con le due righe di attribuzione della sessione in coda; un commit per task.

## Review Focus

1. **Lanciato a gennaio, prima che la tabella abbia l'anno appena chiuso.** L'ultimo anno pieno non ha indice: resta fuori, e un avviso dice che la tabella dei prezzi si ferma all'anno X. Nessun `KeyError`. Test nel Task 1 e nel Task 3.
2. **Anno con 52 settimane e retribuzione zero** (contribuzione figurativa a zero): scartato tra i parziali, nessun `log(0)`. Test nel Task 2.
3. **Due datori nello stesso anno, più di 52 settimane in totale**: l'anno è valido una volta, con le retribuzioni sommate. Test nel Task 2.
4. **Nessuna coppia utile** (estratto di due anni, o anni tutti alterni): «non stimabile», JSON con i `null`, nessuna divisione per zero. Test nel Task 3.
5. **`--set QUOTA_PERMANENTE` senza senso** (`0`, `1.5`, un testo): errore pulito con rc 1. Test nel Task 3.

---

### Task 1: Tabella dei prezzi e massimale ricavato

**Files:**
- Modify: `skills/it-pianificazione/assets/importa-previdenza.py` (sezione PARAMETRI, dopo `INIZIO_CONTRIBUTIVO`)
- Test: `tests/run_tests.py` (accanto ai test «importa-previdenza: tassi di capitalizzazione…»)

**Interfaces:**
- Produces:
  - `VARIAZIONE_PREZZI: dict[int, float]` — anno → variazione percentuale della media annua del FOI senza tabacchi (3.9 = 3,9%), 1996-2025, valori dell'appendice A della spec.
  - `MASSIMALE_1996 = 132_000_000 / 1936.27`
  - `livello_prezzi() -> dict[int, float]` — `livello[a] = Π_{k=1996..a} (1 + VARIAZIONE_PREZZI[k] / 100)`, per gli anni della tabella.
  - `massimale(anno: int) -> float | None` — `MASSIMALE_1996` nel 1996; `massimale(a−1) × (1 + max(VARIAZIONE_PREZZI[a−1], 0) / 100)` per `1997 ≤ a ≤ max(tabella) + 1`; `None` fuori.

- [ ] **Step 1: test che falliscono**

```python
@test("O2 volatilità: tabella dei prezzi FOI 1996-2025 senza buchi, con fonte e marcatore")
def t_o2_prezzi():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    v = m.VARIAZIONE_PREZZI
    assert sorted(v) == list(range(1996, max(v) + 1)) and max(v) >= 2025
    assert (v[1996], v[2015], v[2022], v[2023], v[2025]) == (3.9, -0.1, 8.1, 5.4, 1.4)
    liv = m.livello_prezzi()
    assert abs(liv[1996] - 1.039) < 1e-12 and abs(liv[1997] / liv[1996] - 1.017) < 1e-12
    sorgente = open(asset("it-pianificazione", "importa-previdenza.py"), encoding="utf-8").read()
    commento = sorgente.split("VARIAZIONE_PREZZI = {")[0][-700:]
    assert "FOI" in commento and "rivaluta.istat.it" in commento and re.search(r"Verificato: \d{4}-\d{2}", commento)


@test("O2 volatilità: massimale ricavato dal valore di legge del 1996, uguale alle circolari INPS e alle costanti degli altri script")
def t_o2_massimale():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    assert abs(m.massimale(1996) - 68172.31) < 0.01
    for anno, circolare in ((2010, 92147), (2016, 100324), (2017, 100324), (2023, 113520)):   # 2016-2017: fermo dopo due variazioni negative
        assert abs(m.massimale(anno) - circolare) < 2, (anno, m.massimale(anno))
    assert m.massimale(1995) is None and m.massimale(max(m.VARIAZIONE_PREZZI) + 2) is None
    ultimo = max(m.VARIAZIONE_PREZZI) + 1
    for script in ("proiezione-inps.py", "netto-pensione.py"):
        costante = _modulo_previdenza(script).MASSIMALE_CONTRIBUTIVO
        assert abs(m.massimale(ultimo) - costante) < 2, (script, ultimo, m.massimale(ultimo), costante)
```

- [ ] **Step 2: verifica che falliscano** — `python3 tests/run_tests.py --only "O2 volatilità"`; atteso: 2 falliti per `AttributeError: VARIAZIONE_PREZZI`.

- [ ] **Step 3: implementa** `VARIAZIONE_PREZZI`, `MASSIMALE_1996`, `livello_prezzi()`, `massimale()`. Sopra la tabella un commento con: cos'è (FOI senza tabacchi, variazione % della media annua), perché le variazioni e non i coefficienti (spec §5.2), fonte (tavola «FOI(nt) 3.3» di `rivaluta.istat.it`), quando esce il valore nuovo (metà gennaio, con il dato definitivo di dicembre), `Verificato: AAAA-MM`. Sopra `MASSIMALE_1996`: L. 335/1995 art. 2 c. 18 e la regola (rivalutato con lo stesso indice, fermo dopo una variazione negativa; controllato sui valori delle circolari INPS 1997-2026, scarto massimo 0,0013%).

- [ ] **Step 4: verifica** — stesso comando; atteso: 2 superati.

- [ ] **Step 5: mutanti** (con `python3 -B`, uno alla volta, ripristinando): `max(…, 0)` tolto → cade `t_o2_massimale` sul 2016; un valore della tabella cambiato di 0,1 → cade almeno uno dei due.

- [ ] **Step 6: README e commit** — conteggio dei test, `--tabella-test`, `--tabella-freshness`; `git commit -m "feat: tabella dei prezzi FOI e massimale ricavato in importa-previdenza.py (ondata 2)"`.

---

### Task 2: Anni validi, volatilità osservata, indicazione e intervallo

**Files:**
- Modify: `skills/it-pianificazione/assets/importa-previdenza.py`
- Test: `tests/run_tests.py`

**Interfaces:**
- Consumes: `livello_prezzi()`, `massimale()` del Task 1.
- Produces (costanti di scenario, nella sezione PARAMETRI): `QUOTA_PERMANENTE = 0.20`, `MIN_COPPIE = 8`, `SOGLIA_MASSIMALE = 0.995`, `SOGLIA_ANOMALO = 0.20`, `N_SIM_STIMA = 2000`, `SEED = 42`.
- Produces:
  - `anni_validi(retrib: dict[int, float], sett: dict[int, int], anno_corrente: int, ante_1996: bool) -> tuple[dict[int, float], dict[str, list[int]]]` — primo valore: anno → retribuzione **reale** (`retrib / livello`); secondo: gli anni scartati per motivo, chiavi fisse `"parziali"`, `"senza_indice"`, `"al_massimale"`, `"anomali"` (liste ordinate, anche vuote). Ordine dei controlli (spec §5.1): gli anni `≥ anno_corrente` si saltano senza contarli; meno di 52 settimane o retribuzione `≤ 0` → `parziali`; anno fuori dalla tabella → `senza_indice`; se `not ante_1996` e `retrib ≥ SOGLIA_MASSIMALE × massimale(anno)` → `al_massimale`; infine, sulla mediana delle retribuzioni reali rimaste, quelle `< SOGLIA_ANOMALO × mediana` → `anomali`.
  - `volatilita_osservata(reali: dict[int, float]) -> tuple[float | None, int]` — deviazione standard campionaria (`statistics.stdev`) di `ln(reali[a+1]) − ln(reali[a])` sulle coppie di anni **consecutivi** entrambi presenti, e il numero di coppie; `None` con meno di 2 coppie.
  - `stima_volatilita(reali: dict[int, float]) -> dict` — chiavi `osservata`, `indicata`, `p10`, `p90`, `coppie`. Con `coppie < MIN_COPPIE`: tutto `None` tranne `coppie`. Altrimenti `indicata = osservata × √QUOTA_PERMANENTE` e l'intervallo dal bootstrap qui sotto.

**Bootstrap (algoritmo fissato, perché decide i numeri dei test):**

```python
rng = random.Random(SEED)
sp = indicata                                              # shock permanente
se = osservata * math.sqrt((1 - QUOTA_PERMANENTE) / 2)     # shock transitorio
anni = range(min(reali), max(reali) + 1)                   # tutti gli anni di calendario tra il primo e l'ultimo valido
stime = []
for _ in range(N_SIM_STIMA):
    livello, sim = 0.0, {}
    for a in anni:
        livello += rng.gauss(0, sp)
        y = livello + rng.gauss(0, se)
        if a in reali:
            sim[a] = math.exp(y)
    stime.append(volatilita_osservata(sim)[0] * math.sqrt(QUOTA_PERMANENTE))
q = statistics.quantiles(stime, n=10, method="inclusive")
p10, p90 = q[0], q[8]
```

- [ ] **Step 1: test che falliscono**

```python
@test("O2 volatilità: anni validi (parziali, senza indice, al massimale, anomali) e retribuzioni reali")
def t_o2_anni_validi():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    liv = m.livello_prezzi()
    retrib = {a: 30000.0 for a in range(2010, 2021)}
    sett = {a: 52 for a in retrib}
    sett[2012] = 30                                   # parziale
    retrib[2014] = 0.0                                # 52 settimane a zero: parziale, nessun log(0)
    retrib[2016] = 4000.0                             # sotto il 20% della mediana: anomalo
    retrib[2018] = m.massimale(2018)                  # al massimale
    retrib[1994], sett[1994] = 20000.0, 52            # prima della tabella
    retrib[2020], sett[2020] = 31000.0, 104           # due datori: valido una volta
    reali, scarti = m.anni_validi(retrib, sett, 2020, False)
    assert scarti == {"parziali": [2012, 2014], "senza_indice": [1994], "al_massimale": [2018], "anomali": [2016]}
    assert sorted(reali) == [2010, 2011, 2013, 2015, 2017, 2019]            # il 2020 è l'anno corrente: saltato, non contato
    assert abs(reali[2010] - 30000 / liv[2010]) < 1e-9
    assert 2020 in m.anni_validi(retrib, sett, 2021, False)[0]
    assert m.anni_validi(retrib, sett, 2020, True)[1]["al_massimale"] == []  # con contributi prima del 1996 non c'è massimale
    oltre = dict(retrib, **{max(liv) + 1: 30000.0}); sett[max(liv) + 1] = 52
    assert max(liv) + 1 in m.anni_validi(oltre, sett, max(liv) + 2, False)[1]["senza_indice"]


@test("O2 volatilità: osservata sulle sole coppie consecutive, indicazione = osservata × radice della quota, intervallo riproducibile")
def t_o2_stima():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    reali = {2000 + i: 30000 * math.exp(x) for i, x in enumerate(
        [0.00, 0.03, 0.01, 0.06, 0.04, 0.09, 0.05, 0.11, 0.10, 0.08, 0.14, 0.13, 0.18, 0.15])}
    del reali[2006]                                                            # un buco toglie due coppie
    diff = [math.log(reali[a + 1] / reali[a]) for a in sorted(reali) if a + 1 in reali]
    assert len(diff) == 11
    media = sum(diff) / len(diff)
    atteso = math.sqrt(sum((d - media) ** 2 for d in diff) / (len(diff) - 1))
    oss, coppie = m.volatilita_osservata(reali)
    assert coppie == 11 and abs(oss - atteso) < 1e-12
    s = m.stima_volatilita(reali)
    assert s["coppie"] == 11 and abs(s["osservata"] - atteso) < 1e-12
    assert abs(s["indicata"] - atteso * math.sqrt(0.20)) < 1e-12
    assert 0 < s["p10"] < s["indicata"] < s["p90"] and s == m.stima_volatilita(reali)   # seme fisso
    corta = {a: reali[a] for a in sorted(reali)[:6]}
    assert m.stima_volatilita(corta) == {"osservata": None, "indicata": None, "p10": None, "p90": None, "coppie": 5}
    assert m.volatilita_osservata({2001: 1.0, 2003: 2.0, 2005: 3.0}) == (None, 0)
    m.QUOTA_PERMANENTE = 0.5
    assert abs(m.stima_volatilita(reali)["indicata"] - atteso * math.sqrt(0.5)) < 1e-12


@test("O2 volatilità: su una serie lunga con quota del 20% l'indicazione ritrova la parte permanente; con un'altra quota no (limite dichiarato)")
def t_o2_recupero():
    m = carica_modulo(asset("it-pianificazione", "importa-previdenza.py"))
    m.N_SIM_STIMA = 50                                   # qui conta il punto, non l'intervallo
    def serie(sp, se, n=3000, seme=7):
        rng, livello, out = random.Random(seme), 0.0, {}
        for i in range(n):
            livello += rng.gauss(0.01, sp)
            out[1000 + i] = math.exp(livello + rng.gauss(0, se))
        return out
    sp = 0.03
    se = sp * math.sqrt((1 - 0.20) / (2 * 0.20))         # quota permanente del 20%
    assert abs(m.stima_volatilita(serie(sp, se))["indicata"] - sp) < 0.002
    s = m.stima_volatilita(serie(0.05, 0.03))            # quota vera del 58%
    assert abs(s["indicata"] - s["osservata"] * math.sqrt(0.20)) < 1e-12 and s["indicata"] < 0.04
```

(`math` e `random` vanno importati nel runner se non lo sono già.)

- [ ] **Step 2: verifica che falliscano** — `python3 tests/run_tests.py --only "O2 volatilità"`; atteso: i tre nuovi falliti per `AttributeError`.

- [ ] **Step 3: implementa** le sei costanti e le tre funzioni, con l'algoritmo del bootstrap copiato da sopra. `stima_volatilita` legge `QUOTA_PERMANENTE`, `N_SIM_STIMA` e `SEED` dal modulo al momento della chiamata (i test e `--set` li cambiano).

- [ ] **Step 4: verifica** — atteso: tutti i test «O2 volatilità» superati.

- [ ] **Step 5: mutanti**: `statistics.stdev` → `pstdev`; coppie contate anche a due anni di distanza; `math.sqrt(QUOTA_PERMANENTE)` → `QUOTA_PERMANENTE`; `>=` → `>` sulla soglia del massimale (cade `t_o2_anni_validi`, che mette la retribuzione esattamente al massimale: se non cade, aggiungere il caso `0.995 × massimale`); soglia dell'anomalo sulla media invece che sulla mediana (aggiungere al test un caso che le distingue se il mutante sopravvive). Ogni mutante deve far cadere almeno un test.

- [ ] **Step 6: README e commit** — `git commit -m "feat: anni validi, volatilità osservata e indicazione per sigma_h in importa-previdenza.py (ondata 2)"`.

---

### Task 3: Sezione del report, parametri pronti, JSON e `--set`

**Files:**
- Create: `tests/fixtures/estratto-inps-volatilita.xml`
- Modify: `skills/it-pianificazione/assets/importa-previdenza.py` (`main()` e docstring)
- Test: `tests/run_tests.py`

**Interfaces:**
- Consumes: `anni_validi`, `stima_volatilita` del Task 2.
- Produces (nel JSON di `--json`, sempre presenti): `sigma_h_osservata`, `sigma_h_indicata`, `sigma_h_p10`, `sigma_h_p90` (numeri arrotondati a 4 decimali, o `null`), `sigma_h_coppie` (intero), `quota_permanente` (il valore usato).

**La fixture.** Stessa struttura di `tests/fixtures/estratto-inps-test.xml` (stessa anagrafica di fantasia), una `RigaContributi` per anno dal 2005 al 2024 con 52 settimane, tranne il 2012 con 30 settimane: 17 coppie consecutive. Retribuzioni inventate tra 24.000 e 45.000 euro, crescenti nel complesso, con almeno due cali reali e nessun anno al massimale.

**Testo della sezione** (dopo le righe del montante, prima del fondo pensione), con la volatilità stimabile:

```
VOLATILITÀ DEL REDDITO (indicazione, da 17 variazioni annue reali)
  Variazioni annue osservate:   6,2%
  Indicazione per sigma_h:      2,8%   tra 2,0% e 3,6% (P10-P90 della stima)
  Anni esclusi: 1 parziali
  ⚠ L'indicazione è la parte delle variazioni che resta: si assume che sia il 20% della loro
    varianza, la media misurata sulle famiglie (Carroll e Samwick 1997), non la tua. L'intervallo
    non conta questa ipotesi.
  ⚠ La lente del capitale umano usa il valore del profilo. Per usare questa, scrivila in
    persona.override.sigma_h. Muove solo la fascia della proiezione.
```

- La riga «Anni esclusi» elenca solo i motivi non vuoti, nell'ordine `parziali`, `senza indice dei prezzi`, `al massimale`, `anomali`; manca se non ce ne sono. Se tra i `senza_indice` c'è un anno dopo l'ultimo della tabella: `  ⚠ la tabella dei prezzi si ferma al AAAA: l'anno AAAA+1 resta fuori dalla stima finché non si aggiorna VARIAZIONE_PREZZI`.
- Il «20%» è `pct(QUOTA_PERMANENTE, 0)`.
- Non stimabile: titolo `VOLATILITÀ DEL REDDITO`, poi `  Non stimabile: servono almeno 8 variazioni tra anni pieni consecutivi, l'estratto ne ha N.` e la riga degli anni esclusi; restano i valori del profilo.
- Parametri pronti, solo se stimabile, dopo il blocco di `riscatto-laurea.py`: `per capitale-umano.py (indicazione, il default resta il profilo):` e `  override.sigma_h = 0.028`.
- `ante_1996` è `bool(prima)` (la lista che `main()` calcola già); `anno_corrente` è quello già risolto.
- `QUOTA_PERMANENTE` fuori da `(0, 1]` o non numerica: `errore("QUOTA_PERMANENTE = …: serve una quota tra 0 e 1, per esempio 0.2")`, **prima** di stampare qualsiasi dato.
- Docstring: una riga nell'elenco «e produce», e nel blocco ONESTÀ METODOLOGICA i punti della spec §5.6 in forma breve.

- [ ] **Step 1: scrivi la fixture e i test che falliscono**

```python
@test("O2 volatilità: sezione del report, parametri pronti e JSON sulla fixture di vent'anni")
def t_o2_report():
    P, X = asset("it-pianificazione", "importa-previdenza.py"), os.path.join(FIXTURES, "estratto-inps-volatilita.xml")
    m = carica_modulo(P)
    _, righe = m.leggi_estratto_inps(X)
    retrib, sett = {}, {}
    for r in righe:
        retrib[r["al"].year] = retrib.get(r["al"].year, 0) + r["retribuzione"]
        sett[r["al"].year] = sett.get(r["al"].year, 0) + r["settimane"]
    reali, scarti = m.anni_validi(retrib, sett, 2026, False)
    s = m.stima_volatilita(reali)
    assert s["coppie"] == 17 and scarti["parziali"] == [2012]
    tmp = tempfile.mkdtemp()
    try:
        out_json = os.path.join(tmp, "dati.json")
        rc, out = run_script(P, X, "--set", "ANNO_CORRENTE=2026", "--json", out_json)
        assert rc == 0, out
        assert "VOLATILITÀ DEL REDDITO (indicazione, da 17 variazioni annue reali)" in out
        assert f"Variazioni annue osservate:   {pct_it(s['osservata'])}" in out
        assert f"Indicazione per sigma_h:      {pct_it(s['indicata'])}   tra {pct_it(s['p10'])} e {pct_it(s['p90'])}" in out
        assert "Anni esclusi: 1 parziali" in out and "persona.override.sigma_h" in out and "il 20% della loro" in out
        assert f"override.sigma_h = {s['indicata']:.3f}" in out
        d = json.load(open(out_json, encoding="utf-8"))
        assert d["sigma_h_coppie"] == 17 and d["quota_permanente"] == 0.2
        for k in ("osservata", "indicata", "p10", "p90"):
            assert d[f"sigma_h_{k}"] == round(s[k], 4), k
        assert {"montante_attuale", "ral_attuale", "anzianita_contributiva"} <= set(d)     # le chiavi di oggi restano
        rc, out2 = run_script(P, X, "--set", "ANNO_CORRENTE=2026", "--set", "QUOTA_PERMANENTE=0.45")
        assert f"Variazioni annue osservate:   {pct_it(s['osservata'])}" in out2 and "il 45% della loro" in out2
        assert f"override.sigma_h = {s['osservata'] * math.sqrt(0.45):.3f}" in out2
        rc, out3 = run_script(P, X, "--set", "ANNO_CORRENTE=2026", "--anonimo")
        assert rc == 0 and "VOLATILITÀ DEL REDDITO" in out3
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test("O2 volatilità: non stimabile sugli estratti corti, tabella dei prezzi indietro, quota senza senso")
def t_o2_non_stimabile():
    P = asset("it-pianificazione", "importa-previdenza.py")
    tmp = tempfile.mkdtemp()
    try:
        for fixture in ("estratto-inps-test.xml", "estratto-inps-xmlns.xml"):
            out_json = os.path.join(tmp, "d.json")
            rc, out = run_script(P, os.path.join(FIXTURES, fixture), "--json", out_json)
            assert rc == 0 and "VOLATILITÀ DEL REDDITO" in out and "Non stimabile: servono almeno 8" in out, out[-600:]
            assert "override.sigma_h" not in out
            d = json.load(open(out_json, encoding="utf-8"))
            assert all(d[k] is None for k in ("sigma_h_osservata", "sigma_h_indicata", "sigma_h_p10", "sigma_h_p90"))
            assert isinstance(d["sigma_h_coppie"], int) and d["quota_permanente"] == 0.2
        X = os.path.join(FIXTURES, "estratto-inps-volatilita.xml")
        m = carica_modulo(P)
        ultimo = max(m.VARIAZIONE_PREZZI)
        # un anno pieno dopo l'ultimo della tabella: resta fuori, con l'avviso (il caso di gennaio)
        dopo = os.path.join(tmp, "dopo.xml")
        testo = open(X, encoding="utf-8").read()
        open(dopo, "w", encoding="utf-8").write(riga_estratto_in_coda(testo, ultimo + 1, 52, 40000))
        rc, out = run_script(P, dopo, "--set", f"ANNO_CORRENTE={ultimo + 2}")
        assert rc == 0 and f"la tabella dei prezzi si ferma al {ultimo}" in out and "senza indice dei prezzi" in out, out[-900:]
        for valore in ("0", "1.5", "-0.2", "molta"):
            rc, so, se = run_script_split(P, X, "--set", f"QUOTA_PERMANENTE={valore}")
            assert rc != 0 and "Intestatario" not in so, (valore, rc)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
```

`pct_it(x)` nel test è il formato dello script (`pct(x)` di `motore_bootstrap`, una cifra decimale): si usa l'helper che il runner ha già per i formati italiani, o si importa `pct` da `motore_bootstrap` con `_modulo_previdenza`. `riga_estratto_in_coda(testo, anno, settimane, retribuzione)` è un helper nuovo del runner che inserisce una `RigaContributi` prima della chiusura dell'elenco, copiando la forma dell'ultima riga della fixture.

- [ ] **Step 2: verifica che falliscano** — `python3 tests/run_tests.py --only "O2 volatilità"`.

- [ ] **Step 3: implementa** in `main()`: validazione di `QUOTA_PERMANENTE` in testa (accanto a quella di `ANNO_CORRENTE`), la sezione, la riga dei parametri pronti, le sei chiavi del JSON, la docstring.

- [ ] **Step 4: verifica** — «O2 volatilità» tutti superati; poi `python3 tests/run_tests.py --only "previdenz"` e `--only "cruscotto"`: nessuna regressione (i test che confrontano l'output di oggi per sottostringa restano verdi; se uno confronta l'output intero, si aggiorna con la sezione nuova e lo si dice nel commit).

- [ ] **Step 5: README e commit** — `git commit -m "feat: la volatilità del reddito nel report e nel JSON di importa-previdenza.py (ondata 2)"`.

---

### Task 4: Documentazione, calendario e versione della skill

**Files:**
- Modify: `skills/it-pianificazione/SKILL.md` (dove descrive `importa-previdenza.py` e nell'elenco dei file; `version: "0.15"`)
- Modify: `skills/it-pianificazione/references/previdenza-obbligatoria.md` (solo se descrive l'output dell'importatore: una riga)
- Modify: `README.md` (calendario: riga «metà gennaio 2027 | Variazione media annua 2026 del FOI senza tabacchi (ISTAT, tavola di Rivaluta) | `importa-previdenza.py` (`VARIAZIONE_PREZZI`; da lì il massimale ricavato, legato da un test a `MASSIMALE_CONTRIBUTIVO`)»; versione della skill dove compare; tabelle rigenerate)
- Modify: `CHANGELOG.md` (sezione «Non rilasciato» in testa, sul modello delle precedenti: la voce 2.1, le chiavi aggiunte al JSON, «Output cambiati: nessuno; il report di `importa-previdenza.py` ha una sezione in più»; il blocco della skill `#### v0.15`)

- [ ] **Step 1:** leggi come l'ondata 1 ha aggiornato gli stessi file (`git show a9852f4 --stat` e il diff di README e CHANGELOG) e segui lo stesso modello.
- [ ] **Step 2:** scrivi i testi. In `SKILL.md`, due frasi: cosa stampa la sezione e che è un'indicazione da scrivere in `persona.override.sigma_h` della lente del capitale umano (it-pianificazione-obiettivi), con l'ipotesi sulla quota.
- [ ] **Step 3:** `python3 tests/run_tests.py --only igiene`, `--only README`, `--only version` (o il nome del test che confronta le versioni: `grep -n "version" tests/run_tests.py | head`): tutti superati.
- [ ] **Step 4:** suite completa con il comando delle Global Constraints: tutta verde.
- [ ] **Step 5:** `git commit -m "docs: la volatilità personale in skill, README, calendario e CHANGELOG; it-pianificazione 0.15 (ondata 2)"`.
