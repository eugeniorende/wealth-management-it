# Revisione periodica — [Anno]

> Data della revisione: [gg/mm/aaaa] · Periodo coperto: [da] → [a] · Prossima revisione: [quando]

*Template da compilare. Le parti tra [parentesi] vanno sostituite; le righe in corsivo sono promemoria di cosa inserire e si possono cancellare. Genera la parte quantitativa con il cruscotto (`cruscotto-patrimoniale.xlsx`) e tira l'avanzamento dei domini dagli strumenti delle skill specifiche: gli script con `--json` (`montecarlo-obiettivi.py`, `glidepath-obiettivi.py`, `allocatore-capitale.py`, la catena `proiezione-inps.py` → `montecarlo-pensione.py` → `netto-pensione.py`, `importa-estratto-broker.py`, `fabbisogno-protezione.py`) scrivono i campi che il contratto di input di `SKILL.md` associa a ogni cella del cruscotto.*

---

## 1. Fotografia — dove sono

**Patrimonio netto: € [valore]** ([variazione vs anno scorso] rispetto a € [valore precedente])

*La variazione del patrimonio netto è il confronto tra due valori che hai scritto tu (foglio Patrimonio): non viene da uno script.*

*Composizione per contenitore fiscale (dal foglio Patrimonio):*

| Contenitore | Valore | % del netto |
|---|---|---|
| Dossier titoli | € [—] | [—]% |
| Fondo pensione | € [—] | [—]% |
| Conto deposito / liquidità | € [—] | [—]% |
| [altro] | € [—] | [—]% |

**Allocazione complessiva** (dal foglio Allocazione): [—]% azionario / [—]% obbligazionario / [—]% liquidità / [—]% altro.

**Rendimento del periodo** (dal foglio Andamento): la variazione del saldo è stata di € [—], di cui **€ [—] di rendimento di mercato** e € [—] di versamenti. In percentuale (money-weighted): **[—]%** nominale, **[—]% reale** al netto dell'inflazione.

> *Promemoria: il rendimento è la parte di mercato, non l'intera variazione del saldo. Non confondere i versamenti col rendimento.*

**Costi dell'anno** (per confronto, già inclusi nel rendimento): bollo del dossier € [—] (0,2% del controvalore a fine periodo), commissioni e Tobin tax € [—], TER medio ponderato [—]%, ISC del fondo pensione [—]% contro l'ISC medio COVIP della stessa tipologia [—]%.

---

## 2. Cosa è cambiato — dall'ultima revisione

- **Rispetto alla revisione del [data]** (dal confronto del cruscotto): [le variazioni principali, con i numeri di `confronto`] *(alla prima revisione, senza confronto, togli questa riga; se la revisione precedente viene da un'altra versione del plugin, dillo: parte delle differenze può venire da dati normativi e metodi aggiornati)*
- **Versamenti**: ho versato € [—] contro i € [—] pianificati. [in linea / sotto / sopra]
- **Drift dell'allocazione**: [quali classi si sono spostate, di quanto]
- **Eventi della vita**: [variazioni di reddito, figli, casa, passaggio dipendente↔P.IVA, eredità… o "nessuno"]
- **Novità normative**: [Legge di Bilancio, aliquote, regole previdenziali… o "nessuna rilevante"]

---

## 3. Avanzamento per dominio

### Pensione *(da `it-pianificazione` / `it-pianificazione-autonomi`)*
Tasso di sostituzione proiettato: **[—]%** (obiettivo [—]%). Gap: **[—]**. [in linea / da colmare]

Fondo pensione: spazio deducibile residuo quest'anno **€ [—]** (max(0, €5.300 − datore − dovuto − volontari già versati nell'anno); per il forfettario fino agli altri redditi IRPEF; tetto fiscale, non importo consigliato). Contributi non dedotti dell'anno scorso da comunicare entro il 31/12: **€ [—]** (senza comunicazione, in uscita si perde il 9-15% di quella parte, il 23% con anticipazioni non sanitarie o riscatti per altre cause).

### Obiettivi *(da `it-pianificazione-obiettivi`)*

| Obiettivo | Capitale attuale | Target | % compl. | Prob. (MC) | Stato |
|---|---|---|---|---|---|
| [—] | € [—] | € [—] | [—]% | [—]% | [on track / da monitorare / a rischio] |

Glide path: [qualche obiettivo richiede de-risking quest'anno? quale, di quanto]

### Capitale umano *(da `it-pianificazione-obiettivi`, Step 8; facoltativo)*

- Esposizione azionaria: patrimonio finanziario [—]% contro ricchezza totale [—]%
- Settore del lavoro nel portafoglio azionario: [—]% contro [—]% del mercato mondiale [sovrappeso sì/no]
- Età in cui il patrimonio finanziario supera il capitale umano: [—] (oppure «già superato» o «non prima della pensione»)
- Nota: è una lente per leggere il rischio complessivo, non un target; non cambia l'allocazione
- Aggiustamento dei target (solo per chi lo usa): rifatto con i JSON dell'anno, [—] punti (riga «Portafoglio») sul target del calendario, che resta [—]%; tetto [scattato sì/no], scoperti € [—], con la quota del lavoro a ±10 punti, punti prima del tetto da [—] a [—]

### Protezione *(da `it-pianificazione-obiettivi`, Step 9; facoltativo)*

*Una riga per persona ed evento; togli gli eventi senza fabbisogno da calcolare, dicendo perché.*

| Persona, evento | Fabbisogno oggi: reddito perso | Fabbisogno oggi: bisogni di chi resta | Picco del reddito perso (età) | Si azzera a | Primo anno scoperto |
|---|---|---|---|---|---|
| [persona 1, morte / invalidità] | € [—] | € [—] (oppure «spese non dichiarate») | € [—] ([—] anni) | [—] anni (oppure «non prima della pensione») | [da oggi / tra N anni / nessuno] |

- Detrazione dei premi utilizzabile, per contribuente: € [—] (solo chi paga premi; se `detrazione_utilizzabile` è `null` perché il reddito complessivo non è dichiarato, scrivi «non calcolabile: manca il reddito complessivo»)
- Picco rispetto alla revisione del [data]: [variazione di ogni voce, da `confronto`] *(con `confronto.protezione_cambiata` scrivi che il perimetro è cambiato e non sottrarre; alla prima revisione togli la riga)*
- Nota: è il capitale che mancherebbe secondo le ipotesi inserite, non un'indicazione a stipulare o cambiare una polizza; non è consulenza finanziaria, assicurativa o fiscale

### Fiscalità *(da `it-tax-optimization`)*
Minusvalenze in scadenza al 31/12: **€ [—]** (anno di formazione [—]). Plusvalenze compensabili realizzabili: € [—]. [opportunità di harvesting / nessuna scadenza imminente]

### Allocazione *(da `it-rebalance`)*
Drift massimo: [classe] a [+/−]%. [entro le bande / da ribilanciare]. Se da ribilanciare: si può sfruttare le minus in scadenza per compensare le plus da vendita?

---

## 4. Azioni prioritizzate

*Ordine: prima le scadenze, poi l'impatto strutturale, infine la manutenzione. Evidenzia le azioni cross-dominio (quelle che risolvono più cose insieme). Riporta queste righe anche nel foglio Azioni del cruscotto.*

| # | Azione | Dominio | Priorità | Entro quando |
|---|---|---|---|---|
| 1 | [—] | [cross-dominio / pensione / obiettivi / fiscalità / allocazione] | [scadenza / impatto / manutenzione] | [—] |
| 2 | [—] | [—] | [—] | [—] |
| 3 | [—] | [—] | [—] | [—] |

---

## 5. Prossima revisione

Prossima revisione completa: **[mese/anno]**. Mini-revisione fiscale di fine anno: **novembre-dicembre [anno]** (per le scadenze minus, il versamento al fondo pensione e la comunicazione dei contributi non dedotti entro il 31/12).

---

> **Disclaimer**: questa revisione ha finalità informative di organizzazione personale. Non costituisce consulenza finanziaria, fiscale o previdenziale. Sintetizza le proiezioni degli strumenti del piano, che dipendono dalle ipotesi inserite e non sono garanzie. Le aliquote, le regole previdenziali e fiscali e i coefficienti cambiano con le Leggi di Bilancio annuali. Per le decisioni di investimento, la dichiarazione dei redditi e i casi specifici, consultare un professionista abilitato (commercialista, consulente finanziario OCF).
