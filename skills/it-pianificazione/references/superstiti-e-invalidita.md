# Pensione ai superstiti e pensione di inabilità

Che cosa paga l'INPS se chi porta un reddito muore o non può più lavorare. Sono le prestazioni che `it-pianificazione-obiettivi/assets/fabbisogno-protezione.py` sottrae al fabbisogno; qui ci sono le regole, i valori del 2026 e quello che lo script semplifica. Le norme di questa pagina non sono toccate dai testi unici in vigore dal 2027, salvo quelle fiscali, citate due volte. È uno strumento educativo: non è consulenza, e l'importo certo lo dà solo l'INPS.

## Indice

- Pensione ai superstiti: a chi spetta
- Requisito contributivo
- Quanto spetta
- Cumulo con i redditi di chi la riceve
- Pensione di inabilità
- Assegno ordinario di invalidità
- Gestione Separata
- Fisco
- Fondo pensione e TFR
- Che cosa semplifica lo script
- Regimi fuori perimetro
- Fonti e da verificare

## Pensione ai superstiti: a chi spetta

Si chiama **di reversibilità** se chi muore era già in pensione, **indiretta** se era ancora un assicurato. Per chi lavora conta la seconda.

| Chi resta | Spetta | Fino a quando |
|---|---|---|
| Coniuge, o parte dell'unione civile (art. 1 c. 20 L. 76/2016) | sì | a vita; con un nuovo matrimonio cessa e si riceve una volta sola l'importo di due annualità (art. 3 D.Lgs. Lgt. 39/1945) |
| Coniuge separato | sì; con addebito della separazione, solo se il tribunale gli ha riconosciuto un assegno di mantenimento (circolare INPS 185/2015) | come sopra |
| Coniuge divorziato | sì, se titolare dell'assegno di divorzio, non risposato e con il rapporto assicurativo di chi muore iniziato prima della sentenza (art. 9 L. 898/1970) | come sopra; se c'è anche un nuovo coniuge le quote le fissa il tribunale |
| **Convivente di fatto** | **no** | il testo elenca il solo coniuge (Corte cost. 461/2000); la L. 76/2016 sulle convivenze non prevede questa pensione |
| Figli minori | sì | 18 anni |
| Figli studenti a carico che non lavorano | sì | 21 anni a scuola, 26 all'università entro la durata legale del corso |
| Figli inabili a carico | sì | senza limite di età |
| Genitori a carico, oltre 65 anni e senza pensione | solo se mancano coniuge e figli | — |
| Fratelli celibi e sorelle nubili, inabili, a carico e senza pensione | solo se mancano anche i genitori | — |

I figli di una coppia convivente hanno gli stessi diritti di quelli di una coppia sposata: a mancare è la sola quota del partner.

Norma: art. 13 RDL 636/1939, sostituito dall'art. 22 L. 903/1965.

## Requisito contributivo

Alla data della morte servono **15 anni** di assicurazione e contribuzione, oppure **5 anni, di cui almeno 3 nel quinquennio precedente** (circolare INPS 185/2015). Sotto questa soglia la pensione non spetta; può spettare un'indennità una tantum (nel sistema contributivo, art. 1 c. 20 L. 335/1995).

## Quanto spetta

La base è la pensione che sarebbe spettata a chi muore: montante contributivo per coefficiente di trasformazione alla sua età. Sotto i **57 anni** si usa il coefficiente dei 57 anni (art. 1 c. 14 L. 335/1995), 4,153% nel biennio 2027-2028: è il valore di `COEFF_VIGENTI` in `it-pianificazione/assets/proiezione-inps.py`, che lo prende dal decreto direttoriale Min. Lavoro-MEF del 16/10/2026 (verificato lì). Non c'è nessuna maggiorazione per gli anni di lavoro mancanti: per questo la pensione indiretta di chi muore giovane è bassa. Nel sistema contributivo non c'è nemmeno l'integrazione al minimo (art. 1 c. 16 L. 335/1995).

| Superstiti | Quota della pensione |
|---|---|
| Coniuge solo | 60% |
| Coniuge e un figlio | 80% |
| Coniuge e due o più figli | 100% |
| Un figlio solo | 70% |
| Due figli soli | 80% |
| Tre o più figli soli | 100% |
| Genitori, fratelli e sorelle | 15% ciascuno |

Norma: art. 22 L. 903/1965; per il figlio solo, art. 1 c. 41 L. 335/1995.

**Esempio.** Montante di €300.000, morte a 45 anni: pensione di base 300.000 × 4,153% = €12.459 lordi l'anno. Al coniuge solo vanno €7.475,40; con un figlio minore, in tutto €9.967,20.

## Cumulo con i redditi di chi la riceve

Se il coniuge ha redditi propri la pensione si riduce (art. 1 c. 41 e Tabella F L. 335/1995). Le soglie sono multipli del trattamento minimo, €7.954,05 l'anno nel 2026 (€611,85 per 13 mensilità; valore provvisorio della circolare INPS 153/2025).

| Reddito del superstite, 2026 | Riduzione |
|---|---|
| fino a €23.862,15 (3 volte il minimo) | nessuna |
| oltre €23.862,15 | 25% |
| oltre €31.816,20 (4 volte) | 40% |
| oltre €39.770,25 (5 volte) | 50% |

- **Nessuna riduzione** finché tra i titolari c'è un figlio minore, studente o inabile, da solo o con il coniuge.
- La riduzione **non supera il reddito** che la provoca (Corte cost. 162/2022; circolare INPS 108/2023).
- **Salvaguardia**: chi supera di poco una soglia non può ricevere, tra reddito e pensione, meno di chi sta esattamente sulla soglia. Con una pensione di €10.000 e un reddito di €25.000 la riduzione del 25% lascerebbe €7.500; la salvaguardia porta a 23.862,15 + 10.000 − 25.000 = €8.862,15.
- **Quali redditi contano**: quelli soggetti a IRPEF, al netto dei contributi. Restano fuori TFR e anticipazioni, casa di abitazione, arretrati a tassazione separata e la stessa pensione ai superstiti (circolare INPS 185/2015).

## Pensione di inabilità

Spetta a chi è nell'**assoluta e permanente impossibilità di svolgere qualsiasi attività lavorativa** (art. 2 L. 222/1984), con 5 anni di contributi di cui 3 nell'ultimo quinquennio (art. 4). È incompatibile con qualsiasi lavoro e passa ai superstiti.

L'importo è più alto di quello della pensione indiretta, perché al montante si aggiunge una **maggiorazione** per gli anni che mancano ai **60 anni** di età, fino a un'anzianità complessiva di **40 anni** (art. 1 c. 15 L. 335/1995):

```
maggiorazione = anni mancanti × aliquota di computo × media delle basi degli ultimi 5 anni
pensione      = (montante + maggiorazione) × coefficiente (dei 57 anni, sotto quell'età)
```

L'aliquota di computo è il **33%** per i dipendenti (circolare INPS 180/1996); in Gestione Separata è quella vigente nella gestione quando decorre la pensione. La circolare INPS 184/2015 (§ 5.2.1) lo dice per la pensione di inabilità liquidata con il computo di contributi di altre gestioni; per chi ha la sola Gestione Separata è un'estensione.

**Esempio.** 40 anni, 15 di contributi, €100.000 di montante, RAL di €30.000: 20 anni × 33% × 30.000 = €198.000 di maggiorazione; pensione 298.000 × 4,153% = €12.375,94 lordi l'anno. Senza la maggiorazione sarebbero €4.153.

Se per lo stesso evento c'è una rendita INAIL, la pensione INPS si paga solo per la parte che la supera (art. 1 c. 43 L. 335/1995).

## Assegno ordinario di invalidità

È un'altra prestazione: spetta quando la capacità di lavoro, in occupazioni adatte, è ridotta **a meno di un terzo** (art. 1 L. 222/1984), con lo stesso requisito contributivo. Dura tre anni, è rinnovabile e dopo tre riconoscimenti di fila è confermato automaticamente, salvo revisione. È compatibile con il lavoro, con una riduzione del 25% se il reddito da lavoro supera 4 volte il trattamento minimo annuo e del 50% oltre 5 volte (art. 1 c. 42 e Tabella G L. 335/1995), e **non** passa ai superstiti. Lo script non lo calcola: modella solo l'invalidità totale e permanente.

## Gestione Separata

Le prestazioni sono le stesse, con le regole della gestione dei commercianti (art. 1 DM 282/1996). Cambia l'**aliquota di computo**, cioè quanto finisce nel montante (circolare INPS 8/2026):

| Iscritto | Aliquota di computo 2026 |
|---|---|
| Professionista con partita IVA, senza altra copertura | 25% |
| Collaboratore iscritto in via esclusiva | 33% |
| Chi ha un'altra copertura obbligatoria o una pensione | 24% |

Il 33% ha eccezioni: i collaboratori dello sport dilettantistico e gli addetti alle corse ippiche hanno il **25%**, su metà dell'imponibile fino al 31/12/2027 (circolare INPS 8/2026, §§ 1.3.1 e 1.4).

Con `gestione: separata` lo script usa il **25%**, e lo dice in un avviso: per un collaboratore le prestazioni risultano più basse del vero. Il dettaglio dei contributi è in `it-pianificazione-autonomi/references/previdenza-gestione-separata.md`.

## Fisco

Le due pensioni sono imponibili IRPEF per chi le riceve, come tutte le pensioni, che la legge mette tra i redditi di lavoro dipendente: art. 49 c. 2 lett. a) TUIR (dal 2027 art. 51 c. 2 lett. a) D.Lgs. 117/2026). La quota di ciascun figlio è reddito del figlio, anche minore: non rientra nell'usufrutto legale dei genitori (istruzioni del 730/2026).

## Fondo pensione e TFR

- **Fondo pensione, morte**: la posizione è riscattata dagli eredi o dai soggetti designati dall'aderente, persone fisiche o giuridiche. Il convivente non è nominato: che si possa designare si ricava da questa formula. Se mancano gli uni e gli altri, in un fondo collettivo la posizione resta al fondo, in una forma individuale va a finalità sociali (art. 14 c. 3 D.Lgs. 252/2005).
- **Fondo pensione, invalidità**: riscatto totale se la capacità di lavoro scende sotto un terzo (art. 14 c. 2 lett. c).
- **Imposta sul riscatto**, in entrambi i casi: 15%, che scende di 0,30 punti l'anno oltre il quindicesimo di partecipazione, fino al 9%, al netto delle somme già tassate (art. 14 c. 4 D.Lgs. 252/2005; dal 2027 art. 259 c. 1 D.Lgs. 117/2026).
- **TFR in azienda, morte**: va al coniuge, ai figli e, se a carico, ai parenti entro il terzo grado e agli affini entro il secondo (art. 2122 c.c.). Il convivente non è in questo elenco. Se mancano tutte queste persone, il TFR segue il testamento o, senza, la successione legittima (art. 2122 c. 3; Corte cost. 8/1972): solo in quel caso il convivente può riceverlo, per testamento.

## Che cosa semplifica lo script

- Del requisito controlla la sola anzianità (5 anni, con carriera continua), non i 3 anni nell'ultimo quinquennio.
- Il diritto dei figli si guarda a fine anno: la frazione dell'ultimo anno si perde, una stima prudente.
- Nella maggiorazione usa la RAL dichiarata al posto della media degli ultimi cinque anni.
- Il reddito di chi resta è fermo in euro di oggi, e le quote dei figli sono contate al lordo.
- Se nell'estratto ci sono retribuzioni prima del 1996 (`contributi_solo_dal_1996: true` nel JSON di `importa-previdenza.py`), il montante conta solo i contributi successivi e le prestazioni sono sottostimate.
- Fondo e TFR entrano nel patrimonio disponibile al lordo dell'imposta sul riscatto.
- Indennità una tantum, doppia annualità per il nuovo matrimonio e quote di genitori e fratelli non sono calcolate.

## Regimi fuori perimetro

- **Casse professionali**: regole proprie per superstiti e inabilità; si leggono nel regolamento della cassa.
- **INAIL**: rendite per infortunio sul lavoro e malattia professionale, anche ai superstiti (DPR 1124/1965).
- **Invalidità civile**: prestazioni assistenziali, senza requisito contributivo, con limiti di reddito che dipendono dalla prestazione.
- **Dipendenti pubblici**: la pensione di inabilità non supera l'80% della base pensionabile, né il trattamento privilegiato se l'inabilità dipende da causa di servizio (circolare INPS 140/2013, § 4.2).

## Fonti e da verificare

Fuori dal marcatore: che la quota complessiva passi alla riga corrispondente della tabella quando un figlio perde il diritto è come lo script legge le aliquote, non una frase della norma; gli importi INAIL e dell'invalidità civile non sono stati letti; i valori 2027 del trattamento minimo e delle soglie non erano pubblicati al 29/12/2026; che l'aliquota della circolare 184/2015 valga anche per chi ha la sola Gestione Separata, e che il convivente si possa designare nel fondo pensione, sono deduzioni dal testo; la sentenza della Corte costituzionale 8/1972 è citata come la riporta Normattiva.

*Beneficiari, requisiti, quote, regola del coefficiente dei 57 anni, cumulo e soglie 2026, maggiorazione, aliquote di computo, riscatto del fondo e TFR in caso di morte, letti su Normattiva, sulle circolari INPS 180/1996, 140/2013, 184/2015, 185/2015, 108/2023, 153/2025 e 8/2026, sulle istruzioni del 730/2026 e sulle sentenze citate, salvo la 8/1972. Riga per riga, con gli indirizzi letti: `docs/sviluppo/revisioni/verifica-fonti-ondata-4.md` — Verificato: 2026-12.*
