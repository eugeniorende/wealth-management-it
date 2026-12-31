---
name: it-pianificazione
description: "Pianificazione pensionistica integrata per lavoratori dipendenti italiani: previdenza obbligatoria (INPS contributivo), complementare (fondi pensione, PIP, TFR) e proiezione del tenore di vita dopo la pensione. Usa questa skill quando l'utente parla di pensione futura, quando e quanto prenderò di pensione, conferimento del TFR, scelta del fondo pensione (negoziale, aperto, PIP), deduzione €5.300, anzianità contributiva, coefficiente di trasformazione, tasso di sostituzione, gap pensionistico, anticipata vs vecchiaia, riscatto della laurea, anticipazioni del fondo, capitale vs rendita, RITA, uscita anticipata con capitale-ponte, o chiede «ce la farò a mantenere lo stile di vita?». Legge l'estratto conto INPS e lo storico del fondo con gli script della skill. Per autonomi, partite IVA e forfettari usa `it-pianificazione-autonomi`. NON copre dipendenti pubblici, ricongiunzione e totalizzazione (rinvia a INPS o a un consulente). NON sostituisce un consulente previdenziale abilitato."
metadata:
  version: "0.17"
---

# it-pianificazione

Skill per la pianificazione pensionistica integrata di un lavoratore dipendente privato italiano. Coordina tre sottosistemi (obbligatoria, complementare, tenore di vita) per produrre proiezioni multi-anno e le leve da valutare, quantificate come scenari.

## Scope esplicito

**Cosa fa:**
1. **Proiezione previdenza obbligatoria**: stima del montante contributivo e dell'assegno pensionistico INPS atteso
2. **Proiezione previdenza complementare**: capitalizzazione contributi (TFR + volontari + datore) con tassazione finale
3. **Confronto TFR azienda vs fondo**: blocco «Confronto TFR» nel foglio Complementare dell'Excel (rivalutazione tassata al 17% e tassazione separata contro 15→9% sulle sole quote), con il vantaggio netto in euro di oggi
4. **Gap analysis tenore di vita**: confronto tra pensione totale attesa e spesa proiettata
5. **Leve da valutare**: pattern di copertura del gap, quantificati come scenari: la scelta resta all'utente
6. **Riscatto della laurea**: onere agevolato e ordinario, costo netto dopo la deduzione, rate, pensione in più e anticipo sull'anticipata ordinaria (`assets/riscatto-laurea.py`)

**Cosa NON fa:**
- ❌ Non copre lavoratori autonomi, P.IVA forfettari, casse professionali → usa la skill gemella `it-pianificazione-autonomi` (regime previdenziale e fiscale diverso: Gestione Separata 26,07%, no TFR, e per i forfettari il fondo pensione NON è deducibile)
- ❌ Non copre dipendenti pubblici (TFS vs TFR, regimi specifici)
- ❌ Non gestisce ricongiunzione e totalizzazione: dipendono dalla storia contributiva su più gestioni, quindi rinvia a INPS o a un patronato
- ⚠️ Il riscatto della laurea si stima, ma il dato esatto dell'onere lo dà INPS (simulazione sul portale), e per gli anni prima del 1996 l'ordinario segue la riserva matematica, che lo script non calcola
- ⚠️ Il foglio Excel è deterministico (scenari multipli a parametri editabili); il Monte Carlo c'è ma in uno script a parte (`montecarlo-pensione.py`), e simula il fondo pensione, non il pilastro pubblico (che è rivalutato al PIL, non al mercato)
- ❌ Non sostituisce il consulente previdenziale abilitato o il commercialista

## I tre sottosistemi (overview)

### Sistema 1: Previdenza obbligatoria (INPS)

Per i lavoratori senza contribuzione al 31/12/1995 (cioè tutti coloro nati dopo ~1976-1980), il sistema è interamente **contributivo**:

```
montante_contributivo = Σ (retribuzione_anno × 33%) × rivalutazione (media PIL nominale 5 anni)
pensione_lorda_annua = montante_contributivo × coefficiente_trasformazione_PROIETTATO(età_pensionamento)
                       # il coefficiente va proiettato in calo all'anno di pensionamento (vedi Step 2)
```

I coefficienti di trasformazione sono fissati per legge e aggiornati ogni 2 anni (in calo strutturale per via dell'aumento speranza di vita). Per il biennio 2027-2028 (decreto direttoriale del 16/10/2026, in vigore dal 1° gennaio 2027): a 67 anni = **5,514%** (era 5,608%); range 57-71 anni.

Vedi `references/previdenza-obbligatoria.md` per: tabella coefficienti completa, requisiti accesso (vecchiaia, anticipata ordinaria e contributiva, APE sociale; Quota 103 e Opzione donna solo per chi aveva già maturato i requisiti), tasso di sostituzione tipico, tassazione assegno pensione.

### Sistema 2: Previdenza complementare

Tre forme: fondo negoziale (di categoria), fondo aperto, PIP (Piano Individuale Pensionistico). Si alimenta con:

1. **TFR** (se conferito): ~6,91% della RAL annua + rivalutazione
2. **Contributo volontario lavoratore**: deducibile fino a **€5.300/anno** (era €5.164,57, alzato dalla Legge di Bilancio 2026)
3. **Contributo datore di lavoro**: se previsto da CCNL/contratto, **conta nel plafond** di €5.300 insieme ai contributi del lavoratore (art. 8 c. 4 D.Lgs. 252/2005); il TFR conferito no

Tassazione:
- Sui rendimenti annui (fase accumulo): **20%** (12,5% sulla quota in titoli di Stato whitelist)
- Sulle prestazioni finali: **15%** di base, scende di 0,30 punti % per ogni anno di partecipazione oltre il 15esimo, fino a un minimo del **9%** (al 35° anno), sui soli TFR conferito e contributi dedotti (rendimenti già tassati e non dedotti comunicati esclusi)

Vedi `references/previdenza-complementare.md` per: scelta tra forma (negoziale vs aperto vs PIP), conferimento TFR, scelta comparto (garantito/obbligazionario/bilanciato/azionario), anticipazioni, riscatti, opzione capitale vs rendita.

### Sistema 3: Proiezione tenore di vita

Gap analysis tra:
- **Pensione netta totale** = pensione obbligatoria netta + (eventuale) rendita complementare netta o equivalente di un capitale erogato
- **Spesa target post-pensione** = spesa attuale × fattore di trasformazione (cambia il mix: meno lavoro, più sanità, più tempo libero, ma di solito netto inferiore)

Strategie di copertura del gap (vedi `references/proiezione-tenore-vita.md`):
- Aumentare contribuzione complementare (entro €5.300 deducibili)
- Cambiare comparto (più rischio → più rendimento atteso, se orizzonte lungo)
- Ritardare pensionamento (più anni contribuzione + coefficiente più alto)
- Risparmio non previdenziale extra (PAC ETF, immobiliare, ecc.)
- Conferire TFR se ancora in azienda (scenario: vantaggio fiscale certo, rendimento incerto, scelta irrevocabile)

## Regole fiscali e contributive fondamentali (2026)

### IRPEF (Legge di Bilancio 2026, L. 199/2025)

| Scaglione | Aliquota |
|---|---|
| Fino a €28.000 | 23% |
| €28.001 - €50.000 | **33%** (ridotta da 35%) |
| Oltre €50.000 | 43% |

No tax area: €8.500 (dipendenti/pensionati). Detrazione lavoro dipendente max: €1.955. Detrazione pensione: art. 13 c. 3 TUIR (dal 2027 art. 13 c. 3 D.Lgs. 117/2026), formula nella sezione «Tassazione assegno pensionistico».

Sterilizzazione benefit per redditi > €200.000: le detrazioni per oneri al 19% (escluse le spese sanitarie), per erogazioni ai partiti politici e per premi di polizze contro eventi calamitosi sono ridotte di €440 (art. 16-ter c. 5-bis TUIR, introdotto dalla L. 199/2025; dal 2027 art. 18 c. 6 D.Lgs. 117/2026): neutralizza il risparmio massimo della riduzione di aliquota (2% × €22.000).

*Scaglioni IRPEF 2026 (art. 11 TUIR, mod. L. 199/2025 c. 3; dal 2027 art. 11 D.Lgs. 117/2026), detrazione lavoro dipendente max €1.955 e no tax area €8.500 (art. 13 TUIR; dal 2027 art. 13), riduzione di €440 per redditi > €200.000 (art. 16-ter c. 5-bis TUIR; dal 2027 art. 18 c. 6) — Verificato: 2026-10.*

### Contributi INPS lavoro dipendente privato

- **Aliquota di computo**: 33%
- **A carico lavoratore**: 9,19% (10% per la parte di reddito oltre la prima fascia di retribuzione pensionabile, €56.224 nel 2026)
- **A carico azienda**: 23,81%
- **Tetto contributivo annuo**: €122.295 nel 2026, Circ. INPS 6/2026 (oltre, no contribuzione obbligatoria — soglia post-1995)

### TFR (lavoratore dipendente privato)

- **Accantonamento annuo**: RAL_lordo × (1 / 13,5) ≈ 6,91% (formula esatta: RAL ÷ 13,5 deducendo lo 0,5% destinato a INPS Fondo di Garanzia)
- **Rivalutazione TFR in azienda**: 1,5% + 75% inflazione ISTAT (art. 2120 c.c.), con imposta sostitutiva del **17%** sulla rivalutazione di ogni anno
- **Tassazione TFR liquidato in azienda**: separata (artt. 17 e 19 TUIR; dal 2027 artt. 19 e 21 D.Lgs. 117/2026), sulle quote senza le rivalutazioni già tassate, all'aliquota media del «reddito di riferimento» (TFR × 12 / anni di servizio); gli uffici poi riliquidano sull'aliquota media dei 5 anni precedenti (tipicamente 23-30%)
- **Tassazione TFR conferito a fondo**: 15% scendente al 9% (vedi sopra) sulle sole quote di TFR; i rendimenti, già tassati ogni anno nel fondo, sono esclusi

### Tassazione assegno pensionistico

L'assegno pensione INPS è soggetto a IRPEF ordinaria con scaglioni standard. Si applicano:
- Detrazione pensionati (art. 13 c. 3 TUIR, dal 2027 art. 13 c. 3 D.Lgs. 117/2026; R = reddito complessivo): €1.955 fino a €8.500 (no tax area); 700 + 1.255 × (28.000 − R) / 19.500 fino a €28.000; 700 × (50.000 − R) / 22.000 fino a €50.000; zero oltre; +€50 tra €25.000 e €29.000 (c. 3-bis; dal 2027 art. 13 c. 4 D.Lgs. 117/2026). È la formula di `assets/netto-pensione.py`
- Addizionali regionali e comunali (variabili: 0,7-3,33% regionale, 0-0,9% comunale)

## Dove lavorare

I dati personali e i file compilati vivono nella **cartella di lavoro** dell'utente (per esempio `~/piano-finanziario/`; se il plugin è stato installato con Claude Code, è quella scelta all'installazione: `${user_config.cartella_lavoro}`; se il segnaposto qui sopra non è stato sostituito, chiedila all'utente), mai dentro il plugin: la copia installata si sovrascrive a ogni aggiornamento. Regole:

- i modelli Excel si **copiano** nella cartella di lavoro e si compilano lì, mai in `assets/`: `${CLAUDE_SKILL_DIR}/assets/proiezione-pensione.xlsx`;
- gli script si lanciano dalla cartella di lavoro con il loro percorso nel plugin, e il file da leggere si passa sempre come argomento (`--help` elenca argomenti e opzioni): `python "${CLAUDE_SKILL_DIR}/assets/importa-previdenza.py" estratto.xml fondo.csv --anonimo --json dati.json`, `python "${CLAUDE_SKILL_DIR}/assets/proiezione-inps.py" --from dati.json --json inps.json`;
- gli output (JSON, CSV degli ordini, documenti) finiscono nella cartella di lavoro, mai nel plugin.
- i JSON scritti con `--json` si vedono in grafico con `/cruscotto` (it-revisione, passo «Cruscotto grafico»), che chiede prima di pubblicare la pagina come Artifact.

`${CLAUDE_SKILL_DIR}` è la cartella di questa skill: Claude Code lo sostituisce con il percorso reale quando carica la skill (anche quando la skill la carica un comando: i comandi sono alias e non lanciano script). Dipendenze degli script: Python 3.11 o successivo con numpy (`pip install numpy`).

## Workflow operativo

### Step 1: Ingestion

**Percorso automatico (preferito)**: se l'utente ha i file reali, usare `assets/importa-previdenza.py`:

```bash
python "${CLAUDE_SKILL_DIR}/assets/importa-previdenza.py" estratto_inps.xml [storico_fondo.csv] [--anonimo] [--set ALIQUOTA_COMPUTO=0.25] [--json dati.json]
```

Con `--anonimo` lo script non stampa intestatario e data di nascita (l'età resta, arrotondata all'anno): proporlo quando l'output finisce in chat o in un documento da condividere. Con `--json` i parametri pronti finiscono in un file che gli script a valle leggono con `--from`, senza ricopiarli:

```bash
A="${CLAUDE_SKILL_DIR}/assets"      # dalla cartella di lavoro
python "$A/importa-previdenza.py" estratto.xml fondo.csv --anonimo --json dati.json
python "$A/proiezione-inps.py"     --from dati.json --json inps.json
python "$A/montecarlo-pensione.py" --from dati.json --from inps.json --json mc.json
python "$A/netto-pensione.py"      --from mc.json --json netto.json
# per l'uscita anticipata: un secondo Monte Carlo fino all'età di uscita (ANNI = 62 − età di oggi)
python "$A/montecarlo-pensione.py" --from dati.json --from inps.json --set ANNI=25 --json mc-uscita.json
python "$A/ponte-pensione.py"      --from inps.json --from mc-uscita.json --set ETA_USCITA=62 --json ponte.json
# riscatto della laurea (Pattern P7): costo e anticipo, poi la proiezione con il montante riscattato
python "$A/riscatto-laurea.py"     --from dati.json --from inps.json --set ANNI_RISCATTO=5 --json riscatto.json
python "$A/proiezione-inps.py"     --from riscatto.json --json inps-riscatto.json
```

Il report ha anche la sezione «VOLATILITÀ DEL REDDITO»: dalle retribuzioni degli anni interi, in termini reali, ricava la volatilità delle variazioni annue e ne dà un'indicazione per `sigma_h`, cioè quella volatilità moltiplicata per la radice della quota permanente. La quota non si misura da un estratto, quindi le indicazioni sono due: al 20%, la media misurata su famiglie americane da Carroll e Samwick (1997), campione intero, e al 40%, quanto danno al più i dati INPS su tutti i dipendenti privati italiani (una stima per eccesso). Il valore vero sta plausibilmente in mezzo: riporta la forchetta, non un valore solo. L'intervallo P10-P90 accompagna la prima e non conta questa ipotesi; il parametro pronto è quello al 20%. Servono almeno 8 variazioni tra anni pieni consecutivi: se sono meno, il report dice «non stimabile» e non dà indicazioni. Restano fuori, e il report li conta per motivo nella riga «Anni esclusi», gli anni parziali, quelli con disoccupazione indennizzata (riconosciuta dal testo della riga: un'euristica), quelli al massimale e quelli anomali; quando la variazione annua più ampia supera il 50%, un avviso la segnala, perché una riga doppia o degli arretrati gonfiano l'indicazione. La lente del capitale umano (`it-pianificazione-obiettivi`) continua a usare il valore del profilo: chi vuole un'indicazione la scrive in `persona.override.sigma_h`, e muove solo la fascia P10-P90 della proiezione.

Ogni `--from` applica solo le chiavi che riconosce e le stampa (`[from] inps.json: PENSIONE_INPS_ANNUA=…`); `--set` prevale su `--from`; `--help` di ogni script elenca le chiavi lette. Il ponte vuole il montante del fondo **all'uscita**, non alla vecchiaia: se riceve il `mc.json` della vecchiaia si ferma e indica il valore di `ANNI` con cui rigenerarlo. Lo stesso fa il riscatto se un `--set` di età contraddice il JSON della proiezione; il JSON del riscatto porta l'età di uscita, mentre gli altri `--set` di scenario della prima proiezione vanno ripetuti nella seconda. Dopo un aggiornamento del plugin rilancia la catena dall'inizio: i JSON salvati portano i numeri della versione che li ha scritti (dalla 0.13.0 i coefficienti sono quelli del 2027-2028).

Legge l'**estratto conto contributivo INPS** (XML dal portale) e lo **storico movimenti del fondo pensione** (CSV), e produce: anzianità e retribuzioni per anno, la ricostruzione del montante contributivo (contributi × aliquota, capitalizzati coi tassi ufficiali ISTAT — tabella verificata nello script, ±qualche % rispetto al dato esatto de "La mia pensione futura"), montante del fondo per comparto con stima euristica del mix azionario, versamenti per anno/fonte, e il blocco di parametri pronti per `proiezione-inps.py` e `montecarlo-pensione.py`. I dati reali battono sempre quelli dichiarati a memoria.

**Percorso manuale**: raccogliere obbligatoriamente:

**Dati anagrafici e lavorativi:**
- `data_nascita` (o età corrente)
- `sesso` (rilevante per requisiti pensione anticipata)
- `eta_pensionamento_target` (default: 67 = vecchiaia; opzioni: 64 anticipata contributiva, 67 vecchiaia, 70 ritardata)
- `RAL_lordo_attuale` (€)
- `anni_anzianita_INPS_correnti` (a oggi)
- `montante_INPS_corrente` (€, dal **estratto conto INPS** — il dato esatto; se assente viene stimato dalla RAL e dall'anzianità)
- `eta_inizio_lavoro` (per calcolare anzianità totale stimata)
- `crescita_retributiva_attesa` (default: 1,5%/anno + inflazione)

**Stato TFR:**
- `tfr_in_azienda_residuo` (€, se ancora in azienda)
- `tfr_conferito_a_fondo` (sì/no, da quando)

**Fondo pensione esistente (se applicabile):**
- `tipo_fondo` (negoziale/aperto/PIP)
- `nome_fondo` (per riferimento)
- `montante_accumulato_corrente` (€)
- `contributo_volontario_annuo` (€)
- `contributo_datore_annuo` (€, se previsto)
- `comparto_scelto` (garantito/obbligazionario/bilanciato/azionario)
- `anni_partecipazione_correnti`

**Spese e obiettivi:**
- `spese_mensili_attuali` (€, breakdown opzionale: casa, alimentazione, trasporti, salute, tempo libero, altro)
- `aspettativa_spese_pensione` (% delle correnti, default: 75-80%)
- `priorita_lascito` (se l'utente ha figli/eredi e considera importante il lascito → influenza scelta capitale vs rendita)

**Altri redditi (opzionali ma utili):**
- `redditi_locazione_annui`
- `patrimonio_finanziario_attuale`

Se manca un dato critico (RAL, anzianità, età) → CHIEDERE, non inventare.

### Step 2: Calcolo previdenza obbligatoria

Lo script `assets/proiezione-inps.py` implementa questo calcolo in forma parametrica ed eseguibile: montante attuale + contributi futuri (RAL con crescita reale) capitalizzati al PIL reale, coefficiente di trasformazione dalla tabella vigente 2027-2028 (decreto del 16/10/2026) con riduzione parametrica per l'allungamento della speranza di vita, e **tabella di sensibilità 3×3** sui due parametri fuori dal controllo dell'utente (PIL reale × riduzione coefficienti). Preferirlo al calcolo a mano: rispetta la meccanica L.335/1995 (l'ultimo anno di contributi non si rivaluta) e rende confrontabili gli scenari. Lo pseudocodice sotto resta la specifica di riferimento.

```pseudocodice
# 1) Montante GIÀ MATURATO a oggi — usare il valore REALE dall'estratto conto INPS
#    (sito INPS → "La mia pensione futura" o estratto conto contributivo). È il dato ESATTO,
#    e va preferito a qualsiasi stima. Nell'Excel: cella "Montante INPS da estratto conto".
montante_oggi = montante_da_estratto_conto              # se disponibile

#    FALLBACK se non disponibile (stima): tiene conto sia della RAL passata più bassa
#    (cresciuta a g) sia della rivalutazione dei contributi già versati (a riv), anno per anno.
#    k = anni fa (k=1 è l'anno scorso); il massimale è costante in euro di oggi e il contributo
#    dell'anno scorso non si è ancora rivalutato (L. 335/1995):
montante_oggi ≈ Σ(k=1..anzianità) min(RAL_attuale / (1+g)^k, massimale) × 0,33 × (1+riv)^(k-1)
#    Senza massimale si avvicina alla vecchia stima grezza (anzianità × RAL × 0,33) quando
#    riv ≈ g, perché i due effetti si compensano; diverge (correttamente) quando differiscono.

# 2) Proiezione FUTURA anno per anno (foglio "Pubblica"), in euro di oggi: ogni anno il
#    montante è rivalutato al PIL reale e vi si aggiunge il contributo dell'anno
#    (min(RAL_crescente, massimale) × 33%), che si rivaluta solo dall'anno dopo.
#    La rivalutazione si applica ANNO PER ANNO: ogni contributo futuro è rivalutato solo
#    per gli anni che gli restano (una rivalutazione "in blocco" sull'intera somma sovrastima).
anni_residui = eta_pensionamento_target - eta_corrente
montante_finale = proiezione_anno_per_anno(montante_oggi, RAL_crescente, rivalutazione, anni_residui)

# 3) Pensione lorda — il coefficiente va PROIETTATO in calo all'anno di pensionamento.
# I coefficienti calano ~1,8% per biennio (speranza di vita in aumento). Usare quello
# ATTUALE per una pensione lontana sovrastima l'assegno (errore comune e grave).
coefficiente_attuale = coefficiente_trasformazione(eta_pensionamento_target)  # da tabella del decreto 16/10/2026
bienni_mancanti = anni_residui / 2
coefficiente_proiettato = coefficiente_attuale × (1 - decadimento_biennale)^bienni_mancanti
                          # decadimento_biennale ≈ 0,018 (1,8%); usare 0 solo per scenario "congelato"
pensione_lorda_annua = montante_finale × coefficiente_proiettato

# Pensione netta
detrazione_pensionati = calcola_detrazione(pensione_lorda_annua)  # art. 13 c. 3 TUIR (dal 2027 stesso articolo e comma), come netto-pensione.py
IRPEF = applica_scaglioni(pensione_lorda_annua) - detrazione_pensionati
addizionali = pensione_lorda × ~2%  # stima medio
pensione_netta_annua = pensione_lorda_annua - IRPEF - addizionali
```

> **Il montante di partenza è il dato che più conta, e il più incerto da stimare.** La stima dipende dall'intera carriera passata, che la formula non conosce: per questo va sempre chiesto all'utente il **montante reale dall'estratto conto INPS** (gratis sul sito INPS). La stima è solo un ripiego ed è dichiarata tale.

**Esempio del perché conta** (caso d'esempio: 37 anni, pensione a 67 = 30 anni di orizzonte):
- Coefficiente attuale a 67 anni: 5,514%
- Coefficiente proiettato al 2056 (15 bienni × −1,8%): **4,199%**
- Su un montante di €786k: pensione lorda €33.004 col proiettato, contro €43.340 col coefficiente attuale (sovrastima del 31%!). Il tasso di sostituzione passa da un irrealistico 78% a un realistico 59%.

Output Step 2:
- Pensione lorda mensile/annua attesa
- Pensione netta mensile/annua attesa
- Tasso di sostituzione lordo (= pensione_lorda / RAL_finale_stimata)
- Tasso di sostituzione netto (= pensione_netta / RAL_netta_finale)

⚠️ Disclaimer numerico obbligatorio: indicare *sempre* che il calcolo è una stima basata su assunzioni di crescita retributiva, rivalutazione PIL e proiezione del coefficiente di trasformazione — tutte soggette a variazione su orizzonti multidecennali. In particolare il coefficiente è proiettato in calo (default 1,8%/biennio): l'entità reale del calo è incerta, quindi la pensione stimata è un ordine di grandezza, non un valore preciso.

### Step 3: Calcolo previdenza complementare

```pseudocodice
# Contributi annui al fondo
contributo_tfr_annuo = RAL × 0,0691  # se conferito
contributo_volontario = input_utente
contributo_dovuto = input_utente  # minimo del lavoratore da CCNL, se previsto
contributo_datore = input_utente  # da CCNL
contributi_totali_annui = contributo_tfr_annuo + contributo_volontario + contributo_dovuto + contributo_datore

# Beneficio fiscale annuo dalla deduzione: lavoratore e datore condividono il plafond
# di €5.300 (il TFR no); il volontario deduce solo lo spazio lasciato da datore e dovuto
aliquota_marginale = max_aliquota_irpef_applicata(RAL)  # 23%, 33%, o 43%
gia_dedotti = contributo_datore + contributo_dovuto
volontario_deducibile = min(5300, gia_dedotti + contributo_volontario) - min(5300, gia_dedotti)
risparmio_fiscale_annuo = volontario_deducibile × aliquota_marginale
# i contributi oltre il plafond vanno comunicati al fondo entro il 31/12 dell'anno successivo

# Proiezione montante
rendimento_lordo_comparto = parametro(comparto)
# Tipici: garantito 1-2%, obbligazionario 2-3%, bilanciato 3-4,5%, azionario 5-7%
rendimento_netto_annuo = rendimento_lordo × (1 - 0,20)  # ~tassa 20%, ~12,5% per quota titoli stato
# i tipici sopra sono nominali: l'Excel e lo Step 4 sono in euro di oggi e vogliono il REALE
rendimento_reale ≈ rendimento_netto_annuo − costi − inflazione  # bilanciato ~2,5% (come montecarlo-pensione.py)
montante_finale = capitalizza(montante_attuale, contributi_totali_annui, rendimento_netto_annuo, anni_residui)

# Tassazione finale
anni_partecipazione_totali = anni_partecipazione_correnti + anni_residui
aliquota_finale = max(9%, 15% - 0,30% × max(0, anni_partecipazione_totali - 15))
prestazione_lorda = montante_finale
# base imponibile: TFR conferito + contributi dedotti; esclusi i rendimenti già tassati
# e i contributi non dedotti comunicati al fondo (art. 11 c. 6 D.Lgs. 252/2005; dal 2027 art. 258 c. 4 D.Lgs. 117/2026)
prestazione_netta = montante_finale - (tfr_conferito + contributi_dedotti) × aliquota_finale
```

Confronto chiave: **TFR azienda vs TFR conferito al fondo**, sulle medesime ipotesi di RAL e durata:
- TFR azienda: capitale netto = TFR_rivalutato − quote × aliquota_media_separata (~23-27%); la rivalutazione (1,5% + 75% dell'inflazione) paga già il 17% ogni anno
- TFR fondo: capitale netto = montante_TFR − quote × aliquota_fondo (9-15%); i rendimenti, già tassati al 20%, non pagano altro

Il foglio Complementare dell'Excel fa il conto (blocco «Confronto TFR»): con RAL €40.000 per 30 anni, inflazione 2% e comparto al 2,5% reale il fondo vale ~€40.100 netti in più in euro di oggi, di cui ~€7.700 di tasse risparmiate (a scaglioni di oggi) e il resto dal rendimento atteso, che è incerto. Il vantaggio fiscale è certo, quello di rendimento no. Si conferisce il TFR futuro: quello già maturato di regola resta in azienda, e con il TFR ancora in azienda il blocco confronta le sole quote future.

### Step 4: Proiezione tenore vita

```pseudocodice
# Spesa target post-pensione
spesa_attuale = input_utente
fattore_riduzione = input_utente OR default 0.78  # 78% delle correnti
spesa_target_annua = spesa_attuale × 12 × fattore_riduzione

# Pensione totale netta
# Se previdenza complementare → rendita: assumere conversione ~5-6% del montante
# Se previdenza complementare → capitale (max 50%; il resto in rendita vitalizia o, dal 2026,
#   a durata definita, con prelievi o frazionata): il capitale non è rendita, va gestito come patrimonio
rendita_complementare_netta_annua = capitale_complementare_netto × tasso_conversione_rendita

reddito_pensione_totale = pensione_pubblica_netta_annua + rendita_complementare_netta_annua

gap_annuo = spesa_target_annua - reddito_pensione_totale
gap_percentuale = gap_annuo / spesa_target_annua
```

### Step 5: Leve da valutare (scenari, non raccomandazioni)

Per ciascun pattern di copertura, quantificare l'impatto come scenario, con costi e vincoli: la scelta resta all'utente.

- **Pattern P1 — Usare lo spazio deducibile**: se contributi del lavoratore e del datore insieme non saturano i €5.300/anno, calcolare il delta montante finale + il risparmio IRPEF cumulato. Lo spazio residuo è un tetto fiscale, non un importo consigliato: dipende da liquidità, fondo di emergenza e alternative
- **Pattern P2 — Cambiare comparto**: se l'utente è in garantito con 25+ anni alla pensione, mostrare il delta atteso passando a bilanciato/azionario
- **Pattern P3 — Ritardare pensionamento**: confronto 64/67/70 anni — più anni contributi + coefficiente migliore + meno anni di pensione (ma tenore di vita)
- **Pattern P4 — Conferire TFR**: se ancora in azienda, simulare il delta cumulato sulle quote future di TFR (il maturato resta in azienda), come scenario: la scelta è irrevocabile
- **Pattern P5 — Risparmio non previdenziale**: copertura del residuo gap via PAC ETF (rinviare a competenze separate)
- **Pattern P6 — Uscita anticipata con capitale-ponte** («posso smettere a X anni?»): `ponte-pensione.py` simula il capitale che copre gli anni dall'uscita alla vecchiaia, in euro di oggi, con la probabilità di farcela e il capitale necessario per confidenza; vedi «Uscita anticipata e RITA» qui sotto
- **Pattern P7 — Riscattare la laurea**: `riscatto-laurea.py` mette a confronto agevolato e ordinario (costo lordo e netto, rata, pensione in più, anni di pensione per rientrare) e mostra di quanto si anticipa la pensione anticipata ordinaria; con `--json` passa il montante con il riscatto a `proiezione-inps.py --from` (comandi nello Step 1). Prima di lanciarlo chiedere: gli anni del corso legale ancora riscattabili, cioè non fuori corso né già coperti da contributi (`ANNI_RISCATTO`; il default di 5 anni non va usato al posto del dato); quanti cadono prima del 1996 (`ANNI_PRIMA_DEL_1996`: per quelli l'onere lo calcola solo INPS); il sesso (`SESSO='F'` per le donne, il requisito dell'anticipata è un anno più basso); rate o unica soluzione (`RATE_MENSILI`); l'anzianità di oggi se manca l'estratto (`ANZIANITA_ATTUALE`). È uno scenario: conta soprattutto per chi punta all'anticipata o rischia di non arrivare a 20 anni di contributi. Dettagli e fonti in `references/previdenza-obbligatoria.md`, «Riscatto della laurea»

Per ogni pattern: pro, contro, vincoli (es. €5.300 cap, rischio comparto), orizzonte temporale.

**Uscita anticipata e RITA.** La RITA (Rendita integrativa temporanea anticipata, art. 11 c. 4-4-quater D.Lgs. 252/2005; dal 2027 la tassazione è all'art. 258 c. 1 D.Lgs. 117/2026) eroga il montante del fondo, tutto o in parte, a rate fino all'età di vecchiaia. Requisiti di legge: cessazione dell'attività, vecchiaia entro 5 anni e almeno 20 anni di contributi nei regimi obbligatori (c. 4); oppure inoccupazione da oltre 24 mesi e vecchiaia entro 10 anni (c. 4-bis); la prassi della COVIP chiede anche 5 anni di partecipazione alla complementare. La parte imponibile è tassata al 15%, ridotto di 0,30 punti per anno oltre il 15° di partecipazione, fino al 9% (c. 4-ter). `ponte-pensione.py` la integra nel capitale-ponte e quantifica i **costi permanenti** dell'uscita: contributi INPS che non si versano, versamenti al fondo che si fermano, montante consumato in RITA che non sarà rendita a 67 anni. Il montante da usare è quello del fondo **all'uscita** (secondo Monte Carlo, Step 1). Si presenta come scenario: la scelta di smettere prima resta all'utente.

## Formato output

Report markdown in 5 sezioni + (su richiesta) Excel di proiezione.

### 1. Stato attuale

| Voce | Valore |
|---|---|
| Età corrente / Età target pensionamento | XX / 67 |
| RAL attuale | €XX.XXX |
| Anzianità INPS | XX anni |
| TFR (azienda residuo / conferito) | €XX.XXX / €XX.XXX |
| Fondo pensione esistente | Tipo, montante, comparto |
| Spesa mensile attuale | €X.XXX |

### 2. Proiezione previdenza obbligatoria

- Pensione lorda annua attesa a età target
- Pensione netta annua/mensile
- Tasso di sostituzione lordo e netto
- Coefficiente applicato e disclaimer aggiornamento biennale

### 3. Proiezione previdenza complementare

- Montante atteso a pensionamento (per comparto attuale)
- Tassazione finale stimata (aliquota e valore)
- Beneficio fiscale cumulato dalle deduzioni
- Confronto TFR azienda vs fondo (delta in €)

### 4. Gap analysis tenore di vita

- Reddito pensionistico totale netto atteso
- Spesa target post-pensione
- Gap (assoluto e %)
- Sensitivity: scenari conservativo / base / ottimistico (basati su variazioni di crescita retributiva, rivalutazione PIL, rendimento comparto)

### 5. Leve da valutare

Lista dei pattern applicabili, come scenari quantificati e ordinati per impatto stimato (la scelta resta all'utente):
- Cosa cambia
- Perché
- Quanto cambia il gap
- Vincoli e rischi

### Excel allegato (su richiesta)

Il template `assets/proiezione-pensione.xlsx` (incluso nella skill) è il deliverable Excel pronto all'uso. Contiene 5 fogli:

- **Input**: tutti i parametri editabili dall'utente (testo blu), in euro di oggi. Età, RAL, anzianità INPS, crescita retributiva reale, **PIL reale** (default 0,5%, come `proiezione-inps.py`), inflazione, **decadimento del coefficiente per biennio** (default 1,8%), stato TFR, parametri fondo pensione, spese, massimale contributivo 2026. Le formule (testo nero) calcolano i valori derivati: anni residui, aliquota IRPEF marginale, aliquota fondo finale, spesa annua target, e il **coefficiente proiettato all'anno di pensionamento**.

- **Coefficienti**: tabella ufficiale completa del decreto 16/10/2026 (15 valori 57-71 anni) con note operative. Se hai compilato il foglio prima della 0.13.0, aggiorna il foglio Coefficienti della tua copia con la tabella 2027-2028 (o ricopia il modello e riporta i tuoi input).

- **Pubblica**: proiezione INPS anno per anno (50 righe), con risultati finali aggregati: contributi fino al massimale, rivalutazione dall'anno successivo al versamento (L. 335/1995). Mostra **sia il coefficiente attuale 2027-2028** (come riferimento) **sia quello proiettato** all'anno di pensionamento (quello effettivamente usato per la pensione), così la differenza è visibile. Poi pensione lorda, IRPEF, detrazione pensionati, addizionali, pensione netta, tasso di sostituzione.

- **Complementare**: proiezione fondo pensione anno per anno (TFR se conferito, contributi del lavoratore e del datore, rendimenti), con quota deducibile e non dedotto da comunicare (plafond condiviso), spazio deducibile residuo, prestazione finale netta (tassa sui soli TFR e contributi dedotti), rendita stimata, risparmio IRPEF sulla quota deducibile e il **confronto TFR in azienda vs fondo**.

- **Scenari**: confronto Conservativo / Base / Ottimistico, tutto in euro di oggi. Base coincide con i fogli di calcolo; gli altri due ricalcolano pensione INPS e fondo con crescita RAL, PIL reale, decadimento del coefficiente e rendimento della propria colonna. GAP (spesa target − reddito pensione) in euro di oggi e, in una riga a parte, in € del pensionamento. Con il TFR in azienda il suo netto è capitale fuori dal gap (riga 16), tradotto in rendita equivalente al 5,5% nella riga 34 per confrontare le due scelte. Le soglie fiscali (scaglioni, plafond) restano quelle di oggi in euro di oggi.

Il template usa convenzioni industry-standard (blu = input, nero = formule, verde = cross-sheet) e si auto-aggiorna quando l'utente modifica le celle blu. Il ricalcolo in locale italiano con LibreOffice (CI) verifica che nessuna cella vada in errore. **Il coefficiente di trasformazione è proiettato in calo** all'anno di pensionamento (non usa quello attuale), così la pensione stimata è realistica anche su orizzonti lunghi.

✅ **Montante INPS iniziale**: il template ora accetta il **montante reale dall'estratto conto INPS** (cella dedicata nel foglio Input) e lo usa quando valorizzato — è il dato esatto. Se assente, la stima di ripiego non è più la grezza `anzianità × RAL × 33%` ma la somma anno per anno di `min(RAL/(1+g)^k, massimale) × 33% × (1+rivalutazione)^(k−1)`, che tiene conto della retribuzione passata più bassa, del massimale (costante in euro di oggi) e della rivalutazione dei contributi già versati (e si avvicina alla grezza quando i due effetti si compensano). Resta comunque preferibile inserire il valore reale (gratis sul portale INPS, www.inps.it, area riservata con SPID, CIE o CNS: servizio "Estratto conto contributivo").

### Disclaimer (obbligatorio in fondo)

> **Disclaimer**: questo report ha finalità informative di pianificazione personale. Non costituisce consulenza previdenziale, fiscale, finanziaria o di investimento professionale. Le proiezioni si basano su assunzioni (crescita retributiva, rivalutazione PIL, rendimento fondi, inflazione) che possono divergere significativamente nell'arco di 20-40 anni. I coefficienti di trasformazione INPS sono aggiornati ogni 2 anni e tendono al ribasso. La normativa fiscale (deducibilità, scaglioni IRPEF, tassazione fondi) è soggetta a modifiche con le Leggi di Bilancio annuali. Per situazioni specifiche (riscatto laurea, totalizzazione, lavoratori usuranti, opzioni anticipate, lavoratore dipendente pubblico con TFS, doppia gestione INPS+cassa) consultare un patronato o consulente previdenziale abilitato.

## Anti-pattern (NON FARE MAI)

- ❌ Confrontare TFR azienda vs fondo solo sui rendimenti — la tassazione (separata ~23-27% contro 9-15% sulle sole quote) è il vantaggio certo; quello di rendimento dipende dal comparto
- ❌ Assumere coefficienti di trasformazione fissi nel tempo — calano ~1,8% ogni biennio. Per pensioni lontane si DEVE proiettare il coefficiente in avanti (vedi Step 2), non usare quello attuale: su 30 anni la sovrastima della pensione arriva al 30%. L'Excel della skill lo fa automaticamente tramite il parametro "Decadimento coefficiente / biennio".
- ❌ Promettere pensioni in valore nominale a 30+ anni come fossero certezze — l'inflazione e i cambi normativi rendono ogni stima un range, non un punto
- ❌ Calcolare il "tasso di sostituzione" senza specificare se lordo o netto — sono valori diversi (il netto è quasi sempre più alto del lordo per via delle detrazioni pensionati)
- ❌ Dimenticare il beneficio fiscale immediato del contributo volontario al fondo (per RAL nel secondo scaglione, con €800 di contributo datore: (€5.300 − €800) × 33% = €1.485 di risparmio IRPEF annuo)
- ❌ Confondere "comparto garantito" con "investimento sicuro": il garantito ha rendimento atteso 1-2% lordo, sotto inflazione media → erosione del potere d'acquisto
- ❌ Raccomandare di non aderire a fondo pensione "perché non si fida" senza quantificare il costo opportunità
- ❌ Trattare l'opzione capitale al pensionamento (max 50% del montante, art. 11 c. 3; il 100% solo se la rendita sul 70% del montante è sotto il 50% dell'assegno sociale) come reddito pensionistico — è patrimonio, va gestito separatamente
- ❌ Dimenticare il contributo datore di lavoro: è "soldi gratis" se previsto dal CCNL e si attiva solo aderendo
- ❌ Ignorare che per dipendenti pubblici (Cassa CPDEL, CPI, ecc.) le regole sono **diverse** — questa skill NON li copre

## Riferimenti

- `references/previdenza-obbligatoria.md` — sistema contributivo INPS, tabella coefficienti, requisiti accesso pensione, riscatto della laurea, tassazione assegno
- `references/previdenza-complementare.md` — forme (negoziale/aperto/PIP), conferimento TFR, deduzione €5.300, comparti, tassazione fondi
- `references/superstiti-e-invalidita.md` — pensione ai superstiti (a chi spetta, quote, cumulo con i redditi, soglie 2026), pensione di inabilità con la maggiorazione, assegno ordinario, Gestione Separata, fondo e TFR in caso di morte; che cosa ne semplifica `fabbisogno-protezione.py`
- `references/proiezione-tenore-vita.md` — metodologia gap analysis, parametri scenari, strategie di copertura
- `references/montecarlo-pensione.md` — la dimensione **stocastica** della proiezione: perché i due pilastri hanno rischi opposti (il pubblico INPS è rivalutato al PIL, non al mercato → àncora deterministica; il fondo pensione è esposto al mercato → Monte Carlo), e la lettura onesta che ne segue (tutta la dispersione del tasso di sostituzione viene dal complementare)
- `references/integrazione-fiscale-joint.md` — pattern fiscali joint con `it-tax-optimization`: allocazione risparmio extra, realizzo plus + deduzione fondo, sterilizzazione redditi alti
- `assets/proiezione-pensione.xlsx` — template Excel editabile con 5 fogli (Input, Coefficienti, Pubblica, Complementare, Scenari), in euro di oggi, deterministico, con coefficiente proiettato all'anno di pensionamento e cella dedicata per il **montante INPS reale da estratto conto** (con stima di ripiego migliorata se assente)
- `assets/importa-previdenza.py` — legge l'estratto conto INPS (XML) e lo storico del fondo pensione (CSV): anzianità, retribuzioni, montante ricostruito, mix del fondo, indicazione per `sigma_h` dalla volatilità delle retribuzioni; `--anonimo` per non stampare i dati personali, `--json` per la catena dello Step 1
- `assets/proiezione-inps.py` — proiezione parametrica della pensione INPS in euro di oggi, con il coefficiente proiettato all'età di pensionamento e la sensibilità a PIL reale e coefficienti; avvisa se la posizione è mista (retribuzioni prima del 1996)
- `assets/netto-pensione.py` — dal lordo al netto: IRPEF da pensionato, detrazioni e addizionali sulla pensione INPS, tassazione agevolata della rendita del fondo; il tasso di sostituzione **netto** è quello che misura il tenore di vita
- `assets/riscatto-laurea.py` — riscatto della laurea, agevolato e ordinario a confronto: onere, costo netto dopo la deduzione, rata, pensione lorda in più, anni per rientrare e anticipo sull'anticipata ordinaria; legge con `--from` il JSON di `importa-previdenza.py` e di `proiezione-inps.py`, e con `--json` passa il montante con il riscatto a `proiezione-inps.py --from` (Pattern P7)
- `assets/ponte-pensione.py` — «posso smettere a X anni?»: Monte Carlo del capitale-ponte dall'uscita alla vecchiaia, RITA integrata, costi permanenti dell'uscita (vedi «Uscita anticipata e RITA»)
- `assets/montecarlo-pensione.py` — il **Monte Carlo** del tasso di sostituzione: àncora l'INPS al valore deterministico del foglio e simula solo il fondo pensione via block bootstrap sulla serie storica USA nominale in dollari (Damodaran), di cui di default usa solo la forma: la media è ricentrata sul rendimento reale del comparto; con `RICENTRA_MEDIA = False` la serie si deflaziona anno per anno (stesso motore di obiettivi). Restituisce i percentili del tasso di sostituzione, la probabilità di una soglia obiettivo, e la decomposizione àncora-pubblica / banda-di-mercato-complementare. Richiede numpy; usa `rendimenti-storici.csv`
- `assets/rendimenti-storici.csv` — serie annuale azionario/obbligazionario (Damodaran/NYU Stern, 1928–2025) per il bootstrap; con `--set FILE_STORICO=…` `montecarlo-pensione.py` e `ponte-pensione.py` leggono una serie non USA (come importarla: `mercati-e-correlazione.md` di `it-pianificazione-obiettivi`, «Una serie non USA»)
