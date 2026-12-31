# Ondata 3 — verifica alle fonti primarie

Rilettura dei dati della spec `docs/sviluppo/specs/2026-12-30-ondata-3-calibrazione-design.md` (§6 e Appendice A) prima di scrivere i marcatori «Verificato: 2026-12». I file scaricati non entrano nel repository.

- **letto**: il valore è scritto nella fonte indicata, aperta all'indirizzo riportato.
- **calcolo**: lo abbiamo ricavato noi dai valori letti; la formula è nella riga.

## Profili del capitale umano (`p_u`, `durata_anni`, `sigma_h`)

Letture del **30/12/2026**. Nessun valore arrotondato cambia rispetto alla spec.

### ISTAT, transizioni a 12 mesi

«La componente longitudinale della rilevazione sulle forze di lavoro», pagina https://www.istat.it/comunicato-stampa/la-componente-longitudinale-della-rilevazione-sulle-forze-di-lavoro-2/ ; tavole: https://www.istat.it/wp-content/uploads/2026/10/Tavole_statistica_report_2023_2025_def_diffusione.xlsx , foglio «Prospetto 5a», blocchi «Totale 15-64 anni» 2023-24 e 2024-25.

| Dato | Valore | Natura |
|---|---|---|
| Tempo indeterminato, verso disoccupato | 0,73% e 0,43% | letto |
| Tempo indeterminato, verso non occupato | 3,91% e 2,17% | letto |
| A termine, verso disoccupato | 4,76% e 3,00% | letto |
| A termine, verso non occupato | 16,23% e 10,71% | letto |
| Autonomi, verso disoccupato e verso non occupato | 0,56% e 0,40%; 3,75% e 2,06% | letto |
| Tempo indeterminato: medie dei due bienni e punto medio | 0,58% e 3,04%; (0,58 + 3,04) / 2 = 1,81% → 0,02 | calcolo |
| A termine: medie dei due bienni e punto medio | 3,88% e 13,47%; (3,88 + 13,47) / 2 = 8,68% → 0,09 | calcolo |

La spec riporta gli stessi valori a un decimale, quindi le sue medie (0,55%, 3,05%, 3,9%, 13,45%) differiscono di qualche centesimo da queste. I risultati arrotondati sono gli stessi.

### GRID Italia, variazioni residue dei redditi

Dati: https://data.grid-database.org/#/select_data , formato CSV. Selezione, per ripetere la lettura:

| Scarico | Tipo di dati | Paese | Genere | Età | Anni | Statistiche | «Data cart» |
|---|---|---|---|---|---|---|---|
| Tutti i dipendenti privati | Time Series Statistics | Italy | All genders | 25-55 | nessuna scelta: escono tutti | `p10_resid_d1yr`, `p90_resid_d1yr`, `p10_resid_d5yr`, `p90_resid_d5yr` | 6497 |
| Per rango di reddito permanente | Statistics by skill | Italy | All genders | 25-55 | 1985-2016, uno per uno (escono 1988-2011), senza «Pooled data» | le stesse quattro, con il suffisso `_byskill` | 6498 |

Nella pagina le statistiche si chiamano «Residual 1-year log changes» e «Residual 5-year log changes», «10th percentile» e «90th percentile». Il numero del «data cart» è quello che il sito ha dato alla nostra richiesta: una nuova richiesta ne avrà un altro. Dei ranghi si usano le cinque celle con `perm_rank` 45, 47,5, 50, 52,5 e 55, in media semplice.

Popolazione: «Country Notes», https://www.grid-database.org/wp-content/uploads/2026/08/GRID_Country_Notes.pdf , p. 19; definizioni: «Codebook», https://www.grid-database.org/wp-content/uploads/2026/09/GRID_Codebook.pdf . I due documenti sono elencati in https://www.grid-database.org/documentation , aperta lo stesso giorno.

**Letto**: percentili di tutti i dipendenti privati (variazioni logaritmiche, quattro decimali; l'anno è quello di partenza).

| Anno | P10 a 1 anno | P90 a 1 anno | P10 a 5 anni | P90 a 5 anni |
|---|---|---|---|---|
| 2002 | −0,2918 | 0,3848 | −0,4467 | 0,6352 |
| 2003 | −0,2950 | 0,3185 | −0,4417 | 0,5938 |
| 2004 | −0,3121 | 0,3172 | −0,5613 | 0,5828 |
| 2005 | −0,2724 | 0,3413 | −0,5402 | 0,5813 |
| 2006 | −0,2540 | 0,3947 | −0,5461 | 0,5628 |
| 2007 | −0,3130 | 0,3612 | −0,6211 | 0,5208 |
| 2008 | −0,4764 | 0,2961 | −0,6595 | 0,4709 |
| 2009 | −0,3608 | 0,3327 | −0,6224 | 0,5122 |
| 2010 | −0,3471 | 0,3439 | −0,6043 | 0,5202 |
| 2011 | −0,4024 | 0,3011 | −0,5765 | 0,5250 |
| 2012 | −0,4083 | 0,2894 | non c'è | non c'è |
| 2013 | −0,3455 | 0,3167 | non c'è | non c'è |
| 2014 | −0,3099 | 0,3548 | non c'è | non c'è |
| 2015 | −0,2904 | 0,4165 | non c'è | non c'è |

**Letto**: percentili delle cinque celle di rango, ultimo anno.

| Rango (2011) | P10 a 1 anno | P90 a 1 anno | P10 a 5 anni | P90 a 5 anni |
|---|---|---|---|---|
| 45,0 | −0,2128 | 0,1281 | −0,4963 | 0,2012 |
| 47,5 | −0,1966 | 0,1250 | −0,4621 | 0,1969 |
| 50,0 | −0,1974 | 0,1262 | −0,4795 | 0,1909 |
| 52,5 | −0,1844 | 0,1231 | −0,4449 | 0,1807 |
| 55,0 | −0,1810 | 0,1157 | −0,4439 | 0,1676 |

**Calcolo** sui percentili letti: medie delle cinque celle di rango, anno per anno.

| Anno | P10 a 1 anno | P90 a 1 anno | P10 a 5 anni | P90 a 5 anni |
|---|---|---|---|---|
| 2002 | −0,1619 | 0,0928 | −0,3450 | 0,2097 |
| 2003 | −0,1363 | 0,1177 | −0,3229 | 0,2344 |
| 2004 | −0,1390 | 0,1255 | −0,5099 | 0,2478 |
| 2005 | −0,1336 | 0,1271 | −0,4539 | 0,2472 |
| 2006 | −0,1137 | 0,1473 | −0,4517 | 0,2512 |
| 2007 | −0,1499 | 0,1252 | −0,5009 | 0,2299 |
| 2008 | −0,2847 | 0,1348 | −0,5578 | 0,2150 |
| 2009 | −0,1610 | 0,1916 | −0,5322 | 0,2873 |
| 2010 | −0,1529 | 0,1527 | −0,5206 | 0,2299 |
| 2011 | −0,1944 | 0,1236 | −0,4653 | 0,1875 |
| Media 2002-2011 | −0,1627 | 0,1338 | −0,4660 | 0,2340 |

**Popolazione, definizioni e calcoli.**

| Dato | Valore | Natura |
|---|---|---|
| Popolazione | campione del 6,6% degli archivi INPS, 1985-2016; esclusi impiego pubblico e autonomi; almeno 4 settimane lavorate nell'anno; retribuzione soggetta a contributi | letto |
| Anno della variazione | è quello di partenza (da `t` a `t+1` o a `t+5`): l'ultimo è il 2015 a 1 anno e il 2011 a 5 anni | letto |
| P90 − P10, tutti: 1 anno (2015), 5 anni (2011) | 0,7069; 1,1015 | calcolo (differenza dei due percentili letti) |
| P90 − P10, ranghi 45-55: 1 anno (2011), 5 anni (2011) | 0,3181; 0,6528 | calcolo (media delle cinque differenze) |
| P90 − P10, medie di 10 anni, tutti: 1 anno (2006-2015), 5 anni (2002-2011) | 0,6915; 1,1125 | calcolo |
| P90 − P10, medie di 10 anni, ranghi 45-55 (2002-2011) | 0,2966; 0,7000 | calcolo |
| `sigma_perm = √((s5² − s1²) / 4)`, `s = (P90 − P10) / 2,563`, tutti | 0,165 (ultimo anno); 0,170 (medie di 10 anni) → 0,15 | calcolo |
| `sigma_perm`, ranghi 45-55 | 0,111 (ultimo anno); 0,124 (medie di 10 anni) → 0,10 | calcolo |
| Quota permanente `sigma_perm² / s1²`, tutti | 0,36 (ultimo anno); 0,40 (medie di 10 anni) | calcolo |
| Quota permanente `sigma_perm² / s1²`, ranghi 45-55 | 0,80 (2011); 1,14 (medie 2002-2011) | calcolo |

Per i ranghi la serie finisce al 2011 anche a 1 anno. Prendendo per tutti i dipendenti gli stessi anni 2002-2011 a 1 e a 5 anni, `sigma_perm` è 0,173: l'arrotondamento per difetto non cambia.

Sui ranghi 45-55 la quota permanente delle medie di 10 anni supera 1: `sigma_perm` 0,124 contro `s1` 0,2966 / 2,563 = 0,116 (calcolo). Nel modello della formula (passeggiata casuale più una parte che rientra) è impossibile, quindi su quella fascia l'ipotesi non regge. È una ragione in più per prendere l'estremo basso; il valore 0,10 resta coerente con il confronto indipendente qui sotto.

### Contesto e confronto

| Dato | Fonte e indirizzo | Valore | Natura |
|---|---|---|---|
| Giornate di NASpI per beneficiario | INPS, XXV Rapporto annuale, p. 130: https://www.inps.it/content/dam/inps-site/pdf/dati-analisi-bilanci/rapporti-annuali/xxv-rapporto-annuale/Rapporto_annuale_XXV_2026.pdf | 130 (2023), 128 (2024), 128 (2025) | letto |
| Varianza degli shock permanenti | Jappelli e Pistaferri, CSEF WP 229 (2009), fig. 19, p. 43: https://www.csef.it/WP/wp229.pdf | tra circa 0,01 e 0,04 (1991-2004); reddito disponibile delle famiglie al netto dei redditi da attività finanziarie | letto dal grafico, quindi approssimato |
| Volatilità corrispondente | radice della varianza | tra circa 0,10 e 0,20 | calcolo |

`durata_anni` non ha una fonte e resta un giudizio.

**Riletture del 31/12/2026** (issue #81).

| Dato | Fonte e indirizzo | Valore | Natura |
|---|---|---|---|
| Durata della disoccupazione, definizione | Eurostat, metadati «LFS main indicators» (`lfsi_esms`, aggiornati l'11/12/2026), sezione 3 (descrizione e concetti): https://ec.europa.eu/eurostat/cache/metadata/en/lfsi_esms.htm | «The duration of unemployment is defined as the duration of a search for a job or as the length of the period since the last job was held (if this period is shorter than the duration of a search for a job)»; i disoccupati sono chi non è occupato nella settimana di riferimento, ha cercato nelle ultime quattro settimane ed è disponibile | letto |
| Sono durate in corso | la definizione misura il tempo trascorso di chi è ancora disoccupato nella settimana di riferimento, non un episodio finito | in corso | si ricava dalla definizione |
| Varianza degli shock permanenti, numeri in tabella | Jappelli e Pistaferri, CSEF WP 229, ricerca nel testo intero (50 pagine) e lettura delle pp. 16-19: https://www.csef.it/WP/wp229.pdf | non ci sono: le due tabelle riguardano tassi di risposta e panel; a p. 17 il testo dice solo che la varianza permanente cresce nel 1993 e poi è piatta. Resta la lettura dalla fig. 19 | letto |

La definizione sta nella pagina degli indicatori principali; quella delle serie annuali dettagliate (`lfsa_esms`, da cui viene `lfsa_ugad`) non definisce la durata. L'indagine è la stessa. Nessun numero del plugin ne dipende.

### Quota permanente di `importa-previdenza.py` (forchetta 20%-40%)

Lettura del **31/12/2026**: Carroll e Samwick, «The Nature of Precautionary Wealth» (*Journal of Monetary Economics* 40(1), 1997), copia dell'autore datata 20 marzo 1997, tabella 1 a p. 38 del PDF: https://www.econ2.jhu.edu/people/ccarroll/nature.pdf

| Dato | Valore | Natura |
|---|---|---|
| Campione | famiglie della Panel Study of Income Dynamics (Stati Uniti), redditi 1981-1987; N = 1325 nella tabella 1 | letto |
| Varianza permanente, campione intero | 0,0217 (errore standard 0,0029) | letto |
| Varianza transitoria, campione intero | 0,0440 (errore standard 0,0055) | letto |
| Varianza della variazione a `d` anni | `d · σ_perm² + 2 · σ_trans²` (equazione 6) | letto |
| Quota permanente della variazione a 1 anno | 0,0217 / (0,0217 + 2 × 0,0440) = 0,198 → `QUOTA_PERMANENTE` 0,20 | calcolo |
| `QUOTA_PERMANENTE_ALTA` | 0,40: l'estremo alto di 0,36-0,40, tabella GRID qui sopra (tutti i dipendenti privati, per eccesso) | calcolo |

La prima colonna della tabella 1 (0,0355) non è il denominatore: è il quadrato della variazione tra 1981 e 1987 diviso sei. Le due varianze sono stimate ammettendo che la parte transitoria sia correlata fino a due anni, mentre l'equazione 6 a un anno la presume indipendente: lo 0,20 è quindi un'approssimazione.

## Tasso reale privo di rischio (`R_F`)

Letture del **30/12/2026**. I valori coincidono con quelli dell'Appendice A della spec; il default resta 0,01.

| Dato | Fonte e indirizzo | Valore | Natura |
|---|---|---|---|
| Spot AAA a 10 anni, ultimo valore (29/12/2026) | BCE, `YC.B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y`: https://data-api.ecb.europa.eu/service/data/YC/B.U2.EUR.4F.G_N_A.SV_C_YM.SR_10Y?format=csvdata | 3,338% | letto |
| Spot AAA a 10 anni, inizio della serie | stessa serie | 06/09/2004; 5.705 osservazioni fino al 29/12/2026 | letto; conteggio nostro |
| Inflazione attesa di lungo periodo, 2026-Q4 | BCE SPF, `SPF.Q.U2.HICP.POINT.LT.Q.AVG`: https://data-api.ecb.europa.eu/service/data/SPF/Q.U2.HICP.POINT.LT.Q.AVG?format=csvdata | 2,019%; orizzonte di 4 o 5 anni di calendario secondo il trimestre | letto |
| Differenza di oggi | 3,338 − 2,019 | 1,32% | calcolo |
| Media lunga | per ogni trimestre, media giornaliera dello spot meno la SPF del trimestre; media dei 90 trimestri 2004-Q3 - 2026-Q4 (il primo è incompleto) | 0,14% | calcolo |
| Media degli ultimi 5 anni | media dei giorni dal 30/12/2021, ciascuno meno la SPF del suo trimestre | 0,35% | calcolo |
| BTP€i 2% 15/02/2037, rendimento lordo all'asta del 24/09/2026 | Banca d'Italia: https://www.bancaditalia.it/media/comunicati/documenti/2026-02/cs_aste_BTP_20260924.pdf | 2,42%, calcolato su capitale e interessi non rivalutati | letto |

La media lunga dipende da come si aggrega: facendola sui giorni invece che sui trimestri, o togliendo il primo trimestre che è incompleto, dà 0,12% (calcolo): si legge come «circa 0,1%». Lo spot della curva è in capitalizzazione continua (nome della serie); la differenza lo usa com'è, senza convertirlo in tasso annuo. Convertito, 3,338% diventa e^0,03338 − 1 = 3,394%, circa 0,06 punti in più, e la differenza sarebbe circa 1,38% (calcolo).

## File «3 Factors» di Kenneth French (importatore dei rendimenti non USA)

Letture del **30/12/2026**. I file scaricati non entrano nel repository; la fixture dei test (`tests/fixtures/french-3-factors-sintetico.csv`) ha la stessa struttura e numeri inventati.

| Dato | Fonte e indirizzo | Valore | Natura |
|---|---|---|---|
| File letto | Kenneth French Data Library: https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Developed_ex_US_3_Factors_CSV.zip | zip con un solo membro, `Developed_ex_US_3_Factors.csv`; righe CRLF, senza BOM | letto |
| Righe di testa | stesso file | «This file was created using the 202610 Bloomberg database.», riga vuota, «Missing data are indicated by -99.99.», tre righe vuote | letto |
| Sezione mensile | stesso file | intestazione `,Mkt-RF,SMB,HML,RF`; righe `AAAAMM` da 199007 a 202610, valori con spazi ai lati | letto |
| Sezione annuale | stesso file | riga « Annual Factors: January-December», di nuovo l'intestazione, righe `AAAA` dal 1991 al 2025; poi una riga vuota e la fine del file (nessuna riga di copyright) | letto |
| Anni della sezione annuale | stesso file | 35 (1991-2025), nessun `-99.99` nei valori | conteggio nostro |
| Unità, valuta, dividendi | pagina di descrizione: https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_3developed.html | «All returns are in U.S. dollars, include dividends and capital gains, and are not continuously compounded»; il fattore di mercato è il rendimento del portafoglio di mercato della regione meno il T-bill USA a un mese | letto |
| Unità dei valori | stesso file | percento (per esempio RF 1991 = 5.60) | letto dai valori: il file non lo scrive |
| Altri file regionali | https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Europe_3_Factors_CSV.zip e https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Developed_3_Factors_CSV.zip | stessa struttura, stessi anni (1991-2025) | letto |
| Azionario del 1991, ex USA | `Mkt-RF` 3,85 + `RF` 5,60 | 9,45% | calcolo |

`importa-rendimenti.py`, eseguito il 30/12/2026 sui tre file scaricati, scrive per ciascuno 35 anni (1991-2025) senza anni esclusi.
