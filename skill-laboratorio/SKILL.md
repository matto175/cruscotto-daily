---
name: laboratorio
description: Tiene il registro dei lavori di sviluppo seguiti con Claude (programmi, script, skill, automazioni) - a che punto sono, prossimo passo, decisioni aperte, attese, storia con le fonti - e lo mostra nella pagina Laboratorio del Cruscotto Daily. Usare quando l'utente scrive «laboratorio», «metti nel laboratorio», «riprendi <lavoro>», «a che punto è <lavoro>», «che cosa ho in ballo», «segna questa idea», «chiudi il lavoro». Non per attività che non sono di sviluppo.
---

# Laboratorio

Registro unico dei lavori di sviluppo. Sta solo su questo computer. La pagina è nel Cruscotto Daily: vista Sviluppatore, pulsante Laboratorio.

Si legge e si scrive solo con lo strumento, mai aprendo il file a mano:

```
"{PYTHON}" "{STRUMENTO}" <comando>
```

In PowerShell si mette `& ` davanti.

| Comando | Che cosa fa |
|---|---|
| `mostra` | elenco dei lavori e delle idee |
| `mostra <id>` | scheda completa |
| `salva <id> --file <json>` | crea o aggiorna; cambia solo i campi presenti nel JSON |
| `passo <id> --cosa "..." --fonte "..." [--chi tu] [--punto "..."] [--prossimo "..."]` | aggiunge un fatto alla cronologia |
| `decisione <id> --domanda "..." [--consiglio "..."]` | apre una decisione |
| `decisione <id> --chiudi N --risposta "..." [--fonte "..."]` | la chiude; `--riapri N` la riapre |
| `stato <id> vivo\|fermo\|pausa\|chiuso --fonte "..."` | cambia lo stato |
| `idea --testo "..."` oppure `idea --togli N` | segna o toglie un'idea |

Campi del JSON di `salva`: `nome`, `contesto` (che cos'è e a che serve), `punto` (dove si è arrivati), `prossimo_passo`, `stato`, `attese` (elenco di `{"chi", "cosa", "entro": "aaaa-mm-gg"}`, con `"chi": "tu"` se tocca all'utente), `manca` e `file` (elenchi di testi). Gli elenchi sostituiscono quelli di prima: rileggere la scheda prima di cambiarli. Per un lavoro nuovo servono almeno `nome` e `contesto`; l'id è breve, in minuscolo, con i trattini. Il file JSON si scrive in UTF-8 in una cartella temporanea.

## Come si usa
1. **Lavoro nuovo**: controllare con `mostra` che non ci sia già, poi `salva`. Se la richiesta non dice che cosa deve fare il lavoro, chiederlo.
2. **«riprendi <id>»**: `mostra <id>`, poi dire in poche righe a che punto è, che cosa manca e quale decisione aspetta. Prima di proseguire controllare sui file che il punto scritto sia ancora vero.
3. **Durante il lavoro**: quando qualcosa è finito e provato, `passo` con il punto e il prossimo passo aggiornati. Una scelta che spetta all'utente si apre con `decisione`; quando risponde, si chiude con le sue parole.
4. **Fine**: `stato <id> chiuso` solo quando lo dice l'utente.

## Regole
- Si scrive solo ciò che è successo, con la fonte (file, prova, messaggio dell'utente). Niente supposizioni; se non si sa, si scrive che non si sa.
- Una prova non fatta si scrive in `manca`.
- Mai password, chiavi o dati personali di terzi.
- Se lo strumento risponde «NON FATTO», riferire il motivo senza correggere il file a mano.
- La sessione che scrive viene collegata da sola al lavoro: la pagina la riapre con un clic.
