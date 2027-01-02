# Ondata 3, prima parte — calibrazione e rendimenti non USA: piano di implementazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** I parametri della lente del capitale umano hanno una natura dichiarata e vera (fonte primaria o giudizio), e una serie azionaria non USA della Kenneth French Data Library si importa nella cartella di lavoro e si legge dai quattro script che usano la serie storica.

**Architecture:** Tre interventi indipendenti: (1) dati e documentazione dei profili e di `R_F`, senza codice nuovo oltre alla scansione dei marcatori nei `.csv`; (2) un importatore nuovo, offline, che scrive un CSV nel formato della serie del plugin; (3) un helper nel motore comune che descrive la serie letta, usato dai quattro script per dire la verità nel report quando la serie non è quella di default.

**Tech Stack:** Python ≥ 3.11, numpy; solo libreria standard nell'importatore (`zipfile`, `csv`) oltre a `motore_bootstrap`.

**Spec:** `docs/sviluppo/specs/2026-12-30-ondata-3-calibrazione-design.md` (approvata dal proprietario il 30/12/2026). Issue #71, che resta aperta per le voci 3.3 e 3.6.

## Global Constraints

- **Nessuna rete negli script. Nessun dato di French o di GRID nel repository**: le fixture sono sintetiche (numeri inventati, struttura vera). Nessun nome proprio né dato reale.
- **Fonti primarie prima dei marcatori.** Ogni numero dell'Appendice A della spec si rilegge sulla fonte dell'ente prima di scrivere `Verificato: 2026-12`, e la lettura va nel registro `docs/sviluppo/revisioni/verifica-fonti-ondata-3.md` (indirizzo aperto, valore letto, data, «letto» o «calcolo»). Se un numero riletto cambia un valore arrotondato, vale quello riletto e si annota nella spec in una sezione «Scelte prese in esecuzione». Se una fonte non si raggiunge, il marcatore non si mette e il rapporto lo dice.
- **Mai «fonte primaria» per un calcolo nostro**: nel CSV la natura è «calcolo su dati» con ente, tavola e anno.
- **Con la serie di default** report e JSON dei quattro script sono identici byte per byte a quelli di `5fa14e4`.
- **Le due copie** di `motore_bootstrap.py` (`skills/it-pianificazione/assets/` e `skills/it-pianificazione-obiettivi/assets/`) restano identiche; l'invariante «una `randint` per blocco» non si tocca.
- **Interfaccia comune**: `cli()`, `--set`, `--json`, codici d'uscita 0/1/2, formati italiani (`numero()`, `euro()`, `pct()`), messaggi d'errore in italiano che iniziano con `ERRORE:`.
- **Windows**: file aperti con `encoding="utf-8"`; il file di French ha righe CRLF e spazi attorno ai valori.
- **`it-pianificazione-obiettivi/SKILL.md`**: al più dieci righe in più (è a 464 su 500).
- **Test.** Nomi che iniziano con «O3»; `python3 -B tests/run_tests.py --only "O3"`; suite completa con `PLAYWRIGHT_CHROMIUM_EXECUTABLE=/opt/pw-browsers/chromium RICHIEDI_BROWSER=1 RICHIEDI_LIBREOFFICE=1 python3 -B tests/run_tests.py`.
- **README dopo ogni test nuovo** (conteggio dei test, `--tabella-test`, `--tabella-freshness`: un test di igiene li confronta); **commit** in italiano con le righe di attribuzione, uno per task.

## Review Focus

1. **Serie propria più corta dell'orizzonte simulato** (35 anni di storia, 40 di decumulo): lo script gira con i blocchi che ha o dà un errore chiaro, mai un `IndexError`. Test nel Task 4.
2. **`--set FILE_STORICO=` con il Monte Carlo degli obiettivi in modello normale**: avviso che la serie non è usata, nessuna riga «serie propria» nel report né nel JSON. Test nel Task 4.
3. **File di French scaricato quest'anno, con l'anno in corso incompleto o con anni che la serie del plugin non ha**: quegli anni escono con una riga che lo dice; un `-99.99` in mezzo alla serie è un errore. Test nel Task 3.
4. **`persona.override` su `sigma_h` o `p_u`**: l'override continua a vincere sul profilo ricalibrato; i due esempi (che hanno `p_u` in override) tengono bilancio ed esposizione identici al centesimo. Test nel Task 1.
5. **`--out` che punta alla serie del plugin o a un file esistente**: sulla serie del plugin errore; su un altro file esistente si sovrascrive solo quel file, e il messaggio dice il percorso scritto. Test nel Task 3.

## File

| File | Responsabilità |
|---|---|
| `skills/it-pianificazione-obiettivi/assets/profili-capitale-umano.csv` (modifica) | Valori, fonte e natura dei profili; marcatore |
| `skills/it-pianificazione-obiettivi/assets/capitale-umano.py` (modifica) | Commento di `R_F` con misura e marcatore |
| `skills/it-pianificazione-obiettivi/references/capitale-umano.md` (modifica) | Fonti, formule, limiti; «Dove leggere il tasso privo di rischio» |
| `skills/it-pianificazione-obiettivi/assets/importa-rendimenti.py` (nuovo) | Importatore del file di French |
| `skills/*/assets/motore_bootstrap.py` (modifica, due copie) | `serie_propria()`, `righe_serie_propria()` |
| `montecarlo-obiettivi.py`, `decumulo-obiettivi.py`, `montecarlo-pensione.py`, `ponte-pensione.py` (modifica) | Riga, avviso, `serie_storica`, testi veri |
| `skills/it-pianificazione-obiettivi/references/mercati-e-correlazione.md`, `monte-carlo.md`, `decumulo.md`; `skills/it-pianificazione/references/montecarlo-pensione.md` (modifica) | Come importare e usare una serie non USA, limiti |
| `tests/fixtures/french-3-factors-sintetico.csv` (nuovo) | Fixture nel formato di French |
| `tests/run_tests.py` (modifica) | Test «O3 …», scansione dei marcatori nei `.csv` |
| `docs/sviluppo/revisioni/verifica-fonti-ondata-3.md` (nuovo) | Registro delle fonti |
| `CHANGELOG.md`, `README.md`, `ROADMAP.md`, `docs/sviluppo/HANDOFF.md`, `SKILL.md` delle due skill | Trasversali |

---

### Task 1: Profili ricalibrati (`p_u`, `sigma_h`) e marcatori nei CSV

**Files:**
- Modify: `tests/run_tests.py` (`marcatori_freshness`, `OBBLIGATI_FRESHNESS`, test nuovi e valori chiusi esistenti)
- Modify: `skills/it-pianificazione-obiettivi/assets/profili-capitale-umano.csv`
- Modify: `skills/it-pianificazione-obiettivi/references/capitale-umano.md`
- Create: `docs/sviluppo/revisioni/verifica-fonti-ondata-3.md`

**Interfaces:**
- Produces: il registro delle fonti, a cui i Task 2 e 3 aggiungono sezioni; il CSV con questi valori (spec §6.1 e §6.3):

| profilo | `p_u` | `sigma_h` |
|---|---|---|
| pubblico | 0,005 | 0,05 |
| privato_stabile | 0,02 | 0,10 |
| privato_ciclico | 0,05 | 0,15 |
| finanza | 0,04 | 0,15 |
| autonomo | 0 | 0,20 |
| imprenditore | 0 | 0,25 |

- [ ] **Step 1: Rileggere le fonti.** ISTAT, «La componente longitudinale della rilevazione sulle forze di lavoro», Prospetto 5A (righe «tempo indeterminato», «a termine», «autonomi»; due bienni); GRID Italia, 25-55 anni, `p10_`, `p90_` di `resid_d1yr` e `resid_d5yr` (serie temporale e per `perm_rank` 45-55); INPS, giornate di NASpI per beneficiario; Jappelli e Pistaferri, CSEF WP 229. Rifare i calcoli della spec §6.1 (punto medio, arrotondato al punto percentuale) e §6.3 (`s = (P90−P10)/2,563`, `sigma_perm = √((s5²−s1²)/4)`, estremo basso arrotondato per difetto a passi di 0,05). Scrivere il registro. Se un valore arrotondato cambia rispetto alla tabella qui sopra, usare quello riletto in tutti gli step seguenti e annotarlo nel rapporto.

- [ ] **Step 2: Test che falliscono.**

```python
@test("O3 profili: valori chiusi di p_u e sigma_h, fonte e natura per ogni parametro")
def t_o3_profili():
    # legge il CSV con il lettore di capitale-umano.py (o csv con delimiter=";", decimali con la virgola)
    attesi = {"pubblico": (0.005, 0.05), "privato_stabile": (0.02, 0.10), "privato_ciclico": (0.05, 0.15),
              "finanza": (0.04, 0.15), "autonomo": (0.0, 0.20), "imprenditore": (0.0, 0.25)}
    # per ogni riga: (p_u, sigma_h) == attesi; durata_anni invariata (0,5 dipendenti, 0 gli altri)
    # natura: ogni riga nomina s, nu, rho, sigma_h, p_u; «da verificare» compare solo accanto a «naspi»
    # privato_stabile: natura di p_u e di sigma_h contiene «calcolo su dati»; fonte contiene «ISTAT» e «GRID»
    # durata: la natura di ogni profilo da dipendente contiene «durata:giudizio»

@test("O3 profili: il CSV ha il marcatore ed è tra i file obbligati")
def t_o3_profili_freshness():
    rel = "it-pianificazione-obiettivi/assets/profili-capitale-umano.csv"
    assert rel in OBBLIGATI_FRESHNESS
    assert any(r == rel and (a, m) == (2026, 12) for r, a, m in marcatori_freshness())

@test("O3 lente: privato_stabile senza override, frazione lavorata 0,996; l'override vince sul profilo")
def t_o3_lente_stabile():
    # persona sintetica (helper _cu_sintetico() esistente o JSON minimo) con profilo privato_stabile:
    # frazione lavorata = 1 − 0,02 × 0,5 × (1 − 0,6) = 0,996 (prima 0,994); HC chiuso al centesimo, calcolato a mano nel test
    # con override {"p_u": 0.03, "sigma_h": 0.05} il JSON è identico a quello di 5fa14e4 sullo stesso input (valori chiusi presi prima della modifica)
```

Aggiornare i test esistenti che fissano i percentili della proiezione sui due esempi (cercare `esposizione_p10`, `p10`, `p90`, `fascia` nei test T15, O2 e del cruscotto): i valori nuovi si chiudono dopo lo Step 4; bilancio ed esposizione degli esempi (`HC 705036.01`, `PP 194248.56`, `0.610619`, `0.277107`) **non** si toccano.

- [ ] **Step 3: Eseguire e vedere fallire.** `python3 -B tests/run_tests.py --only "O3"` → FAIL sui valori e sul marcatore.

- [ ] **Step 4: Implementare.** `marcatori_freshness()` legge anche i `.csv`. Nel CSV: valori della tabella; `fonte` e `natura` riga per riga secondo la spec §6.1-§6.3 (natura nuova «calcolo su dati»; `durata:giudizio`); intestazione di commento con la data, le due regole di calcolo in una riga ciascuna e `Verificato: 2026-12`. Verificare che il lettore del CSV in `capitale-umano.py` regga i commenti nuovi.

- [ ] **Step 5: Reference.** In `capitale-umano.md`: per `p_u`, `durata_anni` e `sigma_h` la fonte con indirizzo, filtri di scarico, formula e valori letti; perché le stime GRID sono per eccesso (due ragioni, spec §6.3; vedi §14); la durata e i due dati di contesto (spec §6.2); precari a `p_u` 0,09 (tra 0,04 e 0,13); i due limiti dichiarati della spec §6.4 (quota permanente del 20% contro 0,36-0,40 di GRID; stima personale spesso più bassa del profilo); riscrivere la frase «calibrazioni di giudizio da verificare … T16» con lo stato vero. Aggiornare l'indice della reference e gli esempi numerici che citano i valori vecchi.

- [ ] **Step 6: Verde.** `--only "O3"`, poi `--only "capitale umano"`, `--only "O2"`, `--only "cruscotto"`, `--only "O4"`: tutti PASS con i percentili nuovi chiusi. Annotare nel rapporto i percentili prima e dopo dei due esempi (servono al CHANGELOG, Task 5).

- [ ] **Step 7: README e commit.** `feat: profili del capitale umano ricalibrati su ISTAT e GRID (#71)`.

### Task 2: `R_F`, misura e marcatore

**Files:**
- Modify: `skills/it-pianificazione-obiettivi/assets/capitale-umano.py` (solo il commento di `R_F`)
- Modify: `skills/it-pianificazione-obiettivi/references/capitale-umano.md`
- Modify: `docs/sviluppo/revisioni/verifica-fonti-ondata-3.md`, `README.md` (calendario), `tests/run_tests.py`

- [ ] **Step 1: Rileggere le fonti.** BCE `YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y` (ultimo valore e media dall'inizio della serie) e `SPF.Q.U2.HICP.POINT.LT.Q.AVG`; un rendimento reale di confronto (asta BTP€i, Banca d'Italia). Registro delle fonti: valori, date, calcolo della differenza e della media lunga.

- [ ] **Step 2: Test che fallisce.**

```python
@test("O3 R_F: default 1%, misura e marcatore nello script e nella reference")
def t_o3_rf():
    src = open(asset("it-pianificazione-obiettivi", "capitale-umano.py"), encoding="utf-8").read()
    riga = next(r for r in src.splitlines() if r.startswith("R_F = "))
    assert riga.startswith("R_F = 0.01")
    blocco = src.split("R_F = 0.01")[0][-900:] + riga      # commento sopra o accanto alla costante
    for pezzo in ("SR_10Y", "Survey of Professional Forecasters", "Verificato: 2026-12"):
        assert pezzo in blocco, pezzo
    ref = open(reference("it-pianificazione-obiettivi", "capitale-umano.md"), encoding="utf-8").read()
    sez = ref.split("## Dove leggere il tasso privo di rischio")[1].split("\n## ")[0]
    for pezzo in ("YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y", "SPF.Q.U2.HICP.POINT.LT.Q.AVG", "--set R_F=", "BTP€i"):
        assert pezzo in sez, pezzo
    # il JSON dell'esempio riporta costanti.R_F == 0.01
```

(Usare i helper di percorso che il file dei test ha già; se `reference()` non esiste, comporre il percorso come fanno i test vicini.)

- [ ] **Step 3: Implementare.** Commento di `R_F`: misura, i due valori letti e la data, livello di oggi e media lunga, perché 1%, marcatore. Sezione della reference secondo la spec §5 (serie, indirizzi, formula, valori, confronto con gli indicizzati, `--set`, i due limiti). Riga nel calendario del README: «dicembre, ogni anno — rileggere la misura di `R_F`». Rigenerare la tabella della freshness.

- [ ] **Step 4: Verde e commit.** `--only "O3"` e `--only "freshness"`; `docs: misura e fonte del tasso reale privo di rischio (#71)`.

### Task 3: Importatore della serie di French

**Files:**
- Create: `skills/it-pianificazione-obiettivi/assets/importa-rendimenti.py`
- Create: `tests/fixtures/french-3-factors-sintetico.csv`
- Modify: `tests/run_tests.py`, `docs/sviluppo/revisioni/verifica-fonti-ondata-3.md`

**Interfaces:**
- Produces: `python importa-rendimenti.py <file.zip|file.csv> [--out percorso] [--json file]`. Scrive un CSV con la stessa intestazione di `rendimenti-storici.csv` (`anno,azionario,obbligazionario,inflazione`, valori in percento con il punto, righe di commento `#` in testa). Stampa in coda, su righe proprie:
  - `--set FILE_STORICO=<percorso assoluto>`
  - `--set MODELLO=bootstrap --set FILE_STORICO=<percorso assoluto>` (per `montecarlo-obiettivi.py`)
- Costanti in testa: `ANNI_MINIMI = 20`, `MANCANTE = -99.99`, `FILE_PLUGIN = "rendimenti-storici.csv"`.
- JSON (`--json`): `{"file_origine", "out", "anni", "primo", "ultimo", "anni_esclusi": [{"anno", "motivo"}]}`.

- [ ] **Step 1: Verificare il formato sulla fonte.** Scaricare in una cartella temporanea fuori dal repository `Developed_ex_US_3_Factors_CSV.zip` dalla Kenneth French Data Library; annotare nel registro: indirizzo, righe di testa, riga «Annual Factors: January-December», colonne, unità, mancanti, primo e ultimo anno, la frase della pagina sulla valuta. Il file scaricato non entra nel repository.

- [ ] **Step 2: Fixture.** `french-3-factors-sintetico.csv`, numeri inventati e dichiarati tali nella prima riga, struttura vera: righe di testa, riga vuota, intestazione `,Mkt-RF,SMB,HML,RF`, 24 righe mensili (`199007` …), riga vuota, ` Annual Factors: January-December`, intestazione, 25 righe annuali 1991-2015 con spazi attorno ai valori, righe CRLF, coda di copyright. Tre anni con valori scelti per il test: 1991 `Mkt-RF 10.00`, `RF 5.50`; 2000 `-12.25`, `6.00`; 2015 `3.10`, `0.02`.

- [ ] **Step 3: Test che falliscono.**

```python
@test("O3 importatore: azionario = Mkt-RF + RF, obbligazioni e inflazione USA allineate per anno")
def t_o3_importa():
    # rc 0; out ha 25 righe di dati 1991-2015; azionario 1991 == 15.50, 2000 == -6.25, 2015 == 3.12
    # obbligazionario e inflazione di ogni anno == quelli di rendimenti-storici.csv per lo stesso anno
    # carica_storico(out) e carica_inflazione(out) del motore leggono il file (25 valori, inflazione non None)
    # i commenti in testa nominano il file d'origine, «dollari», «obbligazionario e inflazione: USA»
    # stdout contiene le due righe --set con il percorso assoluto di out

@test("O3 importatore: zip e CSV danno lo stesso file; --out e --json")
@test("O3 importatore: anni che la serie del plugin non ha escono con una riga che lo dice")
    # fixture con una riga annuale 2099 aggiunta: rc 0, «2099» tra anni_esclusi con motivo, non nel file
@test("O3 importatore: errori con rc 1")
    # senza sezione annuale; colonne diverse (manca RF); -99.99 in un anno interno; meno di 20 anni utili;
    # --out uguale a una delle due copie di rendimenti-storici.csv del plugin; file inesistente
    # ogni messaggio inizia con «ERRORE:» e nessun traceback in stderr
@test("O3 importatore: -99.99 in testa o in coda alla serie toglie solo quell'anno")
```

- [ ] **Step 4: Eseguire e vedere fallire**, poi implementare `importa-rendimenti.py` con `cli()` del motore (docstring in italiano con natura della serie e limiti della spec §7.3; nessuna rete). Lettura: `zipfile` se il file è uno zip (prende l'unico `.csv`), poi righe con `strip()`; la sezione annuale inizia alla riga che contiene «Annual Factors»; termina alla prima riga che non comincia con quattro cifre.

- [ ] **Step 5: Verde, README, commit.** `feat: importatore dei rendimenti azionari non USA dalla libreria di French (#71)`.

### Task 4: I quattro script dichiarano la serie letta

**Files:**
- Modify: `skills/it-pianificazione-obiettivi/assets/motore_bootstrap.py` e `skills/it-pianificazione/assets/motore_bootstrap.py` (identici)
- Modify: `montecarlo-obiettivi.py`, `decumulo-obiettivi.py` (obiettivi); `montecarlo-pensione.py`, `ponte-pensione.py` (pianificazione)
- Modify: `tests/run_tests.py`

**Interfaces:**
- Consumes: il CSV scritto dall'importatore del Task 3 a partire dalla fixture.
- Produces, nel motore:
  - `SERIE_DEFAULT = "rendimenti-storici.csv"`, `SOGLIA_SERIE_CORTA = 50`
  - `serie_propria(path_csv) -> dict | None`: `None` se `path_csv == SERIE_DEFAULT`; altrimenti `{"file": <nome senza cartella>, "anni": int, "primo": int, "ultimo": int}`; file inesistente o senza righe valide → `SystemExit("ERRORE: …")` (rc 1).
  - `righe_serie_propria(info) -> list[str]`: `["Serie storica: <file> (N anni, AAAA-AAAA), serie propria"]` più, sotto la soglia, un avviso che nomina il numero di anni e dice che il periodo non contiene gli anni '30 né gli anni '70.
- JSON dei tre script con `--json`: chiave `serie_storica` uguale al dizionario, **assente** con la serie di default.

- [ ] **Step 1: Fotografia di prima.** Prima di toccare il codice, salvare fuori dal repository report e JSON dei quattro script con i default (e `montecarlo-obiettivi.py` anche con `--set MODELLO=bootstrap`), a seed fisso: sono il termine di confronto dei test «identico a prima». I valori chiusi che servono ai test si copiano nei test.

- [ ] **Step 2: Test che falliscono.**

```python
@test("O3 serie: motore, serie_propria e righe (due copie identiche)")
    # None sul default; dizionario chiuso sulla serie importata dalla fixture (25 anni, 1991, 2015);
    # avviso sotto i 50 anni; nessun avviso su una copia della serie di default rinominata (98 anni → riga senza avviso)
@test("O3 serie: i quattro script con la serie importata la dichiarano")
    # per ciascuno: rc 0, la riga «Serie storica: … (25 anni, 1991-2015), serie propria» e l'avviso;
    # i tre con --json: serie_storica == {...}; montecarlo-obiettivi con MODELLO=bootstrap
    # decumulo: nessuna riga «LENTE USA vs GLOBALE», una riga che dice perché; «Dati:» nomina il file e non «S&P 500»
    # ponte e montecarlo-pensione (anche RICENTRA_MEDIA=False): nessun «storica USA» / «storici USA» nel report
@test("O3 serie: con la serie di default report e JSON identici a prima")
    # nessuna riga «Serie storica:», nessuna chiave serie_storica; valori chiusi della fotografia dello Step 1
@test("O3 serie: Monte Carlo degli obiettivi in modello normale avvisa e non dichiara la serie")
    # --set FILE_STORICO=<importata> senza MODELLO: rc 0, avviso con «MODELLO=bootstrap», niente «serie propria», niente serie_storica
@test("O3 serie: percorso inesistente")
    # decumulo, montecarlo-pensione, ponte: rc 1, «ERRORE:», nessun traceback
    # montecarlo-obiettivi con MODELLO=bootstrap: avviso, ripiego sul modello normale, rc 0 (comportamento di oggi)
@test("O3 serie: orizzonte più lungo della serie")
    # decumulo e ponte con la serie di 25 anni e un orizzonte di 40: rc 0 oppure rc 1 con «ERRORE:»; mai un traceback
```

- [ ] **Step 3: Implementare.** I due helper nel motore (stesso testo nelle due copie). Negli script: chiamare `serie_propria(FILE_STORICO)` una volta, prima delle simulazioni; stampare le righe vicino alla riga che oggi descrive i dati; sostituire i testi fissi sulla serie USA con una descrizione che dipende dalla serie letta (spec §7.2); nel decumulo saltare la sezione 4 con una riga («serie propria: la correzione da USA a mondo non si applica»). Il campionamento proprio del decumulo (blocchi non circolari): se non regge l'orizzonte più lungo della serie, errore chiaro prima di simulare.

- [ ] **Step 4: Verde.** `--only "O3"`, poi i gruppi degli script toccati (`--only "serie storica"`, `"obiettivi"`, `"pensione"`, `"ponte"`, `"decumulo"`, `"sincronia"`).

- [ ] **Step 5: README e commit.** `feat: gli script dichiarano la serie storica letta e reggono una serie non USA (#71)`.

### Task 5: Documentazione, mutanti e passaggio

**Files:**
- Modify: `skills/it-pianificazione-obiettivi/references/mercati-e-correlazione.md`, `monte-carlo.md`, `decumulo.md`; `skills/it-pianificazione/references/montecarlo-pensione.md`
- Modify: `skills/it-pianificazione-obiettivi/SKILL.md`, `skills/it-pianificazione/SKILL.md` (versioni; al più dieci righe nella prima)
- Modify: `CHANGELOG.md`, `README.md`, `ROADMAP.md`, `docs/sviluppo/HANDOFF.md`
- Create: `docs/sviluppo/revisioni/esito-ondata-3-calibrazione.json`
- Modify: `tests/run_tests.py`

- [ ] **Step 1: Reference.** Una sezione «Una serie non USA» in `mercati-e-correlazione.md`: dove si scarica, quale file scegliere (`Developed_ex_US_3_Factors`; `Europe` per chi vuole la sola Europa), il comando dell'importatore, le due righe `--set`, i limiti della spec §7.3 (dollari, obbligazioni e inflazione USA, 35 anni contro 98, affianca e non sostituisce). Rimandi brevi dalle altre tre reference e dai due `SKILL.md`. Test: `t_o3_reference_serie` controlla che la sezione esista, nomini i tre file, `importa-rendimenti.py`, `FILE_STORICO`, «dollari», e che le altre reference rimandino.

- [ ] **Step 2: Mutanti.** Almeno: punto medio di `p_u` (cambiare 0,02 in 0,03 nel CSV), `sigma_h` di `privato_stabile`, `Mkt-RF + RF` → `Mkt-RF`, allineamento per anno sfalsato di uno, soglia 50 → 20, `serie_propria` che restituisce il dizionario anche sul default, sezione 4 del decumulo stampata con serie propria. Ogni mutante deve far cadere almeno un test; quelli che sopravvivono si chiudono con un test in più. Verbale in `esito-ondata-3-calibrazione.json` (stessa forma di `esito-ondata-4-protezione.json`).

- [ ] **Step 3: Trasversali.** Versioni delle due skill (+0.1) con README e CHANGELOG allineati (un test le confronta). CHANGELOG «Non rilasciato»: voci nuove e **«Output cambiati»** con `p_u` e `sigma_h` prima e dopo per profilo e i percentili prima e dopo dei due esempi (dal rapporto del Task 1). README: tabelle generate, calendario (prospetto ISTAT a ottobre, GRID quando aggiorna), «Dove vanno i tuoi dati» se nomina gli importatori. ROADMAP: ondata 3 divisa in due parti, la prima spuntata con spec e piano, T16 aggiornato. HANDOFF: stato e ciò che resta (NASpI e parametri 2027 da febbraio; rilettura annuale delle fonti).

- [ ] **Step 4: Suite completa** con browser e LibreOffice, `claude plugin validate . --strict` se disponibile; commit `docs: documentazione, mutanti e passaggio dell'ondata 3, prima parte (#71)`.
