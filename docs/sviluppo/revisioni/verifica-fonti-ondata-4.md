# Ondata 4 — verifica alle fonti primarie

Rilettura dei dati normativi della spec `docs/sviluppo/specs/2026-12-29-ondata-4-protezione-design.md` (§12 e Appendice A) prima di scrivere i marcatori «Verificato: 2026-12». Tutte le letture sono del **29/12/2026**.

- **confermato**: letto sul testo primario indicato; può stare dentro un marcatore.
- **da verificare**: la fonte primaria non è stata aperta o non risponde alla domanda; resta fuori dai marcatori.
- **smentito**: la fonte dice altro rispetto alla spec o allo script.

**Come sono scritti gli indirizzi.** `NTV:<atto>` sta per `https://www.normattiva.it/uri-res/N2Ls?urn:nir:stato:<atto>!vig=2026-12-29`. `INPS-B:<atto>` sta per `https://servizi2.inps.it/servizi/Bussola/VisualizzaDoc.aspx?sVirtualURL=%2FCircolari%2F<atto>.htm`. `INPS-S:<atto>` sta per `https://www.inps.it/content/dam/inps-site/it/scorporati/circolari-e-messaggi/<atto>.pdf`. `ADE:<atto>` sta per `https://www.agenziaentrate.gov.it/portale/documents/20143/<atto>`. Per i testi unici allegati a un decreto l'indirizzo che apre l'articolo giusto ha `:1` prima di `~art`: senza, si legge l'articolo del decreto di approvazione.

## Cosa la verifica ha cambiato

| # | Dato | Prima | Dopo la lettura |
|---|---|---|---|
| 1 | Tetto alle spese detraibili superato (spec §7.1 punto 3) | «la riduzione si ripartisce in proporzione» come regola | **Smentito**: la circolare 6/E/2025 (pp. 12-14) e le istruzioni del 730/2026 (casella «Riordino delle detrazioni non automatizzato») fanno scegliere al contribuente quali spese contare, con priorità possibile a quelle con la detrazione più alta. Lo script ora conta i premi per ultimi, dopo le altre spese dichiarate: la detrazione è quanto il premio aggiunge, la lettura prudente. È una convenzione; l'avviso la dichiara e dà la detrazione con i premi per primi |
| 2 | Aliquota di computo della maggiorazione di inabilità | «non verificata su fonte primaria» | **Confermata** al 33% per i dipendenti (circolare 180/1996 § 3.2); in Gestione Separata è quella vigente nella gestione alla decorrenza (circolare 184/2015 § 5.2.1). L'avviso dello script tiene solo l'approssimazione vera, la RAL al posto della media |
| 3 | Computo in Gestione Separata | 25% per tutti | **Smentito in parte**: 25% per i professionisti con partita IVA, 33% per i collaboratori iscritti in via esclusiva, 24% per chi ha un'altra copertura o una pensione. Il valore dello script non cambia; un avviso nuovo dice i tre casi |
| 4 | Requisito «3 anni negli ultimi 5» della pensione ai superstiti | attribuito all'art. 13 RDL 636/1939, con rinvio all'art. 9 n. 2 | **Smentito il riferimento, confermato il valore**: l'art. 9 n. 2 chiede 5 anni di cui **uno** nell'ultimo quinquennio e l'art. 4 L. 222/1984 porta a tre l'anno per assegno e pensione di inabilità. Per i superstiti la regola «15 anni, oppure 5 di cui 3» è enunciata dalla circolare INPS 185/2015 § 1 e dalla scheda INPS: è questa la fonte citata ora |
| 5 | Riduzione di 440 euro | «totale delle detrazioni al 19%» | **Precisato**: le spese sanitarie sono escluse; vi rientrano anche le erogazioni ai partiti e i premi per eventi calamitosi. Avviso corretto |

## Previdenza

| Dato | Valore | Norma | Indirizzo letto | Data | Esito |
|---|---|---|---|---|---|
| Beneficiari e aliquote della pensione ai superstiti | coniuge 60%; ogni figlio 20% con il coniuge, 40% senza; minimo 60%, massimo 100%; genitori oltre 65 anni e fratelli inabili 15% ciascuno | art. 22 L. 903/1965, che sostituisce l'art. 13 RDL 636/1939 | NTV:legge:1965-07-21;903~art22 · NTV:regio.decreto.legge:1939-04-14;636~art13 | 29/12/2026 | confermato |
| Un solo figlio senza coniuge | 70% | art. 1 c. 41 L. 335/1995 | NTV:legge:1995-08-08;335~art1 | 29/12/2026 | confermato |
| Età dei figli | minori di 18; 21 se a scuola; 26 all'università, entro la durata legale; inabili senza limite, a carico | art. 22 L. 903/1965 | come sopra; scheda INPS «Pensione ai superstiti» | 29/12/2026 | confermato |
| Requisito contributivo | 15 anni, oppure 5 di cui 3 nell'ultimo quinquennio | circolare INPS 185/2015 § 1 | INPS-B:Circolare+numero+185+del+18-11-2015 | 29/12/2026 | confermato (vedi sopra, punto 4) |
| Unione civile | equiparata al coniuge | art. 1 c. 20 L. 76/2016 | NTV:legge:2016-05-20;76~art1 | 29/12/2026 | confermato |
| Convivente di fatto (spec §12 punto 2) | la pensione non spetta | art. 13 RDL 636/1939, che elenca il solo coniuge; art. 1 c. 36-65 L. 76/2016, che non la prevedono; Corte cost. 461/2000 (non fondata) | norme come sopra; https://www.cortecostituzionale.it/scheda-pronuncia/2000/461 | 29/12/2026 | confermato |
| Coefficiente sotto i 57 anni | quello dei 57 | art. 1 c. 14 L. 335/1995 | NTV:legge:1995-08-08;335~art1 | 29/12/2026 | confermato |
| Integrazione al minimo nel contributivo | non spetta | art. 1 c. 16 L. 335/1995 (Corte cost. 94/2025: spetta invece all'assegno ordinario di invalidità) | come sopra, con le note | 29/12/2026 | confermato |
| Cumulo con i redditi | riduzione 25 / 40 / 50% oltre 3 / 4 / 5 volte il minimo annuo; salvaguardia tra fasce; nessuna riduzione con figli minori, studenti o inabili | art. 1 c. 41 e Tabella F L. 335/1995 | NTV:legge:1995-08-08;335~art1 e allegato | 29/12/2026 | confermato |
| Tetto alla riduzione | non oltre i redditi aggiuntivi | Corte cost. 162/2022 | https://www.cortecostituzionale.it/scheda-pronuncia/2022/162 | 29/12/2026 | confermato |
| Redditi che contano per la Tabella F (spec §12 punto 4) | redditi soggetti a IRPEF al netto dei contributi; esclusi TFR e anticipazioni, casa di abitazione, arretrati a tassazione separata, la pensione ai superstiti stessa | circolare INPS 185/2015 | INPS-B:Circolare+numero+185+del+18-11-2015 | 29/12/2026 | confermato |
| Trattamento minimo 2026 | 611,85 euro al mese, 7.954,05 l'anno (valori provvisori) | circolare INPS 153/2025, Allegato 2 | INPS-S:2025/12/Circolare_15109/Allegati/16486_Circolare-numero-153-del-19-12-2025_Allegato-n-2 | 29/12/2026 | confermato |
| Soglie 2026 della Tabella F (spec §12 punto 7) | 23.862,15 / 31.816,20 / 39.770,25 euro | stesso Allegato 2 | come sopra | 29/12/2026 | confermato |
| Assegno sociale 2026 | 546,24 euro al mese, 7.101,12 l'anno | stesso Allegato 2 | come sopra | 29/12/2026 | confermato |
| Assegno ordinario di invalidità | capacità di lavoro ridotta a meno di un terzo; triennale, confermato automaticamente dopo tre riconoscimenti consecutivi, salvo revisione; non reversibile | art. 1 L. 222/1984 | NTV:legge:1984-06-12;222~art1 | 29/12/2026 | confermato |
| Pensione di inabilità: requisito sanitario | assoluta e permanente impossibilità di svolgere qualsiasi lavoro; incompatibile con il lavoro; reversibile | art. 2 L. 222/1984 | NTV:legge:1984-06-12;222~art2 | 29/12/2026 | confermato |
| Pensione di inabilità: requisito contributivo | 5 anni, di cui 3 nell'ultimo quinquennio | art. 4 L. 222/1984 | NTV:legge:1984-06-12;222~art4 | 29/12/2026 | confermato |
| Maggiorazione | fino ai 60 anni, entro 40 anni di anzianità, sulla media delle basi degli ultimi cinque anni | art. 1 c. 15 L. 335/1995 | NTV:legge:1995-08-08;335~art1 | 29/12/2026 | confermato |
| Aliquota di computo della maggiorazione (spec §12 punto 1) | 33% dipendenti; in Gestione Separata quella vigente alla decorrenza | circolari INPS 180/1996 § 3.2 e 184/2015 § 5.2.1 | INPS-B:Circolare+numero+180+del+14-9-1996 · INPS-B:Circolare+numero+184+del+18-11-2015 | 29/12/2026 | confermato |
| Maggiorazione per tutti dal 2012 | sistema contributivo anche per chi era nel retributivo | messaggio INPS 219/2013 § 4; circolare 140/2013 | https://servizi2.inps.it/MessaggiZIP/Messaggio%20numero%20219%20del%2004-01-2013.pdf · INPS-B:Circolare+numero+140+del+03-10-2013 | 29/12/2026 | confermato |
| Computo 2026 in Gestione Separata | 25% professionisti; 33% collaboratori in via esclusiva; 24% con altra copertura | art. 1 c. 79 L. 247/2007; art. 1 c. 165 L. 232/2016; circolare INPS 8/2026 §§ 1-2 | INPS-S:2026/02/Circolare_15153/Allegati/16573_Circolare-numero-8-del-03-02-2026 | 29/12/2026 | confermato (vedi sopra, punto 3) |
| Prestazioni in Gestione Separata | vecchiaia, inabilità, assegno, superstiti | art. 1 DM 282/1996 | NTV:ministero.lavoro.e.previdenza.sociale:decreto:1996-05-02;282 | 29/12/2026 | confermato |
| Fondo pensione: riscatto (spec §12 punto 3) | totale per invalidità con capacità di lavoro sotto un terzo (c. 2 lett. c); per morte agli eredi o ai designati (c. 3); ritenuta dal 15% al 9% | art. 14 c. 2, 3 e 4 D.Lgs. 252/2005; dal 2027 la ritenuta è all'art. 259 c. 1 D.Lgs. 117/2026 | NTV:decreto.legislativo:2005-12-05;252~art14 · NTV:decreto.legislativo:2026-06-19;117:1~art259 | 29/12/2026 | confermato |
| TFR in caso di morte (spec §12 punto 3) | al coniuge, ai figli e, se a carico, a parenti entro il terzo grado e affini entro il secondo | art. 2122 c.c. | NTV:regio.decreto:1942-03-16;262:2~art2122 | 29/12/2026 | confermato |
| Rendita INAIL ai superstiti | esiste, distinta e non cumulabile oltre il suo importo con la pensione INPS per lo stesso evento | art. 85 DPR 1124/1965; art. 1 c. 43 L. 335/1995 | NTV:decreto.del.presidente.della.repubblica:1965-06-30;1124~art85 | 29/12/2026 | confermato (solo per delimitare il perimetro; importi non letti) |
| Invalidità civile | prestazioni assistenziali distinte, legate a requisiti sanitari e di reddito propri | art. 12 L. 118/1971; schede INPS | NTV:legge:1971-03-30;118~art12 | 29/12/2026 | confermato (solo per delimitare il perimetro) |

## Fisco

| Dato | Valore | Norma (fino al 2026 → dal 2027) | Indirizzo letto | Data | Esito |
|---|---|---|---|---|---|
| Rischi ammessi e tetti | morte e invalidità permanente non inferiore al 5% da qualsiasi causa, 530 euro; morte a tutela di persone con disabilità grave, 750; non autosufficienza senza recesso dell'impresa, 1.291,14; compresi i premi già detratti dal datore | art. 15 c. 1 lett. f) TUIR → art. 14 c. 1 lett. o) D.Lgs. 117/2026 | NTV:decreto.del.presidente.della.repubblica:1986-12-22;917~art15 · NTV:decreto.legislativo:2026-06-19;117:1~art14 | 29/12/2026 | confermato |
| Tetti che si assorbono; codici 36, 38, 39 e 51, 52, 53; righi da E8 a E10 | la somma dei codici 36, 38, 51 e 52 non supera 750 euro, con 39 e 53 non supera 1.291,14 | istruzioni 730/2026; guida dell'Agenzia «Premi di assicurazione» 2026 | ADE:10186910/Premi_di_assicurazione.pdf/2479e407-3f4e-8c51-c7b9-1a3701d60d7f | 29/12/2026 | confermato |
| Familiari a carico | la detrazione spetta, nel tetto unico del contribuente | art. 15 c. 2 TUIR → art. 14 c. 6 D.Lgs. 117/2026 | come sopra | 29/12/2026 | confermato |
| Contraente e assicurato (spec §12 punto 5) | coincidono, oppure l'altro (o entrambi) è un familiare a carico; il beneficiario non conta, salvo il tetto di 750 euro | circolare AdE 17/E/2006, risposta 4; guida 2026 | https://def.finanze.it/DocTribFrontend/getContent.do?id=%7BA8827716-B537-47D3-A91C-7C8A1024B274%7D | 29/12/2026 | confermato |
| Copertura anche sotto il 5% di invalidità | detraibile la sola quota di premio dal 5% in su | guida 2026 | come sopra | 29/12/2026 | confermato; lo script la calcola solo se la quota è dichiarata in `quota_premio_rischio` |
| Pagamento tracciabile | obbligatorio | art. 1 c. 679-680 L. 160/2019 → art. 14 c. 2-3 D.Lgs. 117/2026 | NTV:legge:2019-12-27;160~art1 | 29/12/2026 | confermato |
| Riduzione per reddito | intera fino a 120.000 euro, poi (240.000 − reddito) / 120.000 | art. 15 c. 3-bis, 3-ter, 3-quater TUIR → art. 14 c. 8, 9 e 10 D.Lgs. 117/2026 | come sopra | 29/12/2026 | confermato |
| Tetto alle spese | 14.000 euro oltre 75.000 di reddito, 8.000 oltre 100.000; × 0,50 / 0,70 / 0,85 / 1; premi dei soli contratti dal 1/1/2025; fuori le spese sanitarie e i mutui fino al 2024 | art. 16-ter c. 1-5 TUIR → art. 18 c. 1-5 D.Lgs. 117/2026; Tabella 11 delle istruzioni 730/2026 | NTV:decreto.del.presidente.della.repubblica:1986-12-22;917~art16ter · NTV:decreto.legislativo:2026-06-19;117:1~art18 | 29/12/2026 | confermato |
| Quali spese contare oltre il tetto (spec §12 punto 5) | le sceglie il contribuente | circolare AdE 6/E del 29/5/2025, esempi 1 e 2 | ADE:8410823/CIRCOLARE_RIORDINO_DETRAZIONI+n.+6+del+29+maggio+2025.pdf/41d27442-ed03-83bb-abd9-b2c236043a5b | 29/12/2026 | **smentito** il riparto in proporzione come regola (vedi sopra, punto 1) |
| Riduzione di 440 euro (spec §12 punto 6) | oltre 200.000 euro, dal periodo d'imposta 2026, sugli oneri al 19% tranne le spese sanitarie | introdotta dall'art. 1 c. 4 L. 199/2025; art. 16-ter c. 5-bis TUIR → art. 18 c. 6 D.Lgs. 117/2026 | NTV:legge:2025-12-30;199~art1 e gli articoli sopra | 29/12/2026 | confermato |
| 440 euro e contratti stipulati fino al 2024 | il testo non li esclude | stessa norma | — | 29/12/2026 | da verificare: nessuna prassi trovata |
| Reddito ai fini di riduzione e tetto | al netto dell'abitazione principale | art. 15 c. 3-ter e art. 16-ter c. 6 TUIR → art. 14 c. 9 e art. 18 c. 7 D.Lgs. 117/2026 | come sopra | 29/12/2026 | confermato |
| Polizze miste | detraibile la quota di premio del rischio, indicata nella polizza | art. 13 c. 2 D.Lgs. 47/2000, in vigore anche dal 1/1/2027 | NTV:decreto.legislativo:2000-02-18;47~art13 (letto anche con `vig=2027-01-01`) | 29/12/2026 | confermato |
| Capitale in caso di morte (spec §12 punto 5) | temporanea caso morte: esente per intero; polizza mista: esente la sola parte a copertura del rischio demografico | art. 34 ultimo comma DPR 601/1973, invariato dal 2027; circolare AdE 8/E/2016 | NTV:decreto.del.presidente.della.repubblica:1973-09-29;601~art34 · ADE:298247/Circolare+8E+del+1+aprile+2016_CIRCOLARE+N_8_E+DEL+1+APRILE+2016.pdf/582c5532-974c-ba72-4a57-924cc7785515 | 29/12/2026 | confermato |
| Indennità assicurative e successione | fuori dall'attivo ereditario | art. 12 c. 1 lett. c) D.Lgs. 346/1990 → art. 97 c. 1 lett. c) D.Lgs. 123/2025 | NTV:decreto.legislativo:1990-10-31;346:1~art12 · NTV:decreto.legislativo:2025-08-01;123:1~art97 | 29/12/2026 | confermato |
| Indennizzo per invalidità permanente o morte | non è reddito; quello che sostituisce redditi lo è | art. 6 c. 2 TUIR → art. 6 c. 2 D.Lgs. 117/2026 | NTV:decreto.del.presidente.della.repubblica:1986-12-22;917~art6 · NTV:decreto.legislativo:2026-06-19;117:1~art6 | 29/12/2026 | confermato |
| Pensione ai superstiti | imponibile IRPEF | art. 49 c. 2 lett. a) TUIR → art. 51 c. 2 lett. a) D.Lgs. 117/2026 | NTV:decreto.del.presidente.della.repubblica:1986-12-22;917~art49 · NTV:decreto.legislativo:2026-06-19;117:1~art51 | 29/12/2026 | confermato |
| Impignorabilità | somme dovute dall'assicuratore non soggette ad azione esecutiva o cautelare, salve le regole su revocatoria, collazione e riduzione per i premi | art. 1923 c.c. | NTV:regio.decreto:1942-03-16;262:2~art1923 | 29/12/2026 | confermato |

## Restano da verificare

- **DM 22/12/2000** (caratteristiche delle polizze di non autosufficienza): il testo del decreto non è stato aperto (una ricerca web limitata a Gazzetta Ufficiale, def.finanze.it, Agenzia delle Entrate e Normattiva non lo trova). Se ne conosce il contenuto solo per come lo riporta la guida 2026 dell'Agenzia delle Entrate: la reference lo cita così, fuori dal marcatore.
- **440 euro sui premi di contratti fino al 2024**: nessuna circolare o risposta dell'Agenzia trovata.
- **Circolare INPS 108/2022** (applicazione della sentenza 162/2022): indirizzi provati, nessuna risposta utile. Il dato sta sulla sentenza e non ne ha bisogno.
- **Importi INAIL e soglie dell'invalidità civile**: fuori perimetro, non letti.
- **Valori 2027** (spec §12 punto 8): la circolare INPS di rinnovo e la legge di bilancio 2027 non erano pubblicate alla data della lettura. Entrano con l'ondata 3.
