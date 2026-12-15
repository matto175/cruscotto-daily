# Cruscotto Daily | rev 0003

Quadro delle sessioni di Claude Code (app desktop per Mac): una tessera per sessione, divise per area
e commessa, con ⏳ e il tempo di attesa sulle sessioni che aspettano te.
Gira sul Mac come piccolo servizio locale, si aggiorna ogni minuto e non consuma token.

## Installazione
1. Scarica e scompatta il pacchetto (su GitHub: Code > Download ZIP).
2. Doppio clic su `installa.command` (la prima volta: tasto destro > Apri, se macOS chiede conferma).
3. Dai il permesso Accessibilità al programma `avvio` indicato dal Terminale (non a python3):
   serve per disporre le finestre e per aprire una sessione in una nuova finestra.
4. Si apre la finestra del cruscotto; l'app "Cruscotto Daily" resta in `~/Applications`, da trascinare nel Dock.

Requisiti: macOS con l'app Claude (sezione Code) e Python 3.8 o successivo (anche quello di sistema,
presente con gli Strumenti da riga di comando: `xcode-select --install`). Con il compilatore Swift
(Strumenti da riga di comando) i due piccoli programmi `avvio` e `nuova_finestra` si compilano dal sorgente.

## Uso
- "📌 sempre sopra": il cruscotto resta sopra le altre finestre. Un clic sull'icona nel Dock lo riporta davanti.
- "↻ aggiorna" (blu) ricarica subito; opzioni, legenda, consumi e copie stanno nel "☰ menu" e diventano celesti quando sono aperti.
- In testa "In corso": prima chi aspetta te (la più recente in alto), poi le fissate e le attive nelle ultime 12 ore; restano anche nel loro gruppo.
- Le tessere chiuse mostrano un solo segnale (da approvare, attende risposta, da guardare) e ⏳; token e dettagli quando le apri.
  "In corso" resta a tessere, le aree sotto sono un elenco compatto, una riga per sessione.
- Il numero "aspettano te" in alto è un filtro: un clic mostra solo chi aspetta, un altro clic torna a tutto.
- Temi in opzioni: scuro, chiaro, come il sistema e ">_" terminale (monospazio, angoli vivi, segnali scritti come [APPROVA], [RISPOSTA], [NUOVO]).
- Testata compatta: il numero di chi aspetta te (un clic filtra solo quelle sessioni), il campo cerca, "◐" per lo stato (ora, periodo, aggiornamento) e "⋯" per il menu a espansione (filtri, aggiorna, zoom, opzioni, legenda, consumi, agenti). Le aree stanno su una riga che scorre, prima quelle dove qualcuno aspetta. Scorrendo la pagina la testata si riduce a una riga. Sul telefono il menu sale dal basso. "⋯ → testata di prima" (o `?t2=0` nell'indirizzo) torna alla testata precedente su quel dispositivo; `?t2=1` la riattiva.
- Zoom: "A−", "100%", "A+" nel menu ingrandiscono o riducono la pagina dal 50% al 250%; ogni dispositivo ricorda il suo valore.
- Agenti: nel menu, "agenti" mostra i subagenti per tipo negli ultimi 30 giorni (lanci, modello, token, durata, esiti), letti dai transcript locali (`agenti.py`); sulle tessere il segno ⚙ indica i subagenti della sessione nelle ultime 24 ore.
- Striscia del contesto: il bordo sinistro di ogni tessera dice quanto è pieno il contesto della sessione rispetto alla soglia di compattazione automatica (azzurro fino a metà, ocra verso l'80%, rosso vicino al 100%). Oltre l'85% la striscia rossa e la percentuale si vedono sempre; sotto, solo con "mostra segnali tecnici" accesa. Il contesto è quello dell'ultima risposta nel transcript locale; la soglia è `autoCompactWindow` di `~/.claude/settings.json` e, se è su "auto", si assume 400.000 token (stima).
- Opzioni e legenda si aprono dal menu e si richiudono con Esc o con un clic fuori. Il lampeggio è spento di default (si accende in opzioni).
- Filtri "⏳ solo chi aspetta me" e "☑ solo le mie spuntate"; "ordina": recenti (predefinito), vecchie, alfabetico, a mano, in attesa prima. In ordine di tempo si spostano anche aree, commesse e gruppi, secondo la sessione più recente che contengono; la scelta fatta sul Mac si conserva.
- Clic su una tessera: "apri" (porta avanti la sua finestra; se non c'è o il titolo non è unico, la apre nella finestra
  principale), "⧉ nuova finestra", "fatto" / "riapri", "fissa" / "togli", nota, evidenzia.
- "finestre Claude 2 · 3 · 4 · 6 · tutte", con la disposizione scelta in opzioni (automatica, principale grande, colonne, griglia).
- Trascina aree, commesse e tessere: l'ordine resta. "+ area" crea un'area tua, "✕ elimina area" la toglie.
- ◔ sotto una tessera: token consumati nel periodo; un clic apre la radiografia (vedi MANUALETTO.md).
- La pagina controlla i dati ogni 45 secondi e si ricarica solo se qualcosa è cambiato; scorrimento e tessere aperte restano dove erano.
- Pagina "Saggi" (⋯ → saggi, solo dal Mac): se Codex e Antigravity stanno lavorando adesso, su cosa e da quanto, le attività di oggi
  e una barra del consumo di oggi (token per Codex, passi per Antigravity) rispetto al giorno più pesante delle ultime due
  settimane. Solo dati locali, solo da questo Mac; la quota residua dei fornitori non è leggibile. Le cartelle `SAGGI/`
  dei giri si imparano da sole; altre si aggiungono in `saggi.txt`, una per riga. Per ogni lancio in corso si vede il livello
  (low, medium, high) e c'è "ferma", che chiede conferma e ferma solo quel lancio dei saggi.
- Indirizzo: http://127.0.0.1:8765. Da altri dispositivi solo se la loro rete è in `reti.txt`; da lì si può consultare,
  segnare "fatto" e fissare, e la radiografia mostra solo i totali.

- **In corso**: chi aspetta te c'è sempre, in cima e uno per uno (anche una sessione figlia), dalla più recente (dalla più vecchia se ordini per "vecchie"); il contatore in alto conta le stesse tessere. L'ordinamento scelto non scompone questa fascia.
- **Salvataggi**: se il cruscotto non risponde la pagina lo dice (riquadro in basso) e una nota non salvata resta in modifica; la pagina non si ricarica mentre scegli le sessioni o un salvataggio è in corso.
- **Apri**: un'apertura alla volta; se due sessioni hanno lo stesso titolo si apre per identificativo; un'apertura non riuscita viene segnalata.
- **Pannelli lunghi** (consumi, agenti): scorrono dentro lo schermo a ogni zoom.

- **Sessioni al lavoro**: un bordo che pulsa, solo se un hook di Claude Code scrive lo stato in `~/claude-status-led/state.json` (non incluso).
- **Porta occupata**: il cruscotto tiene gli indirizzi locali (`127.0.0.1` e `::1`); se un altro programma occupa la porta resta attivo sul Mac e riprova ogni 10 secondi per gli altri dispositivi.

## File di configurazione (in `~/dai-tools/cruscotto/`)
- `reti.txt`: reti ammesse oltre al Mac. Vuoto = solo il Mac.
- `aree.txt`: quali cartelle di lavoro vanno in quale area (cantiere, progetto, amministrazione, ai, casa).
- `backup.txt`: cartella dove copiare a ogni modifica ordine, "fatto", fissate, preferenze, attese e proposte. Vuoto = nessuna copia.
- `copie.txt`: cartella delle copie snelle giornaliere (e del lunedì settimanali) dell'elenco sessioni. Vuoto = nessuna copia.
  Il nome di ogni copia contiene utente e Mac: più persone sulla stessa cartella non si sovrascrivono.
- Per partire dalla configurazione salvata altrove: `CRUSCOTTO_DA=/percorso/della/cartella ./installa.command`.
- Porta diversa: `CRUSCOTTO_PORTA=8790 ./installa.command` (resta anche per l'app nel Dock).

## Cosa legge e cosa scrive
- Legge: `~/Library/Application Support/Claude/` (schede delle sessioni, gruppi) e i transcript in `~/.claude/projects/`.
- Scrive solo in `~/dai-tools/cruscotto/` (configurazione, registro errori `server.err.log`) e, se impostate,
  nelle cartelle di `backup.txt` e `copie.txt`. Nessun dato va a modelli o servizi esterni.

## Aggiornamento
Basta rilanciare `installa.command` della versione nuova: la prepara a parte e sostituisce la vecchia solo se tutto è
andato bene; la configurazione resta.

## Disinstallazione
Doppio clic su `disinstalla.command`: ferma il servizio, chiude l'app e sposta tutto nel Cestino, dicendo cosa non è
riuscito. Il permesso Accessibilità si toglie a mano da Impostazioni di Sistema.

## Limiti noti
- Stato e "serve" vengono dal riepilogo che l'app scrive a fine turno: possono essere indietro.
- "nuova finestra" funziona se la sessione è visibile nella barra laterale dell'app (gruppo aperto).
- Il pannello audio esiste solo dove è installato a parte (`audio.py`, non incluso).
