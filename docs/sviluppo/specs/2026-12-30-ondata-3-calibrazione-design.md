# Ondata 3, prima parte — calibrazione del capitale umano e rendimenti non USA (design)

Stato: approvata dal proprietario il 30/12/2026; letta da un revisore contro il repository (§6.3, §6.4, §7.2). **Implementata il 30/12/2026** sul branch di lavoro (piano `docs/sviluppo/piani/2026-12-30-ondata-3-calibrazione.md`); le scelte prese in esecuzione sono nel §14. È la spec della prima parte dell'ondata 3 del programma di completamento (`2026-11-14-completamento-roadmap-design.md`, §8), che ne fissa l'impianto e lascia a questa spec le serie da usare. Issue #71.

> ⚠️ Come il resto del plugin: strumento di pianificazione personale, non consulenza finanziaria, fiscale o previdenziale.

## 1. Intento

L'ondata 3 è segnata «da febbraio 2027» perché aspetta le circolari INPS. Ma solo due voci su sei dipendono da quelle circolari. Il proprietario ha deciso il 30/12/2026 di chiudere subito le altre quattro, così a febbraio restano solo i numeri delle circolari.

| Voce | In questa spec | Perché |
|---|---|---|
| 3.1 `R_F` | sì | la fonte (BCE) è già pubblicata |
| 3.2 `p_u`, `durata_anni` | sì | ISTAT ha pubblicato a ottobre 2026 |
| 3.4 `sigma_h` | sì | fonti accademiche e GRID, già pubbliche |
| 3.5 Rendimenti azionari non USA | sì | solo codice |
| 3.3 NASpI | no, seconda parte | importi 2027 dalla circolare di gennaio |
| 3.6 Parametri 2027 del calendario | no, seconda parte | legge di bilancio e circolari |

Le fonti lette il 30/12/2026 (Appendice A) hanno dato un esito diverso da quello che l'impianto si aspettava: **nessuna fonte aperta copre tutti e sei i profili**. Si ancorano a una fonte primaria `R_F`, `p_u` per tipo di contratto e `sigma_h` dei dipendenti privati. `durata_anni` e gli scarti tra profili restano giudizio. La spec non finge il contrario: dove un valore resta giudizio, il CSV lo dice e dice rispetto a quale dato è scelto.

## 2. Obiettivi, non obiettivi, anti-obiettivi

**Obiettivi**

1. Ogni valore di `R_F`, `p_u`, `durata_anni` e `sigma_h` ha una natura dichiarata e vera: «fonte primaria» con ente, tavola e anno, oppure «giudizio» con il dato a cui si appoggia.
2. La reference dice dove leggere ogni dato e come ripetere il calcolo, così la riverifica annuale è meccanica.
3. Un importatore porta nella cartella di lavoro una serie azionaria non USA della Kenneth French Data Library, nel formato di `rendimenti-storici.csv`; i quattro script che usano la serie la leggono e dicono quale serie hanno usato.
4. Ogni numero nuovo è fissato da un test, e i test cadono sotto mutazione.

**Non obiettivi**

- NASpI (`sostituzione_naspi`) e parametri 2027: seconda parte dell'ondata, da febbraio 2027.
- `quota_azionaria_hc`, `nu` e `rho` dei profili: non sono voci dell'ondata.
- La quota permanente del 20% in `importa-previdenza.py` (ondata 2): resta com'è. Il confronto con GRID va nei limiti (§6.4).
- Conversione in euro della serie importata, serie obbligazionarie o di inflazione non USA: la libreria di French non le ha (§8.2).
- Profili nuovi (collaboratori, contratti a termine): restano override documentati.

**Anti-obiettivi**

- Rete negli script. Dati di French o di GRID dentro il repository.
- Un numero presentato come «da fonte primaria» quando è un calcolo nostro su dati dell'ente: in quel caso si dice «calcolo su dati …» e la reference riporta la formula.
- Cambiare un risultato a chi non usa una serie propria per la voce 3.5: con la serie di default, report e JSON dei quattro script restano identici.
- Cambiare in silenzio i risultati della lente: ogni cambio di default è in «Output cambiati» del CHANGELOG.
- Nomi propri e dati reali nelle fixture (il repository è pubblico).
- La lente che diventa un target.

## 3. Vincoli

- Regole di lavoro dell'HANDOFF §4: TDD, test che vincolano i numeri, validazione per mutazione, fonti primarie con marcatore `Verificato: AAAA-MM`, registro delle fonti, propagazione in tutte le copie, messaggi di commit in italiano.
- L'interfaccia comune degli script (`motore_bootstrap.cli`, `--set`, `--json`, `--from`, codici d'uscita 0/1/2, formati italiani) non cambia.
- Le due copie di `motore_bootstrap.py` restano identiche (un test le confronta); lo stesso per `rendimenti-storici.csv`.
- L'invariante del campionamento (una `randint` per blocco) non si tocca: i risultati con seed restano riproducibili.
- La CI gira su Windows: niente dipendenza da locale o da percorsi; il file di French ha righe CRLF e spazi attorno ai valori.
- `it-pianificazione-obiettivi/SKILL.md` è a 464 righe su 500: l'ondata vi aggiunge al più dieci righe, il resto va nelle reference.

## 4. Approcci considerati

### 4.1 `R_F`

| | Cosa fa | Esito |
|---|---|---|
| A | Curva BCE dei titoli di Stato AAA dell'area euro, spot a 10 anni, meno l'inflazione attesa di lungo periodo della Survey of Professional Forecasters | **Scelto.** Gratuita, CSV senza registrazione, serie dal 2004 |
| B | Rendimento reale dei titoli indicizzati (BTP€i, OAT€i, Bund) | Scartato come misura: BTP€i e OAT€i contengono il rischio dell'emittente, e non c'è una serie storica lunga leggibile senza abbonamenti. Resta come confronto nella reference |

### 4.2 `p_u`, `durata_anni`, `sigma_h`

| | Cosa fa | Esito |
|---|---|---|
| A | Ricalibrare tutti e sei i profili da fonte primaria | Impossibile: le fonti non distinguono pubblico e privato, settore, imprenditori |
| B | Ancorare i profili che una fonte copre; gli altri restano giudizio, espresso rispetto all'ancora e dichiarato | **Scelto** |
| C | Lasciare i valori e aggiungere solo le fonti in reference | Scartato: per `sigma_h` i dati italiani contraddicono i valori di oggi, e tacerlo sarebbe il contrario della calibrazione |

### 4.3 Rendimenti non USA

| | Cosa fa | Esito |
|---|---|---|
| A | Importatore del file di French + la costante `FILE_STORICO`, che i quattro script hanno già e che si cambia con `--set` | **Scelto.** Nessuna opzione nuova: `--set FILE_STORICO=<percorso assoluto>` funziona già oggi (nel Monte Carlo degli obiettivi solo con `MODELLO=bootstrap`, §7.2) |
| B | Un'opzione `--storico` nuova in ogni script | Scartato: duplica `--set` |
| C | Mettere la serie nel repository | Scartato dall'impianto: i dati non entrano nel repository |

## 5. Voce 3.1: `R_F`

- **Default**: resta `0.01`. Il 29/12/2026 la misura vale 1,32% (3,338% − 2,019%); la media dal 2004 è 0,14%. Il capitale umano si sconta su decenni: 1% sta tra il livello di oggi e la media lunga. Nessun risultato cambia.
- **Codice**: il commento di `R_F` in `capitale-umano.py` riporta la misura, i due valori, la data di lettura e il marcatore `Verificato: 2026-12`.
- **Reference** (`capitale-umano.md`, sezione nuova «Dove leggere il tasso privo di rischio»): le due serie BCE con il codice esatto e l'indirizzo, la formula, i valori letti, il confronto con i titoli indicizzati, e come passare un valore proprio (`--set R_F=0.013`). Dichiara due limiti: l'attesa della Survey guarda a 4-5 anni e non a 10; la sensibilità ±1 punto della diagnosi 5 copre la distanza tra livello di oggi e media lunga.
- **Calendario del README**: una riga annuale (dicembre) per rileggere la misura.

## 6. Voci 3.2 e 3.4: i profili

### 6.1 `p_u`

Fonte: ISTAT, «La componente longitudinale della rilevazione sulle forze di lavoro» (ottobre 2026), Prospetto 5A: transizioni a 12 mesi degli occupati di 15-64 anni, per tipo di contratto, 2023-24 e 2024-25.

Le due colonne del prospetto sono una forchetta. «Verso disoccupato» sottostima la perdita del lavoro: chi lo perde e lo ritrova entro l'anno non si vede. «Verso non occupato» la sovrastima: conta pensionamenti e uscite volontarie. **Regola**: `p_u` è il punto medio tra le due colonne, ciascuna mediata sui due bienni, arrotondato al punto percentuale.

| Riga ISTAT | Verso disoccupato (media) | Verso non occupato (media) | Punto medio | `p_u` |
|---|---|---|---|---|
| Tempo indeterminato | 0,55% | 3,05% | 1,8% | 0,02 |
| A termine | 3,9% | 13,45% | 8,7% | 0,09 |

Le medie sono quelle lette all'approvazione, a un decimale; quelle rilette a due decimali sono nel §14 e non cambiano `p_u`.

| Profilo | Oggi | Nuovo | Natura |
|---|---|---|---|
| `privato_stabile` | 0,03 | **0,02** | calcolo su dati ISTAT (riga «tempo indeterminato», che comprende anche i pubblici) |
| `pubblico` | 0,005 | 0,005 | giudizio: all'estremo basso della riga «tempo indeterminato» (0,4-0,7% verso disoccupato) |
| `privato_ciclico` | 0,05 | 0,05 | giudizio: tra «tempo indeterminato» (0,02) e «a termine» (0,09) |
| `finanza` | 0,04 | 0,04 | giudizio: come sopra |
| `autonomo`, `imprenditore` | 0 | 0 | non applicabile: non c'è un posto da perdere né NASpI; il rischio sta in `sigma_h` |

L'indicazione per i precari nella reference passa da «`p_u` 0,12 (tra 0,10 e 0,15)» a «`p_u` 0,09 (tra 0,04 e 0,13: le due colonne della riga «a termine»)».

### 6.2 `durata_anni`

Nessuna fonte pubblica dà la durata media completata della disoccupazione per chi perde un lavoro. Le durate Eurostat sono durate in corso; le giornate di NASpI per beneficiario (128 nel 2025, Rapporto annuale INPS) sono troncate dall'anno e dal limite di legge. `durata_anni` resta **0,5, giudizio**, e il CSV lo dice. La reference riporta i due dati come contesto e spiega perché non sono la durata che serve.

### 6.3 `sigma_h`

Fonte: Global Repository of Income Dynamics (GRID), Italia, dipendenti privati di 25-55 anni (dati INPS 1985-2016): percentili della crescita residua dei redditi a 1 e a 5 anni.

**Regola**, coerente con l'uso che il modello fa di `sigma_h` (la fascia P10-P90): `s = (P90 − P10) / 2,563` a 1 e a 5 anni; `sigma_perm = √((s5² − s1²) / 4)`, cioè passeggiata casuale più una parte che rientra.

| Popolazione | `sigma_perm`, ultimo anno | media di 10 anni |
|---|---|---|
| Tutti i dipendenti privati | 0,165 | 0,170 |
| Fascia centrale di reddito permanente (ranghi 45-55) | 0,111 | 0,124 |

Sono stime per eccesso, per due ragioni che la reference riporta: i dati contano anche i periodi senza lavoro, che nel modello stanno già in `p_u`; la parte che rientra non è indipendente da un anno all'altro. Il divisore 2,563 aggiunge un'incertezza di segno ignoto: presume una distribuzione normale, e le variazioni dei redditi hanno code pesanti. Sui ranghi 45-55 la quota permanente implicita è 0,80 nell'ultimo anno e 1,14 sulle medie di 10 anni: sopra 1 è impossibile, quindi su quella fascia il modello della formula non regge (§14). Per questo i profili prendono **l'estremo basso** dell'evidenza, arrotondato per difetto a passi di 0,05.

| Profilo | Oggi | Nuovo | Natura |
|---|---|---|---|
| `privato_stabile` | 0,05 | **0,10** | calcolo su dati GRID: estremo basso della fascia centrale (0,11-0,12); coerente con Jappelli e Pistaferri (varianza permanente 0,01-0,04) |
| `privato_ciclico` | 0,10 | **0,15** | calcolo su dati GRID: estremo basso di tutti i dipendenti privati (0,165-0,17) |
| `finanza` | 0,15 | 0,15 | giudizio: come `privato_ciclico` |
| `pubblico` | 0,02 | **0,05** | giudizio: metà di `privato_stabile`; GRID non copre i pubblici |
| `autonomo` | 0,20 | 0,20 | giudizio: sopra tutti i dipendenti; GRID non copre gli autonomi |
| `imprenditore` | 0,25 | 0,25 | giudizio |

`sigma_h` entra solo nella fascia P10-P90 della proiezione (diagnosi 3): bilancio, esposizione, sensibilità e fabbisogno di protezione non cambiano. La fascia stampata è quella dell'**esposizione azionaria totale**, non del reddito: con 0,10 al posto di 0,05 il reddito simulato a 30 anni si allarga da circa ×/÷1,4 a circa ×/÷2, ma i percentili dell'esposizione si muovono poco. Sui due esempi lo spostamento massimo, misurato in esecuzione su tutti gli anni, è di 0,76 punti (P10 dell'esempio singolo; 0,66 sul nucleo): a 65 anni il P10 passa da 29,5% a 29,0% sull'esempio singolo e da 23,8% a 23,5% sul nucleo.

### 6.4 CSV, reference e limiti

- **CSV dei profili**: le colonne `fonte` e `natura` si aggiornano riga per riga. Ai valori di `natura` si aggiunge «calcolo su dati» (ente, tavola, anno). L'intestazione del CSV prende data e marcatore `Verificato: 2026-12`, e il CSV entra in `OBBLIGATI_FRESHNESS`. Oggi `marcatori_freshness()` legge solo `.py` e `.md`: la scansione si estende ai `.csv` di `skills/`.
- **Reference**: la sezione dei profili di `capitale-umano.md` riporta per ogni parametro la fonte, l'indirizzo, i filtri di scarico e la formula. La frase «i valori di `p_u` e `ν` sono calibrazioni di giudizio da verificare (… ROADMAP, tema T16)» si riscrive con lo stato vero.
- **Limite dichiarato, quota permanente**: `importa-previdenza.py` assume che il 20% della varianza delle variazioni annue sia permanente. Con la regola del §6.3 GRID dà 0,36-0,40 su tutti i dipendenti privati, stima per eccesso per le stesse ragioni, e 0,80-1,14 sui ranghi 45-55, dove il modello non regge. La reference lo dice; il 20% non cambia in questa ondata.
- **Limite dichiarato, stima personale**: dopo l'ondata, l'indicazione personale dall'estratto INPS sarà spesso più bassa del profilo. La reference spiega perché (l'estratto di una persona con carriera continua non contiene i cambi di lavoro e le uscite che i dati di popolazione contengono).

### 6.5 Output cambiati

- Chi usa `privato_stabile` senza override: `p_u` da 0,03 a 0,02 alza di poco il capitale umano (la frazione lavorata attesa passa da 0,994 a 0,996) e, a cascata, bilancio, esposizione e fabbisogno di protezione.
- Chi usa `pubblico`, `privato_stabile` o `privato_ciclico` senza override di `sigma_h`: percentili P10 e P90 dell'esposizione diversi, di qualche decimo di punto, nella proiezione e nel cruscotto. I due esempi del plugin usano `privato_ciclico` e `pubblico`: cambiano i loro percentili e i valori chiusi dei test che li fissano (non si può asserire in generale che il P90 salga: in alcuni anni scende di un decimo); bilancio ed esposizione degli esempi restano identici (l'esempio ha `p_u` in override).
- Tutto in «Output cambiati» del CHANGELOG, con i valori prima e dopo sull'esempio.

## 7. Voce 3.5: rendimenti azionari non USA

### 7.1 L'importatore

`skills/it-pianificazione-obiettivi/assets/importa-rendimenti.py`, una sola copia: scrive un file che entrambe le skill sanno leggere.

- **Input**: il file che l'utente scarica dalla Kenneth French Data Library, zip o CSV estratto, di uno dei file «3 Factors» regionali (`Developed_ex_US_3_Factors`, `Europe_3_Factors`, `Developed_3_Factors`). Hanno la stessa struttura: sezione mensile, poi «Annual Factors: January-December» con le colonne `Mkt-RF,SMB,HML,RF`, in percento, `-99.99` per i mancanti.
- **Calcolo**: dalla sezione annuale, `azionario = Mkt-RF + RF`. Sono rendimenti nominali in dollari, con dividendi, visti da un investitore USA: la stessa natura della serie di default.
- **Obbligazioni e inflazione**: la libreria non ha serie non USA. L'importatore prende le colonne `obbligazionario` e `inflazione` dalla serie del plugin per gli stessi anni. È coerente, perché i rendimenti di French sono in dollari: la serie importata è «azioni non USA, obbligazioni e prezzi USA, tutto in dollari». Gli anni che la serie del plugin non ha ancora escono, con una riga che lo dice.
- **Output**: `--out` (default `rendimenti-<nome del file di French>.csv` nella cartella corrente), nel formato di `rendimenti-storici.csv`, con un'intestazione di commento che dichiara fonte, file, data di importazione, natura delle tre colonne e anni. In coda stampa la riga pronta: `--set FILE_STORICO=<percorso assoluto>`.
- **Errori** (rc 1, messaggio in italiano): file che non ha la sezione annuale o le colonne attese; un `-99.99` in un anno interno alla serie; meno di 20 anni utili; `--out` che punta alla serie del plugin.
- **Scelta della serie**: la reference raccomanda `Developed_ex_US_3_Factors` (mondo sviluppato senza gli USA, 1991-2025) e dice quando preferire `Europe`. L'importatore accetta tutti e tre.

### 7.2 Gli script che leggono la serie

`montecarlo-obiettivi.py`, `decumulo-obiettivi.py`, `montecarlo-pensione.py`, `ponte-pensione.py` hanno già `FILE_STORICO`. Si aggiunge, solo quando la serie letta non è quella di default:

- una riga nel report: «Serie storica: `<nome file>` (N anni, AAAA-AAAA), serie propria»;
- un avviso se la serie ha meno di 50 anni: pochi blocchi indipendenti, e un periodo che non contiene gli anni '30 né gli anni '70, quindi code meno severe della serie di default;
- la chiave `serie_storica` nel JSON (`file` senza cartella, `anni`, `primo`, `ultimo`), nei tre script che hanno `--json`. `decumulo-obiettivi.py` non lo ha e non lo prende in questa ondata.

I testi fissi che nominano la serie USA diventano veri anche con una serie propria:

- `decumulo-obiettivi.py`: la riga «Dati: S&P 500 + US T-Bond» riporta la serie letta. La sezione 4 «LENTE USA vs GLOBALE» toglie l'1,5% per passare dagli USA al mondo (`DERATING_AZIONARIO`): su una serie propria la correzione sarebbe doppia, quindi la sezione non si stampa e una riga dice perché.
- `ponte-pensione.py` e `montecarlo-pensione.py`: dove il report dice «serie storica USA» riporta la serie letta.

Due casi particolari di `montecarlo-obiettivi.py`:

- Di default `MODELLO = "normale"` e la serie non viene letta. Con `FILE_STORICO` cambiato e `MODELLO=normale` lo script avvisa che la serie si usa solo con `--set MODELLO=bootstrap` e non dichiara alcuna serie propria. L'importatore stampa la riga pronta con entrambi i `--set` per questo script.
- Se il file non esiste, oggi lo script avvisa, torna al modello normale ed esce con rc 0: resta così.

Negli altri tre un percorso che non esiste dà rc 1 con un messaggio chiaro al posto del traceback. Con la serie di default niente di tutto questo compare.

### 7.3 Limiti dichiarati

- Niente cambio: i rendimenti sono in dollari, come la serie di default. Chi ricentra la media (i due Monte Carlo) ne usa solo la forma; il decumulo e il ponte, che usano la serie grezza, leggono rendimenti reali in dollari.
- 35 anni contro 98: la serie non USA non sostituisce quella di default, la affianca come prova di robustezza.

## 8. Test

Gruppo «O3» in `tests/run_tests.py`.

- **Profili**: valori chiusi di `p_u` e `sigma_h` per riga del CSV; ogni riga ha `fonte` e `natura` per ogni parametro; nessuna natura «da verificare» tranne `naspi`; il CSV è in `OBBLIGATI_FRESHNESS`.
- **Lente**: nuovi valori chiusi della fascia sui due esempi; bilancio ed esposizione degli esempi invariati al centesimo; un caso `privato_stabile` senza override con il capitale umano prima e dopo.
- **`R_F`**: default 0,01; marcatore e misura presenti nel commento e nella reference.
- **Importatore**: fixture sintetica nel formato di French (numeri inventati, struttura vera: righe di testa, CRLF, spazi, sezione mensile, sezione annuale, un `-99.99`); `azionario` chiuso su tre anni; colonne USA allineate per anno; ognuno degli errori del §7.1; zip e CSV; `--out`.
- **Script**: i quattro girano sulla serie importata dalla fixture (il Monte Carlo degli obiettivi con `MODELLO=bootstrap`), stampano riga e avviso; i tre con `--json` scrivono `serie_storica`; il decumulo non stampa la sezione 4; il Monte Carlo degli obiettivi in modello normale avvisa e non dichiara la serie; con la serie di default report e JSON identici a prima (confronto con `5fa14e4`); percorso inesistente → rc 1 nei tre, ripiego con rc 0 nel Monte Carlo degli obiettivi.
- **Mutanti**: almeno la regola del punto medio, `Mkt-RF + RF`, l'allineamento per anno, la soglia dei 50 anni.

## 9. Documentazione e file trasversali

`CHANGELOG.md` («Non rilasciato», con «Output cambiati»); README (conteggio dei test, tabelle generate, calendario: `R_F` a dicembre, prospetto ISTAT a ottobre, GRID quando aggiorna); `commands/` se serve un rimando; reference `capitale-umano.md` e `mercati-e-correlazione.md` (o la reference che descrive la serie storica) in entrambe le skill dove la serie è descritta; `ROADMAP.md` (ondata 3 divisa in due parti); `HANDOFF.md`; versioni delle skill toccate. Registro delle fonti: `docs/sviluppo/revisioni/verifica-fonti-ondata-3.md`.

## 10. Processo

Piano in `docs/sviluppo/piani/`, esecuzione per task con revisione, revisione finale dell'intero branch ed esito in `docs/sviluppo/revisioni/`, pull request su `develop` quando il proprietario la chiede. La issue #71 resta aperta con le voci 3.3 e 3.6.

## 11. Cosa resta al proprietario

- Approvata il 30/12/2026, compreso il §6.3: i nuovi `sigma_h` raddoppiano la volatilità del reddito dei profili da dipendente, con un effetto piccolo sui percentili stampati.
- La seconda parte dell'ondata, da febbraio 2027.

## 12. Cosa resta al costruttore

- Rileggere ogni numero dell'Appendice A sulla fonte primaria prima di mettere un marcatore, e scriverlo nel registro delle fonti. I calcoli (differenza BCE, punti medi, `sigma_perm`) si rifanno dai dati dell'ente. Se un numero riletto cambia il valore arrotondato di un profilo, vale il numero riletto e la spec si aggiorna in una sezione «Scelte prese in esecuzione».
- Dove stampare la riga della serie in ciascun report; il testo esatto degli avvisi.
- Se `decumulo-obiettivi.py`, che ha un campionamento proprio a blocchi non circolari, regge una serie di 35 anni con i suoi default; se no, errore chiaro.

## 13. Scelte del progettista, da controllare

1. `R_F` resta 1%: tra il livello di oggi (1,32%) e la media dal 2004 (0,14%).
2. `p_u` come punto medio della forchetta ISTAT, arrotondato al punto percentuale.
3. `sigma_h` all'estremo basso dell'evidenza GRID, perché quelle stime sono per eccesso.
4. `pubblico` a 0,05 (metà di `privato_stabile`): è giudizio.
5. `durata_anni` non cambia: nessuna fonte.
6. La quota permanente del 20% dell'ondata 2 non cambia.
7. Nessuna opzione nuova per la serie: `--set FILE_STORICO=` con percorso assoluto. Il decumulo con una serie propria non stampa la lente «USA vs globale».
8. Obbligazioni e inflazione USA nella serie importata.
9. Un solo importatore, in `it-pianificazione-obiettivi`.

## 14. Scelte prese in esecuzione

Precisano la spec o se ne scostano. Le letture sono in `docs/sviluppo/revisioni/verifica-fonti-ondata-3.md`, i mutanti in `docs/sviluppo/revisioni/esito-ondata-3-calibrazione.json`.

**Numeri riletti**

- Prospetto 5A di ISTAT letto a due decimali: a tempo indeterminato le medie sono 0,58% e 3,04% (non 0,55% e 3,05%), punto medio 1,81%; a termine 3,88% e 13,47% (non 3,9% e 13,45%), punto medio 8,68%. Gli arrotondati 0,02 e 0,09 non cambiano (§6.1).
- Lo spostamento massimo dei percentili dei due esempi, su tutti gli anni della proiezione, è di 0,76 punti (P10 dell'esempio singolo) e non di circa mezzo punto; il §6.3 è corretto.
- La media lunga di `R_F` dipende da come si aggrega: 0,14% per trimestri, circa 0,12% per giorni o senza il primo trimestre, che è incompleto. Lo spot della BCE è in capitalizzazione continua e si usa senza conversione: come tasso annuo la differenza di oggi sarebbe circa 1,38% invece di 1,32%. Il default resta 1% (§5).
- La sensibilità ±1 punto non «copre la distanza» tra oggi e media lunga, che è di 1,18 punti: la reference dice che l'intervallo da 0% a 2% contiene entrambi i livelli (§5).
- Che le durate Eurostat della disoccupazione siano in corso non si era potuto rileggere il 30/12/2026; letto il 31/12/2026 nei metadati Eurostat (issue #81, registro delle fonti). È contesto, nessun numero ne dipende (§6.2).

**Dopo la revisione finale dell'intero branch**

- `sigma_h` (§6.3): le ragioni della «stima per eccesso» sono due e non tre. Le code pesanti spostano la stima in su se stanno nella parte che rientra, in giù se stanno in quella permanente: sono un'incertezza di segno ignoto. Taciuto fin qui e ora scritto: sui ranghi 45-55 la quota permanente implicita è 0,80 (2011) e 1,14 (medie di 10 anni), sopra 1 nel secondo caso, quindi lì il modello della formula non regge. I valori del CSV non cambiano.
- Una serie propria con il BOM si legge (§7.2), e gli anni ripetuti, fuori ordine o con buchi sono un errore che nomina il primo anno sbagliato.
- `--json` dell'importatore ha le stesse protezioni di `--out`, e non può essere il file di `--out` (§7.1).
- Il Monte Carlo pensione con `RICENTRA_MEDIA=False` e una serie propria senza la colonna inflazione dichiara l'inflazione costante che usa, come decumulo e ponte.

**Profili e test**

- Il test sul CSV chiede un marcatore «almeno 2026-12», non esattamente quello, così la riverifica del 2027 non lo rompe (§8).
- In più rispetto al §8: P10, P50 e P90 di `privato_stabile` chiusi a tre età, con i valori nuovi e con i vecchi in override.

**Importatore** (§7.1)

- Un `-99.99` in testa o in coda alla serie toglie solo quell'anno, con una riga che lo dice; in mezzo è un errore. Prima si tolgono gli anni che la serie del plugin non ha, poi si guardano gli estremi. Contano solo `Mkt-RF` e `RF`.
- Sono errori anche gli anni non consecutivi, i valori non numerici, una sezione annuale spezzata da una riga vuota o estranea (prima troncava la serie in silenzio) e un file risalvato con altri separatori; il messaggio chiede il file originale.
- `--out` uguale al file da importare è rifiutato, come quello sulla serie del plugin: il file scaricato andrebbe perso. Un altro file esistente si sovrascrive.
- Il nome di default viene dal file dentro lo zip, quindi zip e CSV danno lo stesso risultato.
- Le righe `--set` sono due (la seconda con `MODELLO=bootstrap`) e vanno tra virgolette quando il percorso lo richiede (spazi, `\` di Windows).

**Script che leggono la serie** (§7.2)

- L'avviso sotto i 50 anni nomina solo i decenni che la serie davvero non contiene (gli anni '30, gli anni '70) e dice code «di norma meno severe»: una serie 1965-2010 contiene gli anni '70, e l'esito di un piano può comunque peggiorare.
- Decumulo: con una serie più corta dell'orizzonte la sezione 2 si fermava con un errore, già con i 30 anni di default. Ora il campione ripete degli anni e una riga lo dice. Blocchi e motore non cambiano.
- Decumulo e ponte: con una serie propria l'inflazione è descritta come «inflazione anno per anno della serie (colonna inflazione)», perché di un file dell'utente non si sa se sia quella USA; e il testo del buffer non nomina più il mercato USA.
- Monte Carlo degli obiettivi con `MODELLO=bootstrap`: un file che manca riporta al modello normale con rc 0, come prima; un file che c'è ma non è una serie valida è un errore, rc 1.
- «Serie propria» si decideva dal valore di `FILE_STORICO`, e il cruscotto non leggeva `serie_storica`: tutte e due le scelte sono cambiate con la issue #81 (qui sotto).

**Seguiti, issue #81** (31/12/2026)

- «Serie propria» si decide dal contenuto: se i numeri del file sono quelli della serie del plugin vale come il default, ovunque stia e comunque sia scritto. Lo decide un solo punto del motore, `e_serie_default()`; anche l'avviso del Monte Carlo degli obiettivi in modello normale tace su una copia.
- Una serie propria con il punto e virgola e la virgola decimale si legge (§7.2). Il separatore lo dice la prima riga che non è un commento; con il punto e virgola vale anche il punto decimale, se è lo stesso in tutto il file. Convenzioni mescolate sono un errore; con la virgola come separatore lo sono anche più colonne del previsto, se nessun numero del file ha il punto (se c'è, la virgola non può essere un decimale). La riga non valida si mostra com'è nel file, con il suo numero.
- Il cruscotto rifiuta un JSON con `serie_storica`, rc 1. La chiave si propaga lungo `--from`: `cli()` tiene, per ogni costante letta da un JSON, la sua `serie_storica` (`args.serie_da_json`); la riportano `netto-pensione.py` (`rendita_fp`) e `ponte-pensione.py` (`montante_fp.mediana`), solo se quel valore non è poi cambiato da `--set` o da un altro `--from`. `capitale-umano.py` legge dal netto la sola pensione INPS, che non dipende dalla serie, e non la riporta. Le foto archiviate prima non hanno il segno e `--precedente` le accetta.
- `importa-rendimenti.py` (§7.1) controlla le destinazioni prima di scrivere, scrive il JSON su stdout con `--json -` e rifiuta `--out -`. Negli script che non lo prevedono `--json -` è un errore del motore, rc 1; chi lo prevede lo dichiara con `cli(json="stdout")`. `genera-cruscotto.py` e `ribilanciamento-multibroker.py`, che non usano il motore, fanno lo stesso controllo da sé. Il nome «-» è rifiutato anche per `-o` del cruscotto, `--out` di `importa-composizione-etf.py` e il documento di `genera-ips.py`. `importa-estratto-broker.py` stampa già il JSON su stdout.

**Documentazione**

- La sezione «Una serie non USA» sta solo in `mercati-e-correlazione.md`, con rimandi dalle altre reference e dalle due skill; in `commands/` nessun rimando, perché i comandi non elencano né importatori né opzioni degli script (§9).

## Appendice A. Fonti lette il 30/12/2026

Lette da un ricercatore sulla fonte primaria, salvo dove è scritto «calcolo». Da rileggere in esecuzione (§12).

| Dato | Fonte | Valore |
|---|---|---|
| Spot AAA a 10 anni | BCE, `YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y` | 3,338% (29/12/2026) |
| Inflazione attesa di lungo periodo | BCE SPF, `SPF.Q.U2.HICP.POINT.LT.Q.AVG` | 2,019% (2026-Q4) |
| Differenza | calcolo | 1,32%; media 2004-2026 0,14%; ultimi 5 anni 0,35% |
| BTP€i 2037, asta del 24/09/2026 | Banca d'Italia | 2,42% lordo |
| Transizioni a 12 mesi (a due decimali: vedi §14) | ISTAT, componente longitudinale FdL, Prospetto 5A | indeterminato: 0,7 / 0,4 verso disoccupato, 3,9 / 2,2 verso non occupato; a termine: 4,8 / 3,0 e 16,2 / 10,7; autonomi: 0,6 / 0,4 e 3,8 / 2,1 |
| NASpI, giornate per beneficiario | INPS, XXV Rapporto annuale | 128 (2025) |
| Crescita residua dei redditi, 25-55 anni | GRID Italia, `p10_`, `p90_` di `resid_d1yr` e `resid_d5yr` | P90−P10 a 1 anno 0,707 (2015), a 5 anni 1,102 (2011) |
| `sigma_perm` | calcolo su GRID | 0,165 (totale), 0,111 (ranghi 45-55); medie di 10 anni 0,170 e 0,124 |
| Varianza degli shock permanenti | Jappelli e Pistaferri, CSEF WP 229, fig. 19 | circa 0,01-0,04 (letta dal grafico) |
| File regionali «3 Factors» | Kenneth French Data Library | annuale 1991-2025; rendimenti in dollari; `RF` è il T-bill USA |
