#!/usr/bin/env python3
"""Collaudo della vista Standard: da eseguire prima di ogni pubblicazione. Esce con 1 se qualcosa non va.

La Standard è bloccata: aspetto e codice devono dare l'impronta approvata in standard.lock.
Dopo una modifica voluta e approvata: python3 prova_standard.py --approva
"""
import hashlib, os, sys

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
import standard

LOCK = os.path.join(QUI, "standard.lock")
A = [{"id": "local_1", "titolo": "Prova <b>", "tipo": "risp", "ms": 1000, "domanda": "Invio?", "opzioni": ["Sì", "No", "Terzo"]},
     {"id": "local_2", "titolo": "Altra", "tipo": "appr", "ms": 2000, "domanda": "Approvi?"}]
L = [{"id": "local_3", "titolo": "Lavora", "ms": 3000}]
c = standard.corpo(A, L)
campione = standard.pagina(c) + standard.pagina(standard.corpo([], []), "avviso")
imp = hashlib.sha256(campione.encode()).hexdigest()
if "--approva" in sys.argv:
    with open(LOCK, "w") as f:
        f.write(imp + "\n")
    print("impronta approvata:", imp[:12])
prove = [
    ("aspetto uguale a quello approvato", os.path.exists(LOCK) and open(LOCK).read().strip() == imp),
    ("titoli resi innocui", "Prova <b>" not in c and "Prova &lt;b&gt;" in c),
    ("al massimo due pulsanti", "Terzo" not in c),
    ("senza opzioni c'è Apri", ">Apri</a>" in c),
    ("campi mancanti non la rompono", "Senza titolo" in standard.corpo([{}], [{}])),
    ("nessuno in attesa", "Nessuno ti aspetta" in campione),
    ("indipendente da Sviluppatore", "import cruscotto" not in open(standard.__file__).read()),
]
for n, ok in prove:
    print("OK " if ok else "KO ", n)
sys.exit(0 if all(ok for _, ok in prove) else 1)
