---
name: capitale-umano
description: "Capitale umano: il portafoglio dentro la ricchezza totale (redditi da lavoro futuri e pensione, di uno o due redditi), esposizione azionaria complessiva, sovrapposizione col settore del proprio lavoro."
argument-hint: "[età, reddito netto, tipo di lavoro e settore]"
disable-model-invocation: true
---

Esegui la skill `it-pianificazione-obiettivi` (nel plugin: `wealth-management-it:it-pianificazione-obiettivi`) e seguine lo Step 8, la lente del capitale umano, su: $ARGUMENTS

Senza argomenti, raccogli i dati di persona, pensione e patrimonio descritti nella skill. Con due redditi nel nucleo usa `persone` (una voce per ciascuna persona), come nel file d'esempio del nucleo. Per la sovrapposizione settoriale la composizione degli ETF si importa dal file delle posizioni dell'emittente con l'importatore della composizione degli ETF della skill. Se mancano dati essenziali, chiedili prima di procedere e non inventare numeri.

Disclaimer obbligatorio in fondo alla risposta: non è consulenza di investimento; per scelte concrete rinviare a un consulente abilitato.
