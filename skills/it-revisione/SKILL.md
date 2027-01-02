---
name: it-revisione
description: "Revisione periodica personale della situazione finanziaria complessiva: il livello di sintesi che tiene insieme pensione, obiettivi, fiscalità e allocazione. Usa questa skill quando l'utente vuole «fare il punto», chiede una revisione annuale o di fine anno, dice «come sta andando il mio piano», «rivediamo il portafoglio», «check-up finanziario», «tiriamo le somme», o a novembre-dicembre vuole una verifica complessiva prima del 31/12; anche per l'Investment Policy Statement (IPS), il cruscotto patrimoniale e quello grafico del piano. È la skill di orchestrazione: non ricalcola le proiezioni delle altre, le richiama e le sintetizza in un quadro unico con azioni prioritizzate e un report. Si appoggia a `it-pianificazione` e `it-pianificazione-autonomi` (gap previdenziale), `it-pianificazione-obiettivi` (avanzamento), `it-tax-optimization` (minusvalenze di fine anno) e `it-rebalance` (deriva dell'allocazione). NON è consulenza finanziaria, fiscale o previdenziale: rinvia a un professionista abilitato."
metadata:
  version: "0.16"
---

# Revisione periodica personale

Questa è la skill di **sintesi** del plugin: il direttore d'orchestra. Le altre cinque skill sono motori analitici, ognuno bravissimo a rispondere a **una** domanda (quanto prenderò di pensione, come sto sugli obiettivi, dove compensare le minusvalenze, come ribilanciare). Questa skill risponde alla domanda che le tiene insieme: **"alla luce dell'insieme, cosa faccio adesso?"**.

È l'adattamento, per chi gestisce i propri soldi, del workflow di revisione periodica del cliente (la `client-review` del plugin upstream): non si prepara un meeting con un consulente, si fa il punto della propria situazione.

Postura: **personale ed educativa**. Non è consulenza. La revisione mette ordine e propone azioni; le decisioni e i casi specifici restano da verificare con un professionista (commercialista, consulente OCF).

## Quando si attiva

- L'utente vuole **fare il punto** complessivo: "rivediamo la mia situazione", "come sta andando il piano", "check-up annuale", "tiriamo le somme".
- È **fine anno fiscale** (novembre-dicembre) e vuole una verifica prima del 31/12 (qui la fiscalità ha priorità per via delle scadenze).
- Un **evento della vita** cambia il quadro (nuovo reddito, figlio, casa, eredità, passaggio dipendente↔P.IVA) e l'utente vuole rivedere tutto.

NON è il posto per una singola analisi verticale: se l'utente chiede solo "quanto prenderò di pensione" o solo "come ribilancio", usa la skill specifica. Questa entra quando serve la **visione d'insieme**.

## Dove lavorare

I dati personali e i file compilati vivono nella **cartella di lavoro** dell'utente (per esempio `~/piano-finanziario/`; se il plugin è stato installato con Claude Code, è quella scelta all'installazione: `${user_config.cartella_lavoro}`; se il segnaposto qui sopra non è stato sostituito, chiedila all'utente), mai dentro il plugin: la copia installata si sovrascrive a ogni aggiornamento. Regole:

- i modelli Excel si **copiano** nella cartella di lavoro e si compilano lì, mai in `assets/`: `${CLAUDE_SKILL_DIR}/assets/cruscotto-patrimoniale.xlsx`, `${CLAUDE_SKILL_DIR}/assets/tracker-secchielli.xlsx`, `${CLAUDE_SKILL_DIR}/assets/investment-policy-statement.xlsx`;
- gli script si lanciano dalla cartella di lavoro con il loro percorso nel plugin, e il file da leggere si passa sempre come argomento (`--help` elenca argomenti e opzioni): `python "${CLAUDE_SKILL_DIR}/assets/genera-ips.py" ips.docx --dati ips.json`, `python "${CLAUDE_SKILL_DIR}/assets/genera-cruscotto.py" --from alloc.json --from mc.json -o cruscotto.html`;
- gli output (JSON, CSV degli ordini, documenti) finiscono nella cartella di lavoro, mai nel plugin.

`${CLAUDE_SKILL_DIR}` è la cartella di questa skill: Claude Code lo sostituisce con il percorso reale quando carica la skill (anche quando la skill la carica un comando: i comandi sono alias e non lanciano script). Dipendenze degli script: Python 3.11 o successivo; `genera-ips.py` vuole python-docx (`pip install python-docx`), `genera-cruscotto.py` solo la libreria standard.

## Il workflow della revisione

La revisione segue un'agenda in cinque passi più uno facoltativo. Ai passi 1-2 fotografa; al passo 3 **richiama le altre skill** (non ne duplica la logica); ai passi 4-5 sintetizza e produce il report; al passo 6, se l'utente lo vuole, disegna il piano in un cruscotto grafico. Lo strumento `assets/cruscotto-patrimoniale.xlsx` raccoglie la parte quantitativa.

### 1. Fotografia (dove sono)
Patrimonio netto (attività per contenitore fiscale − passività), composizione, e allocazione complessiva per classe. Il cruscotto (fogli **Patrimonio** e **Allocazione**) la raccoglie. I contenitori fiscali richiamano `it-pianificazione-obiettivi/references/asset-location.md`.

### 2. Cosa è cambiato (dall'ultima volta)
Versamenti effettuati vs pianificati; andamento del periodo **separando il rendimento di mercato dai versamenti** (foglio **Andamento** del cruscotto — è l'errore più comune del fai-da-te, vedi `references/metodo-revisione.md`); eventi della vita; cambiamenti normativi rilevanti (es. nuova Legge di Bilancio).

### 3. Avanzamento per dominio (richiamando le altre skill)
- **Pensione** → `it-pianificazione` (dipendenti) o `it-pianificazione-autonomi` (P.IVA): il tasso di sostituzione proiettato è ancora in linea con l'obiettivo? C'è un **gap previdenziale**? Va aumentato il versamento al fondo pensione (verificando la deducibilità nel proprio regime)? Per il dipendente, qual è lo **spazio deducibile residuo** dell'anno: max(0, €5.300 − datore − dovuto − volontari già versati nell'anno), con il contributo del datore e quello minimo del lavoratore (il TFR non conta)? È il tetto fiscale dei volontari da versare ancora entro il 31/12, non un importo consigliato (foglio Complementare dell'Excel di `it-pianificazione`); per il forfettario la deduzione arriva solo fino agli altri redditi IRPEF (`it-pianificazione-autonomi`). Ciò che supera il plafond, o che il forfettario non deduce, va comunicato al fondo come non dedotto entro il 31/12 dell'anno dopo: senza comunicazione in uscita è tassato di nuovo, con una perdita del 9-15% su quella parte (23% se la posizione esce con un'anticipazione non sanitaria o un riscatto per altre cause).
- **Obiettivi** → `it-pianificazione-obiettivi`: ogni obiettivo è **on track**? La **probabilità di successo** (Monte Carlo) è ancora adeguata? Il **glide path** richiede de-risking quest'anno? Va aggiustato il versamento mensile? La deriva per obiettivo si legge nel `tracker-secchielli.xlsx`, se l'utente lo tiene. Chi usa l'aggiustamento dei target dal capitale umano (`/aggiustamento-target`) lo rifà con i JSON dell'anno, perché quello dell'anno prima non vale più; a chi non lo usa non si propone.
- **Fiscalità** → `it-tax-optimization`: ci sono **minusvalenze in scadenza** (finestra 4 anni) da usare entro il 31/12? Plusvalenze da compensare? Opportunità di **harvesting**? (A fine anno questo passo ha priorità per via delle scadenze.)
- **Allocazione** → `it-rebalance`: quanto è il **drift** rispetto al target? Va ribilanciato? Si può ribilanciare sfruttando le **minus in scadenza** per compensare le plus da vendita (coordinamento fiscale)? Con `composizione.csv` e il JSON dell'estratto, il **look-through** (`look-through-portafoglio.py --json`, it-pianificazione-obiettivi) dice cosa contengono gli ETF messi insieme: nel report i primi tre settori, paesi e regioni con la copertura, la quota in euro (`quota_euro`, sulla parte coperta dalle valute), la quota dei primi dieci titoli (un minimo) e le posizioni senza composizione, da importare o compilare.

**La foto della revisione.** In ogni revisione completa, con i JSON appena scritti dagli script, salva i dati senza disegnare la pagina:
```bash
python "${CLAUDE_SKILL_DIR}/assets/genera-cruscotto.py" --from alloc.json --from glide.json … --solo-dati --archivia --json bundle.json
```
`--archivia` scrive `revisioni/cruscotto-AAAA-MM-GG.json` nella cartella di lavoro, con gli importi veri; un secondo lancio nello stesso giorno sovrascrive la foto del giorno e lo script lo dice. Non disegna e non pubblica nulla.

**Il confronto si decide prima di archiviare.** Guarda in `revisioni/` (se esiste) se c'è una foto `cruscotto-AAAA-MM-GG.json` con data precedente a oggi. Se c'è, questa revisione ha una precedente: aggiungi `--precedente revisioni/` a questo comando e a quello del passo 6. Se non c'è (prima revisione, o solo la foto di oggi di un lancio precedente), non aggiungerlo in nessuno dei due. La scelta si fa una volta qui e si riusa al passo 6: dopo questo passo la cartella non è mai vuota, quindi non si ridecide guardandola.

Se il comando con `--precedente` termina con un errore, non ha scritto nulla (lo script legge la precedente prima di scrivere): riporta all'utente ciò che dice l'errore (foto illeggibile, che lo script nomina senza ripiegare su una più vecchia; versione anonimizzata, i cui numeri sono riscalati; nessuna foto precedente a oggi), poi **rilancia senza `--precedente`** perché la foto di oggi sia salvata comunque. Non cancellare né rinominare foto di tua iniziativa.

### 4. Azioni prioritizzate
Si raccolgono le azioni emerse e si **ordinano**, secondo la logica di `references/metodo-revisione.md`:
1. **Scadenza** prima di tutto (minus in scadenza al 31/12, versamento fondo pensione entro il 31/12 per la deduzione, comunicazione al fondo dei contributi non dedotti dell'anno precedente entro il 31/12).
2. **Impatto strutturale** poi (gap previdenziale, obiettivo a rischio): agire presto vale più che agire tanto.
3. **Manutenzione** infine (ribilanciamento entro le bande, de-risking del glide path).

Il valore della sintesi sono le **azioni cross-dominio** che risolvono più cose insieme: ribilanciare a fine anno usando le minus in scadenza; indirizzare il versamento annuale dove rende di più (fondo pensione deducibile se c'è gap, o classe sottopesata per ribilanciare tramite i flussi senza realizzare plus); coordinare il de-risking di un obiettivo con l'harvesting. Vedi `references/metodo-revisione.md` per gli esempi.

### 5. Report
Si produce il **report della revisione** come deliverable (vedi Formato output). È il pezzo che nessuna singola skill produce: la fotografia, i progressi e le azioni in un documento unico.

Se hai fatto il confronto al passo 3, le variazioni delle grandezze calcolate dagli script (indicatori, pesi delle classi, pensione, capitale umano, picco del fabbisogno di protezione, zainetto, obiettivi) si riportano da `confronto` del bundle, senza rifare le sottrazioni. Gli importi sono nominali, ognuno alla data della sua revisione: dillo. Il patrimonio netto non viene da uno script: la sua variazione resta il confronto tra i due valori che l'utente ha scritto. Versamenti, eventi e novità normative restano la raccolta del passo 2. Se lo script o la pagina dicono che la revisione precedente viene da un'altra versione del plugin, riportalo nel report: parte delle differenze può venire da dati normativi e metodi aggiornati. Il capitale umano non si confronta se `confronto.nucleo_cambiato` è vero (tra le due revisioni è cambiato il numero dei redditi del nucleo, `n_persone`): le sue voci non sono in `confronto.voci`, e nel report lo dici invece di sottrarre i valori delle due revisioni. Allo stesso modo il picco del fabbisogno di protezione si confronta tra due anni solo se il perimetro non è cambiato: con `confronto.protezione_cambiata` vero (legame, persone a carico, numero delle persone o `prestazioni_inps`) le sue voci non ci sono, e nel report lo dici. Se una delle due revisioni non ha la sezione, non c'è niente da confrontare.

### 6. Cruscotto grafico
Passo facoltativo. Una pagina HTML con i grafici del piano: allocazione attuale contro target con le bande, probabilità e capitale finale degli obiettivi, glide path, pensione lorda e netta, capitale umano, fabbisogno di protezione, zainetto per scadenza, drift e ordini del ribilanciamento. I numeri vengono **solo** dai JSON che gli script scrivono con `--json` (quelli del «Contratto di input» più `ribilanciamento-multibroker.py --json`): la pagina li disegna, non li ricalcola, e tu non li riscrivi.

1. Dalla cartella di lavoro, lancia il generatore sui JSON **scritti dagli script con `--json`** (`--from` ripetibile, l'ordine non conta; quello di `importa-previdenza.py` si riconosce e si salta; `ponte-pensione.py` e `riscatto-laurea.py` entrano nella sezione Pensione; del look-through passano solo gli aggregati, mai le posizioni). Non passare i file di **input** che stanno nella stessa cartella: `piano.json` (il `--dati` del ribilanciamento), `capitale-umano.json` (il `--dati` del capitale umano), `protezione.json` (il `--dati` della protezione), `ips.json` (il `--dati` dell'IPS); nemmeno `bundle.json` e le foto in `revisioni/`, che sono bundle del cruscotto (lo script li salta: una revisione precedente si passa con `--precedente`):
   ```bash
   python "${CLAUDE_SKILL_DIR}/assets/genera-cruscotto.py" --from alloc.json --from glide.json --from mco.json \
       --from inps.json --from mc.json --from netto.json --from capitale-umano-out.json \
       --from broker.json --from ribilancia.json --from look-through.json \
       [--from protezione-esito.json --from ponte.json --from riscatto.json] -o cruscotto.html
   ```
   Dentro una revisione usa gli stessi JSON e lo stesso `--precedente revisioni/` deciso al passo 3 (o nessuno), senza `--archivia`: la foto è già salvata. La pagina ha allora la sezione «Rispetto alla revisione del …». Se al passo 3 `--precedente` ha dato errore e hai rilanciato senza, qui non rimetterlo. Se generi la pagina, completa o anonimizzata, in un giorno successivo a quello della revisione con gli stessi JSON, aggiungi `--data AAAA-MM-GG` con la data della revisione (quella della foto salvata al passo 3): senza, lo script prenderebbe come precedente la foto di questa stessa revisione e la pagina porterebbe la data sbagliata. Se lo script avvisa che tutte le grandezze sono identiche, è questo il caso; vale anche per una revisione rifatta pochi giorni dopo la precedente, e allora indica la foto con cui confrontare (`--precedente revisioni/cruscotto-AAAA-MM-GG.json`). Fuori da una revisione non c'è nessuna decisione presa: `/cruscotto` aggiunge `--precedente revisioni/` solo se la cartella ha una foto con data precedente a oggi, e non archivia, se l'utente non lo chiede.
   Se un JSON manca, dillo e genera il cruscotto con quelli che ci sono: le sezioni senza dati non compaiono. Gli errori fermano lo script con `ERRORE:`; secondo il messaggio:
   - «non è un output riconosciuto»: è un file di input o di un altro programma, toglilo dai `--from`;
   - «sono dello stesso tipo»: due file dello stesso script (per esempio `mc.json` al pensionamento e `mc-uscita.json` all'uscita anticipata): chiedi all'utente quale usare, non scegliere tu;
   - «serie storica propria»: è una prova di robustezza fatta con `--set FILE_STORICO`, non un numero del piano; rilancia il Monte Carlo o il ponte con la serie di default, rigenera i JSON che lo leggono con `--from` (`netto-pensione.py` e `ponte-pensione.py` portano la stessa chiave) e passa quelli. Le foto archiviate prima di questo controllo (it-revisione 0.13 o precedenti) e i JSON di allora non hanno sempre il segno: se una revisione passata usava una serie propria, non usarla come `--precedente`;
   - «manca …»: il JSON viene da una versione precedente dello script; rigeneralo con lo script, non correggerlo a mano;
   - errore su `--precedente`: una foto illeggibile (lo script la nomina e non ripiega su una più vecchia), una versione anonimizzata (numeri riscalati) o nessuna foto precedente a oggi; dillo all'utente e genera la pagina senza il confronto, oppure, se la foto illeggibile non è quella che serve, indica il file di una foto buona (`--precedente revisioni/cruscotto-AAAA-MM-GG.json`); non togliere né rinominare foto di tua iniziativa;
2. Comunica il percorso del file e le sezioni incluse (le stampa lo script). Se lo script o la pagina avvisano che la revisione precedente viene da un'altra versione del plugin, riportalo: parte delle differenze può venire da dati normativi e metodi aggiornati. Il file resta nella cartella di lavoro e si apre nel browser con un doppio clic, anche offline.
3. **Chiedi sempre** se pubblicarlo come Artifact, con questa informazione: la pagina va su claude.ai e contiene importi, età, proiezioni del piano e i nomi che l'utente ha dato a obiettivi e broker, oltre ai nomi dei file di origine; resta privata finché l'utente non la condivide; si può cancellare. Le singole posizioni dell'estratto (ISIN, descrizioni) non ci sono. **Senza un sì esplicito non pubblicare.**

   Se l'utente vuole mostrare la pagina ad altri (un consulente, un familiare), non proporre quella completa: genera la **versione anonimizzata** con gli stessi `--from`, `--anonimo` e gli stessi `--precedente` e `--data` di sopra, se ci sono (senza `--archivia`: l'archivio tiene gli importi veri); scrive `cruscotto-anonimo.html`, e proponi di pubblicare quella. Lo script rifiuta anche, con `--precedente`, una revisione precedente fatta sui dati d'esempio (capitale umano, protezione o piano di ribilanciamento con `dati_esempio`): togli `--precedente` o indica un'altra foto. Si genera dai JSON calcolati sui dati dell'utente: un importo lasciato al valore di default di uno script o preso dai dati d'esempio è pubblico, e accanto all'indice rivela il fattore, cioè tutti gli altri importi (lo script rifiuta il piano di ribilanciamento, il capitale umano e il fabbisogno di protezione d'esempio; dalla pagina anonimizzata toglie anche il conto fiscale della protezione, perché premio e detrazione ridarebbero la scala in euro). Indici e quote portano solo le cifre che la pagina mostra: a piena precisione il rapporto tra due importi al centesimo restituirebbe la base dell'indice. La richiesta di conferma non usa la frase sugli importi: dice che la pagina non ha più gli importi in euro (diventano un indice: la base, di norma il capitale allocato, la dichiarano la testata della pagina e la riga «Versione anonimizzata: …» che lo script stampa, e tu citi quella), i nomi di obiettivi e broker («Obiettivo 1…», «Broker A…»), i nomi dei file di origine, avvisi della fiscalità, note degli ordini, motivi del drift, il tipo degli obiettivi, gli importi e tassi lordi della pensione (con il target e la probabilità del target, e il costo permanente del ponte) e gli importi del riscatto; che restano visibili età, anni, percentuali e probabilità, quote, settore del lavoro, priorità e profili degli obiettivi (un profilo scritto a mano fuori dal modello diventa «Profilo A…»), aggregati del look-through e i nomi delle classi come li ha scritti l'utente; e il limite: chi conosce già un importo ricava gli altri, e dai rapporti rimasti si può stimare l'ordine di grandezza del reddito. Riduce l'esposizione, non la annulla. Si pubblica solo dopo un sì esplicito, come per la pagina completa.
4. Se l'utente dice sì:
   - in **Claude Code**, pubblica con lo strumento Artifact il file `cruscotto.html` (o `cruscotto-anonimo.html`) così com'è, senza riscriverlo;
   - in **claude.ai** e in **Cowork**, crea un artifact HTML con il contenuto del file, copiato senza modifiche;
   - se l'ambiente non ha un modo di creare artifact, dillo e lascia il file locale.
   Per aggiornare il cruscotto dopo una nuova revisione si rilanciano gli script e il generatore. Ogni versione ha il suo Artifact: la pagina completa non si pubblica **mai** su un Artifact nato dalla versione anonimizzata (il suo link può essere già stato condiviso), né la versione anonimizzata su quello della pagina completa; se non è certo quale dei due stai aggiornando, chiedi all'utente.
5. Se l'utente dice no, basta il file locale.

## Formato output

Report in markdown, cinque sezioni che ricalcano il workflow. C'è un **template precompilato** pronto da riempire in `assets/template-revisione.md`: usarlo come scheletro garantisce che il report sia completo e coerente di anno in anno.

1. **Fotografia**: patrimonio netto, composizione per contenitore, allocazione per classe, rendimento del periodo (con la decomposizione mercato/versamenti, in termini reali).
2. **Cosa è cambiato**: versamenti vs piano, drift, eventi, novità normative.
3. **Avanzamento per dominio**: pensione (gap), obiettivi (on track / probabilità), fiscalità (minus in scadenza), allocazione (drift) — sintetizzati, ciascuno con il rinvio alla skill di dettaglio.
4. **Azioni prioritizzate**: lista ordinata (scadenza → impatto → manutenzione), evidenziando le azioni cross-dominio. Per ciascuna: cosa, perché, entro quando. Riportarle anche nel foglio **Azioni** del cruscotto (tracker).
5. **Prossima revisione**: quando rifare il punto (annuale + mini-revisione fiscale di fine anno).

### Disclaimer (obbligatorio in fondo)

> **Disclaimer**: questa revisione ha finalità informative di organizzazione personale. Non costituisce consulenza finanziaria, fiscale o previdenziale. Sintetizza le proiezioni degli strumenti del piano, che dipendono dalle ipotesi inserite e non sono garanzie. Le aliquote, le regole previdenziali e fiscali e i coefficienti cambiano con le Leggi di Bilancio annuali. Per le decisioni di investimento, la dichiarazione dei redditi e i casi specifici, consultare un professionista abilitato (commercialista, consulente finanziario OCF).

## Lo strumento: il cruscotto patrimoniale

`assets/cruscotto-patrimoniale.xlsx` raccoglie la parte quantitativa della revisione. Un foglio Leggimi con istruzioni e limiti, poi sei fogli:

- **Patrimonio**: attività per contenitore fiscale (dossier, fondo pensione, conto deposito, liquidità, polizze, immobili, cripto) meno passività → patrimonio netto e composizione.
- **Allocazione**: per classe (azionario, obbligazionario, liquidità, immobiliare, alternativi), % attuale vs target, **drift** e segnale di ribilanciamento oltre la soglia della **regola 5/25** (la minore tra la banda assoluta e il 25% del target della classe, come in `it-rebalance`).
- **Andamento**: la decomposizione del periodo — **rendimento di mercato separato dai versamenti**, rendimento money-weighted semplificato (Dietz) e rendimento **reale** al netto dell'inflazione. È il foglio che impedisce di scambiare i versamenti per rendimento. Sotto, i **costi dell'anno** (bollo, commissioni e Tobin tax, TER medio ponderato, ISC del fondo pensione) a scopo di confronto: il rendimento calcolato sui valori di mercato li incorpora già, quindi non vanno sottratti di nuovo.
- **Sintesi**: avanzamento di obiettivi (capitale attuale vs target, probabilità Monte Carlo, **priorità** e stato rispetto alla soglia della priorità: 85% essenziali, 75% importanti, 60% desiderabili) e pensione (tasso di sostituzione proiettato vs obiettivo, gap), da compilare tirando i numeri dagli strumenti dedicati.
- **Azioni**: il tracker delle azioni emerse dalla revisione (azione, dominio, priorità, scadenza, stato), con la legenda della logica di prioritizzazione. È il ponte tra il report e l'esecuzione.
- **Rendimento TWR**: il **time-weighted return** della strategia (rendimenti dei sotto-periodi tra un flusso e l'altro, incatenati), affiancato al **money-weighted esatto** (XIRR) sugli stessi dati. La differenza tra i due è l'effetto del timing dei versamenti; il TWR è il numero da confrontare con un benchmark. Si compila una riga per data di rilevazione (valore + flusso netto), dall'alto e senza righe vuote, fino a 120 righe: il riepilogo legge da solo l'ultima.

Excel e LibreOffice ricalcolano all'apertura: per controllare un file compilato basta aprirlo e cercare celle in errore (`#RIF!`, `#VALORE!`). Chi ha installato il plugin da marketplace o dal repository (non lo zip per Cowork, che non contiene `scripts/`) può anche ricalcolarlo da riga di comando con `python "${CLAUDE_PLUGIN_ROOT}/scripts/ricalcola-excel.py" <file>`, in locale italiano e con l'elenco delle celle in errore; serve LibreOffice. Il cruscotto **non ricalcola** le proiezioni: le sintetizza in un quadro unico.

### I dati dell'IPS: `--dati ips.json`

`genera-ips.py` prende i dati del caso da un JSON nella cartella di lavoro (`--dati ips.json`), mai dal blocco `DATI` dentro lo script, che resta l'esempio; senza `--dati` lo script genera l'esempio e avvisa. Il JSON è un oggetto con le stesse chiavi del blocco `DATI` (le liste al posto delle tuple). Le chiavi del caso sono **obbligatorie** e vengono tutte dal JSON, mai dall'esempio: se ne manca una, o ha la forma sbagliata (un importo scritto come testo, una riga con un elemento in meno), lo script si ferma con `ERRORE:` e il nome della chiave. Sono facoltative solo le note, il broker e i testi di policy, che senza il JSON usano i default del plugin; una chiave ignota è un errore. Le chiavi:

| Chiave | Forma | Da dove |
|---|---|---|
| `investitore`, `capitale` (obbligatorie) | testo, numero | l'utente |
| `data`, `sottotitolo` | testo (vuoto = mese corrente), testo | facoltative |
| `profilo` (obbligatoria) | lista di `[etichetta, valore]` | l'utente (età, reddito, tolleranza, capacità di risparmio) |
| `obiettivi` (obbligatoria) | lista di `[nome, "orizzonte · tipo", "Profilo (% azioni)", target, capitale assegnato]` | pianificatore e `allocatore-capitale.py --json` (`obiettivi[].allocato`) |
| `obiettivi_nota`, `allocazione_nota` | testo | facoltative |
| `allocazione` (obbligatoria) | lista di `[classe, importo, quota %]` | `allocatore-capitale.py --json` (`aggregato`) |
| `glide_path` (obbligatoria) | lista di `[fase, anni, "da → a %", cosa succede]` | `glidepath-obiettivi.py --json` (`portafoglio`) |
| `versamenti`, `strumenti`, `previdenza` (obbligatorie) | liste di testi, o di `[classe, testo]` per gli strumenti | l'utente; la proiezione pensione per `previdenza` |
| `ribilanciamento`, `guardrail`, `revisione`, `fiscalita`, `checklist` | liste di testi | facoltative: senza, i default di policy del plugin |
| `broker` | `null` oppure `{"nome": …, "sezioni": [[titolo, testo], …]}` | facoltativa, Appendice B |

### Contratto di input: da dove viene ogni numero

Ogni cella di input del cruscotto ha una fonte precisa. Dove la fonte è uno script, lanciarlo con `--json FILE` dalla cartella di lavoro e leggere dal file i campi indicati; il resto viene dagli estratti. Le celle sono quelle del foglio consegnato.

| Dominio | Fonte (skill) | Campo del JSON o dell'estratto | Cella del cruscotto |
|---|---|---|---|
| Patrimonio | estratti di broker, fondo e banca (nessuno script) | saldi a oggi per contenitore; debiti residui | `Patrimonio!B6:B13`; `B17:B18` |
| Allocazione attuale | `importa-estratto-broker.py --json` (it-tax-optimization), più fondo e liquidità | `posizioni[].valore`, sommati per classe (lo script dà la categoria fiscale, la classe la assegni tu) | `Allocazione!B5:B9` |
| Allocazione target | `allocatore-capitale.py --json` (it-pianificazione-obiettivi) | `aggregato.azioni`, `.obbligazioni`, `.liquidita` diviso `aggregato.totale` | `Allocazione!D5:D7` (`D8:D9` a mano) |
| Glide path | `glidepath-obiettivi.py --json` (it-pianificazione-obiettivi) | `portafoglio[anno]`, la quota azionaria aggregata dell'anno del piano | `Allocazione!D5`, se il target segue il calendario; `D6:D7` si riproporzionano sulle quote dell'allocatore perché il totale `D10` resti 100% |
| Andamento | estratti (nessuno script) | saldo iniziale e finale, versamenti netti; inflazione del periodo | `Andamento!B4:B6`; `B14` |
| Obiettivi | `montecarlo-obiettivi.py --json` (it-pianificazione-obiettivi) | `obiettivi[].probabilita_successo`; `obiettivi[].gia` e `obiettivi[].target_oggi` (o le colonne F e B del pianificatore); `obiettivi[].priorita` | `Sintesi!E6:E9`; `B6:B9` e `C6:C9`; `G6:G9` |
| Pensione, dipendenti | `proiezione-inps.py --json` → `montecarlo-pensione.py --from --json` → `netto-pensione.py --from --json` (it-pianificazione) | `tasso_sostituzione_lordo.mediana` del Monte Carlo: INPS più fondo, lordo sulla RAL finale. L'obiettivo è il `target` dello stesso JSON, sulla stessa base lorda (per un obiettivo diverso si rilancia con `--set TASSO_SOSTITUZIONE_TARGET=…`). Il netto (`scenari[nome="mediana"].tasso_sostituzione_netto`, e `P10` per la lettura prudente) va nel report come misura del tenore di vita, mai in B12 contro un obiettivo lordo; `tasso_sostituzione_lordo_vs_ral_finale` della proiezione è la sola quota pubblica e non va in B12 | `Sintesi!B12`; `B13` |
| Pensione, autonomi | `proiezione-pensione-autonomi.xlsx`, foglio Riepilogo (nessuno script) | `Riepilogo!B13`, «Tasso di sostituzione — totale» (non la B12, che è la sola obbligatoria), lordo; l'obiettivo sulla stessa base | `Sintesi!B12`; `B13` |
| Fiscalità | `importa-estratto-broker.py --json` | `analisi.per_broker[broker].zainetto_in_scadenza` e `.plus_realizzabili_a_costo_zero` | foglio `Azioni`, righe di scadenza al 31/12 (nessuna cella numerica) |
| Capitale umano | `capitale-umano.py --json` (it-pianificazione-obiettivi), con `--composizione` da `importa-composizione-etf.py` per il settore | `esposizione_finanziaria` contro `esposizione_totale`; `settore.quota_settore_fin` e `settore.sovrappeso` se c'è la composizione; `eta_sorpasso` con `stato_sorpasso` (`gia_superato`, `entro_la_proiezione`, `non_prima_della_fine`); i valori sono del nucleo quando `n_persone` è 2 (le voci del bilancio portano «(persona N)», le età sono quelle della persona 1) | report, nessuna cella: è una lente, non un target |
| Look-through | `look-through-portafoglio.py --json` (it-pianificazione-obiettivi), con `--composizione` e `--posizioni` dal `--json` di `importa-estratto-broker.py` | `settori[]`, `paesi[]`, `regioni[]`, `valute[]` e `titoli[]` (`nome`, `peso` sulla parte coperta) con `copertura` accanto; `quota_euro` (peso dell'euro sulla parte coperta dalle valute, `null` se nessuna posizione le ha); `quota_primi_titoli` (un minimo); `senza_composizione[]` per nome | report, nessuna cella: fotografia delle composizioni alla data dei file |
| Protezione | `fabbisogno-protezione.py --json` (it-pianificazione-obiettivi), salvato come `protezione-esito.json` (`protezione.json` è il suo `--dati`) | `persone[].morte.oggi.reddito_perso.fabbisogno` e `persone[].invalidita.oggi.reddito_perso.fabbisogno`, con la seconda misura in `oggi.bisogni.fabbisogno` (`bisogni` è `null` se le spese non sono dichiarate); di ogni evento `forma.picco`, `forma.eta_picco`, `forma.eta_esaurimento` e `forma.primo_anno_scoperto` (anni da oggi, `0` è quest'anno); `fisco.contribuenti[].detrazione` e `.detrazione_utilizzabile`. Un evento `null` non ha fabbisogno da calcolare | report, sezione 3: nessuna cella. Il capitale che mancherebbe non è un'indicazione a stipulare o cambiare una polizza, e non è consulenza |
| Confronto | `genera-cruscotto.py --precedente … --json` (it-revisione) | `confronto.voci[]` (`prima`, `ora`, `delta`) e `confronto.obiettivi[]` (`stato`, `probabilita`, `gia` accumulato, `versamento`: `versamento` è il versamento mensile con confidenza, non quello deterministico); il `delta` di una quota è una frazione, nel report si scrive in punti percentuali | report, sezioni 1-3: nessuna cella |

Un obiettivo con `coperto_oggi` vero nel JSON del Monte Carlo è una riserva permanente già piena: la sua `probabilita_successo` dice solo se resta al passo con l'inflazione, quindi nella sintesi si riporta come coperta e non entra nella probabilità minima degli essenziali (il cruscotto fa lo stesso).

Le chiavi dei JSON sono quelle scritte dagli script alla data di questa versione; `--help` di ogni script elenca anche le chiavi che legge con `--from`.

## Anti-pattern (NON FARE MAI)

- ❌ **Ricalcolare da zero** ciò che fanno le altre skill: la revisione le **richiama** e sintetizza. Per la proiezione pensionistica si usa `it-pianificazione`, non si rifà il calcolo qui.
- ❌ **Confondere versamenti e rendimento**: se il saldo è salito di €18.000 ma hai versato €9.000, non hai reso €18.000. Sempre la decomposizione (foglio Andamento).
- ❌ **Spingere a intervenire su un calo di mercato**: i cali fanno parte del piano. La revisione corregge la rotta su scadenze, gap e drift, non insegue il mercato. Una revisione settimanale è un anti-pattern.
- ❌ **Trattare i quattro domini come liste separate**: il valore è nelle azioni cross-dominio (ribilanciare usando le minus, versare dove rende di più). Cercarle sempre.
- ❌ **Ignorare le scadenze di fine anno**: a novembre-dicembre le minus in scadenza, il versamento al fondo pensione e la comunicazione dei contributi non dedotti hanno priorità operativa, vanno prima dell'impatto strutturale.
- ❌ **Promettere risultati o dare raccomandazioni di investimento personalizzate**: la revisione mette ordine e propone, ma rinvia al professionista per le decisioni.
- ❌ **Trasformare i numeri della protezione in una raccomandazione** di stipulare, cambiare o disdire una polizza: si riportano il fabbisogno, il capitale coperto e lo scoperto, e si dice che non è consulenza.
- ❌ **Pubblicare il cruscotto senza conferma**: un Artifact porta i dati del piano su claude.ai; si pubblica solo dopo un sì esplicito, ogni volta.
- ❌ **Calcolare con sottrazioni a mano** le variazioni di grandezze che vengono dagli script: si leggono da `confronto` del bundle (fa eccezione il patrimonio netto, che non viene da uno script).
- ❌ **Pubblicare la pagina completa quando l'utente vuole mostrarla ad altri**: per quello c'è la versione anonimizzata (`--anonimo`), e anche quella solo dopo un sì esplicito.
- ❌ **Ripubblicare la pagina completa su un Artifact nato dalla versione anonimizzata** (o il contrario): quel link può essere già condiviso. Ogni versione ha il suo Artifact; nel dubbio chiedi.
- ❌ **Scrivere a mano numeri nel cruscotto o modificare il template nel plugin**: i numeri vengono dai JSON degli script; se uno è sbagliato si rilancia lo script, e `cruscotto.html` si rigenera, non si edita.

## Riferimenti

- `references/metodo-revisione.md` — la cadenza (annuale + finestra fiscale di fine anno + revisione straordinaria per eventi), come misurare il rendimento senza ingannarsi (decomposizione mercato/versamenti, money-weighted vs time-weighted, rendimento reale), la logica di prioritizzazione e le azioni cross-dominio
- `references/investment-policy-statement.md` — l'**IPS personale**: la "costituzione" del portafoglio (obiettivi, profilo di rischio, allocazione target, bande di ribilanciamento, **regole nei drawdown**, politica di versamento e prelievo, vincoli fiscali, cadenza), con scheletro compilabile. È il riferimento da cui la revisione misura gli scostamenti
- `assets/investment-policy-statement.xlsx` — l'IPS come **foglio compilabile**: le nove sezioni con celle da riempire, le **bande di ribilanciamento calcolate da sé** dai target con la regola 5/25, il controllo che i target sommino a 100%, e drawdown/vincoli fiscali precompilati con default
- `assets/cruscotto-patrimoniale.xlsx` — il cruscotto quantitativo (Patrimonio, Allocazione, Andamento, Sintesi, Azioni, Rendimento TWR)
- `assets/tracker-secchielli.xlsx` — il monitoraggio goals-based: secchielli e anno del piano (Impostazioni), calendario del glide path incollato da `glidepath-obiettivi.py` (Glide), posizioni assegnate a secchiello e classe con tendine (Posizioni), effettivo contro target per secchiello e aggregato con semaforo sulle bande 5/25 (Controllo), registro dei versamenti; si compila nella cartella di lavoro e si rilegge al passo 3
- `assets/genera-ips.py` — l'IPS in Word: copertina, 12 sezioni, appendici con la checklist e il broker; la nota di rischio viene dalla quota azionaria; i dati del caso arrivano da `--dati ips.json` (vedi «I dati dell'IPS»), senza il documento è l'esempio e lo dice in copertina
- `assets/genera-cruscotto.py` — il **cruscotto grafico**: legge i `--json` degli script del piano (`--from`, ripetibile), ne riconosce il tipo dalle chiavi e scrive una pagina HTML autosufficiente con i grafici; `--json` scrive anche i dati che finiscono nella pagina (vedi «Cruscotto grafico»); `--archivia` e `--solo-dati` salvano la foto di ogni revisione in `revisioni/` senza disegnare la pagina, `--precedente` la confronta con la revisione precedente, `--anonimo` scrive la versione da mostrare ad altri (importi in indice, senza i nomi di obiettivi e broker; che cosa resta visibile e il limite sono al passo 6)
- `assets/cruscotto.html` — il template della pagina, fisso: HTML, CSS e JavaScript senza risorse esterne; non si modifica, lo usa `genera-cruscotto.py`
- `assets/template-revisione.md` — il **template del report** di revisione, scheletro markdown precompilato da riempire (le cinque sezioni + disclaimer)
- **Orchestra** (non duplica) le altre skill del plugin:
  - `it-pianificazione` / `it-pianificazione-autonomi` — il gap previdenziale e il fondo pensione
  - `it-pianificazione-obiettivi` — avanzamento, probabilità (Monte Carlo) e glide path degli obiettivi
  - `it-tax-optimization` — minusvalenze in scadenza, harvesting, il coordinamento di fine anno
  - `it-rebalance` — deriva dell'allocazione e ribilanciamento tax-aware (e `coordinamento-zainetto.md` per l'integrazione con la fiscalità)
