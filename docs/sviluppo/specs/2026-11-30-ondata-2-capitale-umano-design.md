# Ondata 2 — capitale umano, il modello: volatilità personale e secondo reddito (design)

Stato: approvata dal proprietario il 30/11/2026 e implementata lo stesso giorno (PR #67); letta da un revisore contro il repository prima dell'approvazione (§4.1, §6.5, §6.8) e aggiornata dopo la revisione finale dell'implementazione (§5.1, §14). È la spec dell'ondata 2 del programma di completamento (`2026-11-14-completamento-roadmap-design.md`, §5 e §8), che ne fissa l'impianto e lascia a questa ciò che resta da chiudere. Le due voci entrano nella 0.14.0, che per decisione del proprietario del 30/11/2026 esce con la sola ondata 2; l'ondata 3 passa alla 0.15.0 e l'ondata 4 alla 0.16.0.

> ⚠️ Come il resto del plugin: strumento di pianificazione personale, non consulenza finanziaria, fiscale o previdenziale.

## 1. Intento

Il proprietario vuole chiuse le voci aperte della ROADMAP. L'ondata 2 ne chiude due, tutte e due della lente del capitale umano (T15):

- **2.1 Volatilità personale del reddito.** Oggi `sigma_h` viene dal profilo di lavoro, cioè da una categoria. L'estratto conto INPS ha le retribuzioni di ogni anno della persona: `importa-previdenza.py` ne ricava un'indicazione personale.
- **2.2 Secondo reddito del nucleo.** Oggi la lente vale per una persona e rifiuta `persone`. Chi vive in due con due redditi ha un patrimonio solo e due capitali umani: la lente deve leggerli insieme.

Due fatti trovati nel codice orientano il lavoro:

- `sigma_h` entra **solo** nella fascia P10-P90 della proiezione (diagnosi 3). Bilancio, esposizione e sensibilità non la leggono. Lo stesso vale per la correlazione tra due redditi: con la quota azionaria esplicita per profilo (decisione D7 di T15) due capitali umani si sommano, e la correlazione muove soltanto la fascia.
- Il modello applica `sigma_h` come uno shock che si accumula ogni anno (`h_sim *= exp(ln(1+g) + sigma_h·z)`): è la volatilità della parte **permanente** delle variazioni. Le variazioni annue di un estratto contengono anche la parte che rientra (premi, straordinari). Messa grezza nel modello, la volatilità osservata allarga troppo la fascia. E la parte permanente, da sola, non si ricava dall'estratto di una persona (§4.1).

## 2. Obiettivi, non obiettivi, anti-obiettivi

**Obiettivi**

1. `importa-previdenza.py` stampa e scrive nel JSON la volatilità osservata e un'indicazione per `sigma_h`, con l'intervallo della stima, o dice che non si può stimare.
2. `capitale-umano.py` accetta `persone` (una o due) e produce le cinque diagnosi sul nucleo, con una riga di sensibilità «il reddito si ferma» per ciascuna persona.
3. Il cruscotto e `it-revisione` leggono il JSON del nucleo senza cambiare la forma del bundle.
4. Ogni numero nuovo è fissato da un test, e i test cadono sotto mutazione.

**Non obiettivi**

- Nessuna diagnosi nuova sulla relazione tra i due redditi (stesso datore, dipendenza reciproca): deciso dal proprietario il 30/11/2026. Resta la somma, più la riga «il reddito si ferma».
- Niente ricalibrazione dei profili: `sigma_h`, `p_u` e gli altri valori del CSV sono dell'ondata 3.
- Niente polizza vita né pensione ai superstiti (ondata 4.1), niente aggiustamento dei target (4.2).
- Più di due redditi.
- Riquadri per persona nel cruscotto (deciso dal proprietario: forma del bundle invariata).

**Anti-obiettivi**

- Cambiare un numero a chi usa `persona`: report e JSON di oggi restano identici, salvo le chiavi aggiunte al JSON (§6.7).
- Usare la stima al posto del profilo senza che l'utente lo chieda.
- Dare alla stima un'aria di precisione che non ha: mai il numero senza il suo intervallo.
- Nomi propri nei file, negli output e nei test. Le persone sono «persona 1» e «persona 2».
- Rete negli script. Dati reali nelle fixture (il repository è pubblico).
- La lente che diventa un target.

## 3. Vincoli

- Regole di lavoro dell'HANDOFF §4: TDD, test che vincolano i numeri, validazione per mutazione, fonti primarie con marcatore `Verificato: AAAA-MM`, propagazione in tutte le copie, messaggi di commit in italiano.
- L'interfaccia comune degli script (`motore_bootstrap.cli`, `--set`, `--json`, `--from`, codici d'uscita 0/1/2, formati italiani) non cambia.
- `importa-previdenza.py` oggi usa solo la libreria standard oltre a `motore_bootstrap`: resta così.
- Il generatore del cruscotto classifica ogni campo del bundle per la versione anonimizzata: un campo nuovo non classificato viene scartato dalla guardia. La versione del bundle resta 2.
- La CI gira su Windows: niente dipendenza da locale o da percorsi.

## 4. Approcci considerati

### 4.1 Volatilità personale (2.1)

| | Cosa fa | Esito |
|---|---|---|
| A | Deviazione standard delle variazioni reali annue, usata così | Scartato: conta anche la parte che rientra. Nel modello, che accumula lo shock, un 6% osservato su 30 anni dà circa ±33% |
| B | Solo la parte permanente, dalle variazioni a più anni di distanza (Carroll e Samwick 1997) | Scartato con C |
| C | L'osservata come tetto e la parte permanente stimata sulla persona, con il suo intervallo | Scelto il 30/11/2026 e poi **ritirato** lo stesso giorno, dopo la prova qui sotto |
| **D** | La volatilità osservata della persona, moltiplicata per la quota permanente media della letteratura | **Scelto** (proprietario, 30/11/2026) |
| E | Solo l'osservata, nessuna indicazione | Scartato: chiude la voce senza dare nulla da usare |

**La prova che ha ritirato C.** Il revisore ha simulato lo stimatore della prima stesura, e il progettista l'ha ripetuta con altri due metodi: persone con parte permanente vera del 3,1% e osservata vera del 6,7%, migliaia di ripetizioni, P10-P90 della stima.

| Anni validi | Stima a più anni di distanza, crescita tolta con una retta | Massima verosimiglianza | Osservata × 0,45 |
|---|---|---|---|
| 14 | 0–2,6%, nulla nel 50% dei casi | 0–4,3%, nulla nel 32% | 2,2–3,9% |
| 20 | 0–2,5%, nulla nel 44% | 0–4,2%, nulla nel 20% | 2,3–3,7% |
| 30 | 0–3,4%, nulla nel 25% | 0,5–4,1%, nulla nell'8% | 2,5–3,6% |

Trent'anni sono il massimo che l'estratto può dare, e la parte permanente di una persona resta indistinguibile da zero. Carroll e Samwick lo scrivono: la stima di una singola famiglia ha un errore «enorme», e usano le medie di gruppo. D fa lo stesso: prende dall'estratto ciò che l'estratto misura bene (la scala delle variazioni) e dalla letteratura ciò che non può misurare (quanta parte resta).

Il limite di D, accettato: chi ha una ripartizione diversa dalla media non la vede. Con un 5% permanente vero e poca parte transitoria l'indicazione resta intorno al 3%.

### 4.2 Secondo reddito (2.2)

| | Cosa fa | Esito |
|---|---|---|
| **A** | `capitale-umano.py` lavora su una lista di una o due persone; `persona` è una lista di uno | **Scelto**: un solo percorso di calcolo, e i test di oggi fissano che con una persona non cambia nulla |
| B | Due giri della lente, uno per persona, poi la somma | Scartato: la proiezione ha bisogno dello stesso shock di borsa e dello stesso portafoglio per entrambi, non si ricompone da due giri |
| C | Uno script a parte per il nucleo | Scartato: raddoppia 700 righe che poi vanno corrette in due posti |

### 4.3 Cruscotto

| | Cosa fa | Esito |
|---|---|---|
| **A** | Forma del bundle invariata: più righe nel bilancio, stessi campi nella proiezione; entra solo il numero di persone | **Scelto** (proprietario, 30/11/2026): non riapre la versione anonimizzata appena rilasciata |
| B | Riquadri per persona | Scartato per ora: riapre bundle, confronto e classificazione dei campi anonimi |

## 5. Voce 2.1: volatilità personale dall'estratto INPS

Tutto in `skills/it-pianificazione/assets/importa-previdenza.py`. La lente non cambia: l'utente che vuole usare l'indicazione la scrive in `persona.override.sigma_h` (o nella persona giusta di `persone`).

### 5.1 Gli anni che contano

Lo script ha già, per anno, la retribuzione imponibile e le settimane utili. Un anno è **valido** per la stima se:

1. ha almeno 52 settimane utili (lo stesso criterio di `anni_completi`) e una retribuzione positiva;
2. è precedente all'anno corrente (`ANNO_CORRENTE`);
3. ha il suo indice dei prezzi nella tabella (§5.2);
4. la retribuzione non è al massimale contributivo dell'anno (§5.3);
5. la retribuzione reale non è sotto il 20% della mediana degli anni che passano i primi quattro controlli. Carroll e Samwick tolgono allo stesso modo i redditi sotto il 20% della media, perché poche osservazioni estreme decidono da sole la stima; qui la mediana, che un anno anomalo non sposta.

6. nell'anno non c'è una riga di disoccupazione indennizzata (NASpI, ASpI, mobilità, DIS-COLL), riconosciuta dal testo del tipo di contribuzione. La regola viene dalla revisione finale: la NASpI accredita settimane figurative, quindi l'anno arriva a 52 settimane e il controllo 1 non lo ferma. È un'euristica sul testo della riga, dichiarata come tale.

Gli anni scartati si contano e si stampano per motivo (parziali, con disoccupazione, prima del 1996, senza indice, al massimale, anomali). Un anno con un periodo senza lavoro resta fuori, scoperto o indennizzato che sia: è coerente con il modello, dove la perdita del lavoro è un parametro a parte (`p_u`) e non deve entrare due volte.

Se la variazione annua più ampia supera il 50%, il report la segnala con i suoi due anni: una riga doppia o un arretrato gonfiano l'indicazione, e la regola 5 ferma solo gli anni anormalmente bassi.

### 5.2 Serie dei prezzi

Le retribuzioni si portano in termini reali con l'indice **FOI senza tabacchi** (prezzi al consumo per le famiglie di operai e impiegati): è l'indice delle rivalutazioni di legge e quello con cui si rivaluta il massimale (§5.3).

La tabella `VARIAZIONE_PREZZI` sta nello script: la variazione percentuale della media annua, un valore per anno dal 1996 (`INIZIO_CONTRIBUTIVO`), con fonte, data di lettura e marcatore `Verificato:`, come `TASSI_CAPITALIZZAZIONE`. I valori letti il 30/11/2026 sono nell'appendice A. Gli anni prima del 1996 restano fuori dalla stima e lo script lo dice.

- **Perché le variazioni e non i coefficienti di rivalutazione.** I coefficienti ISTAT cambiano tutti ogni gennaio, quando cambia l'anno di riferimento; le variazioni non si rivedono e se ne aggiunge una l'anno. Sono arrotondate a un decimale: su una differenza a dieci anni l'errore accumulato sta sotto lo 0,2%, contro variazioni reali di parecchi punti.
- **Quando esce.** La media dell'anno X esce a metà gennaio di X+1, con il dato definitivo di dicembre (per il 2025: comunicato del 16/01/2026, +1,4%). Finché la tabella non è aggiornata l'ultimo anno resta fuori dalla stima, con un avviso sul modello di quello dei tassi di capitalizzazione. Una riga nuova nel calendario del README.

### 5.3 Massimale

Per chi non ha contributi prima del 1996 l'imponibile si ferma al massimale (L. 335/1995 art. 2 c. 18): in quegli anni la variazione vera non si vede. Un anno con retribuzione pari o superiore al 99,5% del massimale di quell'anno non è valido. Chi ha contributi prima del 1996 non ha massimale e non perde anni per questo motivo.

**Non serve una seconda tabella.** La legge fissa il massimale del 1996 in 132 milioni di lire (68.172,31 euro) e lo rivaluta ogni anno con lo stesso indice FOI; negli anni dopo una variazione negativa resta fermo. Lo script lo ricava:

```
massimale(1996) = 132.000.000 / 1936,27
massimale(X)    = massimale(X−1) × (1 + max(variazione_prezzi(X−1), 0))
```

Controllato il 30/11/2026 su tutti i trent'anni contro i valori delle circolari INPS (appendice B): lo scarto massimo è lo 0,0013%, e il 2026 ricavato è 122.294,42 contro 122.295,40. La soglia del 99,5% assorbe lo scarto. I due script che hanno già il valore dell'anno (`proiezione-inps.py`, `netto-pensione.py`) non cambiano; un test lega il valore ricavato alla loro costante e ad alcuni valori delle circolari (§7).

### 5.4 La stima

Sia `y_t = ln(retribuzione_t / prezzi_t)` per gli anni validi, con `prezzi_t` il livello ricavato concatenando le variazioni del §5.2.

**Volatilità osservata.** Deviazione standard campionaria (divisore `m − 1`) delle differenze `y_{t+1} − y_t` sulle `m` coppie di anni validi consecutivi. La media delle differenze, cioè la crescita, esce da sé. Servono almeno 8 coppie (`MIN_COPPIE = 8`); sotto, la volatilità **non è stimabile**, lo script lo dice e non dà indicazioni.

**Indicazione per `sigma_h`.** Con uno shock permanente di varianza `σ_p²` e uno transitorio di varianza `σ_e²`, la variazione annua ha varianza `σ_p² + 2·σ_e²` (Carroll e Samwick 1997, sezione III, con `d = 1`). La quota permanente di quella varianza si prende dalla letteratura:

```
QUOTA_PERMANENTE = 0,20
sigma_h_indicata = volatilità osservata × √QUOTA_PERMANENTE        (× 0,447)
```

`QUOTA_PERMANENTE` è una costante di scenario, sovrascrivibile con `--set`, con fonte e marcatore. Viene dalla tabella 1 di Carroll e Samwick, campione intero: varianza permanente 0,0217, transitoria 0,0440, quindi 0,0217 / (0,0217 + 2 × 0,0440) = 19,8%. Le fonti italiane lette danno valori tra il 14% e il 20% (appendice C, da rileggere prima di citarle): il 20% sta nella parte alta, cioè dalla parte della fascia più larga.

**Intervallo della stima.** Bootstrap parametrico: `N_SIM_STIMA = 2000` serie simulate con le due varianze che l'osservata e la quota implicano, shock normali, gli stessi anni validi della persona, seme fisso (`SEED = 42`, generatore della libreria standard); su ognuna si ripete la stima. Si riportano il 10° e il 90° percentile dell'indicazione. L'intervallo dice l'errore di campionamento dell'osservata, **non** l'incertezza sulla quota: il report lo scrive.

### 5.5 Output

Una sezione nuova nel report, dopo il montante (numeri d'esempio):

```
VOLATILITÀ DEL REDDITO (indicazione, da 13 variazioni annue reali)
  Variazioni annue osservate:   6,2%
  Indicazione per sigma_h:      2,8%   tra 2,0% e 3,6% (P10-P90 della stima)
  Anni esclusi: 2 parziali, 1 al massimale
  ⚠ L'indicazione è la parte delle variazioni che resta: si assume che sia il 20% della loro
    varianza, la media misurata sulle famiglie (Carroll e Samwick 1997), non la tua. L'intervallo
    non conta questa ipotesi.
  ⚠ La lente del capitale umano usa il valore del profilo. Per usare questa, scrivila in
    persona.override.sigma_h. Muove solo la fascia della proiezione.
```

Tra i «parametri pronti», solo se la volatilità è stimabile: `per capitale-umano.py: override.sigma_h = 0.028`.

Nel JSON, sempre presenti (a `null` se non stimabili): `sigma_h_osservata`, `sigma_h_indicata`, `sigma_h_p10`, `sigma_h_p90`, `sigma_h_coppie`, e `quota_permanente` con il valore usato. Nessuno script a valle le legge da solo. Il cruscotto continua a riconoscere e saltare questo JSON.

Con `--anonimo` la sezione si stampa come le altre: non porta nomi né date.

### 5.6 Cosa la stima non vede

Da scrivere nella docstring («onestà metodologica») e nella reference:

- **La ripartizione è quella media.** Quanta parte delle variazioni resta e quanta rientra non si ricava da un solo estratto (§4.1): chi ha un reddito con pochi premi e scatti che restano ha una parte permanente più alta dell'indicazione, chi ha molti premi più bassa.
- **Lordo, non netto.** L'estratto dà l'imponibile lordo; la lente lavora sul netto. Con l'imposta progressiva il netto varia un po' meno del lordo: l'indicazione è leggermente per eccesso.
- **Part-time.** Il passaggio a part-time con 52 settimane utili è una variazione vera del reddito ed entra nella stima.
- **Cambi di lavoro.** Due datori nello stesso anno si sommano. Un cambio con un periodo scoperto rende l'anno parziale: esce dalla stima insieme alle due variazioni che lo toccano.
- **Contribuzione figurativa** (malattia, maternità, cassa integrazione): entra con la retribuzione che l'estratto riporta, salvo l'anno anomalo del §5.1.
- **Passato, non futuro.** Chi ha cambiato lavoro o settore ha una storia che non descrive il reddito che lo aspetta.

## 6. Voce 2.2: secondo reddito del nucleo

### 6.1 Input

`persona` resta com'è. In alternativa `persone`, lista di una o due:

```json
{
  "persone": [
    {"profilo": "privato_ciclico", "settore": "Information Technology", "eta": 35, "eta_pensione": 67,
     "netto_annuo": 32000, "crescita_reale": 0.01, "tfr_annuo": 3000, "contributo_datore_fp": 0,
     "pensione": {"netta_annua": 18000, "eta_fine": 90},
     "fondo_pensione": {"valore": 15000, "quota_azionaria": 0.6},
     "tfr_maturato_azienda": 8000},
    {"profilo": "pubblico", "eta": 38, "eta_pensione": 67, "netto_annuo": 24000, "tfr_annuo": 2200,
     "pensione": {"netta_annua": 17000},
     "fondo_pensione": {"valore": 6000, "quota_azionaria": 0.3},
     "tfr_maturato_azienda": 0}
  ],
  "nucleo": {"correlazione_redditi": null},
  "posizioni": [], "liquidita": 10000, "risparmio_annuo": 12000,
  "esposizione_totale_desiderata": null, "altri_attivi": 0
}
```

- Ogni persona ha le chiavi di `persona` di oggi e in più, **dentro di sé**, `pensione`, `fondo_pensione` e `tfr_maturato_azienda`. Del nucleo restano `posizioni`, `liquidita`, `risparmio_annuo`, `esposizione_totale_desiderata`, `altri_attivi`.
- Errori (rc 1): `persona` e `persone` insieme; `persone` vuota o con più di due elementi; con `persone`, le chiavi `pensione`, `fondo_pensione` o `tfr_maturato_azienda` al primo livello; con `persone`, `ETA_PENSIONE` o `PENSIONE_NETTA` arrivati da `--from` o da `--set` (il messaggio dice di scriverli in ciascuna persona: da fuori non si capisce di chi sono). `--set ETA_FINE` vale per tutti; `--from` del glide path resta, perché il portafoglio è del nucleo.
- `nucleo.correlazione_redditi`: §6.4. Ammessa solo con due persone.
- I controlli di oggi (età, quote, negativi, chiavi sconosciute) valgono per ciascuna persona, con il messaggio che dice quale («persone[1].eta»).
- Un file d'esempio nuovo, `esempio-capitale-umano-nucleo.json`, con due persone di fantasia. Senza `--dati` lo script gira ancora sull'esempio di una persona.

### 6.2 Bilancio ed esposizione (diagnosi 1 e 2)

Per ogni persona `i`, con il suo profilo: `HC_i`, `s_i`, `PP_i` come oggi. Poi:

```
F     = posizioni + liquidità + Σ fondo_i + Σ tfr_i
F_az  = posizioni azionarie + Σ fondo_i × quota_i
W     = F + Σ HC_i + Σ PP_i
esposizione_totale = (F_az + Σ s_i × HC_i) / W
```

Con due persone la tabella ha le righe di oggi, con quelle personali ripetute una dopo l'altra e l'etichetta tra parentesi: «Fondo pensione (persona 1)», «Capitale umano, parte azionaria (persona 2)». Con una persona, nomi e ordine di oggi. La riga di equivalenza usa gli aggregati del nucleo, senza altre modifiche.

L'intestazione del report con due persone dice profilo, età, età di pensione e netto di ciascuna.

### 6.3 Proiezione (diagnosi 3)

- **Asse.** Anni da oggi. Ogni riga porta `eta` (della persona 1, come oggi) e, con due persone, `eta_2`.
- **Orizzonte.** Fino a cinque anni dopo la pensione più lontana, e non oltre l'età finale meno uno dell'ultima persona che ci arriva: `t_max = min( max_i(max(ep_i, eta_i) + 5 − eta_i), max_i(eta_fine_i − 1 − eta_i) )`. Chi ha già passato la sua età finale resta nel nucleo con capitale umano e pensione a zero. Con una persona è la formula di oggi.
- **Contenitori.** Il portafoglio è uno; fondo pensione e TFR sono uno per persona, ciascuno con la sua quota e i suoi flussi finché quella persona lavora. Le righe riportano le somme negli stessi campi di oggi (`fondo`, `tfr`, `az_fondo`, `HC`, `PP`).
- **Risparmio.** `risparmio_annuo` è del nucleo ed entra nel portafoglio in proporzione ai redditi da lavoro ancora in corso: `risparmio × Σ_{chi lavora} h_i(t) / Σ_i h_i(0)`. Quando uno dei due va in pensione il risparmio scende della sua parte. Con una persona è il calcolo di oggi.
- **Sorpasso.** Quando `F` supera `Σ HC_i`; `eta_sorpasso` resta l'età della persona 1, e il report scrive anche quella della persona 2.

### 6.4 Monte Carlo e correlazione tra i redditi

Lo shock di reddito di ciascuno è quello di oggi: `z_i = ρ_i·z_S + √(1−ρ_i²)·e_i`. Le due parti proprie `e_1`, `e_2` hanno correlazione `c`.

- **Default** (`correlazione_redditi` assente o `null`): `c = 0`. I due redditi si muovono insieme solo attraverso la borsa, con correlazione `ρ_1·ρ_2`.
- **Con il parametro**: `correlazione_redditi` è la correlazione complessiva tra i due shock, tra −1 e 1. Lo script ricava `c = (corr − ρ_1ρ_2) / √((1−ρ_1²)(1−ρ_2²))`; se esce da [−1, 1] è un errore che dice l'intervallo ammesso con quei due profili. La reference dà l'indicazione d'uso: stesso datore o stessa impresa di famiglia, un valore alto; è un giudizio, e muove solo la fascia.
- **Numeri casuali.** La persona 1 usa il generatore e l'ordine di estrazione di oggi. La parte propria della persona 2 viene da un secondo generatore (`SEED + 1`): così aggiungere una persona non sposta le estrazioni della prima, e un nucleo la cui seconda persona non ha reddito, pensione né fondo dà gli stessi numeri della persona sola, fascia compresa.

### 6.5 Sovrapposizione settoriale (diagnosi 4)

Una riga per ogni **settore distinto** del nucleo. Per il settore `X`:

```
esposizione_comb(X) = (A × quota_X + Σ_{i nel settore X} HC_az_i) / (A + Σ_i HC_az_i)
```

`A` è la grandezza che la diagnosi usa già oggi: il valore delle posizioni azionarie che hanno una composizione, senza il fondo pensione (non è l'`F_az` del §6.2). Con una persona la formula dà il numero di oggi.

Due persone nello stesso settore sommano il loro capitale umano azionario sulla stessa riga. Chi non ha un settore (né `settore` né quello di default del profilo) non ha una riga, e una nota lo dice; il suo capitale umano azionario resta nel denominatore, perché è ricchezza del nucleo che sta fuori da quel settore. Se nessuno ha un settore, con `--composizione`, è l'errore di oggi.

### 6.6 Sensibilità (diagnosi 5)

- I parametri personali (`s`, `ν`, `g`, `p_u`) si variano una persona alla volta; `r_f` è comune. Ogni riga porta `persona` (1, 2 o `null`).
- **«Il reddito si ferma»**, solo con due persone, una riga per ciascuna: netto, TFR e contributo del datore di quella persona a zero da oggi, quindi il suo capitale umano a zero; il resto fermo. La riga mostra capitale umano ed esposizione totale del nucleo e la differenza dal caso base. La pensione di chi si ferma resta quella dichiarata: nella realtà sarebbe più bassa, e il report lo scrive.
- Con una persona le nove righe di oggi, identiche.
- Ordinamento di oggi, per ampiezza dell'effetto, con le varianti dello stesso parametro e della stessa persona vicine.

### 6.7 JSON di uscita

Le chiavi di oggi restano, con i valori del nucleo. In più:

- `n_persone`;
- `persone`: una voce per persona con `persona` (1 o 2), `HC`, `HC_az`, `s`, `PP`, `fondo`, `tfr`, `profilo_usato`;
- `settori`: la lista della diagnosi 4 (vuota senza `--composizione`);
- nelle righe di `proiezione`, `eta_2` con due persone; in `sensibilita`, `persona`.

Per compatibilità: `profilo_usato` al primo livello è quello della persona 1; `bilancio.s` è la media pesata (`HC_az / HC`), o quella della persona con una sola; `settore` è la riga di `settori` con il rapporto più alto rispetto al mercato mondiale, quella che decide l'avviso. Con `persona` le chiavi nuove ci sono (`n_persone: 1`, liste di un elemento) e tutte le altre hanno i valori di oggi.

### 6.8 Cruscotto e `it-revisione`

- `genera-cruscotto.py` porta nel bundle `capitale_umano.n_persone` (1 se il JSON non lo ha: i JSON e gli archivi della 0.13.0 restano leggibili), classificato tra i campi non in euro. Con `confronto.nucleo_cambiato` qui sotto sono i soli due campi nuovi; la versione del bundle resta 2.
- **Pagina.** Con due persone: una nota sotto il titolo della sezione («Nucleo di due redditi; l'asse è l'età della persona 1») e le etichette dei due grafici per età che lo dicono. Il bilancio ha più barre, senza altre modifiche. La versione anonimizzata non cambia: le etichette delle voci sono vocabolario del plugin.
- **Confronto.** Se `n_persone` è diverso tra la revisione precedente e quella di oggi, le voci della sezione capitale umano **non entrano** in `confronto.voci`, e `confronto` porta un campo nuovo, `nucleo_cambiato` (vero o falso), sul modello di `versioni_diverse`: la pagina, normale e anonimizzata, scrive sotto la tabella che il capitale umano non si confronta perché è cambiato il numero dei redditi. È la regola che il confronto ha già («solo le grandezze confrontabili»), e non tocca il ricalcolo delle differenze nella versione anonimizzata, che da `prima` e `ora` rifarebbe un numero. Un test lega la regola a tutte le voci della sezione, anche a quelle aggiunte in futuro. Con un archivio della 0.13.0 il campo manca e vale falso.
- **`it-revisione`**: la riga del capitale umano nella tabella del contratto e il passo che la usa dicono che i valori sono del nucleo quando `n_persone` è 2.
- `look-through-portafoglio.py` legge le `posizioni` dal `--dati` del capitale umano: restano al primo livello, e un test lo fissa con il file del nucleo.

## 7. Test

Prima del codice, nel runner unico (`tests/run_tests.py`), con il conteggio del README aggiornato.

**2.1**

- Una fixture sintetica nuova (estratto INPS con una ventina di anni, costruita a mano) con osservata, indicazione e intervallo fissati, e l'osservata ricalcolata a mano nel test.
- Recupero: su una serie lunga generata con quota permanente del 20% l'indicazione cade vicino alla parte permanente vera (tolleranza dichiarata). Su una generata con una quota diversa l'indicazione è l'osservata per 0,447 e **non** la parte vera: il test fissa il limite dichiarato.
- `--set QUOTA_PERMANENTE` cambia l'indicazione e non l'osservata; valori fuori da (0, 1] sono un errore.
- Anni scartati: parziale, al massimale (e non scartato per chi ha contributi prima del 1996), senza indice, anno corrente, anomalo (sotto il 20% della mediana); un anno scartato in mezzo toglie due coppie.
- Non stimabile: meno di 8 coppie. JSON con i `null`, nessuna riga tra i parametri pronti.
- Tabella dei prezzi senza buchi dal 1996. Massimale ricavato: uguale, entro 2 euro, alla costante `MASSIMALE_CONTRIBUTIVO` di `proiezione-inps.py` e `netto-pensione.py` per l'anno dopo l'ultimo della tabella, e ai valori delle circolari di tre anni (2010, 2017 dopo due variazioni negative, 2023). Le due costanti e la tabella si aggiornano insieme a inizio anno: se una resta indietro il test lo dice.
- I due file di estratto esistenti danno il report di oggi più la sezione nuova «non stimabile».

**2.2**

- `persone` con una persona dà lo stesso JSON di `persona` con gli stessi dati.
- Seconda persona senza reddito, pensione, fondo e TFR: stessi numeri della persona sola, fascia P10-P90 compresa.
- Scambiare le due persone non cambia bilancio ed esposizione.
- Un nucleo d'esempio con i numeri del bilancio, dell'esposizione e di due righe della proiezione ricalcolati a mano e fissati.
- Orizzonte e risparmio quando le due pensioni sono in anni diversi.
- Correlazione: fascia più larga con due redditi uguali e correlazione 1 che con il default; valore fuori dall'intervallo ammesso; parametro con una sola persona.
- Sovrapposizione: stesso settore (una riga, capitali sommati), settori diversi (due righe), una persona senza settore.
- Sensibilità: righe per persona; «il reddito si ferma» uguale al bilancio ricalcolato con quel reddito a zero; assente con una persona.
- Errori del §6.1, uno per uno. Il test di oggi che pretende il rifiuto di `persone` cambia di conseguenza.
- Cruscotto: `n_persone` nel bundle e classificato; JSON senza `n_persone` letto come 1; confronto con `n_persone` diverso; pagina con due persone nel browser (Playwright), normale e anonimizzata.

Mutazioni minime da provare: il secondo generatore tolto, la proporzione del risparmio, la radice sulla quota permanente, il divisore della deviazione standard, le coppie non consecutive contate come consecutive, la soglia del massimale, il `max(…, 0)` nella rivalutazione del massimale.

## 8. Documentazione e file trasversali

- `references/capitale-umano.md`: lo schema con `persone`, un paragrafo sul nucleo, la correlazione tra i redditi, la sezione sulla volatilità personale (cos'è, l'ipotesi sulla quota permanente, quando usarla, che muove solo la fascia), i limiti aggiornati (cade «un solo reddito»), la bibliografia con Carroll e Samwick.
- `it-pianificazione-obiettivi/SKILL.md` Step 8 e l'elenco dei file; `commands/capitale-umano.md`; `it-pianificazione/SKILL.md` e la reference previdenziale dove parlano dell'importatore; `it-revisione/SKILL.md` (§6.8).
- README: tabella strumenti ↔ test, conteggio, tabella della freshness rigenerata, calendario (variazione media annua del FOI a metà gennaio, in `importa-previdenza.py`).
- `CHANGELOG.md` «Non rilasciato», con gli output cambiati: nessuno per `persona`; la sezione nuova nel report dell'importatore; le chiavi aggiunte ai due JSON.
- `ROADMAP.md` (ondata 2 spuntata, i due sviluppi di T15 chiusi) e `HANDOFF.md`.
- Versioni delle skill: it-pianificazione 0.15, it-pianificazione-obiettivi 0.26, it-revisione 0.11.

## 9. Processo

- Due piani in `docs/sviluppo/piani/`: prima la volatilità (2.1), poi il nucleo (2.2: lente, poi cruscotto e `it-revisione`, poi documentazione). Sono indipendenti; l'ordine mette prima il più piccolo.
- Implementazione in TDD sul branch di sessione, revisione avversariale per tema con l'esito in `docs/sviluppo/revisioni/`, pull request su `develop` quando il proprietario la chiede.
- Rilascio nella 0.14.0, con la sola ondata 2 (decisione del proprietario, 30/11/2026).

## 10. Cosa resta al proprietario

- Approvare questa spec e controllare le scelte del §13.
- Provare la 2.1 sul proprio estratto: nel repository non entrano dati reali, quindi la prova su un file vero è solo sua.
- La pull request, quando la vuole.

## 11. Cosa resta al costruttore

Nomi delle funzioni interne e testo esatto dei messaggi; l'impaginazione della sezione nuova del report e delle righe per persona; i valori del file d'esempio del nucleo e della fixture sintetica; i test oltre il minimo del §7; la divisione in commit. Ogni scelta che cambia un'interfaccia descritta qui si annota nel piano.

## 12. Limiti dichiarati

- L'indicazione sulla volatilità prende dalla persona la scala delle variazioni e dalla letteratura la parte che resta: non è una misura personale della parte permanente, e descrive il passato (§5.6).
- Il nucleo è un patrimonio solo: la lente non guarda il regime patrimoniale dei coniugi né di chi sono le posizioni.
- La correlazione tra i due redditi è un giudizio dell'utente e muove solo la fascia.
- «Il reddito si ferma» lascia ferma la pensione di chi si ferma e non conta la NASpI.
- Morte e invalidità non ci sono: sono dell'ondata 4.1.
- Nel cruscotto l'asse è l'età della persona 1 e la sovrapposizione mostra un solo settore, quello più sovrappesato; il report dello script li ha tutti.
- Due redditi al massimo.

## 13. Scelte del progettista, da controllare

Il proprietario ha deciso: la somma con la riga «il reddito si ferma» (non una sesta diagnosi), l'approccio D per la volatilità (osservata per la quota di letteratura), la forma del bundle invariata. Il resto è del progettista.

| # | Scelta | Dove |
|---|---|---|
| 1 | L'indicazione si usa scrivendola in `override.sigma_h`: nessun meccanismo nuovo nella lente, nessun `--from` | §5 |
| 2 | Anni validi: 52 settimane, prima dell'anno corrente, con indice, non al massimale, non sotto il 20% della mediana; i periodi senza lavoro restano fuori perché sono già in `p_u` | §5.1 |
| 2b | Prezzi: FOI senza tabacchi, come variazioni annue arrotondate e non come coefficienti | §5.2 |
| 3 | Quota permanente al 20%, dalla tabella 1 di Carroll e Samwick (campione intero), sovrascrivibile; almeno 8 coppie di anni consecutivi | §5.4 |
| 4 | Intervallo con bootstrap parametrico a seme fisso, che non conta l'incertezza sulla quota | §5.4 |
| 5 | Massimale ricavato dal valore di legge del 1996 e dalle variazioni dei prezzi, senza una tabella sua; legato da un test alle costanti degli altri due script | §5.3 |
| 6 | Con `persone`, pensione, fondo e TFR dentro ciascuna persona; `--from` e `--set` di età di pensione e pensione netta rifiutati | §6.1 |
| 7 | Risparmio del nucleo in proporzione ai redditi da lavoro ancora in corso | §6.3 |
| 8 | Correlazione tra i redditi: di default solo attraverso la borsa; il parametro è la correlazione complessiva | §6.4 |
| 9 | Secondo generatore di numeri casuali per la persona 2 | §6.4 |
| 10 | Sovrapposizione per settore distinto; nel JSON `settore` è quello più sovrappesato | §6.5, §6.7 |
| 11 | «Il reddito si ferma» solo con due persone, con la pensione ferma | §6.6 |
| 12 | Chiavi nuove nel JSON anche con `persona` (`n_persone`, `persone`, `settori`) | §6.7 |
| 13 | Quando cambia il numero di persone le voci del capitale umano escono dal confronto e la pagina lo dice (`nucleo_cambiato`), invece di restare con «n/d» | §6.8 |
| 14 | Sovrapposizione: stessa base di oggi (posizioni azionarie con composizione); chi non ha settore resta nel denominatore | §6.5 |

## 14. Dopo la revisione finale dell'implementazione (30/11/2026)

La revisione dell'intero branch non ha trovato numeri sbagliati. Ha portato queste modifiche rispetto al testo approvato:

- anni con disoccupazione indennizzata fuori dalla stima, etichetta propria per gli anni prima del 1996, avviso sulla variazione più ampia (§5.1);
- intervallo della stima fissato dai test con i suoi valori; controllo di `MIN_COPPIE` e `N_SIM_STIMA`;
- un blocco del JSON scritto come numero o lista dà un errore chiaro, non un traceback; con due persone, chi ha passato la sua età finale si legge «—» nella colonna dell'età;
- il cruscotto riconosce il JSON dell'importatore anche senza il CSV del fondo.

## Appendice A. Variazione media annua del FOI senza tabacchi

Letta il 30/11/2026 dalla tavola ISTAT «FOI(nt) 3.3» del servizio Rivaluta (`rivaluta.istat.it`, tavole, media annua). In percento.

| Anno | % | Anno | % | Anno | % |
|---|---|---|---|---|---|
| 1996 | 3,9 | 2006 | 2,0 | 2016 | −0,1 |
| 1997 | 1,7 | 2007 | 1,7 | 2017 | 1,1 |
| 1998 | 1,8 | 2008 | 3,2 | 2018 | 1,1 |
| 1999 | 1,6 | 2009 | 0,7 | 2019 | 0,5 |
| 2000 | 2,6 | 2010 | 1,6 | 2020 | −0,3 |
| 2001 | 2,7 | 2011 | 2,7 | 2021 | 1,9 |
| 2002 | 2,4 | 2012 | 3,0 | 2022 | 8,1 |
| 2003 | 2,5 | 2013 | 1,1 | 2023 | 5,4 |
| 2004 | 2,0 | 2014 | 0,2 | 2024 | 0,8 |
| 2005 | 1,7 | 2015 | −0,1 | 2025 | 1,4 |

Chi implementa rilegge la tavola prima di scrivere il marcatore `Verificato:`.

## Appendice B. Massimale contributivo, valori delle circolari INPS

Servono solo ai test (§7) e al controllo del §5.3; lo script non li contiene. Dal 1997 vengono dalla tabella della circolare annuale INPS sui contributi volontari (circ. 12/2017 per il 1997-2017, letta sul sito INPS; circ. 27/2026 per il 1997-2026 e circ. 6/2026 per il 2026, lette in copia). Il 1996 è il valore della L. 335/1995 art. 2 c. 18. Dal 2002 in euro; prima, lire convertite a 1936,27.

| Anno | Euro | Anno | Euro | Anno | Euro |
|---|---|---|---|---|---|
| 1996 | 68.172,31 | 2007 | 87.187 | 2018 | 101.427 |
| 1997 | 70.831,03 | 2008 | 88.669 | 2019 | 102.543 |
| 1998 | 72.035,41 | 2009 | 91.507 | 2020 | 103.055 |
| 1999 | 73.332,23 | 2010 | 92.147 | 2021 | 103.055 |
| 2000 | 74.505,62 | 2011 | 93.622 | 2022 | 105.014 |
| 2001 | 76.442,85 | 2012 | 96.149 | 2023 | 113.520 |
| 2002 | 78.507 | 2013 | 99.034 | 2024 | 119.650 |
| 2003 | 80.391 | 2014 | 100.123 | 2025 | 120.607 |
| 2004 | 82.401 | 2015 | 100.324 | 2026 | 122.295 |
| 2005 | 84.049 | 2016 | 100.324 | | |
| 2006 | 85.478 | 2017 | 100.324 | | |

I valori del 2021-2025 sono stati letti solo in copia: i tre che entrano nei test (2010, 2017, 2023) si rileggono sul sito INPS, e se il 2023 non si trova lì si sostituisce con un anno che c'è.

## Appendice C. Fonti lette il 30/11/2026

- Carroll e Samwick, «The nature of precautionary wealth», Journal of Monetary Economics 40 (1997), copia dell'autore (`econ2.jhu.edu/people/ccarroll/nature.pdf`): modello ed equazioni della sezione III, stimatore e avvertenza sull'errore delle stime di una singola famiglia nell'appendice 2, tabella 1 (varianza permanente 0,0217 e transitoria 0,0440 sul campione intero, PSID 1981-87, reddito familiare non da capitale). Il working paper NBER è il 5193.
- ISTAT: nota sui coefficienti e le variazioni 2026 e pagina dell'archivio sugli indici per le rivalutazioni (il FOI senza tabacchi è l'indice dell'art. 81 della L. 392/1978); comunicato stampa sui prezzi di dicembre 2025, del 16/01/2026; tavola FOI(nt) 3.3 di Rivaluta.
- L. 335/1995 art. 2 c. 18 (massimale di 132 milioni di lire, rivalutato con l'indice FOI); circolari INPS dell'appendice B.
- Per l'ordine di grandezza in Italia, da riprendere nell'ondata 3 (voce 3.4) e da rileggere alla fonte prima di citarli: Hoffmann e Malacrino, Journal of Public Economics 169 (2019), su dati INPS (retribuzione settimanale: parte permanente intorno al 7%, transitoria intorno al 10%, cioè una quota permanente vicina al 20%); Jappelli e Pistaferri, JEEA (2006), sui redditi familiari dell'indagine della Banca d'Italia (varianze 0,0267 e 0,0794: quota del 14%, con l'errore di misura nella parte transitoria); Cappellari, Journal of Human Resources (2004), su dati INPS.
