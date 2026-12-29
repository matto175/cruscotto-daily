"""Consumi di token di oggi per sessione, dai transcript .jsonl di Claude Code (sola lettura, 0 token).

Regole (dalle stesse di task-daily/scripts/consumi.py):
- solo record "assistant" con message.usage; deduplica per message.id (vale l'ultima occorrenza);
- giorno = data locale del timestamp del messaggio;
- i subagenti (<cartella>/<uuid>/subagents/*.jsonl) si sommano alla sessione <uuid>;
- lettura incrementale: per ogni file si ricorda fin dove è stato letto.
"peso" = stima del costo relativo in token di input equivalenti:
  input + 1,25 x scritti in cache + 0,1 x letti dalla cache + 5 x output (rapporti dei prezzi API Anthropic).
"""
import glob, json, os, re, threading, time
from datetime import datetime, date

import piattaforma  # noqa: E402

RADICE = os.path.expanduser("~/.claude/projects")
_LK = threading.Lock()
_POS = {}      # file -> (inode, byte letti)
_MSG = {}      # message.id -> (istante in s, uuid sessione, out, cw, cr, inp)
MAX_ORE = 720  # si tengono al massimo 30 giorni
# estrazione mirata (senza json.loads: le righe con allegati pesano decine di MB)
_TS = re.compile(rb'"timestamp":"([0-9T:.\-]+Z?)"')
_ID = re.compile(rb'"message":\{[^{}]{0,400}?"id":"(msg_[A-Za-z0-9_]+)"')
_NUM = {c: re.compile(rb'"' + c.encode() + rb'":(\d+)') for c in ("output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "input_tokens")}
_PRONTO = False


def _uuid(path):
    p = os.path.dirname(path)
    if os.path.basename(os.path.dirname(p)) == "workflows":  # <uuid>/subagents/workflows/<giro>/agent-*.jsonl (29/12/2026)
        p = os.path.dirname(os.path.dirname(p))
    if os.path.basename(p) == "subagents":
        return os.path.basename(os.path.dirname(p))
    return os.path.basename(path)[:-6]


def _istante(ts):
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def aggiorna():
    """Legge le righe nuove dei transcript toccati negli ultimi 30 giorni."""
    global _PRONTO
    with _LK:
        inizio = time.time() - MAX_ORE * 3600
        for k in [k for k, v in _MSG.items() if v[0] < inizio]:  # oltre i 30 giorni
            del _MSG[k]
        for f in (piattaforma.trova(RADICE, "*", "*.jsonl") + piattaforma.trova(RADICE, "*", "*", "subagents", "*.jsonl")
                  + piattaforma.trova(RADICE, "*", "*", "subagents", "workflows", "*", "agent-*.jsonl")):
            try:
                st = os.stat(f)
            except OSError:
                continue
            if st.st_mtime < inizio:
                continue
            ino, pos = _POS.get(f, (st.st_ino, 0))
            if ino != st.st_ino or st.st_size < pos:
                pos = 0
            if st.st_size == pos:
                continue
            sid = _uuid(f)
            try:
                with piattaforma.apri_byte(f) as fh:
                    fh.seek(pos)
                    for riga in fh:
                        if not riga.endswith(b"\n"):
                            break  # riga ancora in scrittura: la si rilegge al giro dopo
                        pos += len(riga)
                        if b'"type":"assistant"' not in riga:
                            continue
                        # lettura strutturata del record: spaziatura e ordine dei campi non contano più
                        try:
                            d = json.loads(riga)
                        except ValueError:
                            continue
                        m = d.get("message") if isinstance(d, dict) else None
                        us = m.get("usage") if isinstance(m, dict) else None
                        if d.get("type") != "assistant" or not isinstance(us, dict) or not d.get("timestamp"):
                            continue
                        g = _istante(str(d["timestamp"]))
                        if g is None or g < inizio:
                            continue
                        n = {c: int(us.get(c) or 0) for c in _NUM}
                        k = m.get("id") or (f, pos)
                        prima = _MSG.get(k)
                        _MSG[k] = (prima[0] if prima else g, prima[1] if prima else sid,
                                   n["output_tokens"], n["cache_creation_input_tokens"], n["cache_read_input_tokens"], n["input_tokens"])
            except OSError:
                continue
            _POS[f] = (st.st_ino, pos)
        _PRONTO = True


def per_sessione(ore=None):
    """uuid transcript -> dict(out, cw, cr, inp, n, peso) nel periodo: ultime `ore` ore, oppure da mezzanotte."""
    da = time.time() - min(ore, MAX_ORE) * 3600 if ore else time.mktime(date.today().timetuple())
    tot = {}
    with _LK:
        voci = list(_MSG.values())
    for g, sid, out, cw, cr, inp in voci:
        if g < da:
            continue
        t = tot.setdefault(sid, {"out": 0, "cw": 0, "cr": 0, "inp": 0, "n": 0})
        t["out"] += out; t["cw"] += cw; t["cr"] += cr; t["inp"] += inp; t["n"] += 1
    for t in tot.values():
        t["peso"] = t["inp"] + 1.25 * t["cw"] + 0.1 * t["cr"] + 5 * t["out"]
    return tot


def pronto():
    return _PRONTO


def avvia(ogni=120):
    def giro():
        while True:
            try:
                aggiorna()
            except Exception:
                pass
            time.sleep(ogni)
    threading.Thread(target=giro, daemon=True).start()
