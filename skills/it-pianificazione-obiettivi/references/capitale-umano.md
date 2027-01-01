# Il capitale umano nella ricchezza totale

Il portafoglio di chi lavora non è tutta la sua ricchezza: il bene più grande, per decenni, è il **capitale umano**, cioè il valore attuale dei redditi da lavoro che verranno. Questa reference spiega come lo calcola lo script `assets/capitale-umano.py`, come leggere le sue cinque diagnosi e dove il metodo si ferma. È una **lente**, non un target: non cambia l'allocazione degli obiettivi né quella che `it-rebalance` mantiene. Chi vuole vedere, accanto ai target invariati, quale quota compenserebbe il proprio lavoro ha un'opzione a parte, da chiedere: `aggiustamento-target.md`. Non è consulenza.

## Indice

- Perché guardare oltre il portafoglio
- Il modello
- Dove leggere il tasso privo di rischio
- Azione o obbligazione: la quota azionaria del capitale umano
- I profili e come sceglierli
- Da dove vengono `p_u`, `durata_anni` e `sigma_h`
- La NASpI nel modello
- Le cinque diagnosi
- Esempio svolto
- Due redditi: il nucleo
- La volatilità personale dall'estratto INPS
- I dati e come lanciarlo
- Limiti
- Bibliografia

## Perché guardare oltre il portafoglio

A 35 anni un dipendente con €32.000 netti l'anno ha davanti trent'anni di stipendi: scontati a un tasso prudente valgono circa €700.000, molto più di qualsiasi portafoglio costruito fin lì. Ignorarli porta a due errori opposti:

- chi ha un reddito **stabile** (un dipendente pubblico, un insegnante) possiede già una grossa «obbligazione» indicizzata: un portafoglio prudente lo rende, nel complesso, ancora più prudente di quanto vorrebbe;
- chi ha un reddito **legato ai mercati** (finanza, tecnologia, un'impresa propria) possiede già molta «azione», spesso dello stesso settore: un portafoglio aggressivo raddoppia la scommessa.

L'idea risale a Merton (1971), che somma alla ricchezza il salario scontato al tasso privo di rischio, e a Bodie, Merton e Samuelson (1992), per cui chi può modulare quanto e fino a quando lavorare regge più rischio. La forma pratica usata qui è quella di Ibbotson, Milevsky, Chen e Zhu (2007): il capitale umano va trattato come una classe di attivo, con il suo rischio e la sua correlazione con i mercati.

## Il modello

Tutto in **euro di oggi** e in termini **reali**; i redditi sono **netti**, perché i contributi tornano indietro come pensione e la pensione si valuta a parte.

```
Ricchezza totale W = capitale finanziario F + capitale umano HC + capitale pensionistico PP

HC = Σ_{t=1..N} E[h_t] / (1 + r_f + ν)^t                         (Ibbotson et al. 2007, eq. 2.1)
h_t    = (netto annuo + TFR annuo + contributo del datore al fondo) × (1 + g)^t
E[h_t] = h_t × (1 − p_u × durata × (1 − sostituzione NASpI))
N      = anni alla pensione, e comunque non oltre T

PP = Σ_{t=N+1..T} pensione netta / (1 + r_f + ν_pens)^t          T = anni all'età finale (default 90)

F  = posizioni + fondo pensione + TFR maturato in azienda + liquidità
```

- `r_f` è il tasso reale privo di rischio (default 1%, `--set R_F=...`; vedi «Dove leggere il tasso privo di rischio»). Il premio `ν` del profilo sconta illiquidità e rischio specifico del lavoro: Huggett e Kaplan (2016) mostrano che scontare i redditi al solo `r_f` sopravvaluta molto il capitale umano. Ibbotson et al. usano un 4% complessivo, che per un 45enne con 20 anni di stipendio vale circa il 25% di sconto.
- `p_u × durata` è la frazione d'anno attesa senza lavoro; la NASpI ne copre una parte (vedi sotto).
- La pensione INPS è un blocco a sé, valutato con un piccolo premio per il rischio normativo (`NU_PENSIONE`, default 0,75%). Il montante contributivo si rivaluta con il PIL nominale, quindi la pensione non è del tutto slegata dall'economia, ma qui si tratta come una rendita indicizzata, cioè un'obbligazione.
- Con due redditi il modello è lo stesso per ciascuna persona e il nucleo somma: `W = F + HC_1 + HC_2 + PP_1 + PP_2`, con un solo patrimonio finanziario `F` (portafoglio, liquidità e, di ciascuna persona, fondo pensione e TFR maturato). Vedi «Due redditi: il nucleo».

## Dove leggere il tasso privo di rischio

La misura usata per `r_f` è il rendimento nominale dei titoli di Stato AAA dell'area euro a 10 anni meno l'inflazione attesa nel lungo periodo. Le due serie sono della BCE, gratuite e scaricabili in CSV senza registrazione:

| Serie | Codice | Indirizzo |
|---|---|---|
| Curva dei rendimenti AAA, spot a 10 anni (giornaliera, dal 06/09/2004) | `YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y` | https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y?format=csvdata |
| Survey of Professional Forecasters, inflazione HICP di lungo periodo, media delle previsioni (trimestrale) | `SPF.Q.U2.HICP.POINT.LT.Q.AVG` | https://data-api.ecb.europa.eu/service/data/SPF/Q.U2.HICP.POINT.LT.Q.AVG?format=csvdata |

Formula: `r_f reale = spot a 10 anni (colonna OBS_VALUE) − inflazione attesa`. Per la media lunga si fa, in ogni trimestre, la media dello spot meno il valore della Survey di quel trimestre, poi la media dei trimestri.

| Lettura del 30/12/2026 | Valore |
|---|---|
| Spot a 10 anni al 29/12/2026 | 3,338% |
| Inflazione attesa, 2026-Q4 | 2,019% |
| Differenza (calcolo) | 1,32% |
| Media dal 2004-Q3 al 2026-Q4 (calcolo) | 0,14%, circa 0,1% |

Il default è 1%: sta tra il livello di oggi e la media lunga, e il capitale umano si sconta su decenni.

Due precisazioni sul calcolo, nostre:

- lo spot della BCE è in capitalizzazione continua e qui si usa com'è, senza conversione. Come tasso annuo sarebbe più alto di circa 0,06 punti, e la differenza di oggi sarebbe circa 1,38% invece di 1,32%;
- la media lunga dipende da come si aggrega: 0,14% per trimestri, circa 0,12% per giorni o senza il primo trimestre, che è incompleto. Si legge come «circa 0,1%».

**Confronto con i titoli indicizzati.** All'asta del 24/09/2026 il BTP€i 2% con scadenza 15/02/2037 è uscito al 2,42% reale lordo (Banca d'Italia, https://www.bancaditalia.it/media/comunicati/documenti/2026-02/cs_aste_BTP_20260924.pdf). È più alto della misura, e le due date sono diverse: il BTP€i contiene il rischio dell'emittente, che un tasso privo di rischio non deve avere. Per questo è un confronto, non la misura.

**Un valore proprio** si passa con `--set R_F=0.013` (frazione, non percento).

Due limiti:

- l'attesa di lungo periodo della Survey guarda a 4-5 anni, non a 10 come lo spot;
- la diagnosi 5 sposta `r_f` di ±1 punto, cioè da 0% a 2% con il default: l'intervallo contiene sia il livello di oggi sia la media lunga.

*(Verificato: 2026-12, BCE curva dei rendimenti e Survey of Professional Forecasters, Banca d'Italia asta del 24/09/2026; differenza e media sono calcoli nostri.)*

## Azione o obbligazione: la quota azionaria del capitale umano

Il capitale umano si divide in una parte che si comporta come un'**azione** e una che si comporta come un'**obbligazione**:

```
s_eff = quota del reddito pagata in azioni del datore + (1 − quella quota) × quota_azionaria_hc
HC_az = s_eff × HC          HC_obb = (1 − s_eff) × HC
Esposizione azionaria totale = (azioni finanziarie + HC_az) / W
```

Ibbotson et al. derivano la quota dal beta del reddito sulla borsa, β = ρ·σ_h/σ_S (eq. A.11). Con le correlazioni di breve periodo misurate da Davis e Willen (circa tra −0,2 e 0,1) quella formula dà il 2-6% a quasi tutti: il capitale umano sarebbe sempre un'obbligazione. Ma nel lungo periodo salari e dividendi si muovono insieme (Benzoni, Collin-Dufresne e Goldstein 2007) e la componente azionaria misurata sui redditi reali arriva al 35% (Huggett e Kaplan 2016). Per questo lo script usa una **quota esplicita per profilo**, nello spirito di Milevsky («sei un'azione o un'obbligazione?»): un solo numero che decide, leggibile senza formule. Correlazione `rho` e volatilità `sigma_h` servono solo alla fascia della proiezione e restano nel profilo.

## I profili e come sceglierli

I sei profili stanno in `assets/profili-capitale-umano.csv`, con la fonte di ogni riga e la natura di ogni valore: letteratura, calcolo su dati (nostro, su dati dell'ente indicato), giudizio, da verificare. Si sceglie quello più vicino e si correggono i singoli valori con `persona.override`.

| Profilo | Quota azionaria | ν | Per chi |
|---|---|---|---|
| `pubblico` | 5% | 1% | Dipendenti pubblici di ruolo: il «professore di ruolo» di Ibbotson, un'obbligazione reale |
| `privato_stabile` | 15% | 2% | Dipendenti privati con contratto collettivo in settori poco ciclici |
| `privato_ciclico` | 30% | 3% | Dipendenti privati in settori ciclici: tecnologia, edilizia, automotive, turismo |
| `finanza` | 50% | 3% | Banca, gestione del risparmio, intermediazione: reddito e bonus seguono i mercati |
| `autonomo` | 30% | 4% | Professionisti e forfettari: niente NASpI, reddito più volatile (Heaton e Lucas 2000) |
| `imprenditore` | 60% | 5% | Chi possiede l'azienda in cui lavora |

- **Precari e contratti a termine**: `privato_ciclico` con una probabilità di perdere il lavoro più alta, indicativamente `"override": {"p_u": 0.09}` (tra 0,04 e 0,13: le due colonne della riga «a termine» di ISTAT, vedi sotto).
- **Stock option, RSU, piani di azionariato**: `quota_reddito_azioni_datore`, la parte della retribuzione pagata in azioni del datore. Conta tutta come azione: è la concentrazione più rischiosa, perché lavoro e risparmio dipendono dalla stessa impresa.
- **Settore**: `persona.settore` con il nome GICS inglese (per esempio `Information Technology`), lo stesso dei file delle posizioni degli ETF. Serve alla diagnosi 4.
- `p_u` di `privato_stabile` e `sigma_h` di `privato_stabile` e `privato_ciclico` sono calcoli su dati ISTAT e GRID. Gli altri `p_u` e `sigma_h` dei dipendenti sono giudizi scelti rispetto a quei dati; `durata_anni`, `ν` e i `sigma_h` di autonomi e imprenditori sono giudizi. La diagnosi 5 mostra quanto pesano `p_u` e `ν`, la fascia della proiezione dipende da `sigma_h`.

## Da dove vengono `p_u`, `durata_anni` e `sigma_h`

Nessuna fonte aperta copre tutti e sei i profili: dove una fonte c'è il valore è un **calcolo nostro** sui suoi dati, altrove è un giudizio e il CSV lo dice.

| Profilo | `p_u` | Natura | `sigma_h` | Natura |
|---|---|---|---|---|
| `pubblico` | 0,005 | giudizio: estremo basso della riga «tempo indeterminato» (0,4-0,7% verso disoccupato) | 0,05 | giudizio: metà di `privato_stabile`; GRID non copre i pubblici |
| `privato_stabile` | 0,02 | calcolo su dati ISTAT, riga «tempo indeterminato» (comprende anche i pubblici) | 0,10 | calcolo su dati GRID, fascia centrale di reddito |
| `privato_ciclico` | 0,05 | giudizio: tra «tempo indeterminato» (0,02) e «a termine» (0,09) | 0,15 | calcolo su dati GRID, tutti i dipendenti privati |
| `finanza` | 0,04 | giudizio: come sopra | 0,15 | giudizio: come `privato_ciclico` |
| `autonomo` | 0 | non applicabile: non c'è un posto da perdere né NASpI, il rischio sta in `sigma_h` | 0,20 | giudizio: sopra tutti i dipendenti; GRID non copre gli autonomi |
| `imprenditore` | 0 | non applicabile, come sopra | 0,25 | giudizio |

### `p_u`: la probabilità di perdere il lavoro

**Fonte.** ISTAT, «La componente longitudinale della rilevazione sulle forze di lavoro» (ottobre 2026): https://www.istat.it/comunicato-stampa/la-componente-longitudinale-della-rilevazione-sulle-forze-di-lavoro-2/ . Dalle tavole in Excel, foglio «Prospetto 5a», blocco «Totale 15-64 anni»: dove sono dopo 12 mesi gli occupati dell'anno prima, per tipo di contratto.

| Riga | Verso disoccupato, 2023-24 e 2024-25 | Verso non occupato, 2023-24 e 2024-25 | Medie | Punto medio | `p_u` |
|---|---|---|---|---|---|
| Dipendente a tempo indeterminato | 0,73% e 0,43% | 3,91% e 2,17% | 0,58% e 3,04% | 1,81% | 0,02 |
| Dipendente a termine | 4,76% e 3,00% | 16,23% e 10,71% | 3,88% e 13,47% | 8,68% | 0,09 |

**Formula.** Le due colonne sono una forchetta: «verso disoccupato» sottostima (chi perde il lavoro e lo ritrova entro l'anno non si vede), «verso non occupato» sovrastima (conta pensionamenti e uscite volontarie). `p_u` è il punto medio delle due, ciascuna mediata sui due bienni, arrotondato al punto percentuale. Per gli autonomi la stessa tavola dà 0,56% e 0,40% verso disoccupato, 3,75% e 2,06% verso non occupato: è la chiusura dell'attività, non un licenziamento, e la lente non la usa.

### `durata_anni`: resta un giudizio

Il modello chiede quanto dura in media, dall'inizio alla fine, la disoccupazione di chi perde un lavoro. Nessuna fonte pubblica letta lo dà, quindi 0,5 anni è un giudizio. Due dati di contesto, e perché non bastano:

- le durate della disoccupazione di Eurostat sono durate **in corso**: per chi è disoccupato nella settimana di riferimento dell'indagine, il tempo da quando cerca lavoro o, se è più breve, da quando non ha più l'ultimo lavoro (Eurostat, metadati degli indicatori principali dell'indagine sulle forze di lavoro: https://ec.europa.eu/eurostat/cache/metadata/en/lfsi_esms.htm). Ne segue che contano di più gli episodi lunghi, e che non dicono quando finiranno;
- le giornate di NASpI per beneficiario sono 128 nel 2025 (INPS, XXV Rapporto annuale, tabella sulla NASpI a p. 130: https://www.inps.it/content/dam/inps-site/pdf/dati-analisi-bilanci/rapporti-annuali/xxv-rapporto-annuale/Rapporto_annuale_XXV_2026.pdf): sono giornate pagate **nell'anno**, troncate dal calendario e dalla durata massima di legge.

### `sigma_h`: la volatilità del reddito

**Fonte.** Global Repository of Income Dynamics (GRID), Italia: dipendenti privati di 25-55 anni con almeno 4 settimane di lavoro nell'anno, da un campione degli archivi INPS, retribuzioni lorde 1985-2016. I dipendenti pubblici e gli autonomi non ci sono (GRID, «Country Notes»). Si scarica da https://data.grid-database.org/#/select_data in CSV:

- «Time Series Statistics», Italy, tutti i generi, età 25-55, 10° e 90° percentile di «Residual 1-year log changes» e «Residual 5-year log changes» (colonne `p10_`, `p90_` di `resid_d1yr` e `resid_d5yr`);
- «Statistics by skill», stessi filtri e tutti gli anni: le stesse colonne per rango di reddito permanente (`perm_rank`), di cui si prende la media dei ranghi da 45 a 55.

**Formula.** `sigma_h` serve alla fascia P10-P90, quindi si ricava dai percentili. A 1 e a 5 anni `s = (P90 − P10) / 2,563` (2,563 è la distanza tra i due percentili in una normale di varianza 1). Se il reddito è una passeggiata casuale più una parte che rientra, la parte che rientra pesa uguale nelle due varianze e la differenza sono quattro anni di shock permanenti: `sigma_perm = √((s5² − s1²) / 4)`.

| Popolazione | P90 − P10 a 1 anno | P90 − P10 a 5 anni | `sigma_perm`, ultimo anno | `sigma_perm`, medie di 10 anni | `sigma_h` |
|---|---|---|---|---|---|
| Tutti i dipendenti privati | 0,707 (2015) | 1,102 (2011) | 0,165 | 0,170 | 0,15 |
| Ranghi 45-55 | 0,318 (2011) | 0,653 (2011) | 0,111 | 0,124 | 0,10 |

L'anno è quello di partenza della variazione. Le medie di 10 anni si fanno sulle distanze P90 − P10, prima della formula: 2002-2011 (per la variazione a 1 anno di tutti i dipendenti 2006-2015).

**Perché l'estremo basso.** Sono stime per eccesso, per due ragioni:

1. il reddito annuo comprende gli anni lavorati solo in parte, e la perdita del lavoro nel modello sta già in `p_u`;
2. la parte che rientra non è indipendente da un anno all'altro: ci mette più di un anno, e la formula ne conta un pezzo come permanente.

C'è poi un'incertezza di segno ignoto: il divisore 2,563 presume una distribuzione normale, mentre le variazioni dei redditi hanno code pesanti. Se le code stanno nella parte che rientra la stima sale, se stanno in quella permanente scende.

**Dove il modello non torna.** Sui ranghi 45-55, i dati da cui viene lo 0,10 di `privato_stabile`, la quota permanente (`sigma_perm²` diviso `s1²`) esce 0,80 nell'ultimo anno e 1,14 sulle medie di 10 anni. Sopra 1 è impossibile nel modello della formula: gli shock permanenti di un anno (`sigma_perm` 0,124) sarebbero più ampi di tutta la variazione dell'anno (`s1` 0,116). Su quella fascia l'ipotesi «passeggiata casuale più una parte che rientra» quindi non regge, e i suoi numeri sono un ordine di grandezza. È una ragione in più per stare all'estremo basso.

Per questo il profilo prende il valore più basso della riga, arrotondato per difetto a passi di 0,05. Un confronto indipendente: Jappelli e Pistaferri (CSEF WP 229, 2009, fig. 19) stimano sulle famiglie italiane dell'indagine della Banca d'Italia una varianza degli shock permanenti tra circa 0,01 e 0,04 (letta dal grafico), cioè una volatilità tra 0,10 e 0,20; è il reddito disponibile della famiglia, non la retribuzione di una persona.

*(Verificato: 2026-12, ISTAT Prospetto 5A, GRID Italia, INPS XXV Rapporto annuale, metadati Eurostat e CSEF WP 229; i calcoli sono nostri.)*

## La NASpI nel modello

La NASpI riduce il costo atteso di un periodo senza lavoro. Le regole (art. 4 D.Lgs. 22/2015, testo vigente letto su Normattiva):

- l'importo è il 75% della retribuzione mensile media degli ultimi quattro anni fino alla retribuzione di riferimento, più il 25% della parte che la supera (c. 2);
- per il 2026 la retribuzione di riferimento è **€1.456,72** e l'importo massimo **€1.584,70** al mese (Circ. INPS n. 4 del 28/01/2026, § 6);
- per gli eventi dal 1° gennaio 2022 l'indennità cala del 3% al mese dal sesto mese di fruizione, dall'ottavo per chi ha compiuto 55 anni alla domanda (c. 3).

*(Verificato: 2026-10, art. 4 D.Lgs. 22/2015 su Normattiva e Circ. INPS 4/2026.)*

Il profilo usa una sola `sostituzione_naspi` (default 0,6) come media del periodo: va bene per un reddito medio (circa €2.300 lordi al mese: NASpI di circa €1.300 lordi, poi il calo), ma **sovrastima i redditi alti**, che il tetto di €1.584,70 taglia. Con €32.000 netti l'anno la NASpI copre meno della metà del netto: per un calcolo più fedele `"override": {"sostituzione_naspi": 0.45}`. L'effetto sull'esposizione è piccolo (lo mostra la diagnosi 5), quello sul valore del capitale umano un po' meno.

## Le cinque diagnosi

1. **Bilancio patrimoniale totale.** Valore, peso e quota azionaria di ogni voce: portafoglio, fondo pensione, TFR maturato, liquidità, capitale umano (parte azionaria e obbligazionaria), capitale pensionistico. Gli «altri attivi» (casa e simili) compaiono sotto la tabella ma restano fuori dall'esposizione.
2. **Esposizione azionaria.** Quella del solo patrimonio finanziario contro quella della ricchezza totale. Con `esposizione_totale_desiderata` lo script aggiunge la **riga di equivalenza**: la quota azionaria che il portafoglio (posizioni e liquidità) dovrebbe avere per arrivare a quell'esposizione totale, con fondo pensione e capitale umano fermi, limitata tra 0 e 100%. È un calcolo, non un target: non modifica l'allocazione degli obiettivi né quella di it-rebalance. Parte da un'esposizione totale che dichiara l'utente; l'opzione di `aggiustamento-target.md` parte invece dai target del piano e dallo scarto da un lavoro neutro.
3. **Proiezione.** Anno per anno fino a cinque anni dopo la pensione (o dopo l'età attuale, per chi è già in pensione da tempo), senza superare l'età finale. Il patrimonio sta in tre contenitori: il **portafoglio** (posizioni e liquidità), con la quota azionaria di oggi o, dall'anno 1, quella del glide path (`--from` del JSON di `glidepath-obiettivi.py`); il **fondo pensione**, con la sua quota; il **TFR in azienda**, obbligazionario. L'anno 0 è la fotografia di oggi e coincide con la diagnosi 2. Ogni anno di lavoro quello che esce dal capitale umano entra nel patrimonio: `risparmio_annuo` nel portafoglio, il contributo del datore nel fondo pensione, il TFR nel contenitore TFR (o nel fondo, con `persona.tfr_nel_fondo: true`); tutti crescono con il reddito. I rendimenti sono reali e netti (default 3% azioni, 0,5% obbligazioni: la calibrazione mondiale di `mercati-e-correlazione.md`). Un Monte Carlo con shock di borsa e di reddito correlati (Ibbotson et al., eq. A.6-A.9) dà i percentili P10, P50 e P90 dell'esposizione totale. La lettura chiave: **a parità di allocazione, l'esposizione totale sale con l'età**, perché la parte obbligazionaria del capitale umano si esaurisce. È la ragione teorica del de-risking nel ciclo di vita.

   **Perché la mediana P50 sta sopra l'esposizione attesa.** Il percorso atteso fa crescere azioni e obbligazioni ciascuna al suo rendimento mediano; ma un portafoglio misto ribilanciato ogni anno ha una mediana più alta della media pesata delle mediane dei pezzi (il ribilanciamento compra dopo i cali e vende dopo i rialzi, e la crescita composta del mix supera quella dei componenti presi da soli). Sull'esempio lo scarto arriva a circa un punto e mezzo alla pensione. Non è un errore: il percorso atteso è una guida prudente, la P50 è il centro della distribuzione simulata.
4. **Sovrapposizione settoriale.** Quanto della parte azionaria del portafoglio sta nel settore del proprio lavoro, contro il suo peso nell'indice MSCI ACWI, e quanto ci sta l'insieme di azioni e capitale umano azionario (che si assume tutto in quel settore). Avvisa oltre 2 volte il peso di mercato. Un ETF globale non è «neutro» per chi lavora nella tecnologia: quasi un terzo dell'indice mondiale è già tecnologia.
5. **Sensibilità.** Un parametro alla volta: quota azionaria ±10 punti, ν ±1,5 punti, crescita del reddito 0% e 2%, probabilità di perdere il lavoro raddoppiata, tasso privo di rischio ±1 punto. Ordinata dal parametro che sposta di più l'esposizione totale.

## Esempio svolto

Il file `assets/esempio-capitale-umano.json`: sviluppatore di 35 anni, dipendente privato nella tecnologia (`privato_ciclico`, con `p_u` a 8%), €32.000 netti e €3.000 di TFR l'anno, crescita reale 1%, pensione a 67 anni con €18.000 netti l'anno; portafoglio di €60.000 in azioni e €20.000 in obbligazioni, €10.000 di liquidità, €15.000 nel fondo pensione (60% azioni), €8.000 di TFR in azienda.

- Frazione lavorata attesa: 1 − 0,08 × 0,5 × (1 − 0,6) = 0,984. Sconto 1% + 3% = 4%.
- Capitale umano: €705.036, di cui €211.511 azionari (30%). Capitale pensionistico: €194.249. Patrimonio finanziario: €113.000. Ricchezza totale: €1.012.285.
- Esposizione azionaria: **61,1%** sul patrimonio finanziario, **27,7%** sulla ricchezza totale.
- Equivalenza: per un'esposizione totale del 25% il portafoglio dovrebbe stare al 36,2% in azioni; per il 50% non basterebbe nemmeno il 100% di azioni.
- Proiezione: con la stessa allocazione l'esposizione totale sale al 39,2% a 67 anni (41,1% la mediana del Monte Carlo); con risparmio, TFR e fondo pensione il patrimonio finanziario supera il capitale umano a 54 anni.
- Sensibilità: domina la quota azionaria del capitale umano (±7 punti di esposizione), poi il tasso privo di rischio.

## Due redditi: il nucleo

Una coppia in cui lavorano tutti e due ha un patrimonio solo e due capitali umani. Con `persone` al posto di `persona` le cinque diagnosi valgono per il nucleo. La forma `persona` resta com'è e dà gli stessi numeri di prima.

**Lo schema.** `persone` è una lista di una o due persone. Ognuna ha le chiavi di `persona` e, dentro di sé, `pensione`, `fondo_pensione` e `tfr_maturato_azienda`: sono dati personali. Del nucleo restano `posizioni`, `liquidita`, `risparmio_annuo`, `esposizione_totale_desiderata` e `altri_attivi`, più `nucleo.correlazione_redditi` (vedi sotto). Il file `assets/esempio-capitale-umano-nucleo.json` ha due persone di fantasia (persona 1, sviluppatore nel privato; persona 2, dipendente pubblico). Lo script rifiuta `persona` e `persone` insieme, una lista vuota o con più di due persone, e `pensione`, `fondo_pensione` o `tfr_maturato_azienda` al primo livello. Gli errori su età, quote e valori negativi dicono di quale persona si tratta (`persone[1].eta`).

**Come si somma.**

```
F    = posizioni + liquidità + Σ fondo_i + Σ tfr_i
F_az = posizioni azionarie + Σ fondo_i × quota_i
W    = F + Σ HC_i + Σ PP_i
esposizione totale = (F_az + Σ s_i × HC_i) / W
```

Ogni persona ha il suo profilo, quindi la sua quota azionaria `s_i`, il suo premio `ν` e la sua probabilità di perdere il lavoro. Nel bilancio le voci personali si ripetono una dopo l'altra, con l'etichetta «(persona 1)» o «(persona 2)»; con una persona i nomi sono quelli di sempre.

**La proiezione.** L'asse è l'età: la colonna dice «35/38», cioè l'età della persona 1 e della persona 2. Arriva fino a cinque anni dopo la pensione più lontana, e non oltre l'età finale meno uno dell'ultima persona che ci arriva; chi ha già passato la sua età finale resta nel nucleo con capitale umano e pensione a zero, e nella colonna la sua età si legge «—» (per esempio «72/—»). Il portafoglio è uno; fondo pensione e TFR sono uno per persona, con la sua quota e i suoi flussi finché quella persona lavora. `risparmio_annuo` è del nucleo ed entra nel portafoglio in proporzione ai redditi da lavoro ancora in corso: quando una persona va in pensione, il risparmio scende della sua parte. Il sorpasso è quando il patrimonio finanziario supera la somma dei due capitali umani; il report scrive l'età di tutte e due.

**La correlazione tra i redditi.** Nel Monte Carlo ogni reddito è legato alla borsa dalla `rho` del suo profilo. Di default le parti che non dipendono dalla borsa sono indipendenti: i due redditi si muovono insieme solo attraverso la borsa. Con `nucleo.correlazione_redditi`, un numero tra -1 e 1, si dice invece quanto si muovono insieme in tutto. Lo script ricava la correlazione tra le parti proprie e, se esce dall'intervallo possibile per quei due profili, dà un errore che indica l'intervallo ammesso. Come scegliere il valore è un giudizio, e va fatto da chi conosce la propria situazione: per due redditi che dipendono dallo stesso datore o dalla stessa impresa di famiglia conviene un valore alto. Muove solo la fascia P10-P90 della proiezione: bilancio, esposizione e sensibilità non cambiano. È ammessa solo con due persone.

**Sovrapposizione per settore.** Una riga per ogni settore distinto del nucleo. Due persone nello stesso settore sommano il loro capitale umano azionario sulla stessa riga. Chi non ha un settore (né `settore` né quello di default del profilo) non ha una riga, e una nota lo dice: il suo capitale umano azionario resta nel denominatore, perché è ricchezza del nucleo che sta fuori da quel settore.

**«Il reddito si ferma».** Con due persone la sensibilità ha una riga «il reddito si ferma» per ciascuna: netto, TFR e contributo del datore di quella persona vanno a zero da oggi, quindi il suo capitale umano è zero e il resto resta fermo. La riga mostra capitale umano ed esposizione totale del nucleo e la differenza dal caso base. Il limite: la pensione di chi si ferma resta quella dichiarata, mentre nella realtà sarebbe più bassa, e la NASpI non è contata. Gli altri parametri (quota azionaria, `ν`, crescita, `p_u`) si variano una persona alla volta; il tasso privo di rischio è comune.

**Da riga di comando.** Con `persone`, `ETA_PENSIONE` e `PENSIONE_NETTA` non si possono dare con `--from` né con `--set`: da fuori non si capisce di chi sono, e vanno scritti in ciascuna persona. `--set ETA_FINE` vale per tutti. `--from` del glide path resta valido, perché il portafoglio è del nucleo.

## La volatilità personale dall'estratto INPS

`sigma_h` è la volatilità della parte permanente del reddito, e di default viene dal profilo, cioè da una categoria. `importa-previdenza.py` (skill `it-pianificazione`) legge le retribuzioni dell'estratto conto INPS e stampa la sezione «VOLATILITÀ DEL REDDITO»: un'indicazione per `sigma_h` ricavata dalla persona.

**Cosa stampa.** La volatilità osservata delle variazioni reali annue, l'indicazione per `sigma_h` con l'intervallo P10-P90 della stima, la stessa indicazione con la quota che resta al 40% invece che al 20%, e gli anni esclusi, contati per motivo. La retribuzione è portata in termini reali con l'indice FOI senza tabacchi. Un anno conta solo se:

- ha almeno 52 settimane utili e una retribuzione positiva;
- viene prima dell'anno corrente;
- non ha una riga di disoccupazione indennizzata (NASpI, mobilità e simili). Lo script la riconosce dal testo del tipo di contribuzione: è un'euristica, e le etichette vere dell'estratto possono essere diverse. Chi ha avuto periodi di disoccupazione controlli la riga «Anni esclusi»;
- è dal 1996 in poi e ha l'indice dei prezzi in tabella;
- non è al massimale contributivo;
- non sta sotto il 20% della mediana delle retribuzioni reali (un anno anomalo).

Servono almeno 8 variazioni tra anni validi consecutivi; sotto, il report dice «non stimabile» e non dà indicazioni. Quando la variazione annua più ampia supera il 50%, il report la segnala: se non è un cambiamento vero del reddito (una riga doppia, degli arretrati), l'indicazione ne è gonfiata.

**La quota che resta: tra il 20% e il 40%.** Le variazioni annue contengono una parte che resta (un aumento, un cambio di ruolo) e una che rientra (premi, straordinari). Il modello accumula ogni anno lo shock di `sigma_h`, quindi gli serve la sola parte che resta. Dall'estratto di una persona questa parte non si ricava in modo affidabile: con trent'anni di dati la stima è indistinguibile da zero. Lo script prende allora dall'estratto la scala delle variazioni e da fuori la quota che resta, e moltiplica la volatilità osservata per la radice della quota. Le quote sono due:

- **20%** (`QUOTA_PERMANENTE`): la quota permanente della varianza misurata da Carroll e Samwick (1997) sul campione intero, famiglie americane. È una media, non la misura della persona.
- **40%** (`QUOTA_PERMANENTE_ALTA`): l'estremo alto di quello che danno i dati GRID su tutti i dipendenti privati italiani, 0,36-0,40 (`sigma_perm²` diviso `s1²`), con la formula di «Da dove vengono `p_u`, `durata_anni` e `sigma_h`». È una stima per eccesso per le stesse due ragioni. L'estremo alto non scende mai sotto `QUOTA_PERMANENTE`: chi con `--set` alza la quota oltre il 40% ha un'indicazione sola, e il report lo dice.

Il valore vero sta plausibilmente in mezzo, e dall'estratto non si può dire dove: per questo il report dà tutte e due le indicazioni (la seconda è la prima per 1,41). Il parametro pronto resta quello al 20%. L'intervallo P10-P90 accompagna la prima e dice solo l'errore di campionamento dell'osservata, non l'incertezza sulla quota. Il 40% non è un massimo per ogni gruppo: sui ranghi 45-55 la formula darebbe 0,80-1,14, ma sopra 1 il modello non regge. Le due quote si cambiano con `--set`, con quella alta non sotto quella bassa; se sono uguali il report dà un valore solo.

**Perché spesso è più bassa del profilo.** L'estratto di una persona con una carriera continua non contiene i cambi di lavoro e le uscite che i dati di popolazione contengono, gli anni parziali e quelli di disoccupazione escono dalla stima, e la prima indicazione usa una quota permanente del 20%, contro lo 0,36-0,40 di GRID su tutti i dipendenti privati, che è una stima per eccesso. La seconda, al 40%, toglie quest'ultima differenza e non le altre: anche lei può stare sotto il profilo. Un'indicazione sotto il profilo non è quindi un errore, ma descrive una carriera andata bene finora: chi si aspetta cambi tenga il valore del profilo.

**Come usarla.** La lente non la legge da sola. Chi vuole usarla scrive il valore nella persona, `persona.override.sigma_h` (o `persone[i].override.sigma_h`); lo script stampa quella al 20% tra i «parametri pronti», solo quando è stimabile, e accanto fino a dove arriva quella al 40%; un valore in mezzo è una scelta legittima. Muove solo la fascia P10-P90 della proiezione: bilancio, esposizione, sovrapposizione e sensibilità non leggono `sigma_h`.

**Cosa la stima non vede** (limiti dichiarati nella docstring dello script):

- Le due quote sono medie: chi ha un reddito con pochi premi e scatti che restano può avere una parte permanente più alta dell'indicazione, chi ha molti premi più bassa.
- Le retribuzioni dell'estratto sono lorde, la lente lavora sul netto: con l'imposta progressiva il netto varia un po' meno del lordo, quindi l'indicazione è leggermente per eccesso.
- Il passaggio a part-time con 52 settimane utili è una variazione vera del reddito ed entra nella stima.
- Due datori nello stesso anno si sommano. Un cambio con un periodo scoperto rende l'anno parziale: esce dalla stima insieme alle due variazioni che lo toccano.
- La contribuzione figurativa (malattia, maternità, cassa integrazione) entra con la retribuzione che l'estratto riporta, salvo un anno anomalo molto basso, che esce. La disoccupazione indennizzata no: quell'anno esce, perché la perdita del lavoro è già nella probabilità `p_u`.
- È il passato: chi ha cambiato lavoro o settore ha una storia che non descrive il reddito che lo aspetta.

## I dati e come lanciarlo

```
python "${CLAUDE_SKILL_DIR}/assets/capitale-umano.py" --dati capitale-umano.json --json capitale-umano-out.json
python "${CLAUDE_SKILL_DIR}/assets/capitale-umano.py" --dati capitale-umano.json --composizione composizione.csv
python "${CLAUDE_SKILL_DIR}/assets/capitale-umano.py" --dati capitale-umano.json --from inps.json --from netto.json
python "${CLAUDE_SKILL_DIR}/assets/capitale-umano.py" --dati esempio-capitale-umano-nucleo.json
```

L'ultimo comando è il nucleo di due redditi (`assets/esempio-capitale-umano-nucleo.json`): copiato nella cartella di lavoro e compilato con `persone`, vedi «Due redditi: il nucleo».

- Il JSON di `--dati` ha la forma dell'esempio. `posizioni` usa lo schema di `it-rebalance` (`asset_class`: `azionario`, `obbligazionario`, `monetario`; altre classi contano come non azionarie, con un avviso) e si copia da lì; `strumento` e `isin` servono alla diagnosi 4: la composizione si cerca prima con l'`isin` e poi con lo `strumento`.
- `--from` legge l'età di pensione dal JSON di `proiezione-inps.py` (`eta_pensionamento`), la pensione netta da quello di `netto-pensione.py` (`netto_pensione_inps`) e la quota azionaria per anno da quello di `glidepath-obiettivi.py` (`portafoglio`). Precedenza: `--set` > `--dati` > `--from` > costanti. La crescita reale del reddito non è nel JSON della proiezione INPS: va scritta in `persona.crescita_reale`, con lo stesso valore usato lì. Con `persone`, `ETA_PENSIONE` e `PENSIONE_NETTA` da `--from` o da `--set` sono un errore: si scrivono in ciascuna persona.
- `--composizione` è il CSV scritto da `importa-composizione-etf.py` dal file delle posizioni di ogni ETF (cinque colonne, `strumento;dimensione;voce;peso;isin`, settori GICS, paesi, valute e titoli; i file a tre e a quattro colonne si leggono ancora; vedi `composizione-etf.md`), con `--strumento` uguale al campo `strumento` delle posizioni, o `--isin` uguale al loro `isin`; le righe `paese`, `valuta` e `titolo` del CSV servono al look-through del portafoglio e qui si saltano. In alternativa si compila a mano un CSV `strumento;settore;peso` (pesi in percento o in frazione, virgola o punto) dalla scheda dell'ETF, sezione dei pesi per settore: esempio in `assets/esempio-composizione.csv`.
- `risparmio_annuo` è quello che si risparmia dal netto e si versa ogni anno nel portafoglio (o nel fondo pensione come contributo volontario), in euro di oggi: cresce con il reddito. **Non** include il TFR né il contributo del datore, che la proiezione trasferisce da sé; con `persona.tfr_nel_fondo: true` il TFR va nel fondo pensione invece che nel contenitore TFR. Lo script avvisa delle chiavi che non riconosce (un refuso varrebbe zero); quelle che iniziano con `_` sono note libere.
- Il JSON di `--json` porta `bilancio`, `esposizione_finanziaria`, `esposizione_totale`, `equivalenza`, `proiezione` (per anno anche i tre contenitori), `eta_sorpasso` e `stato_sorpasso` (`gia_superato`, `entro_la_proiezione` o `non_prima_della_fine`), `settore`, `sensibilita` e `profilo_usato`; `it-revisione` ne legge le esposizioni, la sovrapposizione e il sorpasso. Con `persone` il JSON ha in più `n_persone`, `persone` (una voce per persona con `HC`, `HC_az`, `s`, `PP`, `fondo`, `tfr` e `profilo_usato`), `settori` (la lista della diagnosi 4), `eta_2` nelle righe della proiezione e `persona` nelle righe della sensibilità; con `persona` le chiavi nuove ci sono (`n_persone` vale 1) e le altre hanno i valori di sempre. Per compatibilità `profilo_usato` è quello della persona 1, `bilancio.s` la media pesata e `settore` la riga più sovrappesata.
- Il look-through del portafoglio (`look-through-portafoglio.py --posizioni`) legge le `posizioni` dal file del nucleo come da quello di una persona.

## Limiti

- La quota azionaria del capitale umano è una **stima per categoria**, non una misura personale: la diagnosi 5 dice quanto pesa.
- Il capitale umano non si vende né si fraziona: l'esposizione totale è una lente per ragionare, non un portafoglio da replicare. Per questo lo script non tocca i target.
- La correlazione di lungo periodo (cointegrazione) entra solo attraverso la scelta della quota, non è modellata.
- La pensione INPS è trattata come una rendita certa al netto di `NU_PENSIONE`: il rischio normativo vero non è quantificabile.
- La sovrapposizione settoriale assume tutto il capitale umano azionario di ciascuna persona nel suo settore, ed esclude il fondo pensione.
- Il nucleo è un patrimonio solo: la lente non guarda il regime patrimoniale dei coniugi né di chi sono le posizioni. Due redditi al massimo.
- La correlazione tra i due redditi è un giudizio di chi usa la lente e muove solo la fascia.
- «Il reddito si ferma» lascia ferma la pensione di chi si ferma e non conta la NASpI.
- Morte e invalidità non sono in questa lente, e nemmeno la pensione ai superstiti: le stima `assets/fabbisogno-protezione.py` sui flussi del suo JSON (`fabbisogno-protezione.md`).
- Nel cruscotto l'asse è l'età della persona 1 e la sovrapposizione mostra un solo settore, quello più sovrappesato; il report dello script li ha tutti.
- `p_u` e `sigma_h` vengono da medie di popolazione, e solo per alcuni profili: gli scarti tra pubblico, settori, autonomi e imprenditori sono giudizi, `durata_anni` pure. I dati GRID italiani si fermano al 2016.
- La quota permanente non si misura da un estratto: `importa-previdenza.py` dà l'indicazione al 20% (Carroll e Samwick, famiglie americane) e al 40% (l'estremo alto di GRID su tutti i dipendenti privati, 0,36-0,40, per eccesso), e il valore vero sta plausibilmente in mezzo. Il parametro pronto è quello al 20%: può essere basso, ed è spesso sotto il profilo. Sui ranghi 45-55 la formula dà una quota di 0,80-1,14: sopra 1 è impossibile, quindi su quella fascia, da cui viene il `sigma_h` di `privato_stabile`, il modello della formula non regge.
- La volatilità indicata dall'estratto INPS prende dalla persona la scala delle variazioni e da medie di popolazione la parte che resta: non è una misura personale della parte permanente e descrive il passato.
- Nessuna fiscalità esplicita su TFR e rendimenti: costi e imposte sono nei rendimenti reali netti, come nel resto della skill. Il TFR in azienda rende il rendimento obbligazionario reale, un'approssimazione della rivalutazione di legge (1,5% più il 75% dell'inflazione).

## Bibliografia

Verificata il 25/10/2026 (testo letto per Merton 1971 e Ibbotson et al. 2007; per gli altri schede di NBER, RePEc, editori e autori).

- Bodie e Samuelson (1989), «Labor Supply Flexibility and Portfolio Choice», NBER WP 3043: https://www.nber.org/papers/w3043
- Bodie, Merton e Samuelson (1992), «Labor Supply Flexibility and Portfolio Choice in a Life-Cycle Model», *Journal of Economic Dynamics and Control* 16(3-4):427-450; NBER WP 3954: https://www.nber.org/papers/w3954
- Merton (1971), «Optimum Consumption and Portfolio Rules in a Continuous-Time Model», *Journal of Economic Theory* 3:373-413, § 7.
- Viceira (2001), «Optimal Portfolio Choice for Long-Horizon Investors with Nontradable Labor Income», *Journal of Finance* 56(2):433-470; NBER WP 7409: https://www.nber.org/papers/w7409
- Benzoni, Collin-Dufresne e Goldstein (2007), «Portfolio Choice over the Life-Cycle when the Stock and Labor Markets Are Cointegrated», *Journal of Finance* 62(5):2123-2167.
- Campbell e Viceira (2002), *Strategic Asset Allocation*, Oxford University Press, cap. 6.
- Ibbotson, Milevsky, Chen e Zhu (2007), *Lifetime Financial Advice: Human Capital, Asset Allocation, and Insurance*, CFA Institute Research Foundation: https://rpc.cfainstitute.org/sites/default/files/-/media/documents/book/rf-publication/2007/rf-v2007-n1-4580-pdf.pdf
- Chen, Ibbotson, Milevsky e Zhu (2006), «Human Capital, Asset Allocation, and Life Insurance», *Financial Analysts Journal* 62(1):97-109.
- Milevsky (2008; ed. riveduta 2013), *Are You a Stock or a Bond?*, FT Press.
- Huggett e Kaplan (2016), «How Large Is the Stock Component of Human Capital?», *Review of Economic Dynamics* 22:21-51; NBER WP 21238: https://www.nber.org/papers/w21238
- Bodie, Treussard e Willen (2007), «The Theory of Life-Cycle Saving and Investing», Federal Reserve Bank of Boston, Public Policy Discussion Paper 07-3.
- Davis e Willen (2000), «Occupation-Level Income Shocks and Asset Returns: Their Covariance and Implications for Portfolio Choice», NBER WP 7905: https://www.nber.org/papers/w7905 (versione pubblicata: *Quarterly Journal of Finance*, 2013).
- Heaton e Lucas (2000), «Portfolio Choice and Asset Prices: The Importance of Entrepreneurial Risk», *Journal of Finance* 55(3):1163-1198.
- Guiso, Jappelli e Terlizzese (1996), «Income Risk, Borrowing Constraints, and Portfolio Choice», *American Economic Review* 86(1):158-172: dati italiani dell'indagine della Banca d'Italia sui bilanci delle famiglie.
- Cocco, Gomes e Maenhout (2005), «Consumption and Portfolio Choice over the Life Cycle», *Review of Financial Studies* 18(2):491-533 (citato solo per la conclusione qualitativa: il reddito da lavoro sostituisce le attività sicure).
- Bagliano, Fugazza e Nicodano (2014), «Optimal Life-Cycle Portfolios for Heterogeneous Workers», *Review of Finance* 18(6):2283-2323.
- Gomes (2020), «Portfolio Choice Over the Life Cycle: A Survey», *Annual Review of Financial Economics* 12:277-304.
- Duarte, Fonseca, Goodman e Parker (2021), «Simple Allocation Rules and Optimal Portfolio Choice Over the Lifecycle», NBER WP 29559: https://www.nber.org/papers/w29559
- Carroll e Samwick (1997), «The Nature of Precautionary Wealth», *Journal of Monetary Economics* 40(1):41-71 (tabella 1, campione intero: la quota permanente della varianza delle variazioni annue del reddito).
- Catherine (2022), «Countercyclical Labor Income Risk and Portfolio Choices over the Life Cycle», *Review of Financial Studies*.

Aggiunte il 30/12/2026 (lette per le parti usate qui: la fig. 19 del primo, la popolazione italiana e le definizioni delle variabili nel secondo):

- Jappelli e Pistaferri (2009), «Does Consumption Inequality Track Income Inequality in Italy?», CSEF Working Paper 229: https://www.csef.it/WP/wp229.pdf
- Global Repository of Income Dynamics (GRID), «Country Notes» e «Codebook»: https://www.grid-database.org/documentation
