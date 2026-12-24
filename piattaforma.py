"""Differenze fra macOS e Windows, tutte qui: dove sono i dati dell'app Claude, lettura e scrittura dei file, apertura di sessioni e cartelle."""
import fnmatch, glob, os, re, subprocess, sys, time

WIN = os.name == "nt"
_BASE = [0.0, ""]


def _basi_windows():
    """L'app per Windows ha usato tre cartelle diverse a seconda dell'installazione (classica, pacchetto MSIX, MSIX recente)."""
    casa = os.path.expanduser("~")
    roaming = os.environ.get("APPDATA") or os.path.join(casa, "AppData", "Roaming")
    locale = os.environ.get("LOCALAPPDATA") or os.path.join(casa, "AppData", "Local")
    return ([os.path.join(roaming, "Claude")]
            + sorted(glob.glob(os.path.join(glob.escape(locale), "Packages", "*Claude_*", "LocalCache", "Roaming", "Claude")))
            + sorted(glob.glob(os.path.join(glob.escape(locale), "Claude-Data", "*[Cc]laude_*"))))


def base_claude():
    """Cartella dati dell'app Claude. Su Windows, se ce n'è più d'una, quella con la sessione toccata per ultima."""
    if not WIN:
        return os.path.expanduser("~/Library/Application Support/Claude")
    if _BASE[1] and time.time() - _BASE[0] < 60:
        return _BASE[1]
    migliore, quando = "", -1.0
    for b in _basi_windows():
        for f in trova(b, "claude-code-sessions", "*", "*", "local_*.json"):
            try:
                t = os.path.getmtime(f)
            except OSError:
                continue
            if t > quando:
                migliore, quando = b, t
    _BASE[:] = [time.time(), migliore or _basi_windows()[0]]
    return _BASE[1]


def apri_byte(p):
    """open(p, "rb") che su Windows non impedisce ad altri programmi (l'app Claude, l'antivirus) di rinominare o sostituire il file nel frattempo."""
    if not WIN:
        return open(p, "rb")
    import ctypes, msvcrt
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k.CreateFileW.restype = wintypes.HANDLE
    h = k.CreateFileW(p, 0x80000000, 7, None, 3, 0x80, None)  # lettura; condivide lettura, scrittura e cancellazione; solo se esiste
    if h is None or h == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    return os.fdopen(msvcrt.open_osfhandle(h, os.O_RDONLY | os.O_BINARY), "rb")


def trova(base, *parti):
    """glob dentro una cartella data. Su Windows regge anche i percorsi oltre 260 caratteri (prefisso \\\\?\\)."""
    if not WIN:
        return glob.glob(os.path.join(glob.escape(base), *parti))
    b = os.path.abspath(base)
    if not b.startswith("\\\\?\\"):
        b = "\\\\?\\UNC\\" + b[2:] if b.startswith("\\\\") else "\\\\?\\" + b
    dove = [b]
    for x in parti:
        nuovi = []
        for d in dove:
            if not re.search(r"[*?\[]", x):
                if os.path.exists(os.path.join(d, x)):
                    nuovi.append(os.path.join(d, x))
                continue
            try:
                with os.scandir(d) as e:
                    nuovi += [v.path for v in e if fnmatch.fnmatch(v.name, x)]
            except OSError:
                pass
        dove = nuovi
    return dove


def leggi_byte(p):
    with apri_byte(p) as f:
        return f.read()


def cartella(riga):
    """Cartella scritta in copie.txt o backup.txt: senza virgolette e barra finale, ma 'D:\\' resta la radice del disco."""
    riga = riga.strip().strip('"')
    if not WIN:
        return riga.rstrip("/")
    c = riga.rstrip("/\\")
    c = c + "\\" if re.match(r"^[A-Za-z]:$", c) else c
    return c if os.path.isabs(c) else ""


def leggi_testo(p):
    """Testo scritto dal programma o a mano: UTF-8 (anche con BOM), UTF-16 con BOM, altrimenti la codifica di Windows (Blocco note)."""
    b = leggi_byte(p)
    if b[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return b.decode("utf-16", "replace")
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        return b.decode("cp1252", "replace")


def sostituisci(tmp, dest, pulisci=True):
    """os.replace; su Windows riprova se la destinazione è aperta per un attimo da un altro programma."""
    for i in range(20 if WIN else 1):
        try:
            return os.replace(tmp, dest)
        except PermissionError:
            if not WIN or i == 19:
                if pulisci:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                raise
            time.sleep(0.05)


def percorso(c):
    """Cartella di lavoro con le barre normali: 'D:\\\\Lavori\\\\X' -> 'D:/Lavori/X'. I percorsi Mac restano uguali."""
    c = c or ""
    return c.replace("\\", "/") if re.match(r"^(?:[A-Za-z]:|\\\\)", c) else c


def comincia(c, pref):
    """c sta dentro la cartella pref? Su percorsi Windows senza distinguere maiuscole."""
    a, b = percorso(c), percorso(pref)
    if a != (c or "") or re.match(r"^[A-Za-z]:", a):
        a, b = a.lower(), b.lower()
    return a.startswith(b)


def apri_sessione(sid):
    """Windows: apre la sessione nell'app Claude con il suo collegamento."""
    try:
        os.startfile("claude://claude.ai/epitaxy/" + sid)
        return True, "richiesta inviata all'app Claude"
    except OSError as e:
        return False, f"apertura non riuscita: l'app Claude non risponde ai collegamenti claude:// ({e})"


def mostra(p, cartella):
    """Mostra un file (o apre una cartella) nel Finder o in Esplora file."""
    if not WIN:
        return subprocess.run(["open", p] if cartella else ["open", "-R", p], timeout=10).returncode == 0
    try:
        if cartella:
            os.startfile(p)
        else:
            subprocess.Popen('explorer /select,"%s"' % os.path.normpath(p))  # explorer restituisce 1 anche quando riesce
        return True
    except OSError:
        return False


# con un pezzo di HTML o di codice attorno: così non si toccano titoli e note dell'utente, dove virgolette e simboli sono codificati
_TESTI = (('mk("a","mostra nel Finder"', 'mk("a","mostra in Esplora file"'), ('<span class="nota">riservato a questo Mac &middot;', '<span class="nota">riservato a questo PC &middot;'),
          ('title="copie dei dati sul NAS, solo da questo Mac"', 'title="copie dei dati, solo da questo PC"'),
          ('title="porta avanti la sua finestra, se c\'è; altrimenti la apre nella finestra principale"', 'title="apre la sessione nell\'app Claude"'),
          ('>Mostra nel Finder</button>', '>Mostra in Esplora file</button>'), ('aria-label="Mostra nel Finder ', 'aria-label="Mostra in Esplora file '))


def adatta(pagina):
    """Windows: nasconde i comandi che usano le finestre del Mac (nuova finestra, disposizione, sempre sopra) e cambia le parole."""
    if not WIN:
        return pagina
    for a, b in _TESTI:
        pagina = pagina.replace(a, b)
    pagina = pagina.replace(":'fermo';", ":'stato in tempo reale non disponibile su Windows';").replace(':"fermo")).join(" · ")', ':"n.d.")).join(" · ")')
    return pagina.replace("</head>", '<style>a[data-m="nuova"],#sopra,.fin{display:none!important}</style></head>', 1)
