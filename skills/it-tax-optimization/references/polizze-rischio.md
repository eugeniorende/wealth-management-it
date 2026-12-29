# Polizze di rischio: detrazione dei premi e capitale incassato

Il fisco delle coperture per il caso morte, l'invalidità permanente e la non autosufficienza: quanto premio si detrae, chi lo detrae, che cosa succede quando il capitale arriva. Il conto lo fa `it-pianificazione-obiettivi/assets/fabbisogno-protezione.py`, dai premi che l'utente dichiara. Riguarda solo le polizze di **rischio**: quelle di investimento sono altrove. È uno strumento educativo: non è consulenza e non indica nessun prodotto.

Le citazioni sono doppie, fino al 2026 e dal 1° gennaio 2027 (`mappa-nuovo-tuir.md`): i valori non cambiano.

## Indice

- Quali premi si detraggono
- Chi detrae
- I tetti di premio
- Il conto, nell'ordine
- Oltre 75.000 euro: il tetto alle spese
- Oltre 120.000 e 200.000 euro
- Esempi
- Nel 730
- All'incasso
- Come dichiarare le coperture allo script
- Fonti e da verificare

## Quali premi si detraggono

Detrazione del **19%** (art. 15 c. 1 lett. f) TUIR; dal 2027 art. 14 c. 1 lett. o) D.Lgs. 117/2026) per i contratti stipulati o rinnovati dal 2001 (istruzioni del 730/2026) che coprono:

- il rischio di **morte**;
- il rischio di **invalidità permanente non inferiore al 5%**, da qualsiasi causa;
- il rischio di **non autosufficienza** negli atti della vita quotidiana, se l'impresa non può recedere dal contratto e la copertura dura quanto chiede il decreto 22/12/2000, di regola l'intera vita dell'assicurato (vedi sotto).

Regole che tagliano fuori un premio, o una sua parte:

- **Pagamento non tracciabile**: nessuna detrazione (art. 1 c. 679-680 L. 160/2019; dal 2027 art. 14 c. 2-3 D.Lgs. 117/2026).
- **Polizza mista**, con una parte di risparmio: si detrae solo la quota di premio del rischio, che la polizza indica (art. 13 c. 2 D.Lgs. 47/2000).
- **Invalidità coperta anche sotto il 5%**: si detrae solo la quota di premio dal 5% in su (guida 2026 dell'Agenzia delle Entrate).
- **Invalidità temporanea**, anche totale: il premio non si detrae (stessa guida, che cita la circolare 29/E/2001).

**Non autosufficienza, che cosa chiede il decreto 22/12/2000** (decreto del direttore generale del Dipartimento delle entrate, GU n. 303 del 30/12/2000; vale per i contratti dal 1/1/2001, art. 4). Gli atti della vita quotidiana sono: assumere alimenti, funzioni fisiologiche e igiene personale, deambulazione, indossare gli indumenti. È non autosufficiente anche chi non riesce a svolgerne uno, anche solo in parte, o ha bisogno di sorveglianza continuativa (art. 1). Il contratto è una polizza malattia o vita e copre l'intera vita dell'assicurato; per una polizza malattia bastano dieci anni con rinnovo obbligatorio per l'impresa a ogni scadenza, per una collettiva del datore almeno la durata del rapporto di lavoro. I premi si possono variare a intervalli non inferiori a cinque anni. Se c'è il riscatto si detrae solo il premio del rischio, indicato in polizza (art. 2).

I contratti stipulati o rinnovati fino al 2000 seguono regole diverse: vita e infortuni, durata di almeno cinque anni, nessun prestito nel periodo di durata minima (istruzioni del 730/2026).

## Chi detrae

Detrae chi paga ed è **contraente**, se contraente e assicurato coincidono. Se sono persone diverse serve un familiare **fiscalmente a carico** (art. 15 c. 2 TUIR; dal 2027 art. 14 c. 6 D.Lgs. 117/2026; circolare AdE 17/E/2006, risposta 4; guida 2026 dell'Agenzia).

| Contraente | Assicurato | Detrazione del contribuente |
|---|---|---|
| il contribuente | il contribuente | sì |
| il contribuente | un familiare a carico | sì |
| un familiare a carico | il contribuente | sì |
| un familiare a carico | un familiare a carico, lo stesso o un altro | sì |
| il contribuente | il coniuge **non** a carico | **no** |

L'ultima riga è il caso più comune in cui la detrazione si perde: due coniugi che lavorano, ciascuno contraente della polizza sulla vita dell'altro. Chi è il **beneficiario** non conta, salvo per il tetto di 750 euro.

La risposta 4 della circolare copre il familiare a carico assicurato e quello insieme contraente e assicurato; le righe con un familiare contraente e il contribuente assicurato, o con due familiari diversi, vengono dalla guida 2026. Nelle **polizze collettive** (del datore di lavoro, della banca con il mutuo) detrae l'assicurato che sostiene il premio, anche se il contraente è un altro (guida 2026, p. 3).

## I tetti di premio

Sono tetti annui di **premio**, non di detrazione, per **contribuente**: valgono per tutti i contratti insieme, anche quelli per i familiari a carico, e comprendono i premi già detratti dal datore in busta paga.

| Rischio | Tetto | Detrazione massima |
|---|---|---|
| Morte, invalidità permanente dal 5% | €530 | €100,70 |
| Morte, a tutela di persone con disabilità grave (art. 3 c. 3 L. 104/1992) | €750, compresi i €530 | €142,50 |
| Non autosufficienza | €1.291,14, compresi i due precedenti | €245,32 |

Il testo in vigore dal 2027 dice «persone con necessità di sostegno intensivo» al posto di «disabilità grave»; il rinvio alla L. 104/1992 resta.

## Il conto, nell'ordine

1. Premi ammessi (sezioni precedenti).
2. Tetti di premio: 530, 750, 1.291,14 euro.
3. Tetto alle spese detraibili, se il reddito supera 75.000 euro, solo per i contratti stipulati dal 1° gennaio 2025.
4. 19%.
5. Riduzione se il reddito supera 120.000 euro.
6. Taglio di 440 euro se supera 200.000 euro.
7. Capienza: la detrazione non supera l'IRPEF lorda; l'eccedenza si perde. Le detrazioni per lavoro o pensione vengono prima di quella dei premi: con un reddito basso la detrazione dei premi può essere in tutto o in parte inutilizzabile e il premio netto può essere pari al premio pagato. Lo script lo avvisa quando l'IRPEF lorda, meno la detrazione da lavoro a quel reddito (1.955 euro fino a 15.000, art. 13 c. 1 lett. a) e c. 3 lett. a) TUIR; dal 2027 art. 13 D.Lgs. 117/2026) e meno il 19% degli `altri_oneri_detraibili`, è sotto la detrazione; il numero non lo cambia, perché non conosce il tipo di reddito.

Per i passi 3, 5 e 6 il reddito complessivo è al netto dell'abitazione principale e delle sue pertinenze.

## Oltre 75.000 euro: il tetto alle spese

Dal 2025 chi ha un reddito oltre **75.000** euro detrae le spese solo fino a un importo massimo complessivo (art. 16-ter TUIR; dal 2027 art. 18 D.Lgs. 117/2026):

```
tetto = importo base × coefficiente
```

| Reddito | Importo base | 0 figli a carico (0,50) | 1 figlio (0,70) | 2 figli (0,85) | 3 o più, o uno con disabilità (1) |
|---|---|---|---|---|---|
| oltre 75.000, fino a 100.000 | €14.000 | €7.000 | €9.800 | €11.900 | €14.000 |
| oltre 100.000 | €8.000 | €4.000 | €5.600 | €6.800 | €8.000 |

- **Dentro**: i premi dei contratti stipulati **dal 1° gennaio 2025**, con le altre spese detraibili (per i lavori in casa conta la rata dell'anno).
- **Fuori** (art. 16-ter c. 4 e 5 TUIR; dal 2027 art. 18 c. 4 e 5 D.Lgs. 117/2026): i premi dei contratti stipulati **fino al 31 dicembre 2024**, le spese sanitarie, le somme investite in start-up e PMI innovative, gli interessi dei mutui e dei prestiti agrari contratti fino al 2024, le rate di spese sostenute fino al 2024. La circolare AdE 6/E/2025 aggiunge le detrazioni forfetarie.

**Se le spese superano il tetto, quali contare lo sceglie il contribuente** (circolare AdE 6/E/2025): può mettere per prime quelle con la detrazione più alta, come i lavori in casa al 50%. Il premio, al 19%, è allora tra gli ultimi, e può restare fuori del tutto. Lo script conta i premi **per ultimi**, nel posto che lasciano gli `altri_oneri_detraibili`: la detrazione che stampa è quanto il premio **aggiunge** a quella delle altre spese. È una convenzione, ed è la più prudente; un avviso dà anche la detrazione con i premi contati per primi. Tra spese al 19% l'ordine non cambia il totale: contare prima il premio toglie posto a un'altra.

## Oltre 120.000 e 200.000 euro

- Oltre **120.000** euro la detrazione si moltiplica per (240.000 − reddito) / 120.000 e a **240.000** euro è zero (art. 15 c. 3-bis, 3-ter e 3-quater TUIR; dal 2027 art. 14 c. 8, 9 e 10 D.Lgs. 117/2026). I premi non sono tra gli oneri esentati.
- Oltre **200.000** euro, dal 2026, il totale delle detrazioni al 19%, spese sanitarie escluse, scende di **440 euro** (art. 16-ter c. 5-bis TUIR, introdotto dalla L. 199/2025; dal 2027 art. 18 c. 6 D.Lgs. 117/2026). È un taglio unico sul totale: lo script lo segnala e non lo attribuisce ai premi.

## Esempi

- **Premio di €800, caso morte, reddito di €40.000**: contano €530, detrazione €100,70, costo netto €699,30. I €270 oltre il tetto non danno nulla.
- **Premio di €400, più €300 già detratti dal datore**: restano 530 − 300 = €230 di tetto, detrazione €43,70.
- **Premio di €530, contratto del 2025, reddito di €80.000, nessun figlio, €7.000 di altre spese**: il tetto è €7.000 e le spese sono €7.530. Le altre spese lo riempiono: il premio non aggiunge detrazione e costa €530 netti (contato per primo darebbe €100,70, al posto di altre spese). Con €6.800 di altre spese restano €200 di posto: detrazione €38,00, costo netto €492,00. Con lo stesso contratto stipulato nel 2024 sarebbe €100,70 in ogni caso.
- **Premio di €530, reddito di €180.000, contratto del 2024**: 100,70 × (240.000 − 180.000) / 120.000 = €50,35.

## Nel 730

Righi da **E8 a E10** del quadro E, con il codice che dipende dal rischio e dalla data del contratto (istruzioni del 730/2026):

| Rischio | Contratti fino al 2024 | Contratti dal 2025 |
|---|---|---|
| Morte, invalidità permanente | 36 | 51 |
| Morte, a tutela di persone con disabilità grave | 38 | 52 |
| Non autosufficienza | 39 | 53 |

La somma dei codici 36, 38, 51 e 52 non supera 750 euro; con 39 e 53 non supera 1.291,14. I premi che il datore ha già considerato sono nella Certificazione Unica, punti da 341 a 352, con gli stessi codici, e vanno compresi nell'importo. Servono la polizza, le quietanze e la prova del pagamento tracciabile (guida 2026).

## All'incasso

- **Capitale in caso di morte**: esente da IRPEF per la parte a copertura del rischio demografico (art. 34 ultimo comma DPR 601/1973, invariato dal 2027). Una temporanea caso morte è esente per intero; in una polizza mista la parte finanziaria è un reddito di capitale (circolare AdE 8/E/2016).
- **Successione**: le indennità dell'assicurazione spettanti per diritto proprio agli eredi sono fuori dall'attivo ereditario: art. 12 c. 1 lett. c) D.Lgs. 346/1990, dal 2027 art. 97 c. 1 lett. c) D.Lgs. 123/2025.
- **Invalidità permanente**: l'indennizzo non è reddito (art. 6 c. 2 TUIR; dal 2027 art. 6 c. 2 D.Lgs. 117/2026).
- **Diaria per inabilità temporanea** che sostituisce un reddito: è imponibile, nella stessa categoria del reddito sostituito (stesso comma).
- **Creditori**: le somme dovute dall'assicuratore non si possono pignorare né sequestrare; per i premi pagati restano le azioni di creditori ed eredi (art. 1923 c.c.).

## Come dichiarare le coperture allo script

Le chiavi del blocco `coperture` che cambiano il conto:

| Chiave | Che cosa scrivere |
|---|---|
| `contraente` | 1 o 2, chi detrae; se il contratto è intestato a un familiare a carico, la persona di cui è a carico; in una polizza collettiva, l'assicurato che sostiene il premio |
| `premio_annuo` | quello che paga il contraente, **senza** la parte trattenuta e già detratta dal datore |
| `premio_detratto_dal_datore` | il premio già detratto in busta paga: è **in più** rispetto a `premio_annuo` e occupa il tetto per primo |
| `quota_premio_rischio` | la quota detraibile del premio (tra 0 e 1): polizze miste, invalidità coperta anche sotto il 5% |
| `invalidita_minima` | il grado minimo coperto; sotto 5 lo script non ammette il premio. Se la polizza separa il premio dal 5% in su, scrivere 5 e la quota in `quota_premio_rischio` |
| `stipulata_dal_2025` | la data del contratto decide se il premio entra nel tetto alle spese |
| `tutela_disabilita_grave` | alza il tetto a 750 euro solo per il caso morte |

Per il contribuente, `altri_oneri_detraibili` è la spesa dell'anno che entra nel tetto oltre 75.000 euro: **senza** quelle elencate sopra come «fuori» (spese sanitarie, investimenti in start-up e PMI innovative, detrazioni forfetarie, mutui e prestiti fino al 2024, rate di spese fino al 2024).

Due ordini che la norma non fissa e lo script sì: se i premi superano il tetto di 530, 750 o 1.291,14 euro entrano prima quelli con il tetto più basso, e a parità di tetto i contratti di prima e dal 2025 in proporzione. Un avviso lo dice quando un altro ordine cambierebbe il risultato.

## Fonti e da verificare

Fuori dal marcatore:

- **440 euro e contratti fino al 2024**: il testo non li esclude dal taglio; anche le istruzioni in bozza del 730/2027 e di Redditi PF 2027 escludono solo le spese sanitarie. Nessun documento nomina espressamente i contratti fino al 2024; le istruzioni definitive non sono uscite al 29/12/2026.
- **Legge di bilancio 2027**: non pubblicata al 29/12/2026.

*Rischi ammessi, tetti, contraente e assicurato, tracciabilità, riduzioni per reddito, tetto alle spese, codici e righi, trattamento all'incasso, con le norme dal 2027: Normattiva; istruzioni del 730/2026 e guida «Premi di assicurazione» 2026; circolari AdE 17/E/2006, 8/E/2016 e 6/E/2025; requisiti delle polizze di non autosufficienza sul decreto 22/12/2000 in Gazzetta Ufficiale. Riga per riga, con gli indirizzi letti: `docs/sviluppo/revisioni/verifica-fonti-ondata-4.md` — Verificato: 2026-12.*
