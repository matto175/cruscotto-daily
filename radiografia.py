"""Radiografia dei consumi di una o più sessioni, dai transcript .jsonl di Claude Code (sola lettura, 0 token).

Per ogni risposta del modello (record "assistant" con usage, deduplicato per message.id) il peso si divide in:
- scrittura   = 5 x output
- rilettura   = 0,1 x letti dalla cache (il contesto già presente, riletto a ogni risposta)
- nuovo       = input + 1,25 x scritti in cache: il materiale entrato nel contesto da poco, attribuito
                alla sua causa (tuo messaggio, skill, file letti, strumenti, allegati automatici);
- ricarica    = la parte "nuovo" quando si riscrive tutto il contesto dopo una pausa oltre l'ora
                o dopo una compattazione.
I subagenti (<uuid>/subagents/*.jsonl) si contano a parte, uno per riga, con il loro tipo e descrizione.
"""
import glob, json, os, re, time
from datetime import datetime

import piattaforma  # noqa: E402

RADICE = os.path.expanduser("~/.claude/projects")
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_CACHE = {}

ALLEGATI = {
    "skill_listing": "skill: elenco automatico", "invoked_skills": "skill: richiamo dopo compattazione",
    "hook_additional_context": "hook: regole iniettate", "hook_system_message": "hook: regole iniettate",
    "hook_success": "hook: regole iniettate", "instructions": "istruzioni CLAUDE.md e memoria",
    "deferred_tools_delta": "elenco strumenti e connettori", "deferred_tools_record": "elenco strumenti e connettori",
    "mcp_instructions_delta": "elenco strumenti e connettori", "agent_listing_delta": "elenco strumenti e connettori",
    "file": "file allegati", "output_style": "stile di risposta", "output_style_instructions": "stile di risposta",
}
SALTA = {"prompt_snapshot"}  # copie interne, non entrano nel contesto


def _ts(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def _len(x):
    return len(x) if isinstance(x, str) else len(json.dumps(x, ensure_ascii=False))


def _causa_tool(nome, inp):
    inp = inp if isinstance(inp, dict) else {}
    if nome == "Skill":
        return "skill: " + str(inp.get("skill", "?"))
    if nome == "Read":
        est = os.path.splitext(str(inp.get("file_path", "")))[1].lower()
        if est == ".pdf":
            return "documenti letti: PDF"
        if est in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic"):
            return "documenti letti: immagini"
        if est in (".docx", ".xlsx", ".doc", ".xls", ".pptx"):
            return "documenti letti: Office"
        if est in (".py", ".js", ".sh", ".swift", ".html", ".css", ".json", ".ts"):
            return "documenti letti: codice"
        return "documenti letti: testo e altro"
    if nome in ("Agent", "Task"):
        return "subagenti: risultato riportato"
    if nome == "Bash":
        return "comandi (Bash)"
    if nome in ("Edit", "Write", "NotebookEdit"):
        return "modifiche ai file"
    if nome in ("Grep", "Glob", "WebSearch", "WebFetch", "ToolSearch"):
        return "ricerche"
    if "screenshot" in nome or (nome.endswith("__computer") and inp.get("action") in ("screenshot", "zoom")):
        return "browser e schermo: screenshot"
    if nome.startswith("mcp__"):
        p = nome.split("__")
        srv = p[1] if len(p) > 2 else nome
        if "Browser" in srv or "chrome" in srv.lower() or "computer-use" in srv:
            return "browser e schermo"
        if len(srv) > 30 or re.match(r"^[0-9a-f-]{20,}$", srv):  # connettori con nome a uuid
            st = p[2] if len(p) > 2 else ""
            srv = ("Notion" if "notion" in st else "Gmail" if re.search(r"thread|draft|label|message|gmail", st)
                   else "Calendario" if re.search(r"event|calendar", st) else "Drive" if "file" in st or "drive" in st
                   else "Adobe" if re.search(r"pdf|image|asset|font|design|board|video", st) else "altri connettori")
        return "connettori: " + srv
    return "strumenti: " + nome


def _testo_utente(c):
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return " ".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    return ""


def _analizza(path, da, a):
    """Un file transcript -> dict con totali, componenti, cause, turni, contesto."""
    tools = {}          # tool_use_id -> causa
    pend = {}           # causa -> caratteri entrati dall'ultima risposta
    msg = {}            # message.id -> [ts, out, cw, cr, inp, pend, turno, ricarica]
    ordine = []
    turni = []          # [etichetta, ts]
    ult_ts, compatta, primo = None, False, True
    with piattaforma.apri_byte(path) as fh:
        for riga in fh:
            if b'"type":"' not in riga[:2000] and b'"type": "' not in riga[:2000]:
                continue
            try:
                d = json.loads(riga)
            except Exception:
                continue
            t = d.get("type")
            if t == "system" and d.get("subtype") == "compact_boundary":
                compatta = True
                continue
            if t == "attachment":
                at = (d.get("attachment") or {})
                ty = at.get("type")
                if ty in SALTA:
                    continue
                k = ALLEGATI.get(ty, "altri allegati automatici")
                pend[k] = pend.get(k, 0) + _len(at)
                continue
            m = d.get("message") or {}
            if t == "user":
                c = m.get("content")
                if isinstance(c, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
                    for b in c:
                        if isinstance(b, dict) and b.get("type") == "tool_result":
                            k = tools.get(b.get("tool_use_id"), "strumenti: altro")
                            pend[k] = pend.get(k, 0) + _len(b.get("content", ""))
                    continue
                tx = _testo_utente(c).strip()
                pulito = re.sub(r"<(system-reminder|ide_[a-z_]+|pasted_content[^>]*)>.*?</\1[^>]*>", " ", tx, flags=re.S).strip()
                if d.get("isMeta") or d.get("isCompactSummary"):
                    k = "riassunto di compattazione" if d.get("isCompactSummary") else "altri allegati automatici"
                    pend[k] = pend.get(k, 0) + len(tx)
                    continue
                if tx.startswith("<command-name>") or tx.startswith("<local-command"):
                    pend["comandi /slash"] = pend.get("comandi /slash", 0) + len(tx)
                    continue
                pend["tuoi messaggi"] = pend.get("tuoi messaggi", 0) + len(tx)
                if pulito and not pulito.startswith("<"):
                    turni.append([re.sub(r"\s+", " ", pulito)[:110], _ts(d.get("timestamp"))])
                continue
            if t != "assistant":
                continue
            for b in m.get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    tools[b.get("id")] = _causa_tool(str(b.get("name", "")), b.get("input"))
            u = m.get("usage")
            if not u:
                continue
            ts = _ts(d.get("timestamp"))
            mid = m.get("id") or id(d)
            if mid in msg:  # stesso messaggio spezzato in più record: vale l'ultimo usage
                v = msg[mid]
                v[1:5] = [u.get("output_tokens", 0), u.get("cache_creation_input_tokens", 0), u.get("cache_read_input_tokens", 0), u.get("input_tokens", 0)]
                continue
            cw, cr = u.get("cache_creation_input_tokens", 0), u.get("cache_read_input_tokens", 0)
            if primo:
                ric = "avvio"
            elif cw > 20000 and cr < cw and (compatta or (ult_ts and ts and ts - ult_ts > 3600)):
                ric = "compattazione" if compatta else "pausa"
            else:
                ric = ""
            msg[mid] = [ts, u.get("output_tokens", 0), cw, cr, u.get("input_tokens", 0), pend, len(turni) - 1, ric]
            ordine.append(mid)
            pend, compatta, primo = {}, False, False
            ult_ts = ts or ult_ts
    tot = {"peso": 0.0, "out": 0, "cw": 0, "cr": 0, "inp": 0, "n": 0}
    comp = {"scrittura delle risposte": 0.0, "rilettura del contesto": 0.0, "materiale nuovo": 0.0, "ricarica della cache": 0.0}
    cause, ricariche, turni_p, contesto = {}, {"avvio": 0.0, "pausa": 0.0, "compattazione": 0.0}, {}, []
    for mid in ordine:
        ts, out, cw, cr, inp, pd, tu, ric = msg[mid]
        if ts is None or ts < da or ts > a:
            continue
        nuovo = inp + 1.25 * cw
        peso = nuovo + 0.1 * cr + 5 * out
        tot["peso"] += peso; tot["out"] += out; tot["cw"] += cw; tot["cr"] += cr; tot["inp"] += inp; tot["n"] += 1
        comp["scrittura delle risposte"] += 5 * out
        comp["rilettura del contesto"] += 0.1 * cr
        if ric:
            comp["ricarica della cache"] += nuovo
            ricariche[ric] += nuovo
            k = {"avvio": "contesto iniziale (istruzioni, regole, elenchi)", "pausa": "ricarica dopo pausa oltre 1 ora",
                 "compattazione": "ricarica dopo compattazione"}[ric]
            cause[k] = cause.get(k, 0) + nuovo
        else:
            comp["materiale nuovo"] += nuovo
            s = sum(pd.values())
            if s:
                for k, v in pd.items():
                    cause[k] = cause.get(k, 0) + nuovo * v / s
            else:
                cause["ragionamento e passaggi interni"] = cause.get("ragionamento e passaggi interni", 0) + nuovo
        cause["scrittura delle risposte"] = cause.get("scrittura delle risposte", 0) + 5 * out
        cause["rilettura del contesto"] = cause.get("rilettura del contesto", 0) + 0.1 * cr
        tp = turni_p.setdefault(tu, [0.0, 0, ts])
        tp[0] += peso; tp[1] += 1
        contesto.append([int(ts), inp + cw + cr])
    tl = []
    for tu, (p, n, ts0) in turni_p.items():
        et = turni[tu][0] if 0 <= tu < len(turni) else "(prima del primo messaggio: avvio)"
        tl.append({"t": et, "ts": int(ts0 or 0), "peso": p, "n": n})
    return {"tot": tot, "comp": comp, "cause": cause, "ricariche": ricariche, "turni": tl, "contesto": contesto}


def _file_di(uuid):
    princ = piattaforma.trova(RADICE, "*", uuid + ".jsonl")
    sub = piattaforma.trova(RADICE, "*", uuid, "subagents", "*.jsonl") + piattaforma.trova(RADICE, "*", uuid, "subagents", "workflows", "*", "agent-*.jsonl")
    return princ, sub


def _meta(f):
    try:
        return json.load(piattaforma.apri_byte(f[:-6] + ".meta.json"))
    except Exception:
        return {}


def _una(path, da, a):
    st = os.stat(path)
    k = (path, st.st_mtime, st.st_size, da, a)
    r = _CACHE.get(k)  # letto una volta sola: uno svuotamento da un'altra richiesta non fa più KeyError
    if r is None:
        r = _analizza(path, da, a)
        if len(_CACHE) > 5000:  # una sessione con workflow supera i 1000 file
            _CACHE.clear()
        _CACHE[k] = r
    return r


def radiografia(gruppi, ore=None):
    """gruppi = [{"t": titolo, "cli": [uuid, ...]}, ...]; ore = ultime N ore (None o 0 = tutta la storia)."""
    a = (int(time.time()) // 300 + 1) * 300 + 60  # arrotondato a 5 minuti: i file invariati restano in cache
    da = a - 60 - float(ore) * 3600 if ore else 0
    R = {"tot": {"peso": 0.0, "out": 0, "cw": 0, "cr": 0, "inp": 0, "n": 0}, "comp": {}, "cause": {}, "ricariche": {},
         "turni": [], "contesto": [], "sub": [], "gruppi": []}
    def somma(dst, src):
        for k, v in src.items():
            dst[k] = dst.get(k, 0) + v
    for gi, g in enumerate(gruppi):
        pg = 0.0
        for u in g.get("cli", []):
            if not UUID.match(u):
                continue
            princ, sub = _file_di(u)
            for f in princ:
                try:
                    x = _una(f, da, a)
                except OSError:  # sparito fra elenco e lettura
                    continue
                somma(R["tot"], x["tot"]); somma(R["comp"], x["comp"]); somma(R["cause"], x["cause"]); somma(R["ricariche"], x["ricariche"])
                pg += x["tot"]["peso"]
                for t in x["turni"]:
                    R["turni"].append(dict(t, s=g.get("t", "")))
                if gi == 0:
                    R["contesto"] += x["contesto"]
            for f in sub:
                try:
                    x = _una(f, da, a)
                except OSError:  # sparito fra elenco e lettura
                    continue
                if not x["tot"]["n"]:
                    continue
                me = _meta(f)
                R["sub"].append({"s": g.get("t", ""), "tipo": me.get("agentType", "?"), "d": me.get("description", ""), "peso": x["tot"]["peso"], "n": x["tot"]["n"]})
                somma(R["tot"], x["tot"]); somma(R["comp"], x["comp"]); somma(R["ricariche"], x["ricariche"])
                k = "subagenti: lavoro interno (" + me.get("agentType", "?") + ")"
                R["cause"][k] = R["cause"].get(k, 0) + x["tot"]["peso"]
                pg += x["tot"]["peso"]
        R["gruppi"].append({"t": g.get("t", ""), "peso": pg})
    R["contesto"].sort()
    if len(R["contesto"]) > 240:  # campionamento per il grafico
        p = len(R["contesto"]) / 240
        R["contesto"] = [R["contesto"][int(i * p)] for i in range(240)] + [R["contesto"][-1]]
    R["cause"] = sorted(([k, v] for k, v in R["cause"].items() if v >= 1), key=lambda kv: -kv[1])
    R["nturni"] = len(R["turni"])
    R["turni"] = sorted(R["turni"], key=lambda t: -t["peso"])[:15]
    R["sub"].sort(key=lambda s: -s["peso"])
    return R
