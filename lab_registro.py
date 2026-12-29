"""Laboratorio: registro dei lavori di sviluppo seguiti con Claude. Un solo file, laboratorio/sviluppo.json, accanto al cruscotto.
Lo scrivono la skill «laboratorio» (da riga di comando) e la pagina /laboratorio (Chiudi, Riapri). Nulla esce da questo computer."""
import argparse, contextlib, datetime as D, json, os, re, sys, tempfile, time

DIR = os.environ.get("LAB_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "laboratorio")
REG = os.path.join(DIR, "sviluppo.json")
STATI = ("vivo", "fermo", "pausa", "chiuso")
RX_ID = re.compile(r"[a-z0-9][a-z0-9\-]{1,60}")
TESTI = ("nome", "contesto", "punto", "prossimo_passo")
ELENCHI = ("manca", "file")
# chiavi e password non entrano nel registro; un nome come task-... o «token: 1200000» invece sì
RX_SEGRETO = re.compile(r"(?<![A-Za-z0-9])sk-(?=[A-Za-z0-9_\-]*\d)[A-Za-z0-9_\-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|AKIA[A-Z0-9]{12,}|-----BEGIN [A-Z ]*PRIVATE KEY|(?i:password|passwd|api[_ -]?key|token)[\"']?\s*[=:]\s*(?=\S*[A-Za-z])(?=\S*\d)\S{8,}")


class Errore(Exception):
    pass


@contextlib.contextmanager
def blocco():
    """Una scrittura alla volta, anche tra programmi diversi."""
    os.makedirs(DIR, exist_ok=True)
    f = open(os.path.join(DIR, "sviluppo.lock"), "a+")
    try:
        fine = time.time() + 10
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.time() > fine:
                    raise Errore("il registro è occupato da un'altra scrittura: riprova")
                time.sleep(0.05)
        yield
    finally:
        f.close()  # chiudere libera il blocco


def leggi():
    """Registro, vuoto se non c'è ancora. Se è rovinato si ferma: non lo riscrive sopra."""
    for i in range(20):
        try:
            with open(REG, encoding="utf-8-sig") as f:
                d = json.load(f)
            break
        except FileNotFoundError:
            if not os.path.exists(REG + ".ultimo"):
                return {"versione": 1, "progetti": [], "idee": []}
            if i == 19:  # non si riparte da vuoto: la seconda scrittura cancellerebbe la copia buona
                raise Errore(f"manca {REG}, ma c'è la versione precedente {REG}.ultimo: rinominala in sviluppo.json, oppure spostala altrove per ripartire da vuoto")
            time.sleep(0.05)
        except PermissionError:  # Windows: file sostituito proprio adesso
            if i == 19:
                raise Errore("registro non leggibile: permesso negato")
            time.sleep(0.05)
        except (OSError, ValueError) as e:
            raise Errore(f"registro illeggibile ({type(e).__name__}): non lo tocco. La versione precedente è in {REG}.ultimo")
    P = d.get("progetti") if isinstance(d, dict) else None
    if not isinstance(P, list) or not all(isinstance(p, dict) and isinstance(p.get("id"), str) and RX_ID.fullmatch(p["id"]) for p in P):
        raise Errore(f"registro in un formato non riconosciuto: non lo tocco. La versione precedente è in {REG}.ultimo")
    d.setdefault("idee", [])
    _forma(d, "registro", ("idee",))
    for p in P:
        _forma(p, p["id"], ("decisioni", "cronologia", "sessioni", "attese"))
        if p.get("stato") not in STATI:
            raise Errore(f"{p['id']}: stato non riconosciuto, i valori sono {', '.join(STATI)}. Non tocco il registro")
    return d


def _forma(d, nome, campi):
    """Un registro cambiato a mano può avere campi di tipo sbagliato: meglio dirlo che rompersi a metà."""
    for k in campi:
        v = d.get(k, [])
        if not isinstance(v, list) or not all(isinstance(x, dict) and isinstance(x.get("n", 0), int) and isinstance(x.get("transcript", ""), str) for x in v):
            raise Errore(f"{nome}: il campo «{k}» non è in un formato riconosciuto. Non tocco il registro")


def _sostituisci(tmp, dest):
    for i in range(20):
        try:
            return os.replace(tmp, dest)
        except PermissionError:
            if os.name != "nt" or i == 19:
                raise
            time.sleep(0.05)


def _metti(testo, dest):
    fd, tmp = tempfile.mkstemp(dir=DIR, suffix=".tmp")  # leggibile solo da chi lo crea
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(testo)
            f.flush()
            os.fsync(f.fileno())
        _sostituisci(tmp, dest)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def scrivi(d):
    if os.path.exists(REG):
        with open(REG, encoding="utf-8-sig") as f:
            _metti(f.read(), REG + ".ultimo")
    d["aggiornato"] = ora()
    _metti(json.dumps(d, ensure_ascii=False, indent=1), REG)


def ora():
    return D.datetime.now().isoformat(timespec="minutes")


def testo(v, campo, massimo=2000, vuoto=False):
    if not isinstance(v, str) or (not v.strip() and not vuoto):
        raise Errore(f"{campo}: serve un testo")
    v = v.strip()
    if len(v) > massimo:
        raise Errore(f"{campo}: troppo lungo ({len(v)} caratteri, massimo {massimo})")
    if RX_SEGRETO.search(v):
        raise Errore(f"{campo}: sembra contenere una chiave o una password, non la scrivo")
    return v


def data(v, campo):
    try:
        return D.date.fromisoformat(v).isoformat()
    except (TypeError, ValueError):
        raise Errore(f"{campo}: data nel formato aaaa-mm-gg")


def trova(d, i):
    for p in d["progetti"]:
        if p["id"] == i:
            return p
    raise Errore(f"lavoro sconosciuto: {i}")


def collega(p, sessione):
    """Ricorda la sessione che scrive: la pagina ne fa il pulsante che la riapre."""
    s = (sessione or os.environ.get("CLAUDE_CODE_SESSION_ID") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{8,80}", s):
        return
    resto = [x for x in p.get("sessioni") or [] if isinstance(x, dict) and x.get("transcript") != s]
    p["sessioni"] = [{"transcript": s, "ultima": ora()}] + resto[:19]


def passo(p, chi, cosa, fonte):
    v = {"data": ora()[:10], "ora": ora()[11:16], "chi": chi, "cosa": testo(cosa, "cosa")}
    if fonte:
        v["fonte"] = testo(fonte, "fonte", 500)
    p.setdefault("cronologia", []).append(v)


def salva(d, i, c):
    """Crea o aggiorna un lavoro: si cambiano solo i campi ricevuti."""
    if not RX_ID.fullmatch(i):
        raise Errore("id: solo lettere minuscole senza accenti, numeri e trattini (da 2 a 61)")
    if not isinstance(c, dict):
        raise Errore("serve un oggetto JSON")
    ignoti = set(c) - set(TESTI) - set(ELENCHI) - {"stato", "attese"}
    if ignoti:
        raise Errore("campi non previsti: " + ", ".join(sorted(map(str, ignoti))))
    n = {k: testo(c[k], k, 200 if k == "nome" else 2000, vuoto=k in ("punto", "prossimo_passo")) for k in TESTI if k in c}
    for k in ELENCHI:
        if k in c:
            if not isinstance(c[k], list):
                raise Errore(f"{k}: serve un elenco")
            n[k] = [testo(x, k, 500) for x in c[k]]
    if "stato" in c:
        if c["stato"] not in STATI:
            raise Errore("stato: " + ", ".join(STATI))
        n["stato"] = c["stato"]
    if "attese" in c:
        if not isinstance(c["attese"], list) or not all(isinstance(x, dict) for x in c["attese"]):
            raise Errore("attese: serve un elenco di {chi, cosa, entro}")
        n["attese"] = []
        for x in c["attese"]:
            a = {"chi": testo(x.get("chi"), "attese.chi", 100), "cosa": testo(x.get("cosa"), "attese.cosa", 500)}
            if x.get("entro"):
                a["entro"] = data(x["entro"], "attese.entro")
            n["attese"].append(a)
    p = next((x for x in d["progetti"] if x["id"] == i), None)
    if p is None:
        if "nome" not in n or "contesto" not in n:
            raise Errore("lavoro nuovo: servono almeno nome e contesto")
        p = {"id": i, "stato": "vivo", "creato": ora()}
        d["progetti"].append(p)
    p.update(n)
    return p


def cambia_stato(d, i, stato, chi="tu", fonte="pagina Laboratorio"):
    if stato not in STATI:
        raise Errore("stato: " + ", ".join(STATI))
    p = trova(d, i)
    if p.get("stato") != stato:
        p["stato"] = stato
        passo(p, chi, {"chiuso": "Lavoro chiuso", "vivo": "Lavoro riaperto", "fermo": "Lavoro fermo", "pausa": "Lavoro in pausa"}[stato], fonte)
    return p


def decisione(p, a):
    dd = p.setdefault("decisioni", [])
    if a.domanda:
        v = {"n": max([x.get("n", 0) for x in dd] or [0]) + 1, "domanda": testo(a.domanda, "domanda"), "stato": "aperta", "data": ora()[:10]}
        if a.consiglio:
            v["consiglio"] = testo(a.consiglio, "consiglio")
        dd.append(v)
        return f"decisione {v['n']} aperta"
    n = a.chiudi or a.riapri
    v = next((x for x in dd if x.get("n") == n), None)
    if not v:
        raise Errore(f"decisione {n} non trovata" if n else "serve --domanda, --chiudi N oppure --riapri N")
    if (v.get("stato") == "chiusa") == bool(a.chiudi):
        raise Errore(f"decisione {n} è già chiusa: per cambiare la risposta prima --riapri {n}" if a.chiudi else f"decisione {n} è già aperta")
    if a.chiudi:
        v.update(stato="chiusa", risposta=testo(a.risposta, "risposta"), decisa_il=ora()[:10])
        if a.fonte:
            v["fonte"] = testo(a.fonte, "fonte", 500)
        return f"decisione {n} chiusa"
    passo(p, "Claude", f"Decisione {n} riaperta. La risposta era: {v.get('risposta')}"[:2000], v.get("fonte") or "")
    v["stato"] = "aperta"
    for k in ("risposta", "decisa_il", "fonte"):
        v.pop(k, None)
    return f"decisione {n} riaperta"


def riassunto(d):
    if not d["progetti"] and not d["idee"]:
        return "Registro vuoto."
    r = []
    for s in STATI:
        for p in [p for p in d["progetti"] if p.get("stato") == s]:
            ap = sum(x.get("stato") == "aperta" for x in p.get("decisioni") or [])
            r.append(f"[{s}] {p['id']}: {p.get('nome')}" + (f" | decisioni aperte: {ap}" if ap else "") + (f" | prossimo passo: {p['prossimo_passo']}" if p.get("prossimo_passo") else ""))
    r += [f"[idea {x.get('n')}] {x.get('testo')}" for x in d["idee"]]
    return "\n".join(r)


def principale(argv=None):
    A = argparse.ArgumentParser(description="Registro del Laboratorio")
    S = A.add_subparsers(dest="cmd", required=True)
    s = S.add_parser("mostra", help="elenco, oppure la scheda completa di un lavoro")
    s.add_argument("id", nargs="?")
    s = S.add_parser("salva", help="crea o aggiorna un lavoro con i campi di un JSON (file o ingresso standard)")
    s.add_argument("id")
    s.add_argument("--file")
    s.add_argument("--sessione")
    s = S.add_parser("passo", help="aggiunge un fatto alla cronologia")
    s.add_argument("id")
    s.add_argument("--cosa", required=True)
    s.add_argument("--fonte", required=True)
    s.add_argument("--chi", default="Claude", choices=("Claude", "tu"))
    s.add_argument("--punto")
    s.add_argument("--prossimo")
    s.add_argument("--sessione")
    s = S.add_parser("decisione", help="apre, chiude o riapre una decisione")
    s.add_argument("id")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--domanda")
    g.add_argument("--chiudi", type=int)
    g.add_argument("--riapri", type=int)
    s.add_argument("--consiglio")
    s.add_argument("--risposta")
    s.add_argument("--fonte")
    s.add_argument("--sessione")
    s = S.add_parser("stato", help="vivo, fermo, pausa, chiuso")
    s.add_argument("id")
    s.add_argument("stato", choices=STATI)
    s.add_argument("--fonte", required=True)
    s.add_argument("--sessione")
    s = S.add_parser("idea", help="segna o toglie un'idea")
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--testo")
    g.add_argument("--togli", type=int)
    a = A.parse_args(argv)
    if a.cmd == "mostra":
        d = leggi()
        return json.dumps(trova(d, a.id), ensure_ascii=False, indent=1) if a.id else riassunto(d)
    c = None
    if a.cmd == "salva":  # prima del blocco: l'ingresso può tardare
        try:
            if a.file:
                with open(a.file, encoding="utf-8-sig") as f:
                    c = json.load(f)
            else:
                c = json.loads(sys.stdin.buffer.read().decode("utf-8-sig"))
        except (OSError, ValueError) as e:
            raise Errore(f"JSON non leggibile: {e}")
    with blocco():
        d = leggi()
        if a.cmd == "idea":
            if a.testo:
                n = max([x.get("n", 0) for x in d["idee"]] or [0]) + 1
                d["idee"].append({"n": n, "testo": testo(a.testo, "idea", 500), "data": ora()[:10]})
                esito = f"idea {n} segnata"
            else:
                resto = [x for x in d["idee"] if x.get("n") != a.togli]
                if len(resto) == len(d["idee"]):
                    raise Errore(f"idea {a.togli} non trovata")
                d["idee"], esito = resto, f"idea {a.togli} tolta"
        elif a.cmd == "stato":
            collega(cambia_stato(d, a.id, a.stato, "Claude", a.fonte), a.sessione)
            esito = f"{a.id}: {a.stato}"
        else:
            if a.cmd == "salva":
                p = salva(d, a.id, c)
                esito = f"{a.id}: salvato"
            else:
                p = trova(d, a.id)
                if a.cmd == "decisione":
                    esito = f"{a.id}: {decisione(p, a)}"
                else:
                    passo(p, a.chi, a.cosa, a.fonte)
                    if a.punto is not None:
                        p["punto"] = testo(a.punto, "punto", vuoto=True)
                    if a.prossimo is not None:
                        p["prossimo_passo"] = testo(a.prossimo, "prossimo", vuoto=True)
                    esito = f"{a.id}: passo segnato"
            collega(p, a.sessione)
        scrivi(d)
    return "OK " + esito


if __name__ == "__main__":
    for s_ in (sys.stdout, sys.stderr):
        if hasattr(s_, "reconfigure"):
            s_.reconfigure(encoding="utf-8", errors="replace")
    try:
        print(principale())
    except (Errore, OSError, ValueError) as e_:
        print(f"NON FATTO: {e_}", file=sys.stderr)
        sys.exit(1)
