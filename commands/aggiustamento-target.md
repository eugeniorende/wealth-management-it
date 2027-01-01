---
name: aggiustamento-target
description: "Opzione a richiesta: accanto ai target del piano, che non cambiano, la quota azionaria che quest'anno compenserebbe lo scarto tra il proprio capitale umano e quello di un lavoro neutro."
argument-hint: "[pianificatore compilato, dati del capitale umano, anno del piano]"
disable-model-invocation: true
---

Esegui la skill `it-pianificazione-obiettivi` (nel plugin: `wealth-management-it:it-pianificazione-obiettivi`) e seguine, nello Step 8, l'opzione dell'aggiustamento dei target, su: $ARGUMENTS

Servono il pianificatore compilato e i dati del capitale umano (persona, pensione, patrimonio): da questi si scrivono insieme i due JSON che lo script legge. Per un piano già in corso chiedi da quanti anni è cominciato. Se mancano dati essenziali, chiedili prima di procedere e non inventare numeri. Segui la regola di condotta della skill: il target originale resta accanto a quello aggiustato, e il verso «più azioni» si apre solo se l'utente lo chiede.

Disclaimer obbligatorio in fondo alla risposta: non è consulenza di investimento; per scelte concrete rinviare a un consulente abilitato.
