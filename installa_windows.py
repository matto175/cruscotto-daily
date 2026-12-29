"""Cruscotto Daily | installazione su Windows, chiamata da installa.bat. Solo libreria standard, nessun diritto di amministratore.
Installa in %USERPROFILE%\\dai-tools\\cruscotto. Non tocca i dati di Claude: li legge soltanto.
Conserva ordine, "fatto" e preferenze di un'installazione precedente. Con --rimuovi ferma il servizio e mette da parte la cartella."""
import ast, importlib.machinery, importlib.util, os, platform, re, shutil, socket, subprocess, sys, time, urllib.request, webbrowser

QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, QUI)
import piattaforma  # noqa: E402


def _modulo_avvio():
    sys.dont_write_bytecode = True
    c = importlib.machinery.SourceFileLoader("avvio_windows", os.path.join(QUI, "avvio_windows.pyw"))
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader("avvio_windows", c))
    c.exec_module(m)
    return m


DEST = os.path.join(os.path.expanduser("~"), "dai-tools", "cruscotto")
FERMA = os.path.join(DEST, "ferma.txt")
MODULI = ["cruscotto.py", "server.py", "piattaforma.py", "cache_ia.py", "consumi_cr.py", "radiografia.py", "saggi.py", "agenti.py", "standard.py", "elenco.py", "riordino.py", "strumenti.py", "lab_registro.py", "lab_agenda.py", "bottoni.py", "avvio_windows.pyw"]
CONF = {
    "reti.txt": "# Reti da cui si può aprire il cruscotto oltre a questo PC (inizio dell'indirizzo o rete CIDR, una per riga).\n# Vuoto = solo questo PC. Esempio: 10.0.\n",
    "aree.txt": "# Cartelle di lavoro -> area (una per riga: inizio del percorso, spazio, area).\n# Aree: cantiere, progetto, amministrazione, ai, casa.\n# Esempi:\n# D:\\Lavori cantiere\n# \\\\server\\Progetti progetto\n",
    "copie.txt": "# Cartella delle copie giornaliere e settimanali delle sessioni (una riga). Vuota = nessuna copia.\n",
    "backup.txt": "# Cartella per la copia di ordine, \"fatto\", fissate e preferenze (una riga). Vuota = nessuna copia.\n",
}


def esci(msg):
    print(msg)
    sys.exit(1)


def desktop():
    """Il Desktop vero, anche quando è dentro OneDrive."""
    import ctypes
    from ctypes import wintypes
    b = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, b) == 0 and os.path.isdir(b.value):
        return b.value
    return os.path.join(os.path.expanduser("~"), "Desktop")


def acceso():
    """Il programma di avvio è in funzione? (tiene bloccato avvio.lock)"""
    p = os.path.join(DEST, "avvio.lock")
    if not os.path.exists(p):
        return False
    f = _modulo_avvio().prendi(p)
    if f:
        f.close()
    return not f


def ferma():
    if not os.path.isdir(DEST):
        return True
    with open(FERMA, "w") as f:
        f.write("1")
    for _ in range(40):
        if not acceso():
            return True
        time.sleep(0.5)
    return False


def chi(porta):
    try:  # senza il proxy di sistema, che non deve vedere le richieste locali
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{porta}/chi", timeout=3) as r:
            return r.read().decode("utf-8", "replace")
    except Exception:
        return None


def stesso(a, b):
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def libera(porta):
    for _ in range(20):  # dopo l'arresto Windows può tenere la porta per qualche secondo, finché il browser non chiude
        if _libera(porta):
            return True
        time.sleep(1)
    return False


def _libera(porta):
    s = socket.socket()
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        s.bind(("127.0.0.1", porta))
        return True
    except OSError:
        return False
    finally:
        s.close()


def pythonw():
    """Python senza finestra nera, accanto a quello in uso."""
    p = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return p if os.path.exists(p) else sys.executable


def registro(comando):
    """avvio.reg: lo importa installa.bat. UTF-16, così regge i nomi utente con lettere accentate."""
    v = comando.replace("\\", "\\\\").replace('"', '\\"')
    t = ("Windows Registry Editor Version 5.00\r\n\r\n[HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run]\r\n"
         f'"CruscottoDaily"="{v}"\r\n\r\n')
    with open(os.path.join(DEST, "avvio.reg"), "wb") as f:
        f.write(b"\xff\xfe" + t.encode("utf-16-le"))


def scelta_porta():
    v = os.environ.get("CRUSCOTTO_PORTA", "").strip()
    if not v:
        try:
            v = piattaforma.leggi_testo(os.path.join(DEST, "porta.txt")).strip()
        except FileNotFoundError:
            v = "8765"
        except OSError as e:
            raise Guasto(f"porta.txt non si legge adesso, riprova tra poco. Nulla è cambiato. ({e})")
    if not v.isdigit() or not 1024 <= int(v) <= 65535:
        raise Guasto(f"Porta non valida (1024-65535): {v}")
    return int(v)


def installa():
    print("Cruscotto Daily: installazione per Windows")
    print(f"Python {sys.version.split()[0]}: {sys.executable}")
    if stesso(QUI, DEST):
        esci("Apri installa.bat dalla cartella estratta dallo zip, non da quella installata.")
    for f in MODULI:  # prova di lettura prima di toccare l'installazione esistente
        try:
            with open(os.path.join(QUI, f), encoding="utf-8") as h:
                ast.parse(h.read())
        except (OSError, SyntaxError, ValueError) as e:
            esci(f"Il file {f} manca o non si legge: installazione interrotta, nulla è cambiato. ({e})")
    if not os.path.exists(os.path.join(QUI, "icona", "icona.ico")):
        esci("Manca la cartella icona: estrai di nuovo tutto lo zip. Nulla è cambiato.")
    base = piattaforma.base_claude()
    if os.path.isdir(os.path.join(base, "claude-code-sessions")):
        print(f"Sessioni di Claude: {base}")
    else:
        print("ATTENZIONE: non trovo le sessioni dell'app Claude su questo PC. Il cruscotto partirà vuoto.")
    avvio = os.path.join(DEST, "avvio_windows.pyw")
    comando = f'"{pythonw()}" "{avvio}"'
    file = MODULI + [os.path.join("icona", "icona.ico")]
    tutti = file + ["porta.txt", "avvio.reg"]
    cera = os.path.exists(avvio)
    modulo = _modulo_avvio()
    porta = 0
    try:
        if not ferma():
            raise Guasto("Il cruscotto già installato non si ferma: riavvia il PC e riprova.")
        if not modulo.rimetti(DEST):
            raise Guasto("Un aggiornamento precedente è rimasto a metà e non si completa: riavvia il PC e riprova.")
        porta = scelta_porta()  # dopo il ripristino: un aggiornamento a metà può avere lasciato la porta sbagliata
        if not libera(porta):
            raise Guasto(f"La porta {porta} è occupata da un altro programma. Scegline un'altra: apri il Prompt dei comandi in questa cartella e scrivi\n"
                         "   set CRUSCOTTO_PORTA=8790\n   installa.bat")
        os.makedirs(os.path.join(DEST, "icona"), exist_ok=True)
        for f in file:  # prima tutte le copie, della versione nuova e di quella vecchia, poi l'elenco, poi i cambi di nome
            shutil.copyfile(os.path.join(QUI, f), os.path.join(DEST, f + ".nuovo"))
        noti = None  # il programma di avvio già installato rifiuta un elenco con file che non conosce: quelli nuovi non si elencano, da soli non fanno nulla
        if cera:
            with open(avvio, encoding="utf-8") as h:
                noti = h.read()
        elenco = []
        for f in tutti:
            p = os.path.join(DEST, f)
            if noti is None or f'"{os.path.basename(f)}"' in noti:
                elenco.append(("1 " if os.path.exists(p) else "0 ") + f)
            if os.path.exists(p):
                shutil.copyfile(p, p + ".vecchio")
        with open(os.path.join(DEST, "aggiornamento.txt"), "w", encoding="utf-8") as h:
            h.write("\n".join(elenco + ["fine"]))
            h.flush()
            os.fsync(h.fileno())
        for f in file:
            piattaforma.sostituisci(os.path.join(DEST, f + ".nuovo"), os.path.join(DEST, f))
        for f, t in CONF.items():
            if not os.path.exists(os.path.join(DEST, f)):
                with open(os.path.join(DEST, f), "w", encoding="utf-8-sig") as h:  # con BOM: il Blocco note lo riconosce
                    h.write(t)
        with open(os.path.join(DEST, "porta.txt.nuovo"), "w") as h:
            h.write(str(porta))
        piattaforma.sostituisci(os.path.join(DEST, "porta.txt.nuovo"), os.path.join(DEST, "porta.txt"))
        if len(comando) <= 260:
            registro(comando)
        elif os.path.exists(os.path.join(DEST, "avvio.reg")):  # oltre il limite di Windows per l'avvio automatico
            os.remove(os.path.join(DEST, "avvio.reg"))
        riparti(avvio)
        if not risponde(porta):
            raise Guasto(f"Il servizio nuovo non risponde sulla porta {porta}. Dettagli in {os.path.join(DEST, 'server.err.log')}")
        os.remove(os.path.join(DEST, "aggiornamento.txt"))  # confermato
    except (Guasto, OSError) as e:
        print(e)
        if os.path.exists(os.path.join(DEST, "aggiornamento.txt")) and not (ferma() and modulo.rimetti(DEST)):
            print("Ripristino della versione precedente non completato: riavvia il PC, si completa da solo.")
        elif cera:
            riparti(avvio)
            print("La versione che avevi è di nuovo attiva." if risponde(int(modulo_porta())) else
                  "La versione che avevi è stata rimessa, ma non risponde ancora: riavvia il PC.")
        sys.exit(1)
    finally:
        if os.path.exists(FERMA):
            os.remove(FERMA)
    for f in tutti:
        if os.path.exists(os.path.join(DEST, f + ".vecchio")):
            try:
                os.remove(os.path.join(DEST, f + ".vecchio"))
            except OSError:
                pass
    print(f"OK: servizio attivo su http://127.0.0.1:{porta}")
    skill("installa", DEST, pythonw().replace("pythonw.exe", "python.exe"))
    collegamento(porta)
    avviso_rete(porta)
    if not os.environ.get("CRUSCOTTO_SENZA_PAUSA"):
        webbrowser.open(f"http://127.0.0.1:{porta}/")


class Guasto(Exception):
    pass


def skill(cosa, *a):
    """La skill «laboratorio» è un di più: se non si installa, il cruscotto resta buono."""
    try:
        import skill_laboratorio
        t = getattr(skill_laboratorio, cosa)(*a)
        if t:
            print(t)
    except Exception as e:
        print(f"Skill «laboratorio»: operazione non riuscita ({e}). Il resto è a posto.")


def riparti(avvio):
    if os.path.exists(FERMA):
        os.remove(FERMA)
    subprocess.Popen([pythonw(), avvio], cwd=os.path.dirname(DEST), close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000200)


def risponde(porta):
    for _ in range(30):
        c = chi(porta)
        if c and stesso(c, DEST):
            return True
        time.sleep(1)
    return False


def modulo_porta():
    try:
        return piattaforma.leggi_testo(os.path.join(DEST, "porta.txt")).strip() or "8765"
    except OSError:
        return "8765"


def di_chi(link):
    """PC che ha creato il collegamento; "" se non esiste, None se non è del cruscotto."""
    try:
        t = piattaforma.leggi_testo(link)
    except FileNotFoundError:
        return ""
    except OSError:
        return None
    m = re.search(r"\[CruscottoDaily\]\s+PC=([^\r\n]*)", t)
    return m.group(1).strip() if m else None


def collegamenti():
    """Il Desktop può essere condiviso con un altro PC da OneDrive: il secondo usa un nome con il suo nome."""
    d, pc = desktop(), re.sub(r"[^\w-]", "", platform.node()) or "PC"
    return pc, [os.path.join(d, "Cruscotto Daily.url"), os.path.join(d, f"Cruscotto Daily ({pc}).url")]


def avviso_rete(porta):
    """Con reti in reti.txt il cruscotto deve rispondere anche sull'indirizzo di rete, non solo su 127.0.0.1."""
    try:
        righe = [l for l in piattaforma.leggi_testo(os.path.join(DEST, "reti.txt")).splitlines() if l.strip() and not l.strip().startswith("#")]
        if righe:
            socket.create_connection((socket.gethostbyname(socket.gethostname()), porta), 5).close()
    except OSError:
        print("ATTENZIONE: per ora il cruscotto si apre solo da questo PC: un altro programma usa la stessa porta sulla rete. Dettagli in server.err.log.")


def collegamento(porta):
    try:
        pc, nomi = collegamenti()
        for n in sorted(nomi, key=lambda n: di_chi(n) != pc):  # prima quello che è già di questo PC
            if di_chi(n) in ("", pc):
                with open(n, "w", encoding="mbcs", errors="replace", newline="\r\n") as h:
                    h.write(f"[InternetShortcut]\nURL=http://127.0.0.1:{porta}/\nIconFile={os.path.join(DEST, 'icona', 'icona.ico')}\nIconIndex=0\n[CruscottoDaily]\nPC={pc}\n")
                print(f'Sul Desktop c\'è il collegamento "{os.path.basename(n)[:-4]}".')
                return
    except OSError as e:
        print(e)
    print(f"Collegamento sul Desktop non creato: apri http://127.0.0.1:{porta} nel browser.")


def rimuovi():
    if not os.path.isdir(DEST):
        print("Cruscotto Daily non è installato.")
        return
    avvio = os.path.join(DEST, "avvio_windows.pyw")
    via = DEST + "-rimosso-" + time.strftime("%Y%m%d%H%M%S")
    fatto = False
    try:
        if not ferma():
            esci("Il cruscotto non si ferma: riavvia il PC e riprova.")
        for i in range(20):
            try:
                os.rename(DEST, via)
                fatto = True
                break
            except OSError as e:
                if i == 19:
                    esci(f"Cartella in uso, non spostata: chiudi i programmi che la usano e riprova. ({e})")
                time.sleep(0.5)
    except OSError as e:
        esci(f"Rimozione non riuscita: riprova tra poco. ({e})")
    finally:
        if not fatto:  # nulla è cambiato: il cruscotto riparte
            if os.path.exists(FERMA):
                os.remove(FERMA)
            if os.path.exists(avvio):
                riparti(avvio)
    pc, nomi = collegamenti()
    for n in nomi:
        try:
            if di_chi(n) == pc:
                os.remove(n)
        except OSError:
            pass
    skill("rimuovi")
    print(f"Cruscotto Daily rimosso. Programma e preferenze sono in {via}: se non servono più, cancella la cartella.")


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):  # la finestra nera non ha tutti i caratteri: meglio un "?" che un errore
        if s and hasattr(s, "reconfigure"):
            s.reconfigure(errors="replace")
    if os.name != "nt":
        esci("Questo installatore è per Windows. Sul Mac usa installa.command.")
    os.makedirs(os.path.dirname(DEST), exist_ok=True)
    lucchetto = os.path.join(os.path.dirname(DEST), "cruscotto.installa.lock")
    mio = _modulo_avvio().prendi(lucchetto)
    if not mio:
        esci("Un'altra installazione è in corso: aspetta che finisca.")
    try:
        rimuovi() if "--rimuovi" in sys.argv[1:] else installa()
    finally:
        mio.close()
        try:
            os.remove(lucchetto)
        except OSError:
            pass
