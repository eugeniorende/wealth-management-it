# Il fabbisogno di protezione

Se domani un reddito si ferma per sempre, quanto manca a chi ne dipende? Questa reference spiega come lo stima `assets/fabbisogno-protezione.py`, che cosa sono i suoi parametri e dove il metodo si ferma. Parte dai flussi della lente del capitale umano (`capitale-umano.md`) e lavora per ciascun reddito del nucleo, su due eventi: **morte** e **invalidità totale e permanente**. È una stima su ipotesi dichiarate: non è consulenza, non dice quale capitale assicurare e non nomina prodotti.

Le regole di legge stanno altrove: le pensioni in `it-pianificazione/references/superstiti-e-invalidita.md`, il fisco dei premi in `it-tax-optimization/references/polizze-rischio.md`.

## Indice

- L'idea
- La misura principale: il reddito perso
- La misura di controllo: i bisogni di chi resta
- Come leggere le due misure
- Chi dipende dal reddito
- Le prestazioni INPS
- Il patrimonio disponibile
- La forma del fabbisogno e lo scoperto
- La sensibilità
- I parametri e la loro natura
- I dati e come lanciarlo
- Limiti
- Bibliografia

## L'idea

Il capitale umano è il bene più grande di chi lavora, ed è anche il solo che può sparire in un giorno. Chen, Ibbotson, Milevsky e Zhu (2006) lo mettono al centro della domanda di assicurazione: la copertura sulla vita protegge il capitale umano di chi ha persone a carico, e il bisogno cala da solo mentre il capitale umano si trasforma in patrimonio. Di quel lavoro lo script usa le **grandezze** (capitale umano, pensione, patrimonio), non il modello: niente funzione di utilità, niente avversione al rischio, niente probabilità di morte.

Tutto è in euro di oggi, al netto delle imposte e sul percorso atteso della lente. L'anno *t* si conta da oggi e l'evento si suppone all'inizio di quell'anno.

## La misura principale: il reddito perso

Per la persona *i* e l'anno *t*:

```
morte:       F1_m(i,t) = (1 − c_i) × [HC_i(t) + PP_i(t)] − S_i(t) − D_m(i,t)
invalidità:  F1_v(i,t) =            HC_i(t) + PP_i(t)   − I_i(t) − D_v(i,t) + A_i(t)

fabbisogno = max(0, F1)
```

| Termine | Che cos'è | Tasso di sconto reale |
|---|---|---|
| `HC` | redditi da lavoro attesi, con la frazione lavorata del profilo | `R_F + ν` del profilo |
| `PP` | pensione di vecchiaia attesa | `R_F + NU_PENSIONE` |
| `c` | quota del proprio reddito che la persona consumava per sé (`QUOTA_CONSUMO_PROPRIO`) | — |
| `S` | pensione ai superstiti, netta | `R_F + NU_PENSIONE` |
| `I` | pensione di inabilità, netta | `R_F + NU_PENSIONE` |
| `D` | patrimonio disponibile | — |
| `A` | costi di assistenza dichiarati (`costi_assistenza_annui`) | `R_F` |

- Nell'invalidità si perde tutto il reddito, senza togliere `c`: la persona c'è ancora e consuma. Nella formula c'è anche `PP` perché la pensione di inabilità prende il posto di quella di vecchiaia.
- Per la morte redditi e pensione si contano solo finché qualcuno dipende da quel reddito; per l'invalidità fino all'età finale della persona.
- Il fabbisogno è **al lordo delle coperture** che esistono già: quelle entrano solo nello scoperto.
- Il valore con il segno resta nel JSON (`fabbisogno_segno`): se è negativo dice di quanto il patrimonio copre già.

## La misura di controllo: i bisogni di chi resta

Si calcola solo se in `--dati` c'è il blocco `bisogni`:

```
morte:       F2_m = spese di chi resta + debiti residui + spese una tantum
                    − redditi e pensioni di chi resta − S − D
invalidità:  F2_v = spese intere + assistenza + debiti residui + spese una tantum
                    − redditi e pensioni dell'altra persona − I − D
```

- Dopo la morte le spese scendono di `quota_spese_persona`. Senza quel dato vale 1 / (componenti + 1): chi muore pesa come un componente e una quota di spese, come la casa, resta fissa.
- La quota di un figlio esce dalle spese quando raggiunge `ETA_AUTONOMIA`.
- I debiti si ammortizzano in linea retta. Un mutuo già coperto da una polizza si lascia tra i debiti e la polizza si mette tra le `coperture`.
- I redditi di chi resta sono quelli dell'altra persona della lente; un partner dichiarato tra le persone a carico non ne porta.

## Come leggere le due misure

Rispondono a due domande diverse. Il **reddito perso** chiede quanto serve per conservare il tenore di vita costruito su quel reddito, compreso il risparmio. I **bisogni** chiedono quanto serve per pagare le spese dichiarate. Non c'è un numero giusto a metà strada: lo script le stampa affiancate, non ne fa la media e non sceglie la più alta.

- **Reddito perso molto più alto**: il nucleo spende molto meno di quello che guadagna, o chi resta ha un buon reddito.
- **Bisogni più alti**: debiti, spese una tantum o spese che oggi si reggono anche sul patrimonio.
- **Differenza oltre il 30% della più alta**: il report lo dice. Prima di ragionare su un importo vale la pena ricontrollare `spese_annue`.

## Chi dipende dal reddito

Il fabbisogno in caso di morte esiste solo se qualcuno dipende da quel reddito. L'**orizzonte di dipendenza** è il più lungo tra:

- partner (l'altra persona della lente, o un `partner` a carico): fino alla sua età finale;
- figlio: fino a `ETA_AUTONOMIA`; se inabile, fino alla sua età finale;
- `altro`: fino a `fino_a_eta`, o alla sua età finale.

Senza nessuno a carico lo script lo dice e calcola solo l'invalidità, che riguarda la persona stessa. Il `legame` conta per la pensione: a un convivente quella ai superstiti non spetta, e la differenza può essere grande.

## Le prestazioni INPS

La stima parte da `montante_contributivo`, `anzianita_contributiva` e `ral`. Senza questi dati le prestazioni valgono zero e il fabbisogno è «al lordo delle prestazioni INPS». Le scelte che cambiano il numero:

1. **La pensione ai superstiti si conta fino al minore tra l'orizzonte di dipendenza e l'età finale di chi muore.** Oltre quell'età il partner avrebbe avuto comunque la reversibilità: non è una prestazione in più dovuta alla morte precoce.
2. **Il netto con un altro reddito** è la pensione meno l'imposta in più che provoca. La pensione non può alzare la detrazione da lavoro di chi resta, e il trattamento integrativo non è modellato: sotto 15.000 euro di reddito un avviso lo ricorda.
3. **Il diritto di un figlio si guarda a fine anno**: l'anno in cui compie 18, 21 o 26 anni non conta. È prudente. Il limite dipende da `studi`: 21 anni con `scuola`, 26 con `universita`, 18 con `nessuno`.
4. **Il reddito imponibile di chi resta è fermo** in euro di oggi, anche dopo la sua pensione.
5. **Le quote dei figli sono al lordo**: sono redditi loro, di solito sotto la soglia d'imposta. Oltre 8.500 euro l'anno a figlio un avviso dice che la stima è alta.
6. **`contributi_solo_dal_1996: true`** ha il senso che gli dà `importa-previdenza.py`: ci sono retribuzioni **prima** del 1996 e il montante conta solo i contributi successivi. Le prestazioni sono quindi sottostimate. Non vuol dire che la carriera è iniziata nel 1996.
7. **`gestione: separata`** usa il 25%, l'aliquota di computo dei professionisti con partita IVA. Per i collaboratori iscritti in via esclusiva è il 33% (con le eccezioni dette in `superstiti-e-invalidita.md`), per chi ha un'altra copertura o una pensione il 24%.

La RAL cresce come il reddito nella lente. I coefficienti futuri scendono come in `proiezione-inps.py`.

## Il patrimonio disponibile

`D` è una quota (`QUOTA_PATRIMONIO_DISPONIBILE`) di portafoglio e liquidità del nucleo, più **fondo pensione e TFR della sola persona colpita**, che si liberano con la morte, o quando il lavoro cessa per invalidità. Quelli dell'altra persona restano bloccati e non contano. La casa non c'è. Fondo e TFR sono al lordo dell'imposta sul riscatto.

La quota a 1 suppone che, se succede, tutti gli obiettivi si fermino. Chi considera impegnata una parte del patrimonio, per esempio per gli studi dei figli, la abbassa.

## La forma del fabbisogno e lo scoperto

La serie si ferma all'anno prima della pensione di ciascuno. Da lì lo script ricava:

- **picco** ed età del picco;
- **esaurimento**: il primo anno da cui il fabbisogno resta a zero, o «fino alla pensione»;
- **andamento**: `decrescente` se non risale mai di oltre il 5% del picco; `crescente poi decrescente` se sale fino al picco e alla fine è sceso di oltre il 5%; `irregolare` negli altri casi. Una serie che si muove entro il 5% si legge come «all'incirca costante»;
- **scoperto**: fabbisogno meno il capitale delle `coperture` in vigore quell'anno, con il primo anno scoperto e le coperture che scadono prima dell'esaurimento.

La frase che traduce la serie in durata e forma esce solo con dati veri, con qualcuno a carico (per la morte) e con un picco oltre `SOGLIA_FABBISOGNO`; se manca una condizione il report dice quale. Parla di anni e di forma, mai di importi: quelli sono nella tabella.

## La sensibilità

Il picco si ricalcola cambiando un'ipotesi per volta: consumo proprio ±10 punti, `R_F` ±1 punto, patrimonio disponibile a 0,5, `legame` diverso. Con `R_F` cambiano gli sconti, non il patrimonio proiettato: per quello, o per un'altra crescita del reddito, si rilancia la lente. Se il fabbisogno cambia segno o si dimezza dentro questa tabella, il numero singolo vale poco.

## I parametri e la loro natura

| Parametro | Default | Natura |
|---|---|---|
| `QUOTA_CONSUMO_PROPRIO` | 0,25 | **convenzione**, non una stima: si cambia per persona con `consumo_proprio` |
| `ETA_AUTONOMIA` | 26 anni | **convenzione**: coincide con il limite di legge per gli studenti universitari, non con un'età media |
| `QUOTA_PATRIMONIO_DISPONIBILE` | 1 | **convenzione** |
| `SOGLIA_FABBISOGNO` | un anno di reddito netto | **convenzione**: apre o chiude la lettura, non cambia i numeri |
| `ETA_FINE_A_CARICO` | 90 anni | **convenzione**, come nella lente |
| tolleranza sull'andamento | 5% del picco | **convenzione** |
| `quota_spese_persona` | 1 / (componenti + 1) | **convenzione** |
| `R_F`, `ν`, `NU_PENSIONE` | dalla lente | **stima** |
| crescita del montante e coefficienti futuri | da `proiezione-inps.py` | **stima** |
| quote ai superstiti, cumulo, maggiorazione, coefficienti vigenti | — | **norma** |
| tetti di premio, 19%, riduzioni per reddito | — | **norma** |
| ordine dei premi nei tetti di premio | prima il tetto più basso, poi in proporzione | **convenzione**: la norma non fissa un ordine |
| posto dei premi nel tetto alle spese oltre 75.000 euro | per ultimi | **convenzione**: lo sceglie il contribuente; così la detrazione è quanto il premio aggiunge |

## I dati e come lanciarlo

```bash
python "${CLAUDE_SKILL_DIR}/assets/capitale-umano.py" --dati capitale-umano.json --json cu.json
python "${CLAUDE_SKILL_DIR}/assets/fabbisogno-protezione.py" --from cu.json --from previdenza.json --dati protezione.json --json protezione-esito.json
```

- `--from` legge il JSON della lente e, per la persona 1, quello di `importa-previdenza.py`; `--dati` prevale.
- `--dati` porta `legame`, `a_carico`, `persone`, `bisogni` e `coperture`; `assets/esempio-protezione.json` è un esempio completo.
- Senza argomenti gira sull'esempio, lo dichiara e non mostra le letture. Lo stesso vale se i file d'esempio, della lente o di `--dati`, sono passati per percorso senza cambiarne i valori.
- `--set NOME=VALORE` cambia le convenzioni scritte in maiuscolo nella tabella sopra: `QUOTA_CONSUMO_PROPRIO`, `ETA_AUTONOMIA`, `QUOTA_PATRIMONIO_DISPONIBILE`, `SOGLIA_FABBISOGNO`, `ETA_FINE_A_CARICO`. `--help` elenca anche le altre costanti. Alcune sono ipotesi o convenzioni, e si cambiano allo stesso modo: `ADDIZIONALE_REGIONALE` (0,0173) e `ADDIZIONALE_COMUNALE` (0,005), medie indicative da sostituire con quelle della propria regione e del proprio comune; `PIL_REALE` (0,005), rendimento reale del montante; `RIDUZIONE_COEFF_ANNUA` (0,007), riduzione attesa dei coefficienti; `TOLLERANZA_ANDAMENTO` (0,05). Soglie, aliquote, tetti, massimali, età, requisiti e importi di legge previdenziali e fiscali sono norme: si cambiano solo per provare un valore diverso da quello di legge.
- Sono chiavi di `--dati`: `quota_spese_persona` (in `bisogni`), `consumo_proprio` (in `persone`, al posto di `QUOTA_CONSUMO_PROPRIO`) e `eta_fine` (in `a_carico`, al posto di `ETA_FINE_A_CARICO`). `R_F` e la crescita del reddito vengono dalla lente. L'ordine dei premi non è un parametro.

### Lo schema di `a_carico` e `bisogni`

`persone` e `coperture` sono descritte nello Step 9 della skill.

| `a_carico` | Significato | Default |
|---|---|---|
| `tipo` | `partner` (solo con una persona nella lente), `figlio`, `altro` | obbligatoria |
| `eta` | anni di oggi | obbligatoria |
| `eta_fine` | età fino a cui si conta chi è a carico | `ETA_FINE_A_CARICO`, 90 |
| `studi` | `scuola`, `universita`, `nessuno`: decide fino a quando il figlio conta per la pensione ai superstiti (vedi «Le prestazioni INPS») | `nessuno` |
| `inabile` | `true` o `false`: se inabile dipende fino a `eta_fine` | `false` |
| `fino_a_eta` | per `altro`: l'età a cui smette di dipendere | `eta_fine` |
| `reddito_imponibile` | per `partner`: il suo reddito imponibile annuo | 0 |

| `bisogni` | Significato | Default |
|---|---|---|
| `spese_annue` | spese annue del nucleo | obbligatoria |
| `quota_spese_persona` | quota delle spese che se ne va con chi muore, da 0 a 1 | 1 / (componenti + 1): con due adulti e un figlio 25% |
| `debiti` | lista di `{"residuo": euro, "anni_residui": anni}`, con `anni_residui` maggiore di zero | nessuno |
| `spese_una_tantum` | spese da pagare una volta, alla morte o all'invalidità | 0 |

### Il conto fiscale

Per chi paga i premi il report dà la detrazione. Tre punti da sapere:

- `detrazione` è quella teorica; `detrazione_utilizzabile` è il minore tra quella e l'IRPEF lorda, e il **premio al netto** si calcola su questa. Le detrazioni per lavoro o pensione vengono prima di quella dei premi: con un reddito basso la detrazione dei premi può essere in tutto o in parte inutilizzabile e il premio netto può essere pari al premio pagato. Lo script lo avvisa quando l'IRPEF lorda, meno la detrazione da lavoro a quel reddito (1.955 euro fino a 15.000, art. 13 c. 1 lett. a) e c. 3 lett. a) TUIR; dal 2027 art. 13 D.Lgs. 117/2026) e meno il 19% degli `altri_oneri_detraibili`, è sotto la detrazione; il numero non lo cambia, perché non conosce il tipo di reddito;
- `premio_detratto_dal_datore` è **in più** rispetto a `premio_annuo` e occupa il tetto per primo;
- il tetto di 750 euro vale solo per le coperture del caso morte.

## Limiti

- Non è il modello di Chen et al. (2006): il fabbisogno è una differenza di valori attuali, non una copertura ottimale.
- L'evento è certo e all'inizio dell'anno. Non ci sono tavole di mortalità o di invalidità, quindi non c'è nessuna stima del premio.
- Percorso atteso, senza Monte Carlo: un patrimonio sotto le attese alza il fabbisogno, e la sensibilità lo mostra solo con il caso 0,5.
- La serie finisce alla pensione di ciascuno. Il tratto dopo, con la reversibilità della pensione in pagamento, non è modellato; chi è già in pensione non ha una diagnosi.
- Invalidità solo totale e permanente: quella parziale, l'inabilità temporanea e la non autosufficienza in età anziana non sono eventi del modello.
- Prestazioni INPS con una carriera continua e con il solo montante dichiarato. Integrazione al minimo, indennità una tantum, indennità per morte ed esenzioni degli orfani non sono calcolate.
- Casse professionali, invalidità civile e rendite INAIL sono fuori.
- Il `reddito_imponibile` di un partner a carico riduce la pensione ai superstiti stimata, ma non entra nei redditi di chi resta: un avviso lo dice. Un partner con un reddito proprio si descrive meglio come seconda persona della lente.
- I debiti non sono scontati: conta il capitale residuo di ogni anno, senza interessi.
- Oltre l'ultima riga della proiezione della lente il patrimonio disponibile resta fermo a quel valore.
- Se l'età di pensione è oltre l'età finale, redditi e serie si fermano all'età finale e un avviso lo dice.
- Chi resta può cambiare lavoro, orario o casa: il modello tiene fermi i suoi redditi.
- Addizionali regionali e comunali ai valori medi di `netto-pensione.py`.
- Il conto fiscale conosce solo i premi e gli `altri_oneri_detraibili` dichiarati, per l'anno in corso: non ricostruisce il 730. L'avviso sulla capienza conta anche gli `altri_oneri_detraibili`, al 19% come i premi; le detrazioni per familiari a carico non sono calcolate, e con persone a carico l'avviso lo ricorda. Quando l'avviso non esce, quelle detrazioni possono comunque togliere posto ai premi.

## Bibliografia

- Chen, Ibbotson, Milevsky e Zhu (2006), «Human Capital, Asset Allocation, and Life Insurance», *Financial Analysts Journal* 62(1):97-109.
- Ibbotson, Milevsky, Chen e Zhu (2007), *Lifetime Financial Advice: Human Capital, Asset Allocation, and Insurance*, CFA Institute Research Foundation, cap. 3: https://rpc.cfainstitute.org/sites/default/files/-/media/documents/book/rf-publication/2007/rf-v2007-n1-4580-pdf.pdf
