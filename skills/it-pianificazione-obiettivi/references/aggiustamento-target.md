# L'aggiustamento dei target dal capitale umano

Le quote azionarie degli obiettivi vengono dalla pianificazione: orizzonte, profilo, priorità. Non guardano che lavoro fa la persona. Questa reference spiega `assets/aggiustamento-target.py`, un'**opzione** che si chiede a parte: accanto ai target del piano, che non cambiano, mostra quale quota azionaria avrebbero quest'anno gli obiettivi se compensassero lo scarto tra il capitale umano della persona e quello di un lavoro neutro, entro un tetto e con gli euro che restano scoperti.

La lente di `capitale-umano.md` resta una lente: fotografa la ricchezza totale e non tocca i target. Questo è un altro strumento, che parte dal suo risultato. Non scrive il pianificatore, l'IPS né i target che `it-rebalance` mantiene, e non è consulenza: è un calcolo su ipotesi dichiarate.

## Indice

- Lo scarto dal lavoro neutro
- Dallo scarto ai punti
- Quali obiettivi
- I due versi: gate e tetti
- L'anno del piano e la quota del portafoglio
- Sensibilità e avvisi
- I parametri e la loro natura
- Esempi svolti
- Il tetto per età
- Che cosa fare del risultato
- I dati e come lanciarlo
- Limiti
- Fonti

## Lo scarto dal lavoro neutro

```
scarto = Σ_i (s_i − s_neutro) × HC_i          in euro di oggi
```

- `HC_i` è il capitale umano della persona *i* e `s_i` la sua quota azionaria **effettiva**, come li calcola la lente: comprende gli override e la parte di reddito pagata in azioni del datore.
- `s_neutro` è la quota azionaria del profilo `privato_stabile`, letta da `assets/profili-capitale-umano.csv` (oggi 15%).
- **Scarto positivo**: il lavoro è più «azione» del neutro, verso **meno** azioni nel portafoglio. **Negativo**: è più «obbligazione», verso **più** azioni. Sotto 1 euro vale zero.

Il neutro è il caso ordinario: un dipendente con contratto collettivo in un settore poco ciclico. Chi ha questo profilo e non riceve azioni del datore legge zero, e le quote della pianificazione restano le sue. Non è il centro della scala: dei sei profili quattro stanno sopra, e uno solo, `pubblico`, sta sotto.

Il lavoro neutro ha **lo stesso valore in euro** di quello della persona e cambia solo la quota azionaria. Così si misura «quanto è azionario» senza mescolarlo con «quanto vale». In un nucleo gli scarti si sommano con il segno: un lavoro pubblico può compensarne uno ciclico.

## Dallo scarto ai punti

```
C        = Σ già accantonato degli obiettivi ammessi
punti    = |scarto| / C                                  uguali per tutti gli ammessi
punti'   = min(punti, tetto del verso)
quota'   = max(atterraggio, quota − punti')              verso meno azioni
quota'   = min(100%, quota + punti')                     verso più azioni
mosso    = Σ già accantonato × |quota' − quota|
scoperto = |scarto| − mosso
```

- `quota` è quella del calendario di `glidepath-obiettivi.py` nell'anno del piano.
- Il capitale è il **già accantonato** del pianificatore, l'unico diviso per obiettivo: le posizioni della lente non lo sono.
- I punti sono gli stessi su ogni obiettivo ammesso: gli euro si ripartiscono in proporzione al capitale.
- Se un obiettivo arriva alla quota di atterraggio o al 100%, la sua parte **non** passa agli altri: resta nello scoperto.
- Il report dice quale limite è scattato (tetto, atterraggio, 100%) e quanti euro di scarto restano scoperti.

## Quali obiettivi

| Condizione | Verso meno azioni | Verso più azioni |
|---|---|---|
| Tipo | terminante | terminante |
| Priorità | non essenziale | solo desiderabile (o discrezionale) |
| Orizzonte che resta | qualunque, non ancora scaduto | almeno 10 anni, e oltre la finestra di de-risking |
| Quota di quest'anno | sopra l'atterraggio | sopra l'atterraggio e sotto il 100% |
| Già accantonato | maggiore di zero | maggiore di zero e sotto il target di oggi; senza target questa seconda condizione non si applica |

Quando c'è uno scarto e il gate è aperto, ogni obiettivo escluso compare nel report con il motivo. I due versi hanno regole diverse per due ragioni:

- **Verso meno azioni, una soglia di orizzonte farebbe risalire le azioni vicino alla scadenza.** Un obiettivo ridotto oggi tornerebbe alla quota piena appena passa la soglia, per poi scendere di nuovo nella finestra di de-risking. Senza soglia, a punti fermi, la quota aggiustata non risale mai.
- **Verso più azioni si alza il rischio**, quindi si ammettono solo gli obiettivi per cui anche l'«OPZIONE» del Monte Carlo ha senso: non essenziali, non importanti, lontani dalla scadenza. A un obiettivo già coperto più rischio non serve.

Una priorità vuota o non riconosciuta ammette l'obiettivo solo verso meno azioni, con un avviso. Gli obiettivi permanenti restano sempre fuori, anche quando non sono il fondo di emergenza: sono riserve, senza una data a cui legare il calcolo.

## I due versi: gate e tetti

| | Verso meno azioni | Verso più azioni |
|---|---|---|
| Quando si vede | appena si lancia lo script: lanciarlo è la richiesta | solo con `--set AGGIUSTA_IN_AUMENTO=True` |
| Tetto | 20 punti, modificabile con `TETTO_RIDUZIONE` | 10 punti, fisso |
| Limite per obiettivo | mai sotto l'atterraggio | mai sopra il 100% |

L'asimmetria è voluta: ridurre è prudenziale, aumentare alza il rischio sulla base di parametri incerti. Senza l'interruttore, a chi ha un lavoro più obbligazionario del neutro il report mostra lo scarto e spiega come si chiede l'opzione, ma nessuna quota più alta, né a terminale né nel JSON. Se lo scarto va verso meno azioni l'interruttore non ha effetto, e il report lo dice.

## L'anno del piano e la quota del portafoglio

La riga 0 del calendario è sempre la quota piena del profilo, anche per un obiettivo già vicino. Per un piano in corso serve la riga giusta: `--set ANNO_PIANO=3` se è cominciato tre anni fa, con gli orizzonti originali nel pianificatore e il solo già accantonato aggiornato. Chi ogni anno accorcia gli orizzonti e sposta anche `ANNO_PIANO` conta gli anni passati due volte. Nell'anno di scadenza un obiettivo non si aggiusta ma pesa ancora nella quota del portafoglio; dall'anno dopo è concluso e ne esce.

Il report stampa anche la quota del portafoglio prima e dopo, pesata sul già accantonato di **tutti** gli obiettivi non conclusi, anche quelli esclusi dall'aggiustamento. Il calendario pesa invece sul capitale proiettato, quindi dopo l'anno 0 le due quote possono essere diverse. Per questo si guarda la **differenza in punti** della riga «Portafoglio», da riferire al target del calendario, e non il valore «dopo». Dopo l'anno 0 il report lo ricorda con i numeri, e dice se la quota «prima» coincide con il target del calendario.

Con gli ingressi dell'esempio C e `ANNO_PIANO=15` il calendario dice 42,9% e il report va dal 39,5% al 22,5%, cioè -17,0 punti. Il target del calendario diventa 25,9%. Ricopiare 22,5% toglierebbe 20,4 punti invece di 17.

L'aggiustamento vale **per l'anno in corso**. Non c'è un calendario aggiustato su più anni: il capitale umano cala ogni anno e con lui lo scarto, e un secondo calendario nello stesso formato di quello vero finirebbe facilmente nei target.

## Sensibilità e avvisi

**La sensibilità** sposta di +10 e -10 punti la quota azionaria effettiva del lavoro, una persona alla volta. Ogni riga dà scarto, verso, punti prima del tetto e punti dopo il tetto: questi due sono l'aggiustamento per obiettivo ammesso, non la quota del lavoro.

- I **punti prima del tetto** sono la colonna da leggere: con il tetto raggiunto quella dopo è sempre uguale e fa sembrare stabile un risultato che non lo è (esempio C).
- Ogni riga segue le regole del **proprio** verso. Con il gate chiuso, o con lo scarto a zero, una riga che va verso meno azioni mostra quindi i suoi punti; una che va verso più azioni senza l'interruttore mostra solo scarto e verso.
- Se una variante cambia verso o annulla lo scarto, il report lo scrive in una frase.
- La quota variata resta tra 0 e 100%: con `pubblico`, al 5%, la riga -10 punti ne sposta solo 5, e una nota lo dice.
- Chi non ha capitale umano, per esempio chi è già in pensione, non ha righe.

**Gli avvisi** riguardano gli ingressi e non dipendono dal verso:

- anno del piano 0 con un obiettivo terminante più vicino della finestra di de-risking: la sua quota è quella piena del profilo, e per un piano già in corso serve `ANNO_PIANO`, con gli orizzonti originali;
- somma dei già accantonato lontana più del 10% dal portafoglio della lente (posizioni e liquidità): dovrebbero essere gli stessi soldi. Di solito il pianificatore non è aggiornato, oppure contiene fondo pensione o TFR. I punti valgono per il capitale scritto nel pianificatore: su un portafoglio più grande spostano più euro di quelli indicati, e possono superare lo scarto (in tutti e due i versi; verso più azioni vuol dire più rischio). Se il pianificatore non è aggiornato, prima si corregge il già accantonato e si rilancia, da `glidepath-obiettivi.py`;
- priorità vuota o non riconosciuta.

## I parametri e la loro natura

| Parametro | Valore | Con `--set` | Natura |
|---|---|---|---|
| `ANNO_PIANO` | 0 | sì, intero entro il calendario | dato: lo dichiara chi usa lo script |
| `TETTO_RIDUZIONE` | 20 punti | sì, tra 0 e 1 (`0.20` = 20 punti) | giudizio: i profili centrali del pianificatore distano 25 punti (40%, 65%, 90%); oltre un gradino non è più un aggiustamento, è un altro profilo |
| `AGGIUSTA_IN_AUMENTO` | `False` | sì, solo `True` o `False` | scelta di chi usa lo script |
| `_TETTO_AUMENTO` | 10 punti | no | giudizio: la metà del precedente, l'asimmetria messa in numeri |
| `_ORIZZONTE_MINIMO` | 10 anni | no | giudizio |
| `_PROFILO_NEUTRO` | `privato_stabile`, 15% | no | convenzione; la quota è un giudizio del CSV dei profili |
| tolleranza | 1 euro | no | convenzione di calcolo |
| variazione della sensibilità | 10 punti | no | convenzione, la stessa della lente |
| `HC` e `s` | dalla lente | no | vedi `capitale-umano.md`: il modello è di letteratura, la quota per profilo è per lo più un giudizio |

**Dalla letteratura viene il principio**: un capitale umano più «azionario» si compensa con meno azioni nel portafoglio, e viceversa. Il lavoro neutro, i due tetti e le regole di ammissione sono scelte del progetto. Le tre costanti che `--set` accetta sono le prime della tabella; le altre sono fisse, perché un gate stretto che si allarga da riga di comando non è stretto.

## Esempi svolti

Importi e persone di fantasia. Gli esempi A e B usano lo stesso piano e lo stesso patrimonio: `esempio-capitale-umano.json` con 58 anni, senza `settore`, `override` vuoto, €150.000 in azioni, €100.000 in obbligazioni e €25.000 di liquidità; cambia solo il profilo di lavoro. Il pianificatore ha questi obiettivi:

| Obiettivo | Target | Orizzonte | Profilo | Già accantonato | Priorità, tipo |
|---|---|---|---|---|---|
| Fondo di emergenza | €15.000 | 1 anno | Preservazione | €15.000 | essenziale, permanente |
| Auto | €20.000 | 4 anni | Conservativo | €10.000 | importante, terminante |
| Integrazione della pensione | €300.000 | 12 anni | Crescita | €200.000 | desiderabile, terminante |
| Aiuto ai figli | €60.000 | 10 anni | Moderato | €50.000 | importante, terminante |

In tutti e tre esce l'avviso sull'anno 0, per l'Auto o per l'anticipo casa.

### A. Verso meno azioni, sotto il tetto

Profilo `privato_ciclico`: capitale umano €270.163, quota azionaria 30%. Scarto: (0,30 − 0,15) × 270.163 = €40.524. Gli ammessi hanno €260.000, quindi i punti sono **15,6**, sotto il tetto di 20.

| Obiettivo | Target del piano | Con l'aggiustamento | Punti da applicare | Euro mossi |
|---|---|---|---|---|
| Fondo di emergenza | 0,0% | escluso, permanente: è una riserva, senza una scadenza | | |
| Auto | 10,0% | 0,0% | -10,0 | €1.000 |
| Integrazione della pensione | 65,0% | 49,4% | -15,6 | €31.173 |
| Aiuto ai figli | 40,0% | 24,4% | -15,6 | €7.793 |
| **Portafoglio** | 54,9% | 40,4% | -14,5 | €39.966 |

Restano scoperti €559: l'Auto parte dal 10% e si ferma alla quota di atterraggio, 0%.

| Quota azionaria del lavoro | Scarto | Punti prima del tetto | Punti dopo il tetto |
|---|---|---|---|
| caso base | €40.524 | 15,6 | 15,6 |
| +10 punti | €67.541 | 26,0 | 20,0 |
| -10 punti | €13.508 | 5,2 | 5,2 |

Dentro l'incertezza dichiarata la riduzione va da 5 a 20 punti: il numero è un ordine di grandezza.

### B. Verso più azioni

Profilo `pubblico`: capitale umano €299.206, quota azionaria 5%. Scarto: (0,05 − 0,15) × 299.206 = -€29.921.

**Senza interruttore** il report mostra lo scarto, spiega perché il verso è chiuso e come si chiede l'opzione. Nessuna quota aggiustata.

**Con `--set AGGIUSTA_IN_AUMENTO=True`** è ammessa solo l'Integrazione della pensione, con €200.000: i punti sarebbero **15,0** e il tetto li ferma a 10.

| Obiettivo | Target del piano | Con l'aggiustamento | Punti da applicare | Euro mossi |
|---|---|---|---|---|
| Fondo di emergenza | 0,0% | escluso, permanente: è una riserva, senza una scadenza | | |
| Auto | 10,0% | escluso, verso più azioni contano solo gli obiettivi desiderabili | | |
| Integrazione della pensione | 65,0% | 75,0% | +10,0 | €20.000 |
| Aiuto ai figli | 40,0% | escluso, verso più azioni contano solo gli obiettivi desiderabili | | |
| **Portafoglio** | 54,9% | 62,2% | +7,3 | €20.000 |

Restano scoperti €9.921. Con 62 anni invece di 58 il capitale umano è più piccolo e il tetto non scatta:

| Età | Capitale umano | Scarto | Punti prima del tetto | Punti dopo il tetto | Integrazione della pensione | Portafoglio | Scoperti |
|---|---|---|---|---|---|---|---|
| 58 | €299.206 | -€29.921 | 15,0 | 10,0 | 75,0% | 62,2% | €9.921 |
| 62 | €169.495 | -€16.949 | 8,5 | 8,5 | 73,5% | 61,1% | €0 |

| Quota azionaria del lavoro (58 anni) | Scarto | Punti prima del tetto | Punti dopo il tetto |
|---|---|---|---|
| caso base | -€29.921 | 15,0 | 10,0 |
| +10 punti | €0 | 0,0 | 0,0 |
| -10 punti | -€44.881 | 22,4 | 10,0 |

Nella riga -10 punti la quota del lavoro passa dal 5% a 0%, cioè si sposta solo di 5 punti.

**Con la quota a +10 punti lo scarto è zero.** Vale per ogni `pubblico` senza azioni del datore, a qualunque età: 5% più 10 punti è la quota del neutro. `pubblico` è l'unico profilo sotto il neutro, quindi il verso «più azioni» poggia quasi sempre su una differenza grande quanto l'incertezza dichiarata.

### C. Il tetto che decide

Lo sviluppatore di 35 anni del plugin, `esempio-capitale-umano.json` con `risparmio_annuo` 10.000 invece di 9.000, e il pianificatore d'esempio con €12.000 sul fondo di emergenza, €10.000 sull'anticipo casa e €68.000 sul lungo termine. (Il risparmio cambia solo perché, con un ingresso d'esempio e l'altro no, lo script si ferma; qui non muove nessun numero.)

Capitale umano €705.036, scarto €105.755: più dell'intero portafoglio, che è di €90.000. Gli ammessi hanno €78.000. I punti sarebbero **135,6**, il tetto li ferma a 20.

| Obiettivo | Target del piano | Con l'aggiustamento | Punti da applicare | Euro mossi |
|---|---|---|---|---|
| Fondo di emergenza | 0,0% | escluso, permanente: è una riserva, senza una scadenza | | |
| Anticipo casa | 40,0% | 20,0% | -20,0 | €2.000 |
| Lungo termine / libertà | 65,0% | 45,0% | -20,0 | €13.600 |
| **Portafoglio** | 53,6% | 36,2% | -17,3 | €15.600 |

Restano scoperti €90.155.

| Quota azionaria del lavoro | Scarto | Punti prima del tetto | Punti dopo il tetto |
|---|---|---|---|
| caso base | €105.755 | 135,6 | 20,0 |
| +10 punti | €176.259 | 226,0 | 20,0 |
| -10 punti | €35.252 | 45,2 | 20,0 |

L'ultima colonna è sempre 20,0 e sembra un risultato solido. Non lo è: quei 20 punti sono il tetto, cioè un giudizio del progetto, non una misura.

## Il tetto per età

Per chi è giovane il capitale umano è molto più grande del portafoglio, quindi lo scarto intero non ci sta. Sull'esempio del plugin (`esempio-capitale-umano.json`, scarto pari al 15% del capitale umano), con la proiezione della lente e supponendo che tutto il portafoglio sia su obiettivi ammessi:

| Età | Capitale umano | Scarto | Portafoglio | Punti prima del tetto |
|---|---|---|---|---|
| 35 | €705.036 | €105.755 | €90.000 | 117,5 |
| 45 | €608.099 | €91.215 | €215.224 | 42,4 |
| 50 | €527.692 | €79.154 | €292.508 | 27,1 |
| 53 | €466.289 | €69.943 | €344.283 | 20,3 |
| 55 | €419.043 | €62.856 | €381.235 | 16,5 |
| 60 | €275.481 | €41.322 | €482.838 | 8,6 |

Fino a circa 53 anni, in questo esempio, l'opzione mostra sempre la riduzione massima: la misura in euro dice il verso e quanto resta scoperto, mentre i punti li decide il tetto.

## Che cosa fare del risultato

1. **Che cosa si ricopia, se si decide di farlo.** La differenza in punti, con le altre classi riproporzionate perché la somma resti 100%. Per tutto il portafoglio sono i punti della riga «Portafoglio», applicati al target del calendario che `it-rebalance` usa; i punti di un obiettivo valgono solo per il capitale di quell'obiettivo. Nell'esempio B sono +7,3 sul portafoglio e +10,0 sulla sola Integrazione della pensione. Le percentuali «con l'aggiustamento» non si ricopiano. Se è uscito l'avviso sul già accantonato, i punti valgono solo per il capitale scritto nel pianificatore: su un portafoglio più grande spostano più euro di quelli indicati, e possono superare lo scarto; prima si aggiorna il pianificatore e si rilancia. Lo fa l'utente a mano.
2. **Mai nelle quote dei profili del pianificatore**: al lancio successivo lo script partirebbe da una quota già aggiustata e la aggiusterebbe di nuovo, senza potersene accorgere.
3. **Non si somma** alla «OPZIONE» del Monte Carlo (`monte-carlo.md`): sono due modi di spostare la stessa quota. Verso più azioni si guarda prima il Monte Carlo: se l'obiettivo è già in linea, più rischio non serve.
4. **Che cosa costa.** Meno azioni vuol dire rendimento atteso più basso: il versamento necessario sale e la probabilità di riuscita cambia. Più azioni vuol dire un caso brutto più severo. I due effetti si guardano con il Monte Carlo su una copia del pianificatore, fatta solo per la prova. Ogni vendita è un evento fiscale (`it-tax-optimization`).
5. **Si rifà a ogni revisione annuale**, rigenerando insieme i due JSON dopo avere aggiornato già accantonato, dati della persona e `ANNO_PIANO`; gli orizzonti del pianificatore restano quelli originali.

**Un ordine di grandezza del costo.** Sull'obiettivo d'esempio da €100.000 a 20 anni, senza nulla di accantonato, scendere dal 65% al 45% di azioni per tutta la durata porta il rendimento atteso dal 5,5% al 4,3% (interpolato tra i profili Moderato e Crescita) e il versamento da €384 a €425 al mese, +11%. È un limite superiore, perché l'aggiustamento si rifà ogni anno e lo scarto cala con l'età.

## I dati e come lanciarlo

```
python "${CLAUDE_SKILL_DIR}/assets/glidepath-obiettivi.py" pianificatore-obiettivi.xlsx --json glide.json
python "${CLAUDE_SKILL_DIR}/assets/capitale-umano.py" --dati capitale-umano.json --json cu.json
python "${CLAUDE_SKILL_DIR}/assets/aggiustamento-target.py" --from glide.json --from cu.json [--set ANNO_PIANO=3] [--json aggiustamento.json]
```

- I due `--from` servono entrambi, in qualunque ordine: ogni file si riconosce dalle sue chiavi. Un JSON del glide path scritto da una versione precedente, senza le priorità, va rigenerato.
- I due JSON vanno scritti **insieme**: lo script non può accorgersi che uno è vecchio.
- Con tutti e due gli ingressi d'esempio lo script calcola e lo dichiara; con uno solo si ferma, perché il risultato mescolerebbe dati veri e finti. Il pianificatore d'esempio si riconosce dal contenuto, confrontandolo con il modello del plugin: un modello compilato **dentro** la cartella del plugin risulta quindi d'esempio, e anche una sua copia. In quel caso si copia nella cartella di lavoro, si ripristina il modello reinstallando il plugin e si rilancia sulla copia.
- `--set` accetta solo `ANNO_PIANO`, `TETTO_RIDUZIONE` e `AGGIUSTA_IN_AUMENTO`; un valore fuori posto è un errore, mai un'interpretazione.
- `--json FILE` scrive il risultato oltre al report, e FILE non può essere uno dei due ingressi; `--json -` manda il solo JSON su stdout, e con `--set` l'elenco `[override] …` va su stderr: con `2>&1` si mescola al JSON. Le quote e i punti sono frazioni (0,2 = 20 punti). `aggiustamento` è `null` con il gate chiuso, con lo scarto a zero o senza obiettivi ammessi.
- Il JSON **non è un calendario**: `capitale-umano.py --from` e il cruscotto lo rifiutano.
- Sotto «SCARTO DAL LAVORO NEUTRO» il report riporta le ipotesi con cui è stata prodotta la lente, `R_F` e `NU_PENSIONE`, lette dal suo JSON, e segnala quando sono diverse dal default; nel JSON stanno in `lente` (`null` se il JSON della lente non le porta). Il capitale umano, e quindi lo scarto, dipende da queste: due aggiustamenti si confrontano solo a parità di ipotesi.
- Senza reddito da lavoro futuro, o senza obiettivi ammessi, non c'è niente da applicare: il report lo spiega e non mostra quote aggiustate.

## Limiti

- È una **regola di compensazione**, non un'ottimizzazione: niente utilità né avversione al rischio. Un euro di capitale umano «azionario» è trattato come un euro di azioni, mentre non si vende e si muove con la borsa meno di quanto la quota lasci pensare.
- La quota azionaria del capitale umano è per categoria di lavoro e per lo più un giudizio. La sensibilità lo mostra, non lo risolve.
- Il lavoro neutro è una convenzione: un altro neutro sposterebbe tutti gli scarti e per qualcuno cambierebbe il verso.
- Per gran parte della vita lavorativa decide il tetto, non lo scarto.
- Il metodo guarda il **tipo** di lavoro, non quanto capitale umano resta: con `privato_stabile` lo scarto è zero a 30 come a 64 anni. Non guarda nemmeno il settore: quella è la diagnosi 4 della lente, e ridurre le azioni in generale non toglie la concentrazione nel proprio settore.
- La pensione INPS non entra: la lente la conta tutta come obbligazione, anche per il neutro.
- Fondo pensione e TFR contano solo se sono tra i già accantonato. Quei soldi non sempre si possono spostare, e lo script non lo sa.
- I punti si calcolano sul capitale di oggi; i versamenti dell'anno non sono nel conto.
- Tra scarto positivo e negativo cambiano tetto e regole di ammissione: due situazioni vicine allo zero danno aggiustamenti piccoli, ma su obiettivi diversi.
- Verso più azioni un obiettivo che passa da 10 a 9 anni perde l'aggiustamento in un colpo solo.
- Verso più azioni lo script non conosce la probabilità di riuscita: esclude gli obiettivi già coperti, non quelli in linea.
- Dopo l'anno 0 la differenza del portafoglio è calcolata sui già accantonato veri e applicata a un target pesato sul capitale proiettato: è un'approssimazione. Per obiettivo i punti sono esatti.
- L'anno del piano lo dichiara l'utente: con quello sbagliato la quota di partenza è sbagliata, e un avviso copre solo il caso dell'anno 0.
- Una quota già aggiustata e riscritta nel pianificatore non si riconosce.
- Non dice come dividere tra obbligazioni e liquidità i punti tolti alle azioni, né quanto costa in imposte spostarli: sono temi di `it-rebalance` e `it-tax-optimization`.

## Fonti

I riferimenti completi sono nella bibliografia di `capitale-umano.md`.

- Ibbotson, Milevsky, Chen e Zhu (2007): il capitale umano come classe di attivo, con il suo rischio e la sua correlazione con i mercati. Ne viene il principio della compensazione.
- Bodie, Merton e Samuelson (1992): chi può modulare quanto e fino a quando lavorare regge più rischio.
- Benzoni, Collin-Dufresne e Goldstein (2007), Huggett e Kaplan (2016): perché la quota azionaria del capitale umano non è quasi zero per tutti, e perché è incerta.
