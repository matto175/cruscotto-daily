# Cruscotto Daily | manualetto

Per chi usa Claude Code dall'app per Mac o Windows e ha troppe sessioni aperte.
Un quadro con tutte le tue sessioni: le trovi al volo, vedi quali aspettano te (⏳ e da quanto) e le porti avanti con un clic. Zero token: nessun dato va a modelli o servizi esterni. I dati restano sul Mac: copie in altre cartelle solo se le imposti (backup.txt, copie.txt) e la pagina è visibile solo dai dispositivi delle reti in reti.txt (per esempio il telefono via VPN).

**Installazione su Windows:** estrai lo zip (tasto destro, "Estrai tutto") e apri `installa.bat`; serve Python 3.8 o successivo. Si toglie con `disinstalla.bat`. Dettagli nel LEGGIMI.

**Installazione su Mac (2 minuti)**
1. Scompatta lo zip.
2. Tasto destro su `installa.command` > Apri.
3. Quando te lo chiede, dai il permesso Accessibilità al programma `avvio` (il Terminale ti dice dove sta). Serve per spostare e aprire le finestre.
4. Ti ritrovi "Cruscotto Daily" in ~/Applications: trascinalo nel Dock.

**Due viste.** Si apre la **Standard**: una casella per sessione, con Apri e Chiudi. Con l'interruttore in alto passi a **Sviluppatore**, che aggiunge la richiesta della sessione, la ricerca, la vista "Per commessa" e il Menu. Dal Menu si aprono Saggi, Consumi, Agenti e, se hai impostato una cartella in `copie.txt`, Copie.

**Laboratorio** (pulsante in alto in Sviluppatore): i tuoi lavori di sviluppo con Claude, con punto, decisioni aperte e il pulsante che riapre la sessione. Parte vuoto: in una sessione nuova scrivi «metti nel laboratorio: ...» e la scheda la tiene Claude.

**Pagina di prima** (Menu > Altro; le voci con 🍎 ci sono solo su Mac)
- 🍎 **📌 sempre sopra** lo tiene sopra le altre finestre; ☾ ☀ ◐ cambiano il tema.
- In alto c'è **In corso**: prima chi aspetta te, poi le sessioni delle ultime 12 ore e quelle fissate con il 📌. Clic sul numero "aspettano te" per vedere solo quelle.
- **⏳ 2 h** = la sessione aspetta te da 2 ore: grigio sotto 1 ora, arancio da 1 ora, rosso da 4 ore. Il 🖥 verde indica che ha una finestra aperta.
- Clic sulla tessera, poi "apri": su Mac la sua finestra torna davanti, su Windows si apre nell'app Claude.
- 🍎 "finestre Claude: tutte": le mette in griglia, sopra a tutto.
- "periodo": da 6 ore a 6 mesi, oppure "dal giorno..." con il calendario.
- Con "ordina" scegli l'ordine: orario, turni o in attesa prima.

**Togliere tutto:** su Mac `disinstalla.command`, che sposta tutto nel Cestino; su Windows `disinstalla.bat`, che mette da parte la cartella.

**Consumi e radiografia.** Sotto ogni tessera il numero con il simbolo ◔ sono i token equivalenti consumati dalla sessione nel periodo scelto. Cliccandolo si apre di lato la radiografia della sessione: di cosa è fatto il consumo (scrittura delle risposte, rilettura del contesto, materiale nuovo, ricarica della cache), cosa ha pesato (skill, documenti letti, comandi, connettori, subagenti, pause e compattazioni), la lunghezza della conversazione nel tempo, le richieste più care e i subagenti. La spunta "con figlie e nipoti" somma le sessioni avviate da quella, con il dettaglio per sessione; il periodo si cambia in alto nel pannello (anche "tutta la sessione"). Lo stesso pannello si apre dalle righe di menu, consumi. I dati vengono dai transcript locali, senza consumare token; la divisione fra le cause del materiale nuovo è una stima in proporzione al testo entrato nel contesto. Esc o la crocetta chiudono il pannello.

## La testata

In alto c'è una barra sola. A sinistra il numero delle sessioni che aspettano te: toccalo per vedere solo quelle, toccalo di nuovo per rivederle tutte. Al centro il campo per cercare. A destra due pulsanti: "◐" mostra ora, periodo e stato dei Saggi; "⋯" apre il menu con aggiorna, zoom, opzioni, legenda, consumi e agenti. Sotto, la riga delle aree scorre di lato.

Per ingrandire o ridurre tutto usa "A+" e "A−" nel menu: il valore resta salvato su quel dispositivo, quindi telefono e computer possono avere dimensioni diverse.
