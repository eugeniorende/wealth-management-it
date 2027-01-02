# wealth-management-it

[![tests](https://github.com/eugeniorende/wealth-management-it/actions/workflows/tests.yml/badge.svg)](https://github.com/eugeniorende/wealth-management-it/actions/workflows/tests.yml)

Fork del plugin [`wealth-management`](https://github.com/anthropics/financial-services/tree/ef165e4160/plugins/vertical-plugins/wealth-management) di Anthropic (all'ultimo commit che lo conteneva: l'upstream l'ha rimosso l'11/09/2026), adattato alla fiscalità italiana (regime amministrato).

> ⚠️ **Non costituisce consulenza fiscale, finanziaria o di investimento.** È uno strumento di pianificazione personale. Per casi specifici consultare un commercialista o consulente abilitato.

## Perché un fork e non un'estensione

L'upstream è cablato sulla fiscalità USA: wash sale rule a 30 giorni, scelta del cost basis method (HIFO/LIFO/SpecID), strumenti tax-advantaged tipo Roth IRA/401k. Le regole italiane sono *strutturalmente diverse*, non semplicemente "una variante":

| Aspetto | Upstream (USA) | Fork (IT) |
|---|---|---|
| Wash sale | 30 giorni di vincolo dopo realizzo perdita | Inesistente, riacquisto immediato legittimo |
| Cost basis | Scelta investitore (HIFO/LIFO/SpecID) | Costo medio ponderato in amministrato, LIFO in dichiarativo: il lotto non si sceglie |
| Compensazione cross-category | Cap gain compensa qualsiasi cap gain | Solo "redditi diversi" tra loro; non con "redditi di capitale" |
| Dividendi | Possono essere "qualified" o "ordinary", compensabili in alcuni casi | Sempre reddito di capitale, mai compensabili con minus |
| ETF | Tutti uguali fiscalmente | Trappola ETF: plus reddito di capitale (UCITS e non armonizzati), minus reddito diverso |
| Scadenza loss carryforward | Indefinita | 4 anni |
| Tax-advantaged accounts | Roth/Traditional IRA, 401k, HSA, 529 | Fondo pensione: coperto dalle skill previdenziali (deducibilità, tassazione in uscita, confronto con il PAC) |

Un overlay/extension avrebbe creato conflitti dove Claude pesca dalla skill sbagliata. Meglio sostituzione completa.

## Stato del progetto (v0.15.1)

> **Errori noti.** L'audit del 20/10/2026 ha confermato 65 problemi, alcuni dei quali producevano numeri sbagliati sui percorsi principali. La 0.10.0 ha chiuso l'ondata 0 e i temi T1-T8, T10, T11 e parte di T13; la 0.11.0 chiude T9 (interfaccia comune degli script, catena `--json` → `--from`, input da file), T12 (test che vincolano i numeri) e T14 (documentazione e packaging), con la rilettura degli output e le verifiche di pre-pubblicazione; la 0.12.0 chiude T13 (riscatto della laurea e casi frequenti del freelance) e aggiunge T15 (capitale umano), T16 (importatore della composizione degli ETF e look-through del portafoglio) e T17 (cruscotto grafico); la 0.13.0 porta i dati già pubblicati per il 2027 (coefficienti di trasformazione 2027-2028, tasso di capitalizzazione 2026, pesi MSCI ACWI), il look-through con regioni, ISIN dei titoli e valute, e nel cruscotto l'archivio delle revisioni, il confronto con la precedente e la versione anonimizzata; la 0.14.0 porta nel capitale umano il secondo reddito del nucleo e, dall'estratto INPS, un'indicazione sulla volatilità personale del reddito; la 0.15.0 ricalibra la lente del capitale umano su ISTAT e GRID, importa una serie azionaria non USA e aggiunge il fabbisogno di protezione (`/protezione`) e l'aggiustamento dei target dal capitale umano (`/aggiustamento-target`), con i dati normativi ancora del 2026: NASpI e parametri 2027 arrivano dopo le circolari INPS di febbraio; la 0.15.1 corregge due difetti emersi dalla prima revisione su dati veri (tabella dell'allocatore con nomi lunghi, riserva già piena nel Monte Carlo degli obiettivi e nel cruscotto). Restano due punti «da verificare» della mappa dei testi unici, i rinvii del DM 21/02/2013 e il probabile refuso dell'art. 306 c. 6 del D.Lgs. 117/2026, finché non escono correttivi. Il piano è in [ROADMAP.md](ROADMAP.md); il dettaglio è in [docs/audit-2026-10.md](docs/audit-2026-10.md).

Sei skill operative: `it-pianificazione-obiettivi` (pianificazione goals-based — il pezzo a monte), `it-tax-optimization` (ottimizzazione minus/plus, titoli e cripto), `it-pianificazione` (pensione dipendenti), `it-pianificazione-autonomi` (pensione autonomi/forfettari), `it-rebalance` (ribilanciamento tax-aware), e `it-revisione` (revisione periodica di sintesi — il livello che tiene insieme tutto).

### Architettura

Le skill non sono isolate: formano un sistema dove le vendite generano eventi fiscali coordinabili e le due skill previdenziali condividono reference.

```
        ┌─────────────────────────────────────────────────┐
        │          it-pianificazione-obiettivi             │  ← A MONTE: dagli obiettivi
        │   (obiettivi → allocazione-target + glide path)  │     all'allocazione-target
        └────────────────────────┬────────────────────────┘
                                 │ definisce l'allocazione-target
                                 ▼
                    ┌─────────────────────┐
                    │  it-tax-optimization │  ← gestisce lo zainetto fiscale
                    │  (minus/plus, 4 anni)│     (minus pregresse, scadenze)
                    └──────────┬──────────┘
                               │ lo zainetto in scadenza
                               │ è la leva di coordinamento
                    ┌──────────┴──────────┐
                    │     it-rebalance     │  ← mantiene l'allocazione-target,
                    │  (drift, leve, PMC)  │     esegue il glide path nel tempo
                    └──────────┬──────────┘
                               │ le scelte di vendita
                               │ cambiano il reddito
        ┌──────────────────────┴──────────────────────────┐
        │   it-pianificazione    it-pianificazione-autonomi │
        │   (dipendenti, IRPEF,  (autonomi, Gestione        │
        │    TFR, deduzione)      Separata 26,07%, no TFR,   │
        │                         fondo NON deducibile)      │
        │   condividono: previdenza-complementare.md,        │
        │                proiezione-tenore-vita.md           │
        └────────────────────────────────────────────────┘
```

Il flusso end-to-end: `it-pianificazione-obiettivi` definisce obiettivi e allocazioni (e, con lo Step 8, mette il portafoglio dentro la ricchezza totale: capitale umano e pensione futura, come lente e non come target; a richiesta, `aggiustamento-target.py` mostra accanto ai target invariati la quota che compenserebbe lo scarto da un lavoro neutro) → l'obiettivo pensione passa a `it-pianificazione`/`it-pianificazione-autonomi` → `it-rebalance` mantiene le allocazioni ed esegue il glide path → `it-tax-optimization` ottimizza la fiscalità delle vendite. Le due skill previdenziali sono gemelle ma con regimi opposti: il dipendente deduce il fondo pensione dall'IRPEF; il forfettario, tassato con imposta sostitutiva, NON lo deduce.

## Test

La suite di test protegge la meccanica di calcolo di tutti gli script:

```bash
python tests/run_tests.py
```

La suite conta 329 test (il numero è l'unico nel README e un test di igiene lo confronta con i decoratori `@test` del runner) e gira in qualche minuto (i più lenti sono i test nel browser e quelli che ricalcolano gli Excel con LibreOffice), con le dipendenze dei Prerequisiti e, per quei test, Playwright con Chromium e LibreOffice. Coprono: igiene del repo e della CI (manifest, pipe nei workflow, disclaimer nei comandi, valori normativi superati), compilazione, parser previdenziali su fixture sintetiche, valori chiusi (proiezione INPS, netto pensione, detrazione pensionati nell'Excel), invarianti di allocatore, Monte Carlo e bootstrap, gli Excel ricalcolati in locale italiano (nessuna cella in errore, cache aggiornate), le regressioni dei bug trovati con l'uso e con l'audit, la lente del capitale umano (valori chiusi, Monte Carlo riproducibile, il caso di Ibbotson et al. 2007), il fabbisogno di protezione (valori chiusi, prestazioni ai superstiti e di inabilità, detrazione dei premi, nessuna raccomandazione nelle uscite), l'aggiustamento dei target dal capitale umano (valori chiusi sulla catena vera, gate e tetti dei due versi, righe stampate, ingressi impossibili), l'importatore della composizione degli ETF (layout sintetici dei cinque emittenti, esclusioni, fusione del CSV), il look-through del portafoglio (valori chiusi, chiave dei titoli, sezione del cruscotto) e la freshness dei dati normativi. Diverse regressioni sono state validate per mutazione: rompendo deliberatamente il codice, i test falliscono.

### Copertura degli strumenti

Per ogni strumento del plugin, i test che lo esercitano (contati dal runner: quelli che nominano il file, direttamente o tramite un helper o una costante; i tre test che ricalcolano tutti gli Excel con LibreOffice e quelli sui testi delle skill non sono attribuiti). La tabella va rigenerata quando cambiano i test, e un test di igiene la confronta con il runner:

<!-- generata con: python tests/run_tests.py --tabella-test -->
| Strumento | Test che lo esercitano |
|---|---|
| `it-pianificazione/assets/importa-previdenza.py` | 62: O2 cruscotto ×4; O2 volatilità ×7; O3 profili; O3 quota permanente ×4; O3 seguiti ×3; O4 cruscotto ×3 … |
| `it-pianificazione/assets/montecarlo-pensione.py` | 54: O2 cruscotto ×4; O3 seguiti ×6; O3 serie ×7; O4 cruscotto ×3; O4 cruscotto nel browser; T12 --json previdenziali … |
| `it-pianificazione/assets/motore_bootstrap.py` | 33: O2 nucleo ×6; O3 importatore; O3 seguiti ×6; O3 serie ×2; O4 aggiustamento ×4; T12 rami avanzati … |
| `it-pianificazione/assets/netto-pensione.py` | 62: O2 cruscotto ×4; O2 volatilità; O3 profili; O3 seguiti ×4; O4 coerenza; O4 cruscotto ×3 … |
| `it-pianificazione/assets/ponte-pensione.py` | 57: O2 cruscotto ×4; O3 profili; O3 seguiti ×5; O3 serie ×5; O4 cruscotto ×3; O4 cruscotto nel browser … |
| `it-pianificazione/assets/proiezione-inps.py` | 58: O2 cruscotto ×4; O2 volatilità; O3 profili; O3 seguiti ×3; O4 coerenza; O4 cruscotto ×3 … |
| `it-pianificazione/assets/proiezione-pensione.xlsx` | 41: Excel previdenziali; O2 nucleo ×3; O3 lente; O4 cruscotto; O4 cruscotto nel browser; O4 fisco ×2 … |
| `it-pianificazione/assets/rendimenti-storici.csv` | 13: O3 importatore ×3; O3 seguiti ×2; O3 serie; obiettivi ×2; pensione; ponte-pensione … |
| `it-pianificazione/assets/riscatto-laurea.py` | 47: O2 cruscotto ×4; O3 profili; O3 seguiti ×3; O4 cruscotto ×3; O4 cruscotto nel browser; O4 reference … |
| `it-pianificazione-autonomi/assets/proiezione-pensione-autonomi.xlsx` | 7: Excel previdenziali; T12 Excel; coerenza tra skill; proiezione-pensione-autonomi.xlsx ×4 |
| `it-pianificazione-obiettivi/assets/aggiustamento-target.py` | 32: O3 seguiti; O4 aggiustamento ×27; T9 formati; T9 interfaccia ×2; igiene O4 aggiustamento |
| `it-pianificazione-obiettivi/assets/allocatore-capitale.py` | 44: O2 cruscotto ×4; O3 seguiti ×3; O4 cruscotto ×3; O4 cruscotto nel browser; T16 look-through; T17 cruscotto ×17 … |
| `it-pianificazione-obiettivi/assets/asset-location-optimizer.py` | 9: T9 formati; T9 interfaccia ×2; T9 lettore unico del pianificatore; asset-location; obiettivi ×3; smoke |
| `it-pianificazione-obiettivi/assets/capitale-umano.py` | 107: O2 cruscotto ×4; O2 nucleo ×9; O2 volatilità; O3 R_F; O3 lente ×2; O3 profili ×2 … |
| `it-pianificazione-obiettivi/assets/decumulo-obiettivi.py` | 16: O3 seguiti ×2; O3 serie ×5; T12 rami avanzati; T9 formati; T9 interfaccia ×2; decumulo-obiettivi … |
| `it-pianificazione-obiettivi/assets/esempio-composizione.csv` | 37: O2 cruscotto ×4; O3 seguiti ×2; O4 cruscotto ×3; O4 cruscotto nel browser; T15 capitale umano; T16 composizione ETF … |
| `it-pianificazione-obiettivi/assets/fabbisogno-protezione.py` | 63: O2 cruscotto ×4; O2 nucleo; O3 profili; O3 seguiti ×3; O4 coerenza; O4 cruscotto ×3 … |
| `it-pianificazione-obiettivi/assets/glidepath-obiettivi.py` | 76: O2 cruscotto ×4; O3 seguiti ×3; O4 aggiustamento ×29; O4 cruscotto ×3; O4 cruscotto nel browser; T12 rami avanzati … |
| `it-pianificazione-obiettivi/assets/importa-composizione-etf.py` | 24: O3 seguiti ×2; T16 composizione ETF ×14; T16 look-through ×5; T9 formati; T9 interfaccia ×2 |
| `it-pianificazione-obiettivi/assets/importa-rendimenti.py` | 25: O3 importatore ×8; O3 reference; O3 seguiti ×7; O3 serie ×6; T9 formati; T9 interfaccia ×2 |
| `it-pianificazione-obiettivi/assets/look-through-portafoglio.py` | 47: O2 cruscotto ×4; O2 nucleo; O3 seguiti ×3; O4 cruscotto ×3; O4 cruscotto nel browser; T16 look-through ×9 … |
| `it-pianificazione-obiettivi/assets/montecarlo-obiettivi.py` | 59: Monte Carlo obiettivi; O2 cruscotto ×4; O3 seguiti ×6; O3 serie ×5; O4 cruscotto ×3; O4 cruscotto nel browser … |
| `it-pianificazione-obiettivi/assets/pianificatore-obiettivi.xlsx` | 84: Monte Carlo obiettivi; O2 cruscotto ×4; O3 seguiti ×3; O4 aggiustamento ×29; O4 cruscotto ×3; O4 cruscotto nel browser … |
| `it-pianificazione-obiettivi/assets/profili-capitale-umano.csv` | 8: O3 profili ×2; O4 aggiustamento; O4 reference; T15 capitale umano ×2; freshness fiscale; runner |
| `it-pianificazione-obiettivi/assets/rendimenti-storici.csv` | 13: O3 importatore ×3; O3 seguiti ×2; O3 serie; obiettivi ×2; pensione; ponte-pensione … |
| `it-rebalance/assets/ribilanciamento-multibroker.py` | 54: O2 cruscotto ×4; O3 seguiti ×2; O4 cruscotto ×3; O4 cruscotto nel browser; T1; T16 look-through … |
| `it-revisione/assets/cruscotto-patrimoniale.xlsx` | 6: T12 Excel ×2; bande di ribilanciamento; cruscotto; cruscotto TWR; scadenze di fine anno |
| `it-revisione/assets/genera-cruscotto.py` | 44: O2 cruscotto ×4; O3 seguiti ×3; O4 aggiustamento; O4 cruscotto ×3; O4 cruscotto nel browser; O4 protezione ×2 … |
| `it-revisione/assets/genera-ips.py` | 14: O3 profili; O3 seguiti; O4 reference; T14 postura e fonti; T15 capitale umano; T9 formati … |
| `it-revisione/assets/investment-policy-statement.xlsx` | 3: T12 Excel; bande di ribilanciamento; scadenze di fine anno |
| `it-revisione/assets/tracker-secchielli.xlsx` | 4: T12 Excel ×2; bande di ribilanciamento; tracker-secchielli |
| `it-tax-optimization/assets/esempio-estratto.csv` | 2: T2 importatore ×2 |
| `it-tax-optimization/assets/esempio-zainetto.csv` | 2: T2 importatore ×2 |
| `it-tax-optimization/assets/importa-estratto-broker.py` | 55: O2 cruscotto ×4; O3 seguiti ×2; O4 cruscotto ×3; O4 cruscotto nel browser; T14 postura e fonti; T16 look-through ×7 … |

### Freshness fiscale

I dati normativi (aliquote, scaglioni, coefficienti, requisiti) portano il marcatore `Verificato: AAAA-MM` e il test di freshness li considera **scaduti oltre i 12 mesi** (l'elenco `OBBLIGATI_FRESHNESS` in `tests/run_tests.py` fissa i file che devono portarlo: se uno ne è privo il test fallisce): le leggi di bilancio cambiano i numeri ogni anno, quindi il plugin "scade" per design finché non si riverifica alle fonti. Quel test non gira nella CI delle pull request (una scadenza normativa non deve bloccare un fix sul ribilanciamento) ma in un workflow dedicato, `.github/workflows/freshness.yml`, il primo di ogni mese: se fallisce apre una issue etichettata `freshness` con i file da riverificare, e la commenta ai run successivi finché resta aperta. Nota: GitHub esegue i workflow schedulati solo dal branch di default, che qui è `develop`: il cron controlla quindi i marcatori della versione in sviluppo. In locale: `python tests/run_tests.py --only freshness`.

**Stato dei dati normativi.** `python tests/run_tests.py --tabella-freshness` stampa, per ogni file, la verifica più vecchia e il mese fino a cui vale. La tabella va rigenerata a ogni release:

<!-- generata con: python tests/run_tests.py --tabella-freshness -->
| File | Verificato | Valido fino a |
|---|---|---|
| `it-tax-optimization/references/aliquote-12-5-26.md` | 2026-06 | 2027-06 |
| `it-tax-optimization/references/etf-trap-redditi-capitale.md` | 2026-06 | 2027-06 |
| `it-tax-optimization/references/regime-dichiarativo.md` | 2026-06 | 2027-06 |
| `it-pianificazione/assets/netto-pensione.py` | 2026-07 | 2027-07 |
| `it-pianificazione/assets/ponte-pensione.py` | 2026-07 | 2027-07 |
| `it-pianificazione-autonomi/references/casse-professionali.md` | 2026-10 | 2027-10 |
| `it-pianificazione-autonomi/references/fiscalita-forfettario.md` | 2026-10 | 2027-10 |
| `it-pianificazione-autonomi/references/previdenza-gestione-separata.md` | 2026-10 | 2027-10 |
| `it-pianificazione-obiettivi/references/asset-location.md` | 2026-10 | 2027-10 |
| `it-pianificazione-obiettivi/references/capitale-umano.md` | 2026-10 | 2027-10 |
| `it-pianificazione/SKILL.md` | 2026-10 | 2027-10 |
| `it-pianificazione/assets/importa-previdenza.py` | 2026-10 | 2027-10 |
| `it-pianificazione/assets/proiezione-inps.py` | 2026-10 | 2027-10 |
| `it-pianificazione/assets/riscatto-laurea.py` | 2026-10 | 2027-10 |
| `it-pianificazione/references/previdenza-complementare.md` | 2026-10 | 2027-10 |
| `it-pianificazione/references/previdenza-obbligatoria.md` | 2026-10 | 2027-10 |
| `it-rebalance/SKILL.md` | 2026-10 | 2027-10 |
| `it-revisione/assets/genera-ips.py` | 2026-10 | 2027-10 |
| `it-tax-optimization/SKILL.md` | 2026-10 | 2027-10 |
| `it-tax-optimization/references/criptovalute-avanzate.md` | 2026-10 | 2027-10 |
| `it-tax-optimization/references/criptovalute-casi-speciali.md` | 2026-10 | 2027-10 |
| `it-tax-optimization/references/criptovalute.md` | 2026-10 | 2027-10 |
| `it-tax-optimization/references/dividendi-esteri.md` | 2026-10 | 2027-10 |
| `it-tax-optimization/references/import-dati-broker.md` | 2026-10 | 2027-10 |
| `it-tax-optimization/references/mappa-nuovo-tuir.md` | 2026-10 | 2027-10 |
| `it-tax-optimization/references/multi-intermediario.md` | 2026-10 | 2027-10 |
| `it-tax-optimization/references/successione-donazione.md` | 2026-10 | 2027-10 |
| `it-pianificazione-obiettivi/assets/capitale-umano.py` | 2026-12 | 2027-12 |
| `it-pianificazione-obiettivi/assets/fabbisogno-protezione.py` | 2026-12 | 2027-12 |
| `it-pianificazione-obiettivi/assets/profili-capitale-umano.csv` | 2026-12 | 2027-12 |
| `it-pianificazione/references/superstiti-e-invalidita.md` | 2026-12 | 2027-12 |
| `it-tax-optimization/references/polizze-rischio.md` | 2026-12 | 2027-12 |

**Calendario dei parametri da riverificare** (stato a novembre 2026):

| Quando | Cosa | Dove nel plugin |
|---|---|---|
| a ogni release | Pesi settoriali MSCI ACWI, dalla scheda mensile dell'indice | `capitale-umano.py` |
| dicembre, ogni anno | Rileggere la misura di `R_F` (curva BCE AAA a 10 anni meno inflazione attesa della Survey of Professional Forecasters) | `capitale-umano.py`, `it-pianificazione-obiettivi/references/capitale-umano.md` |
| dicembre 2026 | Legge di bilancio 2027: IRPEF, plafond del fondo pensione, cripto, bollo, Tobin tax | SKILL.md e reference di it-tax-optimization, it-pianificazione, it-rebalance; `netto-pensione.py` |
| 1° gennaio 2027 | Nuovi testi unici (TUIR D.Lgs. 117/2026 e collegati): cambiano gli articoli citati. Le doppie citazioni ci sono già, verificate su Normattiva il 22/10/2026; restano due punti aperti nella mappa (rinvii del DM 21/02/2013, probabile refuso dell'art. 306 c. 6) | `it-tax-optimization/references/mappa-nuovo-tuir.md` |
| gennaio 2027 | Aggiornamento annuale della serie Damodaran e della CPI USA di dicembre 2026 (BLS, colonna inflazione). Dopo, chi usa una serie importata dalla libreria di French può rifare l'importazione per avere anche il 2026 | `rendimenti-storici.csv` (due copie identiche) |
| metà gennaio 2027 | Variazione media annua 2026 del FOI senza tabacchi (ISTAT, tavola di Rivaluta) | `importa-previdenza.py` (`VARIAZIONE_PREZZI`; da lì il massimale ricavato, legato da un test a `MASSIMALE_CONTRIBUTIVO`) |
| gennaio-febbraio 2027 | Circolari INPS su massimale, minimale e prima fascia 2027; aliquote della Gestione Separata | it-pianificazione, it-pianificazione-autonomi |
| 2027-2028 | Requisiti di pensione già noti (Circ. INPS 28/2026), da applicare alla data | `previdenza-obbligatoria.md`, `previdenza-gestione-separata.md` |
| giugno-luglio 2027 | Scadono i marcatori di giugno-luglio 2026: suite completa e workflow di release falliscono finché non si riverifica | tabella sopra |
| ottobre 2027 | Scadono i marcatori di ottobre 2026 | tabella sopra |
| ottobre, ogni anno | Transizioni a 12 mesi degli occupati per tipo di contratto (ISTAT, «La componente longitudinale della rilevazione sulle forze di lavoro», Prospetto 5A): rifare il punto medio di `p_u` | `profili-capitale-umano.csv`, `it-pianificazione-obiettivi/references/capitale-umano.md` |
| quando GRID aggiorna i dati italiani (oggi fermi al 2016) | Percentili delle variazioni dei redditi: rifare il calcolo di `sigma_h` | `profili-capitale-umano.csv`, `it-pianificazione-obiettivi/references/capitale-umano.md` |
| ottobre-novembre 2027 | Tasso di capitalizzazione 2027 (nota ISTAT) | `importa-previdenza.py`, `previdenza-obbligatoria.md` |
| novembre 2027 | Scadono i marcatori di novembre 2026 | tabella sopra |
| dicembre 2027 | Scadono i marcatori di dicembre 2026 | tabella sopra |
| autunno 2028 | Decreto sui coefficienti di trasformazione 2029-2030 (l'ultimo è del 16/10/2026) | `previdenza-obbligatoria.md`, foglio Coefficienti dei due Excel, `proiezione-inps.py`, `ponte-pensione.py` |

### Changelog

La storia delle versioni del plugin e delle singole skill è in [CHANGELOG.md](CHANGELOG.md), dalla più recente; le modifiche già su `develop` e non ancora rilasciate stanno nella sezione «Non rilasciato».

### Le skill e le loro versioni

Ogni skill ha una versione propria, nel campo `metadata.version` del frontmatter di `SKILL.md` (un test la confronta con questa tabella):

| # | Skill upstream | Skill fork | Stato |
|---|---|---|---|
| 1 | `tax-loss-harvesting` | `it-tax-optimization` | ✅ v0.12 (minus/plus, multi-broker, dichiarativo RT/RW/IVAFE, Tobin tax 2026, cripto: base + avanzata + casi speciali, fisco delle polizze di rischio) + importatore estratti broker |
| 2 | `financial-plan` | `it-pianificazione` | ✅ v0.18 (pensione dipendenti, importatore estratto INPS + fondo, proiezione INPS parametrica con sensibilità, Monte Carlo tasso sostituzione, riscatto della laurea, pensione ai superstiti e di inabilità) |
| 2b | `financial-plan` | `it-pianificazione-autonomi` | ✅ v0.7 (pensione autonomi/forfettari, casse professionali, Excel, rivalsa e acconti del secondo anno) |
| 2c | `financial-plan` + `investment-proposal` | `it-pianificazione-obiettivi` | ✅ v0.32 (goals-based, allocatore di capitale con split + 6 profili, Monte Carlo onesto + leva di rischio, importatore di una serie azionaria non USA, glide path, asset location, decumulo, capitale umano di una persona o di un nucleo di due redditi, aggiustamento dei target dal capitale umano a richiesta, importatore della composizione degli ETF con valuta e ISIN dei titoli, look-through del portafoglio per settori, paesi, regioni, valute e titoli, fabbisogno di protezione in caso di morte e invalidità) |
| 3 | `portfolio-rebalance` | `it-rebalance` | ✅ v0.9 (tax-aware con versamenti, aliquota per posizione e rientro misto, multi-broker, bande 5/25, prelievo in decumulo, sequenza di liquidazione, ordini CSV, piano in JSON per il cruscotto) |
| 4 | `client-review` + `client-report` + `investment-proposal` (IPS) | `it-revisione` | ✅ v0.16 (revisione di sintesi, template report, tracker azioni, **generatore IPS in Word**, Excel, TWR, **cruscotto grafico** pubblicabile come Artifact, con il look-through del portafoglio (regioni e valute comprese) e il fabbisogno di protezione, il confronto con la revisione precedente e la versione anonimizzata da mostrare ad altri) |

Le sei skill attive formano un sistema coordinato attorno a un flusso end-to-end: `it-pianificazione-obiettivi` definisce gli obiettivi e le allocazioni (a monte), le due skill previdenziali coprono il secchiello pensione, `it-rebalance` mantiene le allocazioni nel tempo, `it-tax-optimization` ottimizza la fiscalità delle vendite, e `it-revisione` è il **livello di sintesi** che una volta l'anno tiene insieme tutto in un quadro unico con azioni prioritizzate. Vedi la sezione "Architettura" sotto. Note: il goals-based, che nell'upstream è spezzato tra `financial-plan` (modellazione obiettivi) e `investment-proposal` (allocazione/IPS), nel fork è unificato in `it-pianificazione-obiettivi` con postura personale/educativa; e le skill upstream rivolte al consulente (`client-review`, `client-report`, in parte `investment-proposal`) sono riformulate per chi gestisce i propri soldi nell'unica `it-revisione`.

## Installazione

### Prerequisiti

Python 3.11 o successivo (la CI prova 3.11 e 3.14) con le dipendenze degli script: `pip install "numpy>=1.26" "openpyxl>=3.1" "python-docx>=1.1"` (oppure `pip install -r tests/requirements.txt`, lo stesso file usato dalla CI).

### Claude Code

Il repository include `.claude-plugin/marketplace.json`, quindi è esso stesso un marketplace installabile. Tre vie (procedura verificata con la prova di installazione locale del 21/10/2026, su un profilo Claude Code vuoto):

```bash
# A) Uso quotidiano — da GitHub (consigliata: si aggiorna dal marketplace)
#    dentro una sessione Claude Code:
/plugin marketplace add eugeniorende/wealth-management-it
/plugin install wealth-management-it@wm-it

# B) Solo locale — senza GitHub (path assoluto della directory del plugin)
/plugin marketplace add /percorso/assoluto/wealth-management-it
/plugin install wealth-management-it@wm-it

# C) Sviluppo — carica il plugin senza installarlo (sessione usa-e-getta)
claude --plugin-dir /percorso/assoluto/wealth-management-it
```

Da una shell, senza aprire una sessione, gli stessi passi sono `claude plugin marketplace add eugeniorende/wealth-management-it` e `claude plugin install wealth-management-it@wm-it`. L'installazione vale per l'utente in tutti i progetti; con `--scope project` vale per chi lavora nel repository corrente (la voce va in `.claude/settings.json`), con `--scope local` solo per te e solo lì.

**Aggiornamenti.** Con la via A l'installazione copia il plugin nella cache di Claude Code (`~/.claude/plugins/cache/`): non modificare quella copia, che a ogni aggiornamento si sostituisce. Con la via B il plugin si legge direttamente dalla cartella indicata. Il manifest fissa la versione, quindi un'installazione resta sulla sua versione finché non esce una release. Per i marketplace di terze parti come questo l'aggiornamento automatico è spento di default. Due modi per aggiornare:

```bash
# a mano, da una shell (dentro una sessione: /plugin → Installed → wealth-management-it → Update now)
claude plugin marketplace update wm-it
claude plugin update wealth-management-it@wm-it

# in automatico all'avvio delle sessioni: /plugin → Marketplaces → wm-it → Enable auto-update
```

Dopo un aggiornamento, `/reload-plugins` lo carica nella sessione aperta; le sessioni nuove lo caricano da sole. Con la via C non c'è nulla da aggiornare: il plugin si legge dalla cartella a ogni avvio. Le novità di ogni versione sono in [CHANGELOG.md](CHANGELOG.md).

### Cartella di lavoro (importante)

Il plugin fornisce skill e script; i **tuoi dati vivono altrove**. Crea una cartella dedicata al piano (es. `~/piano-finanziario/`) e lavora sempre da lì: metti lì i file reali (estratto conto INPS, storico del fondo, CSV dei broker), **copia** lì gli Excel da compilare (`pianificatore-obiettivi.xlsx`, `tracker-secchielli.xlsx`, `cruscotto-patrimoniale.xlsx`, `investment-policy-statement.xlsx`, `proiezione-pensione.xlsx` o `proiezione-pensione-autonomi.xlsx` — mai editare quelli dentro il plugin), e lì finiranno gli output degli script (JSON della pipeline, CSV degli ordini, l'IPS generato). Il plugin resta immutabile e aggiornabile; la cartella di lavoro è la tua. In Claude Code la si indica al plugin come opzione `cartella_lavoro`: all'installazione con `claude plugin install wealth-management-it@wm-it --config cartella_lavoro=/percorso/della/cartella`, oppure dopo con `/plugin configure wealth-management-it@wm-it` in una sessione. Se resta vuota, le skill la chiedono.

### Dove vanno i tuoi dati

Gli script del plugin girano **in locale** e non fanno chiamate di rete: leggono i file che indichi e scrivono gli output (JSON, CSV degli ordini, IPS in Word) nella cartella da cui li lanci. Però tutto ciò che scrivi in chat, che Claude legge dai tuoi file e che gli script stampano **entra nel contesto del modello** e nei transcript della sessione: in Claude Code i transcript restano sul tuo computer (`~/.claude/projects/`), in Cowork e su claude.ai sono gestiti secondo le impostazioni del tuo account Anthropic.

Cosa conviene sapere:
- `importa-previdenza.py` legge l'estratto conto INPS e il prospetto del fondo pensione. Di default stampa intestatario e data di nascita, da cui calcola l'età; con `--anonimo` li omette e stampa l'età arrotondata all'anno. Le retribuzioni le stampa aggregate per anno, senza i datori di lavoro, e ne ricava un'indicazione per la volatilità del reddito (`sigma_h` della lente del capitale umano): la volatilità delle variazioni reali annue moltiplicata per la radice della quota permanente, che da un estratto non si misura. La dà quindi con due quote, il 20% (Carroll e Samwick 1997, campione intero, famiglie americane) e il 40% (quanto danno al più i dati INPS sui dipendenti privati italiani, per eccesso), medie e non misure personali; la lente continua a usare il valore del profilo e chi vuole l'indicazione la scrive in `persona.override.sigma_h`;
- gli estratti dei broker contengono posizioni e importi; prima di passarli, togli quello che al calcolo non serve: intestatario, codice fiscale, IBAN, numero di dossier;
- per i calcoli bastano età, importi e date: nomi e identificativi non servono a nessuno strumento del plugin;
- `importa-composizione-etf.py` legge i file delle posizioni degli ETF (settori, paesi, valute e primi titoli con il loro ISIN) che scarichi dal sito dell'emittente: restano nella cartella di lavoro, lo script non li invia a nessuno e il plugin non li ridistribuisce; `look-through-portafoglio.py` li incrocia con il JSON dell'estratto del broker: il suo report e il suo JSON portano, oltre agli aggregati (settori, paesi, regioni, valute, primi titoli), l'elenco delle posizioni con nome, ISIN e controvalore, per la revisione; nel cruscotto passano solo gli aggregati, e i titoli che descrivono una posizione diretta non si mostrano;
- `importa-rendimenti.py` legge il file dei rendimenti non USA che scarichi dalla Kenneth French Data Library e scrive una serie nella cartella di lavoro. Sono dati pubblici, non tuoi, e il plugin non li ridistribuisce. Degli script che la usano, la riga «Serie storica» del report e il JSON portano solo il nome del file, senza la cartella; la riga `[override]` in testa al report porta invece il percorso completo passato a `FILE_STORICO`, come l'importatore a schermo e nel suo JSON. Il percorso può contenere il nome utente del computer;
- `fabbisogno-protezione.py` legge `protezione.json` (persone a carico, dati previdenziali e fiscali, spese, debiti, coperture): servono età e importi, non nomi né numeri di polizza, e il report chiama le persone «persona 1» e «persona 2»;
- il cruscotto grafico (`genera-cruscotto.py`, comando `/cruscotto`) è un file HTML che resta nella cartella di lavoro e si apre offline. Pubblicarlo come Artifact lo mette su claude.ai, privato finché non lo condividi: Claude lo fa solo dopo una tua conferma esplicita, ogni volta. La pagina porta importi, età, proiezioni del piano e i nomi che hai dato a obiettivi e broker, oltre ai nomi dei file di origine, ma non ISIN né descrizioni delle singole posizioni. Della protezione porta importi, età, eventi e stati (e, per chi paga premi, il conto della detrazione), senza descrizioni delle coperture né testi scritti da te; la versione anonimizzata non porta né premi né detrazioni.
- la cartella `revisioni/` (`--archivia`) conserva una foto di ogni revisione, `cruscotto-AAAA-MM-GG.json`, con gli stessi dati della pagina completa (importi, età, nomi di obiettivi, broker e file di origine): serve al confronto con la revisione successiva e resta nella cartella di lavoro. Il confronto non invia nulla a nessuno.
- la versione anonimizzata del cruscotto (`--anonimo`, file `cruscotto-anonimo.html`) è quella da mostrare ad altri, per esempio a un consulente o a un familiare. Sostituisce gli importi in euro con un indice e i nomi di obiettivi e broker con «Obiettivo 1», «Broker A»: la base dell'indice (di norma il capitale allocato) la dichiarano la testata della pagina e la riga «Versione anonimizzata: …» che lo script stampa. Toglie i nomi dei file di origine, gli avvisi della fiscalità, le note degli ordini, i motivi del drift e il tipo degli obiettivi, e ogni grandezza lorda della pensione: gli importi lordi della proiezione INPS, i tassi di sostituzione lordi, il target con la sua probabilità e il costo permanente del ponte, oltre agli importi del riscatto della laurea. Le priorità degli obiettivi tornano a «essenziale», «importante» o «desiderabile» (un altro testo si toglie); i profili restano se sono quelli del modello del pianificatore (un nome scritto a mano diventa «Profilo A»), e le etichette degli scenari della pensione se sono quelle del plugin. Lascia età, anni, percentuali, probabilità, quote, il tasso di sostituzione netto, il settore del lavoro, gli aggregati del look-through e i nomi delle classi come li hai scritti. Si genera dai JSON calcolati sui tuoi dati: un importo lasciato al valore di default di uno script o preso dai dati d'esempio è pubblico, e accanto all'indice rivela il fattore, cioè tutti gli altri importi (lo script rifiuta il piano di ribilanciamento, il capitale umano e il fabbisogno di protezione d'esempio, e dalla versione anonimizzata toglie il conto fiscale dei premi; con `--precedente` rifiuta anche una revisione precedente fatta sui dati d'esempio in una di queste tre sezioni). Indici e quote portano solo le cifre che la pagina mostra: a piena precisione il rapporto tra due importi al centesimo restituirebbe la base dell'indice, e con lei ogni importo. Chi conosce già un tuo importo ricava gli altri, e dai rapporti rimasti (tassi di sostituzione netti, quote) si può ancora stimare l'ordine di grandezza del reddito: la versione anonimizzata riduce l'esposizione, non la annulla. Anche questa si pubblica come Artifact solo dopo una tua conferma esplicita, e su un Artifact suo, mai su quello della pagina completa.

### Verifica

Dal repository: `python tests/run_tests.py` (tutta la suite in qualche minuto, richiede le dipendenze dei Prerequisiti; il numero dei test è nella sezione «Test»). Tre test ricalcolano gli Excel con LibreOffice headless in locale italiano (`scripts/ricalcola-excel.py`): verificano che nessuna cella vada in errore e che le cache salvate nei file coincidano col ricalcolo. Senza LibreOffice risultano saltati; nella CI è installato e obbligatorio (`RICHIEDI_LIBREOFFICE=1`). Dopo aver modificato un Excel, `python scripts/ricalcola-excel.py FILE --in-place` ne aggiorna le cache. `--only NOME` e `--skip NOME` filtrano i test per sottostringa del nome. La stessa suite gira come GitHub Action (`.github/workflows/tests.yml`) a ogni push su `main`/`develop` e su ogni pull request, escluso il test di freshness fiscale (vedi sotto): il badge in cima al README ne riporta lo stato. Un job su `windows-latest` (Python 3.11, senza LibreOffice) verifica che script e suite girino anche lì.

### Cowork

Settings → Plugins → Add plugin → Upload a zip. Lo zip pronto (`wealth-management-it-vX.Y.Z.zip`) è allegato a ogni [GitHub Release](https://github.com/eugeniorende/wealth-management-it/releases); in alternativa si costruisce dal repository con `python scripts/pacchetto.py` (finisce in `dist/`). Contiene manifest, comandi, skill, README, CHANGELOG, LICENSE e NOTICE, sotto la cartella `wealth-management-it/`; fuori restano test, workflow e script di build.

## Uso

Comandi espliciti: sono scorciatoie che caricano la skill corrispondente, con gli argomenti dati dopo il comando (es. `/minusvalenze estratto.csv`). Se un altro plugin usa lo stesso nome, il comando si scrive con il prefisso del plugin, es. `/wealth-management-it:minusvalenze`.

```
/obiettivi         → it-pianificazione-obiettivi (pianificazione goals-based multi-obiettivo)
/capitale-umano    → it-pianificazione-obiettivi (capitale umano e pensione nella ricchezza totale, per uno o due redditi: la lente diagnostica)
/aggiustamento-target → it-pianificazione-obiettivi (opzione a richiesta: accanto ai target invariati, la quota azionaria che compenserebbe lo scarto del proprio lavoro da uno neutro)
/protezione        → it-pianificazione-obiettivi (fabbisogno in caso di morte e invalidità totale, per uno o due redditi, e detrazione dei premi)
/minusvalenze      → it-tax-optimization (ottimizzazione minus/plus, zainetto)
/pensione          → it-pianificazione (pensione dipendenti: INPS + complementare + TFR)
/pensione-autonomi → it-pianificazione-autonomi (pensione autonomi/forfettari: Gestione Separata)
/ribilancia        → it-rebalance (ribilanciamento tax-aware del portafoglio)
/revisione         → it-revisione (revisione periodica: stato, scostamenti, azioni)
/cruscotto         → it-revisione (cruscotto grafico del piano, con il confronto con la revisione precedente e la versione anonimizzata; pubblicabile come Artifact su conferma)
```

Trigger automatico: ogni skill si attiva sui propri argomenti. `it-pianificazione-obiettivi` su obiettivi/pianificare investimenti/fondo emergenza/quanto risparmiare/capitale umano/polizza vita e fabbisogno se muoio o divento invalido; `it-tax-optimization` su minusvalenze/plusvalenze/zainetto/Tobin tax; `it-pianificazione` su pensione/fondo pensione/TFR per dipendenti; `it-pianificazione-autonomi` su pensione/Gestione Separata/forfettario per P.IVA; `it-rebalance` su ribilanciamento/drift/allocazione target; `it-revisione` su fare il punto, revisione annuale o di fine anno, IPS e cruscotto.

### Convenzioni degli script

Tutti i 21 script del plugin seguono la stessa interfaccia, verificata dalla suite:

- `--help` descrive argomenti e opzioni; un argomento o un flag non riconosciuto ferma lo script con l'usage.
- Codici d'uscita: **0** riuscito; **1** errore nei dati o nei parametri (file mancante o illeggibile, valori incoerenti, costante `--set` sconosciuta), con un messaggio che inizia per `ERRORE:` su stderr; **2** riga di comando non riconosciuta.
- Output in UTF-8 su qualunque console, anche Windows in cp1252: i simboli `€`, `→` e `≈` non fanno crashare lo script.
- Numeri in formato italiano: punto per le migliaia e virgola per i decimali (`€ 36.000`, `51,4%`). Le uniche eccezioni sono i «parametri pronti» di `importa-previdenza.py`, scritti come letterali Python (`36_000`), validi anche come valori di `--set`; con `--json` gli script a valle li leggono con `--from`.
- `--set NOME=VALORE` (ripetibile) sovrascrive le costanti in testa agli script di `it-pianificazione` e `it-pianificazione-obiettivi`; `--help` ne elenca i nomi. `--json FILE` scrive i risultati chiave in JSON dove indicato nelle skill (con `--json -`, dove previsto, stdout porta solo il JSON e l'elenco degli override va su stderr; negli altri script, anche delle altre skill, è un errore); nella catena previdenziale `--from FILE` (ripetibile) legge quel JSON a valle, con la precedenza `--set` > `--from` > default.
- I CSV degli ordini del ribilanciamento si aprono in Excel italiano con un doppio clic: separatore `;`, virgola decimale, UTF-8 con BOM.

### Input richiesto

L'utente deve fornire:

1. **Snapshot portafoglio** in CSV o testo (l'estratto CSV del broker si legge con `skills/it-tax-optimization/assets/importa-estratto-broker.py`, che classifica le posizioni, esclude le minus scadute e incrocia lo zainetto broker per broker; accetta i formati di export dei broker, con sinonimi delle colonne e numeri italiani o inglesi). Schema di riferimento, `broker` compreso perché lo zainetto è per intermediario:
   ```
   broker,isin,descrizione,quantita,pmc,prezzo_corrente,categoria_fiscale
   Fineco,IE00B4L5Y983,iShares Core MSCI World,100,75.20,89.50,reddito_capitale
   Fineco,IT0003132476,ENI,500,12.40,14.80,reddito_diverso
   ```

2. **Stato zainetto fiscale** (scaricabile da quasi tutti i broker italiani come "rendiconto fiscale annuale"), per broker:
   ```
   broker,anno_realizzo,importo_residuo,aliquota
   Fineco,2022,4500,26
   Fineco,2023,1200,26
   ```

3. **Intermediario** (per cut-off operativi specifici).

Per il fabbisogno di protezione (`/protezione`, `fabbisogno-protezione.py`) servono il JSON di `capitale-umano.py --json` e un `protezione.json` compilato nella cartella di lavoro: legame, persone a carico, per ciascuna persona i dati previdenziali e fiscali, le spese e i debiti del nucleo, le coperture che ci sono già. Lo schema è nello Step 9 di `it-pianificazione-obiettivi`; `assets/esempio-protezione.json` è un esempio con persone di fantasia.

### Output

Ogni skill descrive il suo report nella sezione «Formato output» di `SKILL.md`; tutti chiudono con il disclaimer. Per esempio `/minusvalenze` produce un report markdown in tre sezioni:
1. **Stato attuale** — tabella portafoglio + zainetto
2. **Opportunità identificate** — trade candidati con razionale fiscale
3. **Calendario d'azione** — scadenze ordinate cronologicamente

Gli script scrivono i loro output (JSON, CSV degli ordini, IPS in Word) nella cartella di lavoro. `/cruscotto` raccoglie i JSON in un cruscotto grafico: una pagina HTML con allocazione, look-through, obiettivi, glide path, pensione (con ponte e riscatto della laurea), capitale umano, fabbisogno di protezione, fiscalità e ribilanciamento, da aprire nel browser o, su conferma, da pubblicare come Artifact. Con una revisione precedente archiviata (`--archivia`, cartella `revisioni/`) la pagina ha anche la sezione «Rispetto alla revisione del …»: indicatori, pesi delle classi, pensione, capitale umano, picco del fabbisogno di protezione (solo se il perimetro non è cambiato), zainetto e obiettivi, prima e ora, con gli importi nominali di ciascuna data. Con `--anonimo` produce `cruscotto-anonimo.html`, con gli importi in indice, senza i nomi di obiettivi e broker né le grandezze lorde della pensione, da mostrare ad altri: riduce l'esposizione, non la annulla, perché dai rapporti rimasti si può ancora stimare l'ordine di grandezza del reddito.

## Cosa il plugin NON fa

- Il motore di ottimizzazione e ribilanciamento assume il regime amministrato: regime dichiarativo e cripto sono coperti come principi e adempimenti (quadri RT, RW e IVAFE, ravvedimento), senza un importatore dedicato
- Non gestisce immobili, partecipazioni qualificate e derivati OTC
- Non copre dipendenti pubblici né artigiani e commercianti iscritti alle gestioni IVS INPS
- Non compila il Modello Redditi e non sostituisce un commercialista o un consulente abilitato
- Non dà consigli su quale azione o ETF comprare per ragioni di rendimento
- Non si connette ai broker via API: un MCP server sui broker è stato valutato ed escluso (le API non espongono lo zainetto e richiederebbero credenziali); i dati si forniscono con gli estratti CSV

## Glossario

I termini usati allo stesso modo in skill, script, Excel e README. Gli script accettano i sinonimi indicati e li normalizzano: l'importatore per le colonne dell'estratto, il ribilanciamento per le chiavi delle posizioni.

| Termine | Significato | Sinonimi accettati |
|---|---|---|
| **Zainetto fiscale** | Le minusvalenze pregresse che l'intermediario custodisce in regime amministrato, compensabili con le plus dei redditi diversi entro 4 anni; è per broker. In euro al 26% («26%-equivalenti»): una minus al 12,5% vale il 48,08% | «minus pregresse», «credito fiscale» |
| **Categoria fiscale** | La natura del reddito di una posizione: `reddito_diverso` (azioni, obbligazioni, certificates, ETC: plus e minus compensabili tra loro), `reddito_capitale` (ETF e fondi: plus mai compensabile, minus reddito diverso), `reddito_capitale_irpef` (fondi non armonizzati fuori UE/SEE: plus a IRPEF), `da_classificare` | nell'estratto CSV dell'importatore la colonna «tipo fiscale», «categoria fiscale» o «natura fiscale»; nel JSON del ribilanciamento anche `tipo_fiscale`, `tipo` e le forme brevi `diverso`, `capitale` |
| **PMC** | Prezzo medio di carico, per unità: in amministrato è la base fiscale (costo medio ponderato), non si sceglie il lotto. Da non confondere con il costo totale della posizione (quantità × PMC), che l'importatore legge dalle colonne «costo» o «valore di carico» | `pmc`, «prezzo di carico», «prezzo medio di carico», «costo medio» |
| **Asset class** | La classe di un ribilanciamento (azionario, obbligazionario, monetario…): la assegna l'utente, non è la categoria fiscale | `classe` |
| **Secchiello** | Il capitale destinato a un obiettivo, con il suo profilo e il suo glide path (goals-based) | «bucket» |
| **Profilo** | Un'allocazione tipo del pianificatore (Preservazione … Azionario totale) con rendimento atteso, volatilità e quota azionaria | — |
| **Glide path** | Il calendario con cui la quota azionaria di un obiettivo terminante scende verso la scadenza, negli ultimi anni della finestra di de-risking | «de-risking» |
| **Drift e banda 5/25** | Lo scostamento di una classe dal peso target; si ribilancia oltre la banda, la minore tra 5 punti assoluti e il 25% del target | — |
| **Regime amministrato / dichiarativo** | Chi calcola e versa l'imposta: l'intermediario (amministrato, il perimetro del motore) oppure il contribuente in dichiarazione (dichiarativo, solo principi) | — |
| **Tasso di sostituzione** | Pensione / ultimo reddito, lordo o netto; il netto misura il tenore di vita | — |
| **Fabbisogno** | Quanto manca a chi dipende da un reddito se quel reddito si ferma per morte o invalidità totale: una stima su ipotesi dichiarate, non un capitale da assicurare | — |
| **Pensione indiretta** | La pensione ai superstiti di chi muore prima di essere in pensione (di reversibilità se era già pensionato) | «pensione ai superstiti» |
| **Pensione di inabilità** | La pensione di chi non può più svolgere alcun lavoro, in modo assoluto e permanente (art. 2 L. 222/1984); diversa dall'assegno ordinario di invalidità | — |

## Differenza chiave: zainetto fiscale

Il concetto di "zainetto fiscale" è centrale e non ha equivalente diretto USA. È il registro di minusvalenze pregresse custodito dall'intermediario in regime amministrato, con scadenza a 4 anni e regole asimmetriche di compensazione (vedi `skills/it-tax-optimization/references/etf-trap-redditi-capitale.md`). Chiudendo il rapporto non si perde: l'intermediario certifica le minus residue, che si usano su un altro rapporto con gli stessi intestatari o in dichiarazione fino alla scadenza originaria (art. 6 c. 5 D.Lgs. 461/97 → art. 306 c. 6 TU 2027, vedi `multi-intermediario.md`).

## Contribuire

Le regole fiscali italiane cambiano a ogni legge di bilancio: il calendario dei parametri da riverificare e lo stato dei marcatori sono nella sezione «Freshness fiscale». Quando la normativa cambia:
1. verificare il dato su **fonte primaria** (Normattiva, Gazzetta Ufficiale, circolari INPS, Agenzia delle Entrate, COVIP); le fonti secondarie servono a trovarla, non a confermarlo;
2. aggiornarlo in **tutte le copie** (`grep -rn` su `skills/`, `commands/` e README): le skill sono autosufficienti e duplicano alcuni dati;
3. aggiornare il marcatore della parte verificata nel formato esatto `Verificato: AAAA-MM` (il test lo cerca così), senza ringiovanire la data di un file verificato solo in parte;
4. eseguire `python tests/run_tests.py` e, se il dato compare in un Excel, `python scripts/ricalcola-excel.py FILE --in-place`.

## Release

Il repository segue il gitflow: le feature chiudono su `develop`, su `main` arrivano solo i release branch. Per pubblicare una versione:

1. Da `develop`, aprire un release branch e allineare la versione in `.claude-plugin/plugin.json` e `marketplace.json` (il test di igiene verifica che i due manifest coincidano, lo script di packaging che il tag coincida con `plugin.json`); aggiornare `PESI_MONDO` di `capitale-umano.py` dalla scheda MSCI ACWI del mese, con il suo marcatore (e il test che ne fissa pesi e data); in `CHANGELOG.md` la sezione «Non rilasciato» diventa «vX.Y.Z (data)», e un test verifica che la voce della versione del manifest ci sia.
2. Pull request del release branch su `main`; la CI (`tests` + `validate`) deve essere verde.
3. Dopo il merge, tag `vX.Y.Z` su `main` e push del tag. Il workflow `release.yml` rifiuta un tag diverso dalla versione del manifest, esegue la suite **completa, freshness inclusa** (non si rilascia con dati normativi scaduti), costruisce lo zip e crea la GitHub Release con le note generate dai commit.
4. Merge back di `main` su `develop`.

Il workflow si può avviare a mano senza tag (Actions → release → Run workflow): costruisce lo zip come artifact del run senza creare la release, utile per collaudarlo.

## Licenza

Apache-2.0: il testo è in [LICENSE](LICENSE), l'attribuzione all'upstream e le modifiche sono in [NOTICE](NOTICE). Entrambi i file entrano nello zip di release. Il progetto è nato come fork del plugin `wealth-management` di anthropics/financial-services (commit `ef165e4160`), ma skill, comandi, script ed Excel sono stati riscritti da zero per la fiscalità italiana: il confronto con l'upstream non trova righe di testo in comune.

## Disclaimer (di nuovo, perché conta)

Questo plugin produce **bozze di analisi fiscale personale**. Non è consulenza professionale. L'autore e gli eventuali contributor non si assumono responsabilità per decisioni operative basate sull'output. Verificare sempre con il proprio commercialista e con il portale dell'intermediario.