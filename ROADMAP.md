# Roadmap

Stato al 2/1/2027: 0.15.1 in rilascio (due difetti dalla prima revisione su dati veri, PR #89 su `develop`; branch di sessione verso `main`, poi tag del proprietario e merge back). Prima, lo stesso giorno: 0.15.0 rilasciata (PR #86 su `main`, tag `v0.15.0`, GitHub Release con lo zip, merge back PR #87), con tutto ciò che è su `develop` dalla 0.14.0 (decisione 8): prima parte dell'ondata 3, ondata 4 e i seguiti minori dell'aggiustamento; il branch di rilascio è quello di sessione, con la pull request su `main`, e il tag lo dà il proprietario (vedi «Rilascio della 0.15.0»). La seconda parte dell'ondata 3 (issue #71) resta per febbraio 2027. Prima, lo stesso giorno: l'aggiustamento dei target dal capitale umano (issue #74, la voce che mancava all'ondata 4) è fatto, con la pull request #85 su `develop` (1/1/2027, CI verde, unita con il merge commit `83cca2b`), dopo la decisione del proprietario sulla postura (decisione 7). La revisione finale dell'intero branch è fatta («pronto dopo le correzioni», nessun rilievo grave) e i suoi rilievi sono corretti nel commit `a1c7ab4`; il riesame mirato di quelle correzioni è fatto (rilievi risolti, tre residui minori rimandati). La issue #74 è chiusa dall'1/1/2027, dopo il merge della #85. La correzione del timeout su Windows di `--tabella-test` e la nota della quota permanente sono su `develop` con la PR #84 (merge commit `3d27c2e`, 31/12/2026). Prima, il 31/12/2026: la prima parte dell'ondata 3 (calibrazione della lente del capitale umano, serie azionaria non USA) è unita a `develop` con la PR #80 (merge commit `817aefb`, 31/12/2026), non ancora rilasciata; i suoi seguiti (issue #81, chiusa) sono su `develop` con la PR #82 (merge commit `0fcbc6f`, 31/12/2026); la forchetta 20%-40% sulla quota permanente in `importa-previdenza.py`, decisa dal proprietario il 31/12/2026, è su `develop` con la PR #83 (merge commit `cdddd9c`, 31/12/2026); la seconda (NASpI e parametri 2027) aspetta le circolari, da febbraio 2027, e tiene aperta la issue #71. I rilievi rimandati dell'ondata 4 (issue #77) sono chiusi, su `develop` con la PR #79 (merge commit `5fa14e4`, 29/12/2026). Prima, il 29/12/2026: l'ondata 4, per la parte sulla protezione (modello, cruscotto e revisione annuale), è unita a `develop` con la PR #78 (merge commit `cd4873d`, 29/12/2026; issue #73 chiusa), non ancora rilasciata (la 0.16.0 è in attesa). Prima, il 01/12/2026: 0.14.0 rilasciata (PR #68 su `main`, tag `v0.14.0`, GitHub Release con lo zip, merge back PR #69), con l'ondata 2 del programma di completamento: volatilità personale del reddito dall'estratto INPS e secondo reddito del nucleo nel capitale umano; le ondate 3 e 4 passano alla 0.15.0 e alla 0.16.0. Prima, il 30/11/2026: 0.13.0 rilasciata (PR #64 su `main`, tag `v0.13.0`, GitHub Release con lo zip, merge back PR #65), con le ondate 0 e 1 del programma di completamento deciso il 14/11/2026 (cinque ondate, tre rilasci: vedi «Programma di completamento» più sotto) (ondata 0: coefficienti di trasformazione 2027-2028, tasso di capitalizzazione 2026, pesi MSCI ACWI di ottobre, tabella dei dati normativi del README vincolata da un test; ondata 1: look-through con regioni, ISIN dei titoli nel CSV e valuta di denominazione; cruscotto con archivio e confronto tra revisioni e versione anonimizzata). 0.12.0 rilasciata il 7/11/2026 (PR #60 su `main`, tag `v0.12.0`, GitHub Release con lo zip, merge back PR #61), con T13 (PR #54), T15 capitale umano (PR #55 e #56), T17 cruscotto grafico (PR #57), T16 importatore della composizione degli ETF (PR #58) e il ciclo deciso l'1/11/2026 (PR #59: look-through del portafoglio, ponte e riscatto nel cruscotto, lingue tedesca e francese, file reali degli emittenti). Prima: 0.11.0 del 24/10/2026 (T9, T12, T14 e pre-pubblicazione) e 0.10.0 del 22/10/2026 (ondata 0, T1-T8, T10, T11). Il repository è pubblico dal 24/10/2026, con un ruleset su `main` e `develop`; l'icona del plugin non si aggiunge. Restano al proprietario le prove di installazione da un account senza accesso e in Cowork, e la prova della pubblicazione del cruscotto come Artifact. La base è l'[audit di ottobre 2026](docs/audit-2026-10.md): 65 problemi confermati (11 di gravità alta, 40 media, 14 bassa), raccolti in 14 temi. Ogni voce cita gli ID dei finding. Il dettaglio (file e righe, evidenza, correzioni dei verificatori, fonti) è nel report.

## Decisioni

Prese il 20/10/2026.

1. **0.10.0 correttiva entro il 31/12/2026**, con il fix della CI, i quick win, tutti i temi P0 (T1–T8) e T11.
2. **Repository privato ora, pubblico più avanti.** Licenza, privacy, Windows e packaging si chiudono nella milestone «Pre-pubblicazione», prima di cambiare la visibilità. Il proprietario l'ha reso pubblico il 24/10/2026, dopo la 0.11.0.
3. **Regime dichiarativo: solo principi.** Il motore resta sull'amministrato e la reference del dichiarativo diventa corretta e completa (T3). Non si costruisce un importatore per IBKR o Degiro.
4. **Uscite operative con gate stretti e disclaimer.** La OPZIONE sulla leva di rischio, il «versa fino a €5.300» e il CSV degli ordini restano, ma solo quando le condizioni sono rispettate. Il disclaimer va anche nei commands e nel CSV.
5. **Proposte dell'audit adottate:**
   - regola di rientro mista nel ribilanciamento: a target se costa zero, al bordo banda più un margine se tassato; modulazione per volatilità spenta di default;
   - copie dei dati normativi in ogni skill, con un test di coerenza tra skill;
   - convenzione dei rendimenti «netti» definita in modo esplicito, con conversione solo nell'asset location;
   - parte educativa sulle successioni ammessa;
   - Python minimo 3.11.
6. **F012 è una correzione, non una scelta di design.** In amministrato la base di costo è il costo medio ponderato (art. 6 c. 4 D.Lgs. 461/97). Il LIFO (art. 67 c. 1-bis TUIR) serve a individuare i titoli ceduti in dichiarativo.

Presa l'1/1/2027.

7. **Aggiustamento dei target dal capitale umano: opzione con gate, il default resta la lente** (issue #74). È lo schema della decisione 4: solo su richiesta esplicita, accanto al target invariato, con il disclaimer. Precisa la decisione D1 della spec T15 senza rovesciarla.
   - **Asimmetria**: gate leggero verso meno azioni, perché è prudenziale; gate stretto e tetto verso più azioni, perché alza il rischio su parametri incerti.
   - **Riferimento: un lavoro neutro** (`privato_stabile`), non un'esposizione totale dichiarata: si parte dalle percentuali della pianificazione per obiettivi e si compensa solo lo scarto.
   - **Uno script nuovo nella catena**, che legge i JSON del glide path e della lente; il ribilanciamento continua a leggere il calendario originale.
   - **Tetto di 20 punti verso meno azioni**, con gli euro scoperti nel report (verso più azioni sono 10).
   - **Ammissione asimmetrica**: verso meno azioni gli obiettivi terminanti non essenziali, anche vicini o importanti; verso più azioni solo i desiderabili con almeno 10 anni davanti.

8. **La 0.15.0 esce subito con tutto `develop`** (1/1/2027): prima parte dell'ondata 3, ondata 4 e seguiti, in una sola versione; la 0.16.0 non è più la versione dell'ondata 4. NASpI e parametri 2027 (issue #71) vanno in una versione successiva, dopo le circolari INPS di febbraio. Il canale di installazione è il marketplace `wm-it` di questo repository, non la directory di Anthropic.

## Regole per ogni intervento

- **Propagare.** Ogni correzione si applica a tutte le copie dello stesso dato o della stessa regola in `skills/`, `commands/` e README. Il critico dell'audit ha trovato copie che i finding non coprono, per esempio `coordinamento-zainetto.md:91` e `previdenza-gestione-separata.md:70-71`.
- **Fonti primarie.** Prima di aggiornare il marcatore `Verificato: AAAA-MM` si controllano Normattiva, la Gazzetta Ufficiale, le circolari di INPS e Agenzia delle Entrate e COVIP. Le fonti secondarie servono a trovare un problema, non a chiuderlo.
- **Test che vincolano i numeri.** Si lavora in TDD, con valori chiusi o invarianti. Uno smoke test che controlla solo `rc == 0` non chiude un finding.
- **Citazioni dal 2027.** Doppio riferimento, vecchio e nuovo testo unico, con la mappa di F035 (T11).
- **Gitflow.** `feature/*` verso `develop` con merge commit e branch eliminato dopo il merge; `release/X.Y.Z` verso `main`, con il tag e il merge back su `develop`.

## 0.10.0 — correttiva, entro il 31/12/2026

### Ondata 0 — fine ottobre (chiusa il 20/10/2026, PR #5 e #7-#13)

- [x] Fix pipefail del workflow di freshness, che non apriva mai la issue mensile (PR #5).
- [x] Ricalcolo headless degli Excel con LibreOffice in CI, anticipato da T12. Serve ai test a valori di T4, T5 e T6. Il ricalcolo in locale italiano ha trovato due bug fuori dall'audit, già corretti: le ipotesi di `Scenari` salvate come testo e `TEXT(x;"0.0%")` dipendente dal locale.
- [x] Disclaimer in `commands/pensione.md`, in `commands/pensione-autonomi.md` e nel CSV degli ordini del ribilanciamento (decisione 4). Esteso a tutti i commands, con un test di igiene, e allo stdout del ribilanciamento (PR #9).
- Quick win, sotto le 2 ore ciascuno:
  - [x] **F006.** Quadro RW sempre dovuto per titoli, ETF e cripto presso intermediari esteri. La soglia di €15.000 vale solo per conti e depositi.
  - [x] **F007 (testo) e F051.** Il contributo del datore conta nel plafond di €5.300, il TFR no. Vanno tolti l'appunto di bozza e i dati personali dell'autore dalle reference.
  - [x] **F008.** Detrazione pensionati in `Pubblica!B64` con la formula dell'art. 13 c. 3 TUIR già usata da `netto-pensione.py`.
  - [x] **F002.** Massimale 2026 a €122.295 e prima fascia a €56.224, coerenti tra le skill.
  - [x] **F003, F052 e F042 (testo):**
    - ETF non armonizzati tra gli strumenti non compensabili;
    - scarto di emissione come reddito di capitale;
    - polizze vita esenti IRPEF solo per la componente demografica.
  - [x] **F009 e F010 (testo):**
    - requisiti 2026: via Quota 103, Opzione donna e «Quota 104»;
    - soglia di vecchiaia a 1× l'assegno sociale;
    - portabilità e adesione automatica secondo la L. 199/2025.
  - [x] **F016 (testo) e F038.** Artigiani e commercianti dichiarati fuori perimetro; righe CIPAG ed ENPAM corrette.
  - [x] **F020.** Comunicazione al fondo dei contributi non dedotti in tutte le superfici «Scadenza».
  - [x] **F036 (a)-(d).** Reference cripto: pena, ravvedimento, amministrato dal 2023, Trade Republic.
  - [x] **F017.** Gate della OPZIONE legato a `FINESTRA_DERISK` e alla priorità «discrezionale», con test.
  - [x] **F005 e F056 (parte).** `rendimenti-storici.csv` ancorato a `__file__`; `RENDIMENTO_FP_REALE=0` gestito in ponte-pensione.
  - [x] **F029.** Off-by-one del bootstrap in decumulo-obiettivi.
  - [x] **F060 (b) e F049 (b).** Quota azionaria su tutte le classi in genera-ips, con il mese in italiano; celle TWR vuote invece di −100%.
  - [x] **F025 e riga comune:**
    - «Cosa il plugin NON fa» riscritto;
    - `/revisione` tra i comandi;
    - un solo conteggio dei test;
    - via «default ±5%» da `commands/ribilancia.md`.
  - [x] **F024 (test).** Elenco esplicito dei file obbligati al marcatore in `t_freshness` (`OBBLIGATI_FRESHNESS`, 19 file). I quattro file che ne erano privi sono stati verificati alle fonti e corretti prima di marcarli: in `criptovalute-casi-speciali.md` c'erano errori di sostanza (importi del regime neo-residenti, IVA del mining, localizzazione delle cripto, decorrenza della riforma delle successioni).

**Emerso nell'ondata 0, oltre l'audit:**
- Le fonti primarie hanno smentito l'audit su due punti. Il capitale del fondo pensione resta al 50%: l'aumento al 60% della L. 199/2025 è stato soppresso dal DL 62/2026 prima di entrare in vigore. La CIPAG applica il 5% anche verso la PA. «Quota 104» non risulta da nessuna fonte.
- Il ricalcolo in locale italiano ha trovato due bug negli Excel, corretti nella PR #7.
- I marcatori nuovi sono circoscritti alle parti verificate: dove un file è stato riverificato solo in parte, la data del file intero resta quella di prima.
- Restano da verificare su fonte primaria, e sono esclusi dai marcatori: le righe Inarcassa, Forense, CNPADC ed ENPAP; la leva ETN/ETC su cripto; le minus pregresse di Scalable; gli articoli dei testi unici 2027 che sostituiscono l'art. 13 TUIR e i commi 76-84 della L. 190/2014. Finiscono in T3, T6 e T11.

### Ondata 1 — fiscale (chiusa il 21/10/2026, PR #20, #22, #29)

- [x] **T1 Asimmetria fiscale e zainetto** (P0, L): F003, F011, F012, F042, F052 (PR #20).
  - ETF non armonizzati classificati correttamente.
  - Certificazione delle minus alla chiusura del rapporto (art. 6 c. 5 D.Lgs. 461/97).
  - Costo medio in amministrato.
  - Scarto di emissione e polizze.
  - Test di igiene sulle formulazioni vietate.
- [x] **T2 Importatore estratti broker** (P0, M): F001, F034 (PR #22).
  - «Da classificare» al posto del default «diverso».
  - Scadenza a 4 anni.
  - Conversione 12,5/26 nei due versi.
  - `--json` su file e migliaia in formato italiano.
  - Test numerico sull'esempio: plus compensabili 0, zainetto 800.
- [x] **T3 Broker esteri, dichiarativo e cripto** (P0, M): F006, F036, F053 (PR #29).
  - Quadro RW.
  - Stato per broker, con data di verifica: Trade Republic, Scalable, IBKR, Degiro.
  - Cambio del giorno.
  - Solo principi (decisione 3).

### Ondata 2 — previdenza (chiusa il 21/10/2026, PR #23, #24, #26)

- [x] **T4 Fondo pensione** (P0, L): F007, F010, F014, F020, F037 (PR #24).
  - Quota deducibile nell'Excel.
  - Uscita del forfettario senza tassare contributi non dedotti e rendimenti.
  - Novità della L. 199/2025.
  - Confronto TFR in azienda o nel fondo.
- [x] **T5 Pensione pubblica dipendenti** (P0, L): F002, F008, F009, F013, F062 (PR #23).
  - Foglio Scenari tutto in euro di oggi.
  - Requisiti 2026.
  - Tassi di capitalizzazione.
  - Test contro `netto-pensione.py` e `proiezione-inps.py`.

### Ondata 3 — strumenti (chiusa il 21/10/2026, PR #25, #26, #33)

- [x] **T7 Ribilanciamento tax-aware** (P0, L): F004, F019, F030, F044, F045, F046, F047 (PR #33).
  - Versamenti in entrata.
  - Vendita parziale a costo zero.
  - Aliquota per posizione.
  - Regola di rientro unica e bande coerenti tra script, Excel e skill.
  - Prelievo in decumulo.
- [x] **T6 Autonomi e forfettari** (P0, L): F015, F016, F038, F039 (PR #26).
  - Massimale e minimale.
  - Foglio completo: altri redditi, netto, scenari.
  - Primo test della skill.
- [x] **T8 Pianificazione obiettivi** (P0, L): F017, F018, F022, F029, F040, F041, F043 (PR #25).
  - Glide path nel calcolo del versamento.
  - Convenzione dei rendimenti netti.
  - Test che catturano i mutanti.
  - Dal critico: la serie storica è nominale in USD ma è descritta come reale.

### Trasversale, entro il 31/12

- [x] **T11 Governance normativa** (P1, M): F024, F035.
  - [x] Elenco dei file obbligati al marcatore (PR #13).
  - [x] `references/mappa-nuovo-tuir.md`, per il D.Lgs. 117/2026 che si applica dal 1/1/2027, e doppie citazioni con un test per citazione (PR #34). Le voci «Da verificare» sono state chiuse su Normattiva il 22/10/2026; restano i rinvii del DM 21/02/2013 e il probabile refuso dell'art. 306 c. 6, da seguire con i correttivi.
  - [x] Tabella dello stato dei dati nel README, generata da `run_tests.py --tabella-freshness` (PR #14).
  - [x] Calendario dei parametri annuali: coefficienti di trasformazione 2027-28, legge di bilancio 2027, massimale e requisiti 2027 (PR #14).

### Linea di taglio e rilascio

- A inizio dicembre si valuta l'avanzamento. Se si è in ritardo, T8 e il foglio completo di T6 (F039) passano a una 0.10.1. T11 non slitta, perché il nuovo TUIR entra in vigore il 1/1/2027.
- `release/0.10.0` parte da develop verso metà dicembre. La suite completa, freshness compresa, deve essere verde prima del tag.
- [x] Rilasciata il 22/10/2026, in anticipo sulla linea di taglio: tutti i temi P0 e T11 sono entrati, niente 0.10.1.

## 0.11 — script e test

- [x] **T12 Test e CI che vincolano i numeri** (P1, L): F032, F065 (T12, dopo le quattro PR di T9).
  - [x] Test strutturali su ogni xlsx (fogli, ancore, soglia di formule), Riepilogo del pianificatore e Patrimonio del cruscotto dal ricalcolo, cache del tracker confrontate escludendo le celle volatili.
  - [x] `--json` con valori chiusi (Monte Carlo pensione, netto e ponte; allocatore sul JSON al centesimo); rami avanzati (curvatura, buffer, coefficiente frazionario, sensibilità al PIL).
  - [x] Fixture realistiche (BOM, unità, segno, xmlns); verbali dei mutanti di T2, T3, T13 e T12; tabella strumenti ↔ test nel README generata dal runner.
  - [x] Matrice Python 3.11 e 3.14, con versioni minime delle dipendenze (PR #17).
  - [x] Versione fissata di claude-code nel job validate (PR #15).
- [x] **T9 Interfaccia degli script e flusso dati** (P1, XL): F005, F026, F027, F028, F031, F033, F056, F059 (PR #43, #44, #45 e T9d).
  - [x] Helper `cli()` comune: `--help`, `--set`, `--json`, `--from` (PR #43 e #45).
  - [x] Lettore unico del pianificatore (PR #44).
  - [x] `--dati` per genera-ips e per il ribilanciamento (con `--zainetto` dal JSON dell'importatore e `--out`), sezione «Dove lavorare» in ogni skill con `${CLAUDE_SKILL_DIR}` e `userConfig.cartella_lavoro`, vocabolario unico della categoria fiscale e glossario nel README (T9d).
  - [x] Catena `--json` → `--from` tra gli script (T9c): importa-previdenza → proiezione INPS → Monte Carlo → netto e ponte, con `--json` anche su glide path e Monte Carlo degli obiettivi.
- [x] **T10 Revisione annuale** (P1, M): F049, F050, F060, F064 (PR #12, #18). Anticipato: non dipendeva davvero da T4 e T7.
  - [x] TWR con 120 righe e ultima riga dinamica, Leggimi con i limiti.
  - [x] Costi dell'anno (trasparenza, non da sottrarre di nuovo).
  - [x] Semaforo per priorità (85/75/60%).
  - [x] In più, da F030: soglia 5/25 per classe nel cruscotto e nella riga aggregata del tracker.
  - [x] Contratto di input della revisione (F031): tabella dominio → script `--json` → campo → cella in `it-revisione/SKILL.md` (T9c).

### Linea di taglio e rilascio della 0.11.0

- Criteri: T9 e T12 chiusi, le voci di «Pre-pubblicazione» spuntate o motivate come riservate al proprietario (visibilità, branch protection, icona, prove di installazione da account esterno e in Cowork).
- `release/0.11.0` parte da `develop` → PR su `main` con merge commit → tag `v0.11.0` → `release.yml` (suite completa con freshness, zip con LICENSE e NOTICE) → merge back di `main` su `develop`.
- Finestra: i marcatori più vecchi sono del 2026-06 e scadono a giugno 2027; `release.yml` esegue anche la freshness, quindi il tag va dato prima, oppure dopo una riverifica alle fonti.
- [x] Su `main` il 24/10/2026 (PR #50, merge back con la #51): T9 (PR #43-#46), T12 (#47), T14 (#48), pre-pubblicazione (#49). `release.yml` collaudato su `main` con l'avvio manuale (suite completa con freshness verde, zip come artifact).
- [x] Tag `v0.11.0` su `main` dato dal proprietario (dalla sessione cloud il push dei tag è respinto con un 403); `release.yml` (run 40123407611) ha pubblicato la GitHub Release con lo zip.

## Pre-pubblicazione — prima di rendere pubblico il repository

- [x] **Licenza** (PR #16):
  - LICENSE e NOTICE (Apache-2.0) nel repository e nello zip, cioè in `INCLUDI` di `scripts/pacchetto.py`;
  - SHA dell'upstream fissato: l'ultimo commit prima della rimozione è `ef165e4160`; il confronto non trova righe di testo in comune con l'upstream;
  - sezione Licenza riscritta e link all'upstream fissato al commit. Il campo `upstream` di `plugin.json` resta a T14.
- [x] **Privacy dei dati utente:**
  - [x] inventario dei campi che ogni script stampa: nessuna chiamata di rete; solo importa-previdenza stampa dati identificativi (intestatario e data di nascita);
  - [x] flag `--anonimo` in importa-previdenza (PR #27): omette intestatario e data di nascita, stampa solo l'età;
  - [x] sezione «Dove vanno i tuoi dati» nel README.
- [x] **Windows ed encoding.** UTF-8 forzato su stdout e in tutte le `open()`, più `windows-latest` nella CI: prima 11 script su 13 andavano in crash con cp1252 su qualsiasi output e gli altri 2 su percorsi specifici (T9a).
- [x] **Formati italiani** (T9a):
  - [x] punto per le migliaia e virgola per i decimali in tutti gli script, via `numero()`, `euro()` e `pct()`;
  - [x] CSV degli ordini apribile in Excel italiano, con `;` come separatore, la virgola decimale e il BOM.
- [x] **T14 Authoring, documentazione e packaging** (P2, M): F023, F025, F051, F057, F058, F061, F066.
  - [x] description entro i 1.024 caratteri, quotate per un parser YAML stretto, con `metadata.version` per skill e i trigger non gestiti di it-pianificazione (riscatto, ricongiunzione, totalizzazione) dichiarati fuori perimetro;
  - [x] CHANGELOG.md, con la storia delle skill tolta dai SKILL.md;
  - [x] commands come alias delle skill (`disable-model-invocation`, `argument-hint`, `$ARGUMENTS`);
  - [x] plugin.json senza warning: `upstream` in `metadata`, `claude plugin validate --strict` nella CI (resta solo ICON_MISSING del controllo per il plugin directory, che non cambia l'esito: il proprietario ha deciso il 24/10/2026 di non aggiungere l'icona);
  - [x] indici nelle reference da 100 righe in su, istruzioni di aggiornamento nel README (`claude plugin update`, auto-update, `--scope`), titolo e lingua italiana nell'IPS in Word.
- [ ] Prova di installazione da zero, da un account senza accesso al repository, e in Cowork con lo zip della release. Fatte il 21 e il 24/10/2026 le prove in profili Claude Code vuoti: marketplace locale, marketplace da GitHub (con le credenziali della sessione), `--config` e `/plugin configure` della cartella di lavoro, script lanciati dalla copia in cache, zip estratto e validato con `--strict` (verbale in `docs/sviluppo/verbale-installazione-2026-10-24.md`). **Restano al proprietario**: GitHub da un account senza accesso, possibile dal 24/10/2026 con il repository pubblico, e l'upload in Cowork, che richiede la sua interfaccia; i passi sono nel verbale.
- [x] Supply chain della CI: action fissate per SHA con test di igiene, claude-code a versione fissa (PR #15). Dependabot su pip non serve: le dipendenze hanno solo versioni minime.
- [x] Rilettura degli output operativi rispetto alla postura «educativa» (decisione 4): OPZIONE e tetto dei €5.300 con il loro gate, CSV degli ordini con la categoria del vocabolario e i dati d'esempio dichiarati, IPS d'esempio dichiarato in copertina, leve previdenziali come scenari nelle skill (verbale in `docs/sviluppo/verbale-rilettura-output-2026-10-24.md`).
- [x] README coerente con un repository pubblico: marketplace e Releases, aggiornamenti (`claude plugin update`, auto-update, `--scope`), opzione della cartella di lavoro, CHANGELOG.md.

## Dopo — da decidere

- [x] **T13 Estensioni** (P1, L): F021, F054, F055, F063 (PR #32 e #54).
  - [x] Reference sui dividendi esteri e su successione e donazione (F021, F054), anticipate nella 0.10.0 con l'indice, i rimandi da it-rebalance e it-pianificazione-obiettivi e i test sui numeri (PR #32).
  - [x] Riscatto della laurea (F055, PR #54): sezione in `previdenza-obbligatoria.md` e, oltre la proposta dell'audit («solo sezione e `--set`»), lo script `riscatto-laurea.py` nella catena `--json` → `--from`, deciso dal proprietario il 24/10/2026 («implementare le ultime funzioni rimaste»).
  - [x] Casi frequenti del freelance (F063, PR #54): rivalsa del 4%, saldo e acconti con l'esempio primo anno contro secondo, eccedenza LM49 → RP21, Pattern A6.

  Il confronto TFR contro fondo (F037) e il prelievo in decumulo (F046) sono già in T4 e T7.

- [x] **T15 Capitale umano, lente diagnostica** (P2, L): spec `docs/sviluppo/specs/2026-10-25-capitale-umano-design.md`, piano `docs/sviluppo/piani/2026-10-25-capitale-umano.md`.
  - [x] `capitale-umano.py`, profili, esempi, reference, comando `/capitale-umano` e Step 8 di it-pianificazione-obiettivi.
  - [x] Diagnosi 1-5 con la riga di equivalenza.
  - [x] Integrazione in `it-revisione` (contratto di input e template).
  - [x] Test con valori chiusi, invarianti e il caso di Ibbotson et al. 2007.
  - [x] Gli otto minori della revisione finale: proiezione a tre contenitori con TFR e contributi trasferiti, orizzonte dei pensionati, P50, sensibilità in punti, `stato_sorpasso`, chiavi non riconosciute, mediana del Monte Carlo spiegata.
  - [x] Sviluppi successivi, nel programma di completamento (ondata 4): polizza vita (Ibbotson et al. cap. 3; Chen et al. 2006), con la PR #78; aggiustamento dei target, come opzione a richiesta che non modifica l'allocazione (fatto e revisionato l'1/1/2027, con la pull request #85 su `develop`).
- [x] **T17 Cruscotto grafico e Artifact** (P2, M): spec `docs/sviluppo/specs/2026-10-25-cruscotto-grafico-design.md`, piano `docs/sviluppo/piani/2026-10-25-cruscotto-grafico.md`.
  - [x] `ribilanciamento-multibroker.py --json`.
  - [x] `genera-cruscotto.py`: firme dei JSON, bundle minimo, errori espliciti.
  - [x] `cruscotto.html`: nove sezioni in SVG, tema chiaro e scuro, larghezza da telefono, nessuna risorsa esterna.
  - [x] Test in Chromium con Playwright, obbligatori in CI.
  - [x] Passo 6 di it-revisione e comando `/cruscotto`, con la conferma prima di pubblicare l'Artifact.
  - [ ] Prova manuale della pubblicazione in claude.ai e in Cowork alla prossima release.
  - [x] Ponte pensione e riscatto della laurea nella sezione Pensione del cruscotto (1/11/2026): i due JSON, prima riconosciuti e saltati, disegnano probabilità e capitale del ponte, RITA e costo permanente, oneri e rientro del riscatto.
  - [x] Archivio delle revisioni e confronto con la precedente (14/11/2026): `--archivia`, `--solo-dati`, `--precedente`; sezione «Rispetto alla revisione del …» nella pagina, confronto nel report di it-revisione. Spec `docs/sviluppo/specs/2026-11-14-completamento-roadmap-design.md` §7.1, piano `docs/sviluppo/piani/2026-11-14-ondata-1-cruscotto.md`.
  - [x] Versione anonimizzata per la condivisione (14/11/2026): `--anonimo`, importi in indice, senza nomi di obiettivi e broker, con il limite dichiarato (l'ordine di grandezza del reddito si può ancora stimare). Spec §7.2, stesso piano.
- [ ] **T16 Fonti dati esterne e connettori** (P2). Principio: gli script di calcolo restano offline; il dato si procura a parte (importatore su file, o Claude che lo scarica nella cartella di lavoro) e lo script legge un file locale. Per ogni fonte si annotano licenza (quelle a pagamento non si ridistribuiscono nel repository) e mese di verifica.

  - [x] **Composizione degli ETF** (alta priorità): spec `docs/sviluppo/specs/2026-10-25-composizione-etf-design.md`, piano `docs/sviluppo/piani/2026-10-25-composizione-etf.md`. `importa-composizione-etf.py` legge i file delle posizioni di iShares, Xtrackers, Vanguard, Amundi e SPDR (CSV o XLSX, italiano o inglese) e scrive `composizione.csv` per settore GICS e paese ISO; `capitale-umano.py` lo legge per la diagnosi 4, accanto al vecchio formato compilato a mano. Layout di Xtrackers e SPDR verificati su file reali il 25/10/2026; iShares (sito italiano, CSV), Vanguard (sito italiano, XLSX in ICB) e Amundi (sito italiano, «Composizione dell'indice» letta come file di ripartizione) su file reali forniti dal proprietario il 7/11/2026. Nello stesso giorno anche il «Fund Holdings» di Amundi (ETF a swap, replica sintetica segnalata) e il «Constituent» di Xtrackers dal sito tedesco. Restano da confermare: iShares dal sito britannico, Amundi dai siti tedesco e francese.
  - [x] **Look-through del portafoglio** (evolutiva C, decisa l'1/11/2026): spec `docs/sviluppo/specs/2026-11-01-look-through-design.md`, piano `docs/sviluppo/piani/2026-11-01-look-through.md`. `look-through-portafoglio.py` aggrega settori, paesi e primi titoli su tutte le posizioni, pesati per controvalore, con la copertura per dimensione; le posizioni arrivano dall'estratto del broker (`importa-estratto-broker.py --json`) o dal `--dati` del capitale umano, con l'ISIN come chiave (`--isin` dell'importatore); `capitale-umano.py` legge il campo `isin`; l'importatore scrive le righe `titolo` (primi dieci, peso nel fondo); `--json` per `it-revisione` e sezione «Look-through» del cruscotto. Sviluppi fatti il 14/11/2026 sul branch di lavoro, nel programma di completamento (ondata 1; spec `docs/sviluppo/specs/2026-11-14-completamento-roadmap-design.md`, §7.3-7.5, piano `docs/sviluppo/piani/2026-11-14-ondata-1-look-through.md`): regioni come dimensione (ONU M49); ISIN dei titoli nel CSV (colonna `isin`), per sommare anche senza la chiave del nome; valuta di denominazione, con `--copertura` per le classi con copertura del cambio.
  - [x] **Lingue tedesca e francese** (1/11/2026): sinonimi delle intestazioni, dei settori GICS (con i nomi ICB esclusivi), dei paesi dei file reali, delle esclusioni e delle etichette della data per gli export di Xtrackers e Amundi dai siti tedesco e francese; solo dati nelle tabelle, nessun cambio al motore; verificato su file sintetici (`composizione-xtrackers-de.csv`, `composizione-amundi-fr.csv`), da confermare su un file reale come iShares, Vanguard e Amundi.

  | Priorità | Dato | Serve per | Fonte | Forma |
  |---|---|---|---|---|
  | Alta, fatta | Composizione degli ETF per settore e paese | Diagnosi 4 del capitale umano; look-through del portafoglio | File delle posizioni di iShares, Xtrackers, Vanguard, Amundi, SPDR | `importa-composizione-etf.py` → `composizione.csv` |
  | Media, fatta | Tasso reale privo di rischio dell'area euro | `R_F` del capitale umano | BCE Data Portal (curva AAA a 10 anni meno inflazione attesa della Survey of Professional Forecasters); BTP€i come confronto | Default 1% con misura e marcatore; `--set R_F`; rilettura a dicembre |
  | Media, fatta | Perdita del lavoro per tipo di contratto | `p_u` dei profili (`durata_anni` resta giudizio: nessuna fonte pubblica) | ISTAT, componente longitudinale delle forze di lavoro, Prospetto 5A | Calibrazione annuale nel CSV dei profili, con `Verificato:`; rilettura a ottobre |
  | Media, da febbraio 2027 | Parametri NASpI | `sostituzione_naspi` | Circolare INPS annuale sui massimali | Manuale, nella freshness |
  | Bassa, fatta | Volatilità dei redditi da lavoro (per settore non c'è una fonte aperta) | `sigma_h` dei profili | GRID Italia (dati INPS 1985-2016); Jappelli e Pistaferri come confronto | Calcolo citato nel CSV; si rifà quando GRID aggiorna |
  | Bassa, fatta | Rendimenti azionari europei e mondiali | Bootstrap non solo USA, come prova di robustezza | Kenneth French Data Library (gratuita); MSCI, DMS (a pagamento, non usate) | `importa-rendimenti.py` → CSV per `--set FILE_STORICO` |
  | Bassa, fatta | Pesi settoriali dell'indice mondiale | `PESI_MONDO` di `capitale-umano.py` | Scheda MSCI ACWI | A ogni release, con marcatore |

### Linea di taglio e rilascio della 0.12.0

- Dentro: T13, T15, T16 (importatore, look-through, lingue, file reali), T17 (cruscotto, ponte e riscatto). Skill: it-pianificazione-obiettivi 0.24, it-revisione 0.9, it-rebalance 0.8, it-pianificazione 0.13, it-pianificazione-autonomi 0.5, it-tax-optimization 0.11.
- [x] `release/0.12.0` da `develop` il 7/11/2026 (versione nei manifest, sezione v0.12.0 del changelog, README e ROADMAP) → PR #60 su `main` con merge commit (`9119a7a`) → tag `v0.12.0` dato dal proprietario → `release.yml` (run 42378501167) verde, GitHub Release con lo zip di 92 file → merge back di `main` su `develop` con la PR #61.
- Freshness: nessun marcatore scade prima del 2027-06, quindi `release.yml` è passato senza riverifiche.

### Programma di completamento (deciso il 14/11/2026)

Il proprietario ha chiesto di completare le voci rimaste aperte: gli «sviluppi successivi» di T15, T16 e T17, le righe ancora da fare della tabella delle fonti di T16 e i dati già usciti del calendario del README. Spec: `docs/sviluppo/specs/2026-11-14-completamento-roadmap-design.md`. Cinque ondate e tre rilasci, che sono obiettivi e non impegni; le ondate 2, 3 e 4 avranno ciascuna la propria spec prima del piano.

- [x] **Ondata 0 — dati già pubblicati e igiene** (0.13.0), fatta il 14/11/2026 sul branch di lavoro, da unire a `develop`: piano `docs/sviluppo/piani/2026-11-14-ondata-0-dati-pubblicati.md`.
  - [x] Coefficienti di trasformazione 2027-2028 (decreto direttoriale del 16/10/2026) in script, reference, skill e nei due Excel previdenziali.
  - [x] Tasso di capitalizzazione 2026 (nota ISTAT del 16/10/2026) e anno corrente fissabile in `importa-previdenza.py`.
  - [x] `PESI_MONDO` dalla scheda MSCI ACWI del 30/10/2026, con il marcatore obbligatorio.
  - [x] Tabella «Stato dei dati normativi» del README vincolata da un test.
- [x] **Ondata 1 — cruscotto e look-through** (0.13.0, entro metà dicembre 2026): piani `docs/sviluppo/piani/2026-11-14-ondata-1-look-through.md` e `docs/sviluppo/piani/2026-11-14-ondata-1-cruscotto.md`.
  - [x] Look-through: regioni come dimensione, ISIN dei titoli in `composizione.csv`, valuta di denominazione (fatto il 14/11/2026 sul branch di lavoro, da unire a `develop`).
  - [x] Cruscotto: archivio e confronto tra due revisioni, versione anonimizzata per la condivisione (fatto il 14/11/2026 sul branch di lavoro, da unire a `develop`).
- [x] **Ondata 2 — capitale umano, il modello** (0.14.0, che esce con la sola ondata 2: decisione del proprietario, 30/11/2026), fatta il 30/11/2026 e unita a `develop` con la PR #67 (merge commit `9cc0ef0`): spec `docs/sviluppo/specs/2026-11-30-ondata-2-capitale-umano-design.md`, piani `docs/sviluppo/piani/2026-11-30-ondata-2-volatilita.md` e `docs/sviluppo/piani/2026-11-30-ondata-2-nucleo.md`.
  - [x] Volatilità personale del reddito dall'estratto INPS: sezione «VOLATILITÀ DEL REDDITO» in `importa-previdenza.py`, con l'indicazione per `sigma_h` (osservata moltiplicata per la radice del 20% di quota permanente) e il suo intervallo.
  - [x] Secondo reddito del nucleo: `capitale-umano.py` accetta `persone` (una o due), con le cinque diagnosi sul nucleo, la correlazione tra i redditi e «il reddito si ferma»; cruscotto e `it-revisione` leggono il nucleo (fatto il 30/11/2026 sul branch di lavoro, da unire a `develop`).
- [ ] **Ondata 3 — calibrazione e parametri 2027** (0.15.0; issue #71), divisa in due parti il 30/12/2026 per decisione del proprietario: quattro voci su sei non dipendono dalle circolari INPS.
  - [x] Prima parte, calibrazione e rendimenti non USA (voci 3.1, 3.2, 3.4 e 3.5), fatta il 30/12/2026 e unita a `develop` con la PR #80 (merge commit `817aefb`, 31/12/2026): `R_F` con misura e fonte, `p_u` e `sigma_h` dei profili ricalibrati su ISTAT e GRID, `importa-rendimenti.py` e i quattro script che dichiarano la serie letta. Spec `docs/sviluppo/specs/2026-12-30-ondata-3-calibrazione-design.md`, piano `docs/sviluppo/piani/2026-12-30-ondata-3-calibrazione.md`. Seguiti (issue #81) uniti a `develop` con la PR #82 (merge commit `0fcbc6f`, 31/12/2026): il cruscotto rifiuta i risultati con una serie propria, la copia della serie del plugin riconosciuta dai dati, i CSV di un Excel italiano, errori più chiari, le durate Eurostat rilette; la quota permanente è decisa (31/12/2026: forchetta 20%-40% nel report, su `develop` con la PR #83); resta al proprietario il metodo per `sigma_h` di `privato_stabile`.
  - [ ] Seconda parte, da febbraio 2027, quando sono uscite le circolari INPS: NASpI (3.3) e parametri 2027 del calendario (3.6).
  - [x] Igiene della suite, dalla revisione finale dell'ondata 0 (issue #72, fatta il 29/12/2026): il test del filtro `--only`/`--skip` pretendeva che il test di freshness passasse, e dalla scadenza dei marcatori di giugno 2026 avrebbe fermato la CI delle PR: ora controlla la selezione e non l'esito; `_json_esempio()` fissava `ANNI=25` con l'età della persona della fixture calcolata sulla data di oggi, e i test del cruscotto sarebbero caduti ai suoi 38 anni arrotondati (metà settembre 2027): ora l'età della fixture è ferma a 37.
- [x] **Ondata 4 — postura** (0.16.0, prima di giugno 2027 o dopo la riverifica dei marcatori): polizza vita, su `develop`; aggiustamento dei target, fatto e revisionato l'1/1/2027, con la pull request #85 su `develop`.
  - [x] Polizza vita, modello: `fabbisogno-protezione.py` (fabbisogno in caso di morte e invalidità, forma e fisco della copertura), tre reference, comando `/protezione` e Step 9 di it-pianificazione-obiettivi, fatto il 29/12/2026 e unito a `develop` con la PR #78 (merge commit `cd4873d`; issue #73 chiusa): spec `docs/sviluppo/specs/2026-12-29-ondata-4-protezione-design.md`, piano `docs/sviluppo/piani/2026-12-29-ondata-4-protezione-modello.md`.
  - [x] Polizza vita, cruscotto e revisione annuale: sezione «Protezione» del cruscotto (anche anonimizzata e nel confronto tra revisioni) e contratto di input di it-revisione, fatto il 29/12/2026 e unito a `develop` con la PR #78 (merge commit `cd4873d`): secondo piano `docs/sviluppo/piani/2026-12-29-ondata-4-protezione-cruscotto.md`.
  - [x] Aggiustamento dei target (voce 4.2, issue #74, ancora aperta), fatto e revisionato l'1/1/2027, con la pull request #85 su `develop`: `aggiustamento-target.py`, opzione con gate asimmetrico nello Step 8 di it-pianificazione-obiettivi, comando `/aggiustamento-target`, reference e richiamo in it-revisione (decisione 7). Spec `docs/sviluppo/specs/2027-01-01-ondata-4-aggiustamento-target-design.md`, piano `docs/sviluppo/piani/2027-01-01-ondata-4-aggiustamento-target.md`.

### Linea di taglio e rilascio della 0.13.0

- Dentro: le ondate 0 e 1 del programma di completamento (dati già pubblicati; look-through e cruscotto). Skill: it-pianificazione-obiettivi 0.25, it-revisione 0.10, it-rebalance 0.8, it-pianificazione 0.14, it-pianificazione-autonomi 0.6, it-tax-optimization 0.11.
- [x] Pull request del branch di lavoro su `develop`: PR #63, unita il 30/11/2026 (merge commit `434d330`) dopo la revisione del codice, che ha trovato reversibile la versione anonimizzata (indici a piena precisione) e l'ha fatta correggere prima del merge.
- [x] `release/0.13.0` da `develop` il 30/11/2026 (versione nei manifest, sezione v0.13.0 del changelog al posto di «Non rilasciato», README e ROADMAP; scheda MSCI ACWI ricontrollata: è ancora quella del 30/10/2026) → PR #64 su `main` con merge commit (`2af34f2`) → tag `v0.13.0` dato dal proprietario → `release.yml` (run 46509053352) verde, GitHub Release con lo zip di 92 file → merge back di `main` su `develop` con la PR #65.
- [ ] Prove manuali: installazione da un account senza accesso, caricamento in Cowork, pubblicazione del cruscotto come Artifact (anche della versione anonimizzata).
- Freshness: nessun marcatore scade prima del 2027-06; il passo 1 di «Release» nel README chiede comunque di riverificarli.

### Rilascio della 0.14.0

- Dentro: l'ondata 2 del programma di completamento. Skill: it-pianificazione 0.15, it-pianificazione-obiettivi 0.26, it-revisione 0.11; it-rebalance 0.8, it-pianificazione-autonomi 0.6, it-tax-optimization 0.11 invariate.
- [x] Pull request del branch di lavoro su `develop`: PR #67, unita il 30/11/2026 (merge commit `9cc0ef0`) dopo la revisione finale dell'intero branch e una passata di correzioni (esito in `docs/sviluppo/revisioni/esito-ondata-2.json`).
- [x] `release/0.14.0` da `develop` il 01/12/2026 (versione nei manifest, sezione v0.14.0 del changelog al posto di «Non rilasciato», README e ROADMAP; scheda MSCI ACWI ricontrollata: è ancora quella del 30/10/2026) → PR #68 su `main` con merge commit (`50f82d3`) → merge back di `main` su `develop` con la PR #69 (`fed7b8f`).
- [x] Tag `v0.14.0` su `50f82d3`, dato dal proprietario il 01/12/2026 (dalla sessione cloud il tag è respinto, con git e dalle API) → `release.yml` (run 46599948491) verde, GitHub Release con lo zip di 93 file.
- [ ] Prova del proprietario sul proprio estratto INPS: sezione «VOLATILITÀ DEL REDDITO», in particolare gli anni esclusi per disoccupazione.

### Rilascio della 0.15.0

- Dentro: la prima parte dell'ondata 3 (PR #80, #82, #83, #84), l'ondata 4 (PR #76, #78, #79, #85) e i seguiti dell'1/1/2027: `--set` che rifiuta funzioni e moduli in tutti gli script del motore, le ipotesi della lente nel report dell'aggiustamento, i pesi MSCI ACWI della scheda del 30/11/2026, il comunicato in GU n. 252 nella fonte dei due Excel previdenziali. Skill: it-pianificazione-obiettivi 0.31, it-pianificazione 0.18, it-pianificazione-autonomi 0.7, it-revisione 0.15, it-rebalance 0.9, it-tax-optimization 0.12.
- [x] Branch di sessione come branch di rilascio (versione nei manifest, sezione v0.15.0 del changelog al posto di «Non rilasciato», README e ROADMAP) → PR #86 su `main` con merge commit (`08d625e`, 2/1/2027) → tag `v0.15.0` dato dal proprietario il 2/1/2027 → `release.yml` (run 53285035209) verde, GitHub Release con lo zip → merge back di `main` su `develop` con la PR #87 (`f8f9e53`).
- [ ] Installazione dal marketplace `wm-it` sull'account del proprietario e uso nel progetto; con questa si chiudono anche le prove manuali rimaste (Cowork, account senza accesso).
- Rimandati, con il motivo: il cruscotto non dichiara i dati d'esempio del glide path (andrebbe fatto per tutti i lettori del pianificatore, allocatore e Monte Carlo compresi: vuole una spec); il workflow `progetto` sulle issue fallisce per il token `PROJECT_TOKEN` (`unknown owner type`), che rigenera il proprietario.
- Da sapere: `marketplace add eugeniorende/wealth-management-it` legge il branch predefinito, che è `develop`; subito dopo il merge back coincide con il rilascio, poi porta il lavoro in corso con l'etichetta dell'ultima versione.

### Rilascio della 0.15.1

- Dentro: i due difetti emersi dalla prima revisione su dati veri (PR #89, merge commit `ec6ab57`): tabella dell'allocatore con nomi lunghi; riserva permanente già piena dichiarata coperta nel Monte Carlo degli obiettivi e fuori dalla probabilità minima degli essenziali nel cruscotto. Con la PR #88 anche il workflow `progetto` via GraphQL, che dalla PR #89 funziona. Skill: it-pianificazione-obiettivi 0.32, it-revisione 0.16. Scheda MSCI ACWI ricontrollata il 2/1/2027: è ancora quella del 30/11/2026.
- [ ] Branch di sessione come branch di rilascio → pull request su `main` con merge commit → tag `v0.15.1` dato dal proprietario → `release.yml` → merge back di `main` su `develop`.

Fuori dal programma, perché non si chiudono con il lavoro: le riverifiche di giugno e ottobre 2027, la citazione principale sul testo unico nuovo quando la prassi dell'Agenzia lo segue, i correttivi del D.Lgs. 117/2026. Restano nel calendario del README.

## Fuori dal codice

- [x] Branch protection su `main` e `develop`: dal 24/10/2026, con il repository pubblico, il proprietario ha attivato un ruleset su entrambi i branch (niente cancellazione né force push, check obbligatori `test` e `validate`).
