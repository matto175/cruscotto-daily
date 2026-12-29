"""Cruscotto Daily, Windows: tiene acceso server.py e lo rilancia se si ferma (su macOS lo fa launchd). Si ferma quando compare ferma.txt."""
import os, subprocess, sys, time

QUI = os.path.dirname(os.path.abspath(__file__))
FERMA = os.path.join(QUI, "ferma.txt")
REGISTRO = os.path.join(QUI, "server.err.log")
AGGIORNABILI = {"cruscotto.py", "server.py", "piattaforma.py", "cache_ia.py", "consumi_cr.py", "radiografia.py", "saggi.py", "agenti.py", "standard.py", "elenco.py", "riordino.py", "strumenti.py", "lab_registro.py", "lab_agenda.py", "bottoni.py",
                "avvio_windows.pyw", os.path.join("icona", "icona.ico"), "porta.txt", "avvio.reg"}


def porta():
    while True:  # la porta predefinita vale solo se il file non c'è
        try:
            with open(os.path.join(QUI, "porta.txt"), encoding="utf-8-sig") as f:
                p = f.read().strip()
            return p if p.isdigit() else "8765"
        except FileNotFoundError:
            return "8765"
        except OSError as e:
            nota(f"porta.txt non leggibile, riprovo: {e}")
            time.sleep(5)


def nota(testo):
    try:
        with open(REGISTRO, "a", encoding="utf-8") as reg:
            reg.write(time.strftime("%Y-%m-%d %H:%M:%S ") + testo + "\n")
    except OSError:
        pass


def rimetti(cartella):
    """Aggiornamento non confermato (aggiornamento.txt elenca i file): tornano quelli di prima, i nuovi si tolgono. True se tutto è a posto.
    Si può ripetere: le copie ".vecchio" si consumano una alla volta e l'elenco si cancella solo alla fine."""
    elenco = os.path.join(cartella, "aggiornamento.txt")
    try:
        with open(elenco, encoding="utf-8") as f:
            righe = f.read().splitlines()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    if not righe or righe[-1] != "fine":  # interrotto prima di toccare i file installati
        righe = []
    if any(r[:2] not in ("0 ", "1 ") or r[2:] not in AGGIORNABILI for r in righe[:-1]):  # elenco guasto: non si tocca nulla
        return False
    for r in righe[:-1]:
        c_era, f = r[0] == "1", r[2:]
        p = os.path.join(cartella, f)
        for i in range(20):
            try:
                if os.path.exists(p + ".vecchio"):
                    os.replace(p + ".vecchio", p)
                elif not c_era and os.path.exists(p):
                    os.remove(p)
                break
            except OSError:
                if i == 19:
                    return False  # le copie restano: si riprova al prossimo avvio
                time.sleep(0.1)
    try:
        os.remove(elenco)
    except OSError:
        return False
    return True


def prendi(percorso):
    """Blocco esclusivo su un file; None se lo tiene un altro programma. Si libera da solo se il programma si chiude."""
    import msvcrt
    f = open(percorso, "a+")
    try:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        return f
    except OSError:
        f.close()
        return None


def main():
    blocco = prendi(os.path.join(QUI, "avvio.lock"))  # un solo avvio alla volta
    if not blocco:
        return
    inst = prendi(os.path.join(os.path.dirname(QUI), "cruscotto.installa.lock"))
    if inst:  # nessun installatore al lavoro: un segnale o un aggiornamento a metà sono resti di un'interruzione
        attesa = 2
        while True:  # mai partire con moduli di versioni diverse
            try:
                if os.path.exists(FERMA):
                    os.remove(FERMA)
                if rimetti(QUI):
                    break
                nota("aggiornamento interrotto: ripristino non completato, riprovo")
            except OSError as e:
                nota(f"ferma.txt non si toglie, riprovo: {e}")
            inst.close()  # nell'attesa l'utente può rilanciare l'installatore
            time.sleep(attesa)
            attesa = min(attesa * 2, 60)
            inst = prendi(os.path.join(os.path.dirname(QUI), "cruscotto.installa.lock"))
            if not inst:
                return  # ci pensa l'installatore
        inst.close()
    try:
        if os.path.getsize(REGISTRO) > 5_000_000:
            os.replace(REGISTRO, REGISTRO + ".1")
    except OSError:
        pass
    amb = dict(os.environ, CRUSCOTTO_PORTA=porta(), CRUSCOTTO_AVVIO="windows")
    attesa = 2
    while not os.path.exists(FERMA):
        t = time.time()
        with open(REGISTRO, "ab") as reg:
            p = subprocess.Popen([sys.executable, os.path.join(QUI, "server.py")], cwd=QUI, env=amb, stdin=subprocess.PIPE,
                                 stdout=reg, stderr=reg, creationflags=0x08000000)  # senza finestra nera
        while p.poll() is None and not os.path.exists(FERMA):
            time.sleep(0.5)
        if p.poll() is None:
            p.terminate()
            p.wait(10)
            break
        attesa = 2 if time.time() - t > 60 else min(attesa * 2, 60)  # guasto ripetuto: si rallenta
        fine = time.time() + attesa
        while time.time() < fine and not os.path.exists(FERMA):
            time.sleep(0.5)


if __name__ == "__main__":
    main()
