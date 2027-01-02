# Due correzioni di onestà al Monte Carlo

Il Monte Carlo del pianificatore (`monte-carlo.md`, `assets/montecarlo-obiettivi.py`) ha due ipotesi nascoste che lo rendono più ottimista di quanto dovrebbe. Questa reference le espone e le corregge, nello spirito del fork: niente falsa certezza. Non è consulenza.

## 1. La serie storica è USA, e gli USA sono il caso eccezionale

Il bootstrap ricampiona da `rendimenti-storici.csv`, che è **S&P 500 + US Treasury** (Damodaran, 1928-2025): rendimenti **nominali in dollari** di un investitore USA, senza componente di cambio, affiancati dall'inflazione USA di ciascun anno (CPI-U dicembre su dicembre, BLS) per chi deve ragionare in termini reali. Il problema: il mercato azionario americano è, su orizzonte secolare, il **più fortunato del mondo** — usarlo come campione del futuro sovrastima sistematicamente i risultati.

I numeri vengono dalla fonte più autorevole sui rendimenti di lungo periodo, il **Global Investment Returns Yearbook 2025** (Dimson, Marsh, Staunton — UBS / London Business School), che copre 35 mercati dal 1900:

- L'azionario **mondiale** ha reso in termini reali circa **5,2% all'anno** dal 1900 al 2024; le obbligazioni governative mondiali **1,7%**. Gli **USA** stanno **sopra** la media mondiale — sono lo standout, non il rappresentante.
- Nel **21° secolo** (2000-2024) l'azionario mondiale reale è sceso a circa **3,5% all'anno**: anche meno del lungo periodo.
- Diversi mercati hanno vissuto **periodi pluridecennali** di rendimenti reali molto bassi o negativi (è la tesi di *Triumph of the Optimists*: chi guarda solo gli USA vede un sopravvissuto fortunato, non l'esperienza media di un investitore globale). La volatilità reale media dell'azionario tra i paesi è stata ~23%.

Due conseguenze pratiche:

**(a) Calibrare le aspettative sul mondo, non sugli USA.** Quando si imposta il rendimento atteso di un profilo nel pianificatore, non ancorarlo all'esperienza americana (l'S&P 500 ha reso ~6,8% reale annuo nella serie del plugin, 1928-2025, deflazionato anno per anno con l'inflazione USA): un valore **globale** più difendibile è dell'ordine del **4-5% reale** per l'azionario, e l'esperienza recente (3,5%) invita alla prudenza. Nel Monte Carlo di accumulo questo si controlla direttamente, perché il rendimento atteso è un **input del profilo** (e l'opzione `RICENTRA_MEDIA` riporta la media storica USA su quel valore, mantenendo però la *forma* — volatilità, code, sequenza — del mercato americano, che resta benigna).

**Come tradurre un dato DMS nel rendimento di un profilo.** Le cifre del Yearbook sono rendimenti **reali annualizzati** (medie geometriche) di indici lordi; il pianificatore vuole rendimenti **nominali**, **netti di costi e imposte** ed espressi come **media aritmetica annua**, perché il Monte Carlo li usa così: applica la volatilità del profilo al rendimento netto, e la crescita composta mediana che ne esce è circa la media aritmetica meno σ²/2. I passi, nell'ordine: (1) aggiungere l'inflazione attesa (2%) per passare al nominale; (2) togliere costi e imposte con netto ≈ (lordo − costi) × (1 − 26%); (3) aggiungere σ²/2 del profilo per passare dal netto annualizzato alla media aritmetica (con la volatilità 13% della Crescita sono +0,85 punti: 4,65% netto annualizzato ↔ 5,5% del foglio). Saltare il terzo passo penalizza due volte chi usa una cifra annualizzata, perché il Monte Carlo sottrae di nuovo il volatility drag.

Esempio svolto sull'azionario mondiale DMS, 5,2% reale, con la volatilità 18% del profilo Azionario totale: 1,052 × 1,02 − 1 = 7,3% nominale; (7,3% − 0,4% di costi) × 0,74 = 5,1% netto annualizzato; + 0,18²/2 = +1,6 punti, cioè **6,7%**. Il foglio usa il 6,9%: rifatti i passi a ritroso corrisponde a circa il 5,4% reale lordo annualizzato, un po' sopra la media mondiale DMS e sopra la forchetta del 4-5% indicata sopra. I profili azionari di default sono quindi un'ipotesi leggermente ottimistica rispetto al mondo, pur restando sotto la storia USA: chi vuole ancorarsi al mondo li abbassa, rifacendo gli stessi passi dalla propria cifra reale.

**(b) Il de-rating per gli scenari grezzi.** Quando si usano i rendimenti storici **grezzi** (senza ricentrare — è il caso del Monte Carlo di **decumulo**, `assets/decumulo-obiettivi.py`, dove conta l'intera distribuzione USA, e del capitale-ponte di `ponte-pensione.py` nella skill `it-pianificazione`, che spende euro di oggi fino alla pensione), la serie va prima portata in termini reali **anno per anno** con l'inflazione storica: con un'inflazione costante del 2% l'azionario USA renderebbe ~7,9% reale invece di ~6,8%, e la stagflazione degli anni '70 (1974: −25,9% nominale con inflazione al 12,3%, −34% reale) sparirebbe proprio dove il rischio di sequenza pesa di più. Poi conviene applicare un **de-rating**: uno scarto verso il basso sui rendimenti azionari (dell'ordine di **−1,5%**, lo scarto storico USA-vs-mondo) per trasformare "storia USA" in "scenario globale rappresentativo". Lo script di decumulo ha il parametro `DERATING_AZIONARIO` e mostra di quanto cala la probabilità di successo passando dalla lente USA a quella mondiale: è il modo onesto di non spacciare la fortuna americana per la norma.

> Nota sui dati: il CSV del plugin non ha una serie annuale Europa/mondo, perché una serie lunga quanto quella USA, pulita e verificabile non è banale da ricostruire senza rischiare di inventare numeri — e un dato inventato sarebbe peggio del caveat. La colonna inflazione del CSV è la variazione dicembre su dicembre del CPI-U USA, calcolata dagli indici del BLS (fonte primaria); serve a deflazionare la serie americana, non rende la serie europea. Il de-rating (ancorato alle statistiche aggregate DMS) e la guida sulla calibrazione del rendimento atteso ottengono lo stesso scopo senza fabbricare una serie. Per una prova con la storia di altri mercati, dal 1991, c'è l'importatore della sezione «Una serie non USA»: la serie si passa con `--set FILE_STORICO=…`, senza toccare il CSV del plugin.

## 2. Gli obiettivi non sono indipendenti: il rischio sistemico

Il Monte Carlo, di base, simula **ogni obiettivo separatamente**, con estrazioni casuali indipendenti. Ma tutti gli obiettivi sono investiti negli **stessi mercati**: un crollo non colpisce un obiettivo per volta, li colpisce **tutti insieme**. Trattarli come indipendenti è un errore che falsa le code della distribuzione congiunta.

Concretamente, sotto l'ipotesi di indipendenza la probabilità che **tutti** gli obiettivi vadano bene è il **prodotto** delle probabilità singole, e quella che vadano **tutti male** è molto piccola. Ma con un fattore di mercato **condiviso** entrambe le code si ingrossano: i percorsi buoni sollevano tutti gli obiettivi insieme, e — ciò che conta per la resilienza — i percorsi cattivi li affondano **insieme**. L'indipendenza **sottostima la probabilità che un'unica brutta sequenza di mercato mandi fuori strada più obiettivi contemporaneamente**. Non ci si può diversificare *tra* obiettivi che condividono lo stesso mercato.

La correzione: simulare gli obiettivi **congiuntamente**, estraendo un **unico percorso di mercato per simulazione** e applicandolo a tutti gli obiettivi (ciascuno con la propria quota azionaria, così reagisce in proporzione alla propria esposizione, ma allo **stesso** shock). Gli obiettivi con orizzonti diversi condividono gli **anni iniziali** del percorso — quindi un crollo nei primi anni colpisce davvero sia l'obiettivo a 5 anni sia quello a 19. Lo script `assets/montecarlo-obiettivi.py` aggiunge questa **simulazione congiunta** e riporta la **probabilità che tutti gli obiettivi essenziali riescano insieme**, confrontandola con il prodotto ingenuo delle probabilità indipendenti: la differenza è la misura di quanto l'indipendenza inganna.

La lettura pratica: le probabilità **marginali** di ciascun obiettivo restano quelle che sono, ma la domanda di resilienza — *qual è il rischio che, in un brutto scenario, salti più di un obiettivo insieme?* — ha una risposta peggiore di quella che il prodotto delle probabilità suggerirebbe. È il motivo per cui un fondo di emergenza adeguato e gli obiettivi essenziali ben coperti vengono **prima**: sono proprio quelli che non possono permettersi di saltare nello stesso anno in cui salta tutto il resto.

## Una serie non USA

Accanto alla serie del plugin si può leggere una serie azionaria non USA, come **prova di robustezza**: le conclusioni reggono anche con la storia di altri mercati? La fonte è la Kenneth French Data Library, gratuita. Il plugin non ne ridistribuisce i dati: il file lo scarica l'utente, e resta nella sua cartella di lavoro.

**1. Scaricare il file** (CSV compresso in uno zip; anni 1991-2025 alla lettura del 30/12/2026):

| File | Mercati | Quando sceglierlo |
|---|---|---|
| [`Developed_ex_US_3_Factors`](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Developed_ex_US_3_Factors_CSV.zip) | mondo sviluppato senza gli USA | la scelta normale: è la storia che manca alla serie del plugin |
| [`Europe_3_Factors`](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Europe_3_Factors_CSV.zip) | sola Europa | chi vuole guardare la sola Europa |
| [`Developed_3_Factors`](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Developed_3_Factors_CSV.zip) | mondo sviluppato, USA compresi | chi vuole il mondo intero: gli USA vi pesano molto, quindi è la prova meno diversa dalla serie del plugin |

**2. Importarlo**, dalla cartella di lavoro (zip o CSV estratto, senza riaprirlo e risalvarlo in Excel):

```bash
python "${CLAUDE_SKILL_DIR}/assets/importa-rendimenti.py" Developed_ex_US_3_Factors_CSV.zip
```

Scrive `rendimenti-Developed_ex_US_3_Factors.csv` (`--out` per un altro nome), con `azionario = Mkt-RF + RF`.

**3. Passarlo agli script.** L'importatore stampa in coda le due righe pronte, con il percorso assoluto (tra virgolette se serve):

- `--set FILE_STORICO=<percorso assoluto>` per `decumulo-obiettivi.py` e, nella skill `it-pianificazione`, per `ponte-pensione.py` e `montecarlo-pensione.py`;
- `--set MODELLO=bootstrap --set FILE_STORICO=<percorso assoluto>` per `montecarlo-obiettivi.py`, che di default usa la Normale e non legge alcuna serie: senza `MODELLO=bootstrap` avvisa e basta.

Il report dichiara la serie letta («Serie storica: … serie propria») e, sotto i 50 anni, avvisa che è corta; i tre script con `--json` scrivono `serie_storica`. Si lancia lo script due volte, con la serie del plugin e con questa, e si confrontano i due esiti. I lanci con una serie propria sono prove di robustezza: il loro JSON non va dato al cruscotto né alla revisione annuale. `genera-cruscotto.py` rifiuta un JSON con `serie_storica`, perché lì quella probabilità sembrerebbe del piano. La chiave segue i numeri: `netto-pensione.py` e `ponte-pensione.py` che leggono con `--from` la rendita o il montante di un Monte Carlo fatto con una serie propria la riportano nel loro JSON e lo dicono nel report. Per il cruscotto si rifanno tutti con la serie di default, a partire dal Monte Carlo.

**I limiti, da dire insieme al risultato:**

- **Tutto in dollari.** I rendimenti azionari sono nominali in dollari, visti da un investitore USA, come quelli della serie del plugin: manca il cambio con l'euro. I due Monte Carlo ricentrano la media e della serie usano solo la forma; decumulo e ponte usano la serie grezza e leggono rendimenti reali in dollari.
- **Obbligazioni e inflazione restano USA.** La libreria non ha serie obbligazionarie o dei prezzi di altri paesi: l'importatore prende le due colonne dalla serie del plugin, anno per anno. Un anno che la serie del plugin non ha ancora resta fuori, e lo script lo dice.
- **35 anni contro 98.** Sono pochi blocchi indipendenti, e il periodo non contiene né gli anni '30 né gli anni '70: le code sono di norma meno severe. La serie importata **affianca** quella del plugin e non la sostituisce; un esito migliore su 35 anni non è una ragione per rilassare il piano. Se l'orizzonte supera la lunghezza della serie gli script girano lo stesso, ripetendo degli anni (il decumulo lo scrive nella sua sezione 2).
- **Niente de-rating.** Con una serie propria il decumulo salta la lente «USA vs globale»: `DERATING_AZIONARIO` porta la storia USA a uno scenario mondiale, e su dati non USA la correzione sarebbe doppia.

**Errori da evitare:**

- **Per i dati USA lasciare `FILE_STORICO` al valore di default.** L'importatore accetta anche il file «3 Factors» degli USA, se glielo si dà, ma per quei dati si usa la serie di default. Una copia di `rendimenti-storici.csv`, o il suo percorso assoluto, si riconosce dai dati e vale come il default, lente «USA vs globale» compresa. Una copia ritoccata (anche un solo valore, un anno in meno o la colonna inflazione tolta) è invece una serie propria: i dati restano USA, ma il decumulo salta la lente, che lì servirebbe.
- **Una serie compilata a mano deve avere anni consecutivi e in ordine** (colonne `anno,azionario,obbligazionario,inflazione`, in percento; virgola come separatore e punto decimale, oppure punto e virgola e virgola decimale; l'inflazione è facoltativa). Un anno ripetuto, mancante o fuori posto falserebbe i blocchi: gli script si fermano con un errore che nomina il primo anno sbagliato.
- **Un CSV risalvato da un Excel italiano si legge** (punto e virgola come separatore, virgola decimale, con o senza il BOM del «CSV UTF-8»), ma non deve mescolare le convenzioni. Separatori diversi tra una riga e l'altra, o decimali un po' con la virgola e un po' con il punto, sono un errore: lo script non indovina. La virgola usata sia come separatore sia come decimale è un errore quando si riconosce dal numero di colonne: `1991,9,45,3` in un file di quattro colonne si legge 9, 45 e 3, anche se voleva dire 9,45 e 3. Vale per la serie già importata: il file originale di French non va risalvato, l'importatore lo rifiuta.

## In sintesi

Due aggiustamenti, una sola direzione: rendere la simulazione meno compiacente. Il primo dice *non confondere la fortuna USA con il rendimento atteso* (calibrazione globale + de-rating). Il secondo dice *non confondere obiettivi indipendenti con obiettivi che condividono il mercato* (simulazione congiunta). Entrambi spostano le conclusioni verso il prudente, ed entrambi sono il tipo di onestà metodologica che un piano serio deve avere. I risultati restano ordini di grandezza per ragionare sul rischio, non garanzie.

Cross-reference: `monte-carlo.md` (il modello, le volatilità per profilo, gli altri limiti), `decumulo.md` (dove il de-rating e il rischio di sequenza si incontrano), e gli script `montecarlo-obiettivi.py` (simulazione congiunta), `decumulo-obiettivi.py` (de-rating) e `importa-rendimenti.py` (serie non USA).
