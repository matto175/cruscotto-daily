"""Subagenti delle sessioni Claude Code, dai file locali (sola lettura, 0 token). 07/12/2026.

Fonti: ~/.claude/projects/<cartella>/<uuid sessione>/subagents/agent-<id>.meta.json (tipo, descrizione,
modello, primo piano / background) e agent-<id>.jsonl (orari e token).
- token: ultima occorrenza di message.usage per message.id (come consumi_cr.py);
- "al lavoro" = transcript del subagente scritto negli ultimi LAVORA secondi (stima: il formato
  non dice in modo documentato quando un subagente ha finito);
- si guardano solo i subagenti con transcript toccato nelle ultime ORE ore.
"""
import glob, json, os, re, threading, time
from datetime import datetime

import piattaforma  # noqa: E402

RADICE = os.path.expanduser("~/.claude/projects")
ORE = 24
LAVORA = 90
_LK = threading.Lock()
_CACHE = {}          # jsonl -> ((mtime, size), dati)
_IDX = (0.0, {})     # (istante, {uuid sessione: [subagenti]})
_TS = re.compile(rb'"timestamp":"([0-9T:.\-]+Z?)"')
_ID = re.compile(rb'"message":\{[^{}]{0,400}?"id":"(msg_[A-Za-z0-9_]+)"')
_MOD = re.compile(rb'"model":"(claude-[a-z0-9.\-]+)"')
_NUM = {c: re.compile(rb'"' + c.encode() + rb'":(\d+)') for c in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")}


def _file():
    """transcript dei subagenti, compresi quelli dei workflow (subagents/workflows/<giro>/)"""
    return (piattaforma.trova(RADICE, "*", "*", "subagents", "agent-*.jsonl")
            + piattaforma.trova(RADICE, "*", "*", "subagents", "workflows", "*", "agent-*.jsonl"))


def _madre(f):
    """cartella <uuid sessione> da cui dipende il subagente"""
    return f.split(os.sep + "subagents" + os.sep)[0]


def _istante(b):
    try:
        return datetime.fromisoformat(b.decode().replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def _leggi(f):
    """Orari e token di un transcript di subagente."""
    t0 = t1 = None
    msg, mod = {}, ""
    try:
        with piattaforma.apri_byte(f) as fh:
            for riga in fh:
                m = _TS.search(riga)
                if m:
                    t = _istante(m.group(1))
                    if t:
                        t0 = t if t0 is None else min(t0, t)
                        t1 = t if t1 is None else max(t1, t)
                if b'"type":"assistant"' not in riga:
                    continue
                if not mod:
                    mm = _MOD.search(riga)
                    mod = mm.group(1).decode() if mm else ""
                i = _ID.search(riga)
                if i:
                    msg[i.group(1)] = [int(x.group(1)) if (x := _NUM[c].search(riga)) else 0 for c in _NUM]
    except OSError:
        t0 = None
        msg = None
    if msg is None:  # bloccato adesso: zeri provvisori, da rileggere
        return {"t0": None, "t1": None, "inp": 0, "cw": 0, "cr": 0, "out": 0, "risp": 0, "mod_r": "", "provv": True}
    tot = [sum(v[k] for v in msg.values()) for k in range(4)]
    return {"t0": t0, "t1": t1, "inp": tot[0], "cw": tot[1], "cr": tot[2], "out": tot[3], "risp": len(msg), "mod_r": mod}


def indice():
    """{uuid sessione: [subagente, ...]} dei subagenti delle ultime ORE ore; rifatto al massimo ogni 15 s."""
    global _IDX
    with _LK:
        if time.time() - _IDX[0] < 15:
            return _IDX[1]
        ora, limite, idx = time.time(), time.time() - ORE * 3600, {}
        for f in _file():
            try:
                st = os.stat(f)
            except OSError:
                continue
            if st.st_mtime < limite:
                continue
            chiave = (st.st_mtime, st.st_size)
            c = _CACHE.get(f)
            if not c or c[0] != chiave:
                d = _leggi(f)
                try:
                    with piattaforma.apri_byte(f[:-6] + ".meta.json") as fh:
                        meta = json.load(fh)
                except (OSError, ValueError):
                    meta = {}
                if not isinstance(meta, dict):  # file valido ma non un oggetto (es. null): valori di ripiego
                    meta = {}
                d.update(tipo=str(meta.get("agentType") or "n.d."), cosa=str(meta.get("description") or ""),
                         modello=d.get("mod_r") or str(meta.get("model") or "n.d."), modo=str(meta.get("requestShape") or ""))
                c = (chiave, d)
                if not d.pop("provv", False):
                    _CACHE[f] = c
            d = dict(c[1], lavora=ora - st.st_mtime < LAVORA)
            idx.setdefault(os.path.basename(_madre(f)), []).append(d)
        for v in idx.values():
            v.sort(key=lambda d: d["t0"] or 0, reverse=True)
        for f in [f for f in list(_CACHE) if not os.path.exists(f)]:
            _CACHE.pop(f, None)
        _IDX = (ora, idx)
        return idx


def per_sessione(cli):
    """Subagenti di una sessione dell'app (tutte le sue sessioni CLI), i più recenti prima."""
    idx = indice()
    out = [d for c in cli for d in idx.get(c, [])]
    return sorted(out, key=lambda d: d["t0"] or 0, reverse=True)


if __name__ == "__main__":
    for s, v in sorted(indice().items(), key=lambda x: -len(x[1]))[:5]:
        print(s[:8], len(v), "subagenti,", sum(d["lavora"] for d in v), "al lavoro;", [(d["tipo"], d["modello"], d["out"]) for d in v[:3]])


# --- statistiche per tipo di subagente, ultimi 30 giorni (pannello "agenti" del menu, 07/12/2026) ---
GIORNI = 30
_ESITI = {}      # file della sessione madre -> ((mtime, size), {agentId: esito})
_STAT = None     # ultimo calcolo
_RE_FG = re.compile(rb'"toolUseResult":\{[^{}]{0,300}?"status":"([a-z_]+)"[^{}]{0,300}?"agentId":"([a-z0-9]+)"|"toolUseResult":\{[^{}]{0,300}?"agentId":"([a-z0-9]+)"[^{}]{0,300}?"status":"([a-z_]+)"')
_RE_NT = re.compile(rb'<task-id>([a-z0-9]+)</task-id>.{0,600}?<status>([a-z_]+)</status>', re.S)


def _esiti_giro(p):
    """{agentId: "completed"} dei subagenti di un workflow che hanno consegnato un risultato"""
    es = {}
    try:
        with piattaforma.apri_byte(p) as fh:
            for riga in fh:
                try:
                    d = json.loads(riga)
                except ValueError:
                    continue
                if isinstance(d, dict) and d.get("type") == "result" and d.get("agentId"):
                    es[d["agentId"]] = "completed"
    except OSError:
        pass
    return es


def _esiti_madre(p):
    """{agentId: stato} dalla sessione madre: risposta dello strumento Agent (primo piano) e notifiche di fine (background)."""
    try:
        st = os.stat(p)
    except OSError:
        return {}
    c = _ESITI.get(p)
    if c and c[0] == (st.st_mtime, st.st_size):
        return c[1]
    es = {}
    try:
        with piattaforma.apri_byte(p) as fh:
            for riga in fh:
                if b"agentId" in riga and b'"toolUseResult"' in riga:
                    for m in _RE_FG.finditer(riga):
                        s, a = (m.group(1), m.group(2)) if m.group(1) else (m.group(4), m.group(3))
                        if s != b"async_launched":
                            es[a.decode()] = s.decode()
                if b"<task-notification>" in riga:
                    for m in _RE_NT.finditer(riga):
                        es[m.group(1).decode()] = m.group(2).decode()
    except OSError:
        pass
    _ESITI[p] = ((st.st_mtime, st.st_size), es)
    return es


def _gruppo(cosa):
    """Compito di un general-purpose: prime due parole della descrizione, in minuscolo."""
    p = re.findall(r"[a-zà-ù0-9]+", cosa.lower())
    return " ".join(p[:2]) or "senza descrizione"


def calcola():
    """Righe per tipo (e per compito dei general-purpose): lanci, modello, token medi, durata media, esiti."""
    global _STAT
    limite, cache, agg, fratelli = time.time() - GIORNI * 86400, {}, {}, {}
    for f in _file():
        try:
            st = os.stat(f)
        except OSError:
            continue
        if st.st_mtime < limite:
            continue
        c = _CACHE.get(f)
        if not c or c[0] != (st.st_mtime, st.st_size):
            d = _leggi(f)
            try:
                with piattaforma.apri_byte(f[:-6] + ".meta.json") as fh:
                    meta = json.load(fh)
            except (OSError, ValueError):
                meta = {}
            if not isinstance(meta, dict):
                meta = {}
            d.update(tipo=str(meta.get("agentType") or "n.d."), cosa=str(meta.get("description") or ""),
                     modello=d.get("mod_r") or str(meta.get("model") or "n.d."), modo=str(meta.get("requestShape") or ""))
            c = ((st.st_mtime, st.st_size), d)
            if not d.pop("provv", False):
                with _LK:
                    _CACHE[f] = c
        d = c[1]
        madre = _madre(f) + ".jsonl"
        if madre not in cache:
            cache[madre] = _esiti_madre(madre)
        ident = os.path.basename(f)[6:-6]
        esito = cache[madre].get(ident, "")
        if not esito and os.sep + "workflows" + os.sep in f:  # gli esiti dei workflow stanno nel journal del giro
            g = os.path.join(os.path.dirname(f), "journal.jsonl")
            if g not in cache:
                cache[g] = _esiti_giro(g)
            esito = cache[g].get(ident, "")
        chiavi = [(d["tipo"], "")] + ([("general-purpose", _gruppo(d["cosa"]))] if d["tipo"] == "general-purpose" else [])
        fratelli.setdefault(madre, []).append((d["t0"] or 0, d["t1"] or 0, d["tipo"], d["cosa"].strip().lower(), chiavi))
        for k in chiavi:
            a = agg.setdefault(k, {"n": 0, "mod": {}, "inp": 0, "out": 0, "dur": 0, "ok": 0, "ko": 0, "nd": 0, "rif": 0})
            a["n"] += 1
            a["mod"][d["modello"]] = a["mod"].get(d["modello"], 0) + 1
            a["inp"] += d["inp"] + d["cw"] + d["cr"]
            a["out"] += d["out"]
            a["dur"] += max(0, (d["t1"] or 0) - (d["t0"] or 0))
            if esito == "completed":
                a["ok"] += 1
            elif esito in ("failed", "killed", "error", "cancelled", "stopped"):
                a["ko"] += 1
            else:
                a["nd"] += 1
    # "rifatti" (stima): nella stessa sessione madre, entro RIFA secondi dalla fine, parte un altro subagente
    # dello stesso tipo con la stessa descrizione, oppure con una descrizione che dice di rifare o correggere
    for v in fratelli.values():
        v.sort(key=lambda x: x[0])
        for i, x in enumerate(v):
            if any(y[2] == x[2] and 0 <= y[0] - x[1] <= RIFA and ((x[3] and y[3] == x[3]) or _RIFA_P.search(y[3])) for y in v[i + 1:]):
                for k in x[4]:
                    agg[k]["rif"] += 1
    for k, a in agg.items():
        a["qwen"] = candidato(k, a)
    _STAT = {"ora": time.time(), "righe": agg}
    return _STAT


RIFA = 1800
_RIFA_P = re.compile(r"\b(rifa|rifai|ripeti|riprova|ricontroll|correggi|corregge|correzione|di nuovo|retry|redo|fix)")
_QSI = re.compile(r"estra|tabell|cont[ae]|triage|smist|classific|scan|elenc|trascri|ocr|indicizz|inventar|cerca|fetch")
_QNO = re.compile(r"verific|revision|commissar|redatt|ritaglio|valut|giudiz|contro|avversar|scrive|write|report|relazion")


def candidato(k, a):
    """Suggerimento (non decisione) sul passaggio a un modello locale come Qwen; regola esplicita:
    almeno 5 lanci, nessun errore, rifatti al massimo 10%, uscita media sotto 15 k token,
    compito di estrazione/conteggio/smistamento e non di giudizio o scrittura."""
    testo = (k[0] + " " + k[1]).lower()
    if a["n"] < 5:
        return "pochi dati"
    if _QNO.search(testo):
        return "no: giudizio o scrittura"
    if a["ko"] or a["rif"] > 0.1 * a["n"]:
        return "no: errori o rifatti"
    if a["out"] / a["n"] > 15000:
        return "no: uscite lunghe"
    if _QSI.search(testo):
        return "da provare"
    return "n.d."


_AVVIATO = False


def statistiche():
    """Ultimo calcolo; al primo uso avvia il ricalcolo in sottofondo."""
    global _AVVIATO
    if not _AVVIATO:
        _AVVIATO = True
        avvia()
    return _STAT


def avvia(ogni=600):
    """Ricalcolo in sottofondo ogni 10 minuti (la prima lettura delle sessioni madri richiede qualche secondo)."""
    def giro():
        while True:
            try:
                calcola()
            except Exception:
                pass
            time.sleep(ogni)
    threading.Thread(target=giro, daemon=True, name="agenti").start()
