# Ondata 4 — protezione: fabbisogno in caso di morte e di invalidità, forma e fisco della copertura (design)

Stato: approvata dal proprietario il 29/12/2026, dopo la lettura di un revisore con contesto fresco (venti scelte del progettista al §14). Issue #73 (milestone 0.16.0). Programma: `docs/sviluppo/specs/2026-11-14-completamento-roadmap-design.md`, voce 4.1. La voce 4.2 (aggiustamento dei target, issue #74) resta fuori: aspetta la decisione sulla postura.

## 1. Intento

Chi vive del proprio lavoro ha nel capitale umano il bene più grande, e la lente del capitale umano oggi dice quanto vale ma non cosa succede se viene a mancare: la reference lo dichiara tra i limiti («morte e invalidità non ci sono, e nemmeno la pensione ai superstiti»). Questa ondata risponde a tre domande:

1. **Quanto manca a chi resta** se uno dei redditi del nucleo si ferma per morte o per invalidità totale e permanente.
2. **Per quanto tempo e con quale andamento**: il fabbisogno anno per anno, da cui si leggono durata e forma di una copertura.
3. **Cosa dice il fisco**: quali caratteristiche deve avere un contratto perché i premi siano detraibili nel 730, quanto vale la detrazione per quel nucleo, come sono trattate le somme all'incasso.

È una diagnosi con una lettura operativa dietro un gate, nello spirito della decisione 4 della ROADMAP. Non nomina prodotti né compagnie, non stima premi, non dice «compra».

## 2. Obiettivi, non obiettivi, anti-obiettivi

**Obiettivi**

1. Uno script nuovo, `fabbisogno-protezione.py`, nella catena `--json` → `--from` dopo `capitale-umano.py`.
2. Due eventi (morte; invalidità totale e permanente) e due misure del fabbisogno (reddito perso; bisogni di chi resta), una riga per ciascun reddito del nucleo.
3. Il fabbisogno anno per anno e la sua lettura (picco, anno in cui si esaurisce, andamento), confrontato con le coperture che l'utente dichiara di avere.
4. Il conto della detrazione dei premi per ciascun contribuente del nucleo, con i tetti e le riduzioni per reddito nell'ordine di legge.
5. Tre reference con fonti primarie, marcatore `Verificato: 2026-12` e doppia citazione sui testi unici in vigore dal 1/1/2027.
6. Comando `/protezione`, sezione nel cruscotto, lettura in `it-revisione`.
7. Nessun numero delle cinque diagnosi del capitale umano cambia: `capitale-umano.py` guadagna solo campi nel JSON.

**Non obiettivi**

- L'ottimizzazione congiunta di polizza e portafoglio di Chen, Ibbotson, Milevsky e Zhu (2006): qui se ne usano le grandezze, non la funzione di utilità (limite dichiarato, §13).
- L'invalidità parziale (assegno ordinario di invalidità come evento), l'inabilità temporanea, la non autosufficienza in età anziana come fabbisogno. La non autosufficienza entra solo nel conto fiscale, perché ha un tetto suo.
- Invalidità civile e rendite INAIL: regimi distinti, citati nella reference per delimitare il perimetro.
- Casse professionali: fuori, come nel resto del plugin. Dentro: FPLD e Gestione Separata.
- Polizze di investimento (rami I, III, V a contenuto finanziario): restano in `asset-location.md`.

**Anti-obiettivi**

- Un nome di prodotto, di compagnia o di comparatore in qualunque uscita.
- Un premio stimato dal plugin: il premio lo dichiara l'utente.
- Un fabbisogno stampato come raccomandazione («devi assicurarti per…»).
- Un dato normativo senza fonte primaria dentro un marcatore.
- Una persona senza nessuno a carico che legge un fabbisogno positivo, o uno zero senza spiegazione.

## 3. Vincoli

- Regole del repository (ROADMAP «Regole per ogni intervento», HANDOFF §4): TDD con valori chiusi o invarianti, fonti primarie, propagazione a tutte le copie, revisione avversariale prima del merge, CI verde, nessun dato personale reale.
- Decisione 4 della ROADMAP: uscite operative solo con gate stretto e disclaimer, anche nel JSON e nella pagina.
- Decisione D1 della spec T15: la lente non modifica target né allocazione. Questa ondata non la tocca.
- Gli script non fanno chiamate di rete.
- Compatibilità: i JSON di `capitale-umano.py` della 0.14.0 restano leggibili dal cruscotto; lo script nuovo rifiuta con un messaggio un JSON del capitale umano senza i campi nuovi e dice come rigenerarlo.
- Date: i marcatori nuovi sono `2026-12`; la legge di bilancio 2027 non è in Gazzetta al 29/12/2026 (§12).

## 4. Approcci considerati

| # | Approccio | Pro | Contro |
|---|---|---|---|
| 1 | **Script nuovo nella catena**, che legge il JSON del capitale umano | La lente resta lente, con i suoi numeri e i suoi test; norme e uscita operativa in un file solo; segue il modello di ponte e riscatto | Uno script e un comando in più; il JSON del capitale umano guadagna campi |
| 2 | Sesta diagnosi dentro `capitale-umano.py` | Un comando solo | Script già di 1.134 righe che si dichiara «lente, non target»; ci entrerebbero norme con la loro freshness e un'uscita operativa |
| 3 | Skill nuova dedicata | Separazione netta | Il fabbisogno poggia per intero sul capitale umano; una settima skill aggiunge contesto sempre caricato |

**Scelta del proprietario (29/12/2026): il primo.** Scelte del proprietario nella stessa conversazione: entrambe le misure del fabbisogno; morte e invalidità; fisco e forma della copertura nel tempo.

## 5. Il modello

Tutto in euro di oggi, termini reali, redditi netti, sul percorso atteso della proiezione del capitale umano (nessun Monte Carlo: §13). L'evento si suppone all'inizio dell'anno *t*, contato da oggi (*t* = 0): gli anni sono anni da oggi, mai anni di calendario, così lo script non dipende dalla data corrente.

**La serie di ciascuna persona finisce all'anno prima della sua pensione**, per entrambi gli eventi: dopo, il reddito da lavoro non c'è più, in caso di morte vale la reversibilità sulla pensione in pagamento e l'invalidità non ha più un reddito da proteggere. Quel tratto è fuori dal modello (limite dichiarato). Per una persona già in pensione lo script non calcola nulla e lo dice.

### 5.1 Chi dipende dal reddito

L'utente dichiara in `--dati`:

- `legame`: `coniugi` (anche unione civile) o `conviventi`; assente solo se non c'è un partner;
- `a_carico`: una lista di persone a carico, ciascuna con `tipo`, `eta` ed `eta_fine` (default `ETA_FINE` della lente, 90). I tipi: `partner`, per il coniuge o convivente **senza un reddito proprio nella lente** (il nucleo monoreddito: la lente resta con una persona, e il partner entra qui, con `reddito_imponibile` facoltativo, default 0); `figlio`, con `studi` (`scuola`, `universita`, `nessuno`) e `inabile` (default falso); `altro` per chiunque altro dipenda dal reddito, con `fino_a_eta` facoltativo. Al più un `partner`, e solo se la lente ha una persona: con due persone nella lente il partner è l'altra persona.

**Orizzonte di dipendenza** di ciascun reddito, **solo per la morte**: con un partner (l'altra persona della lente o un `partner` a carico), fino all'età finale del partner; con soli figli, fino a che l'ultimo raggiunge `ETA_AUTONOMIA` (default 26, parametro); un figlio inabile o un `altro` senza `fino_a_eta` porta l'orizzonte alla **propria** età finale (quella di chi è a carico). In caso di morte i redditi e la pensione persi si contano solo dentro l'orizzonte. Per l'invalidità l'orizzonte è sempre l'età finale della persona colpita, con o senza persone a carico.

**Nessuno a carico** (una persona sola senza `a_carico`): lo script non calcola il fabbisogno in caso di morte e lo dice in una riga («nessuna persona dipende da questo reddito: nessun fabbisogno in caso di morte»); l'invalidità si calcola comunque, perché riguarda la persona stessa.

### 5.2 Misura principale: il reddito perso

Per la persona *i* e l'anno *t*:

```
morte:       F1_m(i,t) = (1 − c_i) × [HC_i(t) + PP_i(t)] − S_i(t) − D_m(i,t)
invalidità:  F1_v(i,t) =            HC_i(t) + PP_i(t)   − I_i(t) − D_v(i,t) + A_i(t)
```

- `HC_i(t)`, `PP_i(t)`: capitale umano e capitale pensionistico della persona all'anno *t*, **con la stessa valutazione della lente**: redditi attesi (con la frazione lavorata del profilo) scontati a `R_F + ν` del profilo, pensione scontata a `R_F + NU_PENSIONE`. Lo script li ricalcola dai flussi annui che la lente scrive nel JSON (§8.1), fermandoli all'orizzonte: senza taglio, all'anno 0 coincidono con `HC` e `PP` del bilancio della lente (un test lo vincola).
- `c_i`: quota del proprio reddito che la persona consumava per sé e che con la morte non serve più. Parametro `QUOTA_CONSUMO_PROPRIO`, default 0,25, sovrascrivibile per persona; è una convenzione, non una stima (scelta del progettista, §14), e la sensibilità la varia.
- `S_i(t)`: valore attuale della pensione indiretta ai superstiti, netta (§6.1).
- `I_i(t)`: valore attuale della pensione di inabilità, netta, dall'anno *t* all'età finale (§6.2). Sostituisce sia il reddito sia la pensione di vecchiaia attesa, per questo nella formula c'è anche `PP_i`.
- `D`: patrimonio disponibile (§5.4).
- Il fabbisogno è **al lordo delle coperture in essere**: picco, esaurimento, andamento e gate si calcolano su questa serie. Le coperture entrano solo nello scoperto (§5.5).
- `A_i(t)`: valore attuale dei costi di assistenza dichiarati (`costi_assistenza_annui`, default 0; con lo zero il report dice che non sono contati).
- Prestazioni INPS (`S`, `I`) scontate a `R_F + NU_PENSIONE`; costi di assistenza, spese e debiti della seconda misura a `R_F`.

Il fabbisogno stampato è `max(0, F1)`; il valore con il segno resta nel JSON, perché dice di quanto il patrimonio copre già.

### 5.3 Misura di controllo: i bisogni di chi resta

Solo se `--dati` porta il blocco `bisogni`; altrimenti il report dice che la misura non è stata calcolata e quali dati servono.

```
F2_m(i,t) = VA[spese dopo l'evento, fino all'orizzonte] + debiti residui(t) + spese una tantum
            − VA[redditi netti di chi resta, entro l'orizzonte] − VA[pensioni di chi resta] − S_i(t) − D_m
```

- `bisogni.spese_annue`: spese del nucleo oggi. Dopo la morte valgono `spese_annue × (1 − quota_spese_persona)`, con `quota_spese_persona` dichiarabile e default 1/(numero dei componenti del nucleo + 1), cioè chi muore pesa come un componente e una quota di spese resta fissa; dopo l'invalidità restano intere più i costi di assistenza. Le spese di un figlio escono quando raggiunge `ETA_AUTONOMIA`, con la stessa quota.
- `bisogni.debiti`: lista di `{residuo, anni_residui}`, ammortizzati in linea retta (un mutuo coperto da una polizza collettiva si dichiara tra le coperture).
- `bisogni.spese_una_tantum`: importo unico (successione, trasloco, studi), default 0.
- I redditi di chi resta sono il capitale umano e la pensione dell'altra persona, dalla stessa proiezione e con la stessa valutazione; un `partner` a carico non porta redditi.
- Per l'invalidità, `F2_v` usa le spese intere fino all'età finale della persona e `I_i(t)` al posto di `S_i(t)`.

Le due misure si stampano affiancate; lo script non ne fa una media né sceglie la più alta. Se differiscono di oltre il 30% della più alta lo dice e spiega la ragione tipica (la prima misura protegge il tenore di vita costruito su quel reddito, la seconda le spese dichiarate).

### 5.4 Patrimonio disponibile

Di default: portafoglio e liquidità del nucleo all'anno *t*, più fondo pensione e TFR in azienda **della persona colpita** (riscatto della posizione per morte, art. 14 c. 3 D.Lgs. 252/2005; TFR agli aventi diritto, art. 2122 c.c.; riscatto totale per invalidità permanente con capacità di lavoro ridotta a meno di un terzo, art. 14 c. 2 lett. c D.Lgs. 252/2005). Fondo e TFR dell'altra persona non contano, perché non sono disponibili prima della sua pensione. Questi tre rinvii vanno riletti su Normattiva in fase di implementazione prima di entrare nel marcatore (§12).

`QUOTA_PATRIMONIO_DISPONIBILE` (default 1,0) riduce il portafoglio contato, per chi lo considera impegnato sugli obiettivi; la sensibilità mostra il caso 0,5.

### 5.5 Forma della copertura

Per ogni persona ed evento, dalla serie `F1(i,t)` (e `F2`, se c'è):

- **picco** e anno del picco;
- **anno di esaurimento**: il primo anno da cui il fabbisogno resta a zero; «fino alla pensione» se alla fine della serie è ancora positivo;
- **andamento**: `decrescente` se dal picco in poi non risale mai di oltre il 5% del picco; `crescente poi decrescente` se sale fino al picco e alla fine è sceso di oltre il 5% del picco; `irregolare` altrimenti. Una serie che resta entro il 5% del picco si legge come «all'incirca costante»;
- **scoperto**: fabbisogno meno capitale delle coperture in essere per quell'evento e quella persona, anno per anno, con il primo anno scoperto e l'anno in cui una copertura dichiarata scade prima dell'esaurimento. Una copertura vale il suo capitale fino a `anni_residui` e zero dopo.

**Gate della lettura operativa.** La frase che traduce la serie in durata e forma («il fabbisogno si esaurisce verso i NN anni: una copertura che lo segue dura circa N anni e ha un capitale che cala nel tempo») esce solo se: i dati non sono quelli d'esempio; c'è almeno una persona a carico, oppure l'evento è l'invalidità; il picco supera `SOGLIA_FABBISOGNO` (default: un anno di reddito netto della persona). Se il gate è chiuso lo script dice quale condizione manca. La frase porta sempre il disclaimer e non indica un capitale da assicurare: rimanda alla tabella. Il gate è per persona ed evento e riguarda solo questa lettura; le letture fiscali hanno la loro condizione (§7.2).

### 5.6 Sensibilità

Una tabella corta sul picco di `F1`: `QUOTA_CONSUMO_PROPRIO` ±0,10; `R_F` ±1 punto (cambia gli sconti, non il patrimonio proiettato, che resta quello del percorso base: lo script non riesegue la lente, e lo dice); `QUOTA_PATRIMONIO_DISPONIBILE` 0,5; `legame` conviventi contro coniugi (solo se c'è un partner), che mostra quanto vale la pensione ai superstiti. Per vedere l'effetto di una crescita diversa del reddito si rilancia la lente.

## 6. Le prestazioni pubbliche che riducono il fabbisogno

Dati per persona in `--dati` (o da `--from` del JSON di `importa-previdenza.py`, per la persona 1): `montante_contributivo`, `anzianita_contributiva` (anni), `ral`, `gestione` (`fpld` o `separata`), `contributi_solo_dal_1996`. Senza questi dati lo script non stima le prestazioni: le pone a zero, lo dichiara in testa al report e segna il fabbisogno come «al lordo delle prestazioni INPS».

Il montante all'anno *t* cresce con il metodo di `proiezione-inps.py`: aliquota di computo sulla RAL, `PIL_REALE` come rendimento reale e `RIDUZIONE_COEFF_ANNUA` sui coefficienti futuri, con le stesse costanti (vincolate da un test di coerenza tra skill). La RAL cresce però con la `crescita_reale` che la persona ha nella lente, non con `CRESCITA_REALE_RAL`: reddito e contributi seguono la stessa carriera.

`reddito_imponibile` di ciascuna persona (lo stesso dato del conto fiscale, §7) serve al netto e al cumulo: si tiene fermo in termini reali per tutto l'orizzonte, anche dopo la pensione di chi resta (limite dichiarato).

### 6.1 Pensione indiretta ai superstiti

- **Requisito**: 15 anni di contribuzione, oppure 5 di cui almeno 3 nel quinquennio precedente (circolare INPS 185/2015). Lo script controlla la sola anzianità all'anno *t* (≥ 5 anni, supponendo continuità) e lo dice. Sotto il requisito: zero, con la nota sull'indennità una tantum, che non si calcola.
- **Importo lordo**: montante × coefficiente di trasformazione dell'età, con il coefficiente dei 57 anni sotto quell'età; nessuna maggiorazione.
- **Aliquote**: coniuge solo 60%; coniuge e un figlio 80%; coniuge e due o più figli 100%; un figlio solo 70%; due figli 80%; tre o più 100%. I figli contano finché minorenni, fino a 21 anni se `studi` è `scuola`, fino a 26 se `universita`, senza limite se `inabile`; l'aliquota si ricalcola anno per anno, guardando il diritto a fine anno (l'ultimo anno parziale si perde: prudente).
- **Durata**: la prestazione si conta fino al minore tra l'orizzonte di dipendenza e l'età finale di chi muore; oltre, il partner avrebbe avuto comunque la reversibilità.
- **Conviventi**: al partner non coniugato né unito civilmente non spetta; restano le quote dei figli. Confermato sul testo: l'art. 13 RDL 636/1939 elenca il solo coniuge (Corte cost. 461/2000).
- **Cumulo con i redditi del superstite** (Tabella F): riduzione del 25, 40, 50% se il reddito del superstite supera 3, 4, 5 volte il trattamento minimo annuo; nessuna riduzione finché nel nucleo c'è un figlio minore, studente o inabile; la riduzione non supera i redditi aggiuntivi (Corte cost. 162/2022) e vale la clausola di salvaguardia tra le fasce. Reddito del superstite: il suo `reddito_imponibile`.
- **Netto**: la pensione è imponibile IRPEF in capo a chi la riceve. La **quota del coniuge** (60% della pensione del defunto; il resto, fino all'aliquota complessiva, è dei figli) si porta al netto come differenza tra l'imposta sul reddito del coniuge con e senza la quota, con scaglioni e detrazioni di `netto-pensione.py` (copia coerente, vincolata da test); la pensione non può alzare la detrazione da lavoro del coniuge, perché il trattamento integrativo non è modellato (avviso sotto 15.000 euro). Le **quote dei figli** sono reddito dei figli e si contano al lordo; se la quota di un figlio supera 8.500 euro l'anno lo script avvisa che è sovrastimata (soglia e avviso sono una semplificazione: §14).
- Con soli `altro` a carico (genitori, fratelli): zero, dichiarato.

### 6.2 Pensione di inabilità

- **Requisito**: 5 anni di contribuzione di cui 3 nell'ultimo quinquennio; stesso controllo semplificato.
- **Importo lordo**: [montante + maggiorazione] × coefficiente (dei 57 anni sotto quell'età). Maggiorazione: anni mancanti ai 60, entro un'anzianità complessiva di 40 anni, × aliquota di computo × media delle basi pensionabili degli ultimi cinque anni. Lo script usa la RAL dichiarata come media (limite dichiarato).
- L'aliquota di computo della maggiorazione è il 33% per i dipendenti (circolare INPS 180/1996) e, in Gestione Separata, quella vigente alla decorrenza (circolare INPS 184/2015). Lo script usa il 25% dei professionisti con partita IVA e avvisa che per i collaboratori in via esclusiva è il 33%, con un'altra copertura il 24% (circolare INPS 8/2026).
- **Netto**: imposta sulla sola pensione di inabilità, con scaglioni e detrazioni da pensione: il reddito da lavoro non c'è più.
- Incompatibile con qualsiasi lavoro: coerente con l'evento modellato (reddito a zero).

## 7. Il fisco della copertura

Blocco `coperture` in `--dati`: una lista, ciascuna con `evento` (`morte`, `invalidita`, `morte_e_invalidita`, `non_autosufficienza`), `capitale`, `anni_residui` (da oggi; assente = a vita intera), `premio_annuo`, `contraente` e `assicurato` (1, 2, o `familiare_a_carico`), `stipulata_dal_2025` (booleano), `pagamento_tracciabile` (default vero), `tutela_disabilita_grave` (default falso), `invalidita_minima` (percentuale, default 5), `premio_detratto_dal_datore` (default 0), `quota_premio_rischio` (default 1: nelle polizze miste è detraibile solo la quota di premio del rischio agevolato, che la compagnia evidenzia).

Per contribuente in `--dati`: `reddito_complessivo` (al netto dell'abitazione principale), `figli_a_carico` (numero, con `figlio_con_disabilita`), `altri_oneri_detraibili` (spesa annua, default 0: serve al tetto oltre 75.000 euro; con lo zero il report lo dice).

### 7.1 Il conto, nell'ordine di legge

1. **Ammissibilità** di ogni premio: rischio di morte o di invalidità permanente non inferiore al 5% da qualsiasi causa, oppure non autosufficienza; pagamento tracciabile; **contraente e assicurato coincidono**, oppure l'altro soggetto è un familiare fiscalmente a carico. Un premio non ammesso vale zero e il report dice perché. Il caso tipico da segnalare: polizza intestata a un coniuge sulla vita dell'altro, non a carico: nessuna detrazione.
2. **Tetti di premio per contribuente**, comprensivi dei premi già detratti dal datore: 530 euro per morte e invalidità; 750 euro, che assorbe i 530, per il rischio di morte a tutela di persone con disabilità grave; 1.291,14 euro, che assorbe i due precedenti, per la non autosufficienza. Il tetto è unico per contribuente anche con più contratti e con premi pagati per familiari a carico.
3. **Tetto alle spese oltre 75.000 euro di reddito**: importo base 14.000 euro fino a 100.000 euro di reddito, 8.000 oltre, per il coefficiente 0,50 senza figli a carico, 0,70 con uno, 0,85 con due, 1 con più di due o con un figlio con disabilità. Vi entrano solo i premi dei contratti stipulati dal 1/1/2025, insieme agli `altri_oneri_detraibili`; se il tetto è superato, **quali spese contare lo sceglie il contribuente** (circolare AdE 6/E/2025). Lo script conta i premi **per ultimi**: ne entra il minore tra il loro importo e il tetto meno gli `altri_oneri_detraibili`, mai sotto zero. È quanto il premio aggiunge davvero, ed è la lettura prudente; tra oneri al 19% l'ordine non cambia il totale. Un avviso dà la detrazione con i premi contati per primi. `altri_oneri_detraibili` va dichiarato senza spese sanitarie, investimenti in start-up e PMI innovative, detrazioni forfetarie, mutui e prestiti contratti fino al 2024 e rate di spese fino al 2024.
4. **Detrazione del 19%**, ridotta oltre 120.000 euro per il rapporto (240.000 − reddito) / 120.000, zero da 240.000.
5. **Riduzione di 440 euro oltre 200.000 euro**: è un taglio unico sul totale delle detrazioni al 19%, spese sanitarie escluse; lo script lo segnala con un avviso e non lo attribuisce ai premi.
6. **Capienza**: la detrazione utilizzabile è il minore tra quella teorica e l'IRPEF lorda del contribuente; se è inferiore, avviso.

### 7.2 Cosa stampa

Per contribuente: premio pagato, premio ammesso, premio dentro il tetto, detrazione teorica e utilizzabile, **premio al netto della detrazione utilizzabile**, tetto residuo. Poi le letture, con il disclaimer. Sono fatti normativi sui contratti dichiarati e non dipendono dal fabbisogno: escono ogni volta che i dati non sono quelli d'esempio e c'è almeno una copertura con un premio.

- premio oltre il tetto: quanti euro non danno detrazione;
- intestazione che perde la detrazione (punto 1), con la regola;
- in un nucleo di due contribuenti, il tetto è per ciascuno: lo script mostra il tetto residuo dell'altro, senza dire come ripartire le coperture;
- contratto stipulato dal 2025 con reddito oltre 75.000 euro: entra nel tetto alle spese.

All'incasso, una nota fissa: capitale in caso di morte esente da IRPEF per la parte a copertura del rischio demografico e fuori dall'attivo ereditario; indennizzo per invalidità permanente non è reddito; una diaria per inabilità temporanea che sostituisce reddito è imponibile.

## 8. Interfacce

### 8.1 `capitale-umano.py --json`: campi aggiunti

- In ogni riga di `proiezione`: `persone`, una lista con per ciascuna `HC`, `PP`, `reddito` (netto più TFR più contributo del datore di quell'anno, **già moltiplicato per la frazione lavorata**; zero dalla pensione), `fondo`, `tfr`; e `portafoglio` del nucleo, che c'è già.
- In testa: `costanti` (`R_F`, `NU_PENSIONE`) e, per persona, `eta`, `eta_pensione`, `eta_fine`, `pensione_netta`, `netto_annuo`, `crescita_reale`, `nu`, `frazione_lavorata`.
- La proiezione della lente si ferma pochi anni dopo la pensione: i flussi oltre (pensioni fino all'età finale) lo script li ricostruisce da `pensione_netta`, `eta_pensione` ed `eta_fine`. Se al costruttore servono altri campi li aggiunge, sempre senza toccare quelli esistenti, e li annota nel piano.

Nessun campo esistente cambia nome o valore; il report a terminale non cambia. Il cruscotto ignora i campi nuovi nella sezione del capitale umano.

### 8.2 `fabbisogno-protezione.py`

```
python fabbisogno-protezione.py --from cu.json [--from dati.json] [--dati protezione.json]
                                [--set NOME=VALORE ...] [--json FILE]
```

- In `skills/it-pianificazione-obiettivi/assets/`, con `cli()` di `motore_bootstrap`; codici di uscita 0/1/2 come gli altri script.
- Senza `--from` e senza `--dati` gira su un esempio (`esempio-protezione.json` più il JSON del capitale umano dell'esempio del nucleo, generato al volo) e lo dichiara: gate chiuso.
- Chiavi non riconosciute in `--dati`: avviso con l'elenco, come nel capitale umano.
- Report a terminale: perimetro e dati mancanti; per persona ed evento, fabbisogno oggi nelle due misure con la scomposizione (cosa si perde, cosa arriva dall'INPS, cosa copre il patrimonio, cosa coprono le coperture); tabella anno per anno ogni cinque anni più picco ed esaurimento; forma; sensibilità; fisco; nota all'incasso; disclaimer.
- JSON: `dati_esempio`, `perimetro`, `persone[]` con `morte` e `invalidita` (ciascuno: `oggi` con la scomposizione, `serie[]`, `forma`, `gate`), `sensibilita[]`, `fisco.contribuenti[]`, `avvisi[]`, `disclaimer`.

### 8.3 Comando, skill, revisione, cruscotto

- `commands/protezione.md`, alias della sezione nuova di `it-pianificazione-obiettivi/SKILL.md` (Step 9, dopo il capitale umano), con «Dove lavorare» e lo schema di `protezione.json`.
- `it-revisione`: riga nel contratto di input (fabbisogno oggi per persona ed evento, anno di esaurimento, scoperto) e nel template; `--precedente` confronta il picco.
- Cruscotto: firma `protezione` in `FIRME`; sezione «Protezione» con una curva per persona ed evento (fabbisogno e capitale coperto) e la tabella del fisco; nella versione anonimizzata importi in indice e nessuna descrizione scritta dall'utente; ogni campo numerico classificato, come chiede il test esistente.

## 9. Reference e dati normativi

| File | Contenuto | Marcatore |
|---|---|---|
| `skills/it-pianificazione-obiettivi/references/fabbisogno-protezione.md` | Metodo, formule, parametri con la loro natura (convenzione, norma, stima), limiti, come leggere le due misure | no (metodo) |
| `skills/it-pianificazione/references/superstiti-e-invalidita.md` | Pensione indiretta, cumulo, inabilità, assegno ordinario (cenno), Gestione Separata, regimi fuori perimetro | sì |
| `skills/it-tax-optimization/references/polizze-rischio.md` | Detrazione dei premi, chi detrae, tetti, riduzioni per reddito, righi e codici del 730, trattamento all'incasso | sì |
| `skills/it-tax-optimization/references/mappa-nuovo-tuir.md` | Righe nuove: art. 14 c. 1 lett. o), c. 2-3, c. 6, c. 8-10; art. 18 c. 1-5 e c. 7; art. 51 c. 2 lett. a); art. 6 c. 2 | già marcata |

`fabbisogno-protezione.py` porta costanti normative, quindi entra in `OBBLIGATI_FRESHNESS` con il suo marcatore, come le due reference nuove. Le copie dello stesso dato (trattamento minimo, tetti, soglie, scaglioni, coefficienti) sono legate da test di coerenza tra skill.

I valori, le norme e lo stato della verifica sono nell'Appendice A.

## 10. Test

Minimo richiesto; il costruttore ne aggiunge.

- **Valori chiusi** sull'esempio del nucleo: fabbisogno oggi nelle due misure per le due persone e i due eventi; picco, anno di esaurimento e andamento; pensione indiretta e di inabilità lorde e nette a un'età sotto e una sopra i 57 anni.
- **Invarianti**: più patrimonio, fabbisogno non maggiore; `conviventi` non minore di `coniugi`; nessuno a carico, niente fabbisogno in caso di morte e la riga che lo dice; un figlio in più non riduce il fabbisogno **al lordo delle prestazioni INPS** (al netto può ridurlo: alza l'aliquota dei superstiti e toglie il cumulo, ed è giusto così); senza taglio dell'orizzonte, `HC` e `PP` all'anno 0 sono quelli del bilancio della lente; con `c = 1` il reddito perso in caso di morte è zero prima delle prestazioni; una copertura in essere riduce lo scoperto del suo capitale fino alla scadenza e non oltre; la serie all'anno 0 coincide con il fabbisogno «oggi».
- **Aliquote e cumulo**: ogni riga della tabella delle aliquote; le tre fasce della Tabella F, la salvaguardia tra fasce, il tetto della sentenza 162/2022, l'eccezione con un figlio; il figlio che esce a 18, 21 e 26 anni.
- **Fisco**: i tre tetti e il loro assorbimento; premi del datore nel tetto; contraente diverso dall'assicurato, a carico e non; pagamento non tracciabile; invalidità minima sotto il 5%; l'esempio della Tabella 11 delle istruzioni del 730/2026 (7.000 euro di spese ammesse con 80.000 euro di reddito e nessun figlio: con 7.000 euro di altri oneri un premio di 530 del 2025 non dà detrazione, con 6.800 ne contano 200, cioè 38 euro); contratto del 2024 fuori dal tetto alle spese e del 2025 dentro; la riduzione a 180.000 euro di reddito (metà) e a 240.000 (zero); capienza.
- **Gate**: chiuso sull'esempio, senza persone a carico in caso di morte, sotto la soglia; aperto con il disclaimer; nessuna uscita contiene un nome di compagnia o le parole di una raccomandazione (test di igiene sulle formulazioni vietate, come per T1).
- **Interfaccia**: `--help`, flag ignoto, dati mancanti; JSON del capitale umano della 0.14.0 rifiutato con il messaggio; i numeri delle cinque diagnosi e il report di `capitale-umano.py` invariati; catena `cu.json` → `protezione.json` → cruscotto.
- **Coerenza**: costanti condivise con `proiezione-inps.py` e `netto-pensione.py`; numeri delle reference uguali a quelli dello script; citazioni doppie presenti; file nuovi in `OBBLIGATI_FRESHNESS`.
- **Cruscotto**: firma riconosciuta e unica; sezione nel browser senza errori; versione anonimizzata senza euro né testi dell'utente.
- **Mutanti**, con verbale: segno del patrimonio, fattore `(1 − c)`, coefficiente dei 57 anni, una fascia della Tabella F, l'assorbimento dei tetti, l'ordine tetto alle spese e riduzione oltre 120.000.

## 11. Documentazione, processo, rilascio

- CHANGELOG («Non rilasciato»), README (comandi, conteggio dei test, tabella strumenti ↔ test, tabella della freshness, glossario: «fabbisogno», «pensione indiretta»), ROADMAP (voce 4.1), HANDOFF a fine ondata; versioni delle skill toccate.
- Due piani, come per l'ondata 2: (a) modello, script, reference, comando; (b) cruscotto e `it-revisione`. Ogni task con esecutore e revisore; revisione finale dell'intero branch con `docs/sviluppo/workflows/review-tema-roadmap.js`, esito in `docs/sviluppo/revisioni/esito-ondata-4-protezione.json`.
- Rilascio: 0.16.0 secondo il programma; se l'ondata 3 non è pronta, l'ordine dei rilasci lo decide il proprietario.

## 12. Da chiudere alle fonti prima dei marcatori

Lo stato «verificato» dell'Appendice A viene da una lettura del 29/12/2026 fatta per questa spec; in fase di implementazione ogni dato che entra in un marcatore si rilegge sulla fonte indicata. Restano aperti:

1. Aliquota di computo della maggiorazione di inabilità, anche in Gestione Separata (§6.2).
2. Convivente di fatto e pensione ai superstiti: testo di legge, non solo la scheda INPS (§6.1).
3. Art. 14 c. 2 e c. 3 D.Lgs. 252/2005 e art. 2122 c.c. (§5.4).
4. Quali redditi contano per la Tabella F; art. 9 n. 2 RDL 636/1939 per l'alternativa dei 15 anni.
5. Circolare 8/E/2016 sul perimetro del «rischio demografico»; circolare 17/E/2006 risp. 4 su contraente e assicurato; DM 22/12/2000 sulle polizze di non autosufficienza; circolare 6/E/2025 sul tetto alle spese.
6. Riduzione di 440 euro: atto che l'ha introdotta e trattamento dei contratti fino al 2024 (alla stesura nessuna prassi trovata; l'esito è nel verbale delle fonti).
7. Soglie 2026 della Tabella F e assegno sociale: sull'Allegato 2 della circolare INPS 153/2025 (qui sono ricalcolate dal trattamento minimo).
8. Valori 2027: circolare INPS di rinnovo (trattamento minimo provvisorio +3,2%, non ancora pubblicata); legge di bilancio 2027 in Gazzetta, che nel testo approvato dalla Camera non tocca premi, superstiti e invalidità ma rivede uno scaglione IRPEF per il 2027. I valori 2027 entrano con l'ondata 3 (parametri 2027), non qui.

## 13. Limiti dichiarati

- Non è il modello di Chen et al. (2006): niente utilità, avversione al rischio o probabilità di morte; il fabbisogno è una differenza di valori attuali sul percorso atteso.
- L'evento è certo e all'inizio dell'anno; nessuna tavola di mortalità o di invalidità, quindi nessuna stima del premio.
- Percorso atteso senza Monte Carlo: un patrimonio sotto le attese alza il fabbisogno, e la sensibilità lo mostra solo con il caso 0,5.
- La serie finisce alla pensione di ciascuno: il tratto successivo (reversibilità sulla pensione in pagamento) non è modellato, e chi è già in pensione non ha una diagnosi.
- Nella sensibilità il patrimonio proiettato resta quello del percorso base.
- Il reddito imponibile di chi resta è fermo in termini reali; le quote dei figli della pensione ai superstiti sono contate al lordo.
- Prestazioni INPS stimate dal montante con una carriera continua; regime misto trattato con il solo montante dichiarato; integrazione al minimo, indennità una tantum, indennità per morte ed esenzione degli orfani non calcolate.
- Invalidità solo totale e permanente; quella parziale riduce il reddito senza azzerarlo e non è modellata.
- Il conto fiscale conosce solo i premi e gli `altri_oneri_detraibili` dichiarati; non ricostruisce il 730.
- Il partner che resta può cambiare lavoro, orario o casa: il modello tiene fermi i suoi redditi.
- Addizionali regionali e comunali ai valori di default di `netto-pensione.py`.

## 14. Scelte del progettista, da controllare

| # | Scelta | Dove |
|---|---|---|
| 1 | `QUOTA_CONSUMO_PROPRIO` = 0,25 come convenzione, variata nella sensibilità | §5.2 |
| 2 | `ETA_AUTONOMIA` dei figli = 26 anni | §5.1 |
| 3 | Patrimonio disponibile: portafoglio, liquidità, fondo e TFR della sola persona colpita | §5.4 |
| 4 | Nella formula dell'invalidità entra anche la pensione attesa, perché quella di inabilità la sostituisce | §5.2 |
| 5 | Le due misure affiancate, senza sintesi in un numero solo | §5.3 |
| 6 | Quota delle spese di chi muore = 1/(componenti + 1) | §5.3 |
| 7 | Gate della lettura operativa: dati veri, persone a carico o invalidità, picco oltre un anno di reddito | §5.5 |
| 8 | Requisiti contributivi controllati sulla sola anzianità, con carriera continua | §6 |
| 9 | Pensioni nette per differenza d'imposta sul reddito di chi le riceve | §6.1 |
| 10 | La riduzione di 440 euro è un avviso, non una voce del conto | §7.1 |
| 11 | Il premio lo dichiara l'utente; nessuna stima | §2 |
| 12 | Nome del comando `/protezione` e dello script `fabbisogno-protezione.py` | §8 |
| 13 | Valori 2027 con l'ondata 3; questa ondata esce con i valori 2026 e la doppia citazione | §12 |
| 14 | Il fabbisogno è al lordo delle coperture in essere, che entrano solo nello scoperto | §5.2, §5.5 |
| 15 | Capitale umano valutato come nella lente (sconto `R_F + ν`, frazione lavorata), ricalcolato dai flussi | §5.2 |
| 16 | La serie finisce alla pensione di ciascuno; chi è già in pensione resta fuori | §5 |
| 17 | Il partner senza reddito si dichiara tra le persone a carico, non nella lente | §5.1 |
| 18 | Quote dei figli al lordo con avviso oltre 8.500 euro; imponibile di chi resta fermo in termini reali | §6.1 |
| 19 | La RAL cresce con la crescita della lente; coefficienti futuri ridotti come in `proiezione-inps.py` | §6 |
| 20 | Le letture fiscali non dipendono dal gate del fabbisogno | §7.2 |

**Scelte prese in esecuzione** (spiegate in `fabbisogno-protezione.md` e `polizze-rischio.md`; le fonti sono in `docs/sviluppo/revisioni/verifica-fonti-ondata-4.md`):

- pensione ai superstiti contata fino al minore tra orizzonte di dipendenza ed età finale di chi muore (§6.1);
- netto con un altro reddito: la pensione non alza la detrazione da lavoro (§6.1);
- diritto dei figli guardato a fine anno (§6.1);
- `detrazione_utilizzabile` entro l'IRPEF lorda, e premio netto su questa (§7.1, §7.2);
- premi oltre il tetto: entrano prima quelli con il tetto più basso e, a parità di tetto, i contratti di prima e dal 2025 in proporzione; la norma non fissa un ordine e un avviso lo dice (§7.1);
- tetto di 750 euro solo per il caso morte (§7.1);
- `crescente poi decrescente` chiede un calo finale oltre il 5% del picco (§5.5);
- `premio_detratto_dal_datore` è in più rispetto a `premio_annuo` (§7);
- `contributi_solo_dal_1996: true` ha il senso di `importa-previdenza.py`: ci sono retribuzioni prima del 1996 e il montante conta solo i contributi successivi (§6);
- spese oltre il tetto dei 75.000 euro: premi contati per ultimi, dopo gli altri oneri dichiarati, quindi la detrazione è quella marginale del premio; un avviso dà quella con i premi per primi (§7.1);
- Gestione Separata: computo al 25%, con avviso sugli altri due casi (§6.2).
- capienza oltre l'IRPEF lorda: un avviso, senza calcolare l'imposta netta. Le detrazioni per lavoro o pensione vengono prima di quella dei premi: con un reddito basso la detrazione dei premi può essere in tutto o in parte inutilizzabile e il premio netto può essere pari al premio pagato. L'avviso esce quando l'IRPEF lorda meno 1.955 euro è sotto la detrazione (§7.1);
- cruscotto: il picco si confronta tra due revisioni solo a perimetro invariato (`protezione_cambiata`) (§8.3);
- cruscotto: nella versione anonimizzata il conto fiscale dei premi è tolto (§8.3);
- cruscotto: durata e andamento si vedono nella pagina anche a gate chiuso; la frase sulla copertura la pagina non la scrive mai (§8.3);
- capienza, seconda parte: `altri_oneri_detraibili` è una spesa, non una detrazione; nel solo controllo dell'avviso vale il 19%, entro il tetto alle spese. Con persone a carico l'avviso ricorda che le loro detrazioni non sono calcolate; nessun numero cambia (§7.1);
- file d'esempio passati per percorso: `dati_esempio` è vero se i valori sono quelli dell'esempio distribuito, note libere escluse, nella lente come nel fabbisogno (§8.2);
- `reddito_imponibile` di un partner a carico: riduce la pensione ai superstiti e non entra nei redditi di chi resta; il calcolo resta, un avviso lo dice (§5.3, §6.1);
- tutti già in pensione: una riga al posto di tabella, forma e sensibilità; nella pagina, a picco zero senza il blocco `bisogni`, la frase non nomina la misura (§8.2, §8.3);
- età di pensione oltre l'età finale: la lente non la rifiuta, quindi redditi e serie si fermano all'età finale, con un avviso; il reddito dell'ultimo anno, che la proiezione della lente non porta, è quello dell'anno prima con la crescita della persona (§5);
- debiti non scontati e patrimonio fermo oltre l'ultima riga della proiezione: ipotesi scritte nel report, in `--help` e nella reference (§5.3, §5.4);
- `capitale-umano.py --json -`: solo il JSON su stdout, come gli altri script che lo prevedono, e le note su stderr (§8.2);
- motivi del gate: un elenco chiuso di testi senza cifre, perché arrivano nella pagina anonimizzata (§5.5, §8.3);
- quota di spese per persona: l'avviso esce solo se le spese arrivano a zero mentre qualcuno dipende ancora da quel reddito (§5.3).

## 15. Cosa resta al proprietario

Approvare questa spec e le scelte del §14; decidere l'ordine dei rilasci se l'ondata 3 non è pronta; provare lo script sul proprio caso.

## 16. Cosa resta al costruttore

Nomi delle funzioni e testo dei messaggi; forma esatta delle tabelle a terminale; disegno della sezione del cruscotto dentro le regole del template; divisione in commit e in task; test oltre il minimo. Ogni scelta che cambia un'interfaccia del §8 si annota nel piano.

## Appendice A. Dati normativi, letti il 29/12/2026

**Lo stato aggiornato è nel verbale** `docs/sviluppo/revisioni/verifica-fonti-ondata-4.md`: diverse righe qui sotto segnate NV, C o P-copia sono state poi confermate, e alcune corrette, sulla fonte primaria.

Stato: **P** fonte primaria (Normattiva, Gazzetta Ufficiale, INPS, Agenzia delle Entrate); **P-copia** testo ufficiale letto su una copia; **S** solo fonte secondaria; **C** ricalcolato; **NV** non verificato.

### A.1 Previdenza

| Dato | Valore | Norma (dal 2027, se cambia) | Stato |
|---|---|---|---|
| Requisito della pensione indiretta | 15 anni, oppure 5 di cui 3 nell'ultimo quinquennio | art. 13 RDL 636/1939, sostituito dall'art. 22 L. 903/1965 | P (scheda INPS); art. 9 n. 2 NV |
| Beneficiari e limiti di età dei figli | coniuge o unito civilmente; figli minori, studenti fino a 21, universitari fino a 26, inabili | art. 22 L. 903/1965 | P |
| Aliquote | 60 / 80 / 100%; soli figli 70 / 80 / 100%; genitori e fratelli 15% ciascuno | art. 22 L. 903/1965; art. 1 c. 41 L. 335/1995 | P |
| Coefficiente sotto i 57 anni | quello dei 57 anni; nessuna maggiorazione per i superstiti | art. 1 c. 14 L. 335/1995 | P |
| Coefficiente a 57 anni, 2027-2028 | 4,153% | decreto direttoriale 16/10/2026 | già nel repository (`proiezione-inps.py`, ondata 0) |
| Cumulo con i redditi | riduzione 25 / 40 / 50% oltre 3 / 4 / 5 volte il minimo; salvaguardia; nessun limite con figli minori, studenti o inabili | art. 1 c. 41 e Tabella F L. 335/1995 | P |
| Tetto alla riduzione | non oltre i redditi aggiuntivi | Corte cost. 162/2022 | P |
| Trattamento minimo 2026 | 611,85 euro al mese; 7.954,05 l'anno | circolare INPS 153/2025 | P-copia |
| Soglie Tabella F 2026 | 23.862,15 / 31.816,20 / 39.770,25 euro | — | C |
| Tassazione della pensione ai superstiti | imponibile IRPEF | art. 49 c. 2 lett. a) TUIR (art. 51 c. 2 lett. a) D.Lgs. 117/2026) | P |
| Assegno ordinario di invalidità | meno di un terzo; 5 anni di cui 3; triennale | artt. 1 e 4 L. 222/1984 | P |
| Pensione di inabilità: requisito | assoluta e permanente impossibilità di lavorare; 5 anni di cui 3; incompatibile con il lavoro | art. 2 L. 222/1984 | P |
| Pensione di inabilità: maggiorazione | fino ai 60 anni di età, entro 40 anni complessivi, sulla media delle basi degli ultimi cinque anni; coefficiente dei 57 anni | art. 1 c. 15 L. 335/1995 | P; aliquota di computo NV |
| Gestione Separata | stesse prestazioni | art. 1 DM 282/1996 | P |
| Invalidità civile, INAIL | regimi distinti | schede INPS; DPR 1124/1965 | P; INAIL NV |

### A.2 Fisco

| Dato | Valore | Norma fino al 2026 | Dal 1/1/2027 | Stato |
|---|---|---|---|---|
| Detrazione | 19% | art. 15 c. 1 TUIR | art. 14 c. 1 D.Lgs. 117/2026 | P |
| Rischi ammessi | morte; invalidità permanente non inferiore al 5% da qualsiasi causa; non autosufficienza, se l'impresa non può recedere | art. 15 c. 1 lett. f) | art. 14 c. 1 lett. o) | P |
| Tetti di premio | 530; 750 (rischio morte a tutela di persone con disabilità grave, assorbe i 530); 1.291,14 (non autosufficienza, assorbe gli altri) | lett. f); istruzioni 730/2026, codici 36, 38, 39 e 51, 52, 53 | lett. o) | P |
| Premi del datore nel tetto | sì | lett. f), ultimo periodo | lett. o) | P |
| Familiari a carico | detrazione ammessa, tetto unico | art. 15 c. 2 | art. 14 c. 6 | P |
| Contraente diverso dall'assicurato | ammesso solo se l'altro è familiare a carico | guida dell'Agenzia 2026; circ. 17/E/2006 | — | P sulla guida; circolare NV |
| Pagamento tracciabile | obbligatorio | art. 1 c. 679-680 L. 160/2019 | art. 14 c. 2-3 | P |
| Riduzione oltre 120.000 euro | (240.000 − reddito) / 120.000; i premi non sono esentati | art. 15 c. 3-bis, 3-ter, 3-quater | art. 14 c. 8-10 | P |
| Tetto alle spese oltre 75.000 euro | 14.000 o 8.000 euro × 0,50 / 0,70 / 0,85 / 1; premi solo dei contratti dal 1/1/2025 | art. 16-ter c. 1-5 | art. 18 c. 1-5 | P |
| Riduzione oltre 200.000 euro | 440 euro sul totale degli oneri al 19%, dal periodo d'imposta 2026 | art. 16-ter c. 5-bis | art. 18 c. 6 | P; contratti fino al 2024: solo istruzioni in bozza (verbale delle fonti) |
| Polizze miste | detraibile la sola quota di premio del rischio | art. 13 c. 2 D.Lgs. 47/2000 | — | P |
| Capitale in caso di morte | esente IRPEF, a copertura del rischio demografico | art. 34 ultimo comma DPR 601/1973 | invariato | P; perimetro da circ. 8/E/2016 NV |
| Indennità assicurative e successione | fuori dall'attivo ereditario | art. 12 c. 1 lett. c) D.Lgs. 346/1990 | art. 97 c. 1 lett. c) D.Lgs. 123/2025 | P |
| Indennizzo per invalidità permanente | non è reddito | art. 6 c. 2 TUIR | art. 6 c. 2 D.Lgs. 117/2026 | P |
| Impignorabilità | somme non soggette ad azione esecutiva o cautelare | art. 1923 c.c. | invariato | P |

Su Normattiva il TUIR vigente nel 2026 si legge aggiungendo `!vig=2026-12-29` all'indirizzo: senza, la pagina mostra già la versione in vigore dal 2027.

## Appendice B. Riferimenti

- Chen, Ibbotson, Milevsky, Zhu, «Human Capital, Asset Allocation, and Life Insurance», Financial Analysts Journal, 2006.
- Ibbotson, Milevsky, Chen, Zhu, «Lifetime Financial Advice: Human Capital, Asset Allocation, and Insurance», CFA Institute Research Foundation, 2007, cap. 3.
