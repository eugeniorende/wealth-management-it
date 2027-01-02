# Ondata 4 — aggiustamento dei target: il capitale umano suggerisce una quota azionaria diversa (design)

Stato: approvata dal proprietario l'1/1/2027, con le due risposte consigliate del §15. Le quattro decisioni del §3 sono del proprietario; ogni «scelta di chi ha scritto la spec, da controllare» è raccolta nel §14 e nel testo è indicata con il suo numero (S1, S2…); le due domande al proprietario, con le risposte, sono al §15. Issue #74 (milestone 0.16.0). Programma: `docs/sviluppo/specs/2026-11-14-completamento-roadmap-design.md`, §8, voce 4.2. La voce 4.1 (protezione) è già su `develop`.

> ⚠️ Come il resto del plugin: strumento di pianificazione personale, non consulenza finanziaria.

## 1. Intento

Le quote azionarie degli obiettivi vengono dalla pianificazione: orizzonte, profilo, priorità. Non guardano che lavoro fa la persona. Chi lavora in finanza ha però già, nel proprio reddito futuro, molta «azione»; un dipendente pubblico ha già molta «obbligazione». La lente del capitale umano lo mostra, ma si ferma lì: «lente, non target» (decisione D1 della spec `2026-10-25-capitale-umano-design.md`).

Questa voce aggiunge il passo successivo, **come opzione**:

1. misurare in euro quanto il capitale umano della persona è più (o meno) «azionario» di quello di un lavoro **neutro**;
2. mostrare, **accanto al target che non cambia**, quale quota avrebbero oggi gli obiettivi se compensassero quel solo scarto, entro un tetto;
3. dire quanto è fragile il risultato e quanti euro di scarto restano scoperti.

Lo script non scrive il piano, l'IPS né i target del ribilanciamento. Chi vuole la quota aggiustata la ricopia a mano.

## 2. Obiettivi, non obiettivi, anti-obiettivi

**Obiettivi**

1. Uno script nuovo, `aggiustamento-target.py`, nella catena `--json` → `--from`, dopo `glidepath-obiettivi.py` e `capitale-umano.py`.
2. Un gate asimmetrico: leggero verso meno azioni, stretto verso più azioni (§6).
3. Il target originale sempre stampato accanto a quello aggiustato, obiettivo per obiettivo e per il portafoglio intero.
4. L'incertezza nel report: la quota azionaria del capitale umano spostata di ±10 punti, una persona alla volta.
5. Comando `/aggiustamento-target`, paragrafo nello Step 8 della skill, reference con metodo, esempio e limiti.
6. Nessun numero di `capitale-umano.py` e `glidepath-obiettivi.py` cambia; il secondo guadagna due campi nel JSON.

**Non obiettivi**

- Un calendario aggiustato su più anni (§5.6).
- Un'esposizione totale desiderata dichiarata dall'utente: c'è già la riga di equivalenza della lente, che resta com'è.
- Il ricalcolo di versamenti e probabilità con la quota aggiustata: il report dice in che verso si muovono e rimanda al Monte Carlo.
- La sezione nel cruscotto e una voce nel confronto tra revisioni: possibile seguito. In questa versione `it-revisione` ricorda solo di rifare il calcolo.
- Come dividere tra obbligazioni e liquidità i punti tolti alle azioni, e quanto costa in imposte spostarli: sono di `it-rebalance` e `it-tax-optimization`.
- L'ottimizzatore di ciclo di vita (opzione C della spec T15).

**Anti-obiettivi**

- Un target aggiustato che entra da solo nel ribilanciamento, per un flag dimenticato o per un JSON passato allo script sbagliato (§8.3).
- Una quota più alta mostrata a chi non l'ha chiesta.
- Una raccomandazione («devi ridurre», «ti conviene»).
- Un risultato che sembra preciso quando a decidere è il tetto.

## 3. Decisioni del proprietario (1/1/2027)

| # | Decisione | Contenuto |
|---|---|---|
| P1 | **Postura: opzione con gate; il default resta la lente** | Lo schema della decisione 4 della ROADMAP (la «OPZIONE» sulla leva di rischio di `montecarlo-obiettivi.py`): solo su richiesta esplicita, accanto al target invariato, con il disclaimer. Non scrive mai piano, IPS o target del ribilanciamento: chi la vuole la ricopia a mano |
| P2 | **Asimmetria** | Verso **meno** azioni (lavoro più «azione» del neutro: finanza, impresa propria, azioni del datore) gate leggero, perché è prudenziale. Verso **più** azioni (lavoro più «obbligazione»: per esempio un giovane dipendente pubblico) gate stretto e tetto, perché alza il rischio sulla base di parametri dichiarati incerti (`sigma_h` è un ordine di grandezza, la quota permanente una forchetta, `quota_azionaria_hc` un giudizio) |
| P3 | **Riferimento: un lavoro neutro**, non un'esposizione totale dichiarata | Si parte dalle quote della pianificazione: «Le azioni totali provengono dalla pianificazione per obiettivi. Da lì in base al capitale umano si aggiustano le percentuali». Lo script misura in euro quanto il capitale umano è più o meno azionario di quello di un lavoro neutro e propone di compensare solo quello scarto. La riga di equivalenza di `capitale-umano.py` resta com'è |
| P4 | **Uno script nuovo nella catena** | Legge con `--from` i JSON di `glidepath-obiettivi.py` e `capitale-umano.py`. I due script tengono il loro comportamento e `it-rebalance` continua a leggere il calendario originale |

La P1 precisa la D1 della spec T15 senza rovesciarla: la lente resta lente, e l'aggiustamento è un altro strumento, che si chiede a parte.

### Approcci considerati

| # | Approccio | Esito |
|---|---|---|
| 1 | **Script nuovo nella catena** | Scelto |
| 2 | Una sezione dentro `capitale-umano.py` | Scartato: mescola lente e opzione nello stesso report |
| 3 | Un'opzione dentro `glidepath-obiettivi.py` | Scartato: mette l'aggiustamento nel calendario che alimenta il ribilanciamento, dove un flag dimenticato lo farebbe entrare nei target veri |

## 4. Vincoli

- Regole del repository (ROADMAP «Regole per ogni intervento», HANDOFF §4): TDD con valori chiusi o invarianti, propagazione a tutte le copie, revisione avversariale prima del merge, CI verde, nessun dato personale reale.
- Nessuna chiamata di rete e nessuna dipendenza dalla data corrente.
- `skills/it-pianificazione-obiettivi/SKILL.md` ha 465 righe su un massimo di 499.
- Nessun dato normativo: nessun marcatore di freshness nuovo. I parametri del lavoro neutro si leggono da `profili-capitale-umano.csv`, che ha già il suo.

## 5. Il modello

### 5.1 Lo scarto dal lavoro neutro

```
G = Σ_i (s_i − s_neutro) × HC_i          in euro di oggi
```

- `HC_i`: capitale umano della persona *i*, già calcolato dalla lente (`persone[].HC`).
- `s_i`: quota azionaria **effettiva** del suo capitale umano (`persone[].s`). Comprende già gli override e `quota_reddito_azioni_datore`.
- `s_neutro`: `quota_azionaria_hc` del profilo `privato_stabile`, oggi **0,15**, letta dal CSV e non riscritta nello script.
- `G > 0`: lavoro più azionario del neutro, verso **meno** azioni. `G < 0`: lavoro più obbligazionario, verso **più** azioni. Sotto 1 euro in valore assoluto vale zero.

Perché `privato_stabile`: è il caso ordinario, un dipendente con contratto collettivo in un settore poco ciclico. Chi ha questo profilo senza azioni del datore legge zero, e le quote della pianificazione restano le sue. Non è però il centro della scala (5, 15, 30, 30, 50, 60%): **quattro profili su sei** stanno sopra il neutro e leggono «meno azioni», uno solo sta sotto.

Il lavoro neutro ha **lo stesso valore in euro** di quello della persona e cambia solo la quota azionaria. Tasso di sconto e probabilità di perdere il lavoro restano quelli veri: altrimenti lo scarto mescolerebbe «quanto è azionario» con «quanto vale». Conseguenza da dichiarare: il metodo guarda il **tipo** di lavoro, non quanto capitale umano resta. Con `privato_stabile` lo scarto è zero sia a 30 sia a 64 anni.

In un nucleo gli scarti si sommano con il segno, e un lavoro pubblico può compensarne uno ciclico.

### 5.2 Dallo scarto ai punti

```
C        = Σ gia_g  sugli obiettivi ammessi (§5.3)
punti    = |G| / C                                     uguali per tutti gli ammessi
punti'   = min(punti, tetto del verso)                 §6
quota'_g = max(atterraggio, quota_g − punti')          verso meno azioni
quota'_g = min(1, quota_g + punti')                    verso più azioni
mosso    = Σ gia_g × |quota'_g − quota_g|
scoperto = |G| − mosso
```

- `quota_g` è la quota del calendario nell'**anno del piano** (`quota_azionaria[ANNO_PIANO]`, default 0, `--set ANNO_PIANO=3` per un piano cominciato tre anni fa). Vedi sotto.
- I punti sono gli stessi su ogni obiettivo ammesso. Vuol dire ripartire gli euro in proporzione al capitale.
- Se un obiettivo arriva al pavimento o al 100%, la sua parte **non** passa agli altri: resta nello scoperto, e il report ne dice la causa.
- Anche lo scoperto ha la tolleranza di 1 euro: sotto vale zero, così non si legge mai «−€0» (S21).
- Il pavimento è la quota di atterraggio del calendario (`atterraggio` nel JSON, 0% di default).

**Quale anno.** La riga 0 del calendario è sempre la quota piena del profilo, anche per un obiettivo già vicino: la finestra effettiva è il minore tra finestra e orizzonte, quindi un obiettivo Crescita riscritto con 6 anni di orizzonte riparte dal 65%, non dal 55,7% che aveva nel calendario originale. Il plugin lo prevede: `it-revisione` e il tracker tengono il calendario fatto all'inizio e ne leggono ogni anno una riga diversa (`portafoglio[anno]`). Lo script segue la stessa convenzione. Con `ANNO_PIANO` maggiore di zero l'orizzonte residuo è `orizzonte − ANNO_PIANO`, e un obiettivo concluso (quota `null`) è escluso. `ANNO_PIANO` è un intero (non un booleano) tra 0 e l'ultimo anno del calendario (`anni[-1]`); altrimenti `ERRORE:`, rc 1. Nell'anno pari all'orizzonte la quota è quella di atterraggio: l'obiettivo è escluso dall'aggiustamento ma conta ancora nella quota del portafoglio; `null` arriva solo dall'anno dopo (S17).

Con `ANNO_PIANO` 0, se un obiettivo non permanente ha un orizzonte più corto della finestra, un avviso ricorda che la sua quota è quella piena del profilo e che per un piano già in corso serve `ANNO_PIANO` (S18). Esce anche negli esempi A, B, C, D e F del §7, per l'Auto o per l'anticipo casa.

**Quale capitale.** `gia`, il già accantonato di ciascun obiettivo nel JSON del glide path. Le posizioni della lente non sono divise per obiettivo, quindi non si possono usare. Le due fonti descrivono però gli stessi soldi: se la somma di tutti i `gia`, permanenti e conclusi compresi, è sotto 0,9 volte o sopra 1,1 volte il portafoglio della lente (`bilancio.F_portafoglio`: posizioni e liquidità), un avviso lo dice (S19). Di solito vuol dire che il pianificatore non è aggiornato. Può uscire anche quando tra i già accantonato ci sono fondo pensione o TFR, che la lente tiene fuori dal portafoglio: il messaggio lo ricorda. Per un piano già in corso l'utente aggiorna la sola colonna «già accantonato», su una copia, e lascia gli orizzonti originali: le quote del calendario non dipendono dal capitale.

**Capitale nullo o minuscolo.** Un obiettivo con `gia` a zero non è ammesso: non c'è nulla da spostare. Se nessun ammesso ha capitale, niente punti e una riga che lo spiega. Un capitale piccolo non chiede un caso a parte: i punti salgono, il tetto li ferma e gli euro mossi, piccoli, si leggono accanto.

### 5.3 Quali obiettivi

| Condizione | Verso meno azioni | Verso più azioni |
|---|---|---|
| Tipo | non permanente | non permanente |
| Priorità | non essenziale | **solo desiderabile** |
| Orizzonte | qualunque | **almeno 10 anni, e oltre la finestra di de-risking** |
| Quota oggi | sopra l'atterraggio | sopra l'atterraggio e sotto il 100% |
| Già accantonato | maggiore di zero | maggiore di zero **e sotto il target** (`target_oggi`); senza target la condizione non si applica |

**Perché i due versi hanno obiettivi diversi.** La proposta di partenza era la stessa regola per entrambi: orizzonte di almeno 10 anni, priorità diversa da essenziale. Il codice ha mostrato due problemi.

1. *Verso meno azioni, una soglia di orizzonte fa risalire le azioni vicino alla scadenza.* Ogni anno l'orizzonte residuo scende. Un obiettivo al 65% ridotto al 45% tornerebbe al 65% appena passa da 10 a 9 anni, per poi scendere di nuovo nella finestra di 7. Spostare la soglia all'inizio della finestra non basta: a 7 anni l'aggiustato sarebbe 45%, a 6 il calendario direbbe 55,7%. Senza soglia, a punti fermi la quota aggiustata non risale mai. Il verso è quello prudenziale, e il pavimento protegge gli obiettivi corti.
2. *Verso più azioni, la regola era più larga di quella già in uso.* La «OPZIONE» del Monte Carlo, che è il modello della decisione P1, è inadatta per gli essenziali **e per gli importanti**, e dentro la finestra di de-risking. Un gate stretto non può ammettere più di quello. Qui la soglia di orizzonte non fa danni: quando l'obiettivo la passa la quota scende, come vuole il glide path.

**Un obiettivo già coperto** (`gia` ≥ `target_oggi`) non è ammesso verso più azioni: lì più rischio non compra nulla, come dice la «OPZIONE» del Monte Carlo («CONTROPRODUCENTE: sei già in linea»). Lo script però non legge la probabilità del Monte Carlo, quindi un obiettivo in linea ma non ancora coperto resta ammesso: il report dice di guardare prima il Monte Carlo (S20).

Con una priorità vuota o fuori dal vocabolario l'obiettivo è ammesso solo verso meno azioni, e un avviso lo dice. Il riconoscimento è quello del Monte Carlo («essenz», «desider», «discrez»). Ogni obiettivo escluso compare nel report con il suo motivo.

I permanenti restano fuori anche quando non sono il fondo di emergenza (per esempio un'eredità al 65%): sono riserve, e non hanno una data a cui legare il calcolo. Limite dichiarato.

### 5.4 La quota del portafoglio

Il ribilanciamento lavora di solito sull'aggregato. Lo script stampa quindi anche la quota azionaria complessiva, prima e dopo:

```
prima = Σ gia_g × quota_g / Σ gia_g        su TUTTI gli obiettivi, anche esclusi
dopo  = Σ gia_g × quota'_g / Σ gia_g
```

Con `ANNO_PIANO` 0 `prima` coincide con `portafoglio[0]` del glide path, salvo l'arrotondamento: un test lo vincola. Gli obiettivi conclusi non entrano nella somma.

**Negli anni successivi si applica la differenza, non il valore «dopo»** (S22). Il glide path pesa con il capitale proiettato e qui conta quello vero, quindi `prima` può essere diverso da `portafoglio[ANNO_PIANO]`, che è il target in uso. Nell'esempio E il calendario dice 42,9% e il report 39,5% → 22,5%: ricopiare 22,5% toglierebbe 20,4 punti invece di 17. Il report mostra perciò anche `portafoglio[ANNO_PIANO]`, la differenza in punti (`dopo − prima`) e dice di applicare quella al target del calendario, mai sotto zero né sopra il 100%. Allo stesso modo ogni riga di obiettivo dà i punti da applicare.

### 5.5 Sensibilità

Nello stile della diagnosi 5 della lente: la quota azionaria effettiva `s_i` spostata di **+10 e −10 punti**, limitata tra 0 e 1, una persona alla volta. Per ogni riga: scarto in euro, verso, punti prima del tetto, punti dopo il tetto.

- La variazione si fa su `s_i`. Senza azioni del datore è la stessa della lente; con azioni del datore è un po' più larga. Variare il parametro del profilo chiederebbe un campo in più nel JSON della lente, per una differenza che non cambia la lettura.
- **I punti prima del tetto sono obbligatori nella tabella.** Con il tetto raggiunto la colonna «dopo» è sempre uguale e farebbe sembrare stabile un risultato che non lo è (esempio C: 20,0 in tutte le righe, ma 45,2 / 135,6 / 226,0 prima del tetto).
- Se una variante **cambia verso** o porta lo scarto a zero, il report lo scrive in una frase, non solo in tabella.
- Ogni variante usa gli obiettivi ammessi e il tetto del **proprio** verso (S23). I punti, prima e dopo il tetto, sono `null` se quel verso è chiuso (manca l'interruttore del §6: si mostrano solo scarto e verso) o se non c'è capitale ammesso; sono 0 se lo scarto è zero.
- Il tasso privo di rischio pesa meno e non entra nella tabella: nell'esempio della lente ±1 punto muove il capitale umano del −12% e del +15%, mentre ±10 punti di quota muovono lo scarto del ±67%.

### 5.6 Quanto vale nel tempo

L'aggiustamento vale **per l'anno in corso** e si rifà a ogni revisione annuale, dopo avere aggiornato il già accantonato, `ANNO_PIANO` (§5.2) e i dati della lente. Il report lo dice in testa.

Non c'è un calendario aggiustato su più anni, per tre ragioni: il capitale umano cala ogni anno, e con lui lo scarto; il capitale degli obiettivi è una proiezione, quindi i punti degli anni futuri sarebbero un rapporto tra due stime; un secondo calendario, con lo stesso formato di quello vero, è il modo più facile per far arrivare l'aggiustamento nei target.

## 6. Gate e tetti

| | Verso meno azioni | Verso più azioni |
|---|---|---|
| Quando si vede | appena si lancia lo script: lanciarlo è la richiesta | solo con `--set AGGIUSTA_IN_AUMENTO=True` |
| Tetto | **20 punti** (`TETTO_RIDUZIONE`) | **10 punti**, fisso |
| Limite per obiettivo | mai sotto l'atterraggio, né sotto 0 | mai sopra il 100% |
| Obiettivi | §5.3, regola larga | §5.3, regola stretta |

- **Perché 20.** I profili del pianificatore centrali distano 25 punti (Moderato 40%, Crescita 65%, Crescita massima 90%). Con 20 l'aggiustamento resta sotto un gradino intero: oltre, non è più un aggiustamento, è un altro profilo, e lo decide chi pianifica. È un giudizio, non una stima.
- **Perché 10.** È metà del precedente: l'asimmetria della P2 messa in numeri. Anche questo è un giudizio.
- **Cosa si può cambiare con `--set`**: `ANNO_PIANO`, `TETTO_RIDUZIONE` (tra 0 e 1) e `AGGIUSTA_IN_AUMENTO`. Il tetto verso più azioni, l'orizzonte minimo e il profilo neutro hanno il nome che inizia con «_» e quindi `--set` li rifiuta, come già per il disclaimer del fabbisogno: un gate stretto che si allarga da riga di comando non è stretto.
- `TETTO_RIDUZIONE` fuori da [0, 1] o che non è un numero: `ERRORE:`, rc 1 (S24).
- `AGGIUSTA_IN_AUMENTO` accetta solo `True` o `False`; `=si` e `=1` danno `ERRORE:`, rc 1 (S24). Lo script lo controlla, perché `--set` lascia passare una parola qualsiasi come testo, e in Python un testo non vuoto vale vero.
- **Senza l'interruttore**, con `G < 0`, il report dice tre cose: il lavoro è più obbligazionario del neutro, di quanti euro; l'opzione esiste, che cosa fa e perché è chiusa; come chiederla. Nessuna quota aggiustata, né a terminale né nel JSON.
- Con l'interruttore e `G > 0` l'interruttore non ha effetto, e il report lo dice.
- **Quando un limite scatta** il report dice quale (tetto, atterraggio o 100%) e quanti euro di scarto restano non compensati. Se scatta il tetto aggiunge che **a decidere i punti è il tetto, non lo scarto**.

**Il tetto deciderà quasi sempre, per chi è giovane.** Il capitale umano è molto più grande del portafoglio, quindi lo scarto intero non ci sta. Sull'esempio del plugin (sviluppatore di 35 anni, scarto 15% del capitale umano), con la proiezione della lente e supponendo che tutto il portafoglio sia su obiettivi ammessi:

| Età | Capitale umano | Scarto | Portafoglio | Punti prima del tetto |
|---|---|---|---|---|
| 35 | €705.036 | €105.755 | €90.000 | 117,5 |
| 45 | €608.099 | €91.215 | €215.224 | 42,4 |
| 50 | €527.692 | €79.154 | €292.508 | 27,1 |
| 53 | €466.289 | €69.943 | €344.283 | 20,3 |
| 55 | €419.043 | €62.856 | €381.235 | 16,5 |
| 60 | €275.481 | €41.322 | €482.838 | 8,6 |

Fino a circa 53 anni l'opzione dice «riduci del massimo», e la misura in euro serve solo per il segno e per lo scoperto. Il valore del tetto è quindi la vera decisione di merito (domanda 1 del §15).

## 7. Esempi svolti

Calcoli del 01/01/2027 con gli script del repository su copie dei file d'esempio e un calcolo usa e getta fuori dal repository. I due ingressi si ottengono così:

```
python glidepath-obiettivi.py pianificatore.xlsx --json glide.json
python capitale-umano.py --dati persona.json --json cu.json
```

La persona degli esempi A e B è `esempio-capitale-umano.json` con `eta` 58, senza `settore`, `override` vuoto, €150.000 in azioni, €100.000 in obbligazioni e €25.000 di liquidità. Il pianificatore è la copia del modello con questi obiettivi:

| Obiettivo | Target | Orizzonte | Profilo | Già accantonato | Priorità, tipo | Quota oggi |
|---|---|---|---|---|---|---|
| Fondo di emergenza | 15.000 | 1 | Preservazione | 15.000 | essenziale, permanente | 0% |
| Auto | 20.000 | 4 | Conservativo | 10.000 | importante, terminante | 10% |
| Integrazione della pensione | 300.000 | 12 | Crescita | 200.000 | desiderabile, terminante | 65% |
| Aiuto ai figli | 60.000 | 10 | Moderato | 50.000 | importante, terminante | 40% |

La somma dei già accantonato è €275.000, come il portafoglio della lente: nessun avviso **sulla somma**. Esce invece quello sull'anno 0, perché l'Auto ha 4 anni di orizzonte e la finestra è di 7.

### A. Verso meno azioni, sotto il tetto (`privato_ciclico`, 58 anni)

- HC €270.163, `s` 0,30. Scarto: (0,30 − 0,15) × 270.163 = **€40.524**.
- Ammessi: Auto, Integrazione, Aiuto ai figli. Capitale €260.000. Punti: 40.524 / 260.000 = **15,6**, sotto i 20.

| Obiettivo | Target | Con l'aggiustamento | Euro mossi |
|---|---|---|---|
| Fondo di emergenza | 0% | escluso: permanente | — |
| Auto | 10% | 0,0% (pavimento) | 1.000 |
| Integrazione della pensione | 65% | 49,4% | 31.173 |
| Aiuto ai figli | 40% | 24,4% | 7.793 |
| **Portafoglio** | **54,9%** | **40,4%** | **39.966** |

Restano scoperti €559, per il pavimento dell'obiettivo Auto.

| Sensibilità | Scarto | Punti prima del tetto | Punti |
|---|---|---|---|
| quota +10 punti | €67.541 | 26,0 | 20,0 |
| caso base | €40.524 | 15,6 | 15,6 |
| quota −10 punti | €13.508 | 5,2 | 5,2 |

### B. Verso più azioni (`pubblico`, stesso patrimonio e stesso piano)

- HC €299.206, `s` 0,05. Scarto: (0,05 − 0,15) × 299.206 = **−€29.921**.
- **Senza interruttore**: lo scarto, la spiegazione e il comando per chiedere l'opzione. Nessuna quota.
- **Con `--set AGGIUSTA_IN_AUMENTO=True`**: ammessa solo l'Integrazione della pensione (Aiuto ai figli è importante, Auto è importante e vicina). Punti prima del tetto 29.921 / 200.000 = 15,0; **tetto a 10**. Quota dal 65% al **75%**, portafoglio dal 54,9% al 62,2%, €20.000 mossi, **€9.921 scoperti**.
- A 62 anni invece di 58 il tetto non scatta: HC €169.495, scarto −€16.949, 8,5 punti, quota al 73,5%, portafoglio al 61,1%, scoperto zero.
- **Sensibilità: con la quota a +10 punti lo scarto è zero.** Vale per ogni `pubblico` senza azioni del datore, a qualunque età: 0,05 + 0,10 è la quota del neutro. È l'unico dei sei profili sotto il neutro, quindi il verso «più azioni» poggia quasi sempre su una differenza grande quanto l'incertezza dichiarata. Il report deve scriverlo.

### C. Il tetto che decide (lo sviluppatore di 35 anni del plugin)

`esempio-capitale-umano.json` con **`risparmio_annuo` 10.000 invece di 9.000**; il pianificatore d'esempio con €12.000 sul fondo di emergenza, €10.000 sull'anticipo casa e €68.000 sul lungo termine.

Il risparmio annuo cambia apposta: il pianificatore modificato non è più l'esempio del plugin, e con la lente ancora d'esempio lo script si fermerebbe (§8.5). Muove solo la proiezione della lente, che qui non si usa (S25).

- Scarto 0,15 × 705.036 = **€105.755**, più dell'intero portafoglio (€90.000). Ammessi casa e lungo termine, €78.000. Punti prima del tetto 135,6; **tetto a 20**.
- Casa dal 40% al 20%, lungo termine dal 65% al 45%, portafoglio dal 53,6% al 36,2%. Mossi €15.600, **scoperti €90.155**.
- Con ±10 punti: scarto €176.259 e €35.252, punti prima del tetto 226,0 e 45,2, sempre 20 dopo.

### D. Il nucleo (stesso piano di C)

`esempio-capitale-umano-nucleo.json` con `risparmio_annuo` 13.000 invece di 12.000, per la stessa ragione.

- Persona 1: +€105.755. Persona 2 (`pubblico`, HC €656.001): −€65.600. Scarto del nucleo **€40.155**.
- Punti prima del tetto 51,5, tetto a 20, stesse quote di C, scoperti €24.555.
- Con la quota della persona 1 a −10 punti lo scarto diventa −€30.348: **cambia verso**.

### E. Un piano già in corso

Come C (stessa persona, stesso pianificatore), con `--set ANNO_PIANO=15`.

- L'anticipo casa è concluso. Al lungo termine restano 5 anni e il calendario dice 46,4% (65% × 5/7). Punti prima del tetto 155,5; tetto a 20: **−20 punti**, quota al 26,4%. Mossi €13.600, scoperti €92.155.
- Portafoglio, sui già accantonato ancora attivi (€80.000): 39,5% → 22,5%, cioè **−17,0 punti**.
- Il calendario per l'anno 15 dice 42,9% (`portafoglio[15]`). Con la differenza il target diventa **25,9%**, non 22,5%.
- Nessun avviso sulla somma, perché l'obiettivo concluso vi conta ancora, e nessuno sull'anno 0.
- Verso più azioni lo stesso obiettivo sarebbe escluso: mancano meno di 10 anni.

### F. Gli esempi del plugin senza modifiche

Scarto €105.755; l'unico ammesso con capitale è l'anticipo casa (€5.000, 40% → 20%), €1.000 mossi e €104.755 scoperti. Escono l'avviso sulla somma (€5.000 contro €90.000), quello sull'anno 0 e la dichiarazione dei dati d'esempio.

## 8. Interfacce

### 8.1 `glidepath-obiettivi.py --json`: due campi in più

- In ogni voce di `obiettivi`: `priorita`, com'è nel lettore unico del pianificatore (minuscolo; stringa vuota se manca).
- In testa: `dati_esempio`, vero se il pianificatore letto ha gli stessi dati del modello del plugin, anche copiato altrove. `e_un_esempio` del motore confronta solo file JSON, quindi qui si confronta ciò che restituisce `leggi_pianificatore`, senza ripetere i suoi avvisi.

Si è preferito aggiungere campi al JSON invece di rileggere l'Excel: il lettore resta uno e lo script nuovo non dipende da `openpyxl`. Il report a terminale non cambia di una riga e nessun campo esistente cambia nome o valore. Il file JSON però **non è più identico byte per byte** a prima: va dichiarato in «Output cambiati». Controllato nel codice: `t_json_obiettivi` guarda singole chiavi e non l'elenco completo; la firma `glide_path` del cruscotto e `_glide_path` leggono solo le chiavi che conoscono.

### 8.2 `capitale-umano.py --json`: nessun campo in più

C'è già tutto: `persone[]` con `persona`, `HC`, `HC_az`, `s` e `profilo_usato` (con `nome` e `quota_azionaria_hc`); `dati_esempio`; `bilancio.F_portafoglio`.

### 8.3 `aggiustamento-target.py`

```
python aggiustamento-target.py --from glide.json --from cu.json [--set NOME=VALORE ...] [--json FILE]
```

- In `skills/it-pianificazione-obiettivi/assets/`, con `cli()` del motore e codici di uscita 0/1/2. `--json -` è ammesso, come in lente e fabbisogno.
- **`--from` è letto dallo script, non dalla mappa `da_json` di `cli()`**, come fa `fabbisogno-protezione.py`. I due JSON hanno una chiave con lo stesso nome (`dati_esempio`) e la mappa terrebbe solo l'ultima; inoltre stamperebbe a terminale intere liste. Ogni file si riconosce dalle sue chiavi; l'ordine non conta.
- Errori con rc 1 e il rimedio: manca uno dei due JSON (con il comando che lo scrive); due file dello stesso tipo; file non riconosciuto; JSON del glide path senza `priorita`, da una versione precedente («rigenera il file con glidepath-obiettivi.py --json»); JSON della lente senza `persone`. Senza argomenti lo script non gira su un esempio: dice quali due file servono.
- **Il JSON scritto non deve poter passare per un calendario.** `capitale-umano.py --from` accetta qualunque JSON con la chiave `portafoglio`, e il cruscotto riconosce il glide path da `anni`, `portafoglio`, `finestra` e `obiettivi[].quota_azionaria`. Le chiavi nuove evitano quindi `portafoglio`, `anni`, `posizioni`, `target` e `quota_azionaria`, e un test prova che i due script lo rifiutano.

Chiavi del JSON, con le quote a 4 decimali e gli euro a 2 (S21):

| Chiave | Contenuto |
|---|---|
| `dati_esempio`, `anno_piano` | vero se entrambi gli ingressi sono d'esempio; l'anno usato |
| `neutro` | `profilo`, `quota` |
| `scarto` | `euro` con il segno, `verso` (`meno_azioni`, `piu_azioni`, `nessuno`), `persone[]` (`persona`, `profilo`, `HC`, `s`, `scarto`) |
| `gate` | `aperto`, `motivo` (da un elenco chiuso di testi) |
| `aggiustamento` | `null` a gate chiuso, a scarto zero o senza ammessi; altrimenti `punti_prima_del_tetto`, `punti`, `tetto`, `limiti_scattati[]`, `capitale_ammesso`, `euro_mossi`, `euro_scoperti`, `voci[]`, `quota_complessiva` (`originale`, `aggiustata`, `calendario`, `differenza`) |
| `voci[]` | `nome`, `ammesso`, `motivo_esclusione`, `capitale`, `quota_originale`, `quota_aggiustata`, `differenza`, `euro` |
| `sensibilita[]` | `persona`, `variante`, `scarto`, `verso`, `punti_prima_del_tetto`, `punti` (`null` a verso chiuso o senza capitale ammesso, 0 a scarto zero) |
| `avvisi[]`, `validita`, `disclaimer` | testi |

### 8.4 Il report

Nell'ordine: titolo, disclaimer e validità («vale per quest'anno; i target del piano non sono cambiati»); dati d'esempio, se lo sono; scarto per persona e totale, contro il neutro; gate e verso; tabella degli obiettivi con **target del piano** e **con l'aggiustamento** affiancati, i punti da applicare, e gli esclusi con il motivo; quota del portafoglio prima e dopo, quella del calendario per l'anno del piano e la differenza in punti da applicarvi; limite scattato ed euro scoperti; sensibilità; come usarlo; disclaimer.

Il blocco «come usarlo» dice quattro cose:

1. **Dove e che cosa ricopiare**: la **differenza in punti**, applicata ai target del calendario che il ribilanciamento usa, se si decide di farlo, riproporzionando le altre classi perché la somma resti 100%. **Mai nelle quote dei profili del pianificatore**: al lancio successivo lo script partirebbe da una quota già aggiustata e la aggiusterebbe di nuovo. Lo script non può accorgersene.
2. **Non sommarlo** alla «OPZIONE» del Monte Carlo: sono due modi di spostare la stessa quota. Verso più azioni, guardare prima il Monte Carlo: se l'obiettivo è già in linea, più rischio non serve.
3. **Che cosa costa.** Meno azioni vuol dire rendimento atteso più basso: il versamento necessario sale e la probabilità cambia. Più azioni vuol dire caso brutto più severo. Entrambi gli effetti si guardano con il Monte Carlo su una copia del pianificatore. Ogni vendita è un evento fiscale.
4. **Rifarlo** alla prossima revisione.

Ordine di grandezza del punto 3, per la reference: sull'obiettivo d'esempio da €100.000 a 20 anni, con niente di accantonato, scendere dal 65% al 45% per tutta la durata porta il rendimento atteso dal 5,5% al 4,3% e il versamento da €384 a **€425 al mese** (+11%). È un limite superiore, perché l'aggiustamento si rifà ogni anno.

### 8.5 Casi limite

| Caso | Comportamento |
|---|---|
| Nessun capitale umano (pensionato, redditi a zero) | «Nessun reddito da lavoro futuro: non c'è nulla da compensare». Nessuna quota aggiustata, rc 0 |
| Profilo uguale al neutro | Scarto zero: «le quote della pianificazione restano le tue». La sensibilità si stampa |
| `privato_stabile` con azioni del datore | Non è zero: a 58 anni con il 10% del reddito in azioni, `s` 0,235, scarto €24.208, 9,3 punti |
| Nucleo | Scarti sommati con il segno; righe per persona; sensibilità una persona alla volta |
| Una persona del nucleo in pensione | Il suo scarto è zero; conta l'altra |
| Nessun obiettivo ammesso, o ammessi senza capitale | Scarto e motivi di esclusione, nessuna quota, rc 0 |
| Tutti e due gli ingressi d'esempio | Calcola, lo dichiara in testa e nel JSON |
| **Uno solo d'esempio** | Errore, rc 1: un numero che mescola dati veri e finti sembra personale. Il messaggio dice quale file è d'esempio |
| JSON della lente scritto prima dell'ultimo cambio dei profili | Non si riconosce; il report ricorda di rigenerare i due JSON insieme |
| `serie_storica` (serie propria) | Non riguarda questo script: né il glide path né la lente usano la serie storica, e i loro JSON non la portano |

### 8.6 Comando, skill, revisione

- `commands/aggiustamento-target.md`, alias sottile (una skill, `$ARGUMENTS`, `disable-model-invocation: true`, disclaimer), con la riga nel README. `disable-model-invocation` impedisce a Claude di lanciare da solo il **comando**, non lo **script**, che dalla skill resta raggiungibile. La garanzia vera della richiesta esplicita è la regola di condotta qui sotto, scritta nella skill (S26).
- Skill: un **paragrafo dentro lo Step 8**, dopo «È una lente, non un target», come il look-through; non uno Step 10. Circa 12 righe: i due comandi, che cosa esce e la regola di condotta. Il dettaglio sta nella reference. Con le voci dell'elenco dei riferimenti e un anti-pattern si arriva a circa 482 righe.
- **Regola di condotta per Claude**: non proporre l'aggiustamento se l'utente non lo chiede; se la lente mostra un lavoro lontano dal neutro può dire che l'opzione esiste. Non mettere `AGGIUSTA_IN_AUMENTO=True` di propria iniziativa, nemmeno quando il report spiega come. Riportare sempre target originale, tetto, scoperto e sensibilità insieme alla quota aggiustata. Non scriverla nei file dell'utente.
- `it-revisione`: una riga nella sezione «Capitale umano» del template e una frase nella skill: chi usa l'aggiustamento lo rifà con i JSON dell'anno. Nessuna riga nel contratto di input. Il cruscotto non cambia: già oggi rifiuta un JSON che non riconosce e chiede di toglierlo.

## 9. Testi da rivedere

**Restano veri, non si toccano** (la lente non modifica i target nemmeno dopo questa voce):

| Dove | Testo |
|---|---|
| `capitale-umano.py`, docstring, righe 1163 e 1182 | «È una LENTE, non un target», «Lente diagnostica, non consulenza», «non un'allocazione da adottare» |
| `capitale-umano.py`, `ETICHETTA_EQUIVALENZA` | «calcolo, non target: non modifica l'allocazione…» |
| `cruscotto.html`, riga 899 | «È una lente, non un target» |
| `template-revisione.md`, riga 64; `it-revisione/SKILL.md`, contratto di input | «è una lente, non un target» |
| `tests/run_tests.py`, test T15 sull'equivalenza e O2 sul nucleo | «calcolo, non target»; «non modifica i target» |
| `commands/capitale-umano.md` | lo Step 8 come lente |

**Cambiano o si completano**

| Dove | Cosa |
|---|---|
| `it-pianificazione-obiettivi/SKILL.md`, Step 8 | la frase resta, seguita dal paragrafo sull'opzione |
| `references/capitale-umano.md`, apertura e diagnosi 2 | la frase resta; un rimando ad `aggiustamento-target.md` |
| `references/glide-path.md`, «Il collegamento con it-rebalance» | una riga: il calendario che si esegue è quello originale |
| README: flusso end-to-end, comandi, tabella delle skill, tabella strumenti ↔ test, conteggio dei test | «come lente e non come target», più l'opzione a richiesta |
| Spec T15, D1 | una nota datata: «precisata il 1/1/2027», con il rimando a questa spec; il testo storico non si riscrive |
| ROADMAP (Decisioni, T15, voce 4.2), HANDOFF §3 | dopo l'approvazione: la decisione di postura non è più in attesa |

## 10. Reference

Una sola, nuova: `skills/it-pianificazione-obiettivi/references/aggiustamento-target.md`. Contiene il metodo e le formule, la natura di ogni parametro (giudizio, letteratura, convenzione), gli esempi A, B e C, la tabella del §6 sul tetto, che cosa fare del risultato e i limiti. Serve l'indice se arriva a 100 righe. Nessun marcatore: non contiene norme, e la quota del neutro è citata con il rimando al CSV.

**Fonti**, tutte già nella bibliografia di `capitale-umano.md`:

- Ibbotson, Milevsky, Chen e Zhu (2007): il capitale umano come classe di attivo, con il suo rischio e la sua correlazione con i mercati; un capitale umano più «azionario» chiede un portafoglio con meno azioni, e viceversa.
- Bodie, Merton e Samuelson (1992): chi può modulare quanto e fino a quando lavorare regge più rischio.
- Benzoni, Collin-Dufresne e Goldstein (2007), Huggett e Kaplan (2016): perché la quota non è quasi zero per tutti, e perché è incerta.

**Dalla letteratura viene il principio della compensazione.** Il lavoro neutro, i due tetti e le regole di ammissione sono scelte del progetto, e la reference lo scrive.

## 11. Test

Minimo richiesto; il costruttore ne aggiunge.

- **Valori chiusi**: gli esempi A, B (senza e con interruttore, a 58 e a 62 anni), C, D, E ed F del §7, sulla catena vera Excel → glide path → script e dati → lente → script.
- **Invarianti**: `mosso + scoperto = |G|` entro 1 euro, e lo scoperto mai negativo; `quota_complessiva.originale` uguale a `portafoglio[0]` entro l'arrotondamento, con `ANNO_PIANO` 0; i target originali nel JSON uguali a quelli del glide path; con `privato_stabile` senza azioni del datore lo scarto è zero a ogni età; più quota azionaria nel capitale umano, quota aggiustata mai più alta; scambiare l'ordine dei `--from` non cambia nulla; verso meno azioni, avanzando `ANNO_PIANO` di un anno alla volta a punti fermi, la quota aggiustata non risale mai.
- **Gate**: verso più azioni senza interruttore nessuna quota aggiustata, né a terminale né nel JSON, sensibilità compresa; `AGGIUSTA_IN_AUMENTO=si` e `=1`, `TETTO_RIDUZIONE=1.5`, `=-0.1` e `=abc` sono errori con rc 1; `--set` sui nomi con «_» è rifiutato; interruttore acceso con scarto positivo senza effetto.
- **Ammissione**: una riga per ogni condizione della tabella del §5.3, nei due versi; importante ammesso in riduzione e non in aumento; finestra di 12 anni nel foglio che esclude dall'aumento un obiettivo a 11; priorità vuota; obiettivo coperto escluso in aumento e ammesso in riduzione, senza target ammesso in entrambi.
- **Anno del piano**: −1, 1.5, True e un anno oltre `anni[-1]` sono errori; nell'anno pari all'orizzonte l'obiettivo è escluso ma pesa nella quota del portafoglio, l'anno dopo non più; con l'anno 15 `quota_complessiva.calendario` è `portafoglio[15]` e il report dà la differenza.
- **Avvisi**: somma ai due lati di 0,9 e 1,1 volte il portafoglio, con un obiettivo concluso; anno 0 con orizzonte sotto la finestra e pari alla finestra.
- **Sensibilità**: `null` a verso chiuso e senza ammessi, 0 a scarto zero; una variante che cambia verso usa ammessi e tetto del nuovo verso.
- **Limiti**: tetto, atterraggio diverso da zero, 100%; euro scoperti e causa in ciascun caso.
- **Casi limite**: tutte le righe del §8.5; somma dei già accantonato lontana dal portafoglio.
- **Separazione**: il JSON nuovo passato a `capitale-umano.py --from` e a `genera-cruscotto.py --from` è rifiutato; dopo un lancio Excel, `glide.json` e `cu.json` sono identici byte per byte.
- **Compatibilità**: report di glide path e lente uguali a prima; JSON del glide path uguale tolti `priorita` e `dati_esempio`; JSON del glide path della versione precedente rifiutato con il rimedio.
- **Igiene**: disclaimer a terminale e nel JSON; nessuna uscita con formule da raccomandazione (come il test igiene di O4); numeri degli esempi nella reference uguali a quelli dello script; `s_neutro` letto dal CSV (cambiando il CSV cambia lo scarto); interfaccia comune (`SCRIPT_CLI`, oggi con 19 script fissati da un `assert`, e `ARGOMENTI_DEFAULT` con due fixture JSON); alias sottile e README.
- **Mutanti**, con verbale: segno dello scarto; `s` effettiva scambiata con la quota del profilo; capitale di tutti gli obiettivi al posto degli ammessi; i due tetti scambiati; pavimento tolto; «importante» ammesso in aumento; riga 0 del calendario al posto di quella di `ANNO_PIANO`.

## 12. Documentazione, processo, rilascio

- CHANGELOG, «Non rilasciato»: la voce e, in «Output cambiati», i due campi del JSON del glide path; nessun numero cambia.
- Versioni: it-pianificazione-obiettivi 0.29 → **0.30**, it-revisione 0.14 → **0.15**; README e storia delle skill le seguono (un test le confronta).
- ROADMAP: una decisione nuova con data 1/1/2027 (P1-P3), la voce 4.2 spuntata a lavoro finito, la issue #74 chiusa dalla pull request.
- Un solo piano, in `docs/sviluppo/piani/`. Divisione possibile: (a) campi del glide path, (b) script, (c) reference, skill, comando e testi del §9. Ogni task con esecutore e revisore; revisione finale con esito in `docs/sviluppo/revisioni/esito-ondata-4-aggiustamento.json`.
- Rilascio: 0.16.0. Con questa voce l'ondata 4 è completa; l'ordine rispetto alla 0.15.0 resta del proprietario.

## 13. Limiti dichiarati

- È una **regola di compensazione**, non un'ottimizzazione: niente utilità né avversione al rischio. Un euro di capitale umano «azionario» è trattato come un euro di azioni, mentre non si vende e si muove con la borsa meno di quanto la quota lasci pensare.
- La quota azionaria del capitale umano è per categoria di lavoro e per lo più un giudizio. La sensibilità lo mostra, non lo risolve.
- Il lavoro neutro è una convenzione. Un altro neutro sposterebbe tutti gli scarti e cambierebbe il verso per qualcuno.
- Per gran parte della vita lavorativa decide il tetto (§6).
- Il metodo non dice nulla su **quanto** capitale umano resta (§5.1), né sul settore: la sovrapposizione settoriale resta nella diagnosi 4 della lente. Ridurre le azioni in generale non toglie la concentrazione nel proprio settore.
- La pensione INPS non entra: la lente la conta tutta come obbligazione, anche per il neutro.
- Fondo pensione e TFR contano solo se l'utente li ha messi tra i già accantonato. Quei soldi non sempre si possono spostare, e lo script non lo sa.
- I punti si calcolano sul capitale di oggi; i versamenti dell'anno seguono la quota che l'utente sceglie e non sono nel conto.
- Il passaggio tra scarto positivo e negativo cambia regole di ammissione e tetto: due situazioni vicine allo zero danno comunque aggiustamenti piccoli, ma su obiettivi diversi.
- Un obiettivo che in aumento passa da 10 a 9 anni perde l'aggiustamento in un colpo solo.
- Verso più azioni lo script non conosce la probabilità di riuscita: esclude gli obiettivi coperti, non quelli in linea (§5.3).
- Dopo l'anno 0 la differenza del portafoglio è calcolata sui già accantonato veri e applicata a un target pesato sul capitale proiettato: è un'approssimazione. Per obiettivo i punti sono esatti.
- L'anno del piano lo dichiara l'utente: con quello sbagliato la quota di partenza è sbagliata, e un avviso copre solo il caso dell'anno 0.
- Una quota già aggiustata e riscritta nel pianificatore non si riconosce (§8.4).

## 14. Scelte di chi ha scritto la spec, da controllare

Nel testo sono citate con S e il numero.

| # | Scelta | Perché | Dove |
|---|---|---|---|
| 1 | Neutro = `privato_stabile` | È il caso ordinario; chi lo ha legge zero. Quattro profili su sei stanno sopra | §5.1 |
| 2 | Il neutro ha lo stesso valore in euro e cambia solo la quota | Separa «quanto è azionario» da «quanto vale» | §5.1 |
| 3 | Stessi punti su tutti gli ammessi, sul già accantonato | È l'unico capitale diviso per obiettivo | §5.2 |
| 4 | Ciò che un obiettivo al limite non assorbe resta scoperto | Ridistribuirlo darebbe punti diversi e nasconderebbe il limite | §5.2 |
| 5 | Verso meno azioni, nessun orizzonte minimo | Con una soglia le azioni risalirebbero vicino alla scadenza | §5.3 |
| 6 | Verso più azioni, solo obiettivi desiderabili, oltre 10 anni e oltre la finestra | Allinea il gate stretto a quello del Monte Carlo | §5.3 |
| 7 | Permanenti sempre esclusi | Sono riserve, senza una data | §5.3 |
| 8 | Tetti: 20 punti in riduzione, 10 in aumento | Meno di un gradino tra profili; la metà, per l'asimmetria | §6 |
| 9 | Tetto in aumento, orizzonte minimo e neutro non modificabili con `--set` | Il gate stretto non si allarga da riga di comando | §6 |
| 10 | Sensibilità sulla quota effettiva, con i punti prima del tetto | Dopo il tetto il risultato sembra stabile e non lo è | §5.5 |
| 11 | Solo l'anno in corso | Lo scarto cala con l'età; un secondo calendario finirebbe nei target | §5.6 |
| 12 | Quota dalla riga `ANNO_PIANO` del calendario, non sempre dalla riga 0 | È la convenzione di `it-revisione`; la riga 0 è sempre la quota piena del profilo | §5.2 |
| 13 | `priorita` e `dati_esempio` nel JSON del glide path | Un solo lettore dell'Excel | §8.1 |
| 14 | Senza i due `--from` errore; con un solo ingresso d'esempio errore | Nessun numero che sembri personale senza esserlo | §8.3, §8.5 |
| 15 | Comando proprio, paragrafo nello Step 8 | Il comando rende riconoscibile la richiesta; la skill ha poche righe libere | §8.6 |
| 16 | Fuori dal cruscotto; `it-revisione` ricorda di ricalcolare | Il cruscotto mostra il piano, e questa non è il piano | §2, §8.6 |
| 17 | `ANNO_PIANO` intero tra 0 e `anni[-1]`; nell'anno di scadenza l'obiettivo è escluso ma pesa nel portafoglio | Il calendario lo tiene fino a quell'anno, all'atterraggio | §5.2 |
| 18 | Avviso sull'anno 0 per i non permanenti con orizzonte sotto la finestra | La riga 0 riparte dalla quota piena | §5.2 |
| 19 | Avviso sulla somma oltre ±10% del portafoglio della lente, conclusi compresi | Le due fonti descrivono gli stessi soldi | §5.2 |
| 20 | Verso più azioni, esclusi gli obiettivi già coperti | Più rischio non compra nulla | §5.3 |
| 21 | Tolleranza di 1 euro anche sullo scoperto; quote a 4 decimali, euro a 2 | Nessun «−€0»; la stessa precisione del glide path | §5.2, §8.3 |
| 22 | Si applica la differenza in punti al target del calendario | Dopo l'anno 0 i pesi sono diversi | §5.4 |
| 23 | Ogni variante della sensibilità segue le regole del proprio verso; `null` e 0 distinti | Chiuso e nullo non sono la stessa cosa | §5.5 |
| 24 | Valori non validi di `--set`: errore, rc 1 | Un gate non si apre per un refuso | §6 |
| 25 | Esempi C, D, E con `risparmio_annuo` cambiato | I valori chiusi si riproducono senza eccezioni alla scelta 14 | §7 |
| 26 | La richiesta esplicita è garantita dalla regola di condotta nella skill | Il comando non blocca lo script | §8.6 |

## 15. Domande aperte per il proprietario

1. **Il tetto verso meno azioni: 20 punti?** Fino a circa 53 anni, nell'esempio, è il tetto a decidere e non lo scarto (§6): questo numero è, in pratica, il suggerimento che leggerà chi è giovane. Alternative: 10 punti, come nell'altro verso; oppure nessun numero quando il tetto scatta, solo la direzione. *Risposta consigliata: 20 punti, con il report che dice «a decidere è il tetto» e mostra gli euro scoperti.* **Risposta del proprietario (1/1/2027): come consigliato.**
2. **Quali obiettivi si toccano in ciascun verso?** In riduzione la spec ammette anche quelli vicini e quelli importanti, per esempio l'anticipo casa a 6 anni; in aumento solo i desiderabili oltre 10 anni. La voce 4.2 del programma proponeva «solo sugli obiettivi lontani e non essenziali» per entrambi. *Risposta consigliata: la regola asimmetrica della spec, perché una soglia di orizzonte in riduzione farebbe risalire le azioni vicino alla scadenza.* **Risposta del proprietario (1/1/2027): come consigliato.**

## 16. Cosa resta al proprietario

Rispondere alle due domande, confermare o cambiare le scelte del §14, approvare la spec. A lavoro finito, provare il comando sul proprio caso.

## 17. Cosa resta al costruttore

Nomi delle funzioni e testo dei messaggi; forma delle tabelle a terminale; come leggere il CSV dei profili senza duplicarne il lettore; come costruire i pianificatori dei test; divisione in commit; test oltre il minimo. Ogni scelta che cambia un'interfaccia del §8 si annota nel piano.
