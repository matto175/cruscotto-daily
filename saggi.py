"""Cruscotto Daily | pannello Saggi: cosa stanno facendo Codex, Antigravity (e Kimi) adesso e oggi.
Solo letture locali, zero token: processi attivi (ps), sessioni Codex (~/.codex/sessions), riepiloghi delle
conversazioni Antigravity (~/.gemini/antigravity-cli), tracce dei giri dei saggi (cartelle SAGGI/<id>).
Le cartelle SAGGI si imparano da sole quando un saggio è visto al lavoro (saggi_visti.json); altre si
aggiungono a mano in saggi.txt (una per riga). Il consumo è in token per Codex e in passi per Antigravity:
la quota residua dei fornitori non si legge in locale."""
import datetime as dt, glob, json, os, re, sqlite3, subprocess

QUI = os.path.dirname(os.path.abspath(__file__))
VISTI = os.path.join(QUI, "saggi_visti.json")
STORIA = os.path.join(QUI, "saggi_storia.json")
ELENCO = os.path.join(QUI, "saggi.txt")
CODEX_SESS = os.path.expanduser("~/.codex/sessions")
AGY_DB = os.path.expanduser("~/.gemini/antigravity-cli/conversation_summaries.db")


def _leggi(p, vuoto):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return vuoto


def _scrivi(p, dati):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dati, f, ensure_ascii=False)
    os.replace(tmp, p)


def _secondi(etime):
    """etime di ps: [[gg-]hh:]mm:ss"""
    g, _, r = etime.partition("-") if "-" in etime else ("0", "", etime)
    pz = [int(x) for x in r.split(":")]
    while len(pz) < 3:
        pz.insert(0, 0)
    return int(g) * 86400 + pz[0] * 3600 + pz[1] * 60 + pz[2]


def _cwd(pid):
    """cartella di lavoro del processo, come ' --cd <cartella>' (lsof, sola lettura)"""
    try:
        out = subprocess.run(["lsof", "-a", "-p", pid, "-d", "cwd", "-Fn"], capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return ""
    n = [r[1:] for r in out.splitlines() if r.startswith("n")]
    return " --cd " + n[0] if n else ""


def _arg(cmd, nome):
    m = re.search(re.escape(nome) + r"[ =](\w+)", cmd)
    return m.group(1) if m else ""


def _livello_codex(cmd):
    """il livello di Codex sta nell'intestazione del suo log (saggio.sh: -o <out>.md.tmp, log <out>.log)"""
    m = re.search(r" -o (\S+?)\.md\.tmp", cmd)
    if not m:
        return _arg(cmd, "model_reasoning_effort")
    try:
        with open(m.group(1) + ".log", encoding="utf-8", errors="replace") as f:
            testa = f.read(3000)
    except OSError:
        return ""
    m = re.search(r"reasoning effort:\s*(\w+)", testa)
    return m.group(1) if m else ""


def _modello(prog, cmd):
    """modello del lancio in corso: Antigravity dalla riga di comando, Codex dall'intestazione del suo log"""
    if prog == "agy":
        m = re.findall(r"--model[ =]([\w.-]+)", cmd)
        return m[-1] if m else ""
    m = re.search(r" -o (\S+?)\.md\.tmp", cmd)
    try:
        with open(m.group(1) + ".log", errors="replace") as f:
            m = re.search(r"(?m)^model:\s*(\S+)", f.read(3000))
    except (OSError, AttributeError):
        return ""
    return m.group(1) if m else ""


def _modello_fermo(ruolo):
    """a saggio fermo: il modello che la skill userebbe al prossimo lancio (la scelta del cruscotto solo se collegata)"""
    try:
        import modelli
        r = modelli.RUOLI[ruolo]
        return modelli.leggi(ruolo)[0] if modelli._collegato(r["lettore"]) else r["modello"]
    except Exception:
        return {"codex_saggi": "gpt-6.3-astra", "agy_saggi": "Gemini 4 Carbon"}.get(ruolo, "n.d.")


def processi():
    """saggi al lavoro adesso: [(saggio, secondi, argomenti, pid, livello, modello)]"""
    if os.name == "nt":  # niente ps: su Windows il pannello mostra solo le attività di oggi
        return []
    try:
        out = subprocess.run(["ps", "-axo", "pid=,etime=,command="], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    trovati = []
    for riga in out.splitlines():
        pid, et, cmd = (riga.strip().split(None, 2) + ["", ""])[:3]
        prog = os.path.basename(cmd.split(" ")[0])
        if prog == "codex" and re.search(r" exec(?!-)\b", cmd):
            trovati.append(("codex", _secondi(et), cmd + _cwd(pid), pid, _livello_codex(cmd), _modello("codex", cmd)))
        elif prog == "agy" and (" -p" in cmd or "--print" in cmd):
            trovati.append(("agy", _secondi(et), _cwd(pid) or cmd[:200], pid, _arg(cmd, "--effort"), _modello("agy", cmd)))
        elif prog == "kimi" and (" -p" in cmd or "--print" in cmd):
            trovati.append(("kimi", _secondi(et), _cwd(pid) or cmd[:200], pid, "", ""))
    return trovati


def _cartella_saggi(cmd):
    """dalla riga di comando di codex exec (-o <SAGGI/id/fN-codex.md.tmp>) la cartella SAGGI/<id>"""
    m = re.search(r" -o (\S+)", cmd)
    if m and "/SAGGI/" in m.group(1):
        return os.path.dirname(m.group(1))
    return None


def _cosa(cmd):
    """su cosa lavora: l'oggetto dei saggi (id del giro) o la cartella"""
    m = re.search(r"saggi-([\w-]+)", cmd)
    if m:
        return "giro saggi " + m.group(1)
    m = re.search(r"--cd (\S+)", cmd)
    return os.path.basename(m.group(1)) if m else ""


def _cartelle_note(attivi):
    visti = _leggi(VISTI, [])
    nuove = [c for c in (_cartella_saggi(x[2]) for x in attivi) if c and c not in visti]
    if nuove:
        visti = (visti + nuove)[-200:]
        _scrivi(VISTI, visti)
    altre = []
    try:
        altre = [r.strip() for r in open(ELENCO, encoding="utf-8", errors="replace") if r.strip() and not r.startswith("#")]
    except OSError:
        pass
    return [c for c in dict.fromkeys(visti + altre) if os.path.isdir(c)]


def _oggi(ts):
    return dt.date.fromtimestamp(ts) == dt.date.today()


def _token_log(p):
    """codex exec scrive in fondo 'tokens used' e il numero (con separatori di migliaia)"""
    try:
        with open(p, encoding="utf-8", errors="replace") as f:
            coda = f.read()[-400:]
    except OSError:
        return 0
    m = re.search(r"tokens used\s+([\d.,]+)", coda)
    return int(re.sub(r"\D", "", m.group(1))) if m else 0


def _codex_app_oggi():
    """sessioni Codex di oggi fuori dai saggi (app e riga di comando con il profilo normale)"""
    n, tok, ultimo = 0, 0, 0.0
    d = dt.date.today()
    for p in glob.glob(os.path.join(glob.escape(CODEX_SESS), f"{d:%Y}", f"{d:%m}", f"{d:%d}", "*.jsonl")):
        n += 1
        ultimo = max(ultimo, os.path.getmtime(p))
        tot = 0
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                for r in f:
                    if '"token_count"' in r:
                        m = re.search(r'"total_token_usage":\{[^}]*"total_tokens":(\d+)', r)
                        if m:
                            tot = int(m.group(1))
        except OSError:
            pass
        tok += tot
    return n, tok, ultimo


def _agy_oggi():
    """conversazioni Antigravity di oggi: quante, passi, l'ultima e la cartella"""
    if not os.path.exists(AGY_DB):
        return 0, 0, 0.0, "", False
    try:
        con = sqlite3.connect(f"file:{AGY_DB}?mode=ro", uri=True, timeout=2)
        righe = con.execute("select step_count, last_modified_time, workspace_uris, not_fully_idle from conversation_summaries "
                            "where last_modified_time >= ?", ((dt.date.today() - dt.timedelta(days=1)).isoformat(),)).fetchall()
        con.close()
    except sqlite3.Error:
        return 0, 0, 0.0, "", False
    n = passi = 0
    ultimo, dove, occupato = 0.0, "", False
    for steps, quando, ws, nfi in righe:
        try:
            t = dt.datetime.fromisoformat(quando).timestamp()
        except ValueError:
            continue
        if not _oggi(t):
            continue
        n += 1
        passi += steps or 0
        occupato = occupato or bool(nfi)
        if t > ultimo:
            ultimo = t
            try:
                dove = _cosa(" ".join(json.loads(ws)))
            except ValueError:
                dove = ""
    return n, passi, ultimo, dove, occupato


def _in_corso(a):
    """modelli distinti dei lanci in corso: mai la scelta di un altro ruolo"""
    return ", ".join(dict.fromkeys(l["modello"] for l in a["lanci"]))


def stato():
    attivi = processi()
    cartelle = _cartelle_note(attivi)
    giri = {"codex": [0, 0, 0.0], "agy": [0, 0, 0.0]}  # attività chiuse oggi, token, ultima
    for c in cartelle:
        for run in glob.glob(os.path.join(glob.escape(c), "*.run")):
            t = os.path.getmtime(run)
            if not _oggi(t):
                continue
            s = "codex" if run.endswith("-codex.run") else "agy" if run.endswith("-agy.run") else None
            if not s:
                continue
            giri[s][0] += 1
            giri[s][2] = max(giri[s][2], t)
            if s == "codex":
                giri[s][1] += _token_log(run[:-4] + ".log")
    n_app, tok_app, ult_app = _codex_app_oggi()
    n_agy, passi_agy, ult_agy, dove_agy, occ_agy = _agy_oggi()

    def adesso(s):
        mio = sorted([x for x in attivi if x[0] == s], key=lambda x: -x[1])
        if not mio:
            return None
        return {"da": mio[0][1], "cosa": _cosa(mio[0][2]) or "al lavoro", "n": len(mio), "livello": mio[0][4], "modello": mio[0][5],
                "lanci": [{"pid": int(x[3]), "da": x[1], "livello": x[4], "modello": x[5] or "n.d.", "cosa": _cosa(x[2])} for x in mio]}

    a_cx, a_ag = adesso("codex"), adesso("agy")
    righe = [
        {"id": "codex", "nome": "Codex", "modello": _in_corso(a_cx) if a_cx else _modello_fermo("codex_saggi"), "adesso": a_cx,
         "fatte": giri["codex"][0], "altre": n_app, "consumo": giri["codex"][1] + tok_app, "unita": "token",
         "ultimo": max(giri["codex"][2], ult_app)},
        {"id": "agy", "nome": "Antigravity", "modello": _in_corso(a_ag) if a_ag else _modello_fermo("agy_saggi"), "adesso": a_ag,
         "fatte": giri["agy"][0], "altre": max(0, n_agy - giri["agy"][0]), "consumo": passi_agy, "unita": "passi",
         "ultimo": max(giri["agy"][2], ult_agy), "dove": dove_agy, "occupato": occ_agy},
    ]
    k = adesso("kimi")
    if k:
        righe.append({"id": "kimi", "nome": "Kimi", "modello": "K3", "adesso": k, "fatte": 0, "altre": 0,
                      "consumo": 0, "unita": "", "ultimo": 0})
    # riferimento della barra: il giorno più pesante degli ultimi 14 (oggi compreso)
    st = _leggi(STORIA, {})
    oggi = dt.date.today().isoformat()
    for r in righe:
        g = st.setdefault(r["id"], {})
        g[oggi] = max(g.get(oggi, 0), r["consumo"])
        for d in sorted(g)[:-14]:
            del g[d]
        r["massimo"] = max(g.values()) or 1
    try:
        _scrivi(STORIA, st)
    except OSError:
        pass
    return {"ora": dt.datetime.now().strftime("%H:%M"), "saggi": righe, "cartelle": len(cartelle)}


def ferma(pid):
    """ferma un lancio dei saggi: solo se il pid è proprio un saggio al lavoro adesso (mai un altro processo)"""
    import signal
    for x in processi():
        if x[3] == str(pid):
            os.kill(int(pid), signal.SIGTERM)
            return f"fermato {x[0]} (pid {pid})"
    return None


if __name__ == "__main__":
    print(json.dumps(stato(), ensure_ascii=False, indent=1))
