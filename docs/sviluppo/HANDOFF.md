# Passaggio della sessione di sviluppo — 01/01/2027

Documento per riprendere lo sviluppo in un'altra sessione (Claude Code in cloud o su un'altra macchina). Sostituisce la versione del 07/11/2026, che si fermava alla 0.12.0, e prima ancora quella del 24/10/2026; i §§ 2.1-2.8 restano la storia della 0.11.0 e di T13, il § 2.9 copre i temi entrati dopo, il § 3 è lo stato di fine ondata 1, e il § 1 porta in testa l'aggiustamento dei target dell'ondata 4 (finito e revisionato, con la pull request #85 su `develop`), poi la prima parte dell'ondata 3 (calibrazione e rendimenti non USA), unita a `develop` il 31/12/2026, con i suoi seguiti e la forchetta sulla quota permanente (anch'essi su `develop`), la parte dell'ondata 4 sulla protezione e la storia di prima; cosa fare adesso è nei §§ 3.2, 3.3 e 3.4. Tutto ciò che serve è nel repository: questo file, `ROADMAP.md`, `docs/audit-2026-10.md` e i dati in `docs/sviluppo/`.

## 1. Dove siamo

- **Stato al 2/1/2027, dopo la 0.15.0: due difetti dalla prima revisione su dati veri**, corretti su `develop` con la PR #89 (merge commit `ec6ab57`) e in rilascio come 0.15.1 (branch di sessione verso `main`; il tag lo dà il proprietario): la tabella dell'allocatore si allinea anche con nomi oltre i 22 caratteri; una riserva permanente già piena esce dal Monte Carlo degli obiettivi come «già coperta oggi» (`coperto_oggi` nel JSON, numeri della simulazione invariati) e il cruscotto non la conta nella probabilità minima degli essenziali. I dati che li hanno mostrati sono personali e stanno in un altro repository: qui i test usano numeri inventati. Suite: 329 test. Skill: it-pianificazione-obiettivi 0.32, it-revisione 0.16.
- **Stato al 2/1/2027: 0.15.0 rilasciata.** PR #86 su `main` (merge commit `08d625e`), tag `v0.15.0` dato dal proprietario, `release.yml` (run 53285035209) verde con la GitHub Release e lo zip, merge back con la PR #87 (`f8f9e53`). Il workflow `progetto` con `pull_request` parte, ma con il token rigenerato dal proprietario il 2/1/2027 fallisce ancora con `unknown owner type`: il token è valido, ma `gh project item-add` vuole anche gli scope `read:org` e `read:discussion` (lo ha detto il run della PR #88); il workflow ora chiama GraphQL, a cui basta `project`, da verificare alla prossima issue o PR aperta. Quanto segue è lo stato della vigilia. Il proprietario ha deciso (decisione 8 della ROADMAP) di rilasciare subito tutto `develop` come 0.15.0 e ha confermato che il canale di installazione è il marketplace `wm-it` del repository. Sul branch di sessione `claude/project-thread-aox9qc`, partito da `develop` a `83cca2b`, ci sono i seguiti minori e il bump: `--set` rifiuta funzioni, classi e moduli in `applica_override` del motore (prima `--set json=0` dava un traceback e `--set main=0` passava in silenzio); `aggiustamento-target.py` riporta `R_F` e `NU_PENSIONE` della lente nel report e in `lente` nel JSON; `PESI_MONDO` dalla scheda MSCI ACWI del 30/11/2026; la citazione del comunicato in GU n. 252 nei due Excel (solo `sharedStrings.xml`, nessuna formula). Suite: 326 test. Il branch fa da branch di rilascio verso `main`; il tag `v0.15.0` lo dà il proprietario, poi il merge back. Rimandato: la dichiarazione dei dati d'esempio del glide path nel cruscotto (vuole una spec: riguarda tutti i lettori del pianificatore). Il workflow `progetto`: sulle pull request non partiva (`startup_failure`) perché dal 2/12/2026 GitHub blocca `pull_request_target` nei repository pubblici senza una policy che lo ammetta, e con la policy aggiunta dal proprietario l'1/1/2027 la PR #86 è finita ancora in `startup_failure`: il workflow ora usa `pull_request` (le PR da un fork sono saltate), da verificare alla prossima PR aperta; sulle issue parte e fallisce con `unknown owner type`, cioè il token `PROJECT_TOKEN`, che va rigenerato dal proprietario. In una sessione cloud nuova il pacchetto Python di Playwright può mancare: `pip install playwright==1.55.0` (la versione di `tests.yml`), senza `playwright install`.
- **Stato all'1/1/2027, ondata 4: aggiustamento dei target dal capitale umano** (issue #74). Sviluppato sul branch `claude/dazzling-fermi-p2llx1`, ripartito da `develop` a `3d27c2e`: i sei task e la revisione finale sono fatti, la pull request su `develop` è la #85 (1/1/2027, CI verde); nulla è rilasciato. Il proprietario ha deciso la postura e approvato la spec l'1/1/2027 (decisione 7 della ROADMAP).
  - **Che cosa è stato costruito**: `aggiustamento-target.py`, che dai JSON di `glidepath-obiettivi.py` e `capitale-umano.py` mostra accanto ai target invariati la quota azionaria che compenserebbe lo scarto da un lavoro neutro, con gate e tetti diversi nei due versi, euro scoperti, sensibilità e avvisi; il comando `/aggiustamento-target`, l'opzione nello Step 8, la reference `aggiustamento-target.md`, il richiamo in it-revisione; `priorita` e `dati_esempio` nel JSON del glide path. Lente, motore, ribilanciamento e cruscotto non sono stati toccati. Skill: it-pianificazione-obiettivi 0.30, it-revisione 0.15.
  - **Come è stata eseguita**: spec `docs/sviluppo/specs/2027-01-01-ondata-4-aggiustamento-target-design.md`, piano `docs/sviluppo/piani/2027-01-01-ondata-4-aggiustamento-target.md`, sei task, ognuno con la sua revisione. I primi cinque (`d0879b4`, `8b2de0c`, `4f83af9`, `e264aaf`, `0beb9ae`) hanno avuto ciascuno una revisione con contesto fresco: i primi due puliti salvo rilievi minori, gli altri tre conformi alla spec ma con test e testi da correggere. Correzioni nei commit `03ae17b` e `781517c`, riesaminate l'1/1/2027: rilievi tutti risolti, nessuna rottura nuova grave o importante. Il sesto (`7e23065`) approvato con tre rilievi minori. Revisione finale dell'intero branch l'1/1/2027: «pronto dopo le correzioni», nessun rilievo grave, tre importanti (punti ricopiati su un portafoglio più grande di quello del pianificatore, una frase che si contraddiceva, il verbale non chiuso) e alcuni minori, corretti salvo le asserzioni su costanti, lasciate come guardia: codice e test nel commit `a1c7ab4`, documenti nel commit che lo segue. Riesame mirato di queste correzioni l'1/1/2027: rilievi tutti risolti, nessuna rottura nuova grave o importante, tre residui minori rimandati (nel verbale). Verbale e mutanti in `docs/sviluppo/revisioni/esito-ondata-4-aggiustamento.json`.
  - **Suite**: 324 test. Che cosa resta è nel § 3.4.
- **Stato al 31/12/2026, quota permanente: la forchetta 20%-40%.** È su `develop` con la PR #83 (merge commit `cdddd9c`, 31/12/2026); nulla è rilasciato. Dopo quel merge il job `test-windows` è fallito su `develop` per un timeout: `--tabella-test` impiegava 25 secondi su Linux e più di 60 su Windows; ora ne impiega meno di uno, con la stessa tabella. La correzione è su `develop` con la PR #84 (merge commit `3d27c2e`, 31/12/2026), con la CI verde. Il workflow `progetto` (aggiunta al Project) fallisce dal 29/12/2026 per il token o la sua configurazione: resta al proprietario. Il proprietario ha scelto la forchetta il 31/12/2026: `importa-previdenza.py` dà l'indicazione per `sigma_h` al 20% e al 40% (`QUOTA_PERMANENTE_ALTA`), il parametro pronto resta quello al 20% e nessun numero di prima cambia; due chiavi nuove nel JSON. L'estremo alto non scende mai sotto la quota (nessun errore incrociato con `--set`), e la nota cita 20% e 40% come valori delle fonti solo quando sono le quote usate. Versioni delle skill invariate (it-pianificazione-obiettivi 0.29, it-pianificazione 0.17). Suite: 294 test.
- **Stato al 31/12/2026, seguiti dell'ondata 3, prima parte.** Sono **uniti a `develop` con la PR #82** (merge commit `0fcbc6f`, 31/12/2026; issue #81 chiusa) e **non rilasciati**. Che cosa cambia: il cruscotto rifiuta i JSON ottenuti con una serie propria, anche attraverso `--from`; `--json -` è un errore dove il JSON su stdout non è previsto, anche in cruscotto e ribilanciamento, e nessuno script scrive più un file di nome «-»; una copia della serie del plugin si riconosce dai dati; una serie risalvata da un Excel italiano si legge; errori chiari per un `FILE_STORICO` che non è testo e per `--json` dell'importatore; una sola definizione dell'inflazione per decumulo e ponte; le durate Eurostat rilette. it-revisione passa a 0.14 e it-rebalance a 0.9; it-pianificazione-obiettivi e it-pianificazione restano a 0.29 e 0.17. Suite: 290 test. Esito nella chiave `seguito` di `docs/sviluppo/revisioni/esito-ondata-3-calibrazione.json`; che cosa resta è nel § 3.3.
- **Stato al 31/12/2026, ondata 3, prima parte: calibrazione e rendimenti non USA.** È **unita a `develop` con la PR #80** (merge commit `817aefb`, 31/12/2026, CI verde anche su Windows) e **non rilasciata**. Il proprietario ha diviso l'ondata il 30/12/2026: le voci 3.1, 3.2, 3.4 e 3.5 non dipendono dalle circolari INPS e sono qui; NASpI (3.3) e parametri 2027 (3.6) restano per febbraio 2027 e tengono aperta la issue #71. I seguiti dell'ondata 4 (issue #77, chiusa) sono su `develop` con la PR #79 (merge commit `5fa14e4`, 29/12/2026).
  - **Che cosa è stato costruito**: `p_u` e `sigma_h` dei profili del capitale umano ricalibrati su ISTAT e GRID, con la natura di ogni parametro nel CSV e il suo marcatore; la misura di `R_F` con le fonti BCE (il default resta 1%); `importa-rendimenti.py`, che porta nella cartella di lavoro una serie azionaria non USA della libreria di French; i quattro script con `FILE_STORICO` che dichiarano la serie letta. **I percentili della lente cambiano** (al più 0,76 punti sui due esempi) e con `privato_stabile` anche il capitale umano: tabelle in «Output cambiati» del CHANGELOG. Skill: it-pianificazione-obiettivi 0.29, it-pianificazione 0.17.
  - **Come è stata eseguita**: spec `docs/sviluppo/specs/2026-12-30-ondata-3-calibrazione-design.md`, piano `docs/sviluppo/piani/2026-12-30-ondata-3-calibrazione.md`, cinque task, ognuno con un esecutore e un revisore con contesto fresco; fonti rilette nel registro `docs/sviluppo/revisioni/verifica-fonti-ondata-3.md`. Mutanti in `docs/sviluppo/revisioni/esito-ondata-3-calibrazione.json`; l'esito della revisione finale dell'intero branch, con le correzioni e il loro riesame, è nella chiave `revisione_finale` dello stesso file.
  - **Suite**: 280 test in `tests/run_tests.py` alla PR #80.
- **Stato al 29/12/2026, ondata 4, parte sulla protezione.** È **unita a `develop` con la PR #78** (merge commit `cd4873d`, 29/12/2026; issue #73 chiusa) e **non rilasciata**: la 0.16.0 non è uscita, il manifest dice ancora 0.14.0 e le voci sono nella sezione «Non rilasciato» del changelog. Il branch di sessione `claude/dazzling-fermi-p2llx1` è stato cancellato su GitHub dopo il merge e ricreato da `develop` per i rilievi rimandati (issue #77). L'ondata 3 a quella data non era cominciata (vedi sopra), e l'aggiustamento dei target dell'ondata 4 aspettava la decisione sulla postura, presa l'1/1/2027 (vedi sopra). Lo stesso giorno, con la PR #76 (merge commit `1627ac6`), è entrata su `develop` l'igiene della suite (issue #72).
  - **Che cosa è stato costruito**: `fabbisogno-protezione.py` in it-pianificazione-obiettivi (fabbisogno in caso di morte e di invalidità totale anno per anno, in due misure, con la forma della copertura, lo scoperto e il conto della detrazione dei premi); tre reference (`fabbisogno-protezione.md`, `superstiti-e-invalidita.md`, `polizze-rischio.md`) con il verbale delle fonti; il comando `/protezione`; lo Step 9 della skill; la sezione «Protezione» del cruscotto; il confronto del fabbisogno tra due revisioni, con il contratto di input e il template di it-revisione; la sezione nella versione anonimizzata, con gli importi in indice e senza il conto fiscale. Skill: it-pianificazione-obiettivi 0.27, it-pianificazione 0.16, it-revisione 0.12, it-tax-optimization 0.12; dopo la issue #77, it-pianificazione-obiettivi 0.28 e it-revisione 0.13.
  - **Come è stata eseguita**: spec `docs/sviluppo/specs/2026-12-29-ondata-4-protezione-design.md`, due piani (`docs/sviluppo/piani/2026-12-29-ondata-4-protezione-modello.md` e `docs/sviluppo/piani/2026-12-29-ondata-4-protezione-cruscotto.md`), quindici task, ognuno con un esecutore e un revisore con contesto fresco (la sola documentazione di chiusura è passata dalla revisione finale). Poi una revisione finale dell'intero branch (nessun rilievo critico, due importanti), una sola passata di correzioni e un riesame mirato, che le ha accettate. Il workflow `review-tema-roadmap.js` non è stato lanciato. Esito e mutanti in `docs/sviluppo/revisioni/esito-ondata-4-protezione.json`.
  - **Suite e branch**: 257 test in `tests/run_tests.py` dopo la issue #77 (253 alla PR #78). Il branch dell'ondata partiva da `develop` a `1627ac6`; quello della #77 parte da `cd4873d`.
- **Stato al 30/11/2026, fine dell'ondata 2.** Dopo il rilascio della 0.13.0 il proprietario ha chiesto di pianificare e portare a termine l'ondata 2 (capitale umano, il modello). Spec `docs/sviluppo/specs/2026-11-30-ondata-2-capitale-umano-design.md`, due piani: `docs/sviluppo/piani/2026-11-30-ondata-2-volatilita.md` (in `importa-previdenza.py`: tabella del FOI senza tabacchi, massimale ricavato dal valore di legge del 1996, sezione «VOLATILITÀ DEL REDDITO» con l'indicazione per `sigma_h` e il suo intervallo) e `docs/sviluppo/piani/2026-11-30-ondata-2-nucleo.md` (in `capitale-umano.py`: `persone` accanto a `persona`, le cinque diagnosi sul nucleo, la riga «il reddito si ferma»; nel cruscotto i campi `capitale_umano.n_persone` e `confronto.nucleo_cambiato`). Pull request #67 del branch di sessione `claude/amazing-noether-l4w4u2` su `develop`, unita il 30/11/2026 (merge commit `9cc0ef0`) con la CI verde. **0.14.0 rilasciata il 01/12/2026**: `release/0.14.0` da `develop` (manifest, changelog, README, ROADMAP; scheda MSCI ACWI ricontrollata, è ancora quella del 30/10/2026), PR #68 su `main` (merge commit `50f82d3`) con la CI verde, merge back di `main` su `develop` con la PR #69 (merge commit `fed7b8f`), tag `v0.14.0` dato dal proprietario su `50f82d3`, `release.yml` (run 46599948491) verde con la GitHub Release e lo zip di 93 file (manifest 0.14.0). Dalla sessione cloud il tag resta respinto: oltre al push con git, il proxy respinge anche la creazione dalle API (`POST git/tags` e `POST git/refs`), e l'avvio manuale di `release.yml` è negato dai permessi della sessione; al prossimo rilascio il tag lo dà di nuovo il proprietario. La prossima versione è la 0.15.0 (ondata 3, da febbraio 2027); il changelog riparte da una sezione «Non rilasciato» al primo merge. Restano da cancellare, dal proprietario, `release/0.14.0` e il branch di sessione dopo il merge.
- **Come è stata eseguita l'ondata 2.** Dieci task, ognuno con un esecutore e un revisore con contesto fresco, in una copia di lavoro separata; una revisione finale dell'intero branch e una sola passata di correzioni, con un riesame mirato (esito in `docs/sviluppo/revisioni/esito-ondata-2.json`). Due cose da sapere: (1) la prima stesura della spec stimava sulla persona la parte permanente della volatilità; il revisore della spec ha mostrato con una simulazione che con 10-30 anni di estratto non si distingue da zero, e il proprietario ha scelto l'osservata moltiplicata per la quota permanente di letteratura (spec §4.1, con la tabella della prova); (2) la revisione finale ha trovato che un anno con NASpI arriva a 52 settimane per le settimane figurative e gonfiava la stima: ora un anno con una riga di disoccupazione è escluso, riconosciuto dal testo del tipo di contribuzione (`TIPI_DISOCCUPAZIONE`). Nel repository non c'è un estratto vero: **le etichette reali vanno controllate dal proprietario sul proprio estratto** (riga «Anni esclusi» del report).
- **Stato al 14/11/2026, fine dell'ondata 1.** Il proprietario ha deciso un programma di completamento delle voci rimaste aperte (spec `docs/sviluppo/specs/2026-11-14-completamento-roadmap-design.md`: cinque ondate, tre rilasci). Le ondate 0 e 1 sono fatte sul branch di sessione `claude/amazing-noether-l4w4u2`, con tre piani: `docs/sviluppo/piani/2026-11-14-ondata-0-dati-pubblicati.md` (coefficienti 2027-2028, tasso di capitalizzazione 2026, pesi MSCI ACWI, tabella dei dati normativi vincolata da un test), `docs/sviluppo/piani/2026-11-14-ondata-1-look-through.md` (regioni, ISIN dei titoli, valuta di denominazione) e `docs/sviluppo/piani/2026-11-14-ondata-1-cruscotto.md` (archivio delle revisioni, confronto con la precedente, versione anonimizzata). Nessuna pull request è aperta: la apre il proprietario o la chiede. Skill: it-pianificazione-obiettivi 0.25, it-revisione 0.10, it-rebalance 0.8, it-pianificazione 0.14, it-pianificazione-autonomi 0.6, it-tax-optimization 0.11; il numero dei test, vincolato, è nel README. La PR #63 del branch di sessione è stata unita su `develop` il 30/11/2026 (merge commit `434d330`), dopo una revisione del codice che ha trovato reversibile la versione anonimizzata (correzioni nei commit `f0d2291` e `4745e18`). **0.13.0 rilasciata il 30/11/2026**: PR #64 di `release/0.13.0` su `main` (merge commit `2af34f2`), tag `v0.13.0` dato dal proprietario, `release.yml` (run 46509053352) verde con la GitHub Release e lo zip di 92 file (manifest 0.13.0, con LICENSE, NOTICE e CHANGELOG.md), merge back di `main` su `develop` con la PR #65. Su origin restano solo `main` e `develop`. La versione successiva, la 0.14.0 con la sola ondata 2, è stata rilasciata il 01/12/2026 (primo punto di questo paragrafo); il changelog riparte da una sezione «Non rilasciato» al primo merge. Il job `suite` della CI è fissato su `ubuntu-24.04` finché la versione fissata di Playwright non supporta la 26.04.
- **Come è stato eseguito.** L'ondata 0 in linea, con una revisione finale (correzioni nel commit `9941602`). Il look-through e il cruscotto con un esecutore e un revisore per ogni task e una revisione finale dell'intero piano; le correzioni del look-through sono nel commit `d496186`, le correzioni della revisione finale del cruscotto sono nel commit «fix: correzioni dalla revisione finale del cruscotto (T17)».
- **0.11.0 rilasciata il 24/10/2026**: PR #50 su `main` (merge commit `24e0cf1`), merge back su develop (PR #51), tag `v0.11.0` dato dal proprietario e GitHub Release con lo zip pubblicata da `release.yml` (run 40123407611): zip di 79 file con LICENSE, NOTICE e CHANGELOG.md, versione 0.11.0 nel manifest, estratto e validato con `claude plugin validate --strict`. Dalla sessione cloud il push dei tag è respinto con un 403 dal proxy GitHub, mentre i branch passano: al prossimo rilascio il tag lo dà di nuovo il proprietario, con `git tag -a vX.Y.Z <merge commit su main> -m vX.Y.Z && git push origin vX.Y.Z`, senza creare prima la release dall'interfaccia (il passo `gh release create` del workflow fallirebbe). Prima del tag, `release.yml` si collauda su `main` con l'avvio manuale.
- Dentro la 0.11.0, dopo la 0.10.0 del 22/10/2026: PR #37-#40 (verifiche alle fonti, LibreOffice in CI, aliquota mista), PR #42 (stato dopo la 0.10.0), T9 in quattro PR (#43-#46: interfaccia comune degli script, lettore unico del pianificatore, catena `--json` → `--from`, input da file, «Dove lavorare», vocabolario), T12 (#47: test che vincolano i numeri), T14 (#48: description, CHANGELOG.md, comandi alias, manifest `--strict`, indici) e la pre-pubblicazione (#49: rilettura degli output, prove di installazione, verifiche alle fonti). Ogni tema ha la sua revisione avversariale, con gli esiti in `docs/sviluppo/revisioni/` (esito-t9a, esito-t9bcd, esito-t12, esito-t14).
- **0.12.0 rilasciata il 7/11/2026**: PR #60 di `release/0.12.0` su `main` (merge commit `9119a7a`), tag `v0.12.0` dato dal proprietario, `release.yml` (run 42378501167) verde con la GitHub Release e lo zip di 92 file, merge back di `main` su `develop` con la PR #61. Su origin restano solo `main` e `develop`. La prossima versione è la 0.13.0; il changelog riparte da una sezione «Non rilasciato» al primo merge. Contenuto della 0.12.0, in ordine di merge su `develop`:
  - T13 con la PR #54 (24/10/2026). Riscatto della laurea (F055): `riscatto-laurea.py` nella catena `--json` → `--from` e sezione in `previdenza-obbligatoria.md`. Casi frequenti del freelance (F063): rivalsa del 4%, saldo e acconti del secondo anno, eccedenza LM49 → RP21. Esito della revisione in `docs/sviluppo/revisioni/esito-t13b.json`.
  - T15 capitale umano con le PR #55 e #56 (25/10/2026): `capitale-umano.py`, profili, reference, comando `/capitale-umano`, Step 8 di it-pianificazione-obiettivi, integrazione in it-revisione; le correzioni della revisione finale sono nei commit `9772053` e `cfac020`.
  - T17 cruscotto grafico con la PR #57 (25/10/2026): `ribilanciamento-multibroker.py --json`, `genera-cruscotto.py`, `cruscotto.html`, test in Chromium con Playwright obbligatori nel job `suite`, passo 6 di it-revisione e comando `/cruscotto`.
  - T16 importatore della composizione degli ETF con la PR #58 (aperta il 25/10, merge l'1/11/2026): `importa-composizione-etf.py`, reference `composizione-etf.md`, `capitale-umano.py --composizione` sui due formati; esito della revisione in `esito-t16a.json`.
  - Ogni tema ha spec e piano in `docs/sviluppo/specs/` e `docs/sviluppo/piani/` (file datati 2026-10-25).
- Suite: `@test` in `tests/run_tests.py`; il conteggio è nel README, vincolato da un test di igiene. Freshness: nessun marcatore scade prima del 2027-06.
- Il repository è **pubblico** dal 24/10/2026, per decisione del proprietario, con un ruleset su `main` e `develop`: niente cancellazione né force push, check obbligatori `test` e `validate`. L'icona del plugin non si aggiunge (decisione del proprietario, 24/10/2026).
- **Branch remoti**: all'1/11/2026 su origin restano solo `main` e `develop`; i branch dei temi fino alla PR #58 sono stati cancellati dal proprietario. Dalla sessione cloud la cancellazione resta negata (il proxy GitHub risponde 403 a `git push origin --delete` e a `DELETE /git/refs`), quindi ogni branch di sessione va cancellato dal proprietario dopo il merge, oppure con Settings → General → «Automatically delete head branches».

## 2. Cosa resta: le voci verificate

### 2.1 Incoerenze documentali, da chiudere per prime

Chiusa dalla PR #42 (24/10/2026): `--anonimo` e «Privacy» spuntati; «Stato al 24/10/2026» e sezione «Non rilasciato» del changelog con le PR #37-#40; un solo conteggio dei test nel README vincolato da `t_conteggio_test` (storico del changelog escluso); «Errori noti» aggiornato; `freshness.yml` e `release.yml` su Python 3.11 con `t_python_workflow` che li tiene nella matrice; branch protection rinviata a dopo la pubblicazione; frasi superate del README corrette (zip con LICENSE e NOTICE, prova di installazione del 21/10/2026, niente «smoke test»); `t_marketplace` confronta anche `version` (l'assert di F061); «Linea di taglio e rilascio della 0.11.0» e regola Gitflow generica in ROADMAP.

### 2.2 T9 — interfaccia degli script e flusso dati (P1, XL)

Il primo sottopunto di `ROADMAP.md:143-146` (helper) è fatto nella PR #43 salvo `--from`; restano gli altri tre. Fatto in anticipo: F005 (CSV ancorato a `__file__`), rendimento zero in ponte (parte di F056), `--set` con refuso respinto (`motore_bootstrap.py:154-156`), `valida()` del ribilanciamento (T7), argparse solo in `importa-estratto-broker.py`.

- **F056 helper CLI.** Fatto nella PR #43 (T9a): `cli()`, `errore()`, `configura_stdout()`, `numero()`/`euro()`/`pct()` in `motore_bootstrap.py` (copie identiche, `t_sincronia`); adottati nei 13 script (i tre delle skill senza motore usano argparse e lo stesso `reconfigure`); test `t_cli_help` (`--help` → rc 0, flag ignoto → rc 2, dati mancanti → rc 1), `t_cli_utf8` (cwd esterna e console cp1252), convenzione 0/1/2 nel README («Convenzioni degli script»). Resta `--from` (F027, PR (c)).
- **F028 lettore unico del pianificatore.** Fatto nella PR #44 (T9b): `leggi_pianificatore(path)` in motore_bootstrap, usato dai quattro script; foglio mancante, importo come testo, profilo ignoto e orizzonte non intero → `ERRORE:` con rc 1; profilo con casefold; target vuoto → None (il glide path lo tiene, Monte Carlo e allocatore lo escludono dicendolo); righe incomplete scartate col motivo; `coperto` e stato «✓ già coperto» nell'allocatore; avviso sul modello dentro il plugin; test `t_lettore_pianificatore` (otto workbook limite, tre mutanti). Attenzione ai `__pycache__` quando si provano mutanti della stessa lunghezza nello stesso secondo: il bytecode resta quello vecchio (usare `python -B` o cancellare le cache).
- **F027 `--from`.** Fatto nella PR #45 (T9c): `carica_da_json` e `--from FILE` (ripetibile, letto prima di `--set`) in `cli()`; catena importa-previdenza `--json` → proiezione-inps → montecarlo-pensione → netto-pensione e ponte-pensione, con le mappe chiavi → costanti in testa a ogni `main()` e in `--help`; `--json` su glidepath e montecarlo-obiettivi; `t_catena_previdenziale` (stessi numeri lungo la catena, precedenza, JSON estraneo → rc 1) e `t_json_obiettivi`; SKILL di it-pianificazione (Step 1 e nota della pipeline) riscritte: la promessa ora è vera.
- **F033 input esterno.** Fatto nella PR #46 (T9d): `genera-ips.py --dati ips.json` (chiavi del blocco DATI, schema nella SKILL di it-revisione, avviso «dati di esempio» senza), `ribilanciamento-multibroker.py --dati piano.json --zainetto importatore.json --out DIR` (schema nella SKILL di it-rebalance; lo zainetto dal JSON dell'importatore via `analisi.per_broker[].zainetto_26_equivalente`); test `t_dati_ips` e `t_dati_ribilanciamento`.
- **F026 vocabolario.** Fatto nella PR #46: `categoria_fiscale` con i quattro valori dell'importatore è il nome canonico (README «Input richiesto» con `broker` nei due CSV, SKILL di it-rebalance, colonna del CSV degli ordini); il ribilanciamento accetta e normalizza i sinonimi (`tipo_fiscale`, `tipo`, `classe`, `plus_minus`, `controvalore`, forme brevi) e rifiuta `reddito_capitale_irpef` e `da_classificare` con il motivo; «Glossario» di dieci termini nel README; test `t_lessico`.
- **F059 «Dove lavorare» e F058.** Fatto nella PR #46: sezione in ogni SKILL.md con `${CLAUDE_SKILL_DIR}` (sostituito nel corpo della skill: documentazione ufficiale, pagina skills, «Available string substitutions», letta il 24/10/2026) e `${CLAUDE_PLUGIN_ROOT}` nei command (plugins-reference, «Environment variables»: le variabili non arrivano ai processi del tool Bash, vanno scritte nel markdown), `${user_config.cartella_lavoro}` con `userConfig` di tipo directory e default in `plugin.json` (resta da verificare dal proprietario come Cowork tratti `userConfig`: la documentazione non lo dice); invocazioni a nome nudo sostituite; ricalcolo da riga di comando condizionale in it-revisione; test `t_dove_lavorare`.
- **F031 contratto di input di it-revisione.** Fatto nella PR #45: tabella «Contratto di input» (dominio → script `--json` → campo → cella del cruscotto) in `skills/it-revisione/SKILL.md`; `template-revisione.md` rimanda agli script; `ROADMAP.md` spuntata.

### 2.3 Windows, encoding e formati italiani (pre-pubblicazione, insieme all'helper di T9)

Chiusa dalla PR #43 (T9a): UTF-8 forzato su stdout e stderr in ogni script, negli `scripts/` e nel runner; `open()` sempre con encoding (test `t_cli_utf8` lo controlla su assets, scripts e tests); `relpath` con `/`; job `test-windows` su `windows-latest` (Python 3.11, senza LibreOffice); `trova_soffice()` con i percorsi di Windows; `numero()`, `euro()` e `pct()` al posto di circa 110 format spec anglosassoni, con `t_formati_italiani` che vieta `{x:,.0f}` e `{x:.1%}` nei sorgenti e `€ 1,234` o `7.0%` negli output; CSV degli ordini con `;`, virgola decimale e BOM (`t_csv_italiano`); i «parametri pronti» di importa-previdenza restano letterali Python (`36_000`). Le voci «Windows ed encoding» e «Formati italiani» di ROADMAP sono spuntate.

### 2.4 T12 — test e CI che vincolano i numeri (P1, L)

Chiusa dalla PR #47 (T12): struttura uniforme e valori sentinella dei 6 xlsx dopo il ricalcolo, `--json` degli script previdenziali con valori chiusi sui default, `t_allocatore` sul JSON, rami avanzati (curvatura, buffer, `coeff_vigente` interpolato, sensibilità monotona), fixture con BOM, unità ed `xmlns`, tabella strumenti ↔ test nel README generata da `--tabella-test`, verbali esito-t2, esito-t3, esito-t13 ed esito-t12 con i 4 mutanti di F032 rieseguiti e uccisi.

### 2.5 T14 — authoring, documentazione e packaging (P2, M)

Chiusa dalla PR #48 (T14), salvo l'icona (§ 2.8): description entro 1.024 caratteri e quotate, `metadata.version` per skill, «Note per l'iterazione» e storico del README in `CHANGELOG.md` (anche nello zip), comandi come alias (`disable-model-invocation`, `argument-hint`, `$ARGUMENTS`), `upstream` in `metadata` e `claude plugin validate . --strict` nella CI, indici nelle 21 reference da 100 righe in su, README con `claude plugin update`, auto-update e `--scope`, IPS con titolo e lingua it-IT. F058 era già chiuso dalla PR #46. Costo di contesto sempre caricato: da circa 4.350 a circa 3.050 token (`claude plugin details`, verbale delle prove di installazione).

### 2.6 Pre-pubblicazione, voci di giudizio

Chiusa dalla PR #49, salvo le due prove che richiedono il proprietario:

- **Rilettura degli output operativi**: verbale in `docs/sviluppo/verbale-rilettura-output-2026-10-24.md`. OPZIONE e tetto dei €5.300 conformi al gate; corretti il CSV degli ordini (categoria del vocabolario, dati d'esempio dichiarati nella NOTA, percorso di `--out`), l'IPS d'esempio (avviso in copertina), l'intestazione dell'importatore e la postura delle leve previdenziali (scenari, non raccomandazioni), che stava solo nei comandi diventati alias.
- **README coerente con un repository pubblico**: aggiornamenti, `--scope`, opzione della cartella di lavoro e CHANGELOG nelle PR #48 e #49.
- **Prove di installazione**: verbale in `docs/sviluppo/verbale-installazione-2026-10-24.md` (via locale, via GitHub con le credenziali della sessione, `--config` e `/plugin configure`, script dalla copia in cache, zip estratto e validato con `--strict`). **Restano al proprietario**, con i passi nel verbale: l'installazione da un account senza accesso, possibile solo dopo la pubblicazione, e l'upload dello zip in Cowork.

### 2.7 Verifiche alle fonti rimaste

Fatte nella PR #49:

- **Art. 11 D.Lgs. 252/2005**: commi 3, 3-bis, 3-ter, 3-quater, 3-quinquies, 4, 4-bis, 4-ter, 6-bis e 6-ter riletti su Normattiva il 24/10/2026, con le decorrenze del c. 202 L. 199/2025 come modificato dal DL 62/2026 (1/7/2026; 31/10/2026 per la frazionata) e le corrispondenze 2027 dell'art. 258 D.Lgs. 117/2026 (c. 5 per il 6-bis). **Delibera COVIP del 25/6/2026**: il sito COVIP risponde 403, ma il testo è in GU Serie Generale n. 155 del 7/7/2026 (atto 26A03313), letta il 24/10/2026 su gazzettaufficiale.it (la revisione di T14 l'ha segnalato). Confermati non combinabilità, irrevocabilità salvo conversione in vitalizia, revoca prima del primo importo, niente RITA né anticipazioni con lo switch di comparto ammesso, non cumulo con una RITA in corso, transitorio non oltre il 31/12/2026; corretto «non si versa più»: si versa ancora il TFR di un nuovo rapporto di lavoro, come posizione distinta (par. 4). I vincoli sono dentro il marcatore, separati da quelli di legge; un test lo vincola.
- **Certificates**: l'art. 68 c. 5 TUIR (Normattiva, 24/10/2026) somma tra loro i redditi delle lettere c, c-bis, c-ter, c-quater e c-quinquies dell'art. 67, escluse le plus di partecipazioni in Stati a fiscalità privilegiata del c. 4. I certificates stanno di norma nella lett. c-quater, ma è un'interpretazione: non c'è una risoluzione AdE specifica (la 72/E/2010 riguarda gli ETC), e un certificato a capitale protetto al 100% può essere un titolo similare alle obbligazioni con proventi di capitale (art. 44 c. 2 lett. c n. 2 TUIR, dal 2027 art. 46 c. 2 lett. b n. 2, letti su Normattiva). In `it-tax-optimization` e in `genera-ips.py` la norma sta nel marcatore, l'interpretazione fuori.
- DM 21/02/2013 (Tobin tax) e probabile refuso dell'art. 306 c. 6 D.Lgs. 117/2026: invariati, in «Da verificare» della mappa fino ai correttivi; rivedere con la legge di bilancio 2027.
- Rimando a `ponte-pensione.py` in `mercati-e-correlazione.md` (esito-t8, nota 3): fatto.

### 2.8 Decisioni del proprietario

Prese tutte il 24/10/2026, dopo la 0.11.0:

- **Visibilità**: il repository è pubblico (decisione 2 di `ROADMAP.md`).
- **Branch protection**: un ruleset su `main` e `develop`.
- **T13**: riscatto della laurea (F055) e casi frequenti del freelance (F063), fatti con la PR #54. Per il riscatto, oltre la proposta dell'audit («solo sezione e `--set`»), c'è lo script `riscatto-laurea.py`.
- **Icona del plugin**: non si aggiunge. L'avviso ICON_MISSING di `claude plugin validate --strict` resta, e non cambia l'esito.

### 2.9 Dopo T13: T15, T17 e T16 (25/10-01/11/2026)

Tre temi «da decidere» della ROADMAP sono stati decisi e fatti, ognuno con spec → piano → implementazione in TDD → revisione finale, nello stesso branch:

- **T15 capitale umano** (PR #55 e #56): la lente diagnostica di Ibbotson, Milevsky, Chen e Zhu (2007). Cinque diagnosi (bilancio totale, esposizione azionaria finanziaria contro totale, proiezione con fascia Monte Carlo, sovrapposizione settoriale contro i pesi dell'MSCI ACWI, sensibilità); sei profili in `profili-capitale-umano.csv` con la natura di ogni valore; catena `--from` dai JSON di proiezione INPS, netto e glide path; it-revisione ne legge esposizioni, sovrapposizione e `stato_sorpasso`. Gli otto minori della revisione finale sono nel commit `cfac020`.
- **T17 cruscotto grafico** (PR #57): `genera-cruscotto.py` riconosce i JSON dalle chiavi (`FIRME`), estrae il bundle minimo e lo incorpora in `cruscotto.html`; nove sezioni in SVG senza risorse esterne, tema chiaro e scuro; la pagina non porta ISIN né descrizioni delle posizioni. I test nel browser richiedono Playwright e Chromium (in CI `playwright install --with-deps chromium`; in locale senza Playwright risultano saltati). Pubblicazione come Artifact solo dopo un sì esplicito. Resta da provare a mano la pubblicazione in claude.ai e in Cowork (proprietario).
- **T16 importatore della composizione** (PR #58): `importa-composizione-etf.py` legge i file delle posizioni di iShares, Xtrackers, Vanguard, Amundi e SPDR (CSV o XLSX, italiano o inglese), con una riga d'intestazione da sinonimi e una scheda per emittente, e scrive `composizione.csv` (`strumento;dimensione;voce;peso`) fondendolo con l'esistente; `capitale-umano.py` legge il formato nuovo e il vecchio. Layout di Xtrackers e SPDR verificati su file reali; **iShares, Vanguard e Amundi restano «da confermare»** su un file reale (`SCHEDE` nello script e tabella in `composizione-etf.md`). I minori rinviati della revisione sono nel commit `e5ed676`.

Le evolutive annotate nella ROADMAP a valle dei tre temi: look-through del portafoglio (T16 C), lingue tedesca e francese dell'importatore, le fonti dati a priorità media e bassa della tabella di T16, i quattro sviluppi del capitale umano, i tre del cruscotto.

## 3. Prossimi passi

Ordine di lavoro deciso dal proprietario l'1/11/2026 per il ciclo 0.12.0, dopo la revisione dello stato del repository (suite locale 168/168 con i 4 test del browser saltati senza Playwright):

1. **Igiene documentale** (questo file e l'intestazione della ROADMAP): fatto.
2. **Look-through del portafoglio** (T16 C): fatto sul branch `claude/awesome-albattani-gkn0qc` (spec `docs/sviluppo/specs/2026-11-01-look-through-design.md`, piano `docs/sviluppo/piani/2026-11-01-look-through.md`, esito `docs/sviluppo/revisioni/esito-t16c.json`): `look-through-portafoglio.py`, righe `titolo` e `--isin` dell'importatore, `chiave_composizione()` nel capitale umano, sezione «Look-through» del cruscotto, Step 8, passo 3 e contratto di input di it-revisione.
3. **Ponte pensione e riscatto della laurea nel cruscotto** (sviluppo di T17): fatto sullo stesso branch, nella sezione Pensione.
4. **Lingue tedesca e francese** dell'importatore della composizione: fatto sullo stesso branch, solo tabelle, con le fixture `composizione-xtrackers-de.csv` e `composizione-amundi-fr.csv`.
5. **Rilascio 0.12.0: fatto il 7/11/2026** (PR #59 su `develop`, release branch, PR #60 su `main`, tag del proprietario, `release.yml` verde, merge back PR #61). La procedura resta quella del § 1 della versione precedente di questo file: il tag lo dà il proprietario sul merge commit di `main`, senza creare prima la release dall'interfaccia. Le skill sono a it-pianificazione-obiettivi 0.24 e it-revisione 0.9; la suite conta 182 test.
6. **Prossimo ciclo (0.13.0)**: deciso il 14/11/2026 con il programma di completamento; vedi il § 3.1.

Il programma del 14/11/2026 ha preso le voci qui sotto e le ha distribuite in ondate (§ 3.1); restavano da decidere con il proprietario (a fine ondata 1), dopo la legge di bilancio 2027, le fonti dati a priorità media e bassa di T16 (R_F dalla BCE, `p_u` e durata da ISTAT e INPS, NASpI nella freshness, `sigma_h`, rendimenti europei) e i quattro sviluppi del capitale umano (secondo reddito, volatilità personale dall'estratto INPS, aggiustamento dei target, polizza vita). Il confronto tra due revisioni e la versione anonimizzata del cruscotto sono fatti (ondata 1).

Restano al proprietario: le due prove di installazione del § 2.6 (account senza accesso e upload dello zip in Cowork), la prova manuale della pubblicazione del cruscotto come Artifact in claude.ai e in Cowork. I layout iShares, Vanguard e Amundi sono stati confermati il 7/11/2026 su file reali forniti dal proprietario (siti italiani; Amundi come file di ripartizione dell'indice); poi anche il «Fund Holdings» di Amundi (ETF a swap) e il «Constituent» di Xtrackers dal sito tedesco; restano da confermare iShares dal sito britannico e Amundi dai siti tedesco e francese.

Con il calendario del README («Freshness fiscale»):

- **Con la legge di bilancio 2027 e i correttivi del D.Lgs. 117/2026**: rivedere i due punti «Da verificare» della mappa dei testi unici (rinvii del DM 21/02/2013, art. 306 c. 6) e le soglie annuali (massimale contributivo, minimale INPS, onere del riscatto agevolato, coefficienti, tassi di rivalutazione).
- **Dal 1/1/2027** entrano in vigore i testi unici: le doppie citazioni di `mappa-nuovo-tuir.md` restano valide, ma la citazione principale va girata sul testo nuovo quando le prassi dell'AdE lo seguono.
- **Entro giugno 2027**: riverifica alle fonti dei marcatori del 2026-06, prima che la freshness mensile apra la issue e prima di un nuovo tag (`release.yml` esegue anche la freshness).

### 3.1 Dopo l'ondata 1: la 0.13.0 e le ondate successive

**Cosa restava al proprietario per la 0.13.0**, con lo stato al 30/11/2026:

1. pull request del branch di sessione su `develop`: fatta, PR #63 unita il 30/11/2026;
2. release branch `release/0.13.0` da `develop`, pull request su `main`, tag sul merge commit, merge back su `develop`, cancellazione del branch di sessione: fatti il 30/11/2026 (PR #64 e #65; tag e cancellazione dei branch dal proprietario, perché dalla sessione cloud il push dei tag e le cancellazioni dei branch sono respinti);
3. ancora da fare, le prove manuali già elencate: installazione da un account senza accesso, upload dello zip in Cowork, pubblicazione del cruscotto come Artifact in claude.ai e in Cowork, ora anche della versione anonimizzata;
4. la conferma di due scelte della revisione finale del cruscotto: aver tolto dalla versione anonimizzata i tassi di sostituzione lordi, il target con la sua probabilità e il costo permanente lordo del ponte (la spec §7.2 li teneva; la spec non è stata modificata, lo dice il CHANGELOG), perché con le pensioni nette degli scenari ricostruiscono lo stipendio lordo; e aver lasciato i nomi delle classi come li scrive l'utente, dichiarandoli nella testata e nella richiesta di conferma;
5. la conferma del coefficiente 2023-2024 a 71 anni: il «-2,18%» della frase sul trend nella reference dei coefficienti non si è potuto riverificare alla fonte (la tabella 2023-2024 non era raggiungibile), quindi la frase usa i soli valori ricalcolabili; la revisione finale dell'ondata 0 ha osservato (da verificare alla fonte) che il passaggio dal 2021-2022 al 2023-2024 fu un aumento, e la frase di contesto («calano strutturalmente») va riletta su Gazzetta Ufficiale o sul sito del Ministero.

**Ondate 2, 3 e 4**, con le date da cui dipendono (dal «Programma di completamento» della ROADMAP; ciascuna avrà la propria spec prima del piano):

- **Ondata 2, capitale umano, il modello** (0.14.0): **fatta il 30/11/2026** (PR #67): volatilità personale del reddito dall'estratto INPS; secondo reddito del nucleo.
- **Ondata 3, calibrazione e parametri 2027** (0.15.0), divisa in due il 30/12/2026: la prima parte (`R_F`, `p_u` e `durata_anni`, `sigma_h`, rendimenti azionari non USA) è su `develop` con la PR #80 (§ 3.3); la seconda (NASpI e parametri 2027 del calendario del README) va fatta da febbraio 2027, quando sono uscite le circolari INPS.
- **Ondata 4, postura** (0.16.0, prima di giugno 2027 o dopo la riverifica dei marcatori): polizza vita, su `develop` (§ 3.2); aggiustamento dei target, completo e revisionato, con la pull request #85 su `develop` (§ 3.4).
- **Igiene della suite, con scadenza**: prima di luglio 2027 il test del filtro `--only`/`--skip` pretende che il test di freshness passi, e dalla scadenza dei marcatori di giugno 2026 fermerebbe la CI delle PR; entro metà settembre 2027 `_json_esempio()` fissa `ANNI=25` e i test del cruscotto che usano quella fixture cadono quando la persona della fixture compie 38 anni arrotondati.

**Dalla revisione del codice della PR #63**: gli indici della versione anonimizzata erano scritti a piena precisione, e il denominatore comune dei loro rapporti restituiva la base e con lei ogni importo (lo stesso per i pesi delle classi): la versione anonimizzata era reversibile. Corretto nel commit «fix: correzioni dalla revisione del codice della PR (T16, T17)», che arrotonda ogni numero del bundle anonimo alla precisione che la pagina mostra e chiude anche i rilievi tolti qui sotto (`--archivia ""`, due broker, bundle precedente modificato a mano, `os.listdir`, «essenziale» esatto, `NaN`, capitale umano d'esempio).

**Rilievi minori rimandati dalle revisioni**, in attesa della decisione del proprietario (una riga ciascuno; quelli chiusi da un commit successivo non sono riportati).

Ondata 0:
- Il test dei pesi MSCI conta, nella tabella di copertura del README, per sei script che non esercita, per via dell'asserzione sui file con il marcatore obbligatorio.
- Non tutti i numeri ricalcolati della reference dei coefficienti sono fissati da un test (righe del confronto, passaggi dell'esempio fiscale, «+€338», «6,3%»): oggi sono giusti.
- Il limite alto di `ANNO_CORRENTE` (2100) non ha un test.
- Testi con i vecchi valori: «(es. 0.048)» nel commento di `COEFF_ESPLICITO`, «51,4%» come esempio di formato nel README; la riga «quando esce» del calendario non elenca tutti i punti in cui il decreto è citato; la skill potrebbe dire come riconoscere una copia vecchia dell'Excel (`Coefficienti!A1` dice «biennio 2025-2026»).

Look-through:
- `regione_di()` scorre tutte le regioni a ogni chiamata e su un codice ignoto solleva un `KeyError` nudo (non raggiungibile: i paesi sono validati prima).
- L'espressione dell'ISIN è scritta due volte, nell'importatore e nel look-through, legate solo da un commento: se divergono torna il caso «l'importatore scrive, il lettore rifiuta».
- Dopo un reimport un file di composizione può avere righe di quattro e di cinque campi insieme (i lettori le accettano).
- Lo stesso titolo con ISIN diversi nello stesso strumento somma i pesi ma tiene solo l'ultimo ISIN; un titolo con il nome vuoto si scarta anche se ha un ISIN valido.
- L'avviso sulla classe con copertura del cambio scatta anche su frasi negate («senza copertura del cambio», «nicht abgesichert»).
- Il comando suggerito dall'avviso non mette le virgolette a un nome con spazi (ora `--copertura NOME=VALUTA`, o la valuta scritta subito prima di «Hedged»); `--copertura` ripetuto per lo stesso strumento vince l'ultimo in silenzio; un nome con «=» non si può coprire.
- L'errore sulle valute non riconosciute chiude con «segnalali per aggiungerli ai sinonimi», che per un codice valuta non è la correzione giusta; `CODICI_VALUTA` accetta anche codici ISO che non sono valute (XXX, XTS, metalli).
- L'avviso «il file non ha la colonna della valuta» esce anche per i file di ripartizione di Amundi, che non hanno colonne di posizioni.
- Due righe molto lunghe in `look-through-portafoglio.py`; `_genere()` ritorna una tupla di cinque elementi senza nomi; `--help` elenca tra le costanti di `--set` anche `DIMENSIONI` e `ISIN_TITOLO`, che non sono parametri di scenario.
- Il docstring dice `quota_euro` «assente» quando nessuna posizione ha valute, mentre lo script scrive `null`.
- «altri 1 paesi» al singolare nel report del look-through e nel cruscotto.
- Alcuni test scrivono con `open(...).write(...)` senza `with` (stile già presente nel runner).

Cruscotto:
- `-o ""` diventa il default.
- Le scritture non passano da un file temporaneo e rinomina: un errore di I/O a metà può lasciare un file parziale.
- L'aiuto di `-o` dice che il default è `cruscotto.html`, ma con `--anonimo` è `cruscotto-anonimo.html`.
- Con nomi di classe o di settore duplicati in un bundle il confronto prende il primo in silenzio.
- Sotto i 520 px le tabelle del confronto perdono la semantica di tabella per i lettori di schermo; l'ultima etichetta dell'asse dei grafici a linee può avvicinarsi alla precedente.
- Versione anonimizzata: `base_indice()` chiamata da sola può scegliere una base diversa da quella di `anonimizza()`.
- Il formato dell'indice stampa «10,00» per 9,996; la marca «(indice)» non è uniforme e il suffisso è sparso in una quindicina di punti del template.
- Nella pagina normale un contenitore a `null` fa fallire il disegno con un errore in console e la pagina resta vuota senza un messaggio (voluto: il generatore non lo produce).
- `-o X --precedente X` funziona una volta sola: la seconda volta nello stesso giorno la pagina vecchia non c'è più e lo script dice che non è una revisione precedente.
- Il formato dell'indice sotto 1 ha una o due cifre significative, e un importo piccolo non nullo può leggersi «0,00».
- `confronta()` non guarda `dati_esempio`: i pesi delle classi dell'esempio si confrontano con quelli veri senza dirlo.
- Nessun controllo preventivo delle scritture su percorsi come `x/../p.html` o su un collegamento simbolico rotto.
- Test che mancano: basi dell'indice dopo la prima.
- Nella versione anonimizzata il bundle incorporato porta anche campi che la pagina non disegna: portare solo ciò che si disegna ridurrebbe ancora la superficie.
- La sostituzione dei nomi è scritta campo per campo invece di essere guidata da `CAMPI_NOME`; manca come fixture un bundle vero della 0.12.0; `_json_esempio()` non fissa la data.
- Un template mancante finisce male (c'era già).
- Dal riesame delle correzioni della revisione finale: la guardia dei test sui «lordi» copre i percorsi numerici del bundle e non gli id delle voci del confronto (una voce lorda aggiunta a `CONFRONTI` non verrebbe fermata: basta un'asserzione che lega le etichette con «lord» a `VOCI_CONFRONTO_TOLTE`); la nota della sezione Pensione della pagina anonima parla del tasso netto anche quando la sezione non lo mostra; una priorità fuori dal vocabolario, ora tolta, lascia una cella vuota nella tabella degli obiettivi; il messaggio di rifiuto del piano d'esempio porta tra parentesi `(dati_esempio)`.

Ondata 2 (dalla revisione finale del 30/11/2026: lasciati, senza effetto sui numeri):
- `t_o2_prezzi` cerca fonte e marcatore negli ultimi 700 caratteri prima della tabella: un commento più lungo lo romperebbe senza un motivo vero.
- `massimale()` ricalcola la serie a ogni chiamata; `pct(QUOTA_PERMANENTE, 0)` arrotonda una quota come 0,125 a «12%» nel testo del report (solo con `--set`).
- In `vista_nucleo` il dizionario `persona` non è uguale tra le due forme d'ingresso (con `persone` porta ancora `pensione`, `fondo_pensione` e `tfr_maturato_azienda`): il codice legge quei dati solo dalle chiavi della vista, e deve continuare a farlo.
- Un input con `eta_pensione` oltre `eta_fine` non è rifiutato, per non cambiare gli ingressi accettati con `persona`: dalla issue #77 il reddito da lavoro si ferma all'età finale, senza pensione, e lente e fabbisogno lo dicono.
- `confronto_tutto_uguale` non guarda `nucleo_cambiato`; il testo della nota «Capitale umano: non confrontato…» sta in due posti (generatore e template), legati da un test; `_n_persone` accetta `1.0` e `2.0`.
- Il messaggio d'errore della correlazione stampa il valore com'è scritto dall'utente (un numero molto piccolo esce in notazione scientifica).
- Con `--set ETA_FINE` il consiglio del messaggio «alza persone[i].pensione.eta_fine» non basta, perché vince `--set`.
- L'avviso sulla variazione più ampia compare solo quando la volatilità è stimabile.
- Lo stesso avviso scatta oltre `|Δln| > ln 1,5`, cioè +50% o −33%, mentre docstring, reference, skill e CHANGELOG dicono «oltre il 50%»: una riga da allineare (dal riesame delle correzioni).
- L'avviso sugli anni che mancano alla tabella dei prezzi scrive un intervallo «X-Y» anche se gli anni non sono consecutivi; un anno parziale prima del 1996 si conta tra i parziali; nella reference «non è al massimale» non dice che il controllo si salta per chi ha contributi prima del 1996.
- `TIPI_DISOCCUPAZIONE` può non riconoscere un'etichetta abbreviata (per esempio «DISOCC.»): è un'euristica dichiarata, da confrontare con un estratto vero.
- Due nuclei con lo stesso numero di redditi ma persone diverse si confrontano come lo stesso nucleo: dal bundle non si distinguono.
- `capitale-umano.py --set N_SIM=0` e `SEED=-1` danno un traceback (c'era già).

**Resta al proprietario per l'ondata 2**: provare la sezione sulla volatilità sul proprio estratto (in particolare le etichette delle righe di disoccupazione e, per la Gestione Separata, l'unità dei periodi: con i mesi al posto delle settimane la stima dice «non stimabile»); controllare le scelte del progettista nel §13 della spec; la conferma della quota permanente al 20% (`QUOTA_PERMANENTE`).

### 3.2 Dopo l'ondata 4 (protezione)

**1. Scelte prese in esecuzione, da confermare o ribaltare.** Si scostano dalla spec approvata o la precisano.

- **Pensione ai superstiti**: è contata solo fino all'età finale di chi muore, non per tutto l'orizzonte di dipendenza. Con un partner più giovane il fabbisogno risulta più alto.
- **Netto di chi resta con un altro reddito**: la pensione non alza la detrazione da lavoro. Con redditi bassi il netto stimato è un po' più basso e il fabbisogno un po' più alto.
- **Reddito dichiarato a zero**: è un dato, non una lacuna. Il conto mostra `detrazione_utilizzabile` (zero) e il premio netto resta pari al premio pagato.
- **Premi oltre il tetto di premio**: entrano prima quelli con il tetto più basso e, a parità di tetto, i contratti di prima e dal 2025 in proporzione. La norma non fissa un ordine; con un altro la detrazione può cambiare, e un avviso lo dice.
- **Tetto alle spese oltre 75.000 euro**: i premi sono contati per ultimi, perché la circ. AdE 6/E/2025 lascia al contribuente la scelta delle spese da far entrare e un riparto in proporzione non è una regola. La detrazione mostrata è quella che il premio aggiunge davvero, anche zero; un avviso dà quella con i premi per primi.
- **Capienza**: è controllata sull'IRPEF lorda. Con un reddito basso (con un premio di 530 euro, sotto circa 8.900 euro di reddito) un avviso dice che la detrazione può non usarsi, ma il numero stampato non cambia. Dalla issue #77 il controllo toglie dall'IRPEF anche il 19% degli `altri_oneri_detraibili`, come per i premi: scelta da confermare, che cambia solo quando esce l'avviso.
- **`--set`**: in tutti gli script rifiuta i nomi che iniziano con «_»; così il disclaimer del fabbisogno non si riscrive da riga di comando.
- **`--anonimo` con `--precedente`**: rifiuta una revisione precedente fatta sui dati d'esempio (protezione, capitale umano o ribilanciamento), perché rivelerebbe la base dell'indice.
- **Perimetro cambiato** (legame, persone a carico, numero di persone, prestazioni INPS): la sezione Protezione non si confronta con la revisione precedente, e la pagina lo dice.

Le altre (diritto dei figli a fine anno, 750 euro solo per il caso morte, Gestione Separata al 25% con avviso, premio del datore in più rispetto a `premio_annuo` e le restanti) sono nell'elenco «Scelte prese in esecuzione» della spec §14.

**2. Fonti ancora da verificare** (dopo la seconda lettura della issue #77, in `verifica-fonti-ondata-4.md`).

- La riduzione di 440 euro sui premi di contratti fino al 2024: solo istruzioni in bozza (730/2027 e Redditi PF 2027), nessun documento li nomina. Da riguardare sulle istruzioni definitive.
- La tabella dei coefficienti di trasformazione 2027-2028: lavoro.gov.it non era raggiungibile; decreto, data e decorrenza sono confermati dal comunicato in Gazzetta, i valori restano quelli letti a novembre.
- I valori 2027 (ondata 3, seconda parte). Importi INAIL e soglie dell'invalidità civile sono fuori perimetro e non letti.
- Aspetto della pagina: controllata a occhio il 29/12/2026 la sezione «Protezione» in tema scuro, a 375 px e a 1280 px, su schermate di Chromium con l'esempio (gate chiuso) e con dati di prova a gate aperto. Nessun grafico tagliato, nessuna tabella che trabocca, testo leggibile; nessuna modifica. Restano non guardati il tema chiaro e le altre sezioni.

**3. Rilievi minori rimandati.** Chiusi con la issue #77; restano:

- Sopra la soglia dell'avviso di capienza, con le sole detrazioni per familiari a carico, l'imposta può azzerarsi senza avviso: lo script non ha un importo su cui decidere, e la reference lo dice nei limiti.
- Nel controllo dell'avviso di capienza gli `altri_oneri_detraibili` sono contati al 19%, come i premi: è una scelta da rivedere.
- Un JSON già scritto dall'esempio passato con `--dati` resta marcato come dati veri finché non si rigenera.
- Al prossimo intervento sui due Excel, aggiungere alla citazione del decreto del 16/10/2026 il comunicato in GU n. 252 del 29/10/2026.
- «plugin 0.16.0» nella storia delle skill del changelog da ricontrollare al rilascio.

**4. Cosa resta al proprietario.**

- Provare `/protezione` sul proprio caso.
- Leggere la spec §14: le venti scelte del progettista e quelle prese in esecuzione.
- Il rilascio della 0.16.0, compreso l'ordine rispetto alla 0.15.0 (spec §11).
- La pubblicazione della pagina del cruscotto come Artifact, anche anonimizzata.

### 3.3 Dopo la prima parte dell'ondata 3 (calibrazione)

**1. Scelte prese in esecuzione, da confermare o ribaltare.** L'elenco completo è nella spec §14; quelle che contano di più:

- **`sigma_h` all'estremo basso dell'evidenza GRID** e `pubblico` a 0,05, metà di `privato_stabile`: il secondo è giudizio, perché GRID non copre i pubblici.
- **Spostamento dei percentili**: al più 0,76 punti sui due esempi, più del «circa mezzo punto» che la spec diceva all'approvazione.
- **`R_F` a 1%**: sta tra il livello di oggi (1,32%) e la media dal 2004 (circa 0,1%). Lo spot della BCE è in capitalizzazione continua ed è usato senza conversione (come tasso annuo la differenza sarebbe circa 1,38%).
- **Serie propria riconosciuta dai dati** (issue #81): una copia della serie del plugin vale come il default; una copia ritoccata è una serie propria, e il decumulo salta la lente «USA vs globale».
- **Il cruscotto rifiuta i risultati con una serie propria** (issue #81), invece di mostrarli con un'etichetta: sono prove di robustezza.

**2. La seconda parte dell'ondata, da febbraio 2027** (issue #71, che resta aperta): vuole una spec sua.

- NASpI (voce 3.3): importi 2027 dalla circolare INPS e sostituzione calcolata dalla retribuzione lorda; oggi `naspi` nel CSV dei profili è l'unica natura «da verificare».
- Parametri 2027 del calendario del README (voce 3.6): legge di bilancio, circolari INPS, serie Damodaran e CPI di dicembre 2026.

**3. Rilettura annuale delle fonti** (righe nel calendario del README, metodo in `capitale-umano.md`, letture in `verifica-fonti-ondata-3.md`).

- Ottobre: Prospetto 5A di ISTAT, per `p_u`. Dicembre: curva BCE e Survey of Professional Forecasters, per `R_F`. Quando GRID aggiorna l'Italia, oggi ferma al 2016: `sigma_h`.
- Dopo l'aggiornamento di gennaio della serie Damodaran, chi usa una serie importata può rifare l'importazione: l'anno 2026 entra solo quando ce l'ha anche la serie del plugin.
- La varianza degli shock permanenti di Jappelli e Pistaferri (confronto per `sigma_h`) resta letta da un grafico: nel testo e nelle tabelle del paper i numeri non ci sono (cercati il 31/12/2026).

**4. Limiti noti, lasciati.**

- Una foto della revisione archiviata prima della issue #81 da un Monte Carlo fatto con una serie propria non ha alcun segno: `--precedente` la accetta e non si può riconoscere a posteriori. Vale anche per i JSON di netto e ponte generati allora con `--from`. it-revisione lo dice.
- `sigma_h` di `privato_stabile`: sui ranghi 45-55 la formula dà una quota permanente di 0,80-1,14, sopra 1 nel modello è impossibile. Il valore 0,10 resta, all'estremo basso; una stima migliore vorrebbe un altro metodo. Cambia i risultati: decide il proprietario.
- La quota permanente non si misura da un estratto: `importa-previdenza.py` dà la forchetta 20%-40% (decisione del proprietario, 31/12/2026), ma l'intervallo P10-P90 accompagna solo l'indicazione al 20% e non conta l'ipotesi sulla quota (limite dichiarato in report e reference).
- «plugin 0.16.0» accanto alle versioni 0.29 e 0.17 nella storia delle skill va ricontrollato al rilascio, come per l'ondata 4: l'ordine tra 0.15.0 e 0.16.0 non è deciso, e le due ondate stanno nella stessa sezione «Non rilasciato».

**5. Cosa resta al proprietario.**

- Decidere sul punto di metodo qui sopra: la stima di `sigma_h` di `privato_stabile`.
- Leggere «Output cambiati» del CHANGELOG prima della prossima revisione annuale: una parte delle differenze nella sezione del capitale umano può venire dai profili nuovi.
- Provare `importa-rendimenti.py` sul file vero e confrontare il decumulo con le due serie.

### 3.4 Dopo l'ondata 4 (aggiustamento dei target)

**1. Per chiudere l'ondata.** Task, revisioni dei task, riesame delle loro correzioni e revisione finale dell'intero branch sono fatti, e i rilievi della revisione finale sono corretti (`a1c7ab4`). Anche il riesame mirato di queste ultime correzioni è fatto, con l'esito in `esito-ondata-4-aggiustamento.json`. La pull request su `develop` è la #85. La issue #74 è chiusa dall'1/1/2027.

**2. Scelte prese in esecuzione, da confermare o ribaltare.** Le ventisei scelte di chi ha scritto la spec sono nel suo § 14; queste vengono dopo.

- **Le sei precisazioni del piano** (sezione «Precisazioni del piano alla spec»): «importante» non fa scattare l'avviso sulla priorità; a scarto zero il gate risulta aperto, con il motivo «nessuno scarto»; nel JSON punti e tetto sono frazioni e gli euro di ogni obiettivo in valore assoluto; senza obiettivi ammessi i motivi stanno solo nel report; chi non ha capitale umano non ha righe di sensibilità; gli avvisi escono sempre, anche a gate chiuso.
- **`--set` accetta solo le tre costanti dello script**: il nome di una funzione o di un modulo è rifiutato come un refuso. Con altri script del plugin può ancora finire in un traceback (per esempio `capitale-umano.py --set json=0`): c'era già, dipende dal motore ed è lasciato come possibile seguito.
- **Ogni importo in ingresso ha un limite di 1e15**: oltre è un errore nei dati.
- **Il disclaimer dice «non è consulenza finanziaria»**, con il verbo.
- **«Come usarlo» ha cinque punti** e non i quattro della spec: «mai nelle quote dei profili del pianificatore» sta da sé.
- **Gli avvisi** escono dopo la sezione «Verso» e prima della tabella degli obiettivi.
- **A gate chiuso** una riga della sensibilità che va verso meno azioni mostra i suoi punti (scelta 23 della spec: ogni variante segue il proprio verso).
- **README**: «Tutti i 19 script» corretto in 21; il numero era già indietro di uno.

**3. Limiti noti.** Sono nel § 13 della spec e nella reference. Quelli che contano di più: la quota azionaria di un lavoro è per lo più un giudizio; finché il capitale umano è grande decide il tetto, non lo scarto; una quota già aggiustata e riscritta nel pianificatore non si riconosce. Un solo profilo va verso più azioni (`pubblico`), con una differenza grande quanto l'incertezza dichiarata. Un modello compilato dentro la cartella del plugin risulta d'esempio, e anche la sua copia, finché non si ripristina l'originale: il messaggio lo dice.

Aperti, fuori da questa ondata:

- gli altri script del plugin danno ancora un traceback con `--set <nome di una funzione>=…`: viene dal motore, c'era già, è un possibile seguito;
- il cruscotto non dichiara i dati d'esempio del glide path (escluso dalla spec);
- il report non dice con quali opzioni è stata prodotta la lente (la spec non lo chiede);
- la durata dei test nuovi su Windows non è misurata: la dirà la CI della pull request.

**4. Cosa resta al proprietario.**

- Provare `/aggiustamento-target` sul proprio caso.
- Leggere le scelte del § 14 della spec e quelle qui sopra.
- L'ordine tra la 0.15.0 e la 0.16.0. «plugin 0.16.0» accanto alle versioni 0.30 e 0.15 nella storia delle skill va ricontrollato al rilascio, come per le altre voci in attesa.

## 4. Regole di lavoro

- **Gitflow**: `feature/*` → PR su `develop`, merge commit (`gh pr merge N --merge`), poi eliminazione del branch; `release/X.Y.Z` → `main` con tag e merge back. Messaggi di commit in italiano; la riga `Co-Authored-By` e la chiusura delle PR sono quelle indicate dall'ambiente della sessione.
- **Decisioni del proprietario**: § «Decisioni» di `ROADMAP.md` (repository privato fino alla pre-pubblicazione, pubblico dal 24/10/2026; dichiarativo solo come principi; uscite operative con gate stretti e disclaimer; F012 come correzione) e il § 2.8 di questo file. Il repository è pubblico: niente dati personali reali nei file, nelle fixture e nei test.
- **TDD**: prima il test che fallisce per la ragione giusta, poi il fix; test che vincolano i numeri; validazione per mutazione dove possibile.
- **Fonti primarie** (Normattiva, Gazzetta Ufficiale, AdE, INPS, COVIP, MEF) per ogni dato normativo; marcatori `Verificato: AAAA-MM` circoscritti a ciò che è confermato; doppia citazione per le norme che cambiano dal 2027 (`mappa-nuovo-tuir.md`).
- **Propagazione**: ogni correzione in tutte le copie (`git grep` su `skills/`, `commands/`, README, manifest).
- **Excel**: mai salvare con openpyxl i file con convalide o strutture delicate; modificare l'XML nello zip e poi `python scripts/ricalcola-excel.py FILE --in-place` (ricalcolo in locale it-IT). Confrontare la struttura prima e dopo.
- **Revisione avversariale prima di ogni merge di tema**: `docs/sviluppo/workflows/review-tema-roadmap.js` (Workflow tool, args `{repo, scratch, python, branch, base, tema, finding}`); il modello per applicare le correzioni è `correzioni-temi-roadmap.js`. Esito in `docs/sviluppo/revisioni/esito-<tema>.json`.
- **CI verde prima del merge**: `suite` (3.11 e 3.14, LibreOffice e Playwright con Chromium obbligatori), `test-windows`, `validate` (con `--strict`) e `freshness`. Il job `test` le riassume per il ruleset di `main` e `develop`, che chiede i check `test` e `validate`.

## 5. Ambiente

```bash
pip install -r tests/requirements.txt          # numpy, openpyxl, python-docx
sudo apt-get install -y libreoffice-calc        # per i test che ricalcolano gli Excel (altrimenti risultano saltati)
pip install playwright && playwright install --with-deps chromium   # per i test del cruscotto nel browser (altrimenti saltati)
python tests/run_tests.py                       # tutta la suite
python tests/run_tests.py --only freshness      # solo freshness
python tests/run_tests.py --tabella-freshness   # tabella per il README
```

In questa sessione cloud Chromium e Playwright sono già installati (non si lancia `playwright install`) e i test del browser e di LibreOffice sono obbligatori:

```bash
PLAYWRIGHT_CHROMIUM_EXECUTABLE=/opt/pw-browsers/chromium RICHIEDI_BROWSER=1 RICHIEDI_LIBREOFFICE=1 python3 -B tests/run_tests.py
```

`python3 -B` evita i `__pycache__`: serve quando si provano i mutanti, perché il bytecode vecchio di una modifica della stessa lunghezza nello stesso secondo darebbe un esito falso.

In CI: `RICHIEDI_LIBREOFFICE=1` rende obbligatori i test Excel e `RICHIEDI_BROWSER=1` quelli del browser (`PLAYWRIGHT_CHROMIUM_EXECUTABLE` indica un Chromium già installato); matrice Python 3.11 e 3.14; `scripts/installa-libreoffice.sh` installa LibreOffice dai `.deb` in cache (PR #39). Il validatore locale: `claude plugin validate .`.

## 6. Storico e materiale

- Passaggio del 30/11/2026: fine dell'ondata 2, con la 0.13.0 rilasciata; resta nei §§ 1-3.
- Passaggio del 07/11/2026: stato alla 0.12.0 rilasciata, con il ciclo di T13, T15, T16 e T17; questo aggiornamento lo sostituisce e ne conserva la storia nei §§ 1-2.
- Passaggio del 21/10/2026: stato prima della 0.10.0, temi su branch separati, note fuori perimetro (§ 4 di allora): tutto chiuso tranne il conteggio dei test del README (§ 2.1).
- `docs/sviluppo/revisioni/`: `review-<tema>.json` (esiti delle revisioni avversariali: `confermati`, `contesi`, `non_verificati`) ed `esito-<tema>.json` (cosa è stato applicato), uno per tema; esito-t2, esito-t3 ed esito-t13 ricostruiti con la PR #47. Per la 0.11.0: esito-t9a, esito-t9bcd, esito-t12 ed esito-t14 (quest'ultimo copre anche la PR #49). Dopo: esito-t13b e esito-t16a; per T15 e T17 l'esito della revisione finale è nei commit di correzione (`9772053`, `cfac020`, `daa37cc`, `83c51da`), senza file JSON.
- Ondata 4, protezione: spec `docs/sviluppo/specs/2026-12-29-ondata-4-protezione-design.md`; piani `docs/sviluppo/piani/2026-12-29-ondata-4-protezione-modello.md` e `-cruscotto.md`; verbale delle fonti `docs/sviluppo/revisioni/verifica-fonti-ondata-4.md`; esito `docs/sviluppo/revisioni/esito-ondata-4-protezione.json`.
- Ondata 4, aggiustamento dei target: spec `docs/sviluppo/specs/2027-01-01-ondata-4-aggiustamento-target-design.md`; piano `docs/sviluppo/piani/2027-01-01-ondata-4-aggiustamento-target.md`; mutanti ed esito `docs/sviluppo/revisioni/esito-ondata-4-aggiustamento.json`.
- Ondata 3, prima parte: spec `docs/sviluppo/specs/2026-12-30-ondata-3-calibrazione-design.md`; piano `docs/sviluppo/piani/2026-12-30-ondata-3-calibrazione.md`; registro delle fonti `docs/sviluppo/revisioni/verifica-fonti-ondata-3.md`; mutanti ed esito `docs/sviluppo/revisioni/esito-ondata-3-calibrazione.json`.
- `docs/sviluppo/t11/`: `mappa-nuovo-tuir.md` e `doppie-citazioni.md` sono bozze storiche, già integrate nella reference; i verbali `verifica-2026-10-22-*.md` sono la fonte delle corrispondenze 2027.
- Circ. AdE 30/E/2023: il PDF sul sito AdE dà 404; copia integrale su dirittobancario.it.
