#!/usr/bin/env python3
"""Collaudo della vista Standard: da eseguire prima di ogni pubblicazione. Esce con 1 se qualcosa non va.

La Standard è bloccata: aspetto e codice devono dare l'impronta approvata in standard.lock.
Dopo l'ok di Matteo a una modifica voluta: python3 prova_standard.py --approva
"""
import hashlib, os, sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
import standard

LOCK = os.path.join(QUI, "standard.lock")
A = [{"i": "local_1", "t": "Prova <b>", "a": "Gara", "s": "aspetta", "g": "risp", "ms": 1000, "mt": "Capo", "anche": [{"i": "local_9", "t": "Capo", "p": True}]},
     {"i": "local_2", "t": "Altra", "s": "aspetta", "g": "appr", "ms": 2000, "q": "Testo riservato alla vista Sviluppatore"},
     {"i": "local_3", "t": "Lavora", "s": "lavora", "ms": 3000}, {"i": "local_4", "t": "Finita", "s": "recente", "ms": 4000},
     {"i": "local_9", "t": "Capo", "s": "aspetta", "ms": 500, "cop": True}, {"i": "local_5", "t": "Archiviata", "s": "recente", "ms": 1, "x": True}]
c = standard.corpo(A, "nota")
campione = standard.pagina(c) + standard.pagina(standard.corpo([]), "avviso")
imp = hashlib.sha256(campione.encode()).hexdigest()
if "--approva" in sys.argv:
    with open(LOCK, "w") as f:
        f.write(imp + "\n")
    print("impronta approvata:", imp[:12])
prove = [
    ("aspetto uguale a quello approvato", os.path.exists(LOCK) and open(LOCK).read().strip() == imp),
    ("titoli resi innocui", "Prova <b>" not in c and "Prova &lt;b&gt;" in c),
    ("ogni casella ha Apri e Chiudi", c.count("data-chiudi=") == 4 and c.count("data-apri=") == 5),
    ("figlia: dice la principale e se aspetta anche lei", "Principale: <b>Capo" in c and "Aspetta anche la principale" in c),
    ("la principale coperta non si ripete", "<h2>Capo" not in c and "<b>2</b> aspettano te" in c),
    ("le chiuse non si vedono", "Archiviata" not in c),
    ("nessuna frase della sessione", "riservato" not in c),
    ("campi mancanti non la rompono", "Senza titolo" in standard.corpo([{"s": "aspetta"}, {"s": "lavora"}, {}])),
    ("nessuno in attesa", "Nessuno ti aspetta" in campione),
    ("indipendente da Sviluppatore", not any(x in open(standard.__file__).read() for x in ("import cruscotto", "import riordino", "import elenco"))),
]
for n, ok in prove:
    print("OK " if ok else "KO ", n)
sys.exit(0 if all(ok for _, ok in prove) else 1)
