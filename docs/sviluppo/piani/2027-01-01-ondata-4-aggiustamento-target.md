# Ondata 4 — aggiustamento dei target dal capitale umano: piano di implementazione

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Chi lo chiede vede, accanto ai target della pianificazione che non cambiano, quale quota azionaria avrebbero quest'anno gli obiettivi se compensassero lo scarto tra il proprio capitale umano e quello di un lavoro neutro, entro un tetto e con gli euro che restano scoperti.

**Architecture:** `glidepath-obiettivi.py --json` guadagna due campi (`priorita`, `dati_esempio`). Uno script nuovo, `aggiustamento-target.py`, legge con `--from` quel JSON e quello di `capitale-umano.py`, calcola scarto, ammissione, punti, tetti e sensibilità con funzioni pure, stampa il report e scrive un JSON che nessun altro script può scambiare per un calendario. Skill, reference, comando e `it-revisione` lo spiegano; lente, ribilanciamento e cruscotto non si toccano.

**Tech Stack:** Python ≥ 3.11, libreria standard e `motore_bootstrap`; il lettore del CSV dei profili è `carica_profili()` di `capitale-umano.py`, caricato con `importlib.util` come fa già `look-through-portafoglio.py` con l'importatore (porta con sé numpy, già una dipendenza). Niente `openpyxl` nello script nuovo.

**Spec:** `docs/sviluppo/specs/2027-01-01-ondata-4-aggiustamento-target-design.md` (approvata dal proprietario l'1/1/2027, con i due default del §15). Issue #74.

## Global Constraints

- **Costanti.** Modificabili con `--set`: `ANNO_PIANO = 0`, `TETTO_RIDUZIONE = 0.20`, `AGGIUSTA_IN_AUMENTO = False`. Fisse, col nome che inizia con «_» perché `--set` le rifiuti: `_TETTO_AUMENTO = 0.10`, `_ORIZZONTE_MINIMO = 10`, `_PROFILO_NEUTRO = "privato_stabile"`, `_TOLLERANZA = 1.0` (euro). La quota del neutro (oggi 0,15) **si legge dal CSV**, non si riscrive nello script.
- **Il target originale è sempre accanto a quello aggiustato.** Verso più azioni, senza `AGGIUSTA_IN_AUMENTO=True`, nessuna quota né punto di aggiustamento, né a terminale né nel JSON, sensibilità compresa.
- **Mai una raccomandazione**: niente «devi», «ti conviene», «ti consiglio», «compra», «vendi». Disclaimer in testa e in fondo al report e nel JSON.
- **Messaggi**: in italiano; gli errori sui dati iniziano con `ERRORE:`, vanno su stderr, rc 1 e dicono il rimedio; errori d'uso rc 2; mai un traceback. Importi e percentuali con `euro()`, `pct()`, `numero()` del motore; nel JSON quote e punti sono **frazioni a 4 decimali**, gli euro a 2. Si arrotonda solo in uscita.
- **Offline**, nessuna dipendenza dalla data corrente, **nessun dato reale**: fixture sintetiche, nomi e importi inventati.
- **Non cambia altro.** I report di `glidepath-obiettivi.py` e `capitale-umano.py` e il JSON della lente restano identici byte per byte a quelli di `a1162c2`; il JSON del glide path è uguale tolti `priorita` e `dati_esempio`. Nessuna modifica a `capitale-umano.py`, a `motore_bootstrap.py`, a `it-rebalance` né al cruscotto.
- **Chiavi vietate** nel JSON nuovo, a ogni livello: `portafoglio`, `anni`, `posizioni`, `target`, `quota_azionaria`.
- **Nessun dato normativo nuovo**: niente registro delle fonti, niente marcatore `Verificato:`, `OBBLIGATI_FRESHNESS` invariato. I mutanti invece servono (HANDOFF §4, spec §11): Task 6.
- **Windows**: ogni `open()` con `encoding=`; nei test niente percorsi POSIX, niente permessi, cartelle temporanee con `tempfile`, output letto con `run_script`/`run_script_split`.
- **Test** in `tests/run_tests.py`, `@test("O4 aggiustamento: …")`. Mentre si lavora `python3 -B tests/run_tests.py --only "O4 aggiustamento"`; alla fine di ogni task la suite completa: `PLAYWRIGHT_CHROMIUM_EXECUTABLE=/opt/pw-browsers/chromium RICHIEDI_BROWSER=1 RICHIEDI_LIBREOFFICE=1 python3 -B tests/run_tests.py` (oggi 294/294; il totale cresce con i test nuovi).
- **README a ogni task che aggiunge test**: il conteggio («La suite conta N test») e la tabella di `--tabella-test`, rigenerata dal runner.
- **Commit** in italiano, con `(#74)` e le righe di attribuzione della sessione; si aggiungono i file per percorso.

## Review Focus

1. **Glide path fatto con altri parametri** (`--set ATTERRAGGIO_AZ=0.2`): un obiettivo che parte già sotto l'atterraggio non deve *salire* fino al pavimento, e gli altri si fermano al 20%, non a zero. Test nel Task 3.
2. **Foglio compilato a modo proprio**: target vuoto («il più possibile»), priorità «Discrezionale» o vuota. Nessun errore; ammissione giusta nei due versi e avviso solo dove serve. Test nel Task 3 (ammissione) e nel Task 4 (avviso).
3. **JSON passati come capita**: salvati con BOM o in UTF-16 (il `>` di PowerShell con `--json -`), vuoti, troncati, una lista al posto di un oggetto, `protezione.json` al posto di `cu.json`. Il BOM si legge, il resto è `ERRORE:` con il nome del file. Test nel Task 2.
4. **Nuclei particolari**: la forma `persone` con una sola voce, una persona già in pensione, due scarti opposti che si annullano sotto 1 euro. Mai una divisione per zero, mai «−€0». Test nel Task 4.
5. **Anno del piano ai bordi del calendario**: l'anno di scadenza, quello dopo, l'ultimo anno con il solo fondo di emergenza attivo. La quota del portafoglio resta definita e il report dice perché non c'è aggiustamento. Test nel Task 3.

## File

| File | Responsabilità | Task |
|---|---|---|
| `skills/it-pianificazione-obiettivi/assets/glidepath-obiettivi.py` (modifica) | Due campi nel JSON | 1 |
| `skills/it-pianificazione-obiettivi/assets/aggiustamento-target.py` (nuovo) | Ingressi, scarto, ammissione, punti, sensibilità, report, JSON | 2-4 |
| `tests/fixtures/aggiustamento-glide.json`, `aggiustamento-capitale-umano.json` (nuovi) | Ingressi sintetici (esempio A) per i test dell'interfaccia comune | 2 |
| `skills/it-pianificazione-obiettivi/references/aggiustamento-target.md`, `commands/aggiustamento-target.md` (nuovi) | Metodo, esempi, limiti; alias sottile | 5 |
| `SKILL.md` di `it-pianificazione-obiettivi` e `it-revisione`, `template-revisione.md`, reference `capitale-umano.md` e `glide-path.md`, spec T15 (modifica) | Testi del §9 della spec | 2, 5 |
| `tests/run_tests.py`, `README.md` (modifica) | Test, tabelle e conteggio | tutti |
| `CHANGELOG.md`, `ROADMAP.md`, `docs/sviluppo/HANDOFF.md`, `docs/sviluppo/revisioni/esito-ondata-4-aggiustamento.json` | Rilascio, passaggio, mutanti | 5, 6 |

---

### Task 1: due campi in più nel JSON del glide path

**Files:**
- Modify: `skills/it-pianificazione-obiettivi/assets/glidepath-obiettivi.py`, `tests/run_tests.py`, `README.md`

**Interfaces:**
- Produces, nel JSON di `glidepath-obiettivi.py --json`: `obiettivi[].priorita` (str, com'è in `leggi_pianificatore`: minuscola, `""` se manca) e, in testa, `dati_esempio` (bool: il dizionario di `leggi_pianificatore` sul file letto è uguale a quello del `pianificatore-obiettivi.xlsx` del plugin).

- [ ] **Step 1: Fotografia di prima.** Con il codice di `a1162c2`, salvare fuori dal repository report e JSON del glide path sui default, con `--set ATTERRAGGIO_AZ=0.2` e con `--set CURVATURA=0.5`.

- [ ] **Step 2: Test che fallisce.**

```python
@test("O4 aggiustamento: il JSON del glide path porta priorità e dati d'esempio, e nient'altro di nuovo")
def t_o4_at_glide_json():
    # default del plugin: dati_esempio is True; priorita == ["essenziale", "importante", "desiderabile"]
    # copia identica in un'altra cartella (_pianificatore_modificato(lambda wb: None)): dati_esempio is True
    # la stessa copia con Obiettivi!F6 = 5001: dati_esempio is False
    # priorità cancellata da Obiettivi!G6: priorita == "" per «Anticipo casa»
    # chiavi di testa, insieme esatto: finestra, atterraggio, curvatura, inflazione, scarti_dal_foglio, anni, portafoglio,
    #   obiettivi, dati_esempio; chiavi di ogni obiettivo: nome, profilo, orizzonte, permanente, target_oggi, gia,
    #   versamento_mensile, quota_azionaria, capitale_proiettato, priorita
    # l'avviso «Stai leggendo il pianificatore d'esempio» compare una volta sola sul default e mai sulla copia
```

- [ ] **Step 3: Eseguire e vedere fallire** (`--only "O4 aggiustamento"`): manca `dati_esempio`.
- [ ] **Step 4: Implementare.** Il confronto va fatto **prima** che `main()` aggiunga chiavi agli obiettivi; la seconda lettura, del modello, usa un `avvisa` muto. Aggiornare solo la parte sul JSON della docstring, se ne parla.
- [ ] **Step 5: Confronto con la fotografia.** Report identici byte per byte; JSON identici tolti i due campi. Scrivere l'esito nel rapporto.
- [ ] **Step 6: Verde, README e commit.** Suite completa, tutti PASS (295). `feat: priorità e dati d'esempio nel JSON del glide path (#74)`.

### Task 2: `aggiustamento-target.py`, ingressi e scarto dal lavoro neutro

**Files:**
- Create: `skills/it-pianificazione-obiettivi/assets/aggiustamento-target.py`, `tests/fixtures/aggiustamento-glide.json`, `tests/fixtures/aggiustamento-capitale-umano.json`
- Modify: `tests/run_tests.py`, `README.md`, `skills/it-pianificazione-obiettivi/SKILL.md` (solo la voce `assets/aggiustamento-target.py` in «Riferimenti»: il test T14 la pretende)

**Interfaces:**
- Consumes: i campi del Task 1; dal JSON della lente `persone[]` (`persona`, `HC`, `s`, `profilo_usato.nome`), `dati_esempio`, `bilancio.F_portafoglio`.
- Produces:
  - riga di comando `aggiustamento-target.py --from FILE --from FILE [--set …] [--json FILE|-]`; `cli(…, spazio=globals(), json="stdout", argomenti=[--from ripetibile, dest "da"])`, **senza** `da_json`;
  - tutte le costanti dei Global Constraints, più `_DISCLAIMER` e `_VALIDITA`;
  - `leggi_da(percorsi: list[str]) -> tuple[dict, dict]` (glide, lente), con ogni controllo sugli ingressi;
  - `valida_costanti(glide: dict) -> None`;
  - `quota_neutro() -> float`;
  - `scarti_persone(persone: list[dict], neutro: float) -> list[dict]`, con `persona`, `profilo`, `HC`, `s`, `scarto`;
  - `verso(euro: float) -> str`: `"meno_azioni"`, `"piu_azioni"`, oppure `"nessuno"` sotto `_TOLLERANZA`;
  - JSON con `dati_esempio`, `anno_piano`, `neutro {profilo, quota}`, `scarto {euro, verso, persone[]}`, `validita`, `disclaimer`. Le altre chiavi arrivano nei Task 3 e 4;
  - nei test, gli helper `AT` (percorso dello script), `_ingressi_at(caso) -> (glide, cu)`, con i due JSON della catena vera scritti una sola volta per esecuzione della suite (cache come `_JSON_ESEMPIO`), e `_at(caso, *args) -> (json, stdout)`, che pretende rc 0.

**Ingressi degli esempi** (casi di `_ingressi_at`). I comandi sono sempre, da una cartella temporanea:

```
python glidepath-obiettivi.py p.xlsx --json glide.json
python capitale-umano.py --dati persona.json --json cu.json
```

- **Piano di A e B**, con `_excel_test(...)`, nell'ordine nome, target, orizzonte, profilo, già accantonato, priorità, tipo:

```python
PIANO_AT = [("Fondo di emergenza", 15000, 1, "Preservazione", 15000, "essenziale", "permanente"),
            ("Auto", 20000, 4, "Conservativo", 10000, "importante", "terminante"),
            ("Integrazione della pensione", 300000, 12, "Crescita", 200000, "desiderabile", "terminante"),
            ("Aiuto ai figli", 60000, 10, "Moderato", 50000, "importante", "terminante")]
```

- **Persona di A e B**: `esempio-capitale-umano.json` senza `persona.settore`, `override` vuoto, posizioni €150.000 azionario e €100.000 obbligazionario, `liquidita` 25000; `profilo` ed `eta` secondo il caso.
- **Piano di C, D, E**: copia del pianificatore del plugin con `Obiettivi!F5:F7` = 12000, 10000, 68000 (`_pianificatore_modificato`). **Lente**: `esempio-capitale-umano.json` con `risparmio_annuo` 10000 (C, E); `esempio-capitale-umano-nucleo.json` con `risparmio_annuo` 13000 (D).
- **F**: pianificatore ed esempio del plugin senza modifiche.

| Caso | Persona | `scarto.euro` | `verso` |
|---|---|---|---|
| `A` | `privato_ciclico`, 58 | 40524.41 (HC 270162.75, `s` 0,30) | `meno_azioni` |
| `finanza` | `finanza`, 58 | 94747.99 | `meno_azioni` |
| `B58` | `pubblico`, 58 | −29920.58 (HC 299205.78, `s` 0,05) | `piu_azioni` |
| `B62` | `pubblico`, 62 | −16949.49 (HC 169494.93) | `piu_azioni` |
| `stabile` | `privato_stabile`, 58 | 0 | `nessuno` |
| `datore` | come `stabile`, `quota_reddito_azioni_datore` 0,1 | 24208.40 (`s` 0,235) | `meno_azioni` |
| `C` | sviluppatore, 35 | 105755.40 (HC 705036.01) | `meno_azioni` |
| `D` | nucleo | 40155.27 (persone: +105755.40 e −65600.13) | `meno_azioni` |
| `F` | esempio del plugin | 105755.40, `dati_esempio` vero | `meno_azioni` |

- [ ] **Step 1: Test che falliscono.**

```python
@test("O4 aggiustamento: scarto dal lavoro neutro sulla catena vera, per persona e per nucleo")
    # ogni riga della tabella, entro 0,01 euro; neutro == {"profilo": "privato_stabile", "quota": 0.15}
    # privato_stabile senza azioni del datore: 0 anche a 30 e a 64 anni
    # scambiare l'ordine dei due --from: JSON identico
@test("O4 aggiustamento: la quota del neutro viene dal CSV dei profili")
    # in una cartella temporanea, copia di aggiustamento-target.py, capitale-umano.py, motore_bootstrap.py e del CSV con
    # quota_azionaria_hc di privato_stabile a 0,05; stessi JSON di A: scarto 67540.69
@test("O4 aggiustamento: ingressi mancanti, doppi, vecchi o illeggibili sono errori con il rimedio")
    # rc 1, stderr che inizia con «ERRORE:», stdout vuoto, nessun traceback, e nel messaggio:
    #   nessun --from → i nomi dei due script; solo il glide path → «capitale-umano.py» e «--json»; solo la lente → «glidepath-obiettivi.py»
    #   due glide path, due lenti → i due nomi di file; protezione.json (d'esempio) o una lista JSON → il nome del file
    #   glide path senza priorita in un obiettivo, o senza dati_esempio → «rigenera» e «glidepath-obiettivi.py --json»
    #   lente senza persone → «rigenera» e «capitale-umano.py --json»
    #   file inesistente, vuoto, troncato, in UTF-16 → il nome del file
    # un glide.json salvato con il BOM (utf-8-sig) si legge: stesso JSON di A
@test("O4 aggiustamento: un solo ingresso d'esempio è un errore, due si dichiarano")
    # glide di F con cu di A, e glide di A con cu di F: rc 1, il messaggio nomina il file d'esempio e non l'altro
    # F: rc 0, dati_esempio True, «dati d'esempio» nello stdout
@test("O4 aggiustamento: valori di --set controllati, un gate non si apre per un refuso")
    # sul caso A, rc 1 e «ERRORE:»: ANNO_PIANO=-1, =1.5, =True, =13 (l'ultimo anno è 12), =abc;
    #   TETTO_RIDUZIONE=1.5, =-0.1, =abc, =True; AGGIUSTA_IN_AUMENTO=si, =1, =0;
    #   _TETTO_AUMENTO=0.2, _ORIZZONTE_MINIMO=1, _PROFILO_NEUTRO=pubblico, _DISCLAIMER=x
    # rc 0: ANNO_PIANO=12, TETTO_RIDUZIONE=0, TETTO_RIDUZIONE=1, AGGIUSTA_IN_AUMENTO=False
@test("O4 aggiustamento: le fixture dei due ingressi sono quelle della catena")
    # aggiustamento-glide.json == JSON del glide path di A; aggiustamento-capitale-umano.json uguale a quello di A, entro
    # 0,01, sulle chiavi che ha (bilancio.F_portafoglio, dati_esempio, persone[].{persona, HC, s, profilo_usato.nome})
```

- [ ] **Step 2: Interfaccia comune.** In `SCRIPT_CLI` aggiungere `("it-pianificazione-obiettivi", "aggiustamento-target.py")` e portare l'`assert` da 19 a 20; in `ARGOMENTI_DEFAULT` le due fixture con `--from`; in `t_o3_seguiti_json_trattino` lo script tra i `supportano`.
- [ ] **Step 3: Eseguire e vedere fallire** per script e fixture mancanti.
- [ ] **Step 4: Implementare.** Riconoscimento per chiavi: glide path = `anni`, `portafoglio`, `finestra`, `obiettivi`; lente = `bilancio` e `proiezione`. Lettura con `utf-8-sig`. Docstring in italiano: che cosa fa, che non scrive piano, IPS né target, `Uso:`, «NON è consulenza». Il report di questo task ha titolo, disclaimer, validità e scarto per persona con almeno un importo in euro. Con `--json -` stdout è solo JSON. Generare le fixture dal caso A; quella della lente è ridotta alle chiavi lette, più `proiezione` con una lista vuota.
- [ ] **Step 5: Verde, README, commit.** `--only "O4 aggiustamento"`, `--only "T9"`, `--only "O3 seguiti"`, poi la suite completa: tutti PASS. `feat: aggiustamento-target.py, scarto del capitale umano dal lavoro neutro (#74)`.

### Task 3: ammissione, punti, tetti e gate

**Files:**
- Modify: `skills/it-pianificazione-obiettivi/assets/aggiustamento-target.py`, `tests/run_tests.py`, `README.md`

**Interfaces:**
- Consumes: dal Task 2 `leggi_da`, `verso`, costanti, `_ingressi_at(caso)`, `_at(caso, *args)`, `AT`, `PIANO_AT`.
- Produces:
  - `motivo_esclusione(g: dict, anno: int, verso: str, finestra: int, atterraggio: float) -> str | None`: `None` se ammesso, altrimenti un testo di `_MOTIVI_ESCLUSIONE`, nell'ordine: permanente; concluso (quota `null`); scade quest'anno; essenziale; priorità non desiderabile (solo in aumento); orizzonte sotto 10 anni o dentro la finestra (solo in aumento); quota già all'atterraggio o sotto; già al 100% (solo in aumento); nulla di accantonato; già coperto (solo in aumento). `_MOTIVI_ESCLUSIONE` e `_MOTIVI_GATE` sono dizionari {chiave breve: testo};
  - `gate(verso: str, in_aumento: bool, capitale_umano: float) -> dict`, con `aperto` e `motivo` (testo di `_MOTIVI_GATE`). `aperto` è falso **solo** verso più azioni senza interruttore. Cinque motivi: verso meno azioni; aumento richiesto; aumento non richiesto; nessuno scarto; nessun reddito da lavoro futuro;
  - `aggiusta(glide: dict, scarto: float, anno: int, tetto_riduzione: float) -> dict | None`, a gate già aperto; `None` a scarto zero o senza capitale ammesso;
  - JSON: `gate` e `aggiustamento` (`null`, oppure `punti_prima_del_tetto`, `punti`, `tetto`, `limiti_scattati[]` tra `"tetto"`, `"atterraggio"`, `"massimo"`, `capitale_ammesso`, `euro_mossi`, `euro_scoperti`, `voci[]`, `quota_complessiva {originale, aggiustata, calendario, differenza}`); `voci[]`: `nome`, `ammesso`, `motivo_esclusione`, `capitale`, `quota_originale`, `quota_aggiustata`, `differenza` (con il segno), `euro` (valore assoluto). Un escluso ha `quota_aggiustata` uguale all'originale e `euro` 0; un concluso ha quote e differenza `null`.

**Formule** (spec §5.2): `C` = somma di `gia` degli ammessi; `punti_prima = |G|/C`; `punti = min(punti_prima, tetto del verso)`; in riduzione `max(atterraggio, q − punti)`, in aumento `min(1, q + punti)`; `mossi = Σ gia·|q′ − q|`; `scoperti = |G| − mossi`, zero sotto `_TOLLERANZA`; ciò che un obiettivo al limite non assorbe **non** si ridistribuisce. `q = quota_azionaria[anno]`, orizzonte residuo = `orizzonte − anno`. In aumento servono residuo ≥ 10 **e** > `finestra`, e `gia < target_oggi` (senza target la condizione non si applica). `quota_complessiva` pesa con `gia` tutti gli obiettivi non conclusi, anche esclusi; `calendario = portafoglio[anno]`; `differenza = aggiustata − originale`, calcolata prima di arrotondare. Un limite «scatta» solo se toglie più di 1e-9.

- [ ] **Step 1: Test che falliscono: valori chiusi.** Quote e punti entro 0,0001, euro entro 0,01.

| Caso e opzioni | prima → dopo il tetto | capitale ammesso | mossi | scoperti | limiti | quote aggiustate | originale → aggiustata |
|---|---|---|---|---|---|---|---|
| `A` | 0,1559 → 0,1559 | 260000 | 39965.78 | 558.63 | atterraggio | Auto 0; Integrazione 0,4941; Figli 0,2441 | 0,5491 → 0,4038 |
| `A`, `TETTO_RIDUZIONE=0` | 0,1559 → 0 | 260000 | 0 | 40524.41 | tetto | tutte uguali | 0,5491 → 0,5491 |
| `A`, glide path con `--set ATTERRAGGIO_AZ=0.2` | 0,1621 → 0,1621 | 250000 | 40524.41 | 0 | nessuno | Auto **0,10, esclusa**; 0,4879; 0,2379 | 0,5491 → 0,4017 |
| `finanza`, stesso glide path, `TETTO_RIDUZIONE=0.3` | 0,3790 → 0,30 | 250000 | 70000 | 24747.99 | tetto, atterraggio | Integrazione 0,35; Figli 0,20 | 0,5491 → 0,2945 |
| `B58`, `AGGIUSTA_IN_AUMENTO=True` | 0,1496 → 0,10 | 200000 | 20000 | 9920.58 | tetto | Integrazione 0,75 | 0,5491 → 0,6218 |
| `B62`, `AGGIUSTA_IN_AUMENTO=True` | 0,0847 → 0,0847 | 200000 | 16949.49 | 0 | nessuno | Integrazione 0,7347 | 0,5491 → 0,6107 |
| `datore` | 0,0931 → 0,0931 | 260000 | 24208.40 | 0 | nessuno | Auto 0,0069; 0,5569; 0,3069 | 0,5491 → 0,4611 |
| `C` | 1,3558 → 0,20 | 78000 | 15600 | 90155.40 | tetto | Casa 0,20; Lungo termine 0,45 | 0,5356 → 0,3622 |
| `D` | 0,5148 → 0,20 | 78000 | 15600 | 24555.27 | tetto | come `C` | come `C` |
| `C`, `ANNO_PIANO=15` (esempio E) | 1,5552 → 0,20 | 68000 | 13600 | 92155.40 | tetto | Lungo termine 0,4643 → 0,2643 | 0,3947 → 0,2247; calendario 0,4288; differenza −0,17 |
| `F` | 21,1511 → 0,20 | 5000 | 1000 | 104755.40 | tetto | Casa 0,20 | 0,40 → 0,20 |

- [ ] **Step 2: Test che falliscono: regole.**

```python
@test("O4 aggiustamento: gli esempi della spec sulla catena vera")          # la tabella dello Step 1
@test("O4 aggiustamento: ammissione nei due versi, una riga per condizione")
    # motivo_esclusione su obiettivi sintetici. Base ammessa nei due versi: desiderabile, 12 anni, quota 0.65, gia 1000,
    # target 5000, non permanente, finestra 7, atterraggio 0. Una modifica alla volta → (riduzione, aumento), A = ammesso:
    #   permanente (E, E); priorita «essenziale» (E, E); «importante» (A, E); «» (A, E); «boh» (A, E); «discrezionale» (A, A)
    #   orizzonte 9 (A, E); orizzonte 10 (A, A); orizzonte 11 con finestra 12 e orizzonte 12 con finestra 12 (A, E)
    #   orizzonte 15 con anno 6 (A, E: residuo 9); anno pari all'orizzonte (E, E); quota null (E, E)
    #   quota pari all'atterraggio o sotto (E, E); quota 1.0 (A, E); gia 0 (E, E)
    #   gia 5000 = target (A, E); target None (A, A)
@test("O4 aggiustamento: finestra di 12 anni nel foglio, un obiettivo a 11 resta fuori dall'aumento")
    # Parametri!B7 = 12, la sola Integrazione a 11 anni, lente di B58, interruttore acceso: aggiustamento null, rc 0,
    # e a terminale il motivo; con la finestra a 7 lo stesso obiettivo va a 0.75
@test("O4 aggiustamento: verso più azioni il gate è chiuso senza interruttore")
    # B58: gate.aperto False, aggiustamento null; stdout con €29.921, «AGGIUSTA_IN_AUMENTO=True» e il perché è chiuso;
    #   nello stdout nessuna quota «75,0%» e nessuna intestazione «con l'aggiustamento»
    # A con l'interruttore acceso: aggiustamento identico a senza, e il report dice che non ha effetto
@test("O4 aggiustamento: limiti dei due versi sulle funzioni")
    # aggiusta() in aumento, quota 0.95, gia 200000, scarto -29920.58: quota 1.0, mossi 10000, scoperti 19920.58,
    #   limiti == ["tetto", "massimo"]; con quota 0.90 il 100% non «scatta»: limiti == ["tetto"]
    # un obiettivo al pavimento non passa la sua parte agli altri: in A i punti di Integrazione e Figli sono uguali
@test("O4 aggiustamento: anno del piano ai bordi del calendario")
    # A, ANNO_PIANO=4: Auto esclusa perché scade, ma pesa: quota_complessiva.originale 0.5351 (su 275000);
    #   ANNO_PIANO=5: Auto conclusa, originale 0.5445 (su 265000); calendario == portafoglio[anno] in tutti e due
    # A, ANNO_PIANO=12: aggiustamento null, rc 0, motivi di esclusione a terminale
    # C, anni da 0 a 20: la quota aggiustata di ciascun obiettivo non risale mai da un anno al successivo
@test("O4 aggiustamento: invarianti")
    # su ogni riga della tabella: |mossi + scoperti − |scarto|| ≤ 1 e scoperti ≥ 0; con ANNO_PIANO 0 originale ==
    #   portafoglio[0] entro 0,0001; quota_originale di ogni voce == quota_azionaria[anno] del glide path
    # s della lente di A da 0 a 1 a passi di 0,05, interruttore acceso: la quota aggiustata di ogni obiettivo non sale mai
```

- [ ] **Step 3: Eseguire e vedere fallire.**
- [ ] **Step 4: Implementare** funzioni, chiavi del JSON e la parte del report: gate, tabella degli obiettivi con «target del piano» e «con l'aggiustamento» affiancati e i punti da applicare, esclusi con il motivo, riga del portafoglio, limite scattato ed euro scoperti. Se scatta il tetto, la frase «a decidere i punti è il tetto, non lo scarto». Anche ad aggiustamento `null` il report elenca gli esclusi con il motivo, se il gate è aperto e lo scarto non è zero.
- [ ] **Step 5: Verde, README, commit.** Suite completa, tutti PASS. `feat: quote aggiustate con gate asimmetrico, tetti e anno del piano (#74)`.

### Task 4: sensibilità, avvisi, report completo e separazione

**Files:**
- Modify: `skills/it-pianificazione-obiettivi/assets/aggiustamento-target.py`, `tests/run_tests.py`, `README.md`

**Interfaces:**
- Consumes: `scarti_persone`, `verso`, `gate`, `aggiusta`, `_ingressi_at`, `_at` (firme nei Task 2 e 3: leggerle nello script).
- Produces:
  - `sensibilita(glide: dict, lente: dict, neutro: float, anno: int, tetto_riduzione: float, in_aumento: bool) -> list[dict]`: per ogni persona con `HC > 0` due righe, `variante` `"+10 punti"` e `"-10 punti"`, `s` limitata a [0, 1], con `persona`, `variante`, `scarto`, `verso`, `punti_prima_del_tetto`, `punti`. Ogni riga usa ammessi e tetto del **proprio** verso; punti `null` a verso chiuso o senza capitale ammesso, 0 a scarto zero;
  - `avvisi(glide: dict, lente: dict, anno: int) -> list[str]`, sempre calcolati, anche a gate chiuso;
  - JSON completo: si aggiungono `sensibilita[]` e `avvisi[]`.

- [ ] **Step 1: Test che falliscono.**

```python
@test("O4 aggiustamento: sensibilità a ±10 punti, una persona alla volta, con i punti prima del tetto")
    # (scarto, prima, dopo) per +10 e -10:
    # A: (67540.69, 0.2598, 0.20) e (13508.14, 0.0520, 0.0520)
    # C: (176259.00, 2.2597, 0.20) e (35251.80, 0.4519, 0.20)
    # B58 con interruttore: (0, 0, 0) e (-44880.87, 0.2244, 0.10); senza: (0, 0, 0) e (-44880.87, null, null)
    # D senza interruttore: persona 1 (110658.88, 1.4187, 0.20) e (-30348.33, null, null); persona 2 (105755.40, 1.3558, 0.20)
    #   e (7355.21, 0.0943, 0.0943); con l'interruttore la riga -30348.33 ha 0.4463 e 0.10: ammessi e tetto del nuovo verso
    # stabile con interruttore: (28480.47, 0.1095, 0.1095) e (-28480.47, 0.1424, 0.10)
    # frase a terminale: in D «cambia verso» con «persona 1»; in B58 lo scarto che va a zero
    # interruttore acceso e nessun ammesso in aumento (finestra 12, orizzonte 11, lente B58): punti null
@test("O4 aggiustamento: avvisi su anno 0, somma dei già accantonato e priorità")
    # anno 0: A avvisa e nomina «Auto» e ANNO_PIANO; con ANNO_PIANO=1 no; orizzonte 7 = finestra no; un permanente a 1 anno no
    # somma (avvisi() su dizionari): con F_portafoglio 100000, somme 90000 e 110000 nessun avviso, 89999 e 110001 sì, e il
    #   messaggio nomina fondo pensione e TFR; la somma conta permanenti e conclusi: C con ANNO_PIANO=15 nessun avviso
    #   F_portafoglio 0 con già accantonato positivo: avviso, nessuna divisione per zero
    # priorità «» e «boh» su un non permanente: un avviso che nomina l'obiettivo; «importante» e «discrezionale» nessuno
    # F: tutti e due, somma (€5.000 contro €90.000) e anno 0
@test("O4 aggiustamento: nuclei particolari, pensionati e scarti che si annullano")
    # lente della persona di A a 70 anni, pensione a 67, netto_annuo e tfr_annuo 0: rc 0, scarto 0, aggiustamento null,
    #   sensibilita [], «Nessun reddito da lavoro futuro» nello stdout
    # nucleo di D con la persona 2 così: scarto 105755.40, righe di sensibilità solo della persona 1
    # C riscritto con _cu_come_persone(): stesso JSON di C
    # lente modificata a mano con due persone, s 0.25 e 0.05, HC 100000 e 100000: «nessuno», le quote restano quelle del piano,
    #   sensibilità stampata; nello stdout né «-€0» né «−€0»
@test("O4 aggiustamento: il report dice come usarlo, che cosa costa e i limiti")
    # A, nell'ordine: disclaimer e validità prima della prima quota; scarto; gate; tabella; portafoglio; sensibilità;
    #   come usarlo; disclaimer in fondo
    # «come usarlo»: differenza in punti, mai nelle quote dei profili del pianificatore, non sommarlo alla OPZIONE del Monte
    #   Carlo, versamento e probabilità, evento fiscale, rifarlo alla prossima revisione, rigenerare i due JSON insieme
    # C con ANNO_PIANO=15: «42,9%» (calendario), «17,0 punti» e «25,9%», e non propone 22,5% come target
    # C: «a decidere i punti è il tetto», «€90.155», e i punti prima del tetto 45,2, 135,6 e 226,0
@test("O4 aggiustamento: il JSON non passa per un calendario, e gli ingressi non si toccano")
    # le chiavi vietate non compaiono a nessun livello del JSON di A e di C
    # capitale-umano.py --from esito.json: rc 1, «ERRORE:»; genera-cruscotto.py --from esito.json: rc 1, nessun traceback
    # p.xlsx, glide.json e cu.json identici byte per byte dopo il lancio
    # --json -: stdout è solo JSON, nessun file «-» creato; il contenuto è quello di --json FILE
@test("igiene O4 aggiustamento: nessuna formula da raccomandazione, disclaimer a terminale e nel JSON")
    # su stdout, JSON e sorgente, in A, in B58 con e senza interruttore e in C, in minuscolo, assenti: «devi» (parola intera), «ti consigli»,
    #   «ti conviene», «conviene», «compra», «vendi », «raccomandiamo»; «non è consulenza» in stdout e disclaimer
```

- [ ] **Step 2: Eseguire e vedere fallire.**
- [ ] **Step 3: Implementare.** Ordine e contenuto del report: spec §8.4. La quota del calendario a cui si applica la differenza è limitata a [0, 1]. Vocabolario delle priorità per l'avviso: «essenz», «importan», «desider», «discrez».
- [ ] **Step 4: Verde, README, commit.** Suite completa, tutti PASS. `feat: sensibilità, avvisi e report dell'aggiustamento dei target (#74)`.

### Task 5: reference, skill, comando, `it-revisione` e testi collegati

**Files:**
- Create: `skills/it-pianificazione-obiettivi/references/aggiustamento-target.md`, `commands/aggiustamento-target.md`
- Modify: `skills/it-pianificazione-obiettivi/SKILL.md`, `skills/it-pianificazione-obiettivi/references/capitale-umano.md`, `skills/it-pianificazione-obiettivi/references/glide-path.md`, `skills/it-revisione/SKILL.md`, `skills/it-revisione/assets/template-revisione.md`, `docs/sviluppo/specs/2026-10-25-capitale-umano-design.md`, `README.md`, `CHANGELOG.md`, `tests/run_tests.py`

**Interfaces:**
- Consumes: riga di comando e JSON dello script finito; `_ingressi_at`, `_at`; `_cu(...)` per la proiezione dell'esempio.

- [ ] **Step 1: Test che falliscono.**

```python
@test("O4 aggiustamento: gli esempi della reference sono quelli dello script")
    # le righe di A, B (58 con interruttore, 62) e C: scarto, punti, quote, mossi e scoperti rifatti dallo script e cercati
    #   nella reference nel formato italiano
    # tabella del tetto per età: dalla proiezione dell'esempio (esempio-capitale-umano.json), eta 35, 45, 50, 53, 55, 60:
    #   HC, 0,15 × HC, portafoglio e rapporto → 117,5; 42,4; 27,1; 20,3; 16,5; 8,6
    # €384 e €425: pmt_glide del motore, target 100000 × 1,02^20, 20 anni, finestra 7, atterraggio 1,5%, rendimenti 5,5% e 4,3%
    # la reference dice che il neutro, i tetti e le regole di ammissione sono scelte del progetto; nessun «Verificato:»
@test("O4 aggiustamento: skill, comando e revisione dicono quando si usa e quando no")
    # Step 8 della skill: tiene «lente, non un target»; nomina i due comandi --json, aggiustamento-target.py, la reference;
    #   la condotta: solo su richiesta, AGGIUSTA_IN_AUMENTO mai di propria iniziativa, target originale + tetto + scoperto +
    #   sensibilità sempre insieme, niente scritto nei file dell'utente
    # capitale-umano.md rimanda ad aggiustamento-target.md; glide-path.md, «Il collegamento con it-rebalance»: si esegue il
    #   calendario originale; it-revisione e il template dicono di rifare il calcolo con i JSON dell'anno
    # la spec T15 ha la nota «precisata il 1/1/2027» con il nome della spec nuova
```

- [ ] **Step 2: Eseguire e vedere fallire.**
- [ ] **Step 3: Reference** (spec §10): metodo e formule, natura di ogni parametro (giudizio, letteratura, convenzione), esempi A, B e C, tabella del tetto per età, che cosa fare del risultato, limiti del §13, le fonti citate con rimando alla bibliografia di `capitale-umano.md`. Con 100 righe o più serve `## Indice`.
- [ ] **Step 4: Skill e comando.** In `SKILL.md` un paragrafo di circa 12 righe nello Step 8, subito dopo «È una **lente, non un target**» e prima del look-through (non uno Step 10); un anti-pattern; la voce della reference nei «Riferimenti». Da 465 a circa 482 righe, **mai oltre 499**. La description non cambia. `commands/aggiustamento-target.md` segue `commands/capitale-umano.md`: una sola skill, `$ARGUMENTS`, `argument-hint`, `disable-model-invocation: true`, disclaimer, al più 4 righe non vuote di corpo.
- [ ] **Step 5: Testi collegati** (spec §9, «Cambiano o si completano»). `capitale-umano.md`, apertura e diagnosi 2; `glide-path.md`, una riga; `it-revisione`: una frase nella skill (non nel contratto di input) e una riga nella sezione «Capitale umano» del template; spec T15: nota datata accanto alla D1, senza riscrivere il testo storico; README: flusso end-to-end, riga del comando, tabella delle skill. I testi «Restano veri» del §9 non si toccano.
- [ ] **Step 6: Versioni.** `it-pianificazione-obiettivi` 0.29 → **0.30**, `it-revisione` 0.14 → **0.15**, nel frontmatter, nel README e nella «Storia delle skill» del CHANGELOG, «(plugin 0.16.0)».
- [ ] **Step 7: Verde e commit.** `--only "T14"`, `--only "igiene"`, suite completa: tutti PASS. `claude plugin validate . --strict` se disponibile. `docs: reference, comando e testi dell'aggiustamento dei target (#74)`.

### Task 6: mutanti, changelog e passaggio

**Files:**
- Create: `docs/sviluppo/revisioni/esito-ondata-4-aggiustamento.json`
- Modify: `CHANGELOG.md`, `ROADMAP.md`, `docs/sviluppo/HANDOFF.md`, `tests/run_tests.py` e `README.md` (solo se un mutante sopravvive)

**Interfaces:**
- Consumes: lo script finito e i test «O4 aggiustamento».

- [ ] **Step 1: Mutanti**, uno alla volta su `aggiustamento-target.py`, con `python3 -B tests/run_tests.py --only "O4 aggiustamento"`, ripristinando il file dopo ciascuno: (1) segno dello scarto; (2) `s` effettiva scambiata con `profilo_usato.quota_azionaria_hc` (lo deve uccidere `datore`); (3) capitale di tutti gli obiettivi al posto degli ammessi; (4) i due tetti scambiati; (5) pavimento tolto; (6) «importante» ammesso in aumento; (7) riga 0 del calendario al posto di `ANNO_PIANO`; (8) finestra confrontata con `>=` invece di `>`; (9) la sensibilità con il verso del caso base in ogni riga. Ognuno fa cadere almeno un test; chi sopravvive si chiude con un test in più.
- [ ] **Step 2: Verbale** in `esito-ondata-4-aggiustamento.json`, nella forma di `esito-ondata-3-calibrazione.json`: `branch`, `data`, `tema`, `spec`, `piani`, `esecuzione`, `suite`, `mutanti[]` (`nome`, `file`, `modifica`, `test_che_fallisce`). `revisione_finale`, `non_verificati` e `rimandati` li compila chi fa la revisione finale.
- [ ] **Step 3: CHANGELOG**, «Non rilasciato»: la voce con spec e piano, e «Output cambiati»: il JSON di `glidepath-obiettivi.py` ha `priorita` e `dati_esempio`; nessun numero cambia; un JSON del glide path scritto prima va rigenerato per questo script.
- [ ] **Step 4: ROADMAP e HANDOFF.** ROADMAP: una decisione nuova, 1/1/2027, con P1-P3 e i due default (20 punti verso meno azioni; ammissione asimmetrica); stato in testa, seguito di T15 e ondata 4 (la voce 4.2 del programma) spuntati. HANDOFF: stato, §3.2 senza «Decidere la postura», che cosa resta al proprietario (provare il comando sul proprio caso; ordine tra 0.15.0 e 0.16.0), spec, piano ed esito nell'elenco dei documenti, conteggio dei test se citato.
- [ ] **Step 5: Suite completa** e commit: `docs: mutanti, changelog e passaggio dell'aggiustamento dei target (#74)`.

Dopo il Task 6 il coordinatore fa la revisione avversariale dell'intero branch (HANDOFF §4) e ne scrive l'esito nello stesso JSON. La pull request verso `develop` chiude la issue #74.

---

## Precisazioni del piano alla spec

Punti che la spec lascia aperti o non nomina; nessuno cambia un numero degli esempi. Chi esegue li segue, il proprietario può ribaltarli.

1. **Priorità «importante» e avviso** (§5.3). Il Monte Carlo riconosce solo «essenz», «desider» e «discrez»: alla lettera ogni obiettivo «importante», valore ammesso dal foglio, riceverebbe l'avviso sulla priorità. Qui «importan» è nel vocabolario dell'avviso; l'ammissione non cambia.
2. **`gate.aperto` a scarto zero** (§8.3): vero, con il motivo «nessuno scarto»; falso solo verso più azioni senza interruttore.
3. **Unità e segni nel JSON**: `punti`, `punti_prima_del_tetto` e `tetto` sono frazioni (0,2 = 20 punti) come le quote; `voci[].euro` è in valore assoluto, `differenza` ha il segno.
4. **Motivi di esclusione senza ammessi**: con `aggiustamento` a `null` (§8.3) le `voci[]` non ci sono, quindi i motivi stanno solo nel report.
5. **Sensibilità di chi non ha capitale umano** (in pensione): nessuna riga, perché la variazione non muove nulla.
6. **Avvisi**: calcolati sempre, anche a gate chiuso o a scarto zero.

## Copertura della spec

| Spec | Task |
|---|---|
| §5.1, §8.1, §8.3 (ingressi, errori); S1, S2, S9, S13, S14, S24, S25 | 1, 2 |
| §5.2, §5.3, §5.4, §5.6, §6, §7; S3-S8, S11, S12, S17, S20-S22 | 3 |
| §5.5, §8.3 (separazione), §8.4, §8.5; S10, S18, S19, S23 | 4 |
| §8.6, §9, §10, §13; S15, S16, S26 | 5 |
| §11 (mutanti), §12 | 6 |
